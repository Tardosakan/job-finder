"""Records shared by every job source."""

from dataclasses import dataclass
from datetime import date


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


@dataclass(frozen=True, slots=True)
class ParsedPage:
    cards: list[JobCard]
    parse_errors: list[str]  # ids (or "?") of cards that could not be parsed
