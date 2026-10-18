import json
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest

from job_finder.extract.ai import (
    EXTRACT_MODEL,
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    AdInput,
    ClaudeExtractor,
    ExtractionInvalid,
    ExtractorUnavailable,
    Usage,
    user_message,
)
from job_finder.extract.facts import FACTS_SCHEMA, Facts

RECORDED = Path(__file__).parent / "fixtures" / "extract"
AD = AdInput("Rendszergazda", "ad")


def recorded(name: str) -> dict[str, Any]:
    return json.loads((RECORDED / name).read_text("utf-8"))


def extractor_for(
    answer: int | dict[str, Any], captured: list[dict[str, Any]] | None = None
) -> ClaudeExtractor:
    """answer is a Messages API response body (HTTP 200) or a bare error status."""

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
    return ClaudeExtractor(client)


def test_extract_returns_facts_and_usage():
    facts, usage = extractor_for(recorded("api_ok.json")).extract(AD)
    assert isinstance(facts, Facts)
    assert facts.education_preferred == "degree"
    assert usage == Usage(input_tokens=1800, output_tokens=350)


def test_extractor_names_model_and_prompt_version():
    extractor = extractor_for(recorded("api_ok.json"))
    assert (extractor.model, extractor.prompt_version) == (
        EXTRACT_MODEL,
        PROMPT_VERSION,
    )
    assert EXTRACT_MODEL == "claude-haiku-5-5"


def test_request_shape():
    captured: list[dict[str, Any]] = []
    ad = AdInput(
        "Rendszergazda",
        "Feladatok\nSzerverek.",
        (("Location", "Budaörs (Pest megye)"),),
    )
    extractor_for(recorded("api_ok.json"), captured).extract(ad)
    body = captured[0]
    assert body["model"] == "claude-haiku-5-5"
    assert body["output_config"]["effort"] == "low"
    assert body["output_config"]["format"] == {
        "type": "json_schema",
        "schema": FACTS_SCHEMA,
    }
    assert body["messages"] == [{"role": "user", "content": user_message(ad)}]
    assert body["system"]
    assert "temperature" not in body
    assert "thinking" not in body


@pytest.mark.parametrize("fixture", ["api_refusal.json", "api_max_tokens.json"])
def test_refusal_and_max_tokens_are_invalid(fixture):
    with pytest.raises(ExtractionInvalid) as exc:
        extractor_for(recorded(fixture)).extract(AD)
    assert exc.value.usage.input_tokens == 1800


def test_schema_mismatch_is_invalid():
    body = recorded("api_ok.json")
    body["content"][0]["text"] = "{}"
    with pytest.raises(ExtractionInvalid):
        extractor_for(body).extract(AD)


def test_no_text_block_is_invalid():
    body = recorded("api_ok.json")
    body["content"] = []
    with pytest.raises(ExtractionInvalid):
        extractor_for(body).extract(AD)


@pytest.mark.parametrize("status", [401, 403])
def test_rejected_key_is_fatal_unavailable(status):
    with pytest.raises(ExtractorUnavailable) as exc:
        extractor_for(status).extract(AD)
    assert exc.value.fatal


def test_500_is_nonfatal_unavailable():
    with pytest.raises(ExtractorUnavailable) as exc:
        extractor_for(500).extract(AD)
    assert not exc.value.fatal


def test_prompt_version_is_v4():
    assert PROMPT_VERSION == "extract-v4"


def test_prompt_marks_either_or_languages_required():
    # v3 regression (#46): "English and German, or English and Italian" read as optional.
    assert "mark each alternative as required" in SYSTEM_PROMPT


def test_prompt_says_text_requirements_count_beyond_the_card():
    # v2 regression (#48): French required in the text, missing from the card,
    # was read as only preferred.
    assert "even when the card does not list" in SYSTEM_PROMPT


def test_user_message_lists_page_data():
    ad = AdInput(
        "IT support",
        "Feladatok\nHibaelhárítás.",
        (
            ("Location", "Budaörs (Pest megye)"),
            ("Card location", "Hibrid • Budaörs"),
            ("Experience", "Pályakezdő/friss diplomás"),
        ),
    )
    assert user_message(ad) == (
        "Cím: IT support\n"
        "\n"
        "Page data (the job site's own fields):\n"
        "- Location: Budaörs (Pest megye)\n"
        "- Card location: Hibrid • Budaörs\n"
        "- Experience: Pályakezdő/friss diplomás\n"
        "\n"
        "Ad text:\n"
        "Feladatok\nHibaelhárítás."
    )


def test_user_message_without_page_data():
    assert user_message(AdInput("X", "Y")) == "Cím: X\n\nAd text:\nY"
