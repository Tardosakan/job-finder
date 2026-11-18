"""A database full of made-up jobs, for the speed tests and the load test.

Also runs on its own, to make a database for a by-hand load test:

    uv run python tests/performance/seed.py /tmp/perf.db 10000
"""

import sys
from datetime import date
from pathlib import Path

from job_finder.db import open_db
from job_finder.db.accounts import set_login
from job_finder.db.jobs import MAX_ACCOUNT_JOBS, set_jobs
from job_finder.db.postings import upsert_cards
from job_finder.db.preferences import replace_preferences
from job_finder.db.searches import ensure_default_profile
from job_finder.jobs import load_jobs
from job_finder.rank.prefs import Keywords, Preference
from job_finder.sources.base import JobCard

LOGIN = "me@example.com"  # the header the speed and load tests send
# Same rules as the web tests: "senior" hides a job, "linux" boosts it.
PREFS = [
    Preference("senior", "experience", Keywords(("senior",), ("title",)), "hide", 0),
    Preference("linux", "skill", Keywords(("linux",), ("title",)), "boost", 2),
]
# Every 10th job is senior (hidden), every 3rd mentions Linux (boosted).
_ROLES = ("Rendszergazda", "Helpdesk munkatárs", "Junior fejlesztő", "IT support")


def _title(n: int) -> str:
    senior = "Senior " if n % 10 == 0 else ""
    linux = "Linux " if n % 3 == 0 else ""
    return f"{senior}{linux}{_ROLES[n % len(_ROLES)]} {n}"


def _job(n: int) -> JobCard:
    return JobCard(
        source="profession",
        source_id=str(n),
        url=f"https://www.profession.hu/allas/x-{n}",
        title=_title(n),
        company=f"Cég {n % 300}",
        location="Budapest",
        categories=("IT",),
        requirements=("Angol nyelvtudás",),
        experience=None,
        salary=None,
        employment=("Teljes munkaidő",),
        tags=(),
        posted_text=None,
        posted_on=date.today(),
    )


def seed_jobs(path: Path, count: int) -> None:
    """A fresh database at `path` with `count` made-up jobs, seen today, and one account
    (login LOGIN) with PREFS."""
    conn = open_db(path)
    try:
        profile_id = ensure_default_profile(conn)
        set_login(conn, "default", LOGIN)
        replace_preferences(conn, profile_id, PREFS)
        # The most an account may pick: the +3 / -8 job rules run for every job.
        set_jobs(conn, profile_id, list(load_jobs())[:MAX_ACCOUNT_JOBS])
        upsert_cards(
            conn,
            (_job(n) for n in range(1, count + 1)),
            seen_on=date.today(),
            run_id=None,
        )
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    seed_jobs(Path(sys.argv[1]), int(sys.argv[2]))
