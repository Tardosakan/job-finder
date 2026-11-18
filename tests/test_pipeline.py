import json
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

import pytest
from factories import card

from job_finder.db.searches import add_search, ensure_default_profile
from job_finder.pipeline import run_collect
from job_finder.sources.base import SearchOutcome, SourceBlocked

BUDAPEST = timezone(timedelta(hours=2))


def NOW() -> datetime:
    return datetime(2026, 10, 17, 7, 0, tzinfo=BUDAPEST)


class FakeSource:
    name = "profession"

    def __init__(self, behaviour: Callable[[str], SearchOutcome]) -> None:
        self.behaviour = behaviour
        self.calls: list[str] = []

    def search(self, keyword: str, max_pages: int) -> SearchOutcome:
        self.calls.append(keyword)
        return self.behaviour(keyword)


def returning(cards_by_keyword: dict[str, list[int]]) -> FakeSource:
    return FakeSource(
        lambda kw: SearchOutcome(
            "profession", kw, 1, [card(n) for n in cards_by_keyword[kw]], 0
        )
    )


def add(db, *keywords: str) -> None:
    pid = ensure_default_profile(db)
    for kw in keywords:
        add_search(db, pid, kw)
    db.commit()


def test_run_stores_cards_and_logs_searches(db):
    add(db, "helpdesk", "rendszergazda")
    fake = returning({"helpdesk": [1, 2], "rendszergazda": [3]})
    report = run_collect(db, {"profession": fake}, now=NOW)
    assert (report.new_postings, report.seen_postings) == (3, 0)
    assert report.status == "ok"
    rows = db.execute(
        "SELECT keyword, cards_parsed FROM run_searches WHERE run_id = ? ORDER BY keyword",
        (report.run_id,),
    ).fetchall()
    assert [tuple(r) for r in rows] == [("helpdesk", 2), ("rendszergazda", 1)]
    run = db.execute(
        "SELECT status, new_postings, finished_at FROM runs WHERE id = ?",
        (report.run_id,),
    ).fetchone()
    assert (run["status"], run["new_postings"]) == (report.status, 3)
    assert run["finished_at"] is not None


def test_job_found_by_two_keywords_counts_once(db):
    add(db, "helpdesk", "it support")
    report = run_collect(
        db, {"profession": returning({"helpdesk": [1], "it support": [1]})}, now=NOW
    )
    assert (report.new_postings, report.seen_postings) == (1, 0)
    assert db.execute("SELECT count(*) FROM postings").fetchone()[0] == 1


def test_blocked_source_is_not_queried_again(db):
    add(db, "a", "b", "c")

    def blocked(keyword: str) -> SearchOutcome:
        raise SourceBlocked("profession", 403)

    fake = FakeSource(blocked)
    report = run_collect(db, {"profession": fake}, now=NOW)
    assert fake.calls == ["a"]
    assert report.blocked == {"profession": 403}
    assert [o.error for o in report.outcomes] == [
        "blocked (HTTP 403)",
        "skipped: source blocked earlier in this run",
        "skipped: source blocked earlier in this run",
    ]
    assert report.status == "failed"


def test_unknown_source_is_reported(db):
    pid = ensure_default_profile(db)
    add_search(db, pid, "helpdesk", source="cvonline")
    db.commit()
    report = run_collect(db, {"profession": returning({})}, now=NOW)
    assert report.outcomes[0].error == "unknown source"


def test_run_records_itself_as_first_run_of_new_postings(db):
    add(db, "helpdesk")
    first = run_collect(db, {"profession": returning({"helpdesk": [1]})}, now=NOW)
    second = run_collect(db, {"profession": returning({"helpdesk": [1, 2]})}, now=NOW)
    rows = db.execute("SELECT source_id, first_run_id FROM postings ORDER BY id")
    assert [tuple(r) for r in rows] == [("1", first.run_id), ("2", second.run_id)]


def test_second_run_same_day_adds_nothing(db):
    add(db, "helpdesk")
    fake = returning({"helpdesk": [1, 2]})
    run_collect(db, {"profession": fake}, now=NOW)
    second = run_collect(db, {"profession": fake}, now=NOW)
    assert (second.new_postings, second.seen_postings) == (0, 2)


def test_problems_are_stored_as_json(db):
    report = run_collect(
        db, {"profession": returning({})}, now=NOW
    )  # no saved searches
    stored = db.execute(
        "SELECT problems FROM runs WHERE id = ?", (report.run_id,)
    ).fetchone()[0]
    assert json.loads(stored)[0]["level"] == "failed"


def test_crash_marks_run_failed(db, monkeypatch):
    add(db, "helpdesk")

    def broken_upsert(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr("job_finder.pipeline.upsert_cards", broken_upsert)
    with pytest.raises(RuntimeError):
        run_collect(db, {"profession": returning({"helpdesk": [1]})}, now=NOW)
    row = db.execute("SELECT status, problems FROM runs ORDER BY id DESC").fetchone()
    assert row["status"] == "failed"
    assert "boom" in row["problems"]


def test_one_crashing_search_does_not_stop_the_others(db):
    add(db, "a", "b")

    def behaviour(keyword: str) -> SearchOutcome:
        if keyword == "a":
            raise ValueError("odd html")
        return SearchOutcome("profession", keyword, 1, [card(1)], 0)

    report = run_collect(db, {"profession": FakeSource(behaviour)}, now=NOW)
    assert report.outcomes[0].error == "crashed: ValueError: odd html"
    assert report.new_postings == 1
    assert report.status == "warning"


def test_block_on_later_page_stores_earlier_cards(db):
    add(db, "helpdesk")

    def behaviour(keyword: str) -> SearchOutcome:
        partial = SearchOutcome(
            "profession", keyword, 1, [card(n) for n in range(20)], 0
        )
        raise SourceBlocked("profession", 429, partial=partial)

    report = run_collect(db, {"profession": FakeSource(behaviour)}, now=NOW)
    assert report.new_postings == 20
    assert (report.outcomes[0].pages_fetched, report.outcomes[0].error) == (
        2,
        "blocked (HTTP 429)",
    )


def test_each_keyword_that_found_an_ad_is_kept(db):
    add(db, "helpdesk", "it support")
    run_collect(
        db,
        {"profession": returning({"helpdesk": [1, 2], "it support": [1]})},
        now=NOW,
    )
    rows = db.execute(
        "SELECT p.source_id, k.keyword FROM posting_keywords k"
        " JOIN postings p ON p.id = k.posting_id ORDER BY 1, 2"
    ).fetchall()
    assert [tuple(r) for r in rows] == [
        ("1", "helpdesk"),
        ("1", "it support"),
        ("2", "helpdesk"),
    ]
    db.execute("DELETE FROM postings WHERE source_id = '2'")
    assert db.execute("SELECT count(*) FROM posting_keywords").fetchone()[0] == 2
