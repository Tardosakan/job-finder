"""AI facts per posting (one row per prompt version) and the API call log."""

import sqlite3
from collections.abc import Sequence
from datetime import datetime
from typing import TYPE_CHECKING

from job_finder.apply_values import Pay
from job_finder.extract.facts import EnglishWords, Facts

if TYPE_CHECKING:  # the web app reads facts and must not import the AI client
    from job_finder.extract.ai import Usage


def pending_extractions(
    conn: sqlite3.Connection,
    *,
    prompt_version: str,
    limit: int,
    also_good: Sequence[str] = (),
) -> list[sqlite3.Row]:
    """The open ads without facts of `prompt_version` (or of one in `also_good`)."""
    versions = list(dict.fromkeys((prompt_version, *also_good)))
    marks = ", ".join("?" * len(versions))
    return conn.execute(
        "SELECT p.id AS posting_id, p.title, p.location, p.experience, p.requirements,"
        " d.text, d.structured FROM postings p"
        " JOIN posting_details d ON d.posting_id = p.id AND d.status = 'ok'"
        " WHERE p.owner_id IS NULL AND p.duplicate_of IS NULL AND p.closed_at IS NULL"
        " AND NOT EXISTS ("
        "  SELECT 1 FROM extractions e WHERE e.posting_id = p.id"
        f"  AND e.prompt_version IN ({marks}))"
        " ORDER BY p.first_seen DESC, p.id LIMIT ?",
        (*versions, limit),
    ).fetchall()


def save_extraction(
    conn: sqlite3.Connection,
    posting_id: int,
    *,
    model: str,
    prompt_version: str,
    facts: Facts | None,
    error: str | None,
    created_at: datetime,
) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO extractions (posting_id, model, prompt_version, status,"
        " facts, error, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            posting_id,
            model,
            prompt_version,
            "ok" if facts is not None else "failed",
            facts.model_dump_json() if facts is not None else None,
            error,
            created_at.isoformat(timespec="seconds"),
        ),
    )


def untranslated(conn: sqlite3.Connection, *, limit: int) -> list[sqlite3.Row]:
    """The open ads whose newest facts have no English words: the facts' row id, the
    ad's title and the facts, newest ad first."""
    return conn.execute(
        "SELECT e.id, p.title, e.facts FROM postings p JOIN extractions e ON e.id = ("
        "  SELECT x.id FROM extractions x WHERE x.posting_id = p.id"
        "  AND x.status = 'ok' ORDER BY x.created_at DESC, x.id DESC LIMIT 1)"
        " WHERE p.owner_id IS NULL AND p.duplicate_of IS NULL AND p.closed_at IS NULL"
        " AND json_extract(e.facts, '$.english') IS NULL"
        " ORDER BY p.first_seen DESC, p.id LIMIT ?",
        (limit,),
    ).fetchall()


def save_english(
    conn: sqlite3.Connection, extraction_id: int, english: EnglishWords
) -> None:
    """Add the English words to stored facts; nothing else in them changes."""
    conn.execute(
        "UPDATE extractions SET facts = json_set(facts, '$.english', json(?))"
        " WHERE id = ?",
        (english.model_dump_json(), extraction_id),
    )


def latest_extraction(conn: sqlite3.Connection, posting_id: int) -> sqlite3.Row | None:
    """The newest successful extraction (any prompt version) of a posting."""
    return conn.execute(
        "SELECT * FROM extractions WHERE posting_id = ? AND status = 'ok'"
        " ORDER BY created_at DESC, id DESC LIMIT 1",
        (posting_id,),
    ).fetchone()


def latest_facts(conn: sqlite3.Connection, posting_id: int) -> Facts | None:
    row = latest_extraction(conn, posting_id)
    return Facts.model_validate_json(row["facts"]) if row else None


def delete_failed(conn: sqlite3.Connection, *, prompt_version: str) -> int:
    return conn.execute(
        "DELETE FROM extractions WHERE status = 'failed' AND prompt_version = ?",
        (prompt_version,),
    ).rowcount


