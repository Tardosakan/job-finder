"""profession.hu: search result fetching and parsing."""

import logging
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import date, timedelta
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

from bs4 import BeautifulSoup, Tag

from job_finder.http import FetchError, PoliteFetcher
from job_finder.sources.base import (
    AdDetail,
    AdGone,
    JobCard,
    ParsedPage,
    SearchOutcome,
    SourceBlocked,
    Terms,
)
from job_finder.sources.keyword import search_each
from job_finder.sources.places import CardPlace
from job_finder.sources.profession_ad import parse_ad_page
from job_finder.sources.registry import AdapterSpec

log = logging.getLogger(__name__)

SOURCE_NAME = "profession"
# Felhasználási Feltételek in force from 2026-04-24, VI.1: no robots or scripts for
# systematic copying or data mining, "kifejezetten tiltja ... (data scraping)", unless a
# separate licence allows it. Off unless sources.toml says otherwise: docs/roadmap.md §4.
TERMS = Terms(
    status="forbidden by ÁSZF VI.1",
    forbidden=True,
    url="https://www.profession.hu/hu/ff/contract/10113",
)
CARDS_PER_PAGE = 20
_HU = frozenset({"HU"})

_CARD_ID_PREFIX = "detailed-job-card-"
_MONTHS = {
    "január": 1,
    "február": 2,
    "március": 3,
    "április": 4,
    "május": 5,
    "június": 6,
    "július": 7,
    "augusztus": 8,
    "szeptember": 9,
    "október": 10,
    "november": 11,
    "december": 12,
}
_MONTH_DAY = re.compile(r"^(\w+)\s+(\d{1,2})\.?$")
_BLOCKED_STATUSES = (403, 429)
_GONE_STATUSES = (404, 410)
_LISTING_PATH = "/allasok/"  # search listings; ads live under /allas/
_WORD = re.compile(r"[^\W\d_]{2,}")  # two or more letters in a row


def search_url(keyword: str, page: int) -> str:
    return f"https://www.profession.hu/allasok/{page},0,0,{quote(keyword, safe='')}"


class ProfessionSource:
    name = SOURCE_NAME

    def __init__(
        self, fetcher: PoliteFetcher, *, today: Callable[[], date] = date.today
    ) -> None:
        self._fetcher = fetcher
        self._today = today

    def collect(self, searches: Sequence[tuple[str, int]]) -> Iterator[SearchOutcome]:
        yield from search_each(self, searches)

    def search(self, keyword: str, max_pages: int) -> SearchOutcome:
        cards: dict[str, JobCard] = {}
        parse_errors = 0
        pages_fetched = 0
        for page in range(1, max_pages + 1):
            try:
                response = self._fetcher.get(search_url(keyword, page))
            except FetchError as exc:
                return SearchOutcome(
                    self.name,
                    keyword,
                    pages_fetched,
                    list(cards.values()),
                    parse_errors,
                    error=str(exc),
                )
            pages_fetched += 1
            if response.status_code in _BLOCKED_STATUSES:
                partial = SearchOutcome(
                    self.name,
                    keyword,
                    pages_fetched - 1,
                    list(cards.values()),
                    parse_errors,
                )
                raise SourceBlocked(self.name, response.status_code, partial=partial)
            if response.status_code == 404:
                # profession.hu answers a search without results with 404.
                return SearchOutcome(
                    self.name,
                    keyword,
                    pages_fetched,
                    list(cards.values()),
                    parse_errors,
                    no_results=page == 1,
                )
            if response.status_code != 200:
                return SearchOutcome(
                    self.name,
                    keyword,
                    pages_fetched,
                    list(cards.values()),
                    parse_errors,
                    error=f"unexpected HTTP {response.status_code} on page {page}",
                )
            parsed = parse_search_page(response.text, today=self._today())
            parse_errors += len(parsed.parse_errors)
            for card in parsed.cards:
                cards.setdefault(card.source_id, card)
            if len(parsed.cards) + len(parsed.parse_errors) < CARDS_PER_PAGE:
                break
        return SearchOutcome(
            self.name, keyword, pages_fetched, list(cards.values()), parse_errors
        )

    def fetch_ad(self, url: str) -> AdDetail:
        response = self._fetcher.get(url)
        if response.status_code in _BLOCKED_STATUSES:
            raise SourceBlocked(self.name, response.status_code)
        if response.status_code in _GONE_STATUSES:
            raise AdGone(url)
        if response.status_code != 200:
            raise FetchError(f"{url}: unexpected HTTP {response.status_code}")
        if response.url.path.startswith(_LISTING_PATH):
            # An expired ad answers 301 to a category listing, with no "expired" text.
            raise AdGone(url)
        return parse_ad_page(response.text)


