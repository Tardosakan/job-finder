"""Ad pages only while the profession adapter is on; otherwise the AI reads the email."""

from dataclasses import replace
from datetime import date

from factories import card
from test_enrich import NOW, SENIOR_ON_CARD, SINCE, FakeDetailSource, ad, url
from test_extract_run import FACTS, ScriptedExtractor

from job_finder.db.details import get_detail
from job_finder.db.postings import upsert_cards
from job_finder.db.runs import start_run
from job_finder.enrich import run_enrich


def _add_alert(db, n: int, title: str = "Helpdesk munkatárs") -> int:
    alert = replace(
        card(n),
        title=title,
        from_alert=True,
        alert_text=f"profession.hu állásértesítő, 2026-10-18\n{title}\nPélda Kft.",
    )
    upsert_cards(db, [alert], seen_on=date(2026, 10, 18), run_id=None)
    db.commit()
    return db.execute(
        "SELECT id FROM postings WHERE source_id = ?", (str(n),)
    ).fetchone()[0]


def _enrich(db, sources, extractor, **kwargs):
    run_id = start_run(db, started_at=NOW())
    return run_enrich(
        db, run_id, sources, extractor, now=NOW, since=SINCE, max_details=50, **kwargs
    )


def test_profession_off_alert_text_goes_to_the_ai(db) -> None:
    posting_id = _add_alert(db, 1)
    extractor = ScriptedExtractor(FACTS)
    # No detail source: the profession adapter is off.
    report = _enrich(db, {}, extractor)
    detail = get_detail(db, posting_id)
    assert detail is not None
    assert (detail["origin"], detail["status"]) == ("alert", "ok")
    assert extractor.inputs[0].text.startswith("profession.hu állásértesítő")
    assert (report.details.from_alert, report.details.fetched) == (1, 0)
    assert report.extraction is not None and report.extraction.extracted == 1
    assert report.problems == []


def test_alert_text_is_used_once(db) -> None:
    _add_alert(db, 1)
    _enrich(db, {}, ScriptedExtractor(FACTS))
    again = _enrich(db, {}, ScriptedExtractor())
    assert again.details.from_alert == 0


def test_profession_on_fetches_the_page_instead(db) -> None:
    posting_id = _add_alert(db, 1)
    source = FakeDetailSource({1: ad(1)})
    report = _enrich(db, {"profession": source}, None)
    assert source.calls == [url(1)]
    detail = get_detail(db, posting_id)
    assert detail is not None
    assert (detail["origin"], detail["text"]) == ("page", "Feladatok\nMunka 1.")
    assert report.details.from_alert == 0


def test_turning_profession_on_later_replaces_the_alert_text(db) -> None:
    posting_id = _add_alert(db, 1)
    _enrich(db, {}, ScriptedExtractor(FACTS))
    source = FakeDetailSource({1: ad(1)})
    extractor = ScriptedExtractor(FACTS)
    _enrich(db, {"profession": source}, extractor)
    assert source.calls == [url(1)]
    assert extractor.inputs[0].text == "Feladatok\nMunka 1."  # re-read from the page
    detail = get_detail(db, posting_id)
    assert detail is not None and detail["origin"] == "page"


def test_blocked_source_keeps_waiting_for_its_page(db) -> None:
    posting_id = _add_alert(db, 1)
    _enrich(db, {"profession": FakeDetailSource({})}, None, skip_sources={"profession"})
    assert get_detail(db, posting_id) is None  # its adapter is on: the page comes later


def test_card_hidden_alert_posting_is_not_sent_to_the_ai(db) -> None:
    posting_id = _add_alert(db, 1, title="Senior helpdesk")
    extractor = ScriptedExtractor()
    report = _enrich(db, {}, extractor, pref_sets=[[SENIOR_ON_CARD]])
    assert get_detail(db, posting_id) is None
    assert extractor.calls == []
    assert report.details.from_alert == 0


def test_scraped_posting_without_alert_text_gets_no_detail(db) -> None:
    upsert_cards(db, [card(2)], seen_on=date(2026, 10, 18), run_id=None)
    report = _enrich(db, {}, None)
    assert report.details.from_alert == 0
    assert db.execute("SELECT count(*) FROM posting_details").fetchone()[0] == 0


def test_failed_page_over_alert_text_keeps_the_text_and_stops_retrying(db) -> None:
    from job_finder.db.details import MAX_DETAIL_ATTEMPTS
    from job_finder.http import FetchError

    posting_id = _add_alert(db, 1)
    _enrich(db, {}, ScriptedExtractor(FACTS))  # profession off: the email's text
    source = FakeDetailSource({1: FetchError("timeout")})
    for _ in range(MAX_DETAIL_ATTEMPTS + 2):
        _enrich(db, {"profession": source}, None)
    assert len(source.calls) == MAX_DETAIL_ATTEMPTS  # then it stops, like any page
    detail = get_detail(db, posting_id)
    assert detail is not None
    assert (detail["status"], detail["origin"]) == ("ok", "alert")
    assert detail["text"].startswith("profession.hu állásértesítő")
    assert detail["error"] == "FetchError: timeout"
