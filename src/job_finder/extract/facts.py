"""The facts the ranker decides on, and how to get them from a job card alone."""

import copy
import json
import re
import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Level = Literal["basic", "intermediate", "advanced", "native", "unspecified"]
Education = Literal["none", "secondary", "vocational", "degree", "unknown"]
WorkMode = Literal["onsite", "hybrid", "remote", "unknown"]

# Every model forbids extra keys and has no defaults, so its JSON schema is strict
# (all properties required, additionalProperties false), as structured outputs need.
# The exceptions, Facts.role_family and Facts.weekly_hours, are made required by
# facts_schema().
_STRICT = ConfigDict(extra="forbid")


class LanguageReq(BaseModel):
    model_config = _STRICT

    language: str = Field(
        description="English name in lowercase, e.g. english, german."
    )
    level: Level = Field(
        description="alapfok=basic, középfok=intermediate, felsőfok=advanced,"
        " anyanyelvi=native; unspecified if the ad gives no level."
    )
    required: bool = Field(
        description="true if the ad requires it (elvárás, amit kérünk);"
        " false if it is only an advantage (előny, előnyt jelent)."
    )

    @field_validator("language")
    @classmethod
    def _fold(cls, value: str) -> str:
        return value.strip().casefold()


def normalise_county(name: str) -> str:
    """ "Pest megye", "Pest vármegye" (official since 2023) → "Pest"."""
    name = " ".join(name.split())
    for suffix in (" vármegye", " megye"):
        name = name.removesuffix(suffix)
    return name


class Place(BaseModel):
    model_config = _STRICT

    settlement: str | None = Field(description="Town or city, without district.")
    county: str | None = Field(
        description='County without " megye"; "Budapest" for the capital.'
    )

    @field_validator("county")
    @classmethod
    def _county(cls, value: str | None) -> str | None:
        # A stray "megye" would make a Pest job look outside Pest.
        return normalise_county(value) if value else value


class EnglishWords(BaseModel):
    """What the cards show of an ad, in English. Display only: rules, pay and CVs use
    the ad's own words."""

    model_config = _STRICT

    title: str = Field(description="The job title (Cím) in English.")
    key_tasks: list[str] = Field(description="key_tasks in English, same order.")
    skills_required: list[str] = Field(
        description="skills_required in English, same order; names of tools unchanged."
    )
    qualifications_required: list[str] = Field(
        description="qualifications_required in English, same order."
    )

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        return " ".join(value.split())

    @field_validator("key_tasks", "skills_required", "qualifications_required")
    @classmethod
    def _clean_items(cls, values: list[str]) -> list[str]:
        return [item for value in values if (item := " ".join(value.split()))]


