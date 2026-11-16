"""AI request rows: the web app queues them, the worker claims and finishes them."""

import sqlite3
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, cast

from job_finder.config import price_of

Kind = Literal[
    "cv_import",
    "cv_translate",
    "cv_tailor",
    "cv_render",
    "cv_mirror",
    "filters_draft",
    "job_read",
]
# The kinds that call the AI; cv_render only draws a PDF.
AI_KINDS = frozenset(
    {
        "cv_import",
        "cv_translate",
        "cv_tailor",
        "cv_mirror",
        "filters_draft",
        "job_read",
    }
)
Status = Literal["queued", "running", "done", "failed", "refused"]

_COLUMNS = (
    "id, profile_id, kind, status, input_name, source_cv_id, result_cv_id, error,"
    " decision_id, tailored_id, created_at"
)


@dataclass(frozen=True)
class AiRequest:
    """One request, without its input bytes (`request_input()` reads those)."""

    id: int
    profile_id: int
    kind: Kind
    status: Status
    input_name: str | None
    source_cv_id: int | None
    result_cv_id: int | None
    decision_id: int | None
    tailored_id: int | None
    error: str | None
    created_at: str


def queue_request(
    conn: sqlite3.Connection,
    profile_id: int,
    kind: Kind,
    *,
    at: datetime,
    input: bytes | None = None,
    input_name: str | None = None,
    source_cv_id: int | None = None,
    decision_id: int | None = None,
    tailored_id: int | None = None,
) -> int:
    cursor = conn.execute(
        "INSERT INTO ai_requests (profile_id, kind, input, input_name, source_cv_id,"
        " decision_id, tailored_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            profile_id,
            kind,
            input,
            input_name,
            source_cv_id,
            decision_id,
            tailored_id,
            _stamp(at),
        ),
    )
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def open_request(
    conn: sqlite3.Connection, profile_id: int, kind: Kind
) -> AiRequest | None:
    """The account's queued or running request of this kind, if any."""
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM ai_requests WHERE profile_id = ? AND kind = ?"
        " AND status IN ('queued', 'running') ORDER BY id DESC LIMIT 1",
        (profile_id, kind),
    ).fetchone()
    return _request(row) if row else None


def open_request_for(
    conn: sqlite3.Connection, profile_id: int, decision_id: int
) -> AiRequest | None:
    """The queued or running tailoring of this liked job, if any."""
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM ai_requests WHERE profile_id = ? AND decision_id = ?"
        " AND kind = 'cv_tailor' AND status IN ('queued', 'running')"
        " ORDER BY id DESC LIMIT 1",
        (profile_id, decision_id),
    ).fetchone()
    return _request(row) if row else None


def latest_for_decisions(
    conn: sqlite3.Connection, profile_id: int
) -> dict[int, AiRequest]:
    """The newest tailoring request per liked job (decision id), for the Saved page."""
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM ai_requests WHERE profile_id = ?"
        " AND kind = 'cv_tailor' AND decision_id IS NOT NULL ORDER BY id",
        (profile_id,),
    ).fetchall()
    # Ascending ids, so a later request overwrites an earlier one.
    return {row["decision_id"]: _request(row) for row in rows}


def latest_request(
    conn: sqlite3.Connection, profile_id: int, kind: Kind
) -> AiRequest | None:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM ai_requests WHERE profile_id = ? AND kind = ?"
        " ORDER BY id DESC LIMIT 1",
        (profile_id, kind),
    ).fetchone()
    return _request(row) if row else None


def unsent_mirrors(
    conn: sqlite3.Connection, profile_id: int, *, final: Collection[str]
) -> list[AiRequest]:
    """Failed or refused cv_mirror requests that can still be sent again, oldest first:
    not failed for a `final` reason, and their input still here (a retry takes it)."""
    marks = ", ".join("?" * len(final)) or "''"
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM ai_requests WHERE profile_id = ? AND kind = 'cv_mirror'"
        " AND status IN ('failed', 'refused') AND input IS NOT NULL"
        f" AND COALESCE(error, '') NOT IN ({marks}) ORDER BY id",
        (profile_id, *sorted(final)),
    ).fetchall()
    return [_request(row) for row in rows]


