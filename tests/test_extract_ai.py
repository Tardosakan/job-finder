import json
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest

from job_finder.extract.ai import (
    ENGLISH_RULE,
    EXTRACT_MODEL,
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    AdInput,
    ClaudeExtractor,
    ExtractionInvalid,
    ExtractorUnavailable,
    Usage,
    good_versions,
    prompt_version_for,
    user_message,
)
from job_finder.extract.facts import FACTS_SCHEMA, Facts, facts_schema

RECORDED = Path(__file__).parent / "fixtures" / "extract"
AD = AdInput("Rendszergazda", "ad")


def recorded(name: str) -> dict[str, Any]:
    return json.loads((RECORDED / name).read_text("utf-8"))


def extractor_for(
    answer: int | dict[str, Any],
    captured: list[dict[str, Any]] | None = None,
    families: tuple[str, ...] = (),
    *,
    message: str = "x",
    body: str | None = None,
) -> ClaudeExtractor:
    """answer is a Messages API response body (HTTP 200) or a bare error status.

    An error status answers Anthropic's error JSON with `message`, or the plain `body`.
    """

    def handler(request: httpx2.Request) -> httpx2.Response:
        if captured is not None:
            captured.append(json.loads(request.content))
        if isinstance(answer, int):
            if body is not None:
                return httpx2.Response(answer, text=body)
            error = {
                "type": "error",
                "error": {"type": "api_error", "message": message},
            }
            return httpx2.Response(answer, json=error)
        return httpx2.Response(200, json=answer)

    client = anthropic.Anthropic(
        api_key="test",
        max_retries=0,
        http_client=anthropic.DefaultHttpxClient(
            transport=httpx2.MockTransport(handler)
        ),
    )
    return ClaudeExtractor(client, families=families)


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


CREDIT = "Your credit balance is too low to access the Anthropic API."


def test_reason_keeps_the_message():
    with pytest.raises(ExtractorUnavailable) as exc:
        extractor_for(500, message="Overloaded").extract(AD)
    assert exc.value.reason == "HTTP 500: Overloaded"
    assert not exc.value.credit


def test_credit_error_is_fatal():
    with pytest.raises(ExtractorUnavailable) as exc:
        extractor_for(400, message=CREDIT).extract(AD)
    assert exc.value.credit and exc.value.fatal
    assert exc.value.reason.startswith("HTTP 400: Your credit balance")


def test_long_message_is_cut_to_200():
    with pytest.raises(ExtractorUnavailable) as exc:
        extractor_for(400, message="a" * 500).extract(AD)
    assert exc.value.reason == "HTTP 400: " + "a" * 200


def test_error_without_body():
    with pytest.raises(ExtractorUnavailable) as exc:
        extractor_for(502, body="Bad gateway").extract(AD)
    assert exc.value.reason.startswith("HTTP 502")
    assert not exc.value.credit


def test_prompt_version_is_v8():
    assert PROMPT_VERSION == "extract-v8"


def test_v7_facts_count_as_read_for_the_same_families():
    assert good_versions(PROMPT_VERSION) == ("extract-v8", "extract-v7")
    assert good_versions("extract-v8:ab12") == ("extract-v8:ab12", "extract-v7:ab12")
    assert good_versions("something-else") == ("something-else",)


def test_prompt_examples_span_fields():
    # Not tech-specific (roadmap §8): the model copies its examples.
    for word in ("könyvelés", "ápoló", "jogosítvány", "Excel"):
        assert word in SYSTEM_PROMPT
    assert "Hungarian job site" not in SYSTEM_PROMPT
    assert "Active Directory" not in SYSTEM_PROMPT


def test_prompt_keeps_licences_out_of_skills():
    assert "Qualifications are certificates, licences" in SYSTEM_PROMPT
    assert "Keep them out of skills" in SYSTEM_PROMPT
    # Not "titles": the model would read a job name ("rendszergazda") as one.
    assert "titles" not in SYSTEM_PROMPT


