"""Numbered SQL migrations, tracked with PRAGMA user_version."""

import re
import sqlite3
from importlib.resources import files

_NAME = re.compile(r"^(\d{4})_.+\.sql$")


def migrate(conn: sqlite3.Connection) -> int:
    current: int = conn.execute("PRAGMA user_version").fetchone()[0]
    for number, sql in _pending(current):
        # executescript would auto-commit; run statements inside one explicit transaction.
        conn.execute("BEGIN")
        try:
            for statement in _statements(sql):
                conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {number}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        current = number
    return current


def _pending(current: int) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for entry in files("job_finder.db").joinpath("migrations").iterdir():
        match = _NAME.match(entry.name)
        if match and int(match.group(1)) > current:
            found.append((int(match.group(1)), entry.read_text("utf-8")))
    return sorted(found)


def _statements(sql: str) -> list[str]:
    return [s.strip() for s in sql.split(";") if s.strip()]


# The schema this code expects: the web app refuses to run on anything else.
LATEST_VERSION = _pending(0)[-1][0]
