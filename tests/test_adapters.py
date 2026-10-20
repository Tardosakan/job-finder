from collections.abc import Iterator, Sequence
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from factories import card

from job_finder.db.searches import add_search, ensure_default_profile
from job_finder.http import PoliteFetcher, make_client
from job_finder.pipeline import run_collect
from job_finder.sources.base import Collector, SearchOutcome, SourceBlocked
from job_finder.sources.keyword import SKIPPED_BLOCKED, search_each
from job_finder.sources.profession import ProfessionSource

BUDAPEST = timezone(timedelta(hours=2))


def NOW() -> datetime:
    return datetime(2026, 10, 20, 7, 0, tzinfo=BUDAPEST)


class SearchOnly:
    name = "profession"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def search(self, keyword: str, max_pages: int) -> SearchOutcome:
        self.calls.append(keyword)
        if keyword == "a":
            raise SourceBlocked("profession", 403)
        return SearchOutcome("profession", keyword, 1, [card(1)], 0)


class FakeCollector:
    def __init__(self, name: str, ids: list[int], *, crash: bool = False) -> None:
        self.name = name
        self.ids = ids
        self.crash = crash
        self.calls: list[list[tuple[str, int]]] = []

    def collect(self, searches: Sequence[tuple[str, int]]) -> Iterator[SearchOutcome]:
        self.calls.append(list(searches))
        if self.crash:
            raise ConnectionError("mailbox gone")
        for keyword, _ in searches:
            cards = [replace(card(n), source=self.name) for n in self.ids]
            yield SearchOutcome(self.name, keyword, 1, cards, 0)


def add(db, source: str, *keywords: str) -> None:
    pid = ensure_default_profile(db)
    for kw in keywords:
        add_search(db, pid, kw, source=source)
    db.commit()


def test_search_each_skips_after_block():
    source = SearchOnly()
    outcomes = list(search_each(source, [("a", 2), ("b", 2)]))
    assert source.calls == ["a"]
    assert [(o.keyword, o.blocked, o.error) for o in outcomes] == [
        ("a", 403, "blocked (HTTP 403)"),
        ("b", None, SKIPPED_BLOCKED),
    ]


def test_collector_is_used_when_present(db):
    add(db, "alerts", "x", "y")
    fake = FakeCollector("alerts", [1, 2])
    report = run_collect(db, {"alerts": fake}, now=NOW)
    assert fake.calls == [[("x", 2), ("y", 2)]]
    assert report.new_postings == 2
    assert report.status == "ok"


def test_crashing_collector_does_not_stop_other_sources(db):
    add(db, "alerts", "x")
    add(db, "boards", "y")
    report = run_collect(
        db,
        {
            "alerts": FakeCollector("alerts", [1], crash=True),
            "boards": FakeCollector("boards", [2]),
        },
        now=NOW,
    )
    assert report.new_postings == 1
    assert report.outcomes[0].error == "crashed: ConnectionError: mailbox gone"
    assert report.status in ("warning", "failed")


def test_searches_of_an_off_source_are_left_out(db):
    add(db, "profession", "helpdesk")
    add(db, "alerts", "x")
    off = SearchOnly()
    report = run_collect(
        db,
        {"profession": off, "alerts": FakeCollector("alerts", [1])},
        now=NOW,
        off={"profession"},
    )
    assert off.calls == []
    assert [o.source for o in report.outcomes] == ["alerts"]


def test_profession_source_is_a_collector():
    fetcher = PoliteFetcher(make_client(), min_interval=5.0, retry_wait=1.0)
    assert isinstance(ProfessionSource(fetcher), Collector)
