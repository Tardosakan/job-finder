"""Job sites searched by job name: paging, refusals, ad pages (not an adapter)."""

from abc import ABC, abstractmethod
from collections.abc import Iterator, Sequence

from job_finder.http import FetchError, PoliteFetcher
from job_finder.sources.base import (
    AdDetail,
    AdGone,
    JobCard,
    ParsedPage,
    SearchOutcome,
    SourceBlocked,
)
from job_finder.sources.jobposting import parse_ad_page
from job_finder.sources.keyword import search_each

_BLOCKED_STATUSES = (403, 429)
_GONE_STATUSES = (404, 410)


class KeywordSite(ABC):
    """Paging and refusals; a site states its links and how its result page reads."""

    name: str
    cards_per_page: int
    job_names = True  # searched by the names of the jobs picked in My searches

    def __init__(self, fetcher: PoliteFetcher) -> None:
        self._fetcher = fetcher

    @abstractmethod
    def search_url(self, keyword: str, page: int) -> str:
        """The result page's address; `page` counts from 1."""

    @abstractmethod
    def parse_search_page(self, body: str) -> ParsedPage: ...

    @abstractmethod
    def says_nothing_found(self, body: str) -> bool:
        """The site's own "no results"; without it an empty page is a layout change."""

    def collect(self, searches: Sequence[tuple[str, int]]) -> Iterator[SearchOutcome]:
        yield from search_each(self, searches)

    def search(self, keyword: str, max_pages: int) -> SearchOutcome:
        cards: dict[str, JobCard] = {}
        errors = pages = 0

        def outcome(
            *, error: str | None = None, no_results: bool = False
        ) -> SearchOutcome:
            return SearchOutcome(
                self.name,
                keyword,
                pages,
                list(cards.values()),
                errors,
                no_results=no_results,
                error=error,
            )

        for page in range(1, max_pages + 1):
            try:
                response = self._fetcher.get(self.search_url(keyword, page))
            except FetchError as exc:
                return outcome(error=str(exc))
            if response.status_code in _BLOCKED_STATUSES:
                raise SourceBlocked(self.name, response.status_code, partial=outcome())
            pages += 1
            if response.status_code != 200:
                return outcome(
                    error=f"unexpected HTTP {response.status_code} on page {page}"
                )
            parsed = self.parse_search_page(response.text)
            errors += len(parsed.parse_errors)
            for card in parsed.cards:
                cards.setdefault(card.source_id, card)
            on_page = len(parsed.cards) + len(parsed.parse_errors)
            if page == 1 and on_page == 0:
                return outcome(no_results=self.says_nothing_found(response.text))
            if on_page < self.cards_per_page:
                break
        return outcome()


class SearchedSite(KeywordSite):
    """A site whose ad pages state a JobPosting."""

    def fetch_ad(self, url: str) -> AdDetail:
        response = self._fetcher.get(url)
        if response.status_code in _BLOCKED_STATUSES:
            raise SourceBlocked(self.name, response.status_code)
        if response.status_code in _GONE_STATUSES:
            raise AdGone(url)
        if response.status_code != 200:
            raise FetchError(f"{url}: unexpected HTTP {response.status_code}")
        return parse_ad_page(response.text)
