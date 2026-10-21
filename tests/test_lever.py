from datetime import date
from pathlib import Path

import pytest
from factories import FakeFetcher

from job_finder.sources import lever
from job_finder.sources.ats import BoardNotFound
from job_finder.sources.places import CardPlace
from job_finder.sources.registry import Board

FIXTURE = Path(__file__).parent / "fixtures" / "ats" / "lever_postings.json"
GLOBAL = "https://api.lever.co/v0/postings/example?mode=json"
EU = "https://api.eu.lever.co/v0/postings/example?mode=json"
BOARD = Board("lever", "example", None)


def test_cards_from_fixture():
    fetcher = FakeFetcher({GLOBAL: (200, FIXTURE.read_text("utf-8"))})
    result = lever.read_board(fetcher, BOARD)
    cards = result.cards
    assert result.keyword == "example"
    assert fetcher.requested == [GLOBAL]
    ids = [f"example:00000000-0000-4000-8000-00000000000{n}" for n in range(1, 6)]
    assert [c.source_id for c in cards] == ids
    first = cards[0]
    assert first.source == "lever"
    assert first.url == f"https://jobs.lever.co/{ids[0].replace(':', '/')}"
    assert first.title == "Associate Consultant"
    assert first.company == "example"  # Lever's feed has no company name
    assert first.location == "Budapest"
    assert first.categories == ("Consulting",)
    assert first.employment == ("Full-time",)
    assert first.posted_on == date(2026, 8, 29)
    assert first.feed_text == (
        "ABOUT THE ROLE\nJoin Example as Associate Consultant.\nWhat you will do:\n"
        "Talk to customers\nWrite & test configurations\nWhat we offer\nA friendly team"
    )
    assert [c.place for c in cards] == [
        CardPlace(frozenset({"HU"}), "Budapest", False),
        CardPlace(frozenset({"DE"}), "Berlin", False),
        CardPlace(frozenset({"US"}), "Remote US", True),
        CardPlace(frozenset(), "Remote - EMEA", True),
        CardPlace(frozenset(), "Remote", True),
    ]


def test_company_from_config_wins():
    fetcher = FakeFetcher({GLOBAL: (200, FIXTURE.read_text("utf-8"))})
    cards = lever.read_board(fetcher, Board("lever", "example", "Example")).cards
    assert {c.company for c in cards} == {"Example"}


def test_eu_fallback_on_404():
    fetcher = FakeFetcher({EU: (200, FIXTURE.read_text("utf-8"))})
    result = lever.read_board(fetcher, BOARD)
    assert fetcher.requested == [GLOBAL, EU]
    assert result.keyword == "eu:example"
    assert len(result.cards) == 5


def test_unknown_board_is_an_error():
    fetcher = FakeFetcher({})
    with pytest.raises(BoardNotFound):
        lever.read_board(fetcher, BOARD)
    assert fetcher.requested == [GLOBAL, EU]
