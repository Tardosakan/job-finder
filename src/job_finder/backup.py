"""Daily database backup with SQLite's online backup API (safe while in WAL mode)."""

import os
import re
import shutil
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path

_NAME = re.compile(r"^job-finder-\d{4}-\d{2}-\d{2}\.db$")


class BackupError(Exception):
    """The backup was written but did not pass SQLite's check."""


@dataclass(frozen=True)
class BackupResult:
    path: Path
    removed: list[Path]  # old backups deleted by rotation


def backup_database(
    conn: sqlite3.Connection, backup_dir: Path, *, today: date, keep: int
) -> BackupResult:
    """Copy the open database to backup_dir/job-finder-<today>.db and keep the newest `keep`.

    A plain file copy can miss rows still in the WAL file; conn.backup() cannot.
    """
    if keep < 1:
        raise ValueError("keep must be at least 1")
    backup_dir.mkdir(parents=True, exist_ok=True)
    target = backup_dir / f"job-finder-{today.isoformat()}.db"
    partial = target.with_name(target.name + ".partial")
    partial.unlink(missing_ok=True)
    try:
        # The DB holds personal data: create the file as 600 first, SQLite keeps the mode
        # (left to SQLite, the umask makes it 644).
        os.close(os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        copy = sqlite3.connect(partial)
        try:
            conn.backup(copy)
            # One self-contained file: no -wal/-shm needed to read or move it.
            copy.execute("PRAGMA journal_mode = DELETE")
        finally:
            copy.close()
        check = _quick_check(partial)
        if check != "ok":
            raise BackupError(f"backup failed SQLite's check: {check}")
    except BaseException:
        partial.unlink(missing_ok=True)  # never leave a half-written backup behind
        raise
    partial.replace(target)
    return BackupResult(target, _rotate(backup_dir, keep))


def _quick_check(path: Path) -> str:
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        return conn.execute("PRAGMA quick_check").fetchone()[0]
    finally:
        conn.close()


def _rotate(backup_dir: Path, keep: int) -> list[Path]:
    """Delete all but the newest `keep` dated backups; other files are left alone."""
    backups = sorted(p for p in backup_dir.iterdir() if _NAME.match(p.name))
    old = backups[:-keep]
    for path in old:
        path.unlink()
    return old


# The tables the drill counts: the ones a person would miss after a restore.
DRILL_TABLES = (
    "profiles",
    "postings",
    "decisions",
    "preferences",
    "master_cvs",
    "tailored_cvs",
    "account_jobs",
)


@dataclass(frozen=True)
class DrillResult:
    """What a restore drill found. `ok`: the copy passed SQLite's full check and opens
    as the app's database (migrated to this code's schema)."""

    backup: Path
    integrity: str  # "ok", or SQLite's first complaint
    schema: int | None  # the schema after opening; None when it didn't open
    counts: dict[str, int]  # rows per DRILL_TABLES table that exists
    problem: str | None = None

    @property
    def ok(self) -> bool:
        return self.problem is None and self.integrity == "ok"


def newest_backup(backup_dir: Path) -> Path | None:
    """The newest dated backup in `backup_dir`, or None."""
    if not backup_dir.is_dir():
        return None
    backups = sorted(p for p in backup_dir.iterdir() if _NAME.match(p.name))
    return backups[-1] if backups else None


def restore_drill(backup: Path, work_dir: Path) -> DrillResult:
    """Restore `backup` as a real restore would (a copy opened by the app's open_db,
    which migrates it), check it in full and count its rows; the copy is deleted after.
    The backup itself is only read."""
    from job_finder.db import open_db  # the CLI's own path; keeps backup.py light

    work_dir.mkdir(parents=True, exist_ok=True)
    copy = work_dir / backup.name
    integrity, schema, counts, problem = "not checked", None, {}, None
    try:
        shutil.copyfile(backup, copy)
        os.chmod(copy, 0o600)
        try:
            check = sqlite3.connect(copy)
            try:
                integrity = check.execute("PRAGMA integrity_check").fetchone()[0]
            finally:
                check.close()
            if integrity != "ok":
                problem = f"integrity check: {integrity}"
            else:
                conn = open_db(copy)
                try:
                    schema = conn.execute("PRAGMA user_version").fetchone()[0]
                    names = {
                        r[0]
                        for r in conn.execute(
                            "SELECT name FROM sqlite_master WHERE type = 'table'"
                        )
                    }
                    counts = {
                        t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                        for t in DRILL_TABLES
                        if t in names
                    }
                finally:
                    conn.close()
        except sqlite3.DatabaseError as exc:
            problem = f"{type(exc).__name__}: {exc}"
    finally:
        for leftover in work_dir.glob(copy.name + "*"):  # the copy and its -wal/-shm
            leftover.unlink(missing_ok=True)
    return DrillResult(backup, integrity, schema, counts, problem)
