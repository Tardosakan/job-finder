"""The master CV: the facts every tailored CV is checked against.

Pydantic only, so the web app may import it. Contact details are a model of their own
and are stored apart from the CV body, so no later AI call gets them.
"""

import json
import re
import types
import urllib.parse
from datetime import date
from typing import Annotated, Any, Literal, Union, get_args, get_origin

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from job_finder.cv.links import href

# As in extract/facts.py: no extra keys and no defaults, so the JSON schema is strict.
_STRICT = ConfigDict(extra="forbid")


class _Record(BaseModel):
    """A CV record: "" in an optional field means none (the AI's schema has no nulls)."""

    model_config = _STRICT

    @model_validator(mode="before")
    @classmethod
    def _blank_is_none(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        return {
            key: None if value == "" and _optional(cls, key) else value
            for key, value in data.items()
        }


def _optional(model: type[BaseModel], name: str) -> bool:
    info = model.model_fields.get(name)
    if info is None:
        return False
    annotation = info.annotation
    return get_origin(annotation) in (Union, types.UnionType) and type(
        None
    ) in get_args(annotation)


_DATE = re.compile(r"\d{4}(-(0[1-9]|1[0-2]))?")


def _cv_date(value: str | None) -> str | None:
    if value is not None and not _DATE.fullmatch(value):
        raise ValueError("a date is YYYY or YYYY-MM")
    return value


# Checked in code, not by a schema "pattern": structured outputs take a plain string.
CvDate = Annotated[
    str | None,
    AfterValidator(_cv_date),
    Field(description="YYYY or YYYY-MM; empty when the CV gives none."),
]


def _birth_date(value: str | None) -> str | None:
    if value is not None:
        try:
            ok = len(value) == 10 and date.fromisoformat(value).isoformat() == value
        except ValueError:
            ok = False
        if not ok:
            raise ValueError("a birth date is YYYY-MM-DD")
    return value


BirthDate = Annotated[
    str | None,
    AfterValidator(_birth_date),
    Field(description="Birth date as YYYY-MM-DD; empty when the CV gives none."),
]


def _web_url(value: str) -> str:
    """A link a CV may print: a web address, typed with or without http(s)://."""
    if not value or any(c.isspace() for c in value):
        raise ValueError("a link is a web address, without spaces")
    # A scheme is "x://" or a dotless "x:" at the start ("mailto:"); a bare address has
    # none, and "example.hu:8080" is a host with a port.
    head = value.split("/")[0].split(":")[0]
    has_scheme = "://" in value or (":" in value.split("/")[0] and "." not in head)
    scheme = urllib.parse.urlsplit(value).scheme
    if has_scheme and (
        scheme.casefold() not in ("http", "https")
        or not value[len(scheme) + 1 :].startswith("//")
    ):
        raise ValueError("a link starts with https://, http:// or the address")
    # The site itself: "https://" alone, "//x" or "/galeria" name none.
    host = urllib.parse.urlsplit(href(value)).hostname
    if not host or "." not in host:
        raise ValueError("a link names a site, e.g. example.hu/galeria")
    return value


WebUrl = Annotated[
    str,
    AfterValidator(_web_url),
    Field(description="A web address as written, e.g. https://example.com/work."),
]
SkillLevel = Literal["basic", "intermediate", "advanced", "expert"]


class Contact(_Record):
    name: str
    email: str | None
    phone: str | None
    place: str | None = Field(description="Town or city the person lives in.")
    links: list[str] = Field(description="LinkedIn, GitHub, portfolio URLs.")
    birth_date: BirthDate
    driving_licence: str | None = Field(
        description="Driving licence categories as written, e.g. B."
    )


def load_contact(raw: str) -> Contact:
    """A stored contact; a row saved before a field existed gets it empty."""
    data = json.loads(raw)
    for name in Contact.model_fields:
        data.setdefault(name, None)
    return Contact.model_validate(data)


class Job(_Record):
    title: str
    employer: str
    place: str | None
    start: CvDate
    end: CvDate
    current: bool = Field(description="True for a job held now; then end is empty.")
    tasks: list[str]
    achievements: list[str]


class School(_Record):
    school: str
    degree: str | None
    field: str | None
    start: CvDate
    end: CvDate


def ongoing(school: School) -> bool:
    """A school has no "current" flag: a start with no end is one the person still
    attends (the author, 2026-11-11). The CV prints "– jelenleg" and sorts it first."""
    return bool(school.start and not school.end)


class Skill(_Record):
    name: str = Field(description="As written in the CV, e.g. Linux, Active Directory.")
    level: SkillLevel | None = Field(
        description="Only when the CV states or clearly shows it; else empty."
    )


class Language(_Record):
    language: str
    level: str | None = Field(description="As written: C1, felsőfok, native.")


class Project(_Record):
    name: str
    description: str | None
    tools: list[str]
    start: CvDate
    end: CvDate
    url: WebUrl | None = Field(description="The project's own link; empty when none.")


class Qualification(_Record):
    name: str = Field(description="Certificate or licence (not a driving licence).")
    issuer: str | None
    year: str | None


class PortfolioItem(_Record):
    """Work the person shows: a portfolio, code, a gallery, a blog, published work."""

    name: str = Field(description="What the link is, as the CV names it.")
    url: WebUrl
    description: str | None = Field(description="What it shows; empty when none.")


class MasterCV(_Record):
    goal: str | None = Field(description="The CV's summary or objective.")
    experience: list[Job] = Field(description="Newest first.")
    education: list[School] = Field(description="Newest first.")
    skills: list[Skill]
    languages: list[Language]
    projects: list[Project]
    qualifications: list[Qualification]
    portfolio: list[PortfolioItem] = Field(
        description="Links to work the person shows (not profile links)."
    )


def load_master(raw: str) -> MasterCV:
    """A stored master CV; a row saved before the portfolio and project links existed
    (2026-11-11) gets them empty."""
    data = json.loads(raw)
    data.setdefault("portfolio", [])
    for project in data.get("projects", []):
        project.setdefault("url", None)
    return MasterCV.model_validate(data)


class ImportAnswer(_Record):
    """What the import call answers: the CV, its contact details apart."""

    language: Literal["hu", "en"]
    contact: Contact
    cv: MasterCV
    unsure: list[str] = Field(
        description="Paths such as experience[1].end of fields read with doubt."
    )

    @model_validator(mode="before")
    @classmethod
    def _untidy_links(cls, data: Any) -> Any:
        """A link the PDF text broke ("github.com/ szabo") is mended and marked unsure;
        one that is no web address is dropped and marked unsure, so one link never
        fails the whole import (final review, 2026-11-11)."""
        if not isinstance(data, dict) or not isinstance(data.get("cv"), dict):
            return data
        cv = dict(data["cv"])
        unsure = list(data.get("unsure") or [])

        def mended(url: object, path: str) -> str | None:
            if not isinstance(url, str) or not url:
                return None
            for candidate in (url, "".join(url.split())):
                try:
                    _web_url(candidate)
                except ValueError:
                    continue
                if candidate != url:
                    unsure.append(path)
                return candidate
            return None

        projects = []
        for i, project in enumerate(cv.get("projects") or []):
            if isinstance(project, dict) and project.get("url"):
                url = mended(project["url"], f"projects[{i}].url")
                if url is None:
                    unsure.append(f"projects[{i}].url")
                project = {**project, "url": url}
            projects.append(project)
        portfolio = []
        for i, item in enumerate(cv.get("portfolio") or []):
            if isinstance(item, dict):
                url = mended(item.get("url"), f"portfolio[{len(portfolio)}].url")
                if url is None:
                    if "portfolio" not in unsure:
                        unsure.append("portfolio")
                    continue
                item = {**item, "url": url}
            portfolio.append(item)
        if "projects" in cv:
            cv["projects"] = projects
        if "portfolio" in cv:
            cv["portfolio"] = portfolio
        return {**data, "cv": cv, "unsure": unsure}

    @model_validator(mode="before")
    @classmethod
    def _partial_birth_date(cls, data: Any) -> Any:
        """A birth date the CV gives only in part ("1990") is left empty and marked
        unsure, so one minor field never fails the whole import."""
        if not isinstance(data, dict) or not isinstance(data.get("contact"), dict):
            return data
        value = data["contact"].get("birth_date")
        try:
            _birth_date(value or None)
        except ValueError:
            unsure = list(data.get("unsure") or [])
            if "contact.birth_date" not in unsure:
                unsure.append("contact.birth_date")
            return {
                **data,
                "contact": {**data["contact"], "birth_date": None},
                "unsure": unsure,
            }
        return data


def _without_nulls(node: Any) -> Any:
    """The schema with every "X or null" made plain X ("" stands for none).

    With nullable unions the API refuses the import schema: "The compiled grammar is
    too large". An optional enum gets "" as its first choice.
    """
    if isinstance(node, list):
        return [_without_nulls(item) for item in node]
    if not isinstance(node, dict):
        return node
    node = {key: _without_nulls(value) for key, value in node.items()}
    choices = node.get("anyOf")
    if choices and len(choices) == 2 and {"type": "null"} in choices:
        other = next(c for c in choices if c != {"type": "null"})
        rest = {k: v for k, v in node.items() if k not in ("anyOf", "default")}
        if "enum" in other:
            other = {**other, "enum": ["", *other["enum"]]}
        return {**other, **rest}
    return node


IMPORT_SCHEMA: dict[str, Any] = _without_nulls(ImportAnswer.model_json_schema())
CV_SCHEMA: dict[str, Any] = _without_nulls(MasterCV.model_json_schema())
