import json
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from job_finder.db import open_db
from job_finder.db.migrate import migrate
from job_finder.db.postings import UpsertResult, recent_postings, upsert_cards
from job_finder.db.searches import (
    EXAMPLE_KEYWORDS,
    add_search,
    ensure_default_profile,
    list_searches,
    planned_searches,
    remove_search,
)
from job_finder.sources.base import JobCard
from job_finder.sources.profession import parse_search_page

FIXTURE = Path(__file__).parent / "fixtures" / "profession" / "search_page.html"


def parse_fixture() -> list[JobCard]:
    return parse_search_page(FIXTURE.read_text("utf-8"), today=date(2026, 10, 17)).cards


def test_migrate_is_idempotent(tmp_path):
    conn = open_db(tmp_path / "t.db")
    assert migrate(conn) == 2  # second call applies nothing
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_reopening_keeps_data(tmp_path):
    conn = open_db(tmp_path / "t.db")
    add_search(conn, ensure_default_profile(conn), "helpdesk")
    conn.commit()
    conn.close()
    assert [s.keyword for s in list_searches(open_db(tmp_path / "t.db"))] == [
        "helpdesk"
    ]


def test_example_keywords_are_the_briefs_twelve():
    assert len(EXAMPLE_KEYWORDS) == 12
    assert EXAMPLE_KEYWORDS[0] == "helpdesk" and EXAMPLE_KEYWORDS[-1] == "tesztelő"


def test_ensure_default_profile_is_stable(db):
    assert ensure_default_profile(db) == ensure_default_profile(db)


def test_add_search_normalises_keyword(db):
    pid = ensure_default_profile(db)
    add_search(db, pid, "  Junior   Üzemeltető ")
    assert [s.keyword for s in list_searches(db, pid)] == ["junior üzemeltető"]


def test_add_search_rejects_duplicates_and_bad_pages(db):
    pid = ensure_default_profile(db)
    add_search(db, pid, "helpdesk")
    with pytest.raises(ValueError):
        add_search(db, pid, "HELPDESK")
    with pytest.raises(ValueError):
        add_search(db, pid, "it support", max_pages=6)
    with pytest.raises(ValueError):
        add_search(db, pid, "it support", max_pages=0)
    with pytest.raises(ValueError):
        add_search(db, pid, "   ")


def test_remove_search(db):
    sid = add_search(db, ensure_default_profile(db), "helpdesk")
    assert remove_search(db, sid) is True
    assert remove_search(db, sid) is False
    assert list_searches(db) == []


def test_planned_searches_unions_profiles(db):
    a = ensure_default_profile(db)
    b = db.execute(
        "INSERT INTO profiles (name, created_at) VALUES ('friend', '2026-10-17T07:00:00+02:00')"
    ).lastrowid
    assert b is not None
    add_search(db, a, "helpdesk", max_pages=1)
    add_search(db, b, "helpdesk", max_pages=3)
    disabled = add_search(db, a, "it support")
    db.execute("UPDATE saved_searches SET enabled = 0 WHERE id = ?", (disabled,))
    assert planned_searches(db) == [("profession", "helpdesk", 3)]


def test_second_upsert_adds_nothing(db):
    cards = parse_fixture()
    assert upsert_cards(db, cards, seen_on=date(2026, 10, 17)) == UpsertResult(
        new=3, seen=0
    )
    assert upsert_cards(db, cards, seen_on=date(2026, 10, 18)) == UpsertResult(
        new=0, seen=3
    )
    row = db.execute(
        "SELECT first_seen, last_seen FROM postings WHERE source_id = '3000001'"
    ).fetchone()
    assert tuple(row) == ("2026-10-17", "2026-10-18")
    assert db.execute("SELECT count(*) FROM postings").fetchone()[0] == 3


def test_upsert_dedups_within_one_call(db):
    card = parse_fixture()[0]
    assert upsert_cards(db, [card, card], seen_on=date(2026, 10, 17)) == UpsertResult(
        new=1, seen=0
    )


def test_upsert_refreshes_card_fields(db):
    card = parse_fixture()[0]
    upsert_cards(db, [card], seen_on=date(2026, 10, 17))
    renamed = JobCard(
        **{**{f: getattr(card, f) for f in card.__slots__}, "title": "Új cím"}
    )
    upsert_cards(db, [renamed], seen_on=date(2026, 10, 18))
    assert db.execute("SELECT title FROM postings").fetchone()[0] == "Új cím"


def test_hungarian_text_round_trips(db):
    upsert_cards(db, parse_fixture(), seen_on=date(2026, 10, 17))
    raw = db.execute(
        "SELECT categories FROM postings WHERE source_id = '3000001'"
    ).fetchone()[0]
    assert "IT üzemeltetés, Telekommunikáció" in raw  # stored unescaped
    assert json.loads(raw) == [
        "IT üzemeltetés, Telekommunikáció",
        "IT support, Helpdesk",
    ]


def test_recent_postings_newest_first(db):
    cards = parse_fixture()
    upsert_cards(db, cards[:1], seen_on=date(2026, 10, 16))
    upsert_cards(db, cards[1:], seen_on=date(2026, 10, 17))
    rows = recent_postings(db, limit=2)
    assert [r["source_id"] for r in rows] == ["3000003", "3000002"]
    assert isinstance(rows[0], sqlite3.Row)
