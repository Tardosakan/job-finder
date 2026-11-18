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

_WORD = re.compile(r"[0-9a-z+#]+")


@dataclass(frozen=True)
class JobEntry:
    """One job of the list: `id` is what accounts store, so names may change later."""

    id: str
    field: str
    hu: str
    en: str
    also: tuple[str, ...] = ()

    @property
    def names(self) -> tuple[str, ...]:
        return (self.hu, self.en, *self.also)


@cache
def load_jobs() -> dict[str, JobEntry]:
    """Every job of the list by id, in the file's order."""
    data = tomllib.loads(JOBS_TOML.read_text(encoding="utf-8"))
    return {
        raw["id"]: JobEntry(
            raw["id"], raw["field"], raw["hu"], raw["en"], tuple(raw.get("also", ()))
        )
        for raw in data["job"]
    }


def job_name(entry: JobEntry, language: str) -> str:
    """The job's name in the app language: "hu" → Hungarian, anything else English."""
    return entry.hu if language == "hu" else entry.en


def search_keywords(entry: JobEntry) -> list[str]:
    """What profession.hu is searched for: every name, tidied, each once."""
    return list(dict.fromkeys(normalise_keyword(n) for n in entry.names))


def _words(text: str) -> list[str]:
    return _WORD.findall(fold(text))


@cache
def _name_words(name: str) -> tuple[str, ...]:
    return tuple(_words(name))


def _word_in(word: str, text_words: list[str]) -> bool:
    if len(word) >= MIN_PREFIX:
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
