"""Short texts on applied jobs ("In short"): the worker writes them, the web reads them."""

import sqlite3
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Brief:
    """One or two sentences each; company None when the ad doesn't say what it does."""

    company_hu: str | None
    company_en: str | None
    job_hu: str
    job_en: str


def save_brief(
    conn: sqlite3.Connection, posting_id: int, brief: Brief, *, at: datetime
) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO posting_briefs"
        " (posting_id, company_hu, company_en, job_hu, job_en, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (
            posting_id,
            brief.company_hu,
            brief.company_en,
            brief.job_hu,
            brief.job_en,
            at.isoformat(timespec="seconds"),
        ),
    )


def brief_of(conn: sqlite3.Connection, posting_id: int) -> Brief | None:
    row = conn.execute(
        "SELECT company_hu, company_en, job_hu, job_en FROM posting_briefs"
        " WHERE posting_id = ?",
        (posting_id,),
    ).fetchone()
    return Brief(*row) if row else None


def without_brief(
    conn: sqlite3.Connection, logins: Collection[str], *, skip: Collection[int] = ()
) -> sqlite3.Row | None:
    """The newest applied job of these accounts with an ad text and no brief yet:
    its id, title, company and text. `skip`: posting ids to leave out."""
    return conn.execute(
        "SELECT p.id, p.title, p.company, x.text FROM decisions d"
        " JOIN profiles a ON a.id = d.profile_id"
        " JOIN postings p ON p.id = d.posting_id"
        " JOIN posting_details x ON x.posting_id = p.id"
        " WHERE d.swipe = 'like' AND d.applied_at IS NOT NULL"
        f" AND a.login IN ({', '.join('?' * len(logins))})"
        f" AND p.id NOT IN ({', '.join('?' * len(skip))})"
        " AND x.status = 'ok' AND x.text <> ''"
        " AND NOT EXISTS (SELECT 1 FROM posting_briefs b WHERE b.posting_id = p.id)"
        " ORDER BY d.applied_at DESC, d.id DESC LIMIT 1",
        (*logins, *skip),
    ).fetchone()
