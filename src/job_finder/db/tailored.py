"""Tailored CVs: one per liked job, a draft the author edits until it is approved."""

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, cast

from job_finder.cv.paths import BadPath, get_at, remove_at, set_at, shifted_path
from job_finder.cv.tailored import EDITABLE, Stretch, TailoredCV
from job_finder.db.cv import CvLanguage
from job_finder.db.postings import LIVE_DAYS

TailoredStatus = Literal["draft", "rendering", "approved", "sent"]

# Everything but the PDF itself: the pages that list CVs should not load the bytes.
_COLUMNS = (
    "id, profile_id, decision_id, master_cv_id, language, section_set, status, cv,"
    " confirmed, problems, pages, pdf IS NOT NULL AS has_pdf, length(pdf) AS pdf_size,"
    " created_at, approved_at, sent_at"
)


@dataclass(frozen=True)
class StoredTailored:
    id: int
    profile_id: int
    decision_id: int
    master_cv_id: int | None
    language: CvLanguage
    section_set: str
    status: TailoredStatus
    cv: TailoredCV
    confirmed: list[str]
    problems: list[str]
    pages: int | None
    has_pdf: bool
    pdf_size: int | None  # bytes; the file picker reports it to the reading app
    created_at: str
    approved_at: str | None
    sent_at: str | None


def save_tailored(
    conn: sqlite3.Connection,
    profile_id: int,
    decision_id: int,
    *,
    master_cv_id: int | None,
    language: CvLanguage,
    section_set: str,
    cv: TailoredCV,
    problems: list[str],
    pdf: bytes | None,
    pages: int | None,
    at: datetime,
) -> int:
    """Store a draft, replacing that job's CV (a retry, or a new "Make CV").

    The caller runs `checkpoint_wal()` after the commit, so the old PDF and text leave
    no copy in the WAL.
    """
    conn.execute("PRAGMA secure_delete = ON")
    conn.execute("DELETE FROM tailored_cvs WHERE decision_id = ?", (decision_id,))
    cursor = conn.execute(
        "INSERT INTO tailored_cvs (profile_id, decision_id, master_cv_id, language,"
        " section_set, status, cv, problems, pdf, pages, created_at)"
        " VALUES (?, ?, ?, ?, ?, 'draft', ?, ?, ?, ?, ?)",
        (
            profile_id,
            decision_id,
            master_cv_id,
            language,
            section_set,
            cv.model_dump_json(),
            json.dumps(problems),
            pdf,
            pages,
            _stamp(at),
        ),
    )
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def get_tailored(
    conn: sqlite3.Connection, profile_id: int, tailored_id: int
) -> StoredTailored | None:
    """The CV, or None when it is not this account's."""
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM tailored_cvs WHERE id = ? AND profile_id = ?",
        (tailored_id, profile_id),
    ).fetchone()
    return _stored(row) if row else None


def tailored_for_decision(
    conn: sqlite3.Connection, profile_id: int, decision_id: int
) -> StoredTailored | None:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM tailored_cvs WHERE decision_id = ? AND profile_id = ?",
        (decision_id, profile_id),
    ).fetchone()
    return _stored(row) if row else None


def account_tailored(
    conn: sqlite3.Connection, profile_id: int
) -> dict[int, StoredTailored]:
    """The account's CVs, keyed by the liked job (decision id)."""
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM tailored_cvs WHERE profile_id = ?", (profile_id,)
    ).fetchall()
    return {row["decision_id"]: _stored(row) for row in rows}


def tailored_pdf(
    conn: sqlite3.Connection, profile_id: int, tailored_id: int
) -> bytes | None:
    """The rendered PDF, only once the author approved it."""
    row = conn.execute(
        "SELECT pdf FROM tailored_cvs WHERE id = ? AND profile_id = ?"
        " AND status = 'approved'",
        (tailored_id, profile_id),
    ).fetchone()
    return row[0] if row else None


