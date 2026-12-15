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
    assert fetcher.calls == [
        ("www.profession.hu", 8.0),
        ("www.dreamjob.hu", 8.0),
        ("www.cvonline.hu", 8.0),
        ("himalayas.app", 8.0),
        ("www.profession.hu", None),
        ("www.dreamjob.hu", None),
        ("www.cvonline.hu", None),
        ("himalayas.app", None),
    ]


def test_late_says_how_long_past_half_past_five():
    from job_finder.pacing import night_late_s

    assert night_late_s(1980, at(1)) == 0  # 1,980 pages at 8.2 s fit
    # 4,000 pages at the 5 s floor take 20,000 s; 01:00 → 05:30 has 16,200.
    assert night_late_s(4000, at(1)) == pytest.approx(3800)
    assert night_late_s(0, at(5, 31)) == 0
    assert night_late_s(10, at(5, 31)) == pytest.approx(10 * 5.0 + 60)
