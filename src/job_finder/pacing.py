"""The night run's pace (docs/superpowers/specs/2026-11-18-job-list-design.md): the run
starts at 01:00 and spreads its job-site searches so they end by 05:30, leaving the
ad pages and the AI their time before 07:00. Never faster than the polite floor."""

from collections.abc import Mapping
from datetime import datetime, time
from typing import Any

FLOOR_S = 5.0  # PoliteFetcher's spacing: never closer than this
SEARCHES_END = time(5, 30)
# The searches spread out are the sites My searches asks by job name; the ATS boards and
# the ad pages keep the floor.
PACED_HOSTS = (
    "www.profession.hu",
    "www.dreamjob.hu",
    "www.cvonline.hu",
    "himalayas.app",
)


def night_interval(
    requests: int, now: datetime, *, until: time = SEARCHES_END, floor: float = FLOOR_S
) -> float:
    """Seconds between requests so `requests` of them end by `until` today; the floor
    when there is nothing to spread, when `now` is past `until`, or when they don't fit."""
    end = datetime.combine(now.date(), until, tzinfo=now.tzinfo)
    left = (end - now).total_seconds()
    if requests <= 0 or left <= 0:
        return floor
    return max(floor, left / requests)


def night_late_s(
    requests: int, now: datetime, *, until: time = SEARCHES_END, floor: float = FLOOR_S
) -> float:
    """How many seconds after `until` the `requests` end at the floor; 0 when they fit
    (night_interval then spreads them)."""
    if requests <= 0:
        return 0.0
    end = datetime.combine(now.date(), until, tzinfo=now.tzinfo)
    return max(0.0, requests * floor - (end - now).total_seconds())


def pace(sources: Mapping[str, Any], interval: float | None) -> None:
    """Spaces each of PACED_HOSTS' requests `interval` apart on every fetcher the sources share
    (each source keeps its PoliteFetcher as `_fetcher`; a source without one is left
    alone); None takes it back to the floor."""
    seen: set[int] = set()
    for source in sources.values():
        fetcher = getattr(source, "_fetcher", None)
        if fetcher is None or id(fetcher) in seen:
            continue
        seen.add(id(fetcher))
        for host in PACED_HOSTS:
            fetcher.slow_down(host, interval)
