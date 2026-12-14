import json
import subprocess
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest
from factories import sample_contact, sample_cv, sample_tailor_answer

from job_finder.cv.ai import CvInvalid, CvReader, SubscriptionTailor, Tailor
from job_finder.cv.model import IMPORT_SCHEMA, ImportAnswer, MasterCV
from job_finder.cv.style import load_style, section_set_for
from job_finder.extract.ai import ExtractorUnavailable, Usage


def _message(text: str, *, stop_reason: str = "end_turn") -> dict[str, Any]:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 1000, "output_tokens": 200},
    }


def reader_for(
    answers: list[dict[str, Any] | int],
    captured: list[dict[str, Any]],
    *,
    message: str = "x",
) -> CvReader:
    """Each request gets the next answer: a response body, or an error status."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append(json.loads(request.content))
        answer = answers[len(captured) - 1]
        if isinstance(answer, int):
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
    return CvReader(client, model="claude-opus-5-5")


def _import_answer(unsure: list[str]) -> str:
    answer = ImportAnswer(
        language="hu", contact=sample_contact(), cv=sample_cv(), unsure=unsure
    )
    return answer.model_dump_json()


def _english(cv: MasterCV | None = None) -> MasterCV:
    cv = cv or sample_cv()
    return cv.model_copy(update={"goal": "I want to be a system administrator."})


def test_read_cv_parses_and_filters_unsure():
    captured: list[dict[str, Any]] = []
    reader = reader_for(
        [_message(_import_answer(["experience[1].end", "experience[7].end"]))], captured
    )
    answer, usage = reader.read_cv("CV text")
    assert answer.cv == sample_cv()
    assert answer.contact == sample_contact()
    assert answer.unsure == ["experience[1].end"]
    assert usage == Usage(1000, 200)
    assert "CV text" in json.dumps(captured[0], ensure_ascii=False)


def test_read_cv_sends_strict_schema_and_fallbacks():
    captured: list[dict[str, Any]] = []
    reader_for([_message(_import_answer([]))], captured).read_cv("CV text")
    body = captured[0]
    assert body["model"] == "claude-opus-5-5"
    assert body["output_config"]["format"] == {
        "type": "json_schema",
        "schema": IMPORT_SCHEMA,
    }
    assert body["output_config"]["effort"] == "medium"
    assert body["fallbacks"] == "default"


def test_refusal_is_invalid():
    captured: list[dict[str, Any]] = []
    reader = reader_for([_message("", stop_reason="refusal")], captured)
    with pytest.raises(CvInvalid) as caught:
        reader.read_cv("CV text")
    assert caught.value.usage == Usage(1000, 200)


def test_api_error_is_unavailable():
    captured: list[dict[str, Any]] = []
    with pytest.raises(ExtractorUnavailable):
        reader_for([529], captured).read_cv("CV text")


def test_credit_error_is_marked():
    captured: list[dict[str, Any]] = []
    credit = "Your credit balance is too low to access the Anthropic API."
    with pytest.raises(ExtractorUnavailable) as exc:
        reader_for([400], captured, message=credit).read_cv("CV text")
    assert exc.value.credit
    assert exc.value.reason == f"HTTP 400: {credit}"


def test_translate_ok():
    captured: list[dict[str, Any]] = []
    reader = reader_for([_message(_english().model_dump_json())], captured)
    out, usage = reader.translate_cv(sample_cv(), to="en")
    assert out.goal == "I want to be a system administrator."
    assert usage == Usage(1000, 200)
    assert len(captured) == 1


def test_translate_retries_once_then_fails():
    cv = sample_cv()
    extra = _english(cv.model_copy(update={"experience": cv.experience * 2}))
    captured: list[dict[str, Any]] = []
    reader = reader_for([_message(extra.model_dump_json())] * 2, captured)
    with pytest.raises(CvInvalid) as caught:
        reader.translate_cv(cv, to="en")
    assert len(captured) == 2
    assert "experience: 4 items, was 2" in json.dumps(captured[1])
    assert caught.value.usage == Usage(2000, 400)


def test_translate_retry_can_succeed():
    cv = sample_cv()
    extra = _english(cv.model_copy(update={"experience": cv.experience * 2}))
    captured: list[dict[str, Any]] = []
    reader = reader_for(
        [_message(extra.model_dump_json()), _message(_english().model_dump_json())],
        captured,
    )
    out, usage = reader.translate_cv(cv, to="en")
    assert len(out.experience) == 2
    assert usage == Usage(2000, 400)


def test_translate_never_sees_contact():
    captured: list[dict[str, Any]] = []
    reader_for([_message(_english().model_dump_json())], captured).translate_cv(
        sample_cv(), to="en"
    )
    sent = json.dumps(captured, ensure_ascii=False)
    for secret in ("Teszt Elek", "teszt@example.com", "+36 1 234 5678"):
        assert secret not in sent


def test_translate_texts_ok():
    captured: list[dict[str, Any]] = []
    answer = json.dumps({"texts": [["Sysadmin"], ["Servers", "Backups"]]})
    reader = reader_for([_message(answer)], captured)
    out, usage = reader.translate_texts(
        [["Rendszergazda"], ["Szerverek", "Mentések"]], to="en"
    )
    assert out == [["Sysadmin"], ["Servers", "Backups"]]
    assert usage == Usage(1000, 200)
    assert "Rendszergazda" in json.dumps(captured, ensure_ascii=False)


def test_translate_texts_other_shape_is_invalid():
    captured: list[dict[str, Any]] = []
    answer = json.dumps({"texts": [["Sysadmin"], ["Servers"]]})
    reader = reader_for([_message(answer)], captured)
    with pytest.raises(CvInvalid):
        reader.translate_texts([["Rendszergazda"], ["Szerverek", "Mentések"]], to="en")


def test_import_prompt_puts_licence_in_contact():
    from job_finder.cv.ai import CV_IMPORT_VERSION, IMPORT_PROMPT

    assert "birth date as YYYY-MM-DD" in IMPORT_PROMPT
    assert "driving licence categories" in IMPORT_PROMPT
    assert "A driving licence is never a qualification." in IMPORT_PROMPT
    qualification = IMPORT_SCHEMA["$defs"]["Qualification"]["properties"]["name"]
    assert "not a driving licence" in qualification["description"]
    assert CV_IMPORT_VERSION == "cv-import-v4"


def test_import_prompt_puts_a_schools_lone_year_in_end():
    # Final review, 2026-11-11: ongoing() reads a start with no end as "still
    # attends", so a lone year (most often the year finished) must land in end, and
    # be marked unsure for the review to show.
    from job_finder.cv.ai import IMPORT_PROMPT

    assert "A school with one year only" in IMPORT_PROMPT
    assert "education[0].end" in IMPORT_PROMPT


def test_prompts_know_the_portfolio():
    # 2026-11-11: profile links stay in contact, work to show goes in portfolio; a
    # translation never touches a URL.
    from job_finder.cv.ai import (
        CV_IMPORT_VERSION,
        CV_MIRROR_VERSION,
        CV_TRANSLATE_VERSION,
        IMPORT_PROMPT,
        MIRROR_PROMPT,
        TRANSLATE_PROMPT,
    )

    assert "portfolio" in IMPORT_PROMPT
    assert "Never invent a link" in IMPORT_PROMPT
    assert "Keep every URL exactly" in TRANSLATE_PROMPT
    assert "Keep every URL exactly" in MIRROR_PROMPT
    assert (CV_IMPORT_VERSION, CV_TRANSLATE_VERSION, CV_MIRROR_VERSION) == (
        "cv-import-v4",
        "cv-translate-v4",
        "cv-mirror-v3",
    )


def test_translation_names_a_title_as_cvs_do():
    # The author, 2026-11-11: "Műszaki technikus" became "Technical Technician".
    from job_finder.cv.ai import MIRROR_PROMPT, TAILOR_PROMPT, TRANSLATE_PROMPT

    for prompt in (TRANSLATE_PROMPT, MIRROR_PROMPT):
        assert "not word for word" in prompt
        assert "Technical Technician" in prompt  # named as the wrong form
    assert "the same root twice" in TAILOR_PROMPT


def test_suggest_filters_parses_and_sends_the_cv_without_contact():
    captured: list[dict[str, Any]] = []
    answer = json.dumps({"job_types": ["rendszergazda"], "languages": ["english"]})
    reader = reader_for([_message(answer)], captured)
    suggestion, usage = reader.suggest_filters(sample_cv())
    assert (suggestion.job_types, suggestion.languages) == (
        ["rendszergazda"],
        ["english"],
    )
    assert usage == Usage(1000, 200)
    sent = json.dumps(captured, ensure_ascii=False)
    assert "Helpdesk munkatárs" in sent and "teszt@example.com" not in sent


@pytest.mark.parametrize(
    "answer",
    ["not json", '{"job_types": ["a"]}', '{"job_types": [1], "languages": []}'],
)
def test_suggest_filters_unusable_answer_is_invalid(answer):
    reader = reader_for([_message(answer)], [])
    with pytest.raises(CvInvalid):
        reader.suggest_filters(sample_cv())


def test_filters_prompt_is_field_neutral():
    from job_finder.cv.ai import FILTERS_PROMPT

    text = FILTERS_PROMPT.lower()
    for word in ("developer", "software", "engineer", "helpdesk"):
        assert word not in text


# --- Tailored CVs through Claude Code on the subscription ---


class FakeRun:
    """Stands in for subprocess.run: records the call, gives back one result."""

    def __init__(self, stdout: str = "", returncode: int = 0, *, error=None) -> None:
        self.stdout, self.returncode, self.error = stdout, returncode, error
        self.calls: list[dict[str, Any]] = []

    def __call__(self, command, **kwargs):
        self.calls.append({"command": command, **kwargs})
        if self.error is not None:
            raise self.error
        return subprocess.CompletedProcess(command, self.returncode, self.stdout, "")


class FakeApiTailor(Tailor):
    def __init__(self) -> None:
        self.model = "claude-sonnet-5-5"
        self.calls = 0

    def tailor_cv(self, master, ad_text, **kwargs):
        self.calls += 1
        return sample_tailor_answer(), Usage(1000, 200)


def _claude_json(answer: Any, **extra: Any) -> str:
    return json.dumps({"is_error": False, "structured_output": answer, **extra})


def _tailor_with(run: FakeRun) -> tuple[SubscriptionTailor, FakeApiTailor]:
    api = FakeApiTailor()
    return SubscriptionTailor(api, run=run, config_dir=Path("/srv/cc")), api


def _ask_tailor(tailor: SubscriptionTailor):
    return tailor.tailor_cv(
        sample_cv(), "Job ad", language="en", sections=section_set_for(STYLE, "", "")
    )


STYLE = load_style(Path("/nonexistent/cv-style.toml"))


def test_subscription_answer_costs_nothing(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    answer = json.loads(sample_tailor_answer().model_dump_json())
    run = FakeRun(_claude_json(answer))
    tailor, api = _tailor_with(run)

    result, usage = _ask_tailor(tailor)

    assert result == sample_tailor_answer()
    assert usage == Usage(0, 0)
    assert api.calls == 0
    call = run.calls[0]
    # Without the API key Claude Code uses the claude.ai login, not the API.
    assert "ANTHROPIC_API_KEY" not in call["env"]
    assert call["env"]["CLAUDE_CONFIG_DIR"] == "/srv/cc"
    assert call["command"][:4] == ["claude", "-p", "--model", "claude-sonnet-5-5"]
    assert "Job ad" in call["input"]


@pytest.mark.parametrize(
    "run",
    [
        FakeRun(error=FileNotFoundError("claude")),
        FakeRun(error=subprocess.TimeoutExpired("claude", 900)),
        FakeRun("not json", returncode=1),
        FakeRun(_claude_json(None, is_error=True, result="usage limit reached"), 1),
        FakeRun(json.dumps({"is_error": False, "result": "text, no structure"})),
    ],
    ids=["missing", "timeout", "crash", "limit", "no-structure"],
)
def test_subscription_trouble_falls_back_to_the_api(run):
    tailor, api = _tailor_with(run)

    result, usage = _ask_tailor(tailor)

    assert api.calls == 1
    assert usage == Usage(1000, 200)  # the API's cost is logged as usual
    assert result == sample_tailor_answer()


def test_subscription_answer_of_the_wrong_shape_is_invalid():
    tailor, api = _tailor_with(FakeRun(_claude_json({"wrong": 1})))

    with pytest.raises(CvInvalid):
        _ask_tailor(tailor)
    assert api.calls == 0  # the worker retries it, as an API answer
