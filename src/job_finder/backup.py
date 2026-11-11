"""Daily database backup with SQLite's online backup API (safe while in WAL mode)."""

import os
import re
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
