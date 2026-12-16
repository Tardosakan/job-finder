import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from factories import card

from job_finder.db.details import save_detail
from job_finder.db.extractions import (
    credit_failures,
    delete_failed,
    latest_facts,
    pending_extractions,
)
from job_finder.db.postings import upsert_cards
from job_finder.enrich import ad_input, extract_pending
from job_finder.extract.ai import (
    AdInput,
    BatchNotStarted,
    ExtractionInvalid,
    ExtractorUnavailable,
    Usage,
    prompt_version_for,
)
from job_finder.extract.facts import Facts
from job_finder.sources.base import AdDetail

BUDAPEST = timezone(timedelta(hours=2))
FACTS = Facts.model_validate_json(
    (Path(__file__).parent / "fixtures" / "extract" / "facts_ok.json").read_text(
        "utf-8"
    )
)
USAGE = Usage(input_tokens=100, output_tokens=20)


def NOW() -> datetime:
    return datetime(2026, 10, 18, 7, 10, tzinfo=BUDAPEST)


class ScriptedExtractor:
    model = "claude-haiku-5-5"

    def __init__(
        self, *answers: Facts | Exception, prompt_version: str = "extract-v1"
    ) -> None:
        self.answers = list(answers)
        self.prompt_version = prompt_version
        self.calls: list[str] = []
        self.inputs: list[AdInput] = []

    def extract(self, ad: AdInput) -> tuple[Facts, Usage]:
        self.calls.append(ad.title)
        self.inputs.append(ad)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer, USAGE


def invalid() -> ExtractionInvalid:
    return ExtractionInvalid("schema mismatch", USAGE)


def add_with_details(db, *numbers: int) -> list[int]:
    upsert_cards(
        db, [card(n) for n in numbers], seen_on=date(2026, 10, 18), run_id=None
    )
    ids = []
    for n in numbers:
        pid = db.execute(
            "SELECT id FROM postings WHERE source_id = ?", (str(n),)
        ).fetchone()[0]
        save_detail(db, pid, AdDetail(f"Munka {n}.", None, None, {}), fetched_at=NOW())
        ids.append(pid)
    db.commit()
    return ids


def run(db, extractor, limit: int = 50):
    return extract_pending(db, extractor, run_id=None, now=NOW, limit=limit)


def ai_calls(db) -> list[str]:
    return [r[0] for r in db.execute("SELECT outcome FROM ai_calls ORDER BY id")]


def test_success_saved_and_usage_logged(db):
    (pid,) = add_with_details(db, 1)
    stats = run(db, ScriptedExtractor(FACTS))
    assert (stats.extracted, stats.failed, stats.errors) == (1, 0, 0)
    assert latest_facts(db, pid) == FACTS
    row = db.execute("SELECT * FROM ai_calls").fetchone()
    assert (row["outcome"], row["input_tokens"], row["output_tokens"]) == (
        "ok",
        100,
        20,
    )
    assert (row["purpose"], row["model"], row["posting_id"]) == (
        "extract",
        "claude-haiku-5-5",
        pid,
    )
    assert pending_extractions(db, prompt_version="extract-v1", limit=10) == []


def test_invalid_then_valid_retries_once(db):
    (pid,) = add_with_details(db, 1)
    stats = run(db, ScriptedExtractor(invalid(), FACTS))
    assert stats.extracted == 1
    assert ai_calls(db) == ["invalid", "ok"]
    assert latest_facts(db, pid) == FACTS


def test_invalid_twice_marks_failed_and_not_pending_again(db):
    (pid,) = add_with_details(db, 1)
    stats = run(db, ScriptedExtractor(invalid(), invalid()))
    assert (stats.extracted, stats.failed) == (0, 1)
    assert latest_facts(db, pid) is None
    row = db.execute("SELECT status, error FROM extractions").fetchone()
    assert (row["status"], row["error"]) == ("failed", "schema mismatch")
    again = ScriptedExtractor()
    assert run(db, again).failed == 0
    assert again.calls == []


