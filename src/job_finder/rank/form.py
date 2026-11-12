"""The filter form a person sets in the app, and its cleaning (docs/plan-filters-form.md).

Web-safe: only geo and prefs are imported.
"""

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Literal, get_args

from job_finder.extract.facts import normalise_county
from job_finder.geo import counties, find_town, fold
from job_finder.rank.prefs import MAX_FAMILIES, PreferenceError, tidy_words

Level = Literal["entry", "junior", "medior", "senior"]
FilterState = Literal["empty", "filled", "confirmed"]

MAX_FAMILY_LENGTH = 60
MAX_HIDE_TITLES = 30
MAX_HIDE_LENGTH = 60
MIN_YEARS, MAX_YEARS = 1, 30

# English name -> its Hungarian name: the EU languages plus a few more.
_LANGUAGES: dict[str, str] = {
    "bulgarian": "bolgár", "croatian": "horvát", "czech": "cseh", "danish": "dán",
    "dutch": "holland", "english": "angol", "estonian": "észt", "finnish": "finn",
    "french": "francia", "german": "német", "greek": "görög", "hungarian": "magyar",
    "irish": "ír", "italian": "olasz", "latvian": "lett", "lithuanian": "litván",
    "maltese": "máltai", "polish": "lengyel", "portuguese": "portugál",
    "romanian": "román", "slovak": "szlovák", "slovenian": "szlovén",
    "spanish": "spanyol", "swedish": "svéd", "ukrainian": "ukrán", "russian": "orosz",
    "serbian": "szerb", "turkish": "török", "chinese": "kínai", "japanese": "japán",
    "arabic": "arab",
}  # fmt: skip
_LANGUAGE_BY_NAME: dict[str, str] = {
    fold(name): english
    for english, hungarian in _LANGUAGES.items()
    for name in (english, hungarian)
}


@dataclass(frozen=True)
class FilterForm:
    settlements: tuple[str, ...] = ()
    counties: tuple[str, ...] = ()
    remote_ok: bool = False
    job_types: tuple[str, ...] = ()
    level: Level | None = None
    max_years: int | None = None  # only with entry/junior
    languages: tuple[str, ...] = ()  # English lowercase
    hide_titles: tuple[str, ...] = ()


def language_name(text: str) -> str | None:
    """ "angol" or "English" -> "english"; None for a language not in the table."""
    return _LANGUAGE_BY_NAME.get(fold(" ".join(text.split())))


def _county(name: str) -> str | None:
    key = fold(normalise_county(name))
    return next((c for c in counties() if fold(c) == key), None)


def _places(raw: Sequence[str]) -> tuple[list[str], list[str]]:
    settlements: list[str] = []
    county_list: list[str] = []
    for text in tidy_words(raw, 80, "a place"):
        county = _county(text)
        # "Pest megye" is the county; a bare name that is a town is the town.
        is_county_word = text.casefold().endswith(("megye", "vármegye"))
        town = None if is_county_word else find_town(text)
        if town is not None:
            if town.name not in settlements:
                settlements.append(town.name)
        elif county is not None:
            if county not in county_list:
                county_list.append(county)
        else:
            raise PreferenceError(f"unknown place: {text!r}")
    return settlements, county_list


def clean_form(
    places: Sequence[str],
    remote_ok: bool,
    job_types: Sequence[str],
    level: str | None,
    max_years: int | None,
    languages: Sequence[str],
    hide_titles: Sequence[str],
) -> FilterForm:
    """The form as typed, tidied. PreferenceError names the first bad entry."""
    settlements, county_list = _places(places)

    types = tidy_words(job_types, MAX_FAMILY_LENGTH, "a job type")
    if len(types) > MAX_FAMILIES:
        raise PreferenceError(f"at most {MAX_FAMILIES} job types")

    if level is not None and level not in get_args(Level):
        raise PreferenceError(f"unknown level {level!r}")
    if level in ("entry", "junior") and max_years is not None:
        if (
            isinstance(max_years, bool)
            or not isinstance(max_years, int)
            or not MIN_YEARS <= max_years <= MAX_YEARS
        ):
            raise PreferenceError(
                f"years of experience: a whole number {MIN_YEARS} to {MAX_YEARS}"
            )
    else:
        max_years = None

    langs: list[str] = []
    for text in tidy_words(languages, 40, "a language"):
        english = language_name(text)
        if english is None:
            raise PreferenceError(f"unknown language: {text!r}")
        if english not in langs:
            langs.append(english)

    hide = tidy_words(hide_titles, MAX_HIDE_LENGTH, "a title word")
    if len(hide) > MAX_HIDE_TITLES:
        raise PreferenceError(f"at most {MAX_HIDE_TITLES} title words")

    return FilterForm(
        settlements=tuple(settlements),
        counties=tuple(county_list),
        remote_ok=bool(remote_ok),
        job_types=tuple(types),
        level=level,  # pyright: ignore[reportArgumentType]  # checked above
        max_years=max_years,
        languages=tuple(langs),
        hide_titles=tuple(hide),
    )


def form_to_json(form: FilterForm) -> str:
    return json.dumps(asdict(form), ensure_ascii=False)


def form_from_json(text: str) -> FilterForm:
    data = json.loads(text)
    return FilterForm(
        settlements=tuple(data["settlements"]),
        counties=tuple(data["counties"]),
        remote_ok=data["remote_ok"],
        job_types=tuple(data["job_types"]),
        level=data["level"],
        max_years=data["max_years"],
        languages=tuple(data["languages"]),
        hide_titles=tuple(data["hide_titles"]),
    )
