"""Code checks on a tailored CV against the master CV it was made from.

Marks are computed on read, so an inline edit is checked at once: 🔴 blocks approval,
🟡 needs the author's confirmation. Problems are rules every CV must pass.
Web-safe: pydantic and the standard library only, no AI.
"""

import re
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass
from typing import Literal

from job_finder.cv.ad import looks_hungarian
from job_finder.cv.checks import _texts, contact_in_body
from job_finder.cv.model import Contact, MasterCV
from job_finder.cv.paths import valid_paths
from job_finder.cv.style import Style
from job_finder.cv.tailored import TailoredCV


@dataclass(frozen=True)
class Mark:
    path: str  # the field, e.g. experience[1].bullets
    zone: Literal["red", "yellow"]
    reason: str  # a strings key, e.g. cv.mark.new_claim
    detail: str  # what the author is shown: the new words, the master's wording


_SPLIT = re.compile(r"[\s,;()/]+")
_BULLET = re.compile(r"^\s*[-–—•*·]+\s+")
_RUN = re.compile(r"\d+")
_QUOTES = "\"'„“”‘’«»"
_TRAILING = ".,:!?"
_ENDS_SENTENCE = (".", "!", "?", ":")


def _tokens(text: str, *, lone: bool = False) -> Iterator[tuple[str, bool]]:
    """(word, whether it starts a sentence) for each word of the text.

    Words split on spaces and `,;()/`; `+#.-` stay inside a word; quotes and a
    trailing `.,:!?` go. A sentence starts at a line start, after a bullet and after
    `. ! ? :`; with `lone` (a skill name) the first word doesn't start one.
    """
    for line in text.splitlines():
        start = not lone
        for raw in _SPLIT.split(_BULLET.sub("", line)):
            if not raw:
                continue
            word = raw.strip(_QUOTES).rstrip(_TRAILING).strip(_QUOTES)
            if word:
                yield word, start
            start = raw.rstrip(_QUOTES).endswith(_ENDS_SENTENCE)


def _name_like(word: str, start: bool) -> bool:
    """A name by its letters: an upper-case letter after the first letter (SIEM,
    PowerShell), a `#` or `+` (C#, C++), or an upper-case start mid-sentence."""
    letters = [c for c in word if c.isalpha()]
    if not letters:
        return False
    if any(c.isupper() for c in letters[1:]) or "#" in word or "+" in word:
        return True
    return word[0].isupper() and not start


def vocabulary(master: MasterCV) -> set[str]:
    """Every word of every text field of the master CV, case-folded, the parts of
    each hyphenated word, and every number in it (digits only: "40%" gives "40")."""
    known: set[str] = set()
    for _, text in _texts(master.model_dump()):
        known.update(_RUN.findall(text))
        for word, _ in _tokens(text):
            folded = word.casefold()
            known.add(folded)
            known.update(_clean(part) for part in folded.split("-") if _clean(part))
    return known


def _clean(word: str) -> str:
    return word.strip(_QUOTES).rstrip(_TRAILING).strip(_QUOTES)


def new_claims(text: str, known: set[str], *, lone: bool = False) -> list[str]:
    """The numbers and the name-like words of `text` that are not in `known`, in
    order, without repeats.

    A name-like word counts as known when it is in `known` (case-folded) or, when it
    is hyphenated (Kft.-nél, C#-ban), when each name-like part is. A word with a digit
    but no other sign of a name (20-at) is checked by its numbers only. `lone` is for a
    text that is a name on its own (a skill name): its first word counts too.
    """
    found: list[str] = []
    seen: set[str] = set()

    def hit(claim: str) -> None:
        if claim.casefold() not in seen:
            seen.add(claim.casefold())
            found.append(claim)

    for word, start in _tokens(text, lone=lone):
        if _name_like(word, start) and not _known_name(word, start, known):
            hit(word)
            continue
        for run in _RUN.findall(word):
            if run not in known:
                hit(run)
    return found


def _known_name(word: str, start: bool, known: set[str]) -> bool:
    if word.casefold() in known:
        return True
    parts = [_clean(part) for part in word.split("-")]
    if len(parts) < 2 or not all(parts):
        return False
    return all(
        part.casefold() in known or not _name_like(part, start and i == 0)
        for i, part in enumerate(parts)
    )


def _free_texts(cv: TailoredCV) -> list[tuple[str, str, bool]]:
    """(path, text, lone) for every field the AI or the author writes."""
    return [
        ("summary", cv.summary, False),
        *(
            (f"experience[{i}].bullets", "\n".join(job.bullets), False)
            for i, job in enumerate(cv.experience)
        ),
        *(
            (f"projects[{i}].description", project.description, False)
            for i, project in enumerate(cv.projects)
        ),
        *((f"skills[{i}].name", skill.name, True) for i, skill in enumerate(cv.skills)),
    ]


