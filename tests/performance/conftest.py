from pathlib import Path

import pytest
from seed import seed_jobs

JOBS = 10_000


@pytest.fixture(scope="module")
def big_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A database of 10,000 made-up jobs, built once for the module's benchmarks."""
    path = tmp_path_factory.mktemp("perf") / "jobs.db"
    seed_jobs(path, JOBS)
    return path
