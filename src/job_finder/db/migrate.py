"""Numbered SQL migrations, tracked with PRAGMA user_version."""

import re
import sqlite3
from importlib.resources import files

from job_finder.sources.posted_dates import posted_year_guessed

_NAME = re.compile(r"^(\d{4})_.+\.sql$")


def migrate(conn: sqlite3.Connection, *, target: int | None = None) -> int:
    """Apply the pending migrations, or those up to `target` (tests)."""
    # Python a migration can call from SQL.
    conn.create_function(
        "posted_year_guessed", 1, posted_year_guessed, deterministic=True
    )
    current: int = conn.execute("PRAGMA user_version").fetchone()[0]
    for number, sql in _pending(current):
        if target is not None and number > target:
            break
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
    """Split a migration into statements; a trigger's `BEGIN ... END` stays whole."""
    statements: list[str] = []
    current = ""
    *pieces, rest = sql.split(";")
    for piece in pieces:
        current += piece + ";"
        # A `;` inside a trigger body or a comment doesn't end the statement.
        if sqlite3.complete_statement(current):
            statements.append(current.strip().removesuffix(";").strip())
            current = ""
    rest = current + rest  # after the last `;`: comments, or a statement without one
    code = re.sub(r"/\*.*?\*/", "", rest, flags=re.DOTALL)
    if any(
        line.strip() and not line.strip().startswith("--") for line in code.splitlines()
    ):
        statements.append(rest.strip())
    return statements


# The schema this code expects: the web app refuses to run on anything else.
LATEST_VERSION = _pending(0)[-1][0]
