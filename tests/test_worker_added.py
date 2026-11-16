"""The worker reads hand-added jobs (docs/plan-add-job.md, Task 3)."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest
from factories import ai_facts, sample_ad

from job_finder.config import Settings
from job_finder.db.accounts import add_account
from job_finder.db.added import add_job, set_heading
from job_finder.db.decisions import undo_last
from job_finder.db.extractions import latest_facts, log_ai_call
from job_finder.db.requests import latest_request, worker_spend_usd
from job_finder.extract.ai import (
    ExtractionInvalid,
    ExtractorUnavailable,
    Usage,
)
from job_finder.extract.facts import Facts
from job_finder.extract.heading import HEADING_VERSION, Heading
from job_finder.worker import process_next, run_worker

NOW = datetime(2026, 11, 13, 9, 0).astimezone()
USAGE = Usage(900, 30)
# Its first line is a title fallback_title() takes.
AD = "Rendszergazda\n\n" + sample_ad("hu")


class FakeHeading:
    model = "claude-haiku-5-5"

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = 0

    def read_heading(self, text: str) -> tuple[Heading, Usage]:
        self.calls += 1
        if self.error:
            raise self.error
        return Heading(title="Linux rendszergazda", company="Példa Kft."), USAGE


class FakeExtractor:
    model = "claude-haiku-5-5"
    prompt_version = "extract-test"

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.titles: list[str] = []

    def extract(self, ad) -> tuple[Facts, Usage]:
        self.titles.append(ad.title)
        if self.error:
            raise self.error
        return ai_facts(), USAGE


class NoReader:
    """The CV reader: a job_read request never uses it."""

    model = "none"


def _settings(tmp_path: Path, **changes) -> Settings:
    base = Settings(
        db_path=tmp_path / "jobs.db",
        log_dir=tmp_path / "logs",
        request_interval=5.0,
        retry_wait=30.0,
        discord_webhook_url=None,
        sources_path=tmp_path / "sources.toml",
        anthropic_api_key="test",
    )
    return replace(base, **changes)


@pytest.fixture
def me(db) -> int:
    account = add_account(db, "Minta Anna").id
    db.commit()
    return account


def _add(db, me: int, text: str = AD):
    added = add_job(db, me, text=text, link=None, at=NOW)
    db.commit()
    return added


def _run(db, tmp_path, heading, extractor, **settings) -> None:
    families_seen: list[Sequence[str]] = []

    def facts_for(families: Sequence[str]):
        families_seen.append(families)
        return extractor

    assert process_next(
        db,
        NoReader(),  # type: ignore[arg-type]
        _settings(tmp_path, **settings),
        now=NOW,
        facts_for=facts_for,
        heading=heading,
    )


def _posting(db, posting_id: int):
    return db.execute(
        "SELECT title, company FROM postings WHERE id = ?", (posting_id,)
    ).fetchone()


def test_job_read_sets_heading_and_facts(db, tmp_path, me):
    added = _add(db, me)
    extractor = FakeExtractor()

    _run(db, tmp_path, FakeHeading(), extractor)

    assert tuple(_posting(db, added.posting_id)) == (
        "Linux rendszergazda",
        "Példa Kft.",
    )
    assert latest_facts(db, added.posting_id) == ai_facts()
    assert extractor.titles == ["Linux rendszergazda"]  # the facts see the new title
    request = latest_request(db, me, "job_read")
    assert request is not None and request.status == "done"
    calls = db.execute(
        "SELECT purpose, prompt_version, outcome FROM ai_calls ORDER BY id"
    ).fetchall()
    assert [tuple(c) for c in calls] == [
        ("job_read", HEADING_VERSION, "ok"),
        ("job_read", "extract-test", "ok"),
    ]


def test_job_read_heading_fails_uses_fallback(db, tmp_path, me):
    added = _add(db, me)
    heading = FakeHeading(ExtractionInvalid("schema mismatch", USAGE))

    _run(db, tmp_path, heading, FakeExtractor())

    assert heading.calls == 2  # retried once, as the extractor is
    assert _posting(db, added.posting_id)["title"] == "Rendszergazda"
    assert latest_facts(db, added.posting_id) == ai_facts()  # facts still read
    request = latest_request(db, me, "job_read")
    assert request is not None
    assert (request.status, request.error) == ("failed", "added.error.unread")


def test_job_read_api_down_keeps_blank_title_without_fallback(db, tmp_path, me):
    added = _add(db, me, text="x" * 200 + "\n" + sample_ad("hu"))

    _run(
        db,
        tmp_path,
        FakeHeading(ExtractorUnavailable("HTTP 500", fatal=False)),
        FakeExtractor(ExtractorUnavailable("HTTP 500", fatal=False)),
    )

    assert _posting(db, added.posting_id)["title"] == ""  # Saved shows "Added job"
    assert latest_facts(db, added.posting_id) is None
    rows = db.execute("SELECT purpose, outcome, error FROM ai_calls").fetchall()
    assert [tuple(r) for r in rows] == [("job_read", "error", "HTTP 500")]
    request = latest_request(db, me, "job_read")
    assert request is not None and request.error == "added.error.unread"


def test_job_read_keeps_an_edited_title(db, tmp_path, me):
    added = _add(db, me)
    set_heading(db, me, added.decision_id, title="My title", company=None)
    db.commit()
    heading = FakeHeading()

    _run(db, tmp_path, heading, FakeExtractor())

    assert tuple(_posting(db, added.posting_id)) == ("My title", None)
    assert heading.calls == 0  # nothing to read: the author already named it


def test_job_read_cancelled_when_removed(db, tmp_path, me):
    added = _add(db, me)
    assert undo_last(db, me, added.decision_id)
    db.commit()
    heading = FakeHeading()

    # The request went with the like (ON DELETE CASCADE): nothing is left to read.
    assert not process_next(
        db,
        NoReader(),  # type: ignore[arg-type]
        _settings(tmp_path),
        now=NOW,
        facts_for=lambda families: FakeExtractor(),
        heading=heading,
    )
    assert heading.calls == 0


def test_job_read_refused_over_cap(db, tmp_path, me):
    _add(db, me)
    heading = FakeHeading()

    _run(db, tmp_path, heading, FakeExtractor(), ai_monthly_cap_usd=0.0)

    assert heading.calls == 0
    request = latest_request(db, me, "job_read")
    assert request is not None and request.status == "refused"


def test_job_read_calls_count_towards_the_cap(db):
    log_ai_call(
        db,
        run_id=None,
        posting_id=None,
        purpose="job_read",
        model="claude-haiku-5-5",
        prompt_version=HEADING_VERSION,
        outcome="ok",
        usage=Usage(1_000_000, 0),
        at=NOW,
    )

    assert worker_spend_usd(db, now=NOW) > 0


def test_hourly_cleanup_drops_orphans(db, tmp_path, me):
    added = _add(db, me)
    assert undo_last(db, me, added.decision_id)
    db.commit()

    run_worker(
        db,
        _settings(tmp_path),
        once=True,
        reader=NoReader(),  # type: ignore[arg-type]
        tailor=None,  # type: ignore[arg-type]
        style=None,  # type: ignore[arg-type]
        facts_for=lambda families: FakeExtractor(),
        heading=FakeHeading(),
        clock=lambda: NOW,
    )

    assert db.execute("SELECT count(*) FROM postings").fetchone()[0] == 0


def test_try_again_reads_the_title_after_a_fallback(db, tmp_path, me):
    from job_finder.db.added import read_again

    added = _add(db, me)
    _run(db, tmp_path, FakeHeading(ExtractionInvalid("bad", USAGE)), FakeExtractor())
    assert _posting(db, added.posting_id)["title"] == "Rendszergazda"  # the fallback
    assert read_again(db, me, added.decision_id, at=NOW) == "queued"
    db.commit()

    _run(db, tmp_path, FakeHeading(), FakeExtractor())

    assert tuple(_posting(db, added.posting_id)) == (
        "Linux rendszergazda",
        "Példa Kft.",
    )


def test_job_read_over_cap_names_the_row_from_the_paste(db, tmp_path, me):
    added = _add(db, me)

    _run(db, tmp_path, FakeHeading(), FakeExtractor(), ai_monthly_cap_usd=0.0)

    # No read starts, but the paste's first line still beats "Added job".
    assert _posting(db, added.posting_id)["title"] == "Rendszergazda"


def test_job_read_over_cap_keeps_an_edited_title(db, tmp_path, me):
    added = _add(db, me)
    set_heading(db, me, added.decision_id, title="My title", company=None)
    db.commit()

    _run(db, tmp_path, FakeHeading(), FakeExtractor(), ai_monthly_cap_usd=0.0)

    assert _posting(db, added.posting_id)["title"] == "My title"


def test_job_read_removed_mid_read_is_a_cancel(db, tmp_path, me, caplog):
    from job_finder.db.added import remove_added

    added = _add(db, me)

    class RemovedWhileReading(FakeExtractor):
        def extract(self, ad) -> tuple[Facts, Usage]:
            assert remove_added(db, me, added.decision_id) == "removed"
            db.commit()
            return super().extract(ad)

    _run(db, tmp_path, FakeHeading(), RemovedWhileReading())

    assert "unexpectedly" not in caplog.text
    assert latest_request(db, me, "job_read") is None  # went with the job


def test_job_read_removed_during_the_heading_skips_the_facts(db, tmp_path, me):
    from job_finder.db.added import remove_added

    added = _add(db, me)

    class RemovedWhileNaming(FakeHeading):
        def read_heading(self, text: str) -> tuple[Heading, Usage]:
            assert remove_added(db, me, added.decision_id) == "removed"
            db.commit()
            return super().read_heading(text)

    extractor = FakeExtractor()
    _run(db, tmp_path, RemovedWhileNaming(), extractor)

    assert extractor.titles == []  # no paid call for a job that is gone


def test_try_again_keeps_facts_already_read(db, tmp_path, me):
    from job_finder.db.added import read_again

    added = _add(db, me)
    _run(db, tmp_path, FakeHeading(ExtractionInvalid("bad", USAGE)), FakeExtractor())
    assert read_again(db, me, added.decision_id, at=NOW) == "queued"
    db.commit()
    extractor = FakeExtractor()

    _run(db, tmp_path, FakeHeading(), extractor)

    assert extractor.titles == []  # the stored facts are the same prompt's: kept
    assert latest_facts(db, added.posting_id) == ai_facts()
    request = latest_request(db, me, "job_read")
    assert request is not None and request.status == "done"


def test_try_again_reads_facts_of_an_older_prompt(db, tmp_path, me):
    from job_finder.db.added import read_again

    added = _add(db, me)
    old = FakeExtractor()
    old.prompt_version = "extract-old"
    _run(db, tmp_path, FakeHeading(ExtractionInvalid("bad", USAGE)), old)
    assert read_again(db, me, added.decision_id, at=NOW) == "queued"
    db.commit()
    extractor = FakeExtractor()

    _run(db, tmp_path, FakeHeading(), extractor)

    assert extractor.titles == ["Linux rendszergazda"]


def test_job_read_ai_down_skips_the_facts_call(db, tmp_path, me):
    added = _add(db, me)
    extractor = FakeExtractor()

    _run(
        db,
        tmp_path,
        FakeHeading(ExtractorUnavailable("HTTP 401", fatal=True)),
        extractor,
    )

    assert extractor.titles == []  # a rejected key fails the second call too
    assert _posting(db, added.posting_id)["title"] == "Rendszergazda"  # fallback
    request = latest_request(db, me, "job_read")
    assert request is not None and request.error == "added.error.unread"


def test_job_read_over_daily_limit_names_the_row(db, tmp_path, me):
    added = _add(db, me)
    heading = FakeHeading()

    _run(db, tmp_path, heading, FakeExtractor(), ai_daily_limit_usd=0.0)

    assert heading.calls == 0
    request = latest_request(db, me, "job_read")
    assert request is not None
    assert (request.status, request.error) == ("refused", "cv.error.daily_limit")
    assert _posting(db, added.posting_id)["title"] == "Rendszergazda"
