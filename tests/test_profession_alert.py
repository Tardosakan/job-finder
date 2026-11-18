"""profession.hu alert emails -> job cards (fixtures: tests/fixtures/alerts/)."""

import email
from datetime import date
from email import policy
from pathlib import Path

import pytest

from job_finder.sources.profession_alert import (
    ALERT_PARSER,
    BlockLine,
    _block_fields,
    ad_id,
    canonical_ad_url,
    parse_alert,
)

FIXTURES = Path(__file__).parent / "fixtures" / "alerts"
RECEIVED = date(2026, 10, 17)


def _html(name: str) -> str:
    message = email.message_from_bytes(
        (FIXTURES / name).read_bytes(), policy=policy.default
    )
    body = message.get_body(("html",))
    assert body is not None
    return body.get_content()


def _cards(name: str) -> dict[str, object]:
    return {c.source_id: c for c in parse_alert(_html(name), RECEIVED).cards}


def test_parser_claims_the_alert_sender() -> None:
    assert ALERT_PARSER.senders == frozenset({"allasertesito@profession.hu"})
    assert ALERT_PARSER.dkim_domain == "profession.hu"


def test_search_alert_gives_matches_and_recommendations() -> None:
    parsed = parse_alert(_html("search_alert.eml"), RECEIVED)
    assert parsed.kind == "search"
    assert parsed.parse_errors == []
    assert [(c.source_id, c.title) for c in parsed.cards] == [
        ("3100001", "Diákmunka - IT ügyfélszolgálat"),
        ("3100002", "Helpdesk munkatárs"),
        ("3100003", "IT support munkatárs"),
        ("3100004", "L1 rendszertámogató"),
        ("3100005", "Ügyfélszolgálati munkatárs"),
        ("3100006", "Rendszergazda"),
    ]
    first = parsed.cards[0]
    assert first.source == "profession"
    assert first.company == "Példa Iskolaszövetkezet"
    assert first.from_alert is True
    assert first.url == (
        "https://www.profession.hu/allas/"
        "diakmunka-it-ugyfelszolgalat-pelda-iskolaszovetkezet-budapest-3100001"
    )
    assert (first.categories, first.requirements, first.employment, first.tags) == (
        (),
        (),
        (),
        (),
    )
    assert (first.experience, first.posted_text, first.posted_on) == (None, None, None)


def test_top5_alert() -> None:
    parsed = parse_alert(_html("top5.eml"), RECEIVED)
    assert parsed.kind == "top"
    assert parsed.parse_errors == []
    assert [(c.source_id, c.company) for c in parsed.cards] == [
        ("3100011", "Példa Solutions Kft"),
        ("3100012", "Teszt Call Center Kft."),
        ("3100013", "Minta Internet Kft."),
    ]
    assert parsed.cards[1].url == "https://www.profession.hu/allas/3100012"


@pytest.mark.parametrize(
    ("href", "expected_id", "expected_url"),
    [
        (
            (
                "https://www.profession.hu/allas/it-support-pelda-kft-budapest-3100003"
                "/click_from_newsletter/TOKEN/2026-10-17?utm_content=allas3"
            ),
            "3100003",
            "https://www.profession.hu/allas/it-support-pelda-kft-budapest-3100003",
        ),
        (
            "https://www.profession.hu/allas/3100002?utm_content=allas2&s_login_id=0",
            "3100002",
            "https://www.profession.hu/allas/3100002",
        ),
        (
            "https://www.profession.hu/allas/l-2-szintu-it-support-minta-kft-3100013?x=1",
            "3100013",
            "https://www.profession.hu/allas/l-2-szintu-it-support-minta-kft-3100013",
        ),
    ],
)
def test_ad_id_and_url(href: str, expected_id: str, expected_url: str) -> None:
    assert ad_id(href) == expected_id
    assert canonical_ad_url(href) == expected_url


@pytest.mark.parametrize(
    "href",
    [
        "https://www.profession.hu/allasok/pelda-kft/1,0,0,0,0,0,0,0,0,0,1",
        "https://www.profession.hu/allas/no-id-here",
        "https://example.com/allas/x-3100001",
        # Only profession.hu itself and its subdomains: a spoofed alert email must not
        # make the collector fetch a look-alike host.
        "https://evilprofession.hu/allas/x-3100001",
        "http://www.profession.hu.example.com/allas/x-3100001",
        "javascript://profession.hu/allas/x-3100001",
        "https://www.profession.hu/premiumelofizetes?s_login_id=0",
    ],
)
def test_links_that_are_not_ads_have_no_id(href: str) -> None:
    assert ad_id(href) is None


