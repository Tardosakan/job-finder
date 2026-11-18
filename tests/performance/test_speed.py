"""Speed limits: a change that makes ranking or the feed much slower fails CI.

Each limit is about 3x the mean GitHub's machine measured (Ubuntu 24.04, 2026-11-11:
ranking 0.55 s, the feed 0.65 s): loose enough not to fail at random, tight enough to
catch a change that makes ranking or the feed several times slower.
"""

from datetime import datetime
from pathlib import Path
from typing import cast

from fastapi.testclient import TestClient
from pytest_benchmark.fixture import BenchmarkFixture
from seed import LOGIN
from test_web import web_settings

from job_finder.db.connection import connect
from job_finder.db.preferences import account_preferences
from job_finder.db.searches import ensure_default_profile
from job_finder.rank.feed import ranked_jobs
from job_finder.web.app import create_app

RANK_LIMIT_S = 2.0  # CI mean 0.55 s
FEED_LIMIT_S = 2.5  # CI mean 0.65 s (3x is 1.97, rounded up with room)


def mean_s(benchmark: BenchmarkFixture) -> float:
    """The benchmark's mean time in seconds (pytest-benchmark's type hints miss it)."""
    assert benchmark.stats is not None
    return cast(float, benchmark.stats.stats.mean)


def test_ranking_10000_jobs(benchmark: BenchmarkFixture, big_db: Path) -> None:
    conn = connect(big_db)
    try:
        profile_id = ensure_default_profile(conn)
        # As the feed: the stored rules plus the picked jobs' +3 / -8, built live.
        prefs = account_preferences(conn, profile_id)
        now = datetime.now().astimezone()
        result = benchmark(ranked_jobs, conn, profile_id, prefs, now=now)
    finally:
        conn.close()
    assert len(result.visible) + len(result.hidden) == 10_000
    assert result.hidden  # the "senior" rule hides some
    assert mean_s(benchmark) < RANK_LIMIT_S


def test_feed_api_with_10000_jobs(benchmark: BenchmarkFixture, big_db: Path) -> None:
    client = TestClient(create_app(web_settings(big_db)))
    response = benchmark(
        client.get, "/api/feed", headers={"Tailscale-User-Login": LOGIN}
    )
    assert response.status_code == 200
    assert mean_s(benchmark) < FEED_LIMIT_S
