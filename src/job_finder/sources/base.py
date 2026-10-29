"""Records shared by every job source."""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol, runtime_checkable

from job_finder.sources.places import CardPlace


@dataclass(frozen=True, slots=True)
class JobCard:
    """One job as shown on a source's search results page."""

    source: str
    source_id: str
    url: str  # canonical: ad URL without query string
    title: str
    company: str | None
    location: str | None
    categories: tuple[str, ...]
    requirements: tuple[str, ...]
    experience: str | None
    salary: str | None
    employment: tuple[str, ...]
    tags: tuple[str, ...]
    posted_text: str | None
    posted_on: date | None
    posted_on_guessed: bool = False  # its year was guessed (profession.hu "Okt 12")
    # From an alert email: fills gaps in a stored posting, never overwrites it.
    from_alert: bool = False
    alert_text: str | None = (
        None  # the email's lines for this job, read by the AI if no page
    )
    place: CardPlace | None = None  # what the source says about where the job is
    feed_text: str | None = None  # the full ad from a feed (ATS boards): no page fetch


@dataclass(frozen=True, slots=True)
class ParsedPage:
    cards: list[JobCard]
    parse_errors: list[str]  # ids (or "?") of cards that could not be parsed


@dataclass(frozen=True, slots=True)
class AlertParse:
    kind: str  # "search" (a saved-search alert) or "top" (the site's recommendations)
    cards: list[JobCard]
    parse_errors: list[str]  # titles (or "?") of jobs that could not be read


@dataclass(frozen=True)
class AlertParser:
    """Reads one site's job-alert emails; found by the email adapter like adapters are."""

    senders: frozenset[str]  # From addresses it reads
    dkim_domain: str  # the domain whose DKIM signature must have passed
    parse: Callable[[str, date], AlertParse]  # (html, received_on)


@dataclass(frozen=True)
class ApplyParser:
    """Reads one site's "your application was sent" emails; found like alert parsers.

    `parse(subject, html)` gives (title, company); None when the email is another kind
    from the same sender; ValueError when it is a confirmation that cannot be read.
    """

    senders: frozenset[str]
    dkim_domain: str
    parse: Callable[[str, str], tuple[str, str] | None]


@dataclass(frozen=True, slots=True)
class Application:
    """A confirmation email: which job someone applied to, and when."""

    to: str  # the address it was sent to, lower case: whose application it is
    title: str
    company: str
    sent_at: datetime


@dataclass(frozen=True, slots=True)
class AdDetail:
    """The full ad, read from its own page."""

    text: str  # description as plain text, one heading or item per line
    posted_on: date | None
    valid_through: date | None
    structured: dict[str, str]  # selected non-empty fields as the site states them


class AdParseError(ValueError):
    """The ad page has no usable job posting."""


class AdGone(Exception):
    """HTTP 404/410: the ad was taken down."""


class SourceBlocked(Exception):
    """The site refused us (403/429); stop querying it for this run."""

    def __init__(
        self, source: str, status_code: int, *, partial: "SearchOutcome | None" = None
    ) -> None:
        super().__init__(f"{source} refused requests (HTTP {status_code})")
        self.source = source
        self.status_code = status_code
        self.partial = partial  # pages read before the refusal, so they are not lost


@dataclass(frozen=True, slots=True)
class SearchOutcome:
    source: str
    keyword: str
    pages_fetched: int
    cards: list[JobCard]
    parse_errors: int
    no_results: bool = False  # first page answered 404
    error: str | None = None  # fetch failure message for this keyword
    blocked: int | None = (
        None  # HTTP status when the site refused us during this search
    )
    # Application confirmations read from the inbox (the email adapter only).
    applications: tuple["Application", ...] = ()


@dataclass(frozen=True, slots=True)
class Terms:
    """What a source's terms say about this kind of access, declared by its adapter."""

    status: str  # e.g. "official API", "own inbox", "forbidden by ÁSZF VI.1"
    forbidden: bool  # off unless sources.toml turns it on explicitly
    url: str | None = None  # where the terms can be read


class Source(Protocol):
    """A site searched keyword by keyword; `keyword.search_each` drives it."""

    name: str

    def search(self, keyword: str, max_pages: int) -> SearchOutcome: ...


@runtime_checkable
class Collector(Protocol):
    """Any adapter: turns its own input (pages, an inbox, an API) into outcomes."""

    name: str

    def collect(self, searches: Sequence[tuple[str, int]]) -> Iterator[SearchOutcome]:
        """One outcome per (keyword, max_pages), in order; refusals set `blocked`."""
        ...


@runtime_checkable
class DetailSource(Protocol):
    name: str

    def fetch_ad(self, url: str) -> AdDetail:
        """Raises AdGone, SourceBlocked, FetchError or AdParseError."""
        ...