def log_ai_call(
    conn: sqlite3.Connection,
    *,
    run_id: int | None,
    posting_id: int | None,
    purpose: str,
    model: str,
    prompt_version: str,
    outcome: str,
    usage: "Usage",
    at: datetime,
    error: str | None = None,
    profile_id: int | None = None,
) -> None:
    conn.execute(
        "INSERT INTO ai_calls (run_id, posting_id, purpose, model, prompt_version, outcome,"
        " input_tokens, output_tokens, cache_write_tokens, cache_read_tokens, at, error,"
        " profile_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            run_id,
            posting_id,
            purpose,
            model,
            prompt_version,
            outcome,
            usage.input_tokens,
            usage.output_tokens,
            usage.cache_write_tokens,
            usage.cache_read_tokens,
            at.isoformat(timespec="seconds"),
            error,
            profile_id,
        ),
    )


def usage_rows(
    conn: sqlite3.Connection, *, since: str, until: str | None = None
) -> list[sqlite3.Row]:
    """AI calls per day, purpose and model, newest day first.

    since and until are ISO days; until is not included. failed counts outcome 'error'.
    """
    return conn.execute(
        "SELECT substr(at, 1, 10) AS day, purpose, model, count(*) AS calls,"
        " sum(outcome = 'error') AS failed,"
        " sum(input_tokens) AS input_tokens, sum(output_tokens) AS output_tokens,"
        " sum(cache_write_tokens) AS cache_write_tokens,"
        " sum(cache_read_tokens) AS cache_read_tokens"
        " FROM ai_calls WHERE substr(at, 1, 10) >= ?"
        " AND (? IS NULL OR substr(at, 1, 10) < ?)"
        " GROUP BY day, purpose, model ORDER BY day DESC, purpose, model",
        (since, until, until),
    ).fetchall()


def credit_failures(conn: sqlite3.Connection, *, since: datetime) -> int:
    """AI calls since that moment that failed because the account's credit ran out.

    Compared as moments (julianday), not text: a stamp's UTC offset changes with the
    clocks, so "+02:00" and "+01:00" stamps don't sort as strings."""
    return conn.execute(
        "SELECT count(*) FROM ai_calls WHERE outcome = 'error'"
        " AND error LIKE '%credit balance%' AND julianday(at) >= julianday(?)",
        (since.isoformat(timespec="seconds"),),
    ).fetchone()[0]


def other_failures(conn: sqlite3.Connection, *, day: str) -> int:
    """AI calls on that local day (ISO) that failed for a reason other than credit."""
    return conn.execute(
        "SELECT count(*) FROM ai_calls WHERE outcome = 'error'"
        " AND COALESCE(error, '') NOT LIKE '%credit balance%'"
        " AND substr(at, 1, 10) = ?",
        (day,),
    ).fetchone()[0]


def pay_facts(
    conn: sqlite3.Connection, *, since: str
) -> list[tuple[int, str | None, str, str, Pay]]:
    """Every found ad first seen on or after `since` (ISO date) whose newest facts state
    pay: (posting id, role family, job type, title, its pay). Duplicates and jobs added by
    hand are left out. For the expected-salary suggestion (apply_values.py)."""
    rows = conn.execute(
        "SELECT p.id, json_extract(e.facts, '$.role_family'),"
        " json_extract(e.facts, '$.job_type'),"
        " json_extract(e.facts, '$.salary_min_huf'),"
        " json_extract(e.facts, '$.salary_max_huf'),"
        " json_extract(e.facts, '$.salary_period'),"
        " json_extract(e.facts, '$.weekly_hours'), p.title"
        " FROM extractions e JOIN postings p ON p.id = e.posting_id"
        " WHERE e.id IN (SELECT max(id) FROM extractions WHERE status = 'ok'"
        "  GROUP BY posting_id)"
        " AND p.owner_id IS NULL AND p.duplicate_of IS NULL AND p.first_seen >= ?"
        " AND json_extract(e.facts, '$.salary_period') != 'unknown'",
        (since,),
    ).fetchall()
    return [
        (
            row[0],
            row[1],
            row[2] or "",
            row[7] or "",
            Pay(row[3], row[4], row[5], row[6]),
        )
        for row in rows
    ]
