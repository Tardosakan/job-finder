"""An ATS feed's text is the ad: the AI reads it, and no page is ever requested."""

import json
from dataclasses import replace
from datetime import date

from factories import card
from test_enrich import NOW, SENIOR_ON_CARD, SINCE, FakeDetailSource
from test_extract_run import FACTS, ScriptedExtractor

from job_finder.db.details import get_detail
from job_finder.db.postings import upsert_cards
from job_finder.db.runs import start_run
from job_finder.enrich import run_enrich
from job_finder.sources.places import CardPlace


def _add_feed(db, n: int, title: str = "Account Manager") -> int:
    job = replace(
        card(n),
        source="greenhouse",
        source_id=f"example:{n}",
        title=title,
        location="Budapest, Hungary",
        categories=("Sales",),
        employment=("Full-time",),
        place=CardPlace(frozenset({"HU"}), "Budapest, Hungary", None),
        feed_text=f"About the role\n{title} in Budapest.",
    )
    upsert_cards(db, [job], seen_on=date(2026, 10, 18), run_id=None)
    db.commit()
    return db.execute(
        "SELECT id FROM postings WHERE source_id = ?", (f"example:{n}",)
    ).fetchone()[0]


def _enrich(db, sources, extractor, **kwargs):
    run_id = start_run(db, started_at=NOW())
    return run_enrich(
        db, run_id, sources, extractor, now=NOW, since=SINCE, max_details=50, **kwargs
    )


def test_feed_text_goes_to_the_ai_without_a_request(db) -> None:
    posting_id = _add_feed(db, 1)
    pages = FakeDetailSource({})
    pages.name = "greenhouse"
    extractor = ScriptedExtractor(FACTS)
    report = _enrich(db, {"greenhouse": pages}, extractor)
    assert pages.calls == []
    detail = get_detail(db, posting_id)
    assert detail is not None
    assert (detail["origin"], detail["status"]) == ("page", "ok")
    assert detail["text"] == "About the role\nAccount Manager in Budapest."
    assert json.loads(detail["structured"]) == {
        "addressLocality": "Budapest, Hungary",
        "employmentType": "Full-time",
        "occupationalCategory": "Sales",
    }
    assert extractor.inputs[0].text.startswith("About the role")
    assert ("Location", "Budapest, Hungary") in extractor.inputs[0].page
    assert (report.details.from_feed, report.details.fetched) == (1, 0)
    assert report.problems == []


def test_feed_text_is_used_once(db) -> None:
    _add_feed(db, 1)
    _enrich(db, {}, ScriptedExtractor(FACTS))
    assert _enrich(db, {}, ScriptedExtractor()).details.from_feed == 0


def test_card_hidden_feed_posting_is_not_read(db) -> None:
    posting_id = _add_feed(db, 1, title="Senior Account Manager")
    extractor = ScriptedExtractor()
    report = _enrich(db, {}, extractor, pref_sets=[[SENIOR_ON_CARD]])
    assert get_detail(db, posting_id) is None
    assert extractor.inputs == []
    assert report.details.from_feed == 0


def test_summary_counts_feed_texts(db) -> None:
    from job_finder.cli import _enrich_summary

    _add_feed(db, 1)
    report = _enrich(db, {}, ScriptedExtractor(FACTS))
    assert "from feed: 1" in _enrich_summary(report)
