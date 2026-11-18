"""Stored preferences of a profile, in the order the user wrote them."""

import sqlite3
from collections.abc import Sequence
from datetime import datetime
from importlib.resources import files

from job_finder.cv.model import MasterCV, load_master
from job_finder.db.jobs import picked_jobs
from job_finder.rank.form import (
    FilterForm,
    FilterState,
    cv_preferences,
    form_from_json,
    form_preferences,
    form_to_json,
    job_preferences,
)
from job_finder.rank.prefs import (
    Preference,
    RoleFamilies,
    load_preferences_file,
    match_from_json,
    match_to_json,
)

EXAMPLE_FILE = "it_support_preferences.toml"


def replace_preferences(
    conn: sqlite3.Connection, profile_id: int, prefs: Sequence[Preference]
) -> int:
    """Swap the profile's preferences for `prefs`; returns how many were replaced."""
    created_at = datetime.now().astimezone().isoformat(timespec="seconds")
    removed = conn.execute(
        "DELETE FROM preferences WHERE profile_id = ?", (profile_id,)
    ).rowcount
    conn.executemany(
        "INSERT INTO preferences (profile_id, position, label, pref_group, match, action,"
        " weight, negate, on_card, enabled, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                profile_id,
                position,
                p.label,
                p.group,
                match_to_json(p.match),
                p.action,
                p.weight,
                int(p.negate),
                int(p.on_card),
                int(p.enabled),
                created_at,
            )
            for position, p in enumerate(prefs)
        ],
    )
    return removed


def list_preferences(
    conn: sqlite3.Connection, profile_id: int, *, enabled_only: bool = False
) -> list[Preference]:
    rows = conn.execute(
        "SELECT * FROM preferences WHERE profile_id = ?"
        + (" AND enabled = 1" if enabled_only else "")
        + " ORDER BY position",
        (profile_id,),
    ).fetchall()
    return [
        Preference(
            label=r["label"],
            group=r["pref_group"],
            match=match_from_json(r["match"]),
            action=r["action"],
            weight=r["weight"],
            negate=bool(r["negate"]),
            on_card=bool(r["on_card"]),
            enabled=bool(r["enabled"]),
            id=r["id"],
        )
        for r in rows
    ]


def enabled_preference_sets(conn: sqlite3.Connection) -> list[list[Preference]]:
    """Each account's enabled preferences, in account order: what enrich judges by."""
    ids = [row[0] for row in conn.execute("SELECT id FROM profiles ORDER BY id")]
    return [list_preferences(conn, pid, enabled_only=True) for pid in ids]


def card_check_sets(conn: sqlite3.Connection) -> list[list[Preference]]:
    """What enrich checks the cards by: the ranking rules of confirmed accounts only."""
    ids = [
        row[0]
        for row in conn.execute(
            "SELECT id FROM profiles WHERE filters_state = 'confirmed' ORDER BY id"
        )
    ]
    return [account_preferences(conn, pid) for pid in ids]


def get_form(
    conn: sqlite3.Connection, profile_id: int
) -> tuple[FilterForm | None, FilterState]:
    row = conn.execute(
        "SELECT filters, filters_state FROM profiles WHERE id = ?", (profile_id,)
    ).fetchone()
    if row is None:
        return None, "empty"
    form = form_from_json(row["filters"]) if row["filters"] else None
    return form, row["filters_state"]


def save_form(
    conn: sqlite3.Connection, profile_id: int, form: FilterForm, state: FilterState
) -> None:
    """Store the form and swap the account's preference rows for what it makes."""
    conn.execute(
        "UPDATE profiles SET filters = ?, filters_state = ? WHERE id = ?",
        (form_to_json(form), state, profile_id),
    )
    replace_preferences(conn, profile_id, form_preferences(form))


def set_filter_state(
    conn: sqlite3.Connection, profile_id: int, state: FilterState
) -> None:
    conn.execute(
        "UPDATE profiles SET filters_state = ? WHERE id = ?", (state, profile_id)
    )


def account_cv(conn: sqlite3.Connection, profile_id: int) -> MasterCV | None:
    """The account's approved CV, the Hungarian one first."""
    row = conn.execute(
        "SELECT cv FROM master_cvs WHERE profile_id = ? AND status = 'approved'"
        " ORDER BY language = 'hu' DESC LIMIT 1",
        (profile_id,),
    ).fetchone()
    return load_master(row["cv"]) if row else None


def account_preferences(conn: sqlite3.Connection, profile_id: int) -> list[Preference]:
    """The enabled rows, and with a form and an approved CV also the CV's skill and
    education rules, worked out now (the CV may change after the form is saved)."""
    prefs = list_preferences(conn, profile_id, enabled_only=True)
    prefs += job_preferences(picked_jobs(conn, profile_id))
    form, _ = get_form(conn, profile_id)
    if form is None:
        return prefs
    cv = account_cv(conn, profile_id)
    return prefs + cv_preferences(cv) if cv else prefs


def set_enabled(
    conn: sqlite3.Connection, profile_id: int, pref_id: int, enabled: bool
) -> bool:
    """False when the account has no preference with that id."""
    return (
        conn.execute(
            "UPDATE preferences SET enabled = ? WHERE id = ? AND profile_id = ?",
            (int(enabled), pref_id, profile_id),
        ).rowcount
        > 0
    )


def set_role_families(
    conn: sqlite3.Connection, profile_id: int, families: Sequence[str]
) -> bool:
    """Swap the account's role_families list (clean_families() first), keeping the
    rule's label, weight and place; False when the account has no such rule. The next
    enrich re-reads the open jobs: a new list is a new prompt version."""
    for pref in list_preferences(conn, profile_id):
        if isinstance(pref.match, RoleFamilies):
            conn.execute(
                "UPDATE preferences SET match = ? WHERE id = ?",
                (match_to_json(RoleFamilies(tuple(families))), pref.id),
            )
            return True
    return False


def example_preferences() -> list[Preference]:
    return load_preferences_file(files("job_finder.examples") / EXAMPLE_FILE)
