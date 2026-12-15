"""Where a job is, and whether a profile wants jobs there (the filter before storing).

Each adapter states what its site says about a job's place as a `CardPlace`; a profile's
`PlaceRule` says where its person wants to work. A dropped job is never stored, so the
filter is coarse on purpose: the finer rules (Budapest + Pest, say) stay in the ranking.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cache
from typing import Literal

Verdict = Literal["keep", "drop", "unclear"]


@dataclass(frozen=True, slots=True)
class CardPlace:
    countries: frozenset[str]  # ISO 3166-1 alpha-2 codes the source states or names
    text: str  # the source's own place text ("Remote - EMEA", "Budapest, Hungary")
    remote: bool | None  # None: the source doesn't say


@dataclass(frozen=True, slots=True)
class PlaceRule:
    countries: frozenset[str]  # where the person wants to work
    remote_regions: tuple[str, ...]  # region words a remote job may name instead


DEFAULT_RULE = PlaceRule(frozenset({"HU"}), ("EU", "EMEA", "Europe"))

# Region words that include every country, so any rule's countries.
EVERYWHERE = ("Worldwide", "Anywhere", "Global")

# Names and codes looked for in place text: the EU members, the rest of Europe, and the
# countries ATS boards often name elsewhere. A country missing here leaves a text-only
# place (Greenhouse, Teamtailor) "unclear", so it is kept: #146, "Shenzhen, China".
_COUNTRIES: dict[str, tuple[str, ...]] = {
    "AT": ("Austria", "Österreich", "Ausztria"),
    "BE": ("Belgium",),
    "BG": ("Bulgaria",),
    "HR": ("Croatia", "Horvátország"),
    "CY": ("Cyprus",),
    "CZ": ("Czechia", "Czech Republic", "Csehország"),
    "DK": ("Denmark", "Dánia"),
    "EE": ("Estonia",),
    "FI": ("Finland",),
    "FR": ("France", "Franciaország"),
    "DE": ("Germany", "Deutschland", "Németország"),
    "GR": ("Greece",),
    "HU": ("Hungary", "Magyarország", "Budapest"),
    "IE": ("Ireland", "Írország"),
    "IT": ("Italy", "Olaszország"),
    "LV": ("Latvia",),
    "LT": ("Lithuania",),
    "LU": ("Luxembourg",),
    "MT": ("Malta",),
    "NL": ("Netherlands", "The Netherlands", "Hollandia"),
    "PL": ("Poland", "Polska", "Lengyelország"),
    "PT": ("Portugal",),
    "RO": ("Romania", "Románia"),
    "SK": ("Slovakia", "Szlovákia"),
    "SI": ("Slovenia", "Szlovénia"),
    "ES": ("Spain", "Spanyolország"),
    "SE": ("Sweden", "Svédország"),
    "GB": (
        "United Kingdom",
        "UK",
        "England",
        "Scotland",
        "Wales",
        "Egyesült Királyság",
    ),
    "US": ("United States", "USA", "U.S."),
    "CA": ("Canada",),
    # The rest of Europe
    "CH": ("Switzerland", "Schweiz", "Svájc"),
    "NO": ("Norway",),
    "IS": ("Iceland",),
    "RS": ("Serbia", "Srbija", "Szerbia"),
    "UA": ("Ukraine", "Ukrajna"),
    "BA": ("Bosnia and Herzegovina", "Bosnia"),
    "ME": ("Montenegro",),
    "MK": ("North Macedonia",),
    "AL": ("Albania",),
    "MD": ("Moldova",),
    "TR": ("Turkey", "Türkiye"),
    # Elsewhere
    "CN": ("China",),
    "HK": ("Hong Kong",),
    "TW": ("Taiwan",),
    "JP": ("Japan",),
    "KR": ("South Korea", "Korea"),
    "IN": ("India",),
    "SG": ("Singapore",),
    "MY": ("Malaysia",),
    "ID": ("Indonesia",),
    "PH": ("Philippines",),
    "VN": ("Vietnam", "Viet Nam"),
    "TH": ("Thailand",),
    "AU": ("Australia",),
    "NZ": ("New Zealand",),
    "IL": ("Israel",),
    "AE": ("United Arab Emirates", "UAE", "Dubai"),
    "SA": ("Saudi Arabia",),
    "EG": ("Egypt",),
    "ZA": ("South Africa",),
    "NG": ("Nigeria",),
    "MX": ("Mexico",),
    "BR": ("Brazil",),
    "AR": ("Argentina",),
    "CL": ("Chile",),
    "CO": ("Colombia",),
}

# Codes that are also English words ("Remote IN Europe"): found only by name.
_NAME_ONLY = frozenset({"IN", "NO", "ID", "ME", "IS"})


@cache
def _word(word: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w){re.escape(word)}(?!\w)", re.IGNORECASE)


def mentions(text: str, words: Iterable[str]) -> bool:
    """Whether any of the words appears in the text as a whole word, any case."""
    return any(_word(word).search(text) for word in words)


def countries_in(text: str) -> frozenset[str]:
    """Country codes named in free place text, by name or as an upper-case code."""
    codes = set(re.findall(r"(?<![\w.])[A-Z]{2}(?!\w)", text)) & _COUNTRIES.keys()
    codes -= _NAME_ONLY
    codes |= {code for code, names in _COUNTRIES.items() if mentions(text, names)}
    return frozenset(codes)


def place_verdict(place: CardPlace | None, rule: PlaceRule) -> Verdict:
    """Keep, drop or unclear: whether a job at `place` is one `rule` wants.

    In plain words, from your answers of 2026-10-21:
    - Nothing known (no place, or no countries, no text and no remote flag) → "unclear".
    - A rule country among `place.countries` or named in `place.text`
      (`countries_in`) → "keep". Code and text may disagree; either one is enough.
    - A remote job whose text names one of `rule.remote_regions` or `EVERYWHERE`
      (`mentions`) → "keep".
    - Otherwise, if the place names a specific country (in the codes or the text) →
      "drop": "Remote - Germany" and "Remote - US" are out, so is Vienna.
    - Otherwise ("Remote" with no region) → "unclear": kept, and marked.
    """
    if place is None:
        return "unclear"

    named = place.countries | countries_in(place.text)
    if not named and not place.text and place.remote is None:
        return "unclear"

    if named & rule.countries:
        return "keep"

    if place.remote and mentions(place.text, (*rule.remote_regions, *EVERYWHERE)):
        return "keep"

    if named:
        return "drop"

    return "unclear"


def keep(place: CardPlace | None, rules: Sequence[PlaceRule]) -> tuple[bool, bool]:
    """(kept, unclear): kept if any rule keeps it. unclear: a remote job no rule plainly
    keeps, its region not stated. An unknown or unnamed place is kept, not marked."""
    verdicts = {place_verdict(place, rule) for rule in rules}
    if "keep" in verdicts:
        return True, False
    if "unclear" in verdicts:
        return True, bool(place and place.remote)
    return False, False
