"""Dev Radar (devradar.hu): every IT job in Hungary, from its interface for programs.

The interface is MCP: JSON-RPC calls by POST, the answer JSON text inside the result. The
site's pages are never read. Design: docs/superpowers/specs/2026-12-15-devradar-source-design.md
"""

import json
import re
from collections.abc import Iterator, Mapping, Sequence
from typing import Any
from urllib.parse import urlsplit

from job_finder.http import FetchError, PoliteFetcher
from job_finder.sources.base import (
    AdDetail,
    AdGone,
    AdParseError,
    JobCard,
    SearchOutcome,
    SourceBlocked,
    Terms,
)
from job_finder.sources.places import CardPlace
from job_finder.sources.registry import AdapterSpec
from job_finder.sources.text import html_to_text

NAME = "devradar"
# §7 (in force from 2026-07-10, read 2026-12-15): commercial bulk extraction needs
# permission; the interface itself is public, with no key.
TERMS = Terms(
    status="official public interface (personal use)",
    forbidden=False,
    url="https://devradar.hu/mcp/connect",
)
ENDPOINT = "https://devradar.hu/mcp"
COUNTRY = "HU"
PAGE_SIZE = 25  # the most it gives
MAX_PAGES = 60  # twice the list of 2026-12-15: a stop if paging ever goes wrong
_AD_PATH = re.compile(r"/job/(\d+)(?:/[^/]*)?")
_NO_SUCH_JOB = "nincs ilyen"
_PERIODS = {"monthly": " havi", "hourly": "/óra", "yearly": " éves"}
_WORK_MODES = {"remote": "Remote", "hybrid": "Hybrid"}


class DevRadarSource:
    name = NAME
    searched = False  # its search is loose ("support" is 487 of 750): all jobs are read

    def __init__(self, fetcher: PoliteFetcher) -> None:
        self._fetcher = fetcher

    def collect(self, searches: Sequence[tuple[str, int]]) -> Iterator[SearchOutcome]:
        yield self._read_list()

    def _read_list(self) -> SearchOutcome:
        cards: dict[str, JobCard] = {}
        errors = pages = offset = 0

        def outcome(
            *, error: str | None = None, blocked: int | None = None
        ) -> SearchOutcome:
            return SearchOutcome(
                self.name,
                COUNTRY,
                pages,
                list(cards.values()),
                errors,
                error=error,
                blocked=blocked,
            )

        while pages < MAX_PAGES:
            pages += 1
            asked = {"country": [COUNTRY], "limit": PAGE_SIZE, "offset": offset}
            try:
                answer = self._call("search_jobs", asked)
            except SourceBlocked as exc:
                return outcome(blocked=exc.status_code)
            except FetchError as exc:
                return outcome(error=str(exc))
            jobs, following = answer.get("jobs"), answer.get("next_offset")
            if not isinstance(jobs, list):
                return outcome(error=f"no job list on page {pages}")
            for job in jobs:
                try:
                    card = _card(job)
                except (TypeError, ValueError):
                    errors += 1
                else:
                    cards.setdefault(card.source_id, card)
            if following is None:
                return outcome()
            if not isinstance(following, int) or following <= offset:
                return outcome(error=f"page {pages} names no next page: {following!r}")
            offset = following
        return outcome(error=f"the list did not end in {MAX_PAGES} pages")

    def fetch_ad(self, url: str) -> AdDetail:
        answer = self._call("job_details", {"id": _job_id(url)})
        if problem := answer.get("error"):
            if _NO_SUCH_JOB in str(problem).casefold():
                raise AdGone(url)
            raise FetchError(f"{url}: {problem}")
        text = html_to_text(str(answer.get("description") or ""))
        if not text:
            raise AdParseError("the job has no description")
        return AdDetail(text=text, posted_on=None, valid_through=None, structured={})

    def _call(self, tool: str, arguments: Mapping[str, object]) -> dict[str, Any]:
        response = self._fetcher.post(
            ENDPOINT,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": tool, "arguments": arguments},
            },
        )
        if response.status_code in (403, 429):
            raise SourceBlocked(self.name, response.status_code)
        if response.status_code != 200:
            raise FetchError(f"{tool}: unexpected HTTP {response.status_code}")
        try:
            result = response.json()["result"]
            text = result["content"][0]["text"]
            if result.get("isError"):
                raise FetchError(f"{tool}: {str(text)[:200]}")
            answer = json.loads(text)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise FetchError(f"{tool}: unexpected answer") from exc
        if not isinstance(answer, dict):
            raise FetchError(f"{tool}: unexpected answer")
        return answer


def _job_id(url: str) -> int:
    parts = urlsplit(url)
    found = _AD_PATH.fullmatch(parts.path)
    if (parts.scheme, parts.netloc) != ("https", "devradar.hu") or found is None:
        raise ValueError(f"not a Dev Radar job link: {url!r}")
    return int(found.group(1))


def _card(job: object) -> JobCard:
    if not isinstance(job, dict):
        raise TypeError("not a job")
    title, url = _text(job.get("title")), str(job.get("url") or "")
    if title is None:
        raise ValueError("no title")
    job_id = _job_id(url)
    if job_id != job.get("id"):
        raise ValueError("the link is another job's")
    mode = _WORK_MODES.get(str(job.get("remote")))
    city = _text(job.get("city"))
    if city and ";" in city:
        city = None  # a list of countries, cut off midway
    skills = job.get("skills")
    return JobCard(
        source=NAME,
        source_id=str(job_id),
        url=url,
        title=title,
        company=_text(job.get("company")),
        location=city or ("Remote" if mode == "Remote" else None),
        categories=(),
        requirements=(),
        experience=None,
        salary=_pay_text(job.get("salary")),
        employment=(mode,) if mode else (),
        tags=tuple(str(s) for s in skills) if isinstance(skills, list) else (),
        posted_text=None,
        posted_on=None,  # not stated: the app shows when it was first seen
        place=CardPlace(
            frozenset({COUNTRY}), city or "", True if mode == "Remote" else None
        ),
    )


def _pay_text(salary: object) -> str | None:
    """The pay in the words profession.hu uses, which the app reads as numbers. A yearly
    figure in forints becomes a monthly one, so it compares with the others."""
    if not isinstance(salary, dict):
        return None
    stated = (salary.get("min"), salary.get("max"))
    amounts = [a for a in stated if isinstance(a, int | float) and a > 0]
    if not amounts:
        return None
    currency, period = str(salary.get("currency") or ""), str(salary.get("period"))
    if currency == "HUF":
        currency = "Ft"
        if period == "yearly":
            amounts, period = [round(a / 12, -3) for a in amounts], "monthly"
    figures = " - ".join(
        f"{round(a):,}".replace(",", " ") for a in dict.fromkeys(amounts)
    )
    return f"{figures} {currency}{_PERIODS.get(period, '')}"


def _text(value: object) -> str | None:
    return (" ".join(value.split()) or None) if isinstance(value, str) else None


def _build(fetcher: PoliteFetcher, settings: Mapping[str, Any]) -> DevRadarSource:
    return DevRadarSource(fetcher)


ADAPTER = AdapterSpec(name=NAME, display_name="Dev Radar", terms=TERMS, build=_build)