class Facts(BaseModel):
    model_config = _STRICT

    work_mode: WorkMode = Field(
        description="Hibrid=hybrid, Távmunka/Home office/Remote=remote,"
        " a workplace only=onsite; unknown if the ad does not say."
    )
    places: list[Place] = Field(
        description="Where the work is done. Empty if not stated."
    )
    min_years_experience: int | None = Field(
        description="Minimum years of experience the ad requires. 0 if it welcomes"
        " beginners (pályakezdő). null if not stated."
    )
    entry_level_ok: bool = Field(
        description="true if beginners or fresh graduates are explicitly welcome."
    )
    student_job: bool = Field(
        description="true for student work, internships (gyakornok, diákmunka)."
    )
    education_required: Education = Field(
        description="Lowest education the ad requires. unknown if not stated."
    )
    education_preferred: Education = Field(
        description="Education that is only an advantage (előny). unknown if none."
    )
    languages: list[LanguageReq] = Field(
        description="Every language the ad mentions, required or preferred."
    )
    skills_required: list[str] = Field(
        description="Required skills, tools and methods, short names as written."
    )
    skills_preferred: list[str] = Field(
        description="Skills, tools and methods that are only an advantage."
    )
    key_tasks: list[str] = Field(description="At most 5 main tasks, short phrases.")
    job_type: str = Field(description="1-4 Hungarian words naming the job type.")
    salary_min_huf: int | None = Field(description="Lowest stated pay in HUF, or null.")
    salary_max_huf: int | None = Field(
        description="Highest stated pay in HUF, or null."
    )
    salary_period: Literal["month", "hour", "year", "unknown"] = Field(
        description="What the stated pay is per; unknown if no pay is stated."
    )
    # A default so facts read before v5 still load; asked only when the profile lists
    # role families (facts_schema), never filled from the card.
    role_family: str | None = Field(
        default=None,
        description="The one role family from the list that fits the job's main"
        " tasks; other if none fits well.",
    )

    # A default so facts read before v6 still load; always asked (facts_schema).
    weekly_hours: int | None = Field(
        default=None,
        description="Working hours per week if the ad states them. Daily hours count"
        " × 5 (napi 4 óra → 20). A range counts its lower end (heti 20-30 óra → 20)."
        " null if not stated, flexible (rugalmas) or a shift pattern without a"
        " weekly figure (12 órás műszak).",
    )

    # Defaults so facts read before v7 still load; always asked (facts_schema).
    qualifications_required: list[str] = Field(
        default=[],
        description="Required certificates, licences, professional qualifications.",
    )
    qualifications_preferred: list[str] = Field(
        default=[],
        description="Certificates, licences, qualifications that are only an advantage.",
    )

    # A default so facts read before v8 still load; always asked (facts_schema).
    english: EnglishWords | None = Field(
        default=None,
        description="The title and three lists in English; null only when the title and"
        " the ad are already in English.",
    )

    @field_validator("min_years_experience")
    @classmethod
    def _plausible_years(cls, value: int | None) -> int | None:
        return value if value is not None and 0 <= value <= 40 else None

    @field_validator("weekly_hours")
    @classmethod
    def _plausible_hours(cls, value: int | None) -> int | None:
        return value if value is not None and 1 <= value <= 80 else None

    @field_validator("salary_min_huf", "salary_max_huf")
    @classmethod
    def _plausible_salary(cls, value: int | None) -> int | None:
        return value if value is not None and value >= 0 else None

    @field_validator(
        "skills_required",
        "skills_preferred",
        "key_tasks",
        "qualifications_required",
        "qualifications_preferred",
    )
    @classmethod
    def _clean_items(cls, values: list[str]) -> list[str]:
        return [item for value in values if (item := " ".join(value.split()))]


_MODEL_SCHEMA: dict[str, Any] = Facts.model_json_schema()


def facts_schema(families: Sequence[str], *, english: bool = True) -> dict[str, Any]:
    """The strict schema the AI answers in: role_family is one of `families` or "other".

    Without families, role_family is left out (nothing asked, no tokens spent); without
    `english`, so are the English words.
    """
    schema = copy.deepcopy(_MODEL_SCHEMA)
    if not english:
        del schema["properties"]["english"]
        schema["$defs"].pop("EnglishWords", None)
    for name in (
        "weekly_hours",
        "qualifications_required",
        "qualifications_preferred",
        *(("english",) if english else ()),
    ):
        schema["properties"][name].pop("default")
        schema["required"].append(name)
    prop = schema["properties"].pop("role_family")
    if families:
        schema["properties"]["role_family"] = {
            "description": prop["description"],
            "enum": [*families, "other"],
            "title": prop["title"],
            "type": "string",
        }
        schema["required"].append("role_family")
    return schema


FACTS_SCHEMA: dict[str, Any] = facts_schema(())

