import re
from datetime import date
from pathlib import Path

import pytest
from factories import FakeFetcher

from job_finder.sources import greenhouse
from job_finder.sources.ats import BoardNotFound
from job_finder.sources.places import CardPlace
from job_finder.sources.registry import Board

FIXTURE = Path(__file__).parent / "fixtures" / "ats" / "greenhouse_jobs.json"
URL = "https://boards-api.greenhouse.io/v1/boards/example/jobs?content=true"
BOARD = Board("greenhouse", "example", None)
HTML = re.compile(r"<\w|&\w+;|&#")


def read(board: Board = BOARD):
    return greenhouse.read_board(
        FakeFetcher({URL: (200, FIXTURE.read_text("utf-8"))}), board
    )


def test_cards_from_fixture():
    result = read()
    cards = result.cards
    assert result.keyword == "example"
    assert [c.source_id for c in cards] == [f"example:400000{n}" for n in range(1, 6)]
    assert {c.source for c in cards} == {"greenhouse"}
    first = cards[0]
    assert first.url == "https://job-boards.greenhouse.io/example/jobs/4000001"
    assert first.title == "Customer Support Specialist (German)"
    assert first.company == "Example Kft."
    assert first.location == "Budapest, Hungary"
    assert first.categories == ("Customer Success",)
    assert first.posted_on == date(2026, 9, 1)
    assert first.feed_text == (
        "About the role\nHelp customers by phone & email. Hybrid, two days in the"
        " office.\nFluent German\nGood English"
    )
    assert all(c.feed_text and not HTML.search(c.feed_text) for c in cards)
    assert [c.place for c in cards] == [
        CardPlace(frozenset({"HU"}), "Budapest, Hungary", None),
        CardPlace(frozenset({"AT"}), "Vienna, Austria", None),
        CardPlace(frozenset({"US"}), "Remote - US", True),
        CardPlace(frozenset(), "Remote - EMEA", True),
        CardPlace(frozenset(), "Remote", True),
    ]


def test_company_from_config_wins():
    cards = read(Board("greenhouse", "example", "Shown Name")).cards
    assert {c.company for c in cards} == {"Shown Name"}


def test_unknown_board_is_an_error():
    with pytest.raises(BoardNotFound):
        greenhouse.read_board(FakeFetcher({}), BOARD)
