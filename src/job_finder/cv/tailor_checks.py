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
from job_finder.cv.checks import _texts, contact_in_body, doubled_word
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


_TOKEN = re.compile(r"\d+(?:[.,]\d+)+[^\s,;()/]*|[^\s,;()/]+")
_BULLET = re.compile(r"^\s*[-–—•*·]+\s+")
_RUN = re.compile(r"\d+(?:[.,]\d+)*")  # a number, whole: 1.5, 2,000
_QUOTES = "\"'„“”‘’«»"
_TRAILING = ".,:!?"
_ENDS_SENTENCE = (".", "!", "?")
# Master CV fields that hold a name, not a sentence: a final dot there is part of it.
_NAME_FIELDS = frozenset(
    {"employer", "school", "issuer", "name", "title", "degree", "field", "place"}
)
# Hungarian case endings a name may carry (Linuxon, Dockerrel, Kft.-nél).
_SUFFIXES = (
    "on", "en", "ön", "n", "val", "vel", "ban", "ben", "ba", "be", "ból", "ből",
    "ról", "ről", "tól", "től", "nál", "nél", "hoz", "hez", "höz", "ra", "re",
    "t", "ot", "et", "at", "öt", "ként", "os", "es", "ös", "nak", "nek", "ig",
)  # fmt: skip
_LENGTHENED = {"á": "a", "é": "e"}  # Java → Javát, Excel... → -é


def _raw_words(line: str) -> list[str]:
    return _TOKEN.findall(_BULLET.sub("", line))


def _tokens(
    text: str, *, lone: bool = False, known: Collection[str] = (), colon: bool = False
) -> Iterator[tuple[str, bool]]:
    """(word, whether it starts a sentence) for each word of the text.

    Words split on spaces and `,;()/`, but a number keeps its `.` and `,` (2,000);
    `+#.-` stay inside a word; quotes and a trailing `.,:!?` go. A sentence starts at
    a line start, after a bullet and after `. ! ?`, but not after a known abbreviation
    (a dotted word in `known`, such as "kft."); with `colon` also after `:`. With
    `lone` (a skill name) the first word doesn't start one.
    """
    ends = (*_ENDS_SENTENCE, ":") if colon else _ENDS_SENTENCE
    for line in text.splitlines():
        start = not lone
        for raw in _raw_words(line):
            word = _clean(raw)
            if word:
                yield word, start
            bare = raw.rstrip(_QUOTES)
            start = bare.endswith(ends) and bare.lstrip(_QUOTES).casefold() not in known


