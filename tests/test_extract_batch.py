"""Reading ads in one Message Batch, against a fake Batches API."""

import json
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest

from job_finder.extract.ai import (
    BATCH_MAX_WAIT,
    AdInput,
    BatchExtractor,
    BatchNotStarted,
    ClaudeExtractor,
    ExtractionInvalid,
    ExtractorUnavailable,
    Usage,
    poll_delay,
)

RECORDED = Path(__file__).parent / "fixtures" / "extract"
ADS = {1: AdInput("Rendszergazda", "ad one"), 2: AdInput("Fejlesztő", "ad two")}
BATCH_URL = "https://api.anthropic.com/v1/messages/batches"


def ok_message() -> dict[str, Any]:
    return json.loads((RECORDED / "api_ok.json").read_text("utf-8"))


def succeeded(custom_id: str, message: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "custom_id": custom_id,
        "result": {"type": "succeeded", "message": message or ok_message()},
    }


def errored(custom_id: str) -> dict[str, Any]:
    error = {"type": "error", "error": {"type": "api_error", "message": "boom"}}
    return {"custom_id": custom_id, "result": {"type": "errored", "error": error}}


def expired(custom_id: str) -> dict[str, Any]:
    return {"custom_id": custom_id, "result": {"type": "expired"}}


def batch_body(status: str) -> dict[str, Any]:
    return {
        "id": "msgbatch_1",
        "type": "message_batch",
        "processing_status": status,
        "request_counts": {
            "processing": 0,
            "succeeded": 0,
            "errored": 0,
            "canceled": 0,
            "expired": 0,
        },
        "created_at": "2026-11-17T07:00:00Z",
        "expires_at": "2026-11-18T07:00:00Z",
        "ended_at": None,
        "cancel_initiated_at": None,
        "archived_at": None,
        "results_url": f"{BATCH_URL}/msgbatch_1/results" if status == "ended" else None,
    }


class FakeBatches:
    """The Batches API: a list of statuses to answer in turn, then the results."""

    def __init__(
        self,
        statuses: list[str | int],
        results: list[dict[str, Any]],
        *,
        create_error: tuple[int, str] | None = None,
        ends_on_cancel: bool = False,
        cancel_error: int | None = None,
    ) -> None:
        self.cancel_error = cancel_error
        self.statuses = statuses
        self.results = results
        self.create_error = create_error
        self.ends_on_cancel = ends_on_cancel
        self.created: list[dict[str, Any]] = []
        self.cancelled = 0
        self.cancelled_at: list[float] = []

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if request.method == "POST" and path == "/v1/messages/batches":
            if self.create_error:
                status, message = self.create_error
                error = {"type": "error", "error": {"type": "x", "message": message}}
                return httpx2.Response(status, json=error)
            self.created.append(json.loads(request.content))
            return httpx2.Response(200, json=batch_body("in_progress"))
        if path.endswith("/cancel"):
            self.cancelled += 1
            if self.ends_on_cancel:
                self.statuses = ["ended"]
            if self.cancel_error:
                error = {"type": "error", "error": {"type": "x", "message": "ended"}}
                return httpx2.Response(self.cancel_error, json=error)
            return httpx2.Response(200, json=batch_body("canceling"))
        if path.endswith("/results"):
            lines = "\n".join(json.dumps(r) for r in self.results)
            return httpx2.Response(200, text=lines)
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        if isinstance(status, int):  # a failed status check
            error = {"type": "error", "error": {"type": "x", "message": "busy"}}
            return httpx2.Response(status, json=error)
        return httpx2.Response(200, json=batch_body(status))


def extractor_for(fake: FakeBatches) -> ClaudeExtractor:
    client = anthropic.Anthropic(
        api_key="test",
        max_retries=0,
        http_client=anthropic.DefaultHttpxClient(
            transport=httpx2.MockTransport(fake.handler)
        ),
    )
    return ClaudeExtractor(client)


def read(extractor: ClaudeExtractor, fake_time, delay=lambda waited: 10.0):
    return extractor.extract_batch(
        ADS, clock=fake_time.clock, sleep=fake_time.sleep, delay=delay
    )


def test_poll_delay_is_sane():
    for waited in (0, 5, 60, 600, 1799):
        assert 0 < poll_delay(waited) <= 60
    assert poll_delay(0) <= poll_delay(600)


def test_claude_extractor_can_batch():
    assert isinstance(extractor_for(FakeBatches(["ended"], [])), BatchExtractor)


def test_batch_sends_one_request_per_ad(fake_time):
    fake = FakeBatches(["ended"], [])
    extractor = extractor_for(fake)
    read(extractor, fake_time)
    assert len(fake.created) == 1
    requests = fake.created[0]["requests"]
    assert [r["custom_id"] for r in requests] == ["posting-1", "posting-2"]
    assert requests[0]["params"] == json.loads(json.dumps(extractor.params(ADS[1])))