def test_invalid_attempt_committed_before_retry(db):
    add_with_details(db, 1)
    path = db.execute("PRAGMA database_list").fetchone()["file"]
    seen: list[list[str]] = []

    class PeekingExtractor(ScriptedExtractor):
        def extract(self, ad: AdInput) -> tuple[Facts, Usage]:
            if self.calls:  # the retry: another process must see and lock the DB
                other = sqlite3.connect(path, timeout=0, isolation_level=None)
                try:
                    seen.append(
                        [r[0] for r in other.execute("SELECT outcome FROM ai_calls")]
                    )
                    other.execute("BEGIN IMMEDIATE")  # raises if the write lock is held
                    other.execute("ROLLBACK")
                finally:
                    other.close()
            return super().extract(ad)

    assert run(db, PeekingExtractor(invalid(), FACTS)).extracted == 1
    assert seen == [["invalid"]]


def test_api_error_leaves_no_row(db):
    add_with_details(db, 1)
    stats = run(db, ScriptedExtractor(ExtractorUnavailable("overloaded", fatal=False)))
    assert (stats.errors, stats.stopped) == (1, None)
    assert db.execute("SELECT count(*) FROM extractions").fetchone()[0] == 0
    assert ai_calls(db) == ["error"]
    assert len(pending_extractions(db, prompt_version="extract-v1", limit=10)) == 1


def test_failed_call_keeps_its_reason(db):
    add_with_details(db, 1)
    reason = "HTTP 400: Your credit balance is too low"
    run(db, ScriptedExtractor(ExtractorUnavailable(reason, fatal=True, credit=True)))
    rows = db.execute("SELECT outcome, error FROM ai_calls").fetchall()
    assert [tuple(r) for r in rows] == [("error", reason)]


def test_ok_call_has_no_error(db):
    add_with_details(db, 1)
    run(db, ScriptedExtractor(FACTS))
    assert db.execute("SELECT error FROM ai_calls").fetchone()[0] is None


def test_auth_error_stops_extraction(db):
    add_with_details(db, 1, 2)
    extractor = ScriptedExtractor(
        ExtractorUnavailable("API key rejected (HTTP 401)", fatal=True), FACTS
    )
    stats = run(db, extractor)
    assert len(extractor.calls) == 1
    assert stats.stopped == "API key rejected (HTTP 401)"


def test_three_errors_in_a_row_stop(db):
    add_with_details(db, 1, 2, 3, 4)
    down = [ExtractorUnavailable("HTTP 529", fatal=False) for _ in range(3)]
    extractor = ScriptedExtractor(*down, FACTS)
    stats = run(db, extractor)
    assert len(extractor.calls) == 3
    assert stats.errors == 3
    assert stats.stopped == "3 API errors in a row (last: HTTP 529)"


def test_new_prompt_version_makes_posting_pending(db):
    (pid,) = add_with_details(db, 1)
    run(db, ScriptedExtractor(FACTS))
    newer = FACTS.model_copy(update={"job_type": "üzemeltető"})
    stats = run(db, ScriptedExtractor(newer, prompt_version="extract-v2"))
    assert stats.extracted == 1
    latest = latest_facts(db, pid)
    assert latest is not None
    assert latest.job_type == "üzemeltető"


def test_delete_failed_allows_retry(db):
    add_with_details(db, 1)
    run(db, ScriptedExtractor(invalid(), invalid()))
    assert delete_failed(db, prompt_version="extract-v1") == 1
    assert run(db, ScriptedExtractor(FACTS)).extracted == 1


def test_limit_and_postings_without_details_skipped(db):
    add_with_details(db, 1, 2)
    upsert_cards(
        db, [card(3)], seen_on=date(2026, 10, 18), run_id=None
    )  # no ad text yet
    extractor = ScriptedExtractor(FACTS, FACTS)
    assert run(db, extractor, limit=5).extracted == 2


def row(**fields: Any) -> dict[str, Any]:
    """A pending_extractions row."""
    base: dict[str, Any] = {
        "posting_id": 1,
        "title": "IT support",
        "text": "Feladatok",
        "structured": "{}",
        "location": None,
        "experience": None,
        "requirements": "[]",
    }
    return {**base, **fields}


