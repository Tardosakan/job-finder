"""The CV tailored to one job: what the AI answers and what is stored and rendered.

Pydantic only, so the web app may import it. The AI picks and words; every fact (titles,
employers, dates, levels) is copied from the master CV in code.
"""

import re
from collections.abc import Sequence
from typing import Any

from pydantic import Field

from job_finder.cv.model import (
    CvDate,
    Language,
    MasterCV,
    PortfolioItem,
    Qualification,
    School,
    SkillLevel,
    _Record,
    _without_nulls,
    ongoing,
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

    headline: str = Field(
        description="The job applied for, in short, in the CV's language, e.g. "
        "Alkalmazástámogatási specialista."
    )
    summary: str
    experience: list[JobPick]
    projects: list[ProjectPick]
    skills: list[SkillPick]
    education: list[int]
    languages: list[int]
    qualifications: list[int]
    portfolio: list[int]
    stretches: list[Stretch] = Field(
        description="Every wording that claims more than the master CV does."
    )
    why: str = Field(
        description="Two or three sentences for the apply email: why this person "
        "fits this job."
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
    url: str | None = None  # a default: rows saved before project links load


class TailoredSkill(_Record):
    name: str
    level: SkillLevel | None
    sources: list[int]


class TailoredCV(_Record):
    # Not in an AI schema, so it may have a default: rows saved before it load as "".
    headline: str = ""
    summary: str
    experience: list[TailoredJob]
    projects: list[TailoredProject]
    skills: list[TailoredSkill]
    education: list[School]
    languages: list[Language]
    qualifications: list[Qualification]
    # A default: tailored CVs saved before the portfolio existed load with none.
    portfolio: list[PortfolioItem] = Field(default_factory=list)
    stretches: list[Stretch]
    # The apply email's middle (docs/plan-one-tap-apply.md); not on the PDF. A default:
    # CVs written before it load with none.
    why: str = ""


# The fields the author may edit; everything else is a fact copied from the master CV.
EDITABLE = re.compile(
    r"summary|experience\[\d+\]\.bullets|projects\[\d+\]\.description|skills\[\d+\]\.name"
)

TAILOR_SCHEMA: dict[str, Any] = _without_nulls(TailorAnswer.model_json_schema())


_LEVELS: tuple[SkillLevel, ...] = ("basic", "intermediate", "advanced", "expert")
_ITEM_PATH = re.compile(r"([a-z_]+)\[(\d+)\](.*)")


def build_tailored(
    answer: TailorAnswer, master: MasterCV
) -> tuple[TailoredCV, list[str]]:
    """The tailored CV, its facts copied from the master CV, and what was wrong with
    the answer: an index that doesn't exist or appears twice is dropped and reported
    ("experience: no item 7", "languages: item 0 twice").

    Experience, projects and education are sorted newest first (current, then end,
    then start, compared as strings); a declared stretch follows its item to its new
    place, and one on a dropped item goes.
    """
    problems: list[str] = []
    moves: dict[str, dict[int, int]] = {}

    jobs = _picked(
        "experience", [p.source for p in answer.experience], master.experience, problems
    )
    experience = [
        (
            pick,
            TailoredJob(
                source=job_index,
                title=job.title,
                employer=job.employer,
                place=job.place,
                start=job.start,
                end=job.end,
                current=job.current,
                bullets=[_no_full_stop(b) for b in answer.experience[pick].bullets],
            ),
        )
        for pick, job_index, job in jobs
    ]
    experience = _newest_first(experience)
    moves["experience"] = {pick: i for i, (pick, _) in enumerate(experience)}

    projects = [
        (
            pick,
            TailoredProject(
                source=index,
                name=project.name,
                tools=project.tools,
                start=project.start,
                end=project.end,
                description=answer.projects[pick].description,
                url=project.url,
            ),
        )
        for pick, index, project in _picked(
            "projects", [p.source for p in answer.projects], master.projects, problems
        )
    ]
    projects = _newest_first(projects)
    moves["projects"] = {pick: i for i, (pick, _) in enumerate(projects)}

    skills = []
    for pick in answer.skills:
        sources = [
            i for _, i, _ in _picked("skills", pick.sources, master.skills, problems)
        ]
        levels: list[SkillLevel | None] = [master.skills[i].level for i in sources]
        skills.append(
            TailoredSkill(name=pick.name, level=_lowest(levels), sources=sources)
        )
    moves["skills"] = {i: i for i in range(len(skills))}

    education = _newest_first(
        [
            (pick, school)
            for pick, _, school in _picked(
                "education", answer.education, master.education, problems
            )
        ]
    )
    moves["education"] = {pick: i for i, (pick, _) in enumerate(education)}

    languages = _picked("languages", answer.languages, master.languages, problems)
    moves["languages"] = {pick: i for i, (pick, _, _) in enumerate(languages)}
    qualifications = _picked(
        "qualifications", answer.qualifications, master.qualifications, problems
    )
    moves["qualifications"] = {pick: i for i, (pick, _, _) in enumerate(qualifications)}
    portfolio = _picked("portfolio", answer.portfolio, master.portfolio, problems)
    moves["portfolio"] = {pick: i for i, (pick, _, _) in enumerate(portfolio)}

    cv = TailoredCV(
        headline=answer.headline,
        summary=_full_stops(answer.summary),
        experience=[job for _, job in experience],
        projects=[project for _, project in projects],
        skills=skills,
        education=[school for _, school in education],
        languages=[language for _, _, language in languages],
        qualifications=[q for _, _, q in qualifications],
        portfolio=[item for _, _, item in portfolio],
        stretches=[
            Stretch(path=path, before=s.before)
            for s in answer.stretches
            if (path := _moved(s.path, moves)) is not None
        ],
        why=" ".join(answer.why.split()),
    )
    return cv, problems


def _picked[T](
    section: str, indexes: Sequence[int], items: Sequence[T], problems: list[str]
) -> list[tuple[int, int, T]]:
    """(place in the answer, index in the master, item) for each good index."""
    seen: set[int] = set()
    kept = []
    for pick, index in enumerate(indexes):
        if not 0 <= index < len(items):
            problems.append(f"{section}: no item {index}")
        elif index in seen:
            problems.append(f"{section}: item {index} twice")
        else:
            seen.add(index)
            kept.append((pick, index, items[index]))
    return kept


def _newest_first[T: (TailoredJob, TailoredProject, School)](
    items: list[tuple[int, T]],
) -> list[tuple[int, T]]:
    def key(pair: tuple[int, T]) -> tuple[bool, str, str]:
        item = pair[1]
        now = (
            ongoing(item)
            if isinstance(item, School)
            else getattr(item, "current", False)
        )
        return (now, item.end or "", item.start or "")

    return sorted(items, key=key, reverse=True)


def _no_full_stop(bullet: str) -> str:
    """A bullet without its closing full stop, for one style in every CV; a short last
    word ("stb.", "Kft.") is an abbreviation and keeps it."""
    text = bullet.rstrip()
    last = text.rsplit(maxsplit=1)[-1] if text else ""
    if text.endswith(".") and not text.endswith("..") and len(last) > 4:
        return text[:-1]
    return text


def _full_stops(summary: str) -> str:
    """The summary with a full stop at the end of every line, for one style ("the
    sentence just ends without ending", the author, 2026-11-11); blank lines go."""
    lines = [line.strip() for line in summary.splitlines() if line.strip()]
    return "\n".join(line if line[-1] in ".!?" else f"{line}." for line in lines)


def _lowest(levels: Sequence[SkillLevel | None]) -> SkillLevel | None:
    """A merged skill's level: the lowest of its sources, so the CV never claims more
    than the master CV; none when a source has none (its level is unknown)."""
    if not levels or None in levels:
        return None
    return min(levels, key=lambda level: _LEVELS.index(level))  # pyright: ignore[reportArgumentType]


def _moved(path: str, moves: dict[str, dict[int, int]]) -> str | None:
    """A stretch path in the answer's numbering, in the CV's; None if its item went."""
    match = _ITEM_PATH.fullmatch(path)
    if match is None or match.group(1) not in moves:
        return path
    new = moves[match.group(1)].get(int(match.group(2)))
    return None if new is None else f"{match.group(1)}[{new}]{match.group(3)}"
