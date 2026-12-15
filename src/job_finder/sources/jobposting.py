"""One ad page, read from its schema.org JobPosting JSON-LD (several sites state it)."""

import json
from collections.abc import Iterator
from datetime import date
from typing import Any

from bs4 import BeautifulSoup

from job_finder.sources.base import AdDetail, AdParseError
from job_finder.sources.text import html_to_text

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
    text = html_to_text(str(posting.get("description") or ""))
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


def _structured(posting: dict[str, Any]) -> dict[str, str]:
    organization = posting.get("hiringOrganization")
    location = posting.get("jobLocation")
    if isinstance(location, list):  # several places: the first one stands for the ad
        location = location[0] if location else None
    address = location.get("address") if isinstance(location, dict) else None
    values: dict[str, Any] = {key: posting.get(key) for key in _PLAIN_KEYS}
    kinds = posting.get("employmentType")
    if isinstance(kinds, list):
        values["employmentType"] = ", ".join(k for k in kinds if isinstance(k, str))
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
