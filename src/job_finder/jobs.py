"""The built-in job list: every everyday job title an account can pick in My searches,
in Hungarian and English with a few close names (`data/jobs.toml`).

A picked job is searched on profession.hu by all its names, and an ad counts as one of
the account's jobs when its title (or the job title the AI read) matches a name: no AI
call (docs/superpowers/specs/2026-11-18-job-list-design.md). Web-safe: plain data.
"""

import re
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from job_finder.db.searches import normalise_keyword
from job_finder.geo import fold

JOBS_TOML = Path(__file__).parent / "data" / "jobs.toml"

# A name word this long or longer also matches a word that starts with it: Hungarian
# endings ("rendszergazdát", "rendszergazdai"). Shorter ones must match whole ("pék").
MIN_PREFIX = 4

# Words too general to mean a job on their own (folded). A name may contain them
# ("IT support munkatárs"), never be one of them alone.
GENERIC_WORDS = frozenset(
    {
        "munkatars",
        "asszisztens",
        "assistant",
        "specialist",
        "specialista",
        "szakember",
        "szakerto",
        "expert",
        "dolgozo",
        "worker",
        "employee",
        "kollega",
        "operator",
        "manager",
        "operations",
        "menedzser",
        "vezeto",
        "koordinator",
        "coordinator",
        "gyakornok",
        "intern",
        "trainee",
        "junior",
        "senior",
    }
)

# Name words that match only whole, never with an ending: "java" must not match
# "javascript".
WHOLE_WORDS = frozenset({"java"})

_WORD = re.compile(r"[0-9a-z+#]+")


@dataclass(frozen=True)
class JobEntry:
    """One job of the list: `id` is what accounts store, so names may change later."""

    id: str
    field: str
    hu: str
    en: str
    also: tuple[str, ...] = ()
    feor: str | None = None  # FEOR'08 code, for the KSH pay baseline (ksh.py)

    @property
    def names(self) -> tuple[str, ...]:
        return (self.hu, self.en, *self.also)


@cache
def load_jobs() -> dict[str, JobEntry]:
    """Every job of the list by id, in the file's order."""
    data = tomllib.loads(JOBS_TOML.read_text(encoding="utf-8"))
    return {
        raw["id"]: JobEntry(
            raw["id"],
            raw["field"],
            raw["hu"],
            raw["en"],
            tuple(raw.get("also", ())),
            raw.get("feor"),
        )
        for raw in data["job"]
    }


def job_name(entry: JobEntry, language: str) -> str:
    """The job's name in the app language: "hu" → Hungarian, anything else English."""
    return entry.hu if language == "hu" else entry.en


@cache
def _keywords(entry: JobEntry) -> tuple[str, ...]:
    return tuple(dict.fromkeys(normalise_keyword(n) for n in entry.names))


def search_keywords(entry: JobEntry) -> list[str]:
    """What profession.hu is searched for: every name, tidied, each once."""
    return list(_keywords(entry))


def _words(text: str) -> list[str]:
    return _WORD.findall(fold(text))


@cache
def _name_words(name: str) -> tuple[str, ...]:
    return tuple(_words(name))


def _word_in(word: str, text_words: list[str]) -> bool:
    if len(word) >= MIN_PREFIX and word not in WHOLE_WORDS:
        return any(w.startswith(word) for w in text_words)
    return word in text_words


def _name_matches(name: str, text_words: list[str]) -> bool:
    words = _name_words(name)
    return bool(words) and all(_word_in(w, text_words) for w in words)


def matches(entry: JobEntry, *texts: str) -> bool:
    """True when any of `texts` (an ad title, the AI's job title) holds one of the job's
    names: every word of the name, case and accents ignored, a long word with any
    ending."""
    for text in texts:
        if not text:
            continue
        text_words = _words(text)
        if any(_name_matches(n, text_words) for n in entry.names):
            return True
    return False


def match_words(entry: JobEntry, *texts: str) -> int:
    """How many words the longest of the job's names that `texts` hold has (0: none):
    "CNC programozó" (2) is a closer match for a CNC ad than "programozó" (1)."""
    best = 0
    for text in texts:
        if not text:
            continue
        text_words = _words(text)
        for name in entry.names:
            if _name_matches(name, text_words):
                best = max(best, len(_name_words(name)))
    return best


def _keys(text: str) -> tuple[frozenset[str], frozenset[str]]:
    """A text's words, and every start of its words at least MIN_PREFIX long: a name
    word is in the text when it is one of the words (short) or of the starts (long)."""
    words = _words(text)
    starts = {w[:n] for w in words for n in range(MIN_PREFIX, len(w) + 1)}
    return frozenset(words), frozenset(starts)


def _name_in(name: str, keys: tuple[frozenset[str], frozenset[str]]) -> bool:
    words, starts = keys
    name_words = _name_words(name)
    return bool(name_words) and all(
        (w in starts) if len(w) >= MIN_PREFIX and w not in WHOLE_WORDS else (w in words)
        for w in name_words
    )


@cache
def _first_word_index(ids: tuple[str, ...]) -> dict[str, tuple[tuple[int, str], ...]]:
    """The names of the jobs among `ids`, by their first word: (position in `ids`,
    name). A text can only hold a name whose first word it holds."""
    known = load_jobs()
    index: dict[str, list[tuple[int, str]]] = {}
    for position, job_id in enumerate(ids):
        entry = known.get(job_id)
        for name in entry.names if entry else ():
            words = _name_words(name)
            if words:
                index.setdefault(words[0], []).append((position, name))
    return {k: tuple(v) for k, v in index.items()}


def jobs_in(ids: Iterable[str], *texts: str) -> list[JobEntry]:
    """The jobs among `ids` (unknown ones left out) that any of `texts` holds, as
    matches(); fast, since the feed asks this for every ad: only names whose first
    word the text holds are checked."""
    picked = tuple(ids)
    index = _first_word_index(picked)
    found: set[int] = set()
    for text in texts:
        if not text:
            continue
        keys = _keys(text)
        words, starts = keys
        for first in index.keys() & (words | starts):
            for position, name in index[first]:
                if position not in found and _name_in(name, keys):
                    found.add(position)
    known = load_jobs()
    return [known[picked[p]] for p in sorted(found)]


def keyword_jobs(ids: Iterable[str], keywords: frozenset[str]) -> bool:
    """True when one of the jobs among `ids` has a search keyword in `keywords`."""
    known = load_jobs()
    return any(not keywords.isdisjoint(_keywords(known[i])) for i in ids if i in known)


def match_text(text: str) -> list[JobEntry]:
    """Every job whose names `text` holds, in the list's order."""
    return [e for e in load_jobs().values() if matches(e, text)]


def jobs_for(texts: Iterable[str], limit: int) -> list[str]:
    """The list ids the `texts` (keywords, job types) name, in order, each once, at
    most `limit`; a text that names none adds nothing."""
    found: dict[str, None] = {}
    for text in texts:
        for entry in match_text(text):
            found.setdefault(entry.id)
    return list(found)[:limit]


def suggest(query: str, limit: int = 8) -> list[JobEntry]:
    """The jobs a typed `query` may mean: a name, or a word of a name, starting with
    it (either language, accents ignored); whole-name starts first."""
    q = " ".join(_words(query))
    if not q:
        return []
    first: list[JobEntry] = []
    later: list[JobEntry] = []
    for entry in load_jobs().values():
        folded = [" ".join(_name_words(n)) for n in entry.names]
        if any(f.startswith(q) for f in folded):
            first.append(entry)
        elif any(w.startswith(q) for f in folded for w in f.split()):
            later.append(entry)
    return (first + later)[:limit]
