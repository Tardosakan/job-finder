from datetime import date, datetime, timedelta, timezone

from factories import card

from job_finder.db.details import get_detail
from job_finder.db.postings import upsert_cards
from job_finder.enrich import fetch_details
from job_finder.http import FetchError
from job_finder.sources.base import AdDetail, AdGone, SourceBlocked

BUDAPEST = timezone(timedelta(hours=2))
SINCE = date(2026, 10, 4)


def NOW() -> datetime:
    return datetime(2026, 10, 18, 7, 5, tzinfo=BUDAPEST)


def ad(n: int) -> AdDetail:
    return AdDetail(f"Feladatok\nMunka {n}.", date(2026, 10, 15), None, {})


def url(n: int) -> str:
    return f"https://www.profession.hu/allas/x-{n}"


class FakeDetailSource:
    name = "profession"

    def __init__(self, answers: dict[int, AdDetail | Exception]) -> None:
        self.answers = {url(n): a for n, a in answers.items()}
        self.calls: list[str] = []

    def fetch_ad(self, url: str) -> AdDetail:
        self.calls.append(url)
        answer = self.answers[url]
        if isinstance(answer, Exception):
            raise answer
        return answer


def add(db, *numbers: int) -> dict[int, int]:
    upsert_cards(db, [card(n) for n in numbers], seen_on=date(2026, 10, 18))
    db.commit()
    return {
        n: db.execute(
            "SELECT id FROM postings WHERE source_id = ?", (str(n),)
        ).fetchone()[0]
        for n in numbers
    }


def fetch(db, source, **kwargs):
    kwargs.setdefault("limit", 50)
    return fetch_details(db, {"profession": source}, now=NOW, since=SINCE, **kwargs)


def test_details_saved_and_second_run_fetches_nothing(db):
    ids = add(db, 1, 2)
    source = FakeDetailSource({1: ad(1), 2: ad(2)})
    stats = fetch(db, source)
    assert (stats.fetched, stats.failed, stats.closed) == (2, 0, 0)
    detail = get_detail(db, ids[1])
    assert detail is not None
    assert detail["text"] == "Feladatok\nMunka 1."
    again = FakeDetailSource({})
    assert fetch(db, again).fetched == 0
    assert again.calls == []


def test_gone_ad_marked_closed(db):
    ids = add(db, 1)
    stats = fetch(db, FakeDetailSource({1: AdGone()}))
    assert (stats.fetched, stats.failed, stats.closed) == (0, 0, 1)
    closed_at = db.execute(
        "SELECT closed_at FROM postings WHERE id = ?", (ids[1],)
    ).fetchone()[0]
    assert closed_at == "2026-10-18"
    assert get_detail(db, ids[1]) is None


def test_blocked_stops_source(db):
    add(db, 1, 2, 3)
    source = FakeDetailSource({1: SourceBlocked("profession", 403), 2: ad(2), 3: ad(3)})
    stats = fetch(db, source)
    assert len(source.calls) == 1
    assert stats.blocked == {"profession": 403}
    assert (stats.fetched, stats.failed) == (0, 0)


def test_crash_in_one_ad_does_not_stop_others(db):
    ids = add(db, 1, 2, 3)
    source = FakeDetailSource({1: RuntimeError("odd page"), 2: ad(2), 3: ad(3)})
    stats = fetch(db, source)
    assert (stats.fetched, stats.failed) == (2, 1)
    failed = get_detail(db, ids[1])
    assert failed is not None
    assert (failed["status"], failed["error"]) == ("failed", "RuntimeError: odd page")


def test_fetch_error_recorded_as_failure(db):
    add(db, 1)
    stats = fetch(db, FakeDetailSource({1: FetchError("x-1: HTTP 502")}))
    assert stats.failed == 1


def test_skip_sources_fetches_nothing(db):
    add(db, 1)
    source = FakeDetailSource({1: ad(1)})
    stats = fetch(db, source, skip_sources={"profession"})
    assert source.calls == []
    assert stats.fetched == 0


def test_unknown_source_skipped(db):
    add(db, 1)
    stats = fetch_details(db, {}, now=NOW, since=SINCE, limit=50)
    assert (stats.fetched, stats.failed) == (0, 0)


def test_limit_respected(db):
    add(db, 1, 2, 3)
    source = FakeDetailSource({1: ad(1), 2: ad(2), 3: ad(3)})
    assert fetch(db, source, limit=2).fetched == 2
    assert len(source.calls) == 2
