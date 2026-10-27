"""The CV tailored to one job: what the AI answers and what is stored and rendered.

Pydantic only, so the web app may import it. The AI picks and words; every fact (titles,
employers, dates, levels) is copied from the master CV in code.
"""

import re
from typing import Any

from pydantic import Field

from job_finder.cv.model import (
    CvDate,
    Language,
    Qualification,
    School,
    SkillLevel,
    _Record,
    _without_nulls,
)


class JobPick(_Record):
    source: int = Field(description="Index of the job in the master CV's experience.")
    bullets: list[str]


class ProjectPick(_Record):
    source: int = Field(description="Index of the project in the master CV.")
    description: str


class SkillPick(_Record):
    name: str
    sources: list[int] = Field(
        description="Indexes of the master skills it stands for."
    )


class Stretch(_Record):
    path: str = Field(description="Path such as experience[0].bullets[1].")
    before: str = Field(description="The master CV's wording that this one raises.")


class TailorAnswer(_Record):
    """What the tailoring call answers: picks from the master CV, newly worded."""

    summary: str
    experience: list[JobPick]
    projects: list[ProjectPick]
    skills: list[SkillPick]
    education: list[int]
    languages: list[int]
    qualifications: list[int]
    stretches: list[Stretch] = Field(
        description="Every wording that claims more than the master CV does."
    )


class TailoredJob(_Record):
    source: int
    title: str
    employer: str
    place: str | None
    start: CvDate
    end: CvDate
    current: bool
    bullets: list[str]


class TailoredProject(_Record):
    source: int
    name: str
    tools: list[str]
    start: CvDate
    end: CvDate
    description: str


class TailoredSkill(_Record):
    name: str
    level: SkillLevel | None
    sources: list[int]


class TailoredCV(_Record):
    summary: str
    experience: list[TailoredJob]
    projects: list[TailoredProject]
    skills: list[TailoredSkill]
    education: list[School]
    languages: list[Language]
    qualifications: list[Qualification]
    stretches: list[Stretch]


# The fields the author may edit; everything else is a fact copied from the master CV.
EDITABLE = re.compile(
    r"summary|experience\[\d+\]\.bullets|projects\[\d+\]\.description|skills\[\d+\]\.name"
)

TAILOR_SCHEMA: dict[str, Any] = _without_nulls(TailorAnswer.model_json_schema())
