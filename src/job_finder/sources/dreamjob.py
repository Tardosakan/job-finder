"""dreamjob.hu: searched by job name; each ad page states a schema.org JobPosting."""

import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from job_finder.http import PoliteFetcher
from job_finder.sources.base import JobCard, ParsedPage, Terms
from job_finder.sources.places import CardPlace
from job_finder.sources.registry import AdapterSpec
from job_finder.sources.searched import SearchedSite

NAME = "dreamjob"
# ÁSZF (read 2026-12-15): "nem alkalmaz automatizált scraping, robot vagy bot eszközöket
# a portál tartalmának legyűjtésére". Off unless sources.toml says otherwise.
TERMS = Terms(
    status="forbidden by ÁSZF (no scraping or bots)",
    forbidden=True,
    url="https://www.dreamjob.hu/aszf",
)
CARDS_PER_PAGE = 20
_BASE = "https://www.dreamjob.hu"
_HOSTS = ("www.dreamjob.hu", "dreamjob.hu")
_AD_PATH = "/allasok/"
_HU = frozenset({"HU"})
_NOTHING_FOUND = re.compile(r"Keresési eredmények:\s*0\s*állás")
_EMPLOYMENT = frozenset(
    {
        "teljes munkaidő",
        "részmunkaidő",
        "diákmunka",
        "gyakornok",
        "freelance",
        "full-time",
        "part-time",
    }
)
_PAY = re.compile(r"\d\s*M?Ft", re.IGNORECASE)
_AMOUNT = re.compile(r"(\d+(?:[ .]\d{3})*(?:,\d+)?)\s*(M?)", re.IGNORECASE)
MIN_PAY_FT = 1000  # less is a typing mistake, even for an hour ("365 Ft+/hó")
MIN_MONTHLY_FT = 50_000  # less "a month" is hourly pay the site labels wrongly
MAX_PLACE_CHARS = 80  # longer is page text that slipped into the field


def search_url(keyword: str, page: int) -> str:
    url = f"{_BASE}/allasok?q={quote(keyword, safe='')}"
    return url if page == 1 else f"{url}&oldal={page}"


class DreamJobSource(SearchedSite):
    name = NAME
    cards_per_page = CARDS_PER_PAGE

    def search_url(self, keyword: str, page: int) -> str:
        return search_url(keyword, page)

    def parse_search_page(self, html: str) -> ParsedPage:
        return parse_search_page(html)

    def says_nothing_found(self, html: str) -> bool:
        return _says_nothing_found(html)


def parse_search_page(html: str) -> ParsedPage:
    cards: list[JobCard] = []
    errors: list[str] = []
    for node in BeautifulSoup(html, "html.parser").select("a.sp-list-job-card"):
        try:
            cards.append(_card(node))
        except ValueError:
            errors.append(str(node.get("href") or "?"))
    return ParsedPage(cards, errors)


def _says_nothing_found(html: str) -> bool:
    """The site's own "0 állás"; without it an empty page is a layout change."""
    text = BeautifulSoup(html, "html.parser").get_text(" ")
    return _NOTHING_FOUND.search(_clean(text)) is not None


def _card(node: Tag) -> JobCard:
    parts = urlsplit(urljoin(_BASE, str(node.get("href") or "")))
    slug = parts.path.removeprefix(_AD_PATH)
    if parts.netloc not in _HOSTS or not parts.path.startswith(_AD_PATH) or not slug:
        raise ValueError("not a dreamjob.hu ad link")
    heading = node.select_one(".sp-list-job-title")
    title = _text(heading)
    if heading is None or not title:
        raise ValueError("no title")
    company = location = None
    facts = heading.find_next_sibling("div")
    for span in facts.find_all("span", recursive=False) if facts else ():
        if "helyszin=" in str(span.get("onclick") or ""):
            location = _text(span)
        elif company is None:
            company = _text(span)
    if location and len(location) > MAX_PLACE_CHARS:
        location = None
    chips = _chips(node)
    pay = [c for c in chips if _PAY.search(c)]
    employment = tuple(c for c in chips if c.casefold() in _EMPLOYMENT)
    return JobCard(
        source=NAME,
        source_id=slug,
        url=f"{_BASE}{parts.path}",
        title=title,
        company=company,
        location=location,
        categories=(),
        requirements=(),
        experience=None,
        salary=next((s for c in pay if (s := _pay_text(c))), None),
        employment=employment,
        tags=tuple(c for c in chips if c not in pay and c not in employment),
        posted_text=None,
        posted_on=None,  # the card says when it was updated; the ad page has the date
        place=CardPlace(_HU, location or "", None),  # a Hungarian site
    )


def _chips(node: Tag) -> list[str]:
    """The labels under the title block: employment, pay, field, in no fixed order."""
    inner = node.select_one(".sp-list-job-inner")
    blocks = inner.find_all("div", recursive=False) if inner else []
    if not blocks:
        return []
    rows = blocks[-1].find_all("div", recursive=False)
    spans = [s for row in rows[1:] for s in row.find_all("span", recursive=False)]
    return [text for span in spans if (text := _text(span))]


def _pay_text(chip: str) -> str | None:
    """The pay in the words profession.hu uses, which the app reads as numbers:
    "800 000 Ft – 1 Mft/hó" becomes "800 000 - 1 000 000 Ft havi"."""
    found = _AMOUNT.findall(chip)
    # "1,2 – 1,5 Mft": the M after the last figure counts for a small first one too.
    millions = bool(found) and found[-1][1] != ""
    amounts: list[int] = []
    for digits, unit in found:
        value = float(re.sub(r"[ .]", "", digits).replace(",", "."))
        in_millions = unit != "" or (millions and value < 100)
        amounts.append(round(value * 1_000_000 if in_millions else value))
    if not 1 <= len(amounts) <= 2 or max(amounts) < MIN_PAY_FT:
        return None
    words = chip.casefold()
    basis = "Br. " if "brut" in words else "Nettó " if "nett" in words else ""
    per = ""
    if "óra" in words:
        per = "/óra"
    elif "/hó" in words.replace(" ", "") and min(amounts) >= MIN_MONTHLY_FT:
        per = " havi"
    figures = " - ".join(f"{a:,}".replace(",", " ") for a in amounts)
    return f"{basis}{figures} Ft{per}"


def _text(node: Tag | None) -> str | None:
    return (_clean(node.get_text(" ")) or None) if node is not None else None


def _clean(text: str) -> str:
    return " ".join(text.split())


def _build(fetcher: PoliteFetcher, settings: Mapping[str, Any]) -> DreamJobSource:
    return DreamJobSource(fetcher)


ADAPTER = AdapterSpec(name=NAME, display_name="dreamjob.hu", terms=TERMS, build=_build)
