"""Teamtailor job boards, read through each career site's official RSS feed."""

from xml.etree.ElementTree import Element

import defusedxml.ElementTree as SafeET
from defusedxml import DefusedXmlException

from job_finder.sources import ats
from job_finder.sources.base import JobCard, Terms
from job_finder.sources.places import CardPlace, countries_in
from job_finder.sources.registry import BOARDS, AdapterSpec, Board
from job_finder.sources.text import html_to_text

NAME = "teamtailor"
TERMS = Terms(
    status="official public RSS feed",
    forbidden=False,
    url="https://support.teamtailor.com/en/articles/11171756-rss-feed-how-to-guide",
)
_FEED = "https://{board}.teamtailor.com/jobs.rss?offset={offset}&per_page={per_page}"
_PER_PAGE = 100
_MAX_PAGES = 50  # 5,000 jobs: far past any board followed here
_TT = "{https://teamtailor.com/locations}"
# Hybrid and "temporarily remote" jobs still have an office to go to.
_REMOTE = {"fully": True, "none": False, "hybrid": False, "temporary": False}


def read_board(fetcher: ats.Fetcher, board: Board) -> ats.BoardRead:
    cards: dict[str, JobCard] = {}
    errors = 0
    for page in range(_MAX_PAGES):
        url = _FEED.format(
            board=board.board, offset=page * _PER_PAGE, per_page=_PER_PAGE
        )
        channel = _channel(ats.get(fetcher, url, NAME).text, url)
        items = channel.findall("item")
        before, page_errors = len(cards), 0
        for item in items:
            try:
                card = _card(board, item, channel.findtext("title"))
            except (KeyError, TypeError, ValueError, AttributeError):
                page_errors += 1
                continue
            cards.setdefault(card.source_id, card)
        # A short page is the last; one with nothing new means `offset` was ignored,
        # so it was page 1 again and its errors are already counted.
        if len(cards) == before and page > 0:
            break
        errors += page_errors
        if len(items) < _PER_PAGE:
            break
    return ats.BoardRead(list(cards.values()), board.board, errors)


def _channel(xml: str, url: str) -> Element:
    # Untrusted XML: defusedxml refuses entity declarations and external references.
    try:
        root = SafeET.fromstring(xml)
    except (DefusedXmlException, SafeET.ParseError) as exc:
        raise ats.BoardUnreadable(f"{url}: {type(exc).__name__}") from exc
    channel = root.find("channel")
    if channel is None:
        raise ats.BoardUnreadable(f"{url}: no RSS channel")
    return channel


def _card(board: Board, item: Element, company: str | None) -> JobCard:
    def text(tag: str) -> str:
        return (item.findtext(tag) or "").strip()

    if not (text("guid") and text("link") and text("title")):
        raise ValueError("item without guid, link or title")
    return ats.job_card(
        board,
        job_id=text("guid"),
        url=text("link"),
        title=text("title"),
        feed_company=company.strip() if company else None,
        place=_place(item, text("remoteStatus")),
        categories=[text(f"{_TT}department")],
        posted_on=ats.parse_date(text("pubDate")),
        feed_text=html_to_text(text("description")),
    )


def _place(item: Element, remote_status: str) -> CardPlace | None:
    locations = item.findall(f"{_TT}locations/{_TT}location")
    if not locations and not remote_status:
        return None  # the feed says nothing about the place
    texts, countries = [], set[str]()
    for location in locations:
        parts = [
            (location.findtext(f"{_TT}{tag}") or "").strip()
            for tag in ("name", "city", "country")
        ]
        texts.append(", ".join(dict.fromkeys(p for p in parts if p)))
        countries |= countries_in(parts[2])
    return CardPlace(
        frozenset(countries),
        "; ".join(t for t in texts if t),
        _REMOTE.get(remote_status),
    )


ADAPTER = AdapterSpec(
    name=NAME,
    display_name="Teamtailor",
    terms=TERMS,
    build=ats.build(NAME, read_board),
    settings=frozenset({BOARDS}),
)
