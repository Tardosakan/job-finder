"""Lever job boards, read through the public Postings API (global, then EU)."""

from datetime import UTC, datetime
from typing import Any

from job_finder.sources import ats
from job_finder.sources.base import JobCard, Terms
from job_finder.sources.places import CardPlace
from job_finder.sources.registry import BOARDS, AdapterSpec, Board
from job_finder.sources.text import html_to_text

NAME = "lever"
TERMS = Terms(
    status="official public API",
    forbidden=False,
    url="https://github.com/lever/postings-api",
)
_API = "https://api.lever.co/v0/postings/{board}?mode=json"
_EU_API = "https://api.eu.lever.co/v0/postings/{board}?mode=json"
_REMOTE = {"remote": True, "onsite": False, "hybrid": False}


def read_board(fetcher: ats.Fetcher, board: Board) -> ats.BoardRead:
    # EU accounts live on their own host; the run log shows which one answered.
    try:
        data, keyword = (
            ats.get_json(fetcher, _API.format(board=board.board), NAME),
            board.board,
        )
    except ats.BoardNotFound:
        data = ats.get_json(fetcher, _EU_API.format(board=board.board), NAME)
        keyword = f"eu:{board.board}"
    if not isinstance(data, list):
        raise ats.BoardUnreadable(f"{NAME}/{keyword}: no postings list")
    cards: list[JobCard] = []
    errors = 0
    for posting in data:
        try:
            cards.append(_card(board, posting))
        except (KeyError, TypeError, ValueError, AttributeError):
            errors += 1
    return ats.BoardRead(cards, keyword, errors)


def _card(board: Board, posting: dict[str, Any]) -> JobCard:
    categories = posting.get("categories") or {}
    created = posting.get("createdAt")
    return ats.job_card(
        board,
        job_id=posting["id"],
        url=posting["hostedUrl"],
        title=posting["text"],
        feed_company=None,  # the feed doesn't name the company
        place=_place(posting, categories),
        categories=[categories.get("team"), categories.get("department")],
        employment=[categories.get("commitment")],
        posted_on=(
            datetime.fromtimestamp(created / 1000, UTC).date()
            if isinstance(created, int)
            else None
        ),
        feed_text=_text(posting),
    )


def _place(posting: dict[str, Any], categories: dict[str, Any]) -> CardPlace:
    places = categories.get("allLocations") or [categories.get("location")]
    text = "; ".join(p.strip() for p in places if isinstance(p, str) and p.strip())
    country = posting.get("country")
    return CardPlace(
        frozenset({country}) if isinstance(country, str) and country else frozenset(),
        text,
        _REMOTE.get(posting.get("workplaceType") or ""),
    )


def _text(posting: dict[str, Any]) -> str:
    """The description, each list's heading and items, then the closing part."""
    parts = [posting.get("descriptionPlain") or ""]
    for item in posting.get("lists") or []:
        parts += [item.get("text") or "", html_to_text(item.get("content") or "")]
    parts.append(posting.get("additionalPlain") or "")
    lines = (" ".join(line.split()) for part in parts for line in part.splitlines())
    return "\n".join(line for line in lines if line)


ADAPTER = AdapterSpec(
    name=NAME,
    display_name="Lever",
    terms=TERMS,
    build=ats.build(NAME, read_board),
    settings=frozenset({BOARDS}),
)