_LANGUAGES = {
    "angol": "english",
    "német": "german",
    "francia": "french",
    "spanyol": "spanish",
    "olasz": "italian",
    "orosz": "russian",
    "szlovák": "slovak",
    "cseh": "czech",
    "lengyel": "polish",
    "román": "romanian",
    "holland": "dutch",
    "portugál": "portuguese",
    "japán": "japanese",
    "kínai": "chinese",
    "magyar": "hungarian",
}
_LEVELS: dict[str, Level] = {
    "alapfok": "basic",
    "középfok": "intermediate",
    "felsőfok": "advanced",
    "anyanyelvi": "native",
}
_LANGUAGE_REQ = re.compile(r"^(\w+)\s+(alapfok|középfok|felsőfok|anyanyelvi)\b")
_YEARS = re.compile(r"^(\d+)")
_DISTRICT = re.compile(r"\s+[IVXLC]+\.\s*kerület$")
_COUNTRY = "magyarország"


def card_facts(posting: sqlite3.Row | Mapping[str, Any]) -> Facts:
    """Facts from the search card alone: the fallback when no AI answer exists."""
    years, entry = _experience(posting["experience"])
    work_mode, places = _location(posting["location"])
    return Facts(
        work_mode=work_mode,
        places=places,
        min_years_experience=years,
        entry_level_ok=entry,
        student_job=False,
        education_required="unknown",
        education_preferred="unknown",
        languages=[
            lang
            for item in json.loads(posting["requirements"])
            if (lang := _language(item))
        ],
        skills_required=json.loads(posting["tags"]),
        skills_preferred=[],
        key_tasks=[],
        job_type="",
        salary_min_huf=None,
        salary_max_huf=None,
        salary_period="unknown",
    )


def address_places(locality: str | None, region: str | None) -> list[Place]:
    """Places from an ad page's address, e.g. ("Budaörs", "Pest megye").

    Both fields may list several places ("Budapest, Tolna" / "Budapest, Tolna megye");
    they are paired only when the counts match, otherwise counties stay unknown.
    """
    towns = [t for t in (p.strip() for p in (locality or "").split(",")) if t]
    counties = [
        normalise_county(c) for c in (p.strip() for p in (region or "").split(",")) if c
    ]
    if towns and len(towns) == len(counties):
        return [Place(settlement=t, county=c) for t, c in zip(towns, counties)]
    places = [
        Place(settlement=t, county="Budapest" if t == "Budapest" else None)
        for t in towns
    ]
    known = {p.county for p in places}
    return places + [
        Place(settlement=None, county=c) for c in counties if c not in known
    ]


def _experience(text: str | None) -> tuple[int | None, bool]:
    if not text:
        return None, False
    if text.startswith("Pályakezdő") or text.casefold().startswith("nem kell"):
        return 0, True
    match = _YEARS.match(text)
    return (int(match.group(1)), False) if match else (None, False)


def _language(item: str) -> LanguageReq | None:
    match = _LANGUAGE_REQ.match(item.casefold())
    if not match:
        return None
    name, level = match.groups()
    return LanguageReq(
        language=_LANGUAGES.get(name, name), level=_LEVELS[level], required=True
    )


def _location(text: str | None) -> tuple[WorkMode, list[Place]]:
    """Split "Hibrid • Budapest XIII.kerület" into work mode and place."""
    mode: WorkMode = "unknown"
    places: list[Place] = []
    for part in (p.strip() for p in (text or "").split("•")):
        folded = part.casefold()
        if not part:
            continue
        if folded.startswith("hibrid"):
            mode = "hybrid"
        elif "távmunka" in folded or "remote" in folded or "home office" in folded:
            mode = "remote"
        else:
            # "Tudáspark - Debrecen", "Budapest XIII. kerület" → the settlement.
            settlement = _DISTRICT.sub("", part.rsplit(" - ", 1)[-1]).strip()
            if settlement.endswith("megye"):  # "Hajdú-Bihar megye": a county only
                places.append(Place(settlement=None, county=settlement))
            elif settlement and settlement.casefold() != _COUNTRY:
                county = "Budapest" if settlement == "Budapest" else None
                places.append(Place(settlement=settlement, county=county))
    if mode == "unknown" and places:
        mode = "onsite"
    return mode, places
