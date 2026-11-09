import json
from typing import Any

import pytest
from factories import sample_cv
from test_cv_ai import _import_answer, _message, reader_for

from job_finder.cv.ai import CvInvalid, Tailor
from job_finder.cv.style import SectionSet
from job_finder.cv.tailored import TAILOR_SCHEMA, TailorAnswer
from job_finder.extract.ai import Usage

SECTIONS = SectionSet("default", (), ("summary", "experience", "skills"), 2)


def _answer() -> TailorAnswer:
    return TailorAnswer(
        headline="System administrator",
        summary="A careful administrator.",
        experience=[],
        projects=[],
        skills=[],
        education=[],
        languages=[],
        qualifications=[],
        stretches=[],
    )


def tailor_for(
    answers: list[dict[str, Any] | int], captured: list[dict[str, Any]]
) -> Tailor:
    reader = reader_for(answers, captured)
    return Tailor(reader._client, model="claude-sonnet-5-5")


def _call(tailor: Tailor, **kw: Any) -> tuple[TailorAnswer, Usage]:
    return tailor.tailor_cv(
        sample_cv(), "We need an admin.", language="en", sections=SECTIONS, **kw
    )


def test_tailor_parses_answer():
    captured: list[dict[str, Any]] = []
    tailor = tailor_for([_message(_answer().model_dump_json())], captured)
    answer, usage = _call(tailor)
    assert answer == _answer()
    assert usage == Usage(1000, 200)
    text = captured[0]["messages"][0]["content"]
    assert text.startswith("Master CV (indexes are positions in each list):")
    assert "Job ad:\nWe need an admin." in text
    assert (
        "Write the CV in English, the headline too: translate the ad's title if it is"
        " in another language. Sections, in this order: summary, experience, skills"
        in text
    )
    assert "Your last version" not in text


def test_sends_schema_model_and_fallbacks():
    captured: list[dict[str, Any]] = []
    _call(tailor_for([_message(_answer().model_dump_json())], captured))
    body = captured[0]
    assert body["model"] == "claude-sonnet-5-5"
    assert body["output_config"]["format"] == {
        "type": "json_schema",
        "schema": TAILOR_SCHEMA,
    }
    assert body["fallbacks"] == "default"


def test_problems_and_banned_go_into_message():
    captured: list[dict[str, Any]] = []
    tailor = tailor_for([_message(_answer().model_dump_json())], captured)
    _call(tailor, problems=["skill X is new", "too long"], banned=["team player"])
    text = captured[0]["messages"][0]["content"]
    assert (
        "Your last version broke these rules; fix them:\n- skill X is new\n- too long"
        in text
    )
    assert "Don't use these phrases: team player" in text


def test_never_sees_contact():
    captured: list[dict[str, Any]] = []
    _call(tailor_for([_message(_answer().model_dump_json())], captured))
    sent = json.dumps(captured, ensure_ascii=False)
    for secret in ("Teszt Elek", "teszt@example.com", "+36 1 234 5678"):
        assert secret not in sent


def test_refusal_is_invalid():
    captured: list[dict[str, Any]] = []
    tailor = tailor_for([_message("", stop_reason="refusal")], captured)
    with pytest.raises(CvInvalid) as caught:
        _call(tailor)
    assert caught.value.usage == Usage(1000, 200)


def test_bad_json_is_invalid():
    captured: list[dict[str, Any]] = []
    with pytest.raises(CvInvalid):
        _call(tailor_for([_message('{"summary": 1}')], captured))


def test_read_cv_still_works():
    captured: list[dict[str, Any]] = []
    reader = reader_for([_message(_import_answer([]))], captured)
    assert reader.read_cv("CV text")[0].cv == sample_cv()


def test_prompt_asks_for_first_person():
    # The author, 2026-10-28: the summary said "…, aki helyszíni technikusként …" about
    # them while the bullets said "automatizáltam": one voice, the person's own.
    from job_finder.cv.ai import CV_TAILOR_VERSION, TAILOR_PROMPT

    assert "first person" in TAILOR_PROMPT
    assert "aki" in TAILOR_PROMPT  # the Hungarian example of what not to write
    assert CV_TAILOR_VERSION == "cv-tailor-v7"
    assert "headline" in TAILOR_PROMPT
    assert "in the CV's language" in TAILOR_PROMPT


def test_prompt_shapes_the_summary():
    # The author, 2026-11-09: the summary listed everything, repeated the languages and
    # the licence, and never named the job applied for.
    from job_finder.cv.ai import TAILOR_PROMPT

    assert "under 35 words" in TAILOR_PROMPT
    assert "Not the ad's job title" in TAILOR_PROMPT
    # The author chose the classic Hungarian profile shape (2026-11-09, "V2").
    assert "Erősségeim:" in TAILOR_PROMPT and "Key strengths:" in TAILOR_PROMPT
    # …with the person's own goal, the job a step toward it (2026-11-09: "it presents
    # me as if I only want to be a support worker").
    assert "Célom:" in TAILOR_PROMPT and "Goal:" in TAILOR_PROMPT
    assert "the master CV's goal" in TAILOR_PROMPT
    assert "concrete work, not traits" in TAILOR_PROMPT  # proof, not claims
    # "műszaki hibák helyszíni elhárítása" from a CV that only says problem handling.
    assert "a task the master CV states" in TAILOR_PROMPT
    assert "even when the master CV uses nouns" in TAILOR_PROMPT  # verbs, always
    assert "driving licence" in TAILOR_PROMPT  # shown elsewhere, never in the summary


def test_prompt_shapes_the_skills():
    # Research, 2026-11-09: hard skills in the list, soft skills shown by the bullets;
    # Hungarian words, not loanwords ("Stakeholder-kommunikáció").
    from job_finder.cv.ai import TAILOR_PROMPT

    assert "technical skills first" in TAILOR_PROMPT
    assert "only when a bullet shows it" in TAILOR_PROMPT
    assert "Stakeholder-kommunikáció" in TAILOR_PROMPT


def test_prompt_keeps_it_short_and_unrepeated():
    # The author, 2026-11-09: too many bullets, "as if I kept repeating myself"; a
    # shorter summary; no "( )".
    from job_finder.cv.ai import TAILOR_PROMPT

    assert "2 to 3 bullets" in TAILOR_PROMPT
    assert "under 35 words" in TAILOR_PROMPT
    assert "Say each thing once" in TAILOR_PROMPT
    assert "No brackets" in TAILOR_PROMPT
