"""Himalayas (himalayas.app): remote jobs open to Hungary, searched by job name.

Its free API gives the whole ad. Its entry-level list is mostly paid odd jobs ("SELFIES -
Japan"), so only what the picked jobs' names find is read, AI training gigs left out.
"""

import json
from collections.abc import Mapping
from datetime import UTC, date, datetime
from html import unescape
from typing import Any
from urllib.parse import quote, urlsplit

from job_finder.http import PoliteFetcher
from job_finder.sources.base import JobCard, ParsedPage, Terms
from job_finder.sources.pay import pay_text
from job_finder.sources.places import CardPlace, countries_in
from job_finder.sources.registry import AdapterSpec
from job_finder.sources.searched import KeywordSite
from job_finder.sources.text import html_to_text

NAME = "himalayas"
# §113 (read 2026-12-15): any integration may use it; link to its applicationLink, name
# Himalayas as the source, don't pass the jobs on to other sites.
TERMS = Terms(
    status="official public API", forbidden=False, url="https://himalayas.app/terms#api"
)
CARDS_PER_PAGE = 20
_HOST = "himalayas.app"
_SEARCH = f"https://{_HOST}/jobs/api/search"
WORLDWIDE = "Worldwide"


class HimalayasSource(KeywordSite):
    name = NAME
    cards_per_page = CARDS_PER_PAGE

    def search_url(self, keyword: str, page: int) -> str:
        url = f"{_SEARCH}?q={quote(keyword, safe='')}&country=HU&ai_training=hide"
        return url if page == 1 else f"{url}&page={page}"

    def parse_search_page(self, body: str) -> ParsedPage:
        cards: list[JobCard] = []
        errors: list[str] = []
        jobs = _answer(body).get("jobs")
        for job in jobs if isinstance(jobs, list) else ():
            try:
                cards.append(_card(job))
            except (TypeError, ValueError):
                errors.append("?")
        return ParsedPage(cards, errors)

    def says_nothing_found(self, body: str) -> bool:
        return _answer(body).get("totalCount") == 0


def _answer(body: str) -> dict[str, Any]:
    """{} for anything but a JSON object: reported as a page without jobs."""
    try:
        answer = json.loads(body)
    except ValueError:
        return {}
    return answer if isinstance(answer, dict) else {}


def _card(job: object) -> JobCard:
    if not isinstance(job, dict):
        raise TypeError("not a job")
    title, text = (
        _text(job.get("title")),
        html_to_text(str(job.get("description") or "")),
    )
    url = str(job.get("applicationLink") or "")  # its terms: this link, unchanged
    link = urlsplit(url)
    if not title or not text or (link.scheme, link.netloc) != ("https", _HOST):
        raise ValueError("no title, text or link")
    limits = job.get("locationRestrictions")
    places = [str(p) for p in limits] if isinstance(limits, list) else []
    where = ", ".join(places) or WORLDWIDE
    kind = _text(job.get("employmentType"))
    return JobCard(
        source=NAME,
        source_id=link.path.removeprefix("/companies/"),
        url=url,
        title=title,
        company=_text(job.get("companyName")),
        location=f"Remote, {where}" if len(places) <= 1 else "Remote",
        categories=(),
        requirements=(),
        experience=None,
        salary=pay_text(
            job.get("minSalary"),
            job.get("maxSalary"),
            job.get("currency"),
            job.get("salaryPeriod"),
        ),
        employment=(kind, "Remote") if kind else ("Remote",),
        tags=(),
        posted_text=None,
        posted_on=_day(job.get("pubDate")),
        place=CardPlace(countries_in(where), where, True),
        feed_text=text,
    )


def _day(seconds: object) -> date | None:
    if not isinstance(seconds, int | float):
        return None
    try:
        return datetime.fromtimestamp(seconds, UTC).date()
    except (ValueError, OverflowError, OSError):
        return None


def _text(value: object) -> str | None:
    return (
        (" ".join(unescape(value).split()) or None) if isinstance(value, str) else None
    )


def _build(fetcher: PoliteFetcher, settings: Mapping[str, Any]) -> HimalayasSource:
    return HimalayasSource(fetcher)


ADAPTER = AdapterSpec(name=NAME, display_name="Himalayas", terms=TERMS, build=_build)
