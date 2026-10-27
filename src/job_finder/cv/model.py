"""The master CV: the facts every tailored CV is checked against.

Pydantic only, so the web app may import it. Contact details are a model of their own
and are stored apart from the CV body, so no later AI call gets them.
"""

import re
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

# As in extract/facts.py: no extra keys and no defaults, so the JSON schema is strict.
_STRICT = ConfigDict(extra="forbid")

_DATE = re.compile(r"\d{4}(-(0[1-9]|1[0-2]))?")


def _cv_date(value: str | None) -> str | None:
    if value is not None and not _DATE.fullmatch(value):
        raise ValueError("a date is YYYY or YYYY-MM")
    return value


# Checked in code, not by a schema "pattern": structured outputs take a plain string.
CvDate = Annotated[
    str | None,
    AfterValidator(_cv_date),
    Field(description="YYYY or YYYY-MM; null when the CV gives none."),
]
SkillLevel = Literal["basic", "intermediate", "advanced", "expert"]


class Contact(BaseModel):
    model_config = _STRICT

    name: str
    email: str | None
    phone: str | None
    place: str | None = Field(description="Town or city the person lives in.")
    links: list[str] = Field(description="LinkedIn, GitHub, portfolio URLs.")


class Job(BaseModel):
    model_config = _STRICT

    title: str
    employer: str
    place: str | None
    start: CvDate
    end: CvDate
    current: bool = Field(description="True for a job held now; then end is null.")
    tasks: list[str]
    achievements: list[str]


class School(BaseModel):
    model_config = _STRICT

    school: str
    degree: str | None
    field: str | None
    start: CvDate
    end: CvDate


class Skill(BaseModel):
    model_config = _STRICT

    name: str = Field(description="As written in the CV, e.g. Linux, Active Directory.")
    level: SkillLevel | None = Field(
        description="Only when the CV states or clearly shows it; else null."
    )


class Language(BaseModel):
    model_config = _STRICT

    language: str
    level: str | None = Field(description="As written: C1, felsőfok, native.")


class Project(BaseModel):
    model_config = _STRICT

    name: str
    description: str | None
    tools: list[str]
    start: CvDate
    end: CvDate


class Qualification(BaseModel):
    model_config = _STRICT

    name: str = Field(description="Certificate, licence, driving licence.")
    issuer: str | None
    year: str | None


class MasterCV(BaseModel):
    model_config = _STRICT

    goal: str | None = Field(description="The CV's summary or objective.")
    experience: list[Job] = Field(description="Newest first.")
    education: list[School] = Field(description="Newest first.")
    skills: list[Skill]
    languages: list[Language]
    projects: list[Project]
    qualifications: list[Qualification]


class ImportAnswer(BaseModel):
    """What the import call answers: the CV, its contact details apart."""

    model_config = _STRICT

    language: Literal["hu", "en"]
    contact: Contact
    cv: MasterCV
    unsure: list[str] = Field(
        description="Paths such as experience[1].end of fields read with doubt."
    )


IMPORT_SCHEMA: dict[str, Any] = ImportAnswer.model_json_schema()
CV_SCHEMA: dict[str, Any] = MasterCV.model_json_schema()
