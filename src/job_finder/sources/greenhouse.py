"""Greenhouse job boards, read through the public Job Board API."""

import html
from datetime import date
from typing import Any

from job_finder.sources import ats
from job_finder.sources.base import JobCard, Terms
from job_finder.sources.places import CardPlace, countries_in, mentions
from job_finder.sources.registry import BOARDS, AdapterSpec, Board
from job_finder.sources.text import html_to_text

NAME = "greenhouse"
TERMS = Terms(
    status="official public API",
    forbidden=False,
    url="https://developers.greenhouse.io/job-board.html",
)
_API = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"


def read_board(fetcher: ats.Fetcher, board: Board) -> ats.BoardRead:
    data = ats.get_json(fetcher, _API.format(board=board.board), NAME)
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise ats.BoardUnreadable(f"{NAME}/{board.board}: no jobs list")
    cards: list[JobCard] = []
    errors = 0
    for job in data["jobs"]:
        try:
            cards.append(_card(board, job))
        except (KeyError, TypeError, ValueError, AttributeError):
            errors += 1
    return ats.BoardRead(cards, board.board, errors)


def _card(board: Board, job: dict[str, Any]) -> JobCard:
    return ats.job_card(
        board,
        job_id=str(job["id"]),
        url=job["absolute_url"],
        title=job["title"],
        feed_company=job.get("company_name"),
        place=_place(job),
        categories=[d.get("name") for d in job.get("departments") or []],
        posted_on=_date(job.get("first_published")),
        # `content` is HTML with its entities escaped once more.
        feed_text=html_to_text(html.unescape(job.get("content") or "")),
    )


def _place(job: dict[str, Any]) -> CardPlace:
    """Greenhouse states the place only as text, so the countries are read from it."""
    names = [(job.get("location") or {}).get("name")]
    names += [o.get("location") for o in job.get("offices") or []]
    text = "; ".join(dict.fromkeys(n.strip() for n in names if n and n.strip()))
    return CardPlace(
        countries_in(text), text, True if mentions(text, ["remote"]) else None
    )


def _date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


ADAPTER = AdapterSpec(
    name=NAME,
    display_name="Greenhouse",
    terms=TERMS,
    build=ats.build(NAME, read_board),
    settings=frozenset({BOARDS}),
)
