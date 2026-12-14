"""Accounts: one person each, a profile with the Tailscale login that opens it.

Everything per person (preferences, saved searches, decisions) already hangs off
`profiles.id`, so an account is that row plus its login (phase 9a).
"""

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime

from job_finder.apply_values import SalaryMode, StartMode
from job_finder.language import LANGUAGES, Language
from job_finder.pay import PAY_PERIODS, PayPeriod


@dataclass(frozen=True)
class Account:
    id: int
    name: str
    login: str | None
    language: Language = "en"


def normalise_login(raw: str) -> str:
    """How logins are stored and compared: the web app's rule since phase 7."""
    login = raw.strip().casefold()
    if not login:
        raise ValueError("login must not be empty")
    return login


def list_accounts(conn: sqlite3.Connection) -> list[Account]:
    rows = conn.execute("SELECT id, name, login, language FROM profiles ORDER BY id")
    return [Account(r[0], r[1], r[2], r[3]) for r in rows]


def account_by_name(conn: sqlite3.Connection, name: str) -> Account | None:
    row = conn.execute(
        "SELECT id, name, login, language FROM profiles WHERE name = ?", (name.strip(),)
    ).fetchone()
    return Account(row[0], row[1], row[2], row[3]) if row else None


def account_for_login(conn: sqlite3.Connection, raw_login: str) -> Account | None:
    try:
        login = normalise_login(raw_login)
    except ValueError:
        return None
    row = conn.execute(
        "SELECT id, name, login, language FROM profiles WHERE login = ?", (login,)
    ).fetchone()
    return Account(row[0], row[1], row[2], row[3]) if row else None


def login_of(conn: sqlite3.Connection, profile_id: int) -> str | None:
    row = conn.execute(
        "SELECT login FROM profiles WHERE id = ?", (profile_id,)
    ).fetchone()
    return row[0] if row else None


def add_account(
    conn: sqlite3.Connection,
    name: str,
    *,
    login: str | None = None,
    language: Language = "en",
    cv_after_like: bool = True,
) -> Account:
    """A new account. The CLI starts people with `cv_after_like` off (no AI spent on a like)."""
    name = name.strip()
    if not name:
        raise ValueError("account name must not be empty")
    if account_by_name(conn, name) is not None:
        raise ValueError(f"an account named {name!r} already exists")
    stored = None if login is None else normalise_login(login)
    if stored is not None:
        _refuse_taken(conn, stored, name)
    cursor = conn.execute(
        "INSERT INTO profiles (name, login, language, cv_after_like, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (name, stored, language, int(cv_after_like), _now()),
    )
    return Account(_last_id(cursor), name, stored, language)


def set_login(conn: sqlite3.Connection, name: str, raw_login: str) -> Account:
    account = account_by_name(conn, name)
    if account is None:
        raise ValueError(f"no account named {name.strip()!r}")
    login = normalise_login(raw_login)
    _refuse_taken(conn, login, account.name)
    conn.execute("UPDATE profiles SET login = ? WHERE id = ?", (login, account.id))
    return Account(account.id, account.name, login)


def daily_limit_of(
    conn: sqlite3.Connection, profile_id: int, *, default: float
) -> float:
    """The account's daily AI limit in US dollars; `default` when it has none of its own."""
    row = conn.execute(
        "SELECT daily_limit_usd FROM profiles WHERE id = ?", (profile_id,)
    ).fetchone()
    return default if row is None or row[0] is None else float(row[0])


def set_daily_limit(conn: sqlite3.Connection, name: str, usd: float | None) -> Account:
    """Give the account its own daily AI limit; None puts it back on the default."""
    account = account_by_name(conn, name)
    if account is None:
        raise ValueError(f"no account named {name.strip()!r}")
    if usd is not None and not usd >= 0:  # also refuses NaN
        raise ValueError("the daily limit must be 0 or more")
    conn.execute(
        "UPDATE profiles SET daily_limit_usd = ? WHERE id = ?", (usd, account.id)
    )
    return account


def _refuse_taken(conn: sqlite3.Connection, login: str, name: str) -> None:
    """Never move a login silently from one person to another."""
    owner = account_for_login(conn, login)
    if owner is not None and owner.name != name:
        raise ValueError(f"login {login!r} already opens account {owner.name!r}")


def _last_id(cursor: sqlite3.Cursor) -> int:
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def cv_after_like(conn: sqlite3.Connection, profile_id: int) -> bool:
    """Does a like start a tailored CV by itself? (Me's switch; on by default.)"""
    row = conn.execute(
        "SELECT cv_after_like FROM profiles WHERE id = ?", (profile_id,)
    ).fetchone()
    return bool(row[0]) if row else False


def set_cv_after_like(conn: sqlite3.Connection, profile_id: int, on: bool) -> None:
    conn.execute(
        "UPDATE profiles SET cv_after_like = ? WHERE id = ?", (int(on), profile_id)
    )


def pay_period(conn: sqlite3.Connection, profile_id: int) -> PayPeriod:
    """How the profile wants pay shown (Me → Pay); "month" by default."""
    row = conn.execute(
        "SELECT pay_period FROM profiles WHERE id = ?", (profile_id,)
    ).fetchone()
    return row[0] if row and row[0] in PAY_PERIODS else "month"


def set_pay_period(conn: sqlite3.Connection, profile_id: int, pay: PayPeriod) -> None:
    conn.execute("UPDATE profiles SET pay_period = ? WHERE id = ?", (pay, profile_id))


