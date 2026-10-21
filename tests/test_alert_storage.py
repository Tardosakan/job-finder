"""Schema 5: alert cards fill gaps, alert text as a detail, the per-run source record."""

import json
from dataclasses import replace
from datetime import date, datetime

from factories import card

from job_finder.db.details import pending_details, save_detail
from job_finder.db.extractions import save_extraction
from job_finder.db.postings import upsert_cards
from job_finder.db.runs import record_sources, start_run
from job_finder.sources.base import AdDetail, Terms

DAY1, DAY2 = date(2026, 10, 17), date(2026, 10, 18)
AT = datetime(2026, 10, 18, 7, 0)


def _scraped(n: int):
    return replace(
        card(n),
        url=f"https://www.profession.hu/allas/it-support-pelda-kft-{n}",
        company="Példa Kft.",
        location="Budapest XIII.kerület",
        categories=("IT support",),
        requirements=("Angol",),
        employment=("Teljes munkaidő",),
        tags=("Windows",),
        salary=None,
    )


def _alert(n: int):
    return replace(
        card(n),
        url=f"https://www.profession.hu/allas/{n}",
        company="Példa Kft.",
        location="1134 Budapest, Példa utca 1.",
        salary="Br. 600e Ft havi bér",
        posted_on=None,
        from_alert=True,
        alert_text="profession.hu állásértesítő, 2026-10-18\nJob",
    )


def _posting(db, n: int):
    return db.execute(
        "SELECT * FROM postings WHERE source = 'profession' AND source_id = ?",
        (str(n),),
    ).fetchone()


def test_alert_card_fills_gaps_only(db) -> None:
    upsert_cards(db, [_scraped(1)], seen_on=DAY1, run_id=None)
    result = upsert_cards(db, [_alert(1)], seen_on=DAY2, run_id=None)
    row = _posting(db, 1)
    assert (result.new, result.seen) == (0, 1)
    assert row["url"] == "https://www.profession.hu/allas/it-support-pelda-kft-1"
    assert row["location"] == "Budapest XIII.kerület"
    assert json.loads(row["categories"]) == ["IT support"]
    assert json.loads(row["tags"]) == ["Windows"]
    assert row["salary"] == "Br. 600e Ft havi bér"  # was empty: filled
    assert row["last_seen"] == DAY2.isoformat()
    assert row["alert_text"].startswith("profession.hu állásértesítő")


def test_scraped_card_overwrites_alert_card(db) -> None:
    upsert_cards(db, [_alert(1)], seen_on=DAY1, run_id=None)
    upsert_cards(db, [_scraped(1)], seen_on=DAY2, run_id=None)
    row = _posting(db, 1)
    assert row["url"] == "https://www.profession.hu/allas/it-support-pelda-kft-1"
    assert row["location"] == "Budapest XIII.kerület"
    assert row["salary"] is None  # the scraper's card is the truth
    assert row["alert_text"] is not None  # kept: a scraped card has none


def test_new_alert_card_is_inserted(db) -> None:
    run_id = start_run(db, started_at=AT)
    result = upsert_cards(db, [_alert(2)], seen_on=DAY1, run_id=run_id)
    row = _posting(db, 2)
    assert (result.new, result.seen) == (1, 0)
    assert row["first_run_id"] == run_id
    assert row["url"] == "https://www.profession.hu/allas/2"
    assert row["location"] == "1134 Budapest, Példa utca 1."


def _alert_detail(text: str = "alert text") -> AdDetail:
    return AdDetail(text=text, posted_on=None, valid_through=None, structured={})


def test_alert_detail_is_pending_for_a_page(db) -> None:
    upsert_cards(db, [_alert(3)], seen_on=DAY1, run_id=None)
    posting_id = _posting(db, 3)["id"]
    save_detail(db, posting_id, _alert_detail(), fetched_at=AT, origin="alert")
    assert [r["id"] for r in pending_details(db, since=DAY1, limit=10)] == [posting_id]
    save_detail(db, posting_id, _alert_detail("the page"), fetched_at=AT)
    assert pending_details(db, since=DAY1, limit=10) == []


def test_page_replaces_alert_detail_and_drops_its_extraction(db) -> None:
    upsert_cards(db, [_alert(4)], seen_on=DAY1, run_id=None)
    posting_id = _posting(db, 4)["id"]
    save_detail(db, posting_id, _alert_detail(), fetched_at=AT, origin="alert")
    save_extraction(
        db,
        posting_id,
        model="m",
        prompt_version="v",
        facts=None,
        error="from email",
        created_at=AT,
    )
    save_detail(db, posting_id, _alert_detail("the page"), fetched_at=AT)
    detail = db.execute(
        "SELECT origin, text FROM posting_details WHERE posting_id = ?", (posting_id,)
    ).fetchone()
    assert tuple(detail) == ("page", "the page")
    assert db.execute("SELECT count(*) FROM extractions").fetchone()[0] == 0


def test_a_page_over_a_page_keeps_the_extraction(db) -> None:
    upsert_cards(db, [_scraped(5)], seen_on=DAY1, run_id=None)
    posting_id = _posting(db, 5)["id"]
    save_detail(db, posting_id, _alert_detail("page 1"), fetched_at=AT)
    save_extraction(
        db,
        posting_id,
        model="m",
        prompt_version="v",
        facts=None,
        error="x",
        created_at=AT,
    )
    save_detail(db, posting_id, _alert_detail("page 2"), fetched_at=AT)
    assert db.execute("SELECT count(*) FROM extractions").fetchone()[0] == 1


def test_record_sources(db) -> None:
    run_id = start_run(db, started_at=AT)
    record_sources(
        db,
        run_id,
        [
            ("profession", "profession.hu", Terms("forbidden by ÁSZF VI.1", True, "u")),
            ("email", "email alerts", Terms("own inbox", False)),
        ],
    )
    rows = db.execute(
        "SELECT source, display_name, terms_status, forbidden FROM run_sources"
        " WHERE run_id = ? ORDER BY source",
        (run_id,),
    ).fetchall()
    assert [tuple(r) for r in rows] == [
        ("email", "email alerts", "own inbox", 0),
        ("profession", "profession.hu", "forbidden by ÁSZF VI.1", 1),
    ]
