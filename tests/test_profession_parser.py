from datetime import date
from pathlib import Path

import pytest

from job_finder.sources.base import JobCard, ParsedPage
from job_finder.sources.posted_dates import parse_posted_date
from job_finder.sources.profession import parse_search_page

FIXTURE = Path(__file__).parent / "fixtures" / "profession" / "search_page.html"
TODAY = date(2026, 10, 17)


def cards_by_id() -> dict[str, JobCard]:
    page = parse_search_page(FIXTURE.read_text("utf-8"), today=TODAY)
    return {card.source_id: card for card in page.cards}


def test_parses_valid_cards_only():
    page = parse_search_page(FIXTURE.read_text("utf-8"), today=TODAY)
    assert [c.source_id for c in page.cards] == ["3000001", "3000002", "3000003"]


def test_card_fields_as_shown():
    a = cards_by_id()["3000001"]
    assert a.source == "profession"
    assert a.url == (
        "https://www.profession.hu/allas/"
        "it-helpdesk-munkatars-pelda-informatika-kft-budapest-3000001"
    )
    assert a.title == "IT Helpdesk munkatárs"
    assert a.company == "Példa Informatika Kft."  # rating "3,9" excluded
    assert a.location == "Budapest XIII.kerület"
    assert a.categories == ("IT üzemeltetés, Telekommunikáció", "IT support, Helpdesk")
    assert a.requirements == ("1-3 év tapasztalat", "Nem kell nyelvtudás")
    assert a.experience == "1-3 év tapasztalat"
    assert a.employment == (
        "Teljes munkaidő",
        "Kötött munkarend",
        "Alkalmazotti jogviszony",
    )
    assert a.tags == ("MS OFFICE", "WINDOWS")
    assert a.salary is None
    assert a.posted_text == "Szeptember 30."
    assert a.posted_on == date(2026, 9, 30)
    assert a.posted_on_guessed  # no year on the card


def test_optional_fields_missing_or_present():
    b = cards_by_id()["3000002"]
    assert b.salary == "Br. 600e - 700e Ft havi bér"
    assert b.tags == ()
    assert b.categories == (
        "IT üzemeltetés, Telekommunikáció",
    )  # empty category2 dropped
    assert b.experience == "Nem kell tapasztalat"
    assert b.posted_on == date(2026, 10, 16)  # "Tegnap 02:19"
    assert not b.posted_on_guessed  # "yesterday" is exact
    assert cards_by_id()["3000003"].experience == "Pályakezdő/friss diplomás"


def test_malformed_card_counted_not_fatal():
    page = parse_search_page(FIXTURE.read_text("utf-8"), today=TODAY)
    assert page.parse_errors == ["3000004"]  # template card is not an error


def test_page_without_cards():
    html = "<html><body>nincs találat</body></html>"
    assert parse_search_page(html, today=TODAY) == ParsedPage([], [])


@pytest.mark.parametrize(
    ("text", "today", "expected"),
    [
        ("Szeptember 30.", date(2026, 10, 17), date(2026, 9, 30)),
        ("December 30.", date(2027, 1, 2), date(2026, 12, 30)),  # year rollover
        (
            "December 30.",
            date(2026, 10, 17),
            date(2025, 12, 30),
        ),  # future month → last year
        ("Október 17.", date(2026, 10, 17), date(2026, 10, 17)),
        ("Tegnap 02:19", date(2026, 3, 1), date(2026, 2, 28)),
        ("Ma 08:15", date(2026, 10, 17), date(2026, 10, 17)),
        ("Február 29.", date(2027, 3, 1), None),  # no 29 Feb in 2027 → no guess
        ("Február 29.", date(2028, 3, 1), date(2028, 2, 29)),
        ("valami más", date(2026, 10, 17), None),
    ],
)
def test_posted_date(text: str, today: date, expected: date | None):
    assert parse_posted_date(text, today=today) == expected


LOCATION_FIXTURE = (
    Path(__file__).parent / "fixtures" / "profession" / "location_cards.html"
)


def location_of(card_id: str) -> str | None:
    page = parse_search_page(LOCATION_FIXTURE.read_text("utf-8"), today=TODAY)
    assert page.parse_errors == []
    return {c.source_id: c for c in page.cards}[card_id].location


def test_placeholder_location_falls_back_to_settlement():
    # Real card shows "H-"; data-location-id="Veszprém_megye,_Tihany"
    assert location_of("3100001") == "Tihany"


def test_missing_location_falls_back_to_settlement():
    # Real card has no location element; data-location-id="Hajdú-Bihar_megye,_Debrecen"
    assert location_of("3100002") == "Debrecen"


def test_missing_location_with_county_only():
    # Real card has no location element; data-location-id="Pest_megye"
    assert location_of("3100003") == "Pest megye"


def test_shown_location_is_kept():
    assert cards_by_id()["3000001"].location == "Budapest XIII.kerület"
