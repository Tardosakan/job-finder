"""Master CVs: one draft and one approved per account and language."""

import json
import sqlite3
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from typing import Literal, cast, get_args

import pydantic

from job_finder.cv.mirror import (
    Change,
    aligned,
    copied_fields,
    item_path,
    split_edit,
)
from job_finder.cv.model import Contact, MasterCV
from job_finder.cv.paths import BadPath, get_at, remove_at, set_at, shifted_path
from job_finder.db.requests import drop_pdfs, queue_request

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
    *,
    at: datetime,
) -> StoredCv | None:
    """Change one field (contact.* edits the contact details); BadPath if it can't.
    An approved CV's edit reaches the other language (mirror_target())."""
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
    target = mirror_target(conn, profile_id, stored)
    if target is not None:
        if path.startswith("contact."):
            # Contact details are copied: the same person in both languages.
            field = path.removeprefix("contact.")
            _save(conn, target, target.cv, _set_contact(target.contact, field, value))
        else:
            _mirror(conn, stored, target, stored.cv, cv, path, at=at)
    return get_cv(conn, profile_id, cv_id)


def save_item(
    conn: sqlite3.Connection,
    profile_id: int,
    cv_id: int,
    item: str,
    values: Mapping[str, object],
    *,
    at: datetime,
) -> StoredCv | None:
    """Change the fields of one list item (experience[1]) at once, as the app's edit
    page saves them; the other language follows as for edit_field()."""
    stored = get_cv(conn, profile_id, cv_id)
    if stored is None:
        return None
    if not isinstance(get_at(stored.cv, item), dict):
        raise BadPath(f"{item!r} is not a list item")
    cv = stored.cv
    for name, value in values.items():
        cv = set_at(cv, f"{item}.{name}", cast(str | list[str] | bool | None, value))
    changed = {f"{item}.{name}" for name in values}
    unsure = [p for p in stored.unsure if p not in changed]
    _update(conn, cv_id, cv=cv, contact=stored.contact, unsure=unsure)
    target = mirror_target(conn, profile_id, stored)
    if target is not None:
        _mirror(conn, stored, target, stored.cv, cv, item, at=at)
    return get_cv(conn, profile_id, cv_id)


# Newest first, like the CV itself; the other lists grow at the end.
_DATED = ("experience", "education", "projects")


def add_item(
    conn: sqlite3.Connection,
    profile_id: int,
    cv_id: int,
    section: str,
    values: Mapping[str, object],
    *,
    at: datetime,
) -> StoredCv | None:
    """Add an item to a list section (a field left out is empty), in both languages
    of an approved CV: the other one gets this text until the worker translates it."""
    stored = get_cv(conn, profile_id, cv_id)
    if stored is None:
        return None
    model = _item_model(section)
    data = {
        name: values.get(
            name, [] if _is_list(info) else (False if info.annotation is bool else None)
        )
        for name, info in model.model_fields.items()
    }
    unknown = set(values) - set(data)
    if unknown:
        raise BadPath(f"no field {section}.{min(unknown)!r}")
    try:
        new = model.model_validate(data)
    except pydantic.ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"])
        raise BadPath(f"{section}[0].{where}: {first['msg']}") from exc
    index = 0 if section in _DATED else len(getattr(stored.cv, section))
    cv = _inserted(stored.cv, section, index, new)
    unsure = [_shifted_up(p, section, index) for p in stored.unsure]
    _update(conn, cv_id, cv=cv, contact=stored.contact, unsure=unsure)
    target = mirror_target(conn, profile_id, stored)
    if target is not None:
        there = 0 if section in _DATED else len(getattr(target.cv, section))
        target_cv = _inserted(target.cv, section, there, new)
        _save(conn, target, target_cv, target.contact)
        target = get_cv(conn, profile_id, target.id)
        assert target is not None
        _mirror(conn, stored, target, None, cv, f"{section}[{index}]", at=at)
    return get_cv(conn, profile_id, cv_id)


def remove_item(
    conn: sqlite3.Connection, profile_id: int, cv_id: int, path: str
) -> StoredCv | None:
    """Remove one list item; the unsure paths under it go, later ones shift down.
    An approved CV's item goes from the other language too."""
    stored = get_cv(conn, profile_id, cv_id)
    if stored is None:
        return None
    _remove(conn, stored, path)
    target = mirror_target(conn, profile_id, stored)
    if target is not None:
        try:
            _remove(conn, target, path)
        except BadPath:
            pass  # the other language has no such item: nothing to remove there
    return get_cv(conn, profile_id, cv_id)