def edit_tailored(
    conn: sqlite3.Connection,
    profile_id: int,
    tailored_id: int,
    path: str,
    value: str | list[str] | None,
) -> StoredTailored | None:
    """Change one wording of a draft; BadPath("cv.error.fact_field") for a fact.

    A row that is not a draft comes back unchanged, so the caller checks `status`
    (the web app answers 409).
    """
    stored = get_tailored(conn, profile_id, tailored_id)
    if stored is None or stored.status != "draft":
        return stored
    if not EDITABLE.fullmatch(path):
        raise BadPath("cv.error.fact_field")
    cv = set_at(stored.cv, path, value)
    # An edit can renumber the lines, so a stretch inside the field moves onto the
    # field itself: its 🟡 stays, on the whole field.
    lifted: list[Stretch] = []
    for stretch in cv.stretches:
        moved = (
            stretch.model_copy(update={"path": path})
            if _under(stretch.path, path)
            else stretch
        )
        if moved not in lifted:
            lifted.append(moved)
    cv = cv.model_copy(update={"stretches": lifted})
    confirmed = [p for p in stored.confirmed if not _under(p, path)]
    _update(conn, tailored_id, cv=cv, confirmed=confirmed)
    return get_tailored(conn, profile_id, tailored_id)


def remove_tailored_item(
    conn: sqlite3.Connection, profile_id: int, tailored_id: int, path: str
) -> StoredTailored | None:
    """Remove one list item of a draft; confirmed paths under it go, later ones shift.

    A stretch cannot be removed (BadPath), or a yellow item would vanish unconfirmed.
    A row that is not a draft comes back unchanged, so the caller checks `status`
    (the web app answers 409).
    """
    stored = get_tailored(conn, profile_id, tailored_id)
    if stored is None or stored.status != "draft":
        return stored
    if path.startswith("stretches"):
        raise BadPath("cv.error.fact_field")
    cv = remove_at(stored.cv, path)
    # Stretches move with their items, like the confirmations; one inside the removed
    # item goes with its words.
    stretches = [
        s.model_copy(update={"path": shifted})
        for s in cv.stretches
        if (shifted := shifted_path(s.path, path)) is not None
    ]
    cv = cv.model_copy(update={"stretches": stretches})
    confirmed = [
        p for p in (shifted_path(c, path) for c in stored.confirmed) if p is not None
    ]
    _update(conn, tailored_id, cv=cv, confirmed=confirmed)
    return get_tailored(conn, profile_id, tailored_id)


def confirm(
    conn: sqlite3.Connection, profile_id: int, tailored_id: int, path: str
) -> StoredTailored | None:
    """Mark a yellow item as checked by the author; BadPath if the path names nothing.

    A row that is not a draft comes back unchanged, so the caller checks `status`
    (the web app answers 409).
    """
    stored = get_tailored(conn, profile_id, tailored_id)
    if stored is None or stored.status != "draft":
        return stored
    get_at(stored.cv, path)
    if path not in stored.confirmed:
        conn.execute(
            "UPDATE tailored_cvs SET confirmed = ? WHERE id = ?",
            (json.dumps([*stored.confirmed, path]), tailored_id),
        )
    return get_tailored(conn, profile_id, tailored_id)


def set_status(
    conn: sqlite3.Connection,
    tailored_id: int,
    status: TailoredStatus,
    *,
    at: datetime,
    problems: list[str] | None = None,
    pdf: bytes | None = None,
    pages: int | None = None,
    clear_pdf: bool = False,
) -> None:
    """Move a CV to a new status; what is not given (problems, pdf, pages) stays.

    `clear_pdf` sets pdf and pages to NULL (the caller runs `checkpoint_wal()`).
    """
    sets: list[str] = ["status = ?"]
    if clear_pdf:
        conn.execute("PRAGMA secure_delete = ON")
        sets += ["pdf = NULL", "pages = NULL"]
    values: list[str | bytes | int] = [status]
    if status == "approved":
        sets.append("approved_at = ?")
        values.append(_stamp(at))
    if problems is not None:
        sets.append("problems = ?")
        values.append(json.dumps(problems))
    if pdf is not None:
        sets.append("pdf = ?")
        values.append(pdf)
    if pages is not None:
        sets.append("pages = ?")
        values.append(pages)
    conn.execute(
        f"UPDATE tailored_cvs SET {', '.join(sets)} WHERE id = ?",
        (*values, tailored_id),
    )


