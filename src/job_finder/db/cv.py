"""Master CVs: one draft and one approved per account and language."""

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, cast

import pydantic

from job_finder.cv.model import Contact, MasterCV
from job_finder.cv.paths import BadPath, remove_at, set_at
from job_finder.db.requests import drop_pdfs

CvLanguage = Literal["hu", "en"]
Origin = Literal["import", "translation"]


@dataclass(frozen=True)
class StoredCv:
    id: int
    profile_id: int
    language: CvLanguage
    status: Literal["draft", "approved"]
    origin: Origin
    cv: MasterCV
    contact: Contact
    unsure: list[str]
    created_at: str
    approved_at: str | None


def save_draft(
    conn: sqlite3.Connection,
    profile_id: int,
    *,
    language: CvLanguage,
    origin: Origin,
    cv: MasterCV,
    contact: Contact,
    unsure: list[str],
    at: datetime,
) -> int:
    """Store a draft, replacing the account's draft in that language."""
    conn.execute(
        "DELETE FROM master_cvs WHERE profile_id = ? AND language = ?"
        " AND status = 'draft'",
        (profile_id, language),
    )
    cursor = conn.execute(
        "INSERT INTO master_cvs (profile_id, language, status, origin, cv, contact,"
        " unsure, created_at) VALUES (?, ?, 'draft', ?, ?, ?, ?, ?)",
        (
            profile_id,
            language,
            origin,
            cv.model_dump_json(),
            contact.model_dump_json(),
            json.dumps(unsure),
            at.isoformat(timespec="seconds"),
        ),
    )
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def get_cv(conn: sqlite3.Connection, profile_id: int, cv_id: int) -> StoredCv | None:
    """The CV, or None when it is not this account's."""
    row = conn.execute(
        "SELECT * FROM master_cvs WHERE id = ? AND profile_id = ?", (cv_id, profile_id)
    ).fetchone()
    return _stored(row) if row else None


def account_cvs(conn: sqlite3.Connection, profile_id: int) -> list[StoredCv]:
    """Approved first, then drafts; Hungarian before English."""
    rows = conn.execute(
        "SELECT * FROM master_cvs WHERE profile_id = ?"
        " ORDER BY status = 'draft', language = 'en', id",
        (profile_id,),
    ).fetchall()
    return [_stored(r) for r in rows]


def approved_cv(
    conn: sqlite3.Connection, profile_id: int, language: CvLanguage
) -> StoredCv | None:
    row = conn.execute(
        "SELECT * FROM master_cvs WHERE profile_id = ? AND language = ?"
        " AND status = 'approved'",
        (profile_id, language),
    ).fetchone()
    return _stored(row) if row else None


def edit_field(
    conn: sqlite3.Connection,
    profile_id: int,
    cv_id: int,
    path: str,
    value: str | list[str] | None,
) -> StoredCv | None:
    """Change one field (contact.* edits the contact details); BadPath if it can't."""
    stored = get_cv(conn, profile_id, cv_id)
    if stored is None:
        return None
    cv, contact = stored.cv, stored.contact
    if path.startswith("contact."):
        contact = _set_contact(contact, path.removeprefix("contact."), value)
    else:
        cv = set_at(cv, path, value)
    unsure = [p for p in stored.unsure if p != path]
    _update(conn, cv_id, cv=cv, contact=contact, unsure=unsure)
    return get_cv(conn, profile_id, cv_id)


def remove_item(
    conn: sqlite3.Connection, profile_id: int, cv_id: int, path: str
) -> StoredCv | None:
    """Remove one list item; the unsure paths under it go, later ones shift down."""
    stored = get_cv(conn, profile_id, cv_id)
    if stored is None:
        return None
    cv = remove_at(stored.cv, path)
    unsure = [p for p in (_shifted(u, path) for u in stored.unsure) if p is not None]
    _update(conn, cv_id, cv=cv, contact=stored.contact, unsure=unsure)
    return get_cv(conn, profile_id, cv_id)


def approve(
    conn: sqlite3.Connection, profile_id: int, cv_id: int, *, at: datetime
) -> StoredCv | None:
    """The draft becomes the approved CV of its language; the uploaded PDF goes."""
    stored = get_cv(conn, profile_id, cv_id)
    if stored is None or stored.status == "approved":
        return stored
    conn.execute(
        "DELETE FROM master_cvs WHERE profile_id = ? AND language = ?"
        " AND status = 'approved'",
        (profile_id, stored.language),
    )
    conn.execute(
        "UPDATE master_cvs SET status = 'approved', unsure = '[]', approved_at = ?"
        " WHERE id = ?",
        (at.isoformat(timespec="seconds"), cv_id),
    )
    drop_pdfs(conn, profile_id)
    return get_cv(conn, profile_id, cv_id)


def _set_contact(
    contact: Contact, field: str, value: str | list[str] | None
) -> Contact:
    data = contact.model_dump()
    if field not in data:
        raise BadPath(f"no field 'contact.{field}'")
    data[field] = None if value == "" else value
    try:
        return Contact.model_validate(data)
    except pydantic.ValidationError as exc:
        raise BadPath(f"contact.{field}: {exc.errors()[0]['msg']}") from exc


_ITEM = re.compile(r"^(.*)\[(\d+)\]$")


def _shifted(path: str, removed: str) -> str | None:
    """`path` after the list item `removed` is gone; None if it was inside it."""
    if path == removed or path.startswith((removed + ".", removed + "[")):
        return None
    match = _ITEM.match(removed)
    assert match is not None  # remove_at accepted it, so it ends in [i]
    prefix, index = match.group(1) + "[", int(match.group(2))
    if not path.startswith(prefix):
        return path
    rest = path[len(prefix) :]
    number, _, tail = rest.partition("]")
    if not number.isdigit() or int(number) < index:
        return path
    return f"{prefix}{int(number) - 1}]{tail}"


def _update(
    conn: sqlite3.Connection,
    cv_id: int,
    *,
    cv: MasterCV,
    contact: Contact,
    unsure: list[str],
) -> None:
    conn.execute(
        "UPDATE master_cvs SET cv = ?, contact = ?, unsure = ? WHERE id = ?",
        (cv.model_dump_json(), contact.model_dump_json(), json.dumps(unsure), cv_id),
    )


def _stored(row: sqlite3.Row) -> StoredCv:
    return StoredCv(
        id=row["id"],
        profile_id=row["profile_id"],
        language=cast(CvLanguage, row["language"]),
        status=row["status"],
        origin=cast(Origin, row["origin"]),
        cv=MasterCV.model_validate_json(row["cv"]),
        contact=Contact.model_validate_json(row["contact"]),
        unsure=json.loads(row["unsure"]),
        created_at=row["created_at"],
        approved_at=row["approved_at"],
    )
