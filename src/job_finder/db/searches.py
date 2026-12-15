"""Profiles and the saved searches the collector runs."""

import sqlite3
import unicodedata
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime

DEFAULT_PROFILE = "default"
MAX_PAGES_LIMIT = 5

# A job list name becomes a profession.hu keyword: it must fit this (tests/test_jobs.py).
# What an account may pick is the job list's cap (db/jobs.py MAX_ACCOUNT_JOBS).
MAX_KEYWORD_CHARS = 60
# What a job title needs ("C# fejlesztő", "UX/UI", "R&D", ".NET") and nothing a site's
# firewall reads as an attack: a blocked keyword stops the source for the whole run.
KEYWORD_MARKS = frozenset(" +#.-/&")

# From docs/brief.md: the author's own example profile, not a built-in default.
EXAMPLE_KEYWORDS: tuple[str, ...] = (
    "helpdesk",
    "it support",
    "service desk",
    "rendszergazda",
    "junior üzemeltető",
    "alkalmazásüzemeltető",
    "szerviztechnikus",
    "hálózatüzemeltető",
    "soc analyst",
    "it biztonság junior",
    "technical support",
    "tesztelő",
)


@dataclass(frozen=True)
class SavedSearch:
    id: int
    profile_id: int
    source: str
    keyword: str
    max_pages: int
    enabled: bool


def ensure_default_profile(conn: sqlite3.Connection) -> int:
    conn.execute(
        "INSERT OR IGNORE INTO profiles (name, created_at) VALUES (?, ?)",
        (DEFAULT_PROFILE, _now()),
    )
    return conn.execute(
        "SELECT id FROM profiles WHERE name = ?", (DEFAULT_PROFILE,)
    ).fetchone()[0]


def default_profile_id(conn: sqlite3.Connection) -> int | None:
    """Like ensure_default_profile, without writing: for read-only callers."""
    row = conn.execute(
        "SELECT id FROM profiles WHERE name = ?", (DEFAULT_PROFILE,)
    ).fetchone()
    return row[0] if row else None


def profile_names(conn: sqlite3.Connection) -> set[str]:
    return {row[0] for row in conn.execute("SELECT name FROM profiles")}


def normalise_keyword(keyword: str) -> str:
    """One space between words, case folded: "  Rendszer  Gazda " is "rendszer gazda".
    NFC first, so an "á" pasted as "a" + accent is the same search as a typed one."""
    return " ".join(unicodedata.normalize("NFC", keyword).split()).casefold()


def plain_keyword(keyword: str) -> bool:
    """Letters, digits and KEYWORD_MARKS only, and no ".." (a path-like keyword)."""
    return ".." not in keyword and all(
        c.isalnum() or c in KEYWORD_MARKS for c in keyword
    )


def add_search(
    conn: sqlite3.Connection,
    profile_id: int,
    keyword: str,
    *,
    source: str = "profession",
    max_pages: int = 2,
) -> int:
    normalised = normalise_keyword(keyword)
    if not normalised:
        raise ValueError("keyword must not be empty")
    if not 1 <= max_pages <= MAX_PAGES_LIMIT:
        raise ValueError(f"pages must be between 1 and {MAX_PAGES_LIMIT}")
    try:
        cursor = conn.execute(
            "INSERT INTO saved_searches (profile_id, source, keyword, max_pages, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (profile_id, source, normalised, max_pages, _now()),
        )
    except sqlite3.IntegrityError as exc:
        raise ValueError(f"search {normalised!r} already exists") from exc
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def list_searches(
    conn: sqlite3.Connection, profile_id: int | None = None
) -> list[SavedSearch]:
    query = (
        "SELECT id, profile_id, source, keyword, max_pages, enabled FROM saved_searches"
    )
    params: tuple[int, ...] = ()
    if profile_id is not None:
        query += " WHERE profile_id = ?"
        params = (profile_id,)
    rows = conn.execute(query + " ORDER BY id", params).fetchall()
    return [
        SavedSearch(
            r["id"],
            r["profile_id"],
            r["source"],
            r["keyword"],
            r["max_pages"],
            bool(r["enabled"]),
        )
        for r in rows
    ]


def remove_search(conn: sqlite3.Connection, profile_id: int, search_id: int) -> bool:
    """False when the account has no saved search with that id."""
    return (
        conn.execute(
            "DELETE FROM saved_searches WHERE id = ? AND profile_id = ?",
            (search_id, profile_id),
        ).rowcount
        > 0
    )


MAIN_SITE = "profession"
# Every keyword of a picked job reads this many result pages (no setting).
JOB_PAGES = 2


def job_sites(sources: Mapping[str, object]) -> set[str]:
    """The sites searched by the picked jobs' names: profession.hu (also while it is
    off: the run then says so) and every running source with `job_names = True`."""
    return {MAIN_SITE} | {
        name for name, s in sources.items() if getattr(s, "job_names", False)
    }


def planned_searches(
    conn: sqlite3.Connection, sites: Collection[str] = (MAIN_SITE,)
) -> list[tuple[str, str, int]]:
    """Every search of the run: the enabled CLI searches and every name of every job
    an account picked, on each of `sites`; each (source, keyword) once at its most
    pages. profession.hu goes first: of two copies of a job, the first stored is the
    main one."""
    # Imported here: db.jobs imports this module.
    from job_finder.db.jobs import all_picked_jobs
    from job_finder.jobs import load_jobs, search_keywords

    pages: dict[tuple[str, str], int] = {}
    for r in conn.execute(
        "SELECT source, keyword, max(max_pages) FROM saved_searches WHERE enabled = 1"
        " GROUP BY source, keyword"
    ):
        pages[(r[0], r[1])] = r[2]
    jobs = load_jobs()
    for job_id in all_picked_jobs(conn):
        for keyword in search_keywords(jobs[job_id]):
            for site in sites:
                key = (site, keyword)
                pages[key] = max(pages.get(key, 0), JOB_PAGES)
    ordered = sorted(pages.items(), key=lambda item: (item[0][0] != MAIN_SITE, item))
    return [(s, k, p) for (s, k), p in ordered]


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
