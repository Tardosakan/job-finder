"""AI facts per posting (one row per prompt version) and the API call log."""

import sqlite3
from datetime import datetime

from job_finder.extract.ai import Usage
from job_finder.extract.facts import Facts


def pending_extractions(
    conn: sqlite3.Connection, *, prompt_version: str, limit: int
) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT p.id AS posting_id, p.title, d.text FROM postings p"
        " JOIN posting_details d ON d.posting_id = p.id AND d.status = 'ok'"
        " WHERE p.duplicate_of IS NULL AND p.closed_at IS NULL AND NOT EXISTS ("
        "  SELECT 1 FROM extractions e WHERE e.posting_id = p.id AND e.prompt_version = ?)"
        " ORDER BY p.first_seen DESC, p.id LIMIT ?",
        (prompt_version, limit),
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


def latest_facts(conn: sqlite3.Connection, posting_id: int) -> Facts | None:
    row = conn.execute(
        "SELECT facts FROM extractions WHERE posting_id = ? AND status = 'ok'"
        " ORDER BY created_at DESC, id DESC LIMIT 1",
        (posting_id,),
    ).fetchone()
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
    usage: Usage,
    at: datetime,
) -> None:
    conn.execute(
        "INSERT INTO ai_calls (run_id, posting_id, purpose, model, prompt_version, outcome,"
        " input_tokens, output_tokens, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            run_id,
            posting_id,
            purpose,
            model,
            prompt_version,
            outcome,
            usage.input_tokens,
            usage.output_tokens,
            at.isoformat(timespec="seconds"),
        ),
    )
