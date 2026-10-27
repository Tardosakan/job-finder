from datetime import date

from factories import sample_cv

from job_finder.cv.checks import (
    Flag,
    cv_flags,
    date_flags,
    renamed_skills,
    translation_problems,
)
from job_finder.cv.model import Job, Project, School, Skill

TODAY = date(2026, 10, 27)


def _job(start, end, *, current=False) -> Job:
    return Job(
        title="T",
        employer="E",
        place=None,
        start=start,
        end=end,
        current=current,
        tasks=["x"],
        achievements=[],
    )


def test_end_before_start():
    flags = date_flags("experience", [_job("2021-05", "2020")], today=TODAY)
    assert flags == [Flag("experience[0].end", "cv.flag.end_before_start")]


def test_year_and_month_same_year_ok():
    assert date_flags("experience", [_job("2021-05", "2021")], today=TODAY) == []
    assert date_flags("experience", [_job("2021", "2021-02")], today=TODAY) == []


def test_future_start():
    flags = date_flags("experience", [_job("2027", None, current=True)], today=TODAY)
    assert flags == [Flag("experience[0].start", "cv.flag.future")]


def test_future_end():
    assert date_flags("experience", [_job("2020", "2026-11")], today=TODAY) == [
        Flag("experience[0].end", "cv.flag.future")
    ]
    assert date_flags("experience", [_job("2020", "2026-10")], today=TODAY) == []
    assert date_flags("experience", [_job("2020", "2026")], today=TODAY) == []


def test_current_with_end():
    flags = date_flags("experience", [_job("2020", "2022", current=True)], today=TODAY)
    assert flags == [Flag("experience[0].end", "cv.flag.current_with_end")]


def test_missing_dates_no_flag():
    assert date_flags("experience", [_job(None, None)], today=TODAY) == []


def test_paths_name_the_section_and_index():
    projects = [
        Project(name="A", description=None, tools=[], start="2020", end="2021"),
        Project(name="B", description=None, tools=[], start="2022", end="2021"),
    ]
    schools = [School(school="S", degree=None, field=None, start="2019", end="2018")]
    assert date_flags("projects", projects, today=TODAY) == [
        Flag("projects[1].end", "cv.flag.end_before_start")
    ]
    assert date_flags("education", schools, today=TODAY) == [
        Flag("education[0].end", "cv.flag.end_before_start")
    ]


def test_cv_flags_empty_sections():
    cv = sample_cv().model_copy(
        update={"experience": [], "education": [], "skills": [], "languages": []}
    )
    assert set(cv_flags(cv, today=TODAY)) == {
        Flag("experience", "cv.flag.no_history"),
        Flag("skills", "cv.flag.empty"),
        Flag("languages", "cv.flag.empty"),
    }
    assert cv_flags(sample_cv(), today=TODAY) == []


def test_job_without_end_or_current():
    job = _job("2020", None).model_copy(update={"tasks": []})
    cv = sample_cv().model_copy(update={"experience": [job]})
    assert set(cv_flags(cv, today=TODAY)) == {
        Flag("experience[0].tasks", "cv.flag.empty"),
        Flag("experience[0].end", "cv.flag.no_end"),
    }


def _translated():
    cv = sample_cv()
    jobs = [j.model_copy(update={"title": j.title + " (en)"}) for j in cv.experience]
    return cv.model_copy(
        update={"experience": jobs, "goal": "I want to be a sysadmin."}
    )


def test_same_structure_ok():
    assert translation_problems(sample_cv(), _translated()) == []


def test_extra_job_found():
    out = _translated()
    out = out.model_copy(update={"experience": [*out.experience, out.experience[0]]})
    assert translation_problems(sample_cv(), out) == ["experience: 3 items, was 2"]


def test_changed_date_found():
    out = _translated()
    jobs = list(out.experience)
    jobs[1] = jobs[1].model_copy(update={"start": "2021"})
    problems = translation_problems(
        sample_cv(), out.model_copy(update={"experience": jobs})
    )
    assert problems == ["experience[1].start: '2021', was '2022'"]


def test_raised_level_found():
    out = _translated()
    skills = [Skill(name="Linux", level="expert"), out.skills[1]]
    problems = translation_problems(
        sample_cv(), out.model_copy(update={"skills": skills})
    )
    assert problems == ["skills[0].level: 'expert', was 'intermediate'"]


def test_renamed_skill_is_not_a_problem_but_marked():
    # Soft skills are words to translate ("pontosság" → "accuracy"); the English
    # draft highlights each renamed skill, so the author confirms it.
    out = _translated()
    skills = [out.skills[0], Skill(name="SIEM tools", level=None)]
    renamed = out.model_copy(update={"skills": skills})
    assert translation_problems(sample_cv(), renamed) == []
    assert renamed_skills(sample_cv(), renamed) == ["skills[1].name"]
    assert renamed_skills(sample_cv(), _translated()) == []
