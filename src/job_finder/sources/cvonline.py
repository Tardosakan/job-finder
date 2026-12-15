"""cvonline.hu: searched by job name; each ad page states a schema.org JobPosting."""

import re
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from job_finder.http import PoliteFetcher
from job_finder.sources.base import JobCard, ParsedPage, Terms
from job_finder.sources.places import CardPlace, countries_in
from job_finder.sources.registry import AdapterSpec
from job_finder.sources.searched import SearchedSite

NAME = "cvonline"
# Job-seeker terms §5.10 (read 2026-12-15): the ads are a protected database, any
# unauthorised use of all or part of it is unlawful. Off unless sources.toml says so.
TERMS = Terms(
    status="forbidden by the terms, 5.10 (protected database)",
    forbidden=True,
    url="https://www.cvonline.hu/hu/allasportal/felhasznalasi-feltetelek",
)
CARDS_PER_PAGE = 20
CRAWL_DELAY_S = 10.0  # robots.txt asks for it
_HOST = "www.cvonline.hu"
_BASE = f"https://{_HOST}"
# /hu/allas/…-123, and the paid kinds: /hu/premium/allas/…, /hu/lite/…, /hu/freemium/…
_AD_PATH = re.compile(r"/hu/(?:[a-z]+/)?allas/[^/]*?(\d+)")
_POST_CODE = re.compile(r"(?:\d{4}\s+)?Magyarország")
_NOTHING_FOUND = "nincs a keresésnek megfelelő álláshirdetés"
_NO_TERM = "Nincs"  # the site's "none" in the list of fields


def search_url(keyword: str, page: int) -> str:
    """The site counts pages from 0; `page` from 1."""
    url = f"{_BASE}/hu/allashirdetesek?search={quote(keyword, safe='')}"
    return url if page == 1 else f"{url}&page={page - 1}"


class CvOnlineSource(SearchedSite):
    name = NAME
    cards_per_page = CARDS_PER_PAGE

    def __init__(self, fetcher: PoliteFetcher) -> None:
        super().__init__(fetcher)
        fetcher.at_least(_HOST, CRAWL_DELAY_S)

    def search_url(self, keyword: str, page: int) -> str:
        return search_url(keyword, page)

    def parse_search_page(self, html: str) -> ParsedPage:
        return parse_search_page(html)

    def says_nothing_found(self, html: str) -> bool:
        text = BeautifulSoup(html, "html.parser").get_text(" ")
        return _NOTHING_FOUND in _clean(text)


def parse_search_page(html: str) -> ParsedPage:
    cards: list[JobCard] = []
    errors: list[str] = []
    for node in BeautifulSoup(html, "html.parser").select("article[id^=node-]"):
        try:
            cards.append(_card(node))
        except ValueError:
            errors.append(str(node.get("id")))
    return ParsedPage(cards, errors)


def _card(node: Tag) -> JobCard:
    link = node.select_one(".node__title a.recruiter-job-link")
    title = _text(link)
    if link is None or not title:
        raise ValueError("no title")
    parts = urlsplit(urljoin(_BASE, str(link.get("href") or "")))
    found = _AD_PATH.fullmatch(parts.path)
    if parts.netloc != _HOST or found is None:
        raise ValueError("not a cvonline.hu ad link")
    stated = _text(node.select_one(".location")) or ""
    day = (_text(node.select_one(".date")) or "").rstrip(", ")
    terms = (_text(node.select_one(".terms")) or "").split("|")
    return JobCard(
        source=NAME,
        source_id=found.group(1),
        url=f"{_BASE}{parts.path}",
        title=title,
        company=_text(node.select_one(".recruiter-company-profile-job-organization")),
        location=_place_text(stated),
        categories=(),
        requirements=(),
        experience=None,
        salary=None,  # the card never states it
        employment=(),
        tags=tuple(t for term in terms if (t := term.strip()) and t != _NO_TERM),
        posted_text=day or None,
        posted_on=_day(day),
        # It lists jobs in Austria too, by name; a place without a country is Hungarian.
        place=CardPlace(countries_in(stated) or frozenset({"HU"}), stated, None),
    )


def _place_text(stated: str) -> str | None:
    """ "Albertirsa, 2730 Magyarország, Pest" is shown as "Albertirsa, Pest"."""
    parts = [p.strip() for p in stated.split(",")]
    kept = [p for p in parts if p and not _POST_CODE.fullmatch(p)]
    return ", ".join(kept) or stated or None


def _day(text: str) -> date | None:
    try:
        return datetime.strptime(text, "%d.%m.%Y").date()
    except ValueError:
        return None


def _text(node: Tag | None) -> str | None:
    return (_clean(node.get_text(" ")) or None) if node is not None else None


def _clean(text: str) -> str:
    return " ".join(text.split())


def _build(fetcher: PoliteFetcher, settings: Mapping[str, Any]) -> CvOnlineSource:
    return CvOnlineSource(fetcher)


ADAPTER = AdapterSpec(name=NAME, display_name="cvonline.hu", terms=TERMS, build=_build)