def test_prompt_explains_weekly_hours():
    # v6: daily hours × 5, a range's lower end, flexible → null.
    assert "weekly_hours" in SYSTEM_PROMPT
    assert "napi 4 óra" in SYSTEM_PROMPT


def test_prompt_leaves_shift_patterns_without_weekly_hours():
    # A "12 órás műszak" is often 3-4 days a week: × 5 would make it 60 h.
    assert "12 órás műszak" in SYSTEM_PROMPT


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


FAMILIES = ("IT support / helpdesk", "network")


def test_prompt_version_without_families_is_the_plain_version():
    assert prompt_version_for(()) == PROMPT_VERSION


def test_prompt_version_follows_the_family_list_not_its_order():
    version = prompt_version_for(FAMILIES)
    assert version.startswith(f"{PROMPT_VERSION}:")
    assert version == prompt_version_for(tuple(reversed(FAMILIES)))
    assert version != prompt_version_for((*FAMILIES, "software development"))


def test_extractor_with_families_asks_for_a_role_family():
    captured: list[dict[str, Any]] = []
    extractor = extractor_for(recorded("api_ok.json"), captured, FAMILIES)
    assert extractor.prompt_version == prompt_version_for(FAMILIES)
    extractor.extract(AD)
    body = captured[0]
    assert body["output_config"]["format"]["schema"] == facts_schema(FAMILIES)
    content = body["messages"][0]["content"]
    assert content == user_message(AD, FAMILIES)
    assert "IT support / helpdesk" in content and "network" in content


def test_user_message_without_families_names_none():
    assert "Role families" not in user_message(AD)


def test_prompt_explains_role_family():
    assert "role_family" in SYSTEM_PROMPT
    assert "day to day" in SYSTEM_PROMPT


def test_params_are_what_extract_sends():
    captured: list[dict[str, Any]] = []
    extractor = extractor_for(recorded("api_ok.json"), captured)
    extractor.extract(AD)
    assert captured[0] == json.loads(json.dumps(extractor.params(AD)))


# ---- prompt caching: the system prompt is the same for every ad


def test_the_system_prompt_is_cached_for_an_hour():
    captured: list[dict[str, Any]] = []
    extractor_for(recorded("api_ok.json"), captured).extract(AD)
    [block] = captured[0]["system"]
    assert block["text"] == SYSTEM_PROMPT + ENGLISH_RULE
    # 1 h: a batch's requests run in any order over up to an hour (5 min would miss).
    assert block["cache_control"] == {"type": "ephemeral", "ttl": "1h"}
    # The ad itself is after the breakpoint: never written to the cache.
    assert "cache_control" not in json.dumps(captured[0]["messages"])


def test_cache_tokens_are_read_from_the_answer():
    answer = recorded("api_ok.json")
    answer["usage"] = {
        "input_tokens": 1100,
        "output_tokens": 350,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 700,
    }
    _, usage = extractor_for(answer).extract(AD)
    assert usage == Usage(1100, 350, cache_write_tokens=0, cache_read_tokens=700)


def test_an_answer_without_cache_fields_counts_zero():
    _, usage = extractor_for(recorded("api_ok.json")).extract(AD)
    assert (usage.cache_write_tokens, usage.cache_read_tokens) == (0, 0)


def test_without_english_nothing_is_asked_or_paid_for():
    on = ClaudeExtractor(anthropic.Anthropic(api_key="x"))
    off = ClaudeExtractor(anthropic.Anthropic(api_key="x"), english=False)
    asked, bare = (x.params(AdInput("Rendszergazda", "Munka.")) for x in (on, off))
    assert asked["system"][0]["text"] == SYSTEM_PROMPT + ENGLISH_RULE
    assert bare["system"][0]["text"] == SYSTEM_PROMPT
    assert "english" in asked["output_config"]["format"]["schema"]["required"]
    assert "EnglishWords" not in str(bare["output_config"])
    # The same facts either way: switching must not make the ads be read again.
    assert on.prompt_version == off.prompt_version
