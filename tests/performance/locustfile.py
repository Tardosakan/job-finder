"""Load test, run by hand (never in CI): many phones open the feed at the same time.

1. A database:  uv run python tests/performance/seed.py /tmp/perf.db 10000
2. The server:  JOB_FINDER_DB=/tmp/perf.db uv run job-finder web --port 8799
3. The load:    uv run --group load locust -f tests/performance/locustfile.py \\
                    --headless -u 2 -r 1 -t 30s --host http://127.0.0.1:8799

-u: how many phones at once; -r: how many start per second; -t: how long.

What it found (2026-11-11, dev PC, 10,000 jobs): one phone gets the feed in about 0.9 s,
but requests at the same time slowed each other down far more than they should (4 at once:
13 s each; 20 at once: none finished). Fixed the same day (docs/roadmap.md §8, small open
items, 9): 4 at once 1.3 s, 20 at once 10.6 s, waiting in line for one ranking at a time.
"""

from locust import HttpUser, between, task


class Phone(HttpUser):
    wait_time = between(1, 3)  # a person looks at the feed a moment between taps

    def on_start(self) -> None:
        # The login Tailscale adds; matches seed.py's account.
        self.client.headers["Tailscale-User-Login"] = "me@example.com"

    @task
    def open_feed(self) -> None:
        self.client.get("/api/feed")
