"""Drive a keyword-searched source: one search per saved keyword, stop when refused."""

import logging
from collections.abc import Iterator, Sequence

from job_finder.sources.base import SearchOutcome, Source, SourceBlocked

log = logging.getLogger(__name__)

SKIPPED_BLOCKED = "skipped: source blocked earlier in this run"


def search_each(
    source: Source, searches: Sequence[tuple[str, int]]
) -> Iterator[SearchOutcome]:
    blocked = False
    for keyword, max_pages in searches:
        if blocked:
            yield SearchOutcome(source.name, keyword, 0, [], 0, error=SKIPPED_BLOCKED)
            continue
        outcome = _search(source, keyword, max_pages)
        blocked = outcome.blocked is not None
        yield outcome


def _search(source: Source, keyword: str, max_pages: int) -> SearchOutcome:
    try:
        return source.search(keyword, max_pages)
    except SourceBlocked as exc:
        log.warning("%s blocked us with HTTP %d", source.name, exc.status_code)
        error = f"blocked (HTTP {exc.status_code})"
        if exc.partial is not None:
            return SearchOutcome(
                source.name,
                keyword,
                exc.partial.pages_fetched + 1,  # + the refused request
                exc.partial.cards,
                exc.partial.parse_errors,
                error=error,
                blocked=exc.status_code,
            )
        return SearchOutcome(
            source.name, keyword, 1, [], 0, error=error, blocked=exc.status_code
        )
    except Exception as exc:
        # One broken search (odd HTML, a parser bug) must not cost the other searches.
        log.exception("%s %r crashed", source.name, keyword)
        return SearchOutcome(
            source.name,
            keyword,
            0,
            [],
            0,
            error=f"crashed: {type(exc).__name__}: {exc}",
        )
