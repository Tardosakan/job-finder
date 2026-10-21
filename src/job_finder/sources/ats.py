"""What the job-board (ATS) adapters share: the per-board loop, requests, card fields.

Not an adapter: each ATS is its own module with its own ADAPTER and terms, so each one
can be deleted alone. A board's feed is the ad itself, so no ad page is ever fetched.
"""

import logging
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from typing import Any, NamedTuple, Protocol
from urllib.parse import urlsplit

import httpx

from job_finder.http import FetchError, PoliteFetcher
from job_finder.sources.base import JobCard, SearchOutcome, SourceBlocked
from job_finder.sources.places import CardPlace
from job_finder.sources.registry import BOARDS, Board

log = logging.getLogger(__name__)


class Fetcher(Protocol):
    def get(self, url: str) -> httpx.Response: ...


class BoardNotFound(Exception):
    """HTTP 404: the ATS has no board by that name."""


class BoardUnreadable(ValueError):
    """The board answered, but not with a feed we can read."""


class BoardRead(NamedTuple):
    cards: list[JobCard]
    keyword: str  # the run log's name for this board, e.g. "veeva" or "eu:veeva"
    parse_errors: int = 0  # jobs in the feed that could not be read


ReadBoard = Callable[[Fetcher, Board], BoardRead]


def get(fetcher: Fetcher, url: str, ats: str) -> httpx.Response:
    """A 200 response, or BoardNotFound / SourceBlocked / FetchError."""
    response = fetcher.get(url)
    status = response.status_code
    if status == 404:
        raise BoardNotFound(url)
    if status in (403, 429):
        raise SourceBlocked(ats, status)
    if status != 200:
        raise FetchError(f"{url}: HTTP {status}")
    return response


def get_json(fetcher: Fetcher, url: str, ats: str) -> Any:
    response = get(fetcher, url, ats)
    try:
        return response.json()
    except ValueError as exc:
        raise BoardUnreadable(f"{url}: not JSON") from exc


def parse_date(value: object) -> date | None:
    """A feed's date: ISO text, RFC 822 text (RSS) or epoch milliseconds (Lever).

    None for anything else: an odd date must not cost the job.
    """
    try:
        if isinstance(value, int) and not isinstance(value, bool):
            return datetime.fromtimestamp(value / 1000, UTC).date()
        if isinstance(value, str) and value.strip():
            try:
                return date.fromisoformat(value.strip()[:10])
            except ValueError:
                return parsedate_to_datetime(value).date()
    except (ValueError, TypeError, IndexError, OverflowError, OSError):
        pass
    return None


def job_card(
    board: Board,
    *,
    job_id: str,
    url: str,
    title: str,
    feed_company: str | None,
    place: CardPlace | None,
    categories: Sequence[str | None] = (),
    employment: Sequence[str | None] = (),
    posted_on: date | None,
    feed_text: str | None,
) -> JobCard:
    """A board's job as a card: the fields every ATS fills the same way.

    ValueError for a link that isn't http(s): it is shown on the phone as a link.
    """
    link = urlsplit(url)
    if link.scheme not in ("http", "https") or not link.netloc:
        raise ValueError(f"not a web link: {url!r}")
    return JobCard(
        source=board.ats,
        # Workable shortcodes and Teamtailor guids are unique only per account.
        source_id=f"{board.board}:{job_id}",
        url=url,
        title=" ".join(title.split()),
        company=board.company or feed_company or board.board,
        location=place.text if place and place.text else None,
        categories=tuple(c for c in categories if c),
        requirements=(),
        experience=None,
        salary=None,
        employment=tuple(e for e in employment if e),
        tags=(),
        posted_text=None,
        posted_on=posted_on,
        place=place,
        feed_text=feed_text or None,
    )


class _Counting:
    """Counts one board's requests for the run log (pages_fetched)."""

    def __init__(self, fetcher: Fetcher) -> None:
        self._fetcher = fetcher
        self.requests = 0

    def get(self, url: str) -> httpx.Response:
        self.requests += 1
        return self._fetcher.get(url)


class BoardCollector:
    """One outcome per followed board; runs once per collect, without saved searches."""

    searched = False
    empty_ok = True  # a board between hirings has no jobs; health.quiet_boards judges

    def __init__(
        self,
        name: str,
        boards: Sequence[Board],
        read_board: ReadBoard,
        fetcher: Fetcher,
    ) -> None:
        self.name = name
        self.boards = tuple(boards)
        self._read = read_board
        self._fetcher = fetcher

    def collect(self, searches: Sequence[tuple[str, int]]) -> Iterator[SearchOutcome]:
        for board in self.boards:
            counting = _Counting(self._fetcher)
            try:
                read = self._read(counting, board)
            except BoardNotFound:
                message = f"board '{board.board}' not found on {self.name}"
                yield self._failed(
                    board, counting, error=f"{message}: check sources.toml"
                )
                continue
            except SourceBlocked as exc:
                log.warning("%s refused requests (HTTP %d)", self.name, exc.status_code)
                yield self._failed(board, counting, blocked=exc.status_code)
                return  # stop asking this ATS for the rest of the run
            except (FetchError, BoardUnreadable) as exc:
                yield self._failed(board, counting, error=str(exc))
                continue
            except Exception as exc:
                # A feed change or an odd value must not cost the other boards.
                log.exception("%s board %s crashed", self.name, board.board)
                yield self._failed(
                    board, counting, error=f"crashed: {type(exc).__name__}: {exc}"
                )
                continue
            yield SearchOutcome(
                self.name,
                read.keyword,
                counting.requests,
                read.cards,
                read.parse_errors,
            )

    def _failed(
        self,
        board: Board,
        counting: _Counting,
        *,
        error: str | None = None,
        blocked: int | None = None,
    ) -> SearchOutcome:
        return SearchOutcome(
            self.name,
            board.board,
            counting.requests,
            [],
            0,
            error=error,
            blocked=blocked,
        )


def build(
    name: str, read_board: ReadBoard
) -> Callable[[PoliteFetcher, Mapping[str, Any]], BoardCollector]:
    """An AdapterSpec.build: the boards come from the profiles (registry, BOARDS)."""

    def _build(fetcher: PoliteFetcher, settings: Mapping[str, Any]) -> BoardCollector:
        return BoardCollector(name, settings.get(BOARDS, ()), read_board, fetcher)

    return _build
