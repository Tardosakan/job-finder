"""The shared board loop, and the four ATS adapters as the registry sees them."""

import ast
from datetime import date
from pathlib import Path

import pytest
from factories import FakeFetcher, card

from job_finder.http import FetchError
from job_finder.sources.ats import BoardCollector, BoardNotFound, BoardRead
from job_finder.sources.base import Collector, SourceBlocked
from job_finder.sources.registry import Board, available

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "src" / "job_finder" / "sources"
ATS = ("greenhouse", "lever", "workable", "teamtailor")


def reader(script: dict[str, int | Exception]):
    """A read_board that makes one request, then returns n cards or raises."""

    def read(fetcher, board: Board) -> BoardRead:
        fetcher.get(f"https://boards.example/{board.board}")
        result = script[board.board]
        if isinstance(result, Exception):
            raise result
        return BoardRead([card(n) for n in range(result)], board.board)

    return read


def boards(*names: str) -> list[Board]:
    return [Board("lever", n, None) for n in names]


def test_one_outcome_per_board():
    read = reader({"a": 2, "b": BoardNotFound(), "c": FetchError("timeout"), "d": 0})
    collector = BoardCollector(
        "lever", boards("a", "b", "c", "d"), read, FakeFetcher({})
    )
    outcomes = list(collector.collect([]))
    assert [(o.keyword, o.pages_fetched, len(o.cards)) for o in outcomes] == [
        ("a", 1, 2),
        ("b", 1, 0),
        ("c", 1, 0),
        ("d", 1, 0),
    ]
    assert outcomes[1].error == "board 'b' not found on lever: check sources.toml"
    assert outcomes[1].no_results is False
    assert outcomes[2].error == "timeout"
    assert outcomes[0].error is None and outcomes[3].error is None


def test_blocked_stops_the_ats():
    fetcher = FakeFetcher({})
    read = reader({"a": 1, "b": SourceBlocked("lever", 429), "c": 1})
    outcomes = list(
        BoardCollector("lever", boards("a", "b", "c"), read, fetcher).collect([])
    )
    assert [(o.keyword, o.blocked) for o in outcomes] == [("a", None), ("b", 429)]
    assert len(fetcher.requested) == 2  # board c was never asked


def test_collector_runs_without_searches():
    collector = BoardCollector("lever", [], reader({}), FakeFetcher({}))
    assert isinstance(collector, Collector)
    assert collector.searched is False
    assert collector.name == "lever"


@pytest.mark.parametrize(
    ("name", "status", "url_part"),
    [
        ("greenhouse", "official public API", "greenhouse"),
        ("lever", "official public API", "lever"),
        ("workable", "public endpoint (Workable help center)", "workable"),
        ("teamtailor", "official public RSS feed", "teamtailor"),
    ],
)
def test_ats_adapters_are_registered(name, status, url_part):
    spec = available()[name]
    assert spec.terms.status == status
    assert spec.terms.forbidden is False
    assert spec.terms.url and url_part in spec.terms.url
    assert spec.settings == frozenset({"boards"})
    built = spec.build(FakeFetcher({}), {"boards": (Board(name, "x", None),)})  # type: ignore[arg-type]
    assert isinstance(built, BoardCollector) and built.name == name


def _adapter_modules() -> set[str]:
    return {
        p.stem
        for p in SOURCES.glob("*.py")
        if any(
            isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "ADAPTER" for t in n.targets)
            for n in ast.parse(p.read_text(encoding="utf-8")).body
        )
    }


def test_ats_modules_import_no_other_adapter():
    adapters = _adapter_modules()
    assert set(ATS) <= adapters
    offenders = []
    for path in (ROOT / "src" / "job_finder").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
            for name in names:
                module = name.removeprefix("job_finder.sources.")
                if module in set(ATS) and not (
                    path.parent == SOURCES and path.stem == module
                ):
                    offenders.append(f"{path.relative_to(ROOT)} imports {name}")
    assert offenders == []


@pytest.mark.parametrize(
    "link", ["javascript:alert(1)", "data:text/html,x", "//example.com/x", ""]
)
def test_only_web_links_make_cards(link):
    from job_finder.sources.ats import job_card

    with pytest.raises(ValueError):
        job_card(
            Board("lever", "x", None),
            job_id="1",
            url=link,
            title="Job",
            feed_company=None,
            place=None,
            posted_on=None,
            feed_text=None,
        )


def test_an_unexpected_error_costs_only_its_board():
    read = reader({"a": OverflowError("year out of range"), "b": 1})
    outcomes = list(
        BoardCollector("lever", boards("a", "b"), read, FakeFetcher({})).collect([])
    )
    assert [(o.keyword, len(o.cards)) for o in outcomes] == [("a", 0), ("b", 1)]
    assert outcomes[0].error == "crashed: OverflowError: year out of range"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-10-01", date(2026, 10, 1)),
        ("2026-09-01T10:00:00-04:00", date(2026, 9, 1)),
        ("Wed, 05 Aug 2026 12:02:18 +0200", date(2026, 8, 5)),
        ("n/a", None),
        ("", None),
        (None, None),
        (1788000000000, date(2026, 8, 29)),  # Lever: milliseconds
        (10**20, None),
    ],
)
def test_dates_are_read_leniently(value, expected):
    from job_finder.sources.ats import parse_date

    assert parse_date(value) == expected
