"""Code checks on a master CV: they add to what the AI marked as unsure."""

import itertools
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel

from job_finder.cv.links import display_url
from job_finder.cv.model import Contact, Job, MasterCV, Project, School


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


def cv_flags(
    cv: MasterCV, *, today: date, contact: Contact | None = None
) -> list[Flag]:
    """Everything code finds odd in a CV: dates, fields most CVs fill, and contact
    details in the body (they must stay in contact, which no later AI call gets)."""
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
    if contact is not None:
        flags += [
            Flag(p, "cv.flag.contact_in_body") for p in contact_in_body(cv, contact)
        ]
    return flags


def contact_in_body(cv: BaseModel, contact: Contact) -> list[str]:
    """Paths of CV fields (master or tailored) that hold the name, email, phone or a
    link."""
    words = [w.casefold() for w in (contact.name, contact.email, *contact.links) if w]
    profiles = {_same_link(link) for link in contact.links}
    phone = _digits(contact.phone or "")
    found = []
    for path, text in _texts(cv.model_dump()):
        if path.endswith(".url"):
            # A link to the person's work may sit under a profile link (a repo under
            # github.com/szabo); only the same link counts, however it is written.
            if _same_link(text) in profiles:
                found.append(path)
            continue
        folded = text.casefold()
        if any(w in folded for w in words) or (
            len(phone) >= 7 and phone in _digits(text)
        ):
            found.append(path)
    return found


def _same_link(url: str) -> str:
    return display_url(url).casefold()


def _texts(data: object, path: str = "") -> list[tuple[str, str]]:
    """(path, text) for every text field; a list of strings counts as one field."""
    if isinstance(data, dict):
        return [
            pair
            for key, value in data.items()
            for pair in _texts(value, f"{path}.{key}" if path else key)
        ]
    if isinstance(data, list):
        if all(isinstance(item, str) for item in data):
            return [(path, "\n".join(data))] if data else []
        return [
            pair for i, item in enumerate(data) for pair in _texts(item, f"{path}[{i}]")
        ]
    return [(path, data)] if isinstance(data, str) else []


def _digits(text: str) -> str:
    return "".join(c for c in text if c.isdigit())


# Fields a translation must keep exactly: dates, levels and names are facts. A skill's
# name may be a word to translate (a soft skill), and so may a language level written
# in words: changed_words() marks those instead. A CEFR level (B2) must stay.
_KEPT = {
    "experience": ("employer", "start", "end", "current"),
    "education": ("school", "start", "end"),
    "skills": ("level",),
    "languages": (),
    "projects": ("name", "tools", "start", "end", "url"),
    "qualifications": ("name", "issuer", "year"),
    "portfolio": ("url",),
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
            if section == "languages" and _cefr(a.level) and a.level != b.level:
                problems.append(f"languages[{i}].level: {b.level!r}, was {a.level!r}")
            for name in _COUNTED.get(section, ()):
                if len(getattr(a, name)) != len(getattr(b, name)):
                    problems.append(
                        f"{section}[{i}].{name}: {len(getattr(b, name))} items,"
                        f" was {len(getattr(a, name))}"
                    )
    return problems


_WORD = re.compile(r"[^\W\d_]+")


def doubled_word(text: str) -> str | None:
    """Two neighbouring words with the same root, as written ("Technical Technician",
    "informatikai informatikus"); None when there are none.

    The same root: both words 5 letters or more, sharing a head of 5 letters or more
    that is at least 60% of the shorter word, so compounds that only share a head
    ("ügyfélkapcsolati ügyfélszolgálat") pass.
    """
    words = list(_WORD.finditer(text))
    for a, b in itertools.pairwise(words):
        if text[a.end() : b.start()].strip():
            continue  # not neighbours: something stands between them
        x, y = a.group().casefold(), b.group().casefold()
        if min(len(x), len(y)) < 5:
            continue
        head = len(os.path.commonprefix([x, y]))
        if head >= 5 and head >= 0.6 * min(len(x), len(y)):
            return text[a.start() : b.end()]
    return None


def changed_words(source: MasterCV, out: MasterCV) -> list[str]:
    """Paths of the skill names and worded language levels a translation changed, and
    of every title, degree and field with a root said twice ("Technical Technician"):
    the draft highlights them for the author to confirm."""
    paths = [
        f"skills[{i}].name"
        for i, (a, b) in enumerate(zip(source.skills, out.skills, strict=False))
        if a.name != b.name
    ]
    paths += [
        f"languages[{i}].level"
        for i, (a, b) in enumerate(zip(source.languages, out.languages, strict=False))
        if a.level != b.level and not _cefr(a.level)
    ]
    paths += [
        f"experience[{i}].title"
        for i, job in enumerate(out.experience)
        if doubled_word(job.title)
    ]
    for i, school in enumerate(out.education):
        paths += [
            f"education[{i}].{name}"
            for name in ("degree", "field")
            if doubled_word(getattr(school, name) or "")
        ]
    return paths


_CEFR = re.compile(r"[ABC][12]")


def _cefr(level: str | None) -> bool:
    return level is not None and bool(_CEFR.fullmatch(level.strip().upper()))
