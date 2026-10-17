"""SQLite storage."""

import sqlite3
from pathlib import Path

from job_finder.db.connection import connect
from job_finder.db.migrate import migrate


def open_db(path: Path | str) -> sqlite3.Connection:
    conn = connect(path)
    migrate(conn)
    return conn
