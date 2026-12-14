import json
import sqlite3
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from factories import card

from job_finder.db import open_db
from job_finder.db.connection import connect
from job_finder.db.decisions import mark_applied
from job_finder.db.migrate import LATEST_VERSION, _statements, migrate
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
    assert migrate(conn) == LATEST_VERSION == 24  # second call applies nothing
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_migration_4_adds_decisions_and_first_run_id(db):
    posting_columns = {r["name"] for r in db.execute("PRAGMA table_info(postings)")}
    assert "first_run_id" in posting_columns
    decision_columns = {r["name"] for r in db.execute("PRAGMA table_info(decisions)")}
    assert {"swipe", "score", "hidden", "reasons", "facts_source"} <= decision_columns
    assert {"prefs_fingerprint", "applied_at"} <= decision_columns


def _schema_6_posting(conn, n: int, source: str, text: str | None, day: str | None):
    conn.execute(
        "INSERT INTO postings (source, source_id, url, title, posted_text, posted_on,"
        " first_seen, last_seen) VALUES (?, ?, 'https://x', 'Job', ?, ?,"
        " '2026-10-01', '2026-10-01')",
        (source, str(n), text, day),
    )


def test_migration_7_flags_stored_guessed_years(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert migrate(conn, target=6) == 6
    _schema_6_posting(conn, 1, "profession", "Szeptember 30.", "2026-09-30")
    _schema_6_posting(conn, 2, "profession", "Ma 08:15", "2026-10-01")
    _schema_6_posting(conn, 3, "profession", "Tegnap 02:19", "2026-09-30")
    _schema_6_posting(conn, 4, "profession", None, "2026-09-30")  # text lost: distrust
    _schema_6_posting(conn, 5, "profession", "valami más", None)  # no date
    _schema_6_posting(conn, 6, "greenhouse", None, "2023-04-21")  # a board's own date
    conn.commit()
    assert migrate(conn, target=7) == 7
    flags = conn.execute("SELECT posted_on_guessed FROM postings ORDER BY id")
    assert [r[0] for r in flags] == [1, 0, 0, 1, 0, 0]


def test_upsert_stores_and_updates_the_guessed_flag(db):
    guessed = replace(card(1), posted_text="Szeptember 30.", posted_on_guessed=True)
    upsert_cards(db, [guessed, card(2)], seen_on=date(2026, 10, 17), run_id=None)
    exact = replace(guessed, posted_text="Ma 08:15", posted_on_guessed=False)
    upsert_cards(db, [exact], seen_on=date(2026, 10, 18), run_id=None)
    flags = db.execute("SELECT posted_on_guessed FROM postings ORDER BY id")
    assert [r[0] for r in flags] == [0, 0]  # refreshed; a plain card stores False


def test_alert_card_leaves_the_guessed_flag_alone(db):
    guessed = replace(card(1), posted_on_guessed=True)
    upsert_cards(db, [guessed], seen_on=date(2026, 10, 17), run_id=None)
    alert = replace(card(1), posted_on=None, from_alert=True, alert_text="x")
    upsert_cards(db, [alert], seen_on=date(2026, 10, 18), run_id=None)
    row = db.execute("SELECT posted_on, posted_on_guessed FROM postings").fetchone()
    assert tuple(row) == ("2026-10-17", 1)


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
    pid = ensure_default_profile(db)
    sid = add_search(db, pid, "helpdesk")
    assert remove_search(db, pid + 1, sid) is False  # another account's id
    assert remove_search(db, pid, sid) is True
    assert remove_search(db, pid, sid) is False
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
    assert upsert_cards(
        db, cards, seen_on=date(2026, 10, 17), run_id=None
    ) == UpsertResult(new=3, seen=0)
    assert upsert_cards(
        db, cards, seen_on=date(2026, 10, 18), run_id=None
    ) == UpsertResult(new=0, seen=3)
    row = db.execute(
        "SELECT first_seen, last_seen FROM postings WHERE source_id = '3000001'"
    ).fetchone()
    assert tuple(row) == ("2026-10-17", "2026-10-18")
    assert db.execute("SELECT count(*) FROM postings").fetchone()[0] == 3


def test_first_run_id_set_on_insert_only(db):
    from job_finder.db.runs import start_run

    first = start_run(db, started_at=datetime(2026, 10, 17, 7, 0, tzinfo=UTC))
    second = start_run(db, started_at=datetime(2026, 10, 18, 7, 0, tzinfo=UTC))
    cards = parse_fixture()
    upsert_cards(db, cards[:1], seen_on=date(2026, 10, 17), run_id=first)
    upsert_cards(db, cards, seen_on=date(2026, 10, 18), run_id=second)
    rows = db.execute("SELECT first_run_id FROM postings ORDER BY id").fetchall()
    assert [r[0] for r in rows] == [first, second, second]


def test_upsert_dedups_within_one_call(db):
    card = parse_fixture()[0]
    assert upsert_cards(
        db, [card, card], seen_on=date(2026, 10, 17), run_id=None
    ) == UpsertResult(new=1, seen=0)


def test_upsert_refreshes_card_fields(db):
    card = parse_fixture()[0]
    upsert_cards(db, [card], seen_on=date(2026, 10, 17), run_id=None)
    renamed = JobCard(
        **{**{f: getattr(card, f) for f in card.__slots__}, "title": "Új cím"}
    )
    upsert_cards(db, [renamed], seen_on=date(2026, 10, 18), run_id=None)
    assert db.execute("SELECT title FROM postings").fetchone()[0] == "Új cím"


def test_hungarian_text_round_trips(db):
    upsert_cards(db, parse_fixture(), seen_on=date(2026, 10, 17), run_id=None)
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
    upsert_cards(db, cards[:1], seen_on=date(2026, 10, 16), run_id=None)
    upsert_cards(db, cards[1:], seen_on=date(2026, 10, 17), run_id=None)
    rows = recent_postings(db, limit=2)
    assert [r["source_id"] for r in rows] == ["3000003", "3000002"]
    assert isinstance(rows[0], sqlite3.Row)


def test_active_postings_excludes_closed_duplicate_expired_and_old(db):
    from dataclasses import replace
    from datetime import datetime

    from job_finder.db.details import mark_closed, save_detail
    from job_finder.db.postings import active_postings
    from job_finder.sources.base import AdDetail

    today = date(2026, 10, 18)
    cards = [
        replace(card, source_id=str(n))
        for n, card in enumerate(parse_fixture()[:1] * 5)
    ]
    upsert_cards(db, cards, seen_on=today, run_id=None)
    upsert_cards(
        db, [replace(cards[0], source_id="old")], seen_on=date(2026, 10, 1), run_id=None
    )
    ids = {
        r["source_id"]: r["id"]
        for r in db.execute("SELECT id, source_id FROM postings")
    }
    mark_closed(db, ids["1"], closed_on=today)
    db.execute(
        "UPDATE postings SET duplicate_of = ? WHERE id = ?", (ids["0"], ids["2"])
    )
    at = datetime(2026, 10, 18, tzinfo=UTC)
    save_detail(
        db, ids["3"], AdDetail("x", None, date(2026, 10, 17), {}), fetched_at=at
    )
    save_detail(
        db, ids["4"], AdDetail("Feladatok", None, date(2026, 11, 1), {}), fetched_at=at
    )

    rows = active_postings(db, seen_since=date(2026, 10, 11), today=today)
    assert sorted(r["id"] for r in rows) == sorted([ids["0"], ids["4"]])
    detail_text = {r["id"]: r["detail_text"] for r in rows}
    assert detail_text == {ids["0"]: None, ids["4"]: "Feladatok"}
    structured = {r["id"]: r["detail_structured"] for r in rows}
    assert structured == {ids["0"]: None, ids["4"]: "{}"}


def test_migration_10_keeps_requests(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert migrate(conn, target=9) == 9
    conn.execute(
        "INSERT INTO profiles (id, name, created_at) VALUES (1, 'a', '2026-10-27')"
    )
    conn.execute(
        "INSERT INTO ai_requests (id, profile_id, kind, status, input, input_name,"
        " error, created_at) VALUES (7, 1, 'cv_import', 'done', ?, 'cv.pdf', NULL,"
        " '2026-10-27T09:00:00')",
        (b"%PDF-keep",),
    )
    conn.commit()
    assert migrate(conn) == LATEST_VERSION

    row = conn.execute("SELECT * FROM ai_requests WHERE id = 7").fetchone()
    assert (row["kind"], row["status"], row["input"], row["input_name"]) == (
        "cv_import",
        "done",
        b"%PDF-keep",
        "cv.pdf",
    )
    assert row["decision_id"] is None and row["tailored_id"] is None
    names = {r["name"] for r in conn.execute("PRAGMA index_list(ai_requests)")}
    assert "ai_requests_queue" in names
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(profiles)")}
    assert {"cv_after_like", "photo", "photo_at"} <= columns
    conn.close()


def test_migration_13_adds_the_form_columns_and_marks_accounts_with_rules(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert migrate(conn, target=12) == 12
    for pid, name in ((1, "has rules"), (2, "no rules")):
        conn.execute(
            "INSERT INTO profiles (id, name, created_at) VALUES (?, ?, '2026-11-12')",
            (pid, name),
        )
    conn.execute(
        "INSERT INTO preferences (profile_id, position, label, pref_group, match, action,"
        " weight, negate, on_card, enabled, created_at) VALUES (1, 0, 'x', 'g',"
        ' \'{"kind": "keywords", "words": ["a"]}\', \'boost\', 1, 0, 0, 1, \'2026-11-12\')'
    )
    conn.execute(
        "INSERT INTO ai_requests (id, profile_id, kind, created_at)"
        " VALUES (7, 1, 'cv_render', '2026-11-12')"
    )
    conn.commit()
    assert migrate(conn) == LATEST_VERSION

    rows = {
        r["id"]: (r["filters"], r["filters_state"])
        for r in conn.execute("SELECT * FROM profiles")
    }
    assert rows == {1: (None, "confirmed"), 2: (None, "empty")}
    conn.execute(
        "INSERT INTO ai_requests (profile_id, kind, created_at)"
        " VALUES (2, 'filters_draft', '2026-11-12')"
    )
    assert conn.execute("SELECT kind FROM ai_requests WHERE id = 7").fetchone()[0] == (
        "cv_render"
    )
    names = {r["name"] for r in conn.execute("PRAGMA index_list(ai_requests)")}
    assert "ai_requests_queue" in names
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE profiles SET filters_state = 'bogus' WHERE id = 1")
    conn.close()


def test_migration_14_adds_applied_by_null_for_old_marks(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert migrate(conn, target=13) == 13
    conn.execute("INSERT INTO profiles (id, name, created_at) VALUES (1, 'me', 'x')")
    _schema_6_posting(conn, 1, "profession", None, None)
    conn.execute(
        "INSERT INTO decisions (profile_id, posting_id, swipe, decided_at, score, hidden,"
        " facts_source, prefs_fingerprint, applied_at)"
        " VALUES (1, 1, 'like', '2026-11-01', 0, 0, 'ai', 'fp', '2026-11-02')"
    )
    conn.commit()
    assert migrate(conn) == LATEST_VERSION

    assert conn.execute("SELECT applied_by FROM decisions").fetchone()[0] is None
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE decisions SET applied_by = 'post'")


def test_statements_keep_a_trigger_whole():
    sql = (
        "CREATE TABLE t (a);\n"
        "CREATE TRIGGER x BEFORE INSERT ON t BEGIN SELECT 1; SELECT 2; END;\n"
        "-- a comment; with a semicolon\n"
    )
    statements = _statements(sql)
    assert len(statements) == 2
    assert statements[1].startswith("CREATE TRIGGER")
    assert statements[1].endswith("END")


def test_migration_16_ties_applied_by_to_applied_at(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert migrate(conn, target=15) == 15
    conn.execute("INSERT INTO profiles (id, name, created_at) VALUES (1, 'me', 'x')")
    for n in (1, 2, 3, 4):
        _schema_6_posting(conn, n, "profession", None, None)
    rows = {  # decision id: (applied_at, applied_by)
        1: ("2026-11-02", None),  # an old mark, from before 14
        2: ("2026-11-03", "email"),
        3: (None, "hand"),  # who without when: still possible at 15
        4: (None, None),  # not applied
    }
    for decision, (at, by) in rows.items():
        conn.execute(
            "INSERT INTO decisions (id, profile_id, posting_id, swipe, decided_at, score,"
            " hidden, facts_source, prefs_fingerprint, applied_at, applied_by)"
            " VALUES (?, 1, ?, 'like', '2026-11-01', 0, 0, 'ai', 'fp', ?, ?)",
            (decision, decision, at, by),
        )
    conn.commit()
    assert migrate(conn) == LATEST_VERSION

    found = {
        r["id"]: (r["applied_at"], r["applied_by"])
        for r in conn.execute("SELECT id, applied_at, applied_by FROM decisions")
    }
    assert found == {**rows, 3: (None, None)}
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO decisions (profile_id, posting_id, swipe, decided_at, score,"
            " hidden, facts_source, prefs_fingerprint, applied_by)"
            " VALUES (1, 3, 'like', '2026-11-01', 0, 0, 'ai', 'fp', 'email')"
        )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE decisions SET applied_at = NULL WHERE id = 2")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE decisions SET applied_by = 'hand' WHERE id = 4")
    at = datetime(2026, 11, 15, 10, 0, tzinfo=UTC)
    assert mark_applied(conn, 1, 4, at=at, by="hand") == at.isoformat()
    assert (
        conn.execute("SELECT applied_by FROM decisions WHERE id = 4").fetchone()[0]
        == "hand"
    )


def test_migration_17_pay_period_defaults_to_month_and_refuses_others(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert migrate(conn, target=16) == 16
    conn.execute(
        "INSERT INTO profiles (id, name, created_at) VALUES (1, 'a', '2026-11-15')"
    )
    conn.commit()
    assert migrate(conn, target=17) == 17
    assert conn.execute("SELECT pay_period FROM profiles").fetchone()[0] == "month"
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE profiles SET pay_period = 'day'")
    conn.close()


def test_migration_18_ai_calls_error_starts_empty(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert migrate(conn, target=17) == 17
    conn.execute(
        "INSERT INTO ai_calls (purpose, model, prompt_version, outcome, at)"
        " VALUES ('extract', 'm', 'v', 'ok', '2026-11-16')"
    )
    conn.commit()
    assert migrate(conn) == LATEST_VERSION
    assert conn.execute("SELECT error FROM ai_calls").fetchone()[0] is None
    conn.close()


def test_daily_limit_columns(db):
    columns = {r[1] for r in db.execute("PRAGMA table_info(ai_calls)")}
    assert "profile_id" in columns
    columns = {r[1] for r in db.execute("PRAGMA table_info(profiles)")}
    assert "daily_limit_usd" in columns


def test_statements_trailing_block_comment():
    assert _statements("CREATE TABLE a(x);\n/* end */\n") == ["CREATE TABLE a(x)"]


def test_statements_trailing_mixed_comments():
    sql = "CREATE TABLE a(x);\n-- one\n/* two\n   lines */\n"
    assert _statements(sql) == ["CREATE TABLE a(x)"]


def test_statements_keep_a_last_statement_without_semicolon():
    assert _statements("CREATE TABLE a(x);\nCREATE TABLE b(y)\n") == [
        "CREATE TABLE a(x)",
        "CREATE TABLE b(y)",
    ]
