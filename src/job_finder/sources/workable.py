"""Workable job boards, read through the public jobs endpoint its help center offers."""

from datetime import date
from typing import Any

from job_finder.sources import ats
from job_finder.sources.base import JobCard, Terms
from job_finder.sources.places import CardPlace
from job_finder.sources.registry import BOARDS, AdapterSpec, Board
from job_finder.sources.text import html_to_text

NAME = "workable"
TERMS = Terms(
    status="public endpoint (Workable help center)",
    forbidden=False,
    url="https://help.workable.com/",
)
_API = "https://apply.workable.com/api/v1/widget/accounts/{board}?details=true"


def read_board(fetcher: ats.Fetcher, board: Board) -> ats.BoardRead:
    data = ats.get_json(fetcher, _API.format(board=board.board), NAME)
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise ats.BoardUnreadable(f"{NAME}/{board.board}: no jobs list")
    company = data.get("name") if isinstance(data.get("name"), str) else None
    cards: list[JobCard] = []
    errors = 0
    for job in data["jobs"]:
        try:
            cards.append(_card(board, job, company))
        except (KeyError, TypeError, ValueError, AttributeError):
            errors += 1
    return ats.BoardRead(cards, board.board, errors)


def _card(board: Board, job: dict[str, Any], company: str | None) -> JobCard:
    published = job.get("published_on")
    return ats.job_card(
        board,
        job_id=job["shortcode"],
        url=job["url"],
        title=job["title"],
        feed_company=company,
        place=_place(job),
        categories=[job.get("department")],
        employment=[job.get("employment_type")],
        posted_on=date.fromisoformat(published[:10]) if published else None,
        feed_text=html_to_text(job.get("description") or ""),
    )


def _place(job: dict[str, Any]) -> CardPlace:
    shown = [loc for loc in job.get("locations") or [] if not loc.get("hidden")]
    text = "; ".join(
        ", ".join(p for p in (loc.get("city"), loc.get("country")) if p)
        for loc in shown
    )
    codes = frozenset(c for loc in shown if (c := loc.get("countryCode")))
    remote = job.get("telecommuting")
    return CardPlace(codes, text, remote if isinstance(remote, bool) else None)


ADAPTER = AdapterSpec(
    name=NAME,
    display_name="Workable",
    terms=TERMS,
    build=ats.build(NAME, read_board),
    settings=frozenset({BOARDS}),
)