def _clean(word: str) -> str:
    return word.strip(_QUOTES).rstrip(_TRAILING).strip(_QUOTES)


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
    each hyphenated word, and every number in it, whole and without its unit ("40%"
    gives "40", "2,000" stays "2,000").

    An abbreviation is also kept with its dot ("kft."), so it doesn't end a sentence:
    a dotted word of a name field (employer, school...), or one followed by a
    lower-case word.
    """
    known: set[str] = set()
    for path, text in _texts(master.model_dump()):
        known.update(_RUN.findall(text))
        name_field = path.rsplit(".", 1)[-1] in _NAME_FIELDS
        for line in text.splitlines():
            raws = _raw_words(line)
            for i, raw in enumerate(raws):
                word = _clean(raw)
                if not word:
                    continue
                folded = word.casefold()
                known.add(folded)
                known.update(_clean(p) for p in folded.split("-") if _clean(p))
                dotted = raw.strip(_QUOTES)
                following = _clean(raws[i + 1]) if i + 1 < len(raws) else ""
                if dotted.endswith(".") and (name_field or following[:1].islower()):
                    known.add(dotted.casefold())
    return known


def ad_names(ad_text: str) -> set[str]:
    """The name-like words of the ad (and their name-like hyphen parts), case-folded.

    The same rules as `new_claims`, except that `:` ends a sentence here: ads are
    lists ("Elvárások: Felsőfokú végzettség"), and a heading's next word is no name.
    """
    names: set[str] = set()
    for word, start in _tokens(ad_text, colon=True):
        if _name_like(word, start):
            names.add(word.casefold())
            names.update(
                _clean(part).casefold()
                for i, part in enumerate(word.split("-"))
                if _clean(part) and _name_like(_clean(part), start and i == 0)
            )
    return names


def new_claims(
    text: str,
    known: set[str],
    *,
    lone: bool = False,
    ad_names: Collection[str] = frozenset(),
) -> list[str]:
    """The numbers and the name-like words of `text` that are not in `known`, in
    order, without repeats.

    A name-like word counts as known when it is in `known` (case-folded), when it is a
    known word with one Hungarian case ending (Linuxon, Dockerrel), or, when it is
    hyphenated (Kft.-nél, C#-ban), when each name-like part is. Any word the ad names
    (`ad_names`) is a claim wherever it stands and however it is written (nginx), unless
    it is known. A word with a digit but no other sign of a name (20-at) is checked by
    its numbers only. `lone` is for a text that is a name on its own (a skill name):
    its first word counts too.
    """
    found: list[str] = []
    seen: set[str] = set()

    def hit(claim: str) -> None:
        if claim.casefold() not in seen:
            seen.add(claim.casefold())
            found.append(claim)

    for word, start in _tokens(text, lone=lone, known=known):
        if (_name_like(word, start) or _in_ad(word, ad_names)) and not _known_name(
            word, start, known
        ):
            hit(word)
            continue
        for run in _RUN.findall(word):
            if run not in known:
                hit(run)
    return found


def _stems(folded: str) -> Iterator[str]:
    """The word without one Hungarian case ending (Linuxon → linux, Dockerrel → docker)."""
    candidates = [folded[: -len(s)] for s in _SUFFIXES if folded.endswith(s)]
    # -val/-vel assimilates to a consonant: Docker + rel, Splunk + kal.
    if folded.endswith(("al", "el")) and len(folded) > 4 and folded[-3] == folded[-4]:
        candidates.append(folded[:-3])
    for stem in candidates:
        if len(stem) >= 2:
            yield stem
            if stem[-1] in _LENGTHENED:
                yield stem[:-1] + _LENGTHENED[stem[-1]]


def _known_word(word: str, known: set[str]) -> bool:
    folded = word.casefold()
    return folded in known or any(stem in known for stem in _stems(folded))


def _in_ad(word: str, ad_names: Collection[str]) -> bool:
    if not ad_names:
        return False
    folded = word.casefold()
    return folded in ad_names or any(stem in ad_names for stem in _stems(folded))


def _known_name(word: str, start: bool, known: set[str]) -> bool:
    if _known_word(word, known):
        return True
    parts = [_clean(part) for part in word.split("-")]
    if len(parts) < 2 or not all(parts):
        return False
    return all(
        _known_word(part, known) or not _name_like(part, start and i == 0)
        for i, part in enumerate(parts)
    )


# The summary's goal line: a wish, not a claim (the author, 2026-11-11: "Goal: to grow
# in DevOps" blocked the approval). The prompt says so too: never a stretch.
_GOAL_LABELS = ("célom:", "goal:")


def _without_goal(summary: str) -> str:
    """The summary without its goal line, for the new-claims check."""
    return "\n".join(
        line
        for line in summary.splitlines()
        if not line.strip().casefold().startswith(_GOAL_LABELS)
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


def tailor_marks(
    cv: TailoredCV,
    master: MasterCV,
    style: Style,
    *,
    ad_names: Collection[str] = frozenset(),
) -> list[Mark]:
    """What the check screen highlights.

    🔴 `cv.mark.new_claim` on a free text with a number or a name the master CV
    doesn't have (`new_claims()`, with the ad's names); 🔴 `cv.mark.no_source` on a
    skill that stands for no master skill (its new words are 🔴 too);
    🟡 `cv.mark.broader_name` on a skill named unlike any of its sources: a skill with
    a source never gets a 🔴 new_claim, its new words go into this mark's detail
    ("new: SIEM; for: Splunk basics");
    🟡 `cv.mark.raised_level` on a job's bullets with a lead word its master job lacks;
    🟡 `cv.mark.stretch` on each stretch the AI declared (whose path still exists).
    """
    known = vocabulary(master)
    marks: list[Mark] = []
    for path, text, lone in _free_texts(cv):
        if path.startswith("skills["):
            continue
        if path == "summary":
            text = _without_goal(text)
        claims = new_claims(text, known, lone=lone, ad_names=ad_names)
        if claims:
            marks.append(Mark(path, "red", "cv.mark.new_claim", ", ".join(claims)))
    # A root said twice ("Technical technician"): 🟡, the author rewords or confirms.
    for path, text, _ in _free_texts(cv):
        doubled = doubled_word(text)
        if doubled:
            marks.append(Mark(path, "yellow", "cv.mark.doubled", doubled))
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
        path = f"skills[{i}].name"
        names = [master.skills[s].name for s in skill.sources if s < len(master.skills)]
        claims = new_claims(skill.name, known, lone=True, ad_names=ad_names)
        if not names:
            marks.append(Mark(f"skills[{i}]", "red", "cv.mark.no_source", ""))
            if claims:
                marks.append(Mark(path, "red", "cv.mark.new_claim", ", ".join(claims)))
        elif claims or skill.name.casefold() not in {n.casefold() for n in names}:
            detail = ", ".join(names)
            if claims:
                detail = f"new: {', '.join(claims)}; for: {detail}"
            marks.append(Mark(path, "yellow", "cv.mark.broader_name", detail))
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


# A dash glued inside a Hungarian word: the AI once wrote "eszkal—tam".
_GARBLED = re.compile(r"[^\W\d_]—[^\W\d_]")
# "kezeltem", "eszkaláltam", "rendbe tettem": the author's chosen bullet voice.
_FIRST_PERSON_PAST = re.compile(r"\wt[ae]m\b", re.IGNORECASE)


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
    look Hungarian); a Hungarian bullet with no first person past verb ("kezeltem")
    → `cv.problem.voice: <path>`; in Hungarian, a dash inside a word ("eszkal—tam")
    → `cv.problem.garbled: <path>`; contact details anywhere → `cv.problem.contact`; an empty summary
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
    if language == "hu":
        for path, text, _ in texts:
            if _GARBLED.search(text):
                problems.append(f"cv.problem.garbled: {path}")
        for i, job in enumerate(cv.experience):
            path = f"experience[{i}].bullets"
            if any(p.endswith(f": {path}") for p in problems):
                continue  # wrong language or garbled says it already
            for k, bullet in enumerate(job.bullets):
                if not _FIRST_PERSON_PAST.search(bullet):
                    problems.append(f"cv.problem.voice: experience[{i}].bullets[{k}]")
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
