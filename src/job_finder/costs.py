"""What the AI calls in `ai_calls` cost, in estimated dollars, and by what for."""

import sqlite3
from datetime import datetime, timedelta
from typing import Literal

from job_finder.config import call_usd
from job_finder.db.extractions import credit_failures, other_failures, usage_rows
from job_finder.db.requests import worker_spend_usd

Group = Literal["ads", "CVs", "other"]

# One row of `job-finder usage --csv`; the same fields as `usage_rows()` plus the cost.
CSV_HEADER = (
    "day",
    "purpose",
    "model",
    "calls",
    "failed",
    "input_tokens",
    "output_tokens",
    "cache_write_tokens",
    "cache_read_tokens",
    "usd",
)

_AD_PURPOSES = frozenset({"extract", "extract_batch", "job_read"})
# Calls sent through the Message Batches API, billed at half the normal price.
BATCH_PURPOSES = frozenset({"extract_batch"})


def usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    *,
    cache_write: int = 0,
    cache_read: int = 0,
    purpose: str = "",
) -> float:
    """The estimated cost; an unknown model counts at the highest price."""
    cost = call_usd(model, input_tokens, output_tokens, cache_write, cache_read)
    return cost / 2 if purpose in BATCH_PURPOSES else cost


def row_usd(row: sqlite3.Row) -> float:
    """The estimated cost of one usage_rows() row."""
    return usd(
        row["model"],
        row["input_tokens"],
        row["output_tokens"],
        cache_write=row["cache_write_tokens"],
        cache_read=row["cache_read_tokens"],
        purpose=row["purpose"],
    )


def group_of(purpose: str) -> Group:
    """ads: reading job ads; CVs: every cv_* request; other: the rest."""
    if purpose in _AD_PURPOSES:
        return "ads"
    if purpose.startswith("cv_"):
        return "CVs"
    return "other"


GROUPS: tuple[Group, ...] = ("ads", "CVs", "other")
CREDIT_WARNING = (
    "⚠ AI credit empty: {n} calls failed in the last 24 h. "
    "Top up at console.anthropic.com → Billing."
)

OTHER_FAILURES = (
    "{n} AI calls failed yesterday (not for credit): see `job-finder usage`."
)


def cost_message(
    conn: sqlite3.Connection, *, now: datetime, cap_usd: float
) -> str | None:
    """The morning Discord message: yesterday's cost by group, the month against the
    cap, and a warning when calls failed for credit. None when there is nothing to say.
    """
    today = now.date()
    yesterday = (today - timedelta(days=1)).isoformat()
    by_group = dict.fromkeys(GROUPS, 0.0)
    rows = usage_rows(conn, since=yesterday, until=today.isoformat())
    for row in rows:
        cost = row_usd(row)
        by_group[group_of(row["purpose"])] += cost
    month = sum(
        row_usd(row) for row in usage_rows(conn, since=today.replace(day=1).isoformat())
    )
    failed = credit_failures(conn, since=now - timedelta(hours=24))
    other = other_failures(conn, day=yesterday)
    if not rows and not failed:
        return None
    # The cap limits only the worker's calls (CVs, filters, added jobs).
    worker = worker_spend_usd(conn, now=now)
    parts = ", ".join(f"{g} ${c:.2f}" for g, c in by_group.items() if c >= 0.005)
    lines = [
        f"AI cost yesterday ≈ ${sum(by_group.values()):.2f}"
        + (f" ({parts})" if parts else ""),
        f"This month ≈ ${month:.2f} (CV work ≈ ${worker:.2f} of the ${cap_usd:.2f} cap)",
    ]
    if other:
        lines.append(OTHER_FAILURES.format(n=other))
    if failed:
        lines.append(CREDIT_WARNING.format(n=failed))
    return "\n".join(lines)
