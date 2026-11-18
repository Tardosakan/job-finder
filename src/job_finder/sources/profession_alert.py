"""profession.hu job-alert emails: the jobs they list, as job cards.

Two kinds arrive at the alerts inbox: a saved-search alert ("15+ új állás <alert name>":
the matches, then a few "Neked ajánlott" jobs) and "TOP 5 állás neked válogatva" (the
site's picks). In both, each job is a block of rows, and each row's icon says what it is.
The cards use source "profession" and the ad id, so they merge with scraped postings.
"""

import logging
import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlsplit

from bs4 import BeautifulSoup, Tag

from job_finder.sources.base import AlertParse, AlertParser, JobCard
from job_finder.sources.places import CardPlace

log = logging.getLogger(__name__)

SOURCE_NAME = "profession"  # the scraper's source name: same postings, no extra dedup
_AD_PATH = re.compile(r"^/allas/([^/]+)")
_TRAILING_ID = re.compile(r"(?:^|-)(\d+)$")
_TITLE_LINKS = 'a.application-position[href*="/allas/"]'  # company links are /allasok/
_ROWS = "td.body3, td.body3bold"
_HU = frozenset({"HU"})


@dataclass(frozen=True, slots=True)
class BlockLine:
    """One row of a job block: its icon's name (e.g. "marker-pin-01") and its text."""

    icon: str | None
    text: str


def ad_id(href: str) -> str | None:
    parts = urlsplit(href)
    # The From line of an email is easy to fake: only profession.hu and its
    # subdomains, over http(s), not a look-alike such as evilprofession.hu.
    host = parts.hostname or ""
    if parts.scheme not in ("http", "https") or not (
        host == "profession.hu" or host.endswith(".profession.hu")
    ):
        return None
    path = _AD_PATH.match(parts.path)
    if path is None:
        return None
    number = _TRAILING_ID.search(path.group(1))
    return number.group(1) if number else None


def canonical_ad_url(href: str) -> str:
    """The ad link without the tracking tail (/click_from_newsletter/...) and query."""
    path = _AD_PATH.match(urlsplit(href).path)
    if path is None:
        raise ValueError(f"not an ad link: {href}")
    return f"https://www.profession.hu/allas/{path.group(1)}"


def parse_alert(html: str, received_on: date) -> AlertParse:
    cards: list[JobCard] = []
    errors: list[str] = []
    seen: set[str] = set()
    kind = "search"
    for block in _job_blocks(html):
        title_link = block.select_one(_TITLE_LINKS)
        assert title_link is not None  # _job_blocks found the block through it
        if "topx" in str(title_link.get("href", "")):
            kind = "top"
        title = _clean(title_link.get_text(" "))
        try:
            card = _card(block, title, received_on)
        except Exception:
            log.warning("could not read alert job %r", title or "?", exc_info=True)
            errors.append(title or "?")
            continue
        if card.source_id not in seen:
            seen.add(card.source_id)
            cards.append(card)
    return AlertParse(kind, cards, errors)


def _job_blocks(html: str) -> list[Tag]:
    """Each job's block: the nearest ancestor of its title link that holds row icons."""
    soup = BeautifulSoup(html, "html.parser")
    blocks: list[Tag] = []
    for link in soup.select(_TITLE_LINKS):
        block = _block_of(link)
        if block is not None and not any(block is b for b in blocks):
            blocks.append(block)
    return blocks


def _block_of(link: Tag) -> Tag | None:
    for node in link.parents:
        if node.find("img", class_="application-icon"):
            return node
    return None


def _lines(block: Tag) -> list[BlockLine]:
    lines = []
    for row in block.select(_ROWS):
        text = _clean(row.get_text(" "))
        if not text:
            continue
        icon = row.find("img", class_="application-icon")
        name = None
        if isinstance(icon, Tag):
            name = str(icon.get("src", "")).rsplit("/", 1)[-1].rsplit(".", 1)[0] or None
        lines.append(BlockLine(name, text))
    return lines


def _card(block: Tag, title: str, received_on: date) -> JobCard:
    if not title:
        raise ValueError("job has an empty title")
    ids = {
        i for a in block.select('a[href*="/allas/"]') if (i := ad_id(str(a["href"])))
    }
    if len(ids) != 1:
        raise ValueError(f"expected one ad id in the block, found {sorted(ids)}")
    (source_id,) = ids
    link = next(a for a in block.select(_TITLE_LINKS) if ad_id(str(a["href"])))
    lines = _lines(block)
    company = next(
        (line.text for line in lines if (line.icon or "").startswith("building")), None
    )
    rest = [line for line in lines if not (line.icon or "").startswith("building")]
    location, salary = _block_fields(rest)
    text = [f"profession.hu állásértesítő, {received_on.isoformat()}", title]
    text += [value for value in (company, location, salary) if value]
    return JobCard(
        source=SOURCE_NAME,
        source_id=source_id,
        url=canonical_ad_url(str(link["href"])),
        title=title,
        company=company,
        location=location,
        categories=(),
        requirements=(),
        experience=None,
        salary=salary,
        employment=(),
        tags=(),
        posted_text=None,
        posted_on=None,
        from_alert=True,
        alert_text="\n".join(text),
        place=CardPlace(_HU, location or "", None),  # a Hungarian site
    )


def _block_fields(lines: list[BlockLine]) -> tuple[str | None, str | None]:
    """(place, salary) from a job block's rows after the title and the company.

    The rows seen so far (icon, text):
      ("marker-pin-01", "Hibrid • 1044 Budapest, Minta utca 2.")   the place
      ("bank-note-02",  "Br. 600e Ft havi bér")                    the job's salary
      (None, "92 jelentkező")                                       applicants: not salary
      (None, "432,5e Ft/hó nettó átlag bérigény")                   what applicants asked
                                                                    for: NOT the salary
    A recommended job ("Neked ajánlott") has no rows at all.
    """
    place: str | None = None
    salary: str | None = None

    for line in lines:
        if line.icon == "marker-pin-01" and place is None:
            place = line.text
        elif line.icon == "bank-note-02" and salary is None:
            salary = line.text

    return place, salary


def _clean(text: str) -> str:
    return " ".join(text.split())


ALERT_PARSER = AlertParser(
    senders=frozenset({"allasertesito@profession.hu"}),
    dkim_domain="profession.hu",
    parse=parse_alert,
)