def tailor_marks(cv: TailoredCV, master: MasterCV, style: Style) -> list[Mark]:
    """What the check screen highlights.

    🔴 `cv.mark.new_claim` on a free text with a number or a name the master CV
    doesn't have; 🔴 `cv.mark.no_source` on a skill that stands for no master skill;
    🟡 `cv.mark.broader_name` on a skill named unlike any of its sources;
    🟡 `cv.mark.raised_level` on a job's bullets with a lead word its master job lacks;
    🟡 `cv.mark.stretch` on each stretch the AI declared (whose path still exists).
    """
    known = vocabulary(master)
    marks: list[Mark] = []
    for path, text, lone in _free_texts(cv):
        claims = new_claims(text, known, lone=lone)
        if claims:
            marks.append(Mark(path, "red", "cv.mark.new_claim", ", ".join(claims)))
    leads = [word.casefold() for word in style.lead_words]
    for i, job in enumerate(cv.experience):
        source = (
            master.experience[job.source]
            if job.source < len(master.experience)
            else None
        )
        was = "\n".join([*source.tasks, *source.achievements]) if source else ""
        raised = _raised(leads, "\n".join(job.bullets), was)
        if raised:
            marks.append(
                Mark(
                    f"experience[{i}].bullets", "yellow", "cv.mark.raised_level", raised
                )
            )
    for i, skill in enumerate(cv.skills):
        names = [master.skills[s].name for s in skill.sources if s < len(master.skills)]
        if not names:
            marks.append(Mark(f"skills[{i}]", "red", "cv.mark.no_source", ""))
        elif skill.name.casefold() not in {name.casefold() for name in names}:
            marks.append(
                Mark(
                    f"skills[{i}].name",
                    "yellow",
                    "cv.mark.broader_name",
                    ", ".join(names),
                )
            )
    for stretch in cv.stretches:
        if valid_paths(cv, [stretch.path]):
            marks.append(
                Mark(stretch.path, "yellow", "cv.mark.stretch", stretch.before)
            )
    return marks


def _raised(leads: Sequence[str], text: str, was: str) -> str:
    """The lead words (as written, case-folded) in `text` whose stem `was` lacks."""
    text, was = text.casefold(), was.casefold()
    words: list[str] = []
    for stem in leads:
        pattern = re.compile(r"(?<!\w)" + re.escape(stem) + r"\w*")
        if pattern.search(was):
            continue
        words += [m.group(0) for m in pattern.finditer(text) if m.group(0) not in words]
    return ", ".join(words)


MIN_LANGUAGE_WORDS = 6


def rule_problems(
    cv: TailoredCV,
    *,
    language: Literal["hu", "en"],
    style: Style,
    contact: Contact,
) -> list[str]:
    """The rules every tailored CV must pass, as strings keys (some with a detail).

    A banned phrase (case-folded) in a free text → `cv.problem.banned: <phrase>`; a free
    text of 6 words or more in the other language → `cv.problem.language: <path>`
    (names are left out of the language test, so "Példa Kft." doesn't make English
    look Hungarian); contact details anywhere → `cv.problem.contact`; an empty summary
    → `cv.problem.no_summary`.
    """
    texts = _free_texts(cv)
    problems: list[str] = []
    folded = [" ".join(text.casefold().split()) for _, text, _ in texts]
    for phrase in style.banned_phrases:
        needle = " ".join(phrase.casefold().split())
        if any(needle in text for text in folded):
            problems.append(f"cv.problem.banned: {phrase}")
    for path, text, lone in texts:
        if len(text.split()) < MIN_LANGUAGE_WORDS:
            continue
        plain = " ".join(
            word
            for word, start in _tokens(text, lone=lone)
            if not _name_like(word, start)
        )
        if looks_hungarian(plain) != (language == "hu"):
            problems.append(f"cv.problem.language: {path}")
    if contact_in_body(cv, contact):
        problems.append("cv.problem.contact")
    if not cv.summary.strip():
        problems.append("cv.problem.no_summary")
    return problems


def blocking(
    marks: Sequence[Mark], confirmed: Collection[str], problems: Sequence[str]
) -> bool:
    """Approval is refused: a 🔴 mark, a 🟡 mark the author hasn't confirmed, or a
    problem."""
    return bool(problems) or any(
        mark.zone == "red" or mark.path not in confirmed for mark in marks
    )
