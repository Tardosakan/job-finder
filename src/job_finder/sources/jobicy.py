"""Jobicy (jobicy.com): remote jobs open to Hungary, all of the last 7 days, whole ads."""

from collections.abc import Iterator, Mapping, Sequence
from datetime import date
from html import unescape
from typing import Any
from urllib.parse import quote, urlsplit

from job_finder.http import FetchError, PoliteFetcher
from job_finder.sources.base import JobCard, SearchOutcome, Terms
from job_finder.sources.pay import pay_text
from job_finder.sources.places import CardPlace, countries_in
from job_finder.sources.registry import AdapterSpec
from job_finder.sources.text import html_to_text

NAME = "jobicy"
# "Fair use" (read 2026-12-15): free to use and store; credit Jobicy, link to its page.
TERMS = Terms(
    status="official public API",
    forbidden=False,
    url="https://jobicy.com/jobs-rss-feed",
)
_LIST = "https://jobicy.com/api/jobs?count=100&geo=hungary"
_HOST = "jobicy.com"
MAX_PAGES = 10  # 2 on 2026-12-15 (139 jobs): a stop if paging ever goes wrong
MAX_PLACE_CHARS = 40  # longer lists of countries are shown as "Remote"


class JobicySource:
    name = NAME
    searched = False  # so few that all are read

    def __init__(self, fetcher: PoliteFetcher) -> None:
        self._fetcher = fetcher

    def collect(self, searches: Sequence[tuple[str, int]]) -> Iterator[SearchOutcome]:
        yield self._read_list()

    def _read_list(self) -> SearchOutcome:
        cards: dict[str, JobCard] = {}
        errors = pages = 0

        def outcome(
            *, error: str | None = None, blocked: int | None = None
        ) -> SearchOutcome:
            return SearchOutcome(
                self.name,
                "HU",
                pages,
                list(cards.values()),
                errors,
                error=error,
                blocked=blocked,
            )

        url = _LIST
        while pages < MAX_PAGES:
            pages += 1
            try:
                response = self._fetcher.get(url)
            except FetchError as exc:
                return outcome(error=str(exc))
            if response.status_code in (403, 429):
                return outcome(blocked=response.status_code)
            if response.status_code != 200:
                return outcome(error=f"unexpected HTTP {response.status_code}")
            try:
                answer = response.json()
                jobs, cursor = answer["jobs"], answer.get("nextCursor")
            except (ValueError, KeyError, TypeError, AttributeError):
                return outcome(error=f"no job list on page {pages}")
            for job in jobs if isinstance(jobs, list) else ():
                try:
                    card = _card(job)
                except (TypeError, ValueError):
                    errors += 1
                else:
                    cards.setdefault(card.source_id, card)
            if not cursor:
                return outcome()
            url = f"{_LIST}&cursor={quote(str(cursor), safe='')}"
        return outcome(error=f"the list did not end in {MAX_PAGES} pages")


def _card(job: object) -> JobCard:
    if not isinstance(job, dict):
        raise TypeError("not a job")
    title = _text(job.get("jobTitle"))
    text = html_to_text(str(job.get("jobDescription") or ""))
    url, job_id = str(job.get("url") or ""), job.get("id")
    link = urlsplit(url)
    if (link.scheme, link.netloc) != ("https", _HOST) or not (
        title and text and job_id
    ):
        raise ValueError("no id, title, text or link")
    where = _text(job.get("jobGeo")) or ""  # "Europe", "Anywhere", "Austria, Hungary"
    short = where and len(where) <= MAX_PLACE_CHARS
    return JobCard(
        source=NAME,
        source_id=str(job_id),
        url=url,
        title=title,
        company=_text(job.get("companyName")),
        location=f"Remote, {where}" if short else "Remote",
        categories=(),
        requirements=(),
        experience=None,  # its level is unreliable: a junior job was "Director"
        salary=pay_text(
            job.get("salaryMin"),
            job.get("salaryMax"),
            job.get("salaryCurrency"),
            job.get("salaryPeriod"),
        ),
        employment=(*_texts(job.get("jobType")), "Remote"),
        tags=_texts(job.get("jobIndustry")),
        posted_text=None,
        posted_on=_day(job.get("pubDate")),
        place=CardPlace(countries_in(where), where, True),
        feed_text=text,
    )


def _day(value: object) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _texts(values: object) -> tuple[str, ...]:
    items = values if isinstance(values, list) else []
    return tuple(text for item in items if (text := _text(item)))


def _text(value: object) -> str | None:
    return (
        (" ".join(unescape(value).split()) or None) if isinstance(value, str) else None
    )


def _build(fetcher: PoliteFetcher, settings: Mapping[str, Any]) -> JobicySource:
    return JobicySource(fetcher)


ADAPTER = AdapterSpec(name=NAME, display_name="Jobicy", terms=TERMS, build=_build)