def send(
    conn: sqlite3.Connection, profile_id: int, decision_id: int, *, at: datetime
) -> None:
    """The job is marked applied: an approved CV is kept as sent (text only), else gone.

    The caller runs `checkpoint_wal()` after the commit.
    """
    conn.execute("PRAGMA secure_delete = ON")
    conn.execute(
        "UPDATE tailored_cvs SET status = 'sent', sent_at = ?, pdf = NULL"
        " WHERE profile_id = ? AND decision_id = ? AND status = 'approved'",
        (_stamp(at), profile_id, decision_id),
    )
    conn.execute(
        "DELETE FROM tailored_cvs WHERE profile_id = ? AND decision_id = ?"
        " AND status != 'sent'",
        (profile_id, decision_id),
    )


def expire(
    conn: sqlite3.Connection,
    *,
    now: datetime,
    keep_days: int = 30,
    live_days: int = LIVE_DAYS,
) -> int:
    """Delete CVs not sent that are old, or whose job closed or went unseen.

    The caller runs `checkpoint_wal()` after the commit.
    """
    conn.execute("PRAGMA secure_delete = ON")
    made_before = _stamp(now - timedelta(days=keep_days))
    seen_since = (now.date() - timedelta(days=live_days)).isoformat()
    return conn.execute(
        "DELETE FROM tailored_cvs WHERE status != 'sent' AND ("
        " datetime(created_at) <= datetime(?)"
        " OR decision_id IN (SELECT d.id FROM decisions d"
        f"  JOIN postings p ON p.id = d.posting_id WHERE NOT {_LIVE}))",
        (made_before, seen_since),
    ).rowcount


# The posting `p` is live while one copy in its duplicate group is open and was seen in
# the last LIVE_DAYS: a repost keeps the liked posting's CV.
# A hand-added job (owner_id) is live while it is saved: nothing ever sees it again.
_LIVE = (
    "(p.owner_id IS NOT NULL OR EXISTS (SELECT 1 FROM postings q"
    " WHERE coalesce(q.duplicate_of, q.id) = coalesce(p.duplicate_of, p.id)"
    " AND q.closed_at IS NULL AND q.last_seen >= ?))"
)


def job_live(
    conn: sqlite3.Connection,
    posting_id: int,
    *,
    now: datetime,
    live_days: int = LIVE_DAYS,
) -> bool:
    """Would `expire()` keep a CV for this posting? The worker asks before paying."""
    seen_since = (now.date() - timedelta(days=live_days)).isoformat()
    row = conn.execute(
        f"SELECT {_LIVE} FROM postings p WHERE p.id = ?", (seen_since, posting_id)
    ).fetchone()
    return bool(row and row[0])


def _update(
    conn: sqlite3.Connection, tailored_id: int, *, cv: TailoredCV, confirmed: list[str]
) -> None:
    # The PDF shows the old text, so it goes; the author's approval has to come again.
    conn.execute(
        "UPDATE tailored_cvs SET cv = ?, confirmed = ?, pdf = NULL, pages = NULL"
        " WHERE id = ?",
        (cv.model_dump_json(), json.dumps(confirmed), tailored_id),
    )


def _stored(row: sqlite3.Row) -> StoredTailored:
    return StoredTailored(
        id=row["id"],
        profile_id=row["profile_id"],
        decision_id=row["decision_id"],
        master_cv_id=row["master_cv_id"],
        language=cast(CvLanguage, row["language"]),
        section_set=row["section_set"],
        status=row["status"],
        cv=TailoredCV.model_validate_json(row["cv"]),
        confirmed=json.loads(row["confirmed"]),
        problems=json.loads(row["problems"]),
        pages=row["pages"],
        has_pdf=bool(row["has_pdf"]),
        pdf_size=row["pdf_size"],
        created_at=row["created_at"],
        approved_at=row["approved_at"],
        sent_at=row["sent_at"],
    )


def _stamp(at: datetime) -> str:
    return at.isoformat(timespec="seconds")


def _under(candidate: str, path: str) -> bool:
    """Is `candidate` the field `path` or something inside it (path[0], path.x)?"""
    return candidate == path or candidate.startswith((path + "[", path + "."))