def parse_search_page(html: str, *, today: date) -> ParsedPage:
    soup = BeautifulSoup(html, "html.parser")
    cards: list[JobCard] = []
    errors: list[str] = []
    for node in soup.select("div.dsx-job-card-basic[data-card-id]"):
        card_id = str(node["data-card-id"]).removeprefix(_CARD_ID_PREFIX)
        try:
            cards.append(_parse_card(node, card_id, today=today))
        except Exception:
            log.warning(
                "could not parse profession card %s", card_id or "?", exc_info=True
            )
            errors.append(card_id or "?")
    return ParsedPage(cards, errors)


def parse_posted_date(text: str, *, today: date) -> date | None:
    text = _clean(text)
    word = text.split(" ", 1)[0].casefold()
    if word == "ma":
        return today
    if word == "tegnap":
        return today - timedelta(days=1)
    match = _MONTH_DAY.match(text)
    if not match or match.group(1).casefold() not in _MONTHS:
        return None
    month, day = _MONTHS[match.group(1).casefold()], int(match.group(2))
    return _infer_year(month, day, today=today)


def _infer_year(month: int, day: int, *, today: date) -> date | None:
    """Most recent date with this month/day that is not after `today`.

    Impossible dates return None. That includes 29 February outside a leap year:
    ads rarely stay up a year, and a missing date is safer than a wrong one.
    """
    try:
        candidate = date(today.year, month, day)
    except ValueError:
        return None
    if candidate > today:
        try:
            candidate = date(today.year - 1, month, day)
        except ValueError:
            return None
    return candidate


def _parse_card(node: Tag, card_id: str, *, today: date) -> JobCard:
    if not card_id.isdigit():
        raise ValueError(f"unexpected card id {card_id!r}")
    link = node.select_one("h2 a[href]")
    if link is None:
        raise ValueError("card has no title link")
    title = _clean(link.get_text(" "))
    if not title:
        raise ValueError("card has an empty title")

    posted_text = _field_text(node, card_id, "start-date")
    if posted_text is not None:
        posted_text = posted_text.removeprefix("feladva:").strip() or None
    requirements = _bullets(_field_text(node, card_id, "requirements"))
    location = _location(node, card_id) or _location_from_id(link)

    return JobCard(
        source=SOURCE_NAME,
        source_id=card_id,
        url=_canonical_url(str(link["href"])),
        title=title,
        company=_company(node),
        location=location,
        categories=tuple(
            value
            for key in ("data-category1", "data-category2")
            if (value := _clean(str(link.get(key) or "")))
        ),
        requirements=requirements,
        experience=next(
            (
                r
                for r in requirements
                if "tapasztalat" in r or r.startswith("Pályakezdő")
            ),
            None,
        ),
        salary=_field_text(node, card_id, "salary"),
        employment=_bullets(_field_text(node, card_id, "classificationType")),
        tags=_bullets(_field_text(node, card_id, "techStacks")),
        posted_text=posted_text,
        posted_on=parse_posted_date(posted_text, today=today) if posted_text else None,
        place=CardPlace(_HU, location or "", None),  # a Hungarian site
    )


def _company(node: Tag) -> str | None:
    span = node.select_one('span[aria-label="Hirdető cég"]')
    if span is None:
        return None
    # Only the span's own text: the nested rating span ("3,9") is not part of the name.
    own_text = "".join(s for s in span.find_all(string=True, recursive=False))
    return _clean(own_text) or None


def _location(node: Tag, card_id: str) -> str | None:
    item = node.find(id=f"{_CARD_ID_PREFIX}{card_id}-details-location")
    if not isinstance(item, Tag):
        return None
    strong = item.find("strong")
    text = _clean((strong or item).get_text(" "))
    # Some cards show only the country prefix ("H-") when postcode and city are empty.
    return text if _WORD.search(text) else None


def _location_from_id(link: Tag) -> str | None:
    """Settlement (or county) from data-location-id, e.g. "Veszprém_megye,_Tihany"."""
    location_id = str(link.get("data-location-id") or "")
    parts = [_clean(part.replace("_", " ")) for part in location_id.split(",")]
    parts = [part for part in parts if part]
    return parts[-1] if parts else None


def _field_text(node: Tag, card_id: str, field: str) -> str | None:
    element = node.find(id=f"{_CARD_ID_PREFIX}{card_id}-details-{field}")
    if not isinstance(element, Tag):
        return None
    return _clean(element.get_text(" ")) or None


def _bullets(text: str | None) -> tuple[str, ...]:
    if not text:
        return ()
    return tuple(part for raw in text.split("•") if (part := _clean(raw)))


def _canonical_url(href: str) -> str:
    parts = urlsplit(href)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _clean(text: str) -> str:
    return " ".join(text.split())


def _build(fetcher: PoliteFetcher, settings: Mapping[str, Any]) -> ProfessionSource:
    return ProfessionSource(fetcher)


ADAPTER = AdapterSpec(
    name=SOURCE_NAME, display_name="profession.hu", terms=TERMS, build=_build
)
