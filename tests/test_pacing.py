"""The night run spreads its searches until 05:30 (the job list design)."""

from datetime import datetime, timedelta, timezone

import pytest

from job_finder.pacing import FLOOR_S, night_interval, pace

BUDAPEST = timezone(timedelta(hours=1))


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, 19, hour, minute, tzinfo=BUDAPEST)


def test_no_requests_keep_the_floor():
    assert night_interval(0, at(1)) == FLOOR_S == 5.0


def test_requests_spread_until_half_past_five():
    # 01:00 → 05:30 is 16,200 s.
    assert night_interval(1980, at(1)) == pytest.approx(16200 / 1980)


def test_never_faster_than_the_floor():
    assert night_interval(4000, at(1)) == 5.0


def test_after_half_past_five_or_before_midnight_the_floor():
    assert night_interval(100, at(5, 31)) == 5.0
    assert night_interval(100, at(14)) == 5.0
    assert night_interval(100, at(23)) == 5.0


class FakeFetcher:
    def __init__(self) -> None:
        self.calls: list[tuple[str, float | None]] = []

    def slow_down(self, host: str, seconds: float | None) -> None:
        self.calls.append((host, seconds))


class FakeSource:
    def __init__(self, fetcher) -> None:
        self._fetcher = fetcher


def test_pace_sets_every_shared_fetcher_once():
    fetcher = FakeFetcher()
    sources = {"a": FakeSource(fetcher), "b": FakeSource(fetcher), "c": object()}
    pace(sources, 8.0)
    pace(sources, None)
    assert fetcher.calls == [("www.profession.hu", 8.0), ("www.profession.hu", None)]
