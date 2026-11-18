"""The CV style: section sets per role family, banned phrases and lead words.

Built-in defaults; an optional cv-style.toml (see cv-style.example.toml) adds to them.
Stdlib only, so the web app may import it.
"""

import tomllib
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

SECTIONS = frozenset(
    {
        "summary",
        "experience",
        "projects",
        "skills",
        "education",
        "languages",
        "qualifications",
        "portfolio",
    }
)


@dataclass(frozen=True)
class SectionSet:
    name: str
    families: tuple[str, ...]  # role families that use this set
    sections: tuple[str, ...]  # in the order they are drawn
    max_pages: int
    fields: tuple[str, ...] = ()  # the job list's fields that use it ("education")


@dataclass(frozen=True)
class Style:
    section_sets: tuple[SectionSet, ...]
    banned_phrases: tuple[str, ...]
    lead_words: tuple[str, ...]  # stems, matched case-folded


_DEFAULT = SectionSet(
    "default",
    (),
    (
        "summary",
        "experience",
        "projects",
        "portfolio",
        "skills",
        "education",
        "languages",
        "qualifications",
    ),
    2,
)
_ACADEMIC = SectionSet(
    "academic",
    (),
    (
        "summary",
        "education",
        "experience",
        "projects",
        "portfolio",
        "qualifications",
        "languages",
        "skills",
    ),
    3,
)
_BANNED = (
    "I am writing to express my interest",
    "team player",
    "hardworking",
    "results-driven",
    "go-getter",
    "think outside the box",
    "csapatjátékos",
    "szorgalmas",
    "precíz és megbízható",
    "kamatoztat",  # "tapasztalataimat kamatoztatni": a stock phrase
    # "egyre nagyobb felelősséget vállalni": in nearly every goal (the author, 2026-11-11)
    "felelősséget vállal",
    "more responsibility",
)
_LEAD = (
    "led",
    "lead",
    "managed",
    "manage",
    "owned",
    "headed",
    "directed",
    "supervised",
    "responsible for",
    "vezet",
    "irányít",
    "felel",
    "menedzsel",
)


def load_style(path: Path) -> Style:
    """The defaults, extended by the file when there is one; ValueError names a bad key."""
    sets = {s.name: s for s in (_DEFAULT, _ACADEMIC)}
    banned, lead = list(_BANNED), list(_LEAD)
    if path.is_file():
        try:
            data = tomllib.loads(path.read_text("utf-8"))
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f"{path}: {exc}") from exc
        banned += _strings(data, "banned_phrases", "banned_phrases")
        lead += _strings(data, "lead_words", "lead_words")
        tables = data.get("section_sets", {})
        if not isinstance(tables, dict):
            raise ValueError("section_sets must be a table")
        for name, table in tables.items():
            sets[name] = _section_set(name, table, sets.get(name))
    return Style(tuple(sets.values()), tuple(banned), tuple(lead))


def section_set_for(
    style: Style, role_family: str | None, field: str | None = None
) -> SectionSet:
    """The first set that lists the family, else the first that lists the job list's
    field, else the one named default."""
    if role_family is not None:
        for section_set in style.section_sets:
            if role_family in section_set.families:
                return section_set
    if field is not None:
        for section_set in style.section_sets:
            if field in section_set.fields:
                return section_set
    return next(s for s in style.section_sets if s.name == "default")


def _strings(data: dict[str, Any], key: str, where: str) -> list[str]:
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{where} must be a list of strings")
    return value


def _section_set(name: str, table: object, base: SectionSet | None) -> SectionSet:
    where = f"section_sets.{name}"
    if not isinstance(table, dict):
        raise ValueError(f"{where} must be a table")  # noqa: TRY004
    # A set the file names again keeps what it leaves out; a new one starts from default.
    current = base or replace(_DEFAULT, name=name)
    families = current.families
    fields = current.fields
    sections = current.sections
    max_pages = current.max_pages
    if "families" in table:
        families = tuple(_strings(table, "families", f"{where}.families"))
    if "fields" in table:
        fields = tuple(_strings(table, "fields", f"{where}.fields"))
    if "sections" in table:
        sections = tuple(_strings(table, "sections", f"{where}.sections"))
        if not sections or not set(sections) <= SECTIONS:
            raise ValueError(
                f"{where}.sections must name sections from {sorted(SECTIONS)}"
            )
    if "max_pages" in table:
        max_pages = table["max_pages"]
        if (
            isinstance(max_pages, bool)
            or not isinstance(max_pages, int)
            or max_pages < 1
        ):
            raise ValueError(f"{where}.max_pages must be a whole number, 1 or more")
    return SectionSet(name, families, sections, max_pages, fields)