def mirror_target(
    conn: sqlite3.Connection, profile_id: int, cv: StoredCv
) -> StoredCv | None:
    """The CV an edit of `cv` reaches: the other language's approved one, and only
    when `cv` is approved too (a draft is the import review, which ends in approve),
    no draft waits for its check, and the two pair item for item (mirror_blocked())."""
    if cv.status != "approved" or _draft_waiting(conn, profile_id) is not None:
        return None
    target = approved_cv(conn, profile_id, "en" if cv.language == "hu" else "hu")
    # `cv` is the CV before this edit: the pair must line up as it was.
    if target is None or not aligned(cv.cv, target.cv):
        return None
    return target


def mirror_blocked(conn: sqlite3.Connection, profile_id: int) -> tuple[str, str] | None:
    """Why edits stay in one language (a strings key, and the language it is about),
    when both languages are approved; None when they mirror (or there is one language).

    A draft in either language was made before these edits, so they could never reach
    it: "approve it first". Two CVs that don't pair item for item (imported separately,
    or a new import beside an old translation) would get edits in the wrong item."""
    hu, en = approved_cv(conn, profile_id, "hu"), approved_cv(conn, profile_id, "en")
    if hu is None or en is None:
        return None
    draft = _draft_waiting(conn, profile_id)
    if draft is not None:
        return "cv.mirror.draft_waiting", draft
    if not aligned(hu.cv, en.cv):
        return "cv.mirror.misaligned", ""
    return None


def _draft_waiting(conn: sqlite3.Connection, profile_id: int) -> str | None:
    """The language of a draft waiting for its check, if any."""
    row = conn.execute(
        "SELECT language FROM master_cvs WHERE profile_id = ? AND status = 'draft'"
        " ORDER BY id DESC LIMIT 1",
        (profile_id,),
    ).fetchone()
    return row[0] if row else None


def _mirror(
    conn: sqlite3.Connection,
    source: StoredCv,
    target: StoredCv,
    before: MasterCV | None,
    after: MasterCV,
    item: str,
    *,
    at: datetime,
) -> None:
    """Copy the copied fields into target now; queue the translated ones."""
    target_cv, changes = split_edit(before, after, target.cv, item)
    changes = [
        replace(c, item=copied_fields(target_cv, where))
        if (where := item_path(c.path))
        else c
        for c in changes
    ]
    if target_cv != target.cv:
        _save(conn, target, target_cv, target.contact)
    if changes:
        queue_request(
            conn,
            source.profile_id,
            "cv_mirror",
            at=at,
            input=mirror_input(changes),
            source_cv_id=source.id,
        )


def mirror_input(changes: list[Change]) -> bytes:
    return json.dumps([asdict(c) for c in changes], ensure_ascii=False).encode()


def replace_body(conn: sqlite3.Connection, stored: StoredCv, cv: MasterCV) -> None:
    """Store a new CV body, keeping the contact details and unsure paths (the
    worker's cv_mirror)."""
    _save(conn, stored, cv, stored.contact)


def _remove(conn: sqlite3.Connection, stored: StoredCv, path: str) -> None:
    cv = remove_at(stored.cv, path)
    unsure = [
        p for p in (shifted_path(u, path) for u in stored.unsure) if p is not None
    ]
    _update(conn, stored.id, cv=cv, contact=stored.contact, unsure=unsure)


def _save(
    conn: sqlite3.Connection, stored: StoredCv, cv: MasterCV, contact: Contact
) -> None:
    _update(conn, stored.id, cv=cv, contact=contact, unsure=stored.unsure)


def _item_model(section: str) -> type[pydantic.BaseModel]:
    info = MasterCV.model_fields.get(section)
    args = get_args(info.annotation) if info is not None else ()
    if not args or not (
        isinstance(args[0], type) and issubclass(args[0], pydantic.BaseModel)
    ):
        raise BadPath(f"{section!r} is not a list section")
    return args[0]


def _is_list(info: pydantic.fields.FieldInfo) -> bool:
    return getattr(info.annotation, "__origin__", None) is list


def _inserted(
    cv: MasterCV, section: str, index: int, item: pydantic.BaseModel
) -> MasterCV:
    items = list(getattr(cv, section))
    items.insert(index, item)
    return cv.model_copy(update={section: items})


def _shifted_up(path: str, section: str, index: int) -> str:
    """`path` after an item was inserted at section[index]."""
    prefix = section + "["
    if not path.startswith(prefix):
        return path
    number, _, tail = path[len(prefix) :].partition("]")
    if not number.isdigit() or int(number) < index:
        return path
    return f"{prefix}{int(number) + 1}]{tail}"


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
