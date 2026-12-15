import json
from datetime import date
from pathlib import Path

import pytest

from job_finder.sources.base import AdParseError
from job_finder.sources.jobposting import parse_ad_page

FIXTURES = Path(__file__).parent / "fixtures" / "profession"


def fixture_ad():
    return parse_ad_page((FIXTURES / "ad_page.html").read_text("utf-8"))


def page(*scripts: str) -> str:
    body = "".join(f'<script type="application/ld+json">{s}</script>' for s in scripts)
    return f"<html><head>{body}</head><body></body></html>"


def posting(**fields) -> dict:
    return {
        "@type": "JobPosting",
        "description": "<p>Feladatok</p>Tesztelés.",
        **fields,
    }


def test_section_headings_are_own_lines():
    lines = fixture_ad().text.splitlines()
    for heading in ("Feladatok", "Amit kérünk", "Előnyt jelent"):
        assert heading in lines


def test_items_are_own_lines():
    lines = fixture_ad().text.splitlines()
    assert "Linux alapismeretek;" in lines
    assert "Felsőfokú végzettség;" in lines  # split at <br>
    assert "ITIL-ismeretek." in lines
    assert "" not in lines


def test_dates():
    ad = fixture_ad()
    assert ad.posted_on == date(2026, 10, 15)
    assert ad.valid_through == date(2026, 11, 15)


def test_bad_date_is_none():
    ad = parse_ad_page(page(json.dumps(posting(datePosted="tegnap"))))
    assert ad.posted_on is None
    assert ad.valid_through is None


def test_structured_fields():
    structured = fixture_ad().structured
    assert structured["experienceRequirements"] == "1-3 év tapasztalat"
    assert structured["company"] == "Példa Kft."
    assert structured["addressLocality"] == "Budapest"
    assert structured["title"] == "Rendszergazda"
    assert "employmentType" not in structured  # empty strings are dropped
    assert "description" not in structured


def test_plain_object_and_list_forms():
    as_object = parse_ad_page(page(json.dumps(posting())))
    as_list = parse_ad_page(page(json.dumps([{"@type": "WebPage"}, posting()])))
    assert as_object.text == as_list.text == "Feladatok\nTesztelés."


def test_page_without_jobposting_raises():
    html = (FIXTURES / "ad_page_no_jsonld.html").read_text("utf-8")
    with pytest.raises(AdParseError):
        parse_ad_page(html)


def test_empty_description_raises():
    with pytest.raises(AdParseError):
        parse_ad_page(page(json.dumps(posting(description=""))))


def test_broken_json_is_skipped():
    ad = parse_ad_page(page("{not json", json.dumps(posting())))
    assert ad.text == "Feladatok\nTesztelés."


def test_list_items_are_own_lines():
    # Seen live: many ads list items as <li>, which were glued together
    # ("feldolgozásaFirst level support").
    description = (
        "<p>Főbb feladatok:</p><ul><li>Bejelentések feldolgozása</li>"
        "<li>First level support</li></ul><div>JIRA kezelése</div><h3>Elvárások</h3>"
        "<ol><li>Angol nyelvtudás</li></ol>"
    )
    ad = parse_ad_page(page(json.dumps(posting(description=description))))
    assert ad.text.splitlines() == [
        "Főbb feladatok:",
        "Bejelentések feldolgozása",
        "First level support",
        "JIRA kezelése",
        "Elvárások",
        "Angol nyelvtudás",
    ]


def test_inline_tags_do_not_split_words():
    description = "<p>Linux <strong>és</strong> Win<em>dows</em> ismeret</p>"
    ad = parse_ad_page(page(json.dumps(posting(description=description))))
    assert ad.text == "Linux és Windows ismeret"


def test_lists_of_places_and_employment_types():
    where = [
        {"@type": "Place", "address": {"addressLocality": "Budapest"}},
        {"@type": "Place", "address": {"addressLocality": "Pécs"}},
    ]
    ad = parse_ad_page(
        page(
            json.dumps(posting(jobLocation=where, employmentType=["FULL_TIME", "TEMP"]))
        )
    )
    assert ad.structured["addressLocality"] == "Budapest"  # the first one
    assert ad.structured["employmentType"] == "FULL_TIME, TEMP"
