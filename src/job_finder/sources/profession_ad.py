"""profession.hu: one ad page, read from its schema.org JobPosting JSON-LD."""

import json
from collections.abc import Iterator
from datetime import date
from typing import Any

from bs4 import BeautifulSoup

from job_finder.sources.base import AdDetail, AdParseError

# JSON-LD keys kept as they are; nested values are mapped in _structured().
_PLAIN_KEYS = (
    "title",
    "experienceRequirements",
    "educationRequirements",
    "occupationalCategory",
    "employmentType",
    "workHours",
    "jobBenefits",
    "jobLocationType",
)


_BLOCK_TAGS = [
    "p", "li", "ul", "ol", "div", "h1", "h2", "h3", "h4", "h5", "h6",
    "tr", "table", "section", "blockquote",
]  # fmt: skip


def parse_ad_page(html: str) -> AdDetail:
    soup = BeautifulSoup(html, "html.parser")
    posting = next(
        (
            item
            for script in soup.find_all("script", type="application/ld+json")
            for item in _items(script.get_text())
            if item.get("@type") == "JobPosting"
        ),
        None,
    )
    if posting is None:
        raise AdParseError("no JobPosting JSON-LD on the page")
    text = _description_text(str(posting.get("description") or ""))
    if not text:
        raise AdParseError("JobPosting has an empty description")
    return AdDetail(
        text=text,
        posted_on=_date(posting.get("datePosted")),
        valid_through=_date(posting.get("validThrough")),
        structured=_structured(posting),
    )


def _items(raw: str) -> Iterator[dict[str, Any]]:
    """Every object in one JSON-LD script: a bare object, a list, or an @graph."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return
    if isinstance(data, dict) and isinstance(data.get("@graph"), list):
        data = data["@graph"]
    for item in data if isinstance(data, list) else [data]:
        if isinstance(item, dict):
            yield item


def _description_text(description: str) -> str:
    soup = BeautifulSoup(description, "html.parser")
    # Section headings come as <p>Feladatok</p> with the items after them, not inside.
    for br in soup.find_all("br"):
        br.replace_with("\n")
    # Block elements start a new line; many ads list their items as <li>.
    for block in soup.find_all(_BLOCK_TAGS):
        block.insert_before("\n")
        block.insert_after("\n")
    lines = (" ".join(line.split()) for line in soup.get_text().splitlines())
    return "\n".join(line for line in lines if line)


def _structured(posting: dict[str, Any]) -> dict[str, str]:
    organization = posting.get("hiringOrganization")
    location = posting.get("jobLocation")
    address = location.get("address") if isinstance(location, dict) else None
    values: dict[str, Any] = {key: posting.get(key) for key in _PLAIN_KEYS}
    if isinstance(organization, dict):
        values["company"] = organization.get("name")
    if isinstance(address, dict):
        values["addressLocality"] = address.get("addressLocality")
        values["addressRegion"] = address.get("addressRegion")
    return {
        key: cleaned
        for key, value in values.items()
        if isinstance(value, str) and (cleaned := " ".join(value.split()))
    }


def _date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None
