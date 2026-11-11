from datetime import date

from factories import sample_contact, sample_cv

from job_finder.cv.checks import (
    Flag,
    changed_words,
    contact_in_body,
    cv_flags,
    date_flags,
    doubled_word,
    translation_problems,
)
from job_finder.cv.model import Job, Project, Qualification, School, Skill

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
        Project(
            name="A", description=None, tools=[], start="2020", end="2021", url=None
        ),
        Project(
            name="B", description=None, tools=[], start="2022", end="2021", url=None
        ),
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
    assert changed_words(sample_cv(), renamed) == ["skills[1].name"]
    assert changed_words(sample_cv(), _translated()) == []


def test_cefr_language_level_must_stay():
    out = _translated()
    languages = [
        out.languages[0].model_copy(update={"language": "English", "level": "C1"})
    ]
    problems = translation_problems(
        sample_cv(), out.model_copy(update={"languages": languages})
    )
    assert problems == ["languages[0].level: 'C1', was 'B2'"]


def test_worded_language_level_is_marked():
    cv = sample_cv()
    cv = cv.model_copy(
        update={"languages": [cv.languages[0].model_copy(update={"level": "középfok"})]}
    )
    out = cv.model_copy(
        update={"languages": [cv.languages[0].model_copy(update={"level": "fluent"})]}
    )
    assert translation_problems(cv, out) == []
    assert changed_words(cv, out) == ["languages[0].level"]


def test_qualification_issuer_must_stay():
    cv = sample_cv().model_copy(
        update={
            "qualifications": [Qualification(name="CCNA", issuer="Cisco", year="2024")]
        }
    )
    out = cv.model_copy(
        update={
            "qualifications": [Qualification(name="CCNA", issuer="Oracle", year="2024")]
        }
    )
    assert translation_problems(cv, out) == [
        "qualifications[0].issuer: 'Oracle', was 'Cisco'"
    ]


def test_contact_in_body_found():
    cv = sample_cv()
    jobs = [cv.experience[0].model_copy(update={"tasks": ["Hívj: +36 (1) 234-5678"]})]
    cv = cv.model_copy(
        update={
            "goal": "TESZT ELEK, rendszergazda",
            "experience": [*jobs, cv.experience[1]],
        }
    )
    assert contact_in_body(cv, sample_contact()) == ["goal", "experience[0].tasks"]
    assert contact_in_body(sample_cv(), sample_contact()) == []


def test_cv_flags_with_contact():
    cv = sample_cv().model_copy(update={"goal": "teszt@example.com"})
    flags = cv_flags(cv, today=TODAY, contact=sample_contact())
    assert Flag("goal", "cv.flag.contact_in_body") in flags


def test_translation_must_keep_urls():
    # A link is a fact: a translation that changes it is a problem, like a date.
    out = sample_cv().model_copy(deep=True)
    out.portfolio[0].url = "https://other.example"
    out.projects[0].url = "other.example/x"
    was = sample_cv()
    assert translation_problems(was, out) == [
        f"projects[0].url: 'other.example/x', was {was.projects[0].url!r}",
        f"portfolio[0].url: 'https://other.example', was {was.portfolio[0].url!r}",
    ]


def test_translation_may_reword_portfolio_name():
    out = sample_cv().model_copy(deep=True)
    out.portfolio[0].name = "Personal website"
    out.portfolio[0].description = "Notes on the home lab"
    assert translation_problems(sample_cv(), out) == []


def test_repo_under_profile_link_is_not_contact():
    # Final review, 2026-11-11: contact github.com/szabo, portfolio
    # github.com/szabo/helpdesk-bot was "contact in body" and blocked every tailoring.
    contact = sample_contact().model_copy(update={"links": ["github.com/szabo"]})
    cv = sample_cv().model_copy(deep=True)
    cv.portfolio[0].url = "https://github.com/szabo/helpdesk-bot"
    cv.projects[0].url = "github.com/szabo/honeypot"
    assert contact_in_body(cv, contact) == []


def test_same_link_in_contact_and_portfolio_is_flagged():
    # The same link written with another scheme would print twice.
    contact = sample_contact().model_copy(
        update={"links": ["https://behance.net/szabo"]}
    )
    cv = sample_cv().model_copy(deep=True)
    cv.portfolio[0].url = "www.behance.net/szabo/"
    assert contact_in_body(cv, contact) == ["portfolio[0].url"]


def test_doubled_word_finds_a_root_said_twice():
    # The author, 2026-11-11: "Műszaki technikus" became "Technical Technician".
    assert doubled_word("Technical Technician") == "Technical Technician"
    assert doubled_word("Senior informatikai informatikus") == (
        "informatikai informatikus"
    )
    assert doubled_word("Management Manager, Budapest") == "Management Manager"


def test_doubled_word_leaves_good_wording_alone():
    # Compounds share a head and are fine; so are short words and words far apart.
    assert doubled_word("Field Service Technician") is None
    assert doubled_word("Ügyfélszolgálati és ügyfélkapcsolati munkatárs") is None
    assert doubled_word("ügyfélkapcsolati ügyfélszolgálat") is None
    assert doubled_word("Data Database Administrator") is None
    assert doubled_word("Technical support for technicians") is None
    assert doubled_word("") is None


def test_translation_marks_a_doubled_title():
    out = _translated()
    jobs = [out.experience[0].model_copy(update={"title": "Technical Technician"})]
    jobs += out.experience[1:]
    doubled = out.model_copy(update={"experience": jobs})
    assert "experience[0].title" in changed_words(sample_cv(), doubled)
