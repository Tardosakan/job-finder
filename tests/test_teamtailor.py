from datetime import date
from pathlib import Path

import pytest
from factories import FakeFetcher

from job_finder.sources import teamtailor
from job_finder.sources.ats import BoardNotFound, BoardUnreadable
from job_finder.sources.places import CardPlace
from job_finder.sources.registry import Board

FIXTURE = Path(__file__).parent / "fixtures" / "ats" / "teamtailor_jobs.rss"
BOARD = Board("teamtailor", "example", None)


def url(offset: int) -> str:
    return f"https://example.teamtailor.com/jobs.rss?offset={offset}&per_page=100"


def rss(n: int, start: int = 0) -> str:
    items = "".join(
        f"<item><title>Job {i}</title><description>&lt;p&gt;Text {i}&lt;/p&gt;"
        f"</description><link>https://example.teamtailor.com/jobs/{i}</link>"
        f"<guid>guid-{i}</guid></item>"
        for i in range(start, start + n)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"'
        ' xmlns:tt="https://teamtailor.com/locations"><channel><title>Example</title>'
        f"{items}</channel></rss>"
    )


def test_cards_from_fixture():
    fetcher = FakeFetcher({url(0): (200, FIXTURE.read_text("utf-8"))})
    cards = teamtailor.read_board(fetcher, BOARD).cards
    assert fetcher.requested == [url(0)]  # 5 jobs: one page
    ids = [f"example:00000000-0000-4000-9000-00000000000{n}" for n in range(1, 6)]
    assert [c.source_id for c in cards] == ids
    first = cards[0]
    assert first.source == "teamtailor"
    assert first.url == (
        "https://career.example.com/jobs/1000001-data-engineer-warehouse-analytics"
    )
    assert first.title == "Data Engineer - Warehouse & Analytics"
    assert first.company == "Example Kft."
    assert first.location == "Budapest, Hungary"
    assert first.categories == ("Product Development",)
    assert first.posted_on == date(2026, 8, 5)
    assert first.feed_text == (
        "About the role\nBuild data pipelines & reports. Hybrid in Budapest.\nSQL\nPython"
    )
    assert [c.place for c in cards] == [
        CardPlace(frozenset({"HU"}), "Budapest, Hungary", False),
        CardPlace(frozenset({"SE"}), "Stockholm, Sweden", False),
        CardPlace(frozenset({"US"}), "Remote - US, United States", True),
        CardPlace(frozenset(), "Remote - EMEA", True),
        CardPlace(frozenset(), "", True),
    ]


def test_pages_past_100():
    fetcher = FakeFetcher({url(0): (200, rss(100)), url(100): (200, rss(50, 100))})
    cards = teamtailor.read_board(fetcher, BOARD).cards
    assert fetcher.requested == [url(0), url(100)]
    assert len(cards) == 150 and cards[-1].source_id == "example:guid-149"
    assert cards[0].company == "Example" and cards[0].place is None


def test_entities_are_not_resolved():
    bomb = (
        rss(1)
        .replace("<rss ", '<!DOCTYPE rss [<!ENTITY boom "boom">]><rss ', 1)
        .replace("Job 0", "&boom;")
    )
    with pytest.raises(BoardUnreadable):
        teamtailor.read_board(FakeFetcher({url(0): (200, bomb)}), BOARD)


def test_unknown_board_is_an_error():
    with pytest.raises(BoardNotFound):
        teamtailor.read_board(FakeFetcher({}), BOARD)


def test_a_board_that_ignores_offset_is_read_once():
    fetcher = FakeFetcher({url(0): (200, rss(100)), url(100): (200, rss(100))})
    cards = teamtailor.read_board(fetcher, BOARD).cards
    assert fetcher.requested == [url(0), url(100)]  # page 2 brought nothing new
    assert len(cards) == 100


def test_repeated_page_does_not_count_its_errors_twice():
    broken = rss(100).replace("<guid>guid-0</guid>", "", 1)  # one item can't be read
    fetcher = FakeFetcher({url(0): (200, broken), url(100): (200, broken)})
    result = teamtailor.read_board(fetcher, BOARD)
    assert (len(result.cards), result.parse_errors) == (99, 1)


def test_odd_pubdate_keeps_the_job():
    odd = rss(1).replace("<guid>", "<pubDate>someday</pubDate><guid>", 1)
    result = teamtailor.read_board(FakeFetcher({url(0): (200, odd)}), BOARD)
    assert result.parse_errors == 0 and result.cards[0].posted_on is None
