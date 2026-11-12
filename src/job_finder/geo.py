"""Straight-line km from home to a job's town (docs/plan-distance-sort.md).

The towns are every Hungarian settlement, from `data/hu_towns.csv` (KSH names, GeoNames
coordinates; `scripts/build_towns.py`). Nothing is looked up outside. Web-safe: the web
app imports this module, so it stays free of AI, PDF and worker code.
"""

import csv
import math
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from job_finder.extract.facts import Place, normalise_county

TOWNS_CSV = Path(__file__).parent / "data" / "hu_towns.csv"
EARTH_KM = 6371.0

# "2040 Budaörs", "H-2040 Budaörs", "HU-2040 Budaörs", "Budaörs 2040".
_POSTCODE = re.compile(r"^(?:HU?-\s*)?\d{4}\s+|\s+\d{4}$", re.IGNORECASE)
# "XI. kerület", "XI. ker.", "11. kerület": a Budapest district, never a county.
_DISTRICT = re.compile(
    r"\s*,?\s*(?:[IVXLC]+|\d{1,2})\.?\s*ker(?:ület|\.)?\s*$", re.IGNORECASE
)


@dataclass(frozen=True, slots=True)
class Town:
    name: str
    county: str
    lat: float
    lon: float


def fold(text: str) -> str:
    """Lower case without accents: "Székesfehérvár" → "szekesfehervar"."""
    plain = unicodedata.normalize("NFKD", text)
    return "".join(c for c in plain if not unicodedata.combining(c)).casefold()


def _county_key(county: str) -> str:
    # "Csongrád megye" (the old name) and "Csongrád-Csanád" are the same county; every
    # county's first part before a hyphen is its own.
    return fold(normalise_county(county)).split("-")[0].strip()


@cache
def _towns() -> tuple[dict[str, list[Town]], dict[str, list[Town]]]:
    """(exact name in lower case → towns, accentless name → towns)."""
    exact: dict[str, list[Town]] = {}
    folded: dict[str, list[Town]] = {}
    with TOWNS_CSV.open(encoding="utf-8") as rows:
        for row in csv.DictReader(rows):
            town = Town(
                row["name"], row["county"], float(row["lat"]), float(row["lon"])
            )
            exact.setdefault(town.name.casefold(), []).append(town)
            folded.setdefault(fold(town.name), []).append(town)
    return exact, folded


@cache
def counties() -> frozenset[str]:
    """Every county name in the town table ("Pest", "Budapest", ...)."""
    exact, _ = _towns()
    return frozenset(t.county for towns in exact.values() for t in towns)


def find_town(name: str, county: str | None = None) -> Town | None:
    """The settlement called `name`, ignoring case and accents. The exact spelling wins
    over an accentless match (Komló, Kömlő); a name that still means several towns needs
    the county, and without one (or with one that doesn't settle it) gives None."""
    name = " ".join(name.split())
    if not name:
        return None
    exact, folded = _towns()
    found = exact.get(name.casefold()) or folded.get(fold(name), [])
    if len(found) > 1 and county:
        key = _county_key(county)
        found = [t for t in found if _county_key(t.county) == key]
    return found[0] if len(found) == 1 else None


def home_town(text: str | None) -> Town | None:
    """Home from the CV's free text: "2040 Budaörs", "Budapest, XI. kerület",
    "Szentendre, Pest megye" → the town; None when it can't be found."""
    text = _DISTRICT.sub("", _POSTCODE.sub("", (text or "").strip()))
    town, _, county = text.partition(",")
    return find_town(town, county.strip() or None)


def km(a: Town, b: Town) -> int:
    """The great-circle (haversine) distance, rounded to whole km."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a.lat, a.lon, b.lat, b.lon))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return round(2 * EARTH_KM * math.asin(math.sqrt(h)))


def nearest_km(work_mode: str, kms: Sequence[int | None]) -> int | None:
    """The km a card shows: None for a remote job, else the smallest known figure;
    None when no place has one. kms: one per place, None where the town wasn't found."""
    if work_mode == "remote":
        return None
    numbers = [k for k in kms if k is not None]  # 0 km (home town) stays in
    return min(numbers) if numbers else None


def job_km(home: Town | None, places: Sequence[Place], work_mode: str) -> int | None:
    """A job's km from home: its nearest town (nearest_km), or None."""
    if home is None:
        return None
    kms = []
    for place in places:
        if place.settlement:
            town = find_town(place.settlement, place.county)
            kms.append(km(home, town) if town else None)
    return nearest_km(work_mode, kms)
