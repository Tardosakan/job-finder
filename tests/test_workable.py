import json
from datetime import date
from pathlib import Path

import pytest
from factories import FakeFetcher

from job_finder.sources import workable
from job_finder.sources.ats import BoardNotFound
from job_finder.sources.places import CardPlace
from job_finder.sources.registry import Board

FIXTURE = Path(__file__).parent / "fixtures" / "ats" / "workable_account.json"
URL = "https://apply.workable.com/api/v1/widget/accounts/example?details=true"
BOARD = Board("workable", "example", None)


def test_cards_from_fixture():
    fetcher = FakeFetcher({URL: (200, FIXTURE.read_text("utf-8"))})
    cards = workable.read_board(fetcher, BOARD).cards
    assert [c.source_id for c in cards] == [
        f"example:AA0000000{n}" for n in range(1, 6)
    ]
    first = cards[0]
    assert first.source == "workable"
    assert first.url == "https://apply.workable.com/j/AA00000001"
    assert first.title == "Project Manager"
    assert first.company == "Example Kft."
    assert first.location == "Budapest, Hungary"
    assert first.categories == ("Delivery",)
    assert first.employment == ("Full-time",)
    assert first.posted_on == date(2026, 10, 1)
    assert first.feed_text == (
        "Run projects for our clients. Office in Budapest.\n3 years of experience"
    )
    assert cards[4].location is None
    assert [c.place for c in cards] == [
        CardPlace(frozenset({"HU"}), "Budapest, Hungary", False),
        CardPlace(frozenset({"AT"}), "Vienna, Austria", False),
        CardPlace(frozenset({"US"}), "New York, United States", True),
        CardPlace(frozenset({"PL", "HU"}), "Warsaw, Poland; Budapest, Hungary", True),
        CardPlace(frozenset(), "", True),
    ]


def test_unknown_board_is_an_error():
    with pytest.raises(BoardNotFound):
        workable.read_board(FakeFetcher({}), BOARD)


def test_odd_date_keeps_the_job():
    data = json.loads(FIXTURE.read_text("utf-8"))
    data["jobs"][0]["published_on"] = "n/a"
    fetcher = FakeFetcher({URL: (200, json.dumps(data))})
    result = workable.read_board(fetcher, BOARD)
    assert result.parse_errors == 0 and result.cards[0].posted_on is None