def claim_next(conn: sqlite3.Connection, *, at: datetime) -> AiRequest | None:
    """The oldest queued request, now marked running."""
    row = conn.execute(
        "UPDATE ai_requests SET status = 'running', started_at = ?"
        " WHERE id = (SELECT id FROM ai_requests WHERE status = 'queued'"
        " ORDER BY id LIMIT 1)"
        f" RETURNING {_COLUMNS}",
        (_stamp(at),),
    ).fetchone()
    return _request(row) if row else None


def request_input(conn: sqlite3.Connection, request_id: int) -> bytes | None:
    row = conn.execute(
        "SELECT input FROM ai_requests WHERE id = ?", (request_id,)
    ).fetchone()
    return row[0] if row else None


def finish_request(
    conn: sqlite3.Connection,
    request_id: int,
    status: Status,
    *,
    at: datetime,
    error: str | None = None,
    result_cv_id: int | None = None,
) -> None:
    conn.execute(
        "UPDATE ai_requests SET status = ?, error = ?, result_cv_id = ?,"
        " finished_at = ? WHERE id = ?",
        (status, error, result_cv_id, _stamp(at), request_id),
    )


def fail_stale(conn: sqlite3.Connection, *, at: datetime) -> int:
    """Requests left running by a worker that stopped: failed, so nobody waits."""
    return conn.execute(
        "UPDATE ai_requests SET status = 'failed', error = 'cv.error.restarted',"
        " finished_at = ? WHERE status = 'running'",
        (_stamp(at),),
    ).rowcount


def drop_pdfs(conn: sqlite3.Connection, profile_id: int) -> None:
    """Delete the account's uploaded PDFs, except one still waiting to be read
    (a failed cv_mirror keeps its input: Retry sends it again).

    secure_delete zeroes the freed pages of the database file; the WAL still holds
    copies until `checkpoint_wal()` runs after the commit.
    """
    conn.execute("PRAGMA secure_delete = ON")
    conn.execute(
        "UPDATE ai_requests SET input = NULL WHERE profile_id = ? AND input IS NOT NULL"
        " AND kind = 'cv_import' AND status NOT IN ('queued', 'running')",
        (profile_id,),
    )


def checkpoint_wal(conn: sqlite3.Connection) -> None:
    """Copy the WAL into the database and empty it, so dropped PDFs leave no copy.

    Outside a transaction only (after the commit). Best effort: a reader busy at that
    moment leaves it for the next checkpoint.
    """
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def worker_spend_usd(conn: sqlite3.Connection, *, now: datetime) -> float:
    """What the worker's AI calls (purpose cv_*, filters_draft, job_read) cost this
    calendar month, estimated."""
    rows = conn.execute(
        "SELECT model, sum(input_tokens), sum(output_tokens) FROM ai_calls"
        " WHERE (purpose LIKE 'cv\\_%' ESCAPE '\\'"
        " OR purpose IN ('filters_draft', 'job_read'))"
        " AND substr(at, 1, 7) = ?"
        " GROUP BY model",
        (now.strftime("%Y-%m"),),
    ).fetchall()
    return _priced(rows)


def account_spend_usd(
    conn: sqlite3.Connection, profile_id: int, *, now: datetime
) -> float:
    """What the account's AI calls cost on `now`'s local calendar day, estimated."""
    rows = conn.execute(
        "SELECT model, sum(input_tokens), sum(output_tokens) FROM ai_calls"
        " WHERE profile_id = ? AND substr(at, 1, 10) = ? GROUP BY model",
        (profile_id, now.date().isoformat()),
    ).fetchall()
    return _priced(rows)


def _priced(rows: list[sqlite3.Row]) -> float:
    """US dollars for (model, input tokens, output tokens) rows."""
    total = 0.0
    for model, input_tokens, output_tokens in rows:
        per_in, per_out = price_of(model)
        total += (input_tokens * per_in + output_tokens * per_out) / 1e6
    return total


def _request(row: sqlite3.Row) -> AiRequest:
    return AiRequest(
        id=row["id"],
        profile_id=row["profile_id"],
        kind=cast(Kind, row["kind"]),
        status=cast(Status, row["status"]),
        input_name=row["input_name"],
        source_cv_id=row["source_cv_id"],
        result_cv_id=row["result_cv_id"],
        decision_id=row["decision_id"],
        tailored_id=row["tailored_id"],
        error=row["error"],
        created_at=row["created_at"],
    )


def _stamp(at: datetime) -> str:
    return at.isoformat(timespec="seconds")