def test_one_card_per_ad_despite_several_links() -> None:
    ids = [c.source_id for c in parse_alert(_html("search_alert.eml"), RECEIVED).cards]
    assert len(ids) == len(set(ids))


def test_lines_given_to_block_fields_carry_their_icon() -> None:
    # What _block_fields sees for the promoted ad (no salary, applicants' data only).
    from job_finder.sources.profession_alert import _job_blocks, _lines

    blocks = _job_blocks(_html("search_alert.eml"))
    assert _lines(blocks[1])[1:] == [
        BlockLine("marker-pin-01", "1111 Budapest, Példa út 1."),
        BlockLine(None, "12 jelentkező"),
        BlockLine(None, "450e Ft/hó nettó átlag bérigény"),
    ]


def test_block_fields_place_and_salary_from_the_fixtures() -> None:
    cards = _cards("search_alert.eml") | _cards("top5.eml")

    def fields(i: str) -> tuple[object, object]:
        card = cards[i]
        return card.location, card.salary  # type: ignore[attr-defined]

    assert fields("3100001") == ("Budapest 4. ker.", "Br. 2 200 Ft/óra bér")
    assert fields("3100002") == ("1111 Budapest, Példa út 1.", None)
    assert fields("3100003") == (
        "Hibrid • 1044 Budapest, Minta utca 2.",
        "Nettó 400e - 600e Ft havi bér",
    )
    assert fields("3100004") == (
        "2120 Dunakeszi, Teszt utca 30.",
        "Br. 520e Ft havi bér",
    )
    assert fields("3100005") == (None, None)  # recommended: title and company only
    assert fields("3100012") == (
        "Hibrid • 3525 Miskolc, Példa utca",
        "Br. 600e Ft havi bér",
    )


def test_block_fields_drop_applicants_and_their_expected_pay() -> None:
    lines = [
        BlockLine("marker-pin-01", "Budapest, XIII. kerület"),
        BlockLine("bank-note-02", "Nettó 350e Ft havi bér"),
        BlockLine(None, "72 jelentkező"),
        BlockLine(None, "430,5e Ft/hó nettó átlag bérigény"),
    ]
    assert _block_fields(lines) == ("Budapest, XIII. kerület", "Nettó 350e Ft havi bér")


def test_block_fields_expected_pay_alone_is_no_salary() -> None:
    lines = [
        BlockLine("marker-pin-01", "1123 Budapest, Győri út 20."),
        BlockLine(None, "57 jelentkező"),
        BlockLine(None, "489,5e Ft/hó nettó átlag bérigény"),
    ]
    assert _block_fields(lines) == ("1123 Budapest, Győri út 20.", None)


def test_block_fields_of_a_recommendation_are_empty() -> None:
    assert _block_fields([]) == (None, None)


def test_alert_text_has_the_job_and_not_the_alert_filters() -> None:
    card = parse_alert(_html("search_alert.eml"), RECEIVED).cards[0]
    assert card.alert_text is not None
    text = card.alert_text
    assert text.splitlines()[0] == "profession.hu állásértesítő, 2026-10-17"
    assert "Diákmunka - IT ügyfélszolgálat" in text
    assert "Példa Iskolaszövetkezet" in text
    for alert_filter in ("Angol", "Középiskola", "Pályakezdő", "Naponta"):
        assert alert_filter not in text


def test_broken_block_is_a_parse_error_not_a_crash() -> None:
    html = """<table><tr><td><b><a class="application-position"
      href="https://www.profession.hu/allas/no-id-here">Rossz hirdetés</a></b></td></tr>
      <tr><td class="body3"><img class="application-icon" src="x/building-04.png">
      Példa Kft.</td></tr></table>"""
    parsed = parse_alert(html, RECEIVED)
    assert parsed.cards == []
    assert parsed.parse_errors == ["Rossz hirdetés"]


def test_email_without_jobs_gives_nothing() -> None:
    parsed = parse_alert("<html><body><p>Kedves Teszt!</p></body></html>", RECEIVED)
    assert (parsed.cards, parsed.parse_errors) == ([], [])
