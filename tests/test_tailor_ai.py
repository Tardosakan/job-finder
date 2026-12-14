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
        portfolio=[],
        stretches=[],
        why="I ran Linux servers for three years.",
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
    assert CV_TAILOR_VERSION == "cv-tailor-v15"
    assert "headline" in TAILOR_PROMPT
    assert "in the CV's language" in TAILOR_PROMPT


def test_prompt_shapes_the_summary():
    # The author, 2026-11-09: the summary listed everything, repeated the languages and
    # the licence, and never named the job applied for. 2026-11-11: "nothing concrete,
    # just rules": the AI copied every sample, so the shape is free and built per ad.
    from job_finder.cv.ai import TAILOR_PROMPT

    assert "under 35 words" in TAILOR_PROMPT
    # The labels stay ("free prose repeats the job section", the author, 2026-11-11);
    # the words after them are the AI's, for this ad.
    assert "Erősségeim:" in TAILOR_PROMPT and "Key strengths:" in TAILOR_PROMPT
    assert "Célom:" in TAILOR_PROMPT and "Goal:" in TAILOR_PROMPT
    assert "only when they name the same work" in TAILOR_PROMPT  # "rendelések"
    assert (
        "A role only when the master CV names it" in TAILOR_PROMPT
    )  # projektadminisztrátor
    assert "Not the ad's job title" in TAILOR_PROMPT
    assert "never a quality or a trait" in TAILOR_PROMPT  # proof, not claims
    # "műszaki hibák helyszíni elhárítása" from a CV that only says problem handling.
    assert "matches a task the master CV states" in TAILOR_PROMPT
    assert "even when the master CV uses nouns" in TAILOR_PROMPT  # verbs, always
    assert "driving licence" in TAILOR_PROMPT  # shown elsewhere, never in the summary


def test_prompt_shapes_the_skills():
    # Research, 2026-11-09: hard skills in the list, soft skills shown by the bullets;
    # Hungarian words, not loanwords ("Stakeholder-kommunikáció").
    from job_finder.cv.ai import TAILOR_PROMPT

    assert "Technical skills first" in TAILOR_PROMPT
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


def test_prompt_makes_the_goal_bigger():
    # The author, 2026-11-11: the goal named one job ("IT projektkoordinátori
    # munkában") and the ad's tools; "no one would say this, too specific"; "no one's
    # goal is to work an entry level job"; with a touch of the ad's industry.
    # 2026-11-19: "taken too seriously", it sounded weird for a niche ad: the field said
    # broadly; general growth plus helping and learning from the company; the role or
    # the company "could be in it if it sounds reasonable"; and fitted to each person's
    # level ("someone with 2 doctorates applying as a brain surgeon").
    # Later that day: the second half ("…and help users solve their issues", "…in an
    # international environment") was "still too specific for the job": dropped, the
    # goal is one clause, the field and the growth.
    from job_finder.cv.ai import TAILOR_PROMPT

    goal = TAILOR_PROMPT.split('"Célom:"')[1].split("Never in the summary")[0]
    assert "Name the field broadly" in goal
    assert "not the ad's narrow niche" in goal
    assert "Fit the ambition to the person's level" in goal
    assert "Only the field and the growth" in goal
    assert "may name the role or the company" not in goal
    assert "what they want to give" not in goal
    assert "nobody's goal is an" in goal
    assert "this ad's field" in goal
    # Gone: the bans the author called too strict.
    assert "not about the company" not in TAILOR_PROMPT
    assert "never a job title and never the job applied for" not in TAILOR_PROMPT
    assert "bigger than this job" not in TAILOR_PROMPT
    # The company's name stays out of the whole CV, the goal too.
    assert "except in the goal" not in TAILOR_PROMPT


def test_prompt_rules_do_not_pull_apart():
    # The rule check, 2026-11-11: the widened goal came back as a stretch; "eager to
    # learn" vs a growth goal; first person verbs vs the summary's shape.
    from job_finder.cv.ai import TAILOR_PROMPT

    assert "never list it in stretches" in TAILOR_PROMPT
    assert "Wanting to grow is a wish, not such a trait" in TAILOR_PROMPT
    assert "szereztem tapasztalatot" not in TAILOR_PROMPT
    assert "felé tartó" not in TAILOR_PROMPT  # no fill-in shapes to copy


def test_prompt_picks_portfolio_without_writing_links():
    # 2026-11-11: the AI picks portfolio items by index; code copies the links.
    from job_finder.cv.ai import TAILOR_PROMPT

    assert "Portfolio: pick" in TAILOR_PROMPT
    assert "never write a link" in TAILOR_PROMPT


def test_prompt_does_not_take_the_direction_from_the_old_goal():
    # The author, 2026-11-11: the master goal names one career ("IT projektkoordinátori
    # karrier") and "pályakezdő", and the AI kept pulling toward it; rewriting it by
    # hand "defeats the point". The direction comes from the experience and the ad.
    from job_finder.cv.ai import TAILOR_PROMPT

    assert "not from the master CV's goal" in TAILOR_PROMPT
    assert "never take a job title, a career plan or an area of interest" in (
        TAILOR_PROMPT
    )
    assert "Take it from the master CV's goal" not in TAILOR_PROMPT
    # Not only in the goal line: anywhere in the summary.
    never = TAILOR_PROMPT.split("Never in the summary")[1].split("Skills:")[0]
    assert "pályakezdő" in never


def test_prompt_skips_a_portfolio_item_it_cannot_judge():
    # The author, 2026-11-11: a link with no description, leave it out unless it fits.
    from job_finder.cv.ai import TAILOR_PROMPT

    assert "An item with no description" in TAILOR_PROMPT


def test_prompt_wants_correct_language_over_new_wording():
    # The author, 2026-11-11: "you don't have to change it in every CV", only fit the
    # ad; forcing new wording per ad gave broken phrases ("feladatokat vinni").
    from job_finder.cv.ai import TAILOR_PROMPT

    assert "must not fit another ad" not in TAILOR_PROMPT
    assert "must not share a line" not in TAILOR_PROMPT
    assert "a good wording may come back" in TAILOR_PROMPT
    assert "every verb fits its object" in TAILOR_PROMPT


def test_prompt_does_not_steer_the_goal_to_responsibility():
    # The author, 2026-11-11, on "egyre nagyobb felelősséget vállalni": not liked.
    from job_finder.cv.ai import TAILOR_PROMPT

    assert "more responsibility" not in TAILOR_PROMPT
    assert "not a stock phrase" in TAILOR_PROMPT


def test_prompt_asks_for_the_apply_emails_why():
    # docs/plan-one-tap-apply.md: the email's middle comes with the CV, at no extra
    # call; code writes the greeting and the closing.
    from job_finder.cv.ai import TAILOR_PROMPT

    assert "why:" in TAILOR_PROMPT
    assert "what the master CV states" in TAILOR_PROMPT
    assert "why" in TAILOR_SCHEMA["required"]