def language(conn: sqlite3.Connection, profile_id: int) -> Language:
    """The language the app speaks to the account (Me → Language); "en" by default."""
    row = conn.execute(
        "SELECT language FROM profiles WHERE id = ?", (profile_id,)
    ).fetchone()
    return row[0] if row and row[0] in LANGUAGES else "en"


def set_language(conn: sqlite3.Connection, profile_id: int, lang: Language) -> None:
    conn.execute("UPDATE profiles SET language = ? WHERE id = ?", (lang, profile_id))


def photo_of(conn: sqlite3.Connection, profile_id: int) -> bytes | None:
    """The account's photo for the CV (phase 9d), or None."""
    row = conn.execute(
        "SELECT photo FROM profiles WHERE id = ?", (profile_id,)
    ).fetchone()
    return row[0] if row else None


def has_photo(conn: sqlite3.Connection, profile_id: int) -> bool:
    row = conn.execute(
        "SELECT photo IS NOT NULL FROM profiles WHERE id = ?", (profile_id,)
    ).fetchone()
    return bool(row[0]) if row else False


def photo_at(conn: sqlite3.Connection, profile_id: int) -> str | None:
    """When the photo last changed, a removal too (None: never set).

    The Me page's preview link carries it; Approve draws a draft PDF again when the
    photo changed after the draft was made.
    """
    row = conn.execute(
        "SELECT photo_at FROM profiles WHERE id = ?", (profile_id,)
    ).fetchone()
    return row[0] if row else None


def set_photo(
    conn: sqlite3.Connection, profile_id: int, data: bytes | None, *, at: datetime
) -> None:
    """Replace the photo, or remove it with None.

    The old one is personal data: secure_delete zeroes its pages; the caller commits
    and runs `checkpoint_wal()`.
    """
    conn.execute("PRAGMA secure_delete = ON")
    conn.execute(
        "UPDATE profiles SET photo = ?, photo_at = ? WHERE id = ?",
        (data, at.isoformat(timespec="seconds"), profile_id),
    )


@dataclass(frozen=True)
class ApplyDetails:
    """Typed once in Settings, copied into employers' forms (free text), and how the
    salary and the start are worked out per job (docs/plan-apply-values.md)."""

    salary: str = ""  # expected salary, as the person writes it
    start: str = ""  # earliest start as written (start_mode "text")
    sign_off: str = ""  # the apply email's line under the name
    salary_mode: SalaryMode = "suggest"
    start_mode: StartMode = "text"
    start_weeks: int = 2  # the notice, for start_mode "notice"
    start_date: date | None = None  # for start_mode "date"


APPLY_DETAIL_LIMIT = 200  # characters per field
MAX_NOTICE_WEEKS = 26


def apply_details(conn: sqlite3.Connection, profile_id: int) -> ApplyDetails:
    row = conn.execute(
        "SELECT apply_salary, apply_start, apply_sign_off, apply_salary_mode,"
        " apply_start_mode, apply_start_weeks, apply_start_date"
        " FROM profiles WHERE id = ?",
        (profile_id,),
    ).fetchone()
    if row is None:
        return ApplyDetails()
    on = date.fromisoformat(row[6]) if row[6] else None
    return ApplyDetails(row[0], row[1], row[2], row[3], row[4], row[5], on)


def set_apply_details(
    conn: sqlite3.Connection,
    profile_id: int,
    *,
    salary: str | None = None,
    start: str | None = None,
    sign_off: str | None = None,
    salary_mode: SalaryMode | None = None,
    start_mode: StartMode | None = None,
    start_weeks: int | None = None,
    start_date: date | None = None,
) -> None:
    """Only the fields given change; texts are trimmed and at most
    APPLY_DETAIL_LIMIT, the notice 0 to MAX_NOTICE_WEEKS weeks."""
    for column, value in (
        ("apply_salary", salary),
        ("apply_start", start),
        ("apply_sign_off", sign_off),
    ):
        if value is None:
            continue
        value = value.strip()
        if len(value) > APPLY_DETAIL_LIMIT:
            raise ValueError(f"{column} is longer than {APPLY_DETAIL_LIMIT} characters")
        conn.execute(
            f"UPDATE profiles SET {column} = ? WHERE id = ?", (value, profile_id)
        )
    if start_weeks is not None and not 0 <= start_weeks <= MAX_NOTICE_WEEKS:
        raise ValueError(f"the notice must be 0 to {MAX_NOTICE_WEEKS} weeks")
    for column, other in (
        ("apply_salary_mode", salary_mode),
        ("apply_start_mode", start_mode),
        ("apply_start_weeks", start_weeks),
        ("apply_start_date", start_date.isoformat() if start_date else None),
    ):
        if other is not None:
            conn.execute(
                f"UPDATE profiles SET {column} = ? WHERE id = ?", (other, profile_id)
            )


def auto_approve(conn: sqlite3.Connection, profile_id: int) -> bool:
    """Does the worker approve this account's new CVs itself (no problem, no red mark)?"""
    row = conn.execute(
        "SELECT auto_approve_cv FROM profiles WHERE id = ?", (profile_id,)
    ).fetchone()
    return bool(row and row[0])


def set_auto_approve(conn: sqlite3.Connection, profile_id: int, on: bool) -> None:
    conn.execute(
        "UPDATE profiles SET auto_approve_cv = ? WHERE id = ?", (int(on), profile_id)
    )
