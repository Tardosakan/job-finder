"""Schema 6: the feed's ad text, the "region unclear" mark, the outside count."""

from dataclasses import replace
from datetime import date, datetime

from factories import card

from job_finder.db.postings import upsert_cards
from job_finder.db.runs import record_search, start_run
from job_finder.sources.base import SearchOutcome

DAY1, DAY2 = date(2026, 10, 17), date(2026, 10, 18)


def _feed(n: int, text: str | None):
    return replace(card(n), source="lever", source_id=f"veeva:{n}", feed_text=text)


def _posting(db, n: int):
    return db.execute(
        "SELECT feed_text, place_unclear FROM postings WHERE source_id = ?",
        (f"veeva:{n}",),
    ).fetchone()


def test_feed_text_stored_and_updated(db):
    upsert_cards(db, [_feed(1, "Old text")], seen_on=DAY1, run_id=None)
    assert _posting(db, 1)["feed_text"] == "Old text"
    upsert_cards(db, [_feed(1, "New text")], seen_on=DAY2, run_id=None)
    assert _posting(db, 1)["feed_text"] == "New text"
    upsert_cards(db, [_feed(1, None)], seen_on=DAY2, run_id=None)
    assert _posting(db, 1)["feed_text"] == "New text"  # no text this time: kept


def test_place_unclear_stored(db):
    cards = [_feed(1, "a"), _feed(2, "b")]
    upsert_cards(db, cards, seen_on=DAY1, run_id=None, unclear={("lever", "veeva:1")})
    assert _posting(db, 1)["place_unclear"] == 1
    assert _posting(db, 2)["place_unclear"] == 0
    # The board now names the region: the mark goes.
    upsert_cards(db, cards, seen_on=DAY2, run_id=None, unclear={("lever", "veeva:2")})
    assert _posting(db, 1)["place_unclear"] == 0
    assert _posting(db, 2)["place_unclear"] == 1


def test_cards_outside_recorded(db):
    run_id = start_run(db, started_at=datetime(2026, 10, 18))
    outcome = SearchOutcome("lever", "veeva", 1, [card(1)], 0)
    record_search(db, run_id, outcome, cards_outside=873)
    record_search(db, run_id, replace(outcome, keyword="zocks"))
    rows = db.execute(
        "SELECT keyword, cards_outside FROM run_searches ORDER BY keyword"
    ).fetchall()
    assert [tuple(r) for r in rows] == [("veeva", 873), ("zocks", 0)]