def test_page_lines_clean_values():
    structured = {
        "addressLocality": "Budaörs",
        "addressRegion": "Pest megye",
        "experienceRequirements": "1-3 év tapasztalat",
        "educationRequirements": "Angol középfok, Középiskola",
        "occupationalCategory": "",
        "employmentType": ", Alkalmazotti jogviszony",
    }
    ad = ad_input(
        row(
            structured=json.dumps(structured, ensure_ascii=False),
            location="Hibrid • Budaörs",
            experience="1-3 év tapasztalat",
            requirements='["1-3 év tapasztalat", "Angol középfok"]',
        )
    )
    assert ad.page == (
        ("Location", "Budaörs (Pest megye)"),
        ("Card location", "Hibrid • Budaörs"),
        ("Experience", "1-3 év tapasztalat"),
        ("Card requirements", "1-3 év tapasztalat · Angol középfok"),
        ("Education", "Angol középfok, Középiskola"),
        ("Employment", "Alkalmazotti jogviszony"),
    )
    assert (ad.title, ad.text) == ("IT support", "Feladatok")


def test_ad_input_falls_back_to_card_experience():
    ad = ad_input(row(experience="Pályakezdő/friss diplomás"))
    assert ad.page == (("Experience", "Pályakezdő/friss diplomás"),)


def test_ad_input_without_any_page_data():
    assert ad_input(row()).page == ()


def test_extract_pending_passes_page_data(db):
    (pid,) = add_with_details(db, 1)
    address = {"addressLocality": "Budaörs", "addressRegion": "Pest megye"}
    save_detail(db, pid, AdDetail("Munka 1.", None, None, address), fetched_at=NOW())
    extractor = ScriptedExtractor(FACTS)
    run(db, extractor)
    assert ("Location", "Budaörs (Pest megye)") in extractor.inputs[0].page


def test_v1_facts_kept_when_v2_fails(db):
    (pid,) = add_with_details(db, 1)
    run(db, ScriptedExtractor(FACTS, prompt_version="extract-v1"))
    run(db, ScriptedExtractor(invalid(), invalid(), prompt_version="extract-v2"))
    assert latest_facts(db, pid) == FACTS


def test_family_list_edit_makes_read_postings_pending(db):
    (pid,) = add_with_details(db, 1)
    before = prompt_version_for(("network", "data"))
    run(db, ScriptedExtractor(FACTS, prompt_version=before))
    same = prompt_version_for(("data", "network"))
    assert pending_extractions(db, prompt_version=same, limit=10) == []
    edited = prompt_version_for(("network", "data", "software development"))
    newer = FACTS.model_copy(update={"role_family": "software development"})
    assert run(db, ScriptedExtractor(newer, prompt_version=edited)).extracted == 1
    latest = latest_facts(db, pid)
    assert latest is not None and latest.role_family == "software development"


class BatchingExtractor(ScriptedExtractor):
    """Answers a batch from a dict (posting id -> result), or raises; live like Scripted."""

    def __init__(self, batch: dict[int, Any] | Exception, *answers: Facts | Exception):
        super().__init__(*answers)
        self.batch = batch
        self.batched: list[list[int]] = []

    def extract_batch(self, ads, *, clock=None, sleep=None, delay=None):
        self.batched.append(sorted(ads))
        if isinstance(self.batch, Exception):
            raise self.batch
        return {pid: r for pid, r in self.batch.items() if pid in ads}


def run_batch(db, extractor, limit: int = 50):
    return extract_pending(db, extractor, run_id=None, now=NOW, limit=limit, batch=True)


def purposes(db) -> list[str]:
    return [r[0] for r in db.execute("SELECT purpose FROM ai_calls ORDER BY id")]


def test_batch_saves_facts_and_logs_batch_purpose(db):
    a, b = add_with_details(db, 1, 2)
    extractor = BatchingExtractor({a: (FACTS, USAGE), b: (FACTS, USAGE)})
    stats = run_batch(db, extractor)
    assert stats.extracted == 2
    assert latest_facts(db, a) == FACTS and latest_facts(db, b) == FACTS
    assert purposes(db) == ["extract_batch", "extract_batch"]
    assert ai_calls(db) == ["ok", "ok"]
    assert extractor.calls == []


def test_batch_with_nothing_pending_sends_nothing(db):
    extractor = BatchingExtractor({})
    run_batch(db, extractor)
    assert extractor.batched == []