def test_batch_results_matched_by_custom_id(fake_time):
    fake = FakeBatches(
        ["ended"],
        [expired("posting-3"), succeeded("posting-2"), errored("posting-1")],
    )
    results = read(extractor_for(fake), fake_time)
    assert set(results) == {2}
    facts, usage = results[2]  # type: ignore[misc]
    assert facts.education_preferred == "degree"
    assert usage == Usage(input_tokens=1800, output_tokens=350)


def test_batch_ignores_unknown_custom_ids(fake_time):
    fake = FakeBatches(["ended"], [succeeded("other-9"), succeeded("posting-x")])
    assert read(extractor_for(fake), fake_time) == {}


def test_batch_invalid_answer_is_returned_not_raised(fake_time):
    message = ok_message() | {"stop_reason": "max_tokens"}
    fake = FakeBatches(["ended"], [succeeded("posting-1", message)])
    results = read(extractor_for(fake), fake_time)
    assert isinstance(results[1], ExtractionInvalid)


def test_batch_waits_with_poll_delay(fake_time):
    fake = FakeBatches(["in_progress", "ended"], [])  # create answers the first status
    read(extractor_for(fake), fake_time, delay=lambda waited: 7.0)
    assert fake_time.sleeps == [7.0, 7.0]
    assert fake.cancelled == 0


def test_batch_timeout_cancels_and_keeps_finished(fake_time):
    fake = FakeBatches(["in_progress"], [succeeded("posting-1")], ends_on_cancel=True)
    results = read(extractor_for(fake), fake_time, delay=lambda waited: 60.0)
    assert fake.cancelled == 1
    assert fake_time.now >= BATCH_MAX_WAIT
    assert set(results) == {1}


def test_batch_that_never_ends_after_cancel_returns_nothing(fake_time):
    fake = FakeBatches(["in_progress"], [succeeded("posting-1")])
    results = read(extractor_for(fake), fake_time, delay=lambda waited: 60.0)
    assert fake.cancelled == 1
    assert results == {}


def test_batch_create_error_raises_unavailable(fake_time):
    fake = FakeBatches(
        ["ended"], [], create_error=(400, "Your credit balance is too low")
    )
    with pytest.raises(ExtractorUnavailable) as caught:
        read(extractor_for(fake), fake_time)
    assert caught.value.fatal and caught.value.credit


def test_batch_of_nothing_sends_nothing(fake_time):
    fake = FakeBatches(["ended"], [])
    assert (
        extractor_for(fake).extract_batch(
            {}, clock=fake_time.clock, sleep=fake_time.sleep
        )
        == {}
    )
    assert fake.created == []


def test_batch_rides_out_a_failed_status_check(fake_time):
    fake = FakeBatches(["in_progress", 529, "ended"], [succeeded("posting-1")])
    assert set(read(extractor_for(fake), fake_time)) == {1}


def test_batch_refused_cancel_still_reads_finished(fake_time):
    fake = FakeBatches(
        ["in_progress"], [succeeded("posting-1")], ends_on_cancel=True, cancel_error=400
    )
    results = read(extractor_for(fake), fake_time, delay=lambda waited: 60.0)
    assert fake.cancelled == 1
    assert set(results) == {1}


def test_batch_logs_unanswered_kinds(fake_time, caplog):
    fake = FakeBatches(
        ["ended"],
        [
            succeeded("posting-1"),
            errored("posting-2"),
            errored("posting-3"),
            expired("posting-4"),
        ],
    )
    extractor = extractor_for(fake)
    ads = {n: AdInput("Állás", f"ad {n}") for n in (1, 2, 3, 4)}
    with caplog.at_level("WARNING"):
        extractor.extract_batch(ads, clock=fake_time.clock, sleep=fake_time.sleep)
    warnings = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert len(warnings) == 1
    assert "2 errored" in warnings[0] and "1 expired" in warnings[0]


def test_batch_all_answered_logs_nothing(fake_time, caplog):
    fake = FakeBatches(["ended"], [succeeded("posting-1"), succeeded("posting-2")])
    with caplog.at_level("WARNING"):
        read(extractor_for(fake), fake_time)
    assert not [r for r in caplog.records if r.levelname == "WARNING"]


def test_batch_create_passing_error_raises_not_started(fake_time):
    fake = FakeBatches(["ended"], [], create_error=(529, "Overloaded"))
    with pytest.raises(BatchNotStarted) as caught:
        read(extractor_for(fake), fake_time)
    assert not caught.value.fatal


def test_batch_create_credit_error_stays_fatal(fake_time):
    fake = FakeBatches(
        ["ended"], [], create_error=(400, "Your credit balance is too low")
    )
    with pytest.raises(ExtractorUnavailable) as caught:
        read(extractor_for(fake), fake_time)
    assert not isinstance(caught.value, BatchNotStarted)
    assert caught.value.fatal
