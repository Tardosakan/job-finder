"""Nothing the app itself says stays English in the Hungarian app: score reasons,
languages and levels, a run's problems, the CV's levels, errors and places."""

from dataclasses import replace

import pytest
from factories import ai_facts, sample_cv, sample_tailored
from test_display import TODAY, feed_job

from job_finder import health
from job_finder.extract.facts import LanguageReq
from job_finder.health import Problem
from job_finder.rank.form import (
    FilterForm,
    cv_preferences,
    form_preferences,
    job_preferences,
)
from job_finder.rank.prefs import Preference
from job_finder.web.app import RUN_PROBLEMS, run_problem
from job_finder.web.cv import bad_value_text, level_text
from job_finder.web.display import REASONS, detail_info, row_info
from job_finder.web.strings import use_language
from job_finder.web.tailored import place_text, problem_text


@pytest.fixture(autouse=True)
def hungarian():
    use_language("hu")
    yield
    use_language("en")


FORM = FilterForm(
    settlements=("Debrecen",),
    languages=("hungarian",),
    job_types=("IT",),
    max_years=3,
    hide_titles=("vezető",),
    hide_students=True,
)


def _every_rule() -> list[Preference]:
    rules = [*cv_preferences(sample_cv()), *job_preferences(("system-administrator",))]
    for level in ("entry", "junior", "entry_junior", "medior", "senior"):
        rules += form_preferences(replace(FORM, level=level))
    return rules


def test_every_rule_the_app_makes_has_a_text():
    assert {p.label for p in _every_rule()} <= REASONS.keys()


def test_reasons_and_languages_are_hungarian(db):
    german = LanguageReq(language="german", level="intermediate", required=True)
    job = feed_job(
        db,
        ai_facts(languages=[german]),
        form_preferences(FORM),
        title="Rendszergazda",
    )
    reasons = [r.text for r in detail_info(job).reasons]
    assert "más nyelvet vár el: német" in reasons
    assert dict(detail_info(job).requirements)["Nyelvek"] == "Német (középfok, elvárás)"
    assert "Német" in [tag.text for tag in row_info(job, None, []).tags]


def test_old_ad_says_its_age_in_hungarian(db):
    job = feed_job(db, ai_facts(), form_preferences(FilterForm()))
    old = replace(job.view, page_posted_on=TODAY.replace(year=TODAY.year - 3))
    from job_finder.rank.ranker import rank

    job = job._replace(view=old, ranking=rank(old, form_preferences(FilterForm())))
    (text,) = [r.text for r in detail_info(job).reasons if "régi" in r.text]
    assert text == f"régi hirdetés: 3 éve, feladva: {old.page_posted_on}"


def test_a_rule_from_a_file_keeps_its_own_label(db):
    (rule, *_) = form_preferences(FilterForm())
    job = feed_job(
        db, ai_facts(salary_min_huf=500_000), [replace(rule, label="saját: szabály")]
    )
    assert [r.text for r in detail_info(job).reasons] == ["saját: szabály"]


def test_years_and_beginners_are_both_said(db):
    both = ai_facts(min_years_experience=2, entry_level_ok=True)
    experience = detail_info(feed_job(db, both)).requirements[0][1]
    assert experience == "Legalább 2 év, pályakezdők is jöhetnek"


def test_run_problems_are_hungarian_and_old_ones_stay():
    (problem,) = health.evaluate([], {}, planned=0)
    stored = {"message": problem.message, "key": problem.key, "values": problem.values}
    assert run_problem(stored).startswith("Nincs mentett keresés")
    assert run_problem({"level": "failed", "message": "old words"}) == "old words"


def test_every_problem_key_has_its_text():
    # Each key health, pipeline and cli write is one the web knows.
    import re
    from pathlib import Path

    source = Path(health.__file__).parent
    code = "".join(
        (source / f).read_text() for f in ("health.py", "pipeline.py", "cli.py")
    )
    written = set(re.findall(r'\bkey="(\w+)"', code))
    assert written == RUN_PROBLEMS.keys()
    assert Problem("failed", "x") == Problem("failed", "x", key="refused")


def test_cv_levels_errors_and_places():
    assert level_text("advanced") == "Haladó"
    assert level_text(None) == ""
    error = Exception("experience[0].start: Value error, a date is YYYY or YYYY-MM")
    assert bad_value_text(error).endswith("a dátum ÉÉÉÉ vagy ÉÉÉÉ-HH alakú")
    cv = sample_tailored()
    title = cv.experience[0].title
    where = f"Szakmai tapasztalat, {title}, 2. sor"
    assert place_text(cv, "experience[0].bullets[1]") == where
    assert where in problem_text("cv.problem.voice: experience[0].bullets[1]", cv)
    assert place_text(cv, "experience[99].bullets") == "Szakmai tapasztalat"
    assert problem_text("cv.problem.too_long: 3 pages", cv).endswith("3 oldal")
    assert problem_text("cv.problem.banned: team player", cv).endswith("team player")
