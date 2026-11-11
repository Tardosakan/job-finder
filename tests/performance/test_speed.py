"""Speed limits: a change that makes ranking or the feed much slower fails CI.

Each limit is to be about 3x the mean that GitHub's machine measures (README, "Testing"):
loose enough not to fail at random, tight enough to catch a change that makes the feed
many times slower. Until the first CI runs set them, both are a loose 10 s.
"""

from datetime import datetime
from pathlib import Path
from typing import cast

from fastapi.testclient import TestClient
from pytest_benchmark.fixture import BenchmarkFixture
from seed import LOGIN
from test_web import web_settings

from job_finder.db.connection import connect
from job_finder.db.preferences import list_preferences
from job_finder.db.searches import ensure_default_profile
from job_finder.rank.feed import ranked_jobs
from job_finder.web.app import create_app

RANK_LIMIT_S = 10.0  # set from CI's numbers in Task 5, Step 5
FEED_LIMIT_S = 10.0


def mean_s(benchmark: BenchmarkFixture) -> float:
    """The benchmark's mean time in seconds (pytest-benchmark's type hints miss it)."""
    assert benchmark.stats is not None
    return cast(float, benchmark.stats.stats.mean)


def test_ranking_10000_jobs(benchmark: BenchmarkFixture, big_db: Path) -> None:
    conn = connect(big_db)
    try:
        profile_id = ensure_default_profile(conn)
        prefs = list_preferences(conn, profile_id, enabled_only=True)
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