def test_batch_invalid_is_retried_live_once(db):
    (pid,) = add_with_details(db, 1)
    extractor = BatchingExtractor({pid: invalid()}, FACTS)
    stats = run_batch(db, extractor)
    assert stats.extracted == 1
    assert latest_facts(db, pid) == FACTS
    assert ai_calls(db) == ["invalid", "ok"]
    assert purposes(db) == ["extract_batch", "extract"]


def test_batch_invalid_twice_marks_failed(db):
    (pid,) = add_with_details(db, 1)
    stats = run_batch(db, BatchingExtractor({pid: invalid()}, invalid()))
    assert stats.failed == 1
    assert pending_extractions(db, prompt_version="extract-v1", limit=10) == []


def test_batch_invalid_then_live_error_stays_pending(db):
    (pid,) = add_with_details(db, 1)
    down = ExtractorUnavailable("HTTP 529", fatal=False)
    stats = run_batch(db, BatchingExtractor({pid: invalid()}, down))
    assert stats.errors == 1
    assert latest_facts(db, pid) is None
    pending = pending_extractions(db, prompt_version="extract-v1", limit=10)
    assert [r["posting_id"] for r in pending] == [pid]


def test_batch_missing_answers_stay_pending(db):
    a, b = add_with_details(db, 1, 2)
    extractor = BatchingExtractor({a: (FACTS, USAGE)})
    stats = run_batch(db, extractor)
    assert (stats.extracted, stats.errors) == (1, 1)
    assert purposes(db) == ["extract_batch"]
    run_batch(db, extractor)
    assert extractor.batched[-1] == [b]


def test_batch_credit_error_stops_and_is_counted(db):
    add_with_details(db, 1)
    credit = ExtractorUnavailable(
        "HTTP 400: Your credit balance is too low", fatal=True, credit=True
    )
    stats = run_batch(db, BatchingExtractor(credit))
    assert stats.stopped == "HTTP 400: Your credit balance is too low"
    assert credit_failures(db, since=datetime(2026, 10, 18, tzinfo=BUDAPEST)) == 1
    assert purposes(db) == ["extract_batch"]


def test_live_mode_ignores_extract_batch(db):
    (pid,) = add_with_details(db, 1)
    extractor = BatchingExtractor({pid: (FACTS, USAGE)}, FACTS)
    run(db, extractor)
    assert extractor.batched == []
    assert len(extractor.calls) == 1
    assert purposes(db) == ["extract"]


def test_batched_falls_back_to_live_when_not_started(db):
    a, b = add_with_details(db, 1, 2)
    extractor = BatchingExtractor(
        BatchNotStarted("HTTP 529", fatal=False), FACTS, FACTS
    )
    stats = run_batch(db, extractor)
    assert stats.stopped is None
    assert stats.extracted == 2
    assert latest_facts(db, a) == FACTS and latest_facts(db, b) == FACTS
    assert purposes(db) == ["extract_batch", "extract", "extract"]
    assert ai_calls(db) == ["error", "ok", "ok"]


def test_batched_error_after_create_does_not_go_live(db):
    add_with_details(db, 1)
    extractor = BatchingExtractor(ExtractorUnavailable("HTTP 529", fatal=False), FACTS)
    stats = run_batch(db, extractor)
    assert extractor.calls == []
    assert stats.stopped == "HTTP 529"


def test_batched_logs_ads_left_pending(db, caplog):
    a, _b, _c = add_with_details(db, 1, 2, 3)
    with caplog.at_level("WARNING"):
        run_batch(db, BatchingExtractor({a: (FACTS, USAGE)}))
    assert any(
        "2 ads without an answer stay pending" in r.getMessage() for r in caplog.records
    )


def test_ads_read_with_v7_wait_for_a_reread(db):
    """A new prompt reads new ads only; --reread takes the old ones too."""
    add_with_details(db, 1)
    run(db, ScriptedExtractor(FACTS, prompt_version="extract-v7:ab12"))
    newer = ScriptedExtractor(FACTS, FACTS, prompt_version="extract-v8:ab12")
    assert run(db, newer).extracted == 0
    stats = extract_pending(db, newer, run_id=None, now=NOW, limit=10, reread=True)
    assert stats.extracted == 1
