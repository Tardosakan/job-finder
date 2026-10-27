from datetime import date, datetime, timedelta, timezone

from factories import card

from job_finder.db.details import get_detail
from job_finder.db.postings import upsert_cards
from job_finder.enrich import fetch_details
from job_finder.http import FetchError
from job_finder.rank.prefs import Keywords, Preference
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
    upsert_cards(
        db, [card(n) for n in numbers], seen_on=date(2026, 10, 18), run_id=None
    )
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


def test_run_enrich_records_counts_and_worsens_status(db):
    import json

    from job_finder.db.runs import finish_run, start_run
    from job_finder.enrich import run_enrich

    add(db, 1, 2, 3)
    run_id = start_run(db, started_at=NOW())
    finish_run(db, run_id, finished_at=NOW(), status="ok", new=3, seen=0, problems=[])
    source = FakeDetailSource({1: ad(1), 2: SourceBlocked("profession", 403), 3: ad(3)})
    report = run_enrich(
        db, run_id, {"profession": source}, None, now=NOW, since=SINCE, max_details=50
    )
    assert report.details.fetched == 1
    assert report.extraction is None
    run = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    assert run["status"] == "failed"
    assert (run["ads_fetched"], run["ads_failed"], run["facts_extracted"]) == (1, 0, 0)
    messages = [p["message"] for p in json.loads(run["problems"])]
    assert messages[0].startswith("profession refused ad pages (HTTP 403)")
    assert any(m.startswith("ANTHROPIC_API_KEY is not set") for m in messages)


def test_run_enrich_marks_reposts_before_fetching(db):
    from dataclasses import replace

    from job_finder.db.runs import start_run
    from job_finder.enrich import run_enrich

    jobs = [
        replace(card(n), title="Rendszergazda", company="Példa Kft.") for n in (1, 2)
    ]
    upsert_cards(db, jobs, seen_on=date(2026, 10, 18), run_id=None)
    db.commit()
    source = FakeDetailSource({1: ad(1), 2: ad(2)})
    run_id = start_run(db, started_at=NOW())
    run_enrich(
        db, run_id, {"profession": source}, None, now=NOW, since=SINCE, max_details=50
    )
    assert source.calls == [url(1)]


SENIOR_ON_CARD = Preference(
    label="senior title",
    group="experience",
    match=Keywords(terms=("senior",), fields=("title",)),
    action="hide",
    weight=1,
    on_card=True,
)


def add_titled(db, n: int, title: str) -> None:
    from dataclasses import replace

    upsert_cards(
        db, [replace(card(n), title=title)], seen_on=date(2026, 10, 18), run_id=None
    )
    db.commit()


def test_card_hidden_ad_not_fetched(db):
    add_titled(db, 1, "Senior rendszergazda")
    add_titled(db, 2, "Rendszergazda")
    source = FakeDetailSource({2: ad(2)})
    stats = fetch(db, source, pref_sets=[[SENIOR_ON_CARD]])
    assert source.calls == [url(2)]
    assert (stats.fetched, stats.skipped_card) == (1, 1)


def test_disabling_pref_makes_ad_pending_again(db):
    from dataclasses import replace

    add_titled(db, 1, "Senior rendszergazda")
    fetch(db, FakeDetailSource({}), pref_sets=[[SENIOR_ON_CARD]])
    source = FakeDetailSource({1: ad(1)})
    stats = fetch(db, source, pref_sets=[[replace(SENIOR_ON_CARD, enabled=False)]])
    assert (source.calls, stats.fetched) == ([url(1)], 1)


def test_non_card_prefs_do_not_block_fetch(db):
    add_titled(db, 1, "Senior rendszergazda")
    in_ad = Preference(
        label="senior in ad",
        group="experience",
        match=Keywords(terms=("senior",), fields=("title", "description")),
        action="hide",
        weight=1,
    )
    source = FakeDetailSource({1: ad(1)})
    assert fetch(db, source, pref_sets=[[in_ad]]).fetched == 1


def test_card_hidden_ads_do_not_use_up_limit(db):
    add_titled(db, 1, "Senior rendszergazda")  # newest-first order puts it first
    add_titled(db, 2, "Rendszergazda")
    source = FakeDetailSource({2: ad(2)})
    stats = fetch(db, source, pref_sets=[[SENIOR_ON_CARD]], limit=1)
    assert (source.calls, stats.fetched, stats.skipped_card) == ([url(2)], 1, 1)


def test_ad_wanted_by_one_account_is_fetched(db):
    add_titled(db, 1, "Senior rendszergazda")
    source = FakeDetailSource({1: ad(1)})
    stats = fetch(db, source, pref_sets=[[SENIOR_ON_CARD], []])
    assert (source.calls, stats.fetched, stats.skipped_card) == ([url(1)], 1, 0)
