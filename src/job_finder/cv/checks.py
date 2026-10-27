"""Code checks on a master CV: they add to what the AI marked as unsure."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from job_finder.cv.model import Job, MasterCV, Project, School


@dataclass(frozen=True)
class Flag:
    path: str  # the field, e.g. experience[1].end
    reason: str  # a strings key, e.g. cv.flag.future


def date_flags(
    section: str, items: Sequence[Job | School | Project], *, today: date
) -> list[Flag]:
    """Dates in one section that don't add up.

    `section` is the list's name in the CV ("experience", "education", "projects");
    each flag's path is `<section>[i].start` or `<section>[i].end`. Dates are "YYYY" or
    "YYYY-MM" strings, or None (missing dates are not flagged here).

    Flags, in item order:
    - end before start -> `<section>[i].end`, "cv.flag.end_before_start"
      (a year-only date against a month of the same year is fine both ways);
    - start after this month -> `<section>[i].start`, "cv.flag.future";
    - end after this month -> `<section>[i].end`, "cv.flag.future";
    - `current` true (only Job has it) and an end -> `<section>[i].end`,
      "cv.flag.current_with_end".

    Example: date_flags("experience", [job from "2021-05" to "2020"], today=...)
    == [Flag("experience[0].end", "cv.flag.end_before_start")]
    """
    this_month = today.strftime("%Y-%m")
    flags: list[Flag] = []
    for i, item in enumerate(items):
        path = f"{section}[{i}]"
        start, end = item.start, item.end
        if start and end and _before(end, start):
            flags.append(Flag(f"{path}.end", "cv.flag.end_before_start"))
        if start and _before(this_month, start):
            flags.append(Flag(f"{path}.start", "cv.flag.future"))
        if end and _before(this_month, end):
            flags.append(Flag(f"{path}.end", "cv.flag.future"))
        if end and getattr(item, "current", False):
            flags.append(Flag(f"{path}.end", "cv.flag.current_with_end"))
    return flags


def _before(a: str, b: str) -> bool:
    """Is date `a` before `b`? A bare year matches any month of that year."""
    if len(a) == 4 or len(b) == 4:
        return a[:4] < b[:4]
    return a < b


def cv_flags(cv: MasterCV, *, today: date) -> list[Flag]:
    """Everything code finds odd in a CV: dates, and fields most CVs fill."""
    flags = [
        *date_flags("experience", cv.experience, today=today),
        *date_flags("education", cv.education, today=today),
        *date_flags("projects", cv.projects, today=today),
    ]
    if not cv.experience and not cv.education:
        flags.append(Flag("experience", "cv.flag.no_history"))
    if not cv.skills:
        flags.append(Flag("skills", "cv.flag.empty"))
    if not cv.languages:
        flags.append(Flag("languages", "cv.flag.empty"))
    for i, job in enumerate(cv.experience):
        if not job.tasks:
            flags.append(Flag(f"experience[{i}].tasks", "cv.flag.empty"))
        if job.end is None and not job.current:
            flags.append(Flag(f"experience[{i}].end", "cv.flag.no_end"))
    return flags


# Fields a translation must keep exactly: dates, levels and names are facts. A skill's
# name may be a word to translate (a soft skill), so renamed_skills() marks it instead.
_KEPT = {
    "experience": ("employer", "start", "end", "current"),
    "education": ("school", "start", "end"),
    "skills": ("level",),
    "languages": (),
    "projects": ("name", "tools", "start", "end"),
    "qualifications": ("name", "year"),
}
_COUNTED = {"experience": ("tasks", "achievements")}


def translation_problems(source: MasterCV, out: MasterCV) -> list[str]:
    """How a translation changed the facts; empty when it only changed the words."""
    problems: list[str] = []
    for section, fields in _KEPT.items():
        was, now = getattr(source, section), getattr(out, section)
        if len(now) != len(was):
            problems.append(f"{section}: {len(now)} items, was {len(was)}")
            continue
        for i, (a, b) in enumerate(zip(was, now, strict=True)):
            for name in fields:
                if getattr(a, name) != getattr(b, name):
                    problems.append(
                        f"{section}[{i}].{name}: {getattr(b, name)!r},"
                        f" was {getattr(a, name)!r}"
                    )
            for name in _COUNTED.get(section, ()):
                if len(getattr(a, name)) != len(getattr(b, name)):
                    problems.append(
                        f"{section}[{i}].{name}: {len(getattr(b, name))} items,"
                        f" was {len(getattr(a, name))}"
                    )
    return problems


def renamed_skills(source: MasterCV, out: MasterCV) -> list[str]:
    """Paths of the skills a translation renamed: the draft highlights them."""
    return [
        f"skills[{i}].name"
        for i, (a, b) in enumerate(zip(source.skills, out.skills, strict=False))
        if a.name != b.name
    ]
