"""The title/company reader for hand-added jobs (docs/plan-add-job.md, Task 3)."""

import json
from typing import Any

import anthropic
import httpx2
import pytest

from job_finder.extract.ai import ExtractionInvalid, ExtractorUnavailable, Usage
from job_finder.extract.heading import (
    HEADING_PROMPT,
    HEADING_VERSION,
    ClaudeHeadingReader,
    Heading,
)


def _answer(text: str, stop: str = "end_turn") -> dict[str, Any]:
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop,
        "stop_sequence": None,
        "usage": {"input_tokens": 900, "output_tokens": 30},
    }


def reader_for(
    answer: int | dict[str, Any], captured: list[dict[str, Any]] | None = None
) -> ClaudeHeadingReader:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if captured is not None:
            captured.append(json.loads(request.content))
        if isinstance(answer, int):
            error = {"type": "error", "error": {"type": "api_error", "message": "x"}}
            return httpx2.Response(answer, json=error)
        return httpx2.Response(200, json=answer)

    client = anthropic.Anthropic(
        api_key="test",
        max_retries=0,
        http_client=anthropic.DefaultHttpxClient(
            transport=httpx2.MockTransport(handler)
        ),
    )
    return ClaudeHeadingReader(client, model="claude-haiku-5-5")


def test_read_heading_returns_title_company_and_usage():
    captured: list[dict[str, Any]] = []
    reader = reader_for(
        _answer('{"title": "Rendszergazda", "company": "Példa Kft."}'), captured
    )

    heading, usage = reader.read_heading("Rendszergazda\nPélda Kft. keres…")

    assert heading == Heading(title="Rendszergazda", company="Példa Kft.")
    assert usage == Usage(900, 30)
    (body,) = captured
    assert body["system"] == HEADING_PROMPT
    assert "Rendszergazda\nPélda Kft. keres…" in body["messages"][0]["content"]
    assert body["model"] == "claude-haiku-5-5"


def test_read_heading_company_may_be_null():
    reader = reader_for(_answer('{"title": "Helpdesk", "company": null}'))

    assert reader.read_heading("ad")[0] == Heading(title="Helpdesk", company=None)


@pytest.mark.parametrize(
    "answer",
    [
        _answer('{"company": "x"}'),  # no title
        _answer('{"title": "  ", "company": null}'),  # a blank title
        _answer("not json"),
        _answer('{"title": "x", "company": null}', stop="max_tokens"),
    ],
)
def test_read_heading_invalid_answer(answer):
    with pytest.raises(ExtractionInvalid):
        reader_for(answer).read_heading("ad")


def test_read_heading_api_down():
    with pytest.raises(ExtractorUnavailable):
        reader_for(500).read_heading("ad")


def test_heading_version_is_named():
    assert HEADING_VERSION == "heading-1"
