from pathlib import Path
from typing import Literal

from factories import (
    sample_contact,
    sample_cv,
    sample_master_for_tailoring,
    sample_tailor_answer,
)

from job_finder.cv.style import load_style
from job_finder.cv.tailor_checks import (
    Mark,
    ad_names,
    blocking,
    new_claims,
    rule_problems,
    tailor_marks,
    vocabulary,
)
from job_finder.cv.tailored import (
    JobPick,
    ProjectPick,
    SkillPick,
    Stretch,
    TailorAnswer,
    TailoredCV,
    build_tailored,
)

STYLE = load_style(Path("/nonexistent/cv-style.toml"))


def _answer(**update) -> TailorAnswer:
    return sample_tailor_answer().model_copy(update=update)


def _built(answer: TailorAnswer | None = None) -> TailoredCV:
    cv, problems = build_tailored(
        answer or sample_tailor_answer(), sample_master_for_tailoring()
    )
    assert problems == []
    return cv


# --- build_tailored -------------------------------------------------------------------


def test_build_copies_facts():
    cv, problems = build_tailored(sample_tailor_answer(), sample_cv())
    assert problems == []
    job = next(j for j in cv.experience if j.source == 1)
    assert (job.title, job.employer, job.place) == ("Gyakornok", "Minta Zrt.", None)
    assert (job.start, job.end, job.current) == ("2022", "2023-02", False)
    assert job.bullets == ["Hálózati hibákat kerestem", "Leltárt rendeztem"]
    project = cv.projects[0]
    assert (project.name, project.tools, project.start) == (
        "Honeypot",
        ["Docker"],
        "2024",
    )
    assert cv.education == sample_cv().education
    assert cv.languages == sample_cv().languages
    assert cv.summary == sample_tailor_answer().summary


def test_build_sorts_newest_first():
    master = sample_cv()
    school = master.education[0]
    older = school.model_copy(update={"school": "Régi Iskola", "end": "2018"})
    master = master.model_copy(update={"education": [older, school]})
    cv, _ = build_tailored(_answer(education=[0, 1]), master)
    # The answer lists the internship first; the current job goes first.
    assert [j.source for j in cv.experience] == [0, 1]
    assert [s.school for s in cv.education] == ["Teszt Egyetem", "Régi Iskola"]


def test_build_puts_an_ongoing_school_first():
    # A school with a start and no end is one the person attends now (render.py prints
    # "– jelenleg"), so it goes before a finished one; it went last (a made-up CV,
    # 2026-11-11: "2015 – 2017" above "2023 – jelenleg").
    master = sample_cv()
    school = master.education[0]
    finished = school.model_copy(
        update={"school": "Régi Iskola", "start": "2015", "end": "2017"}
    )
    ongoing = school.model_copy(
        update={"school": "Új Egyetem", "start": "2023", "end": None}
    )
    master = master.model_copy(update={"education": [finished, ongoing]})
    cv, _ = build_tailored(_answer(education=[0, 1]), master)
    assert [s.school for s in cv.education] == ["Új Egyetem", "Régi Iskola"]


def test_build_copies_portfolio_by_index():
    cv, problems = build_tailored(_answer(portfolio=[0]), sample_cv())
    assert problems == []
    assert cv.portfolio == [sample_cv().portfolio[0]]


def test_build_portfolio_may_be_empty():
    assert build_tailored(_answer(portfolio=[]), sample_cv())[0].portfolio == []


def test_build_reports_bad_portfolio_index():
    _, problems = build_tailored(_answer(portfolio=[7]), sample_cv())
    assert problems == ["portfolio: no item 7"]


def test_build_copies_project_url():
    cv, _ = build_tailored(sample_tailor_answer(), sample_cv())
    assert cv.projects[0].url == sample_cv().projects[cv.projects[0].source].url


def test_old_saved_tailored_cv_loads():
    # Tailored CVs saved before the portfolio existed (2026-11-11).
    raw = _built().model_dump()
    del raw["portfolio"]
    for project in raw["projects"]:
        del project["url"]
    cv = TailoredCV.model_validate(raw)
    assert cv.portfolio == [] and all(p.url is None for p in cv.projects)


def test_build_drops_bad_and_double_index():
    answer = _answer(
        experience=[
            JobPick(source=0, bullets=["a"]),
            JobPick(source=7, bullets=["b"]),
            JobPick(source=0, bullets=["c"]),
        ],
        projects=[ProjectPick(source=3, description="x")],
        skills=[SkillPick(name="Linux", sources=[0, 9])],
        languages=[0, 0],
    )
    cv, problems = build_tailored(answer, sample_cv())
    assert [j.bullets for j in cv.experience] == [["a"]]
    assert cv.projects == []
    assert cv.skills[0].sources == [0]
    assert len(cv.languages) == 1
    assert problems == [
        "experience: no item 7",
        "experience: item 0 twice",
        "projects: no item 3",
        "skills: no item 9",
        "languages: item 0 twice",
    ]


def test_skill_level_from_master():
    answer = _answer(skills=[SkillPick(name="Linux, Splunk basics", sources=[2, 0])])
    cv, _ = build_tailored(answer, sample_master_for_tailoring())
    assert cv.skills[0].level == "basic"  # Splunk basics (basic), not Linux's


def test_bullets_lose_their_full_stop():
    # One style in every CV: no full stop at the end of a bullet; an abbreviation
    # ("stb.", "Kft.") keeps its own.
    bullets = [
        "Kezeltem a panaszokat.",
        "Gépeket telepítettem",
        "Szervert, hálózatot stb.",
    ]
    answer = _answer(experience=[JobPick(source=0, bullets=bullets)])
    cv, _ = build_tailored(answer, sample_master_for_tailoring())
    assert cv.experience[0].bullets == [
        "Kezeltem a panaszokat",
        "Gépeket telepítettem",
        "Szervert, hálózatot stb.",
    ]


def test_every_summary_line_ends_with_a_full_stop():
    # The author, 2026-11-11: line 1 had none, "Célom" had one, "the sentence just
    # ends without ending". Each line gets one; "!" and "?" stay; blank lines go.
    summary = "Helyszíni technikus\n\nErősségeim: telepítés, javítás.\nCélom: fejlődni!"
    cv, _ = build_tailored(_answer(summary=summary), sample_master_for_tailoring())
    assert cv.summary == (
        "Helyszíni technikus.\nErősségeim: telepítés, javítás.\nCélom: fejlődni!"
    )


def test_merged_skill_never_gets_a_higher_level():
    # "Python" (basic) merged with "C++" (advanced) once showed "advanced".
    from job_finder.cv.model import Skill

    master = sample_master_for_tailoring().model_copy(
        update={
            "skills": [
                Skill(name="Python", level="basic"),
                Skill(name="C++", level="advanced"),
                Skill(name="Splunk", level=None),
            ]
        }
    )
    picks = [
        SkillPick(name="Python, C++", sources=[0, 1]),
        SkillPick(name="C++, Splunk", sources=[1, 2]),
    ]
    cv, _ = build_tailored(_answer(skills=picks), master)
    # The lowest level; no level when one source has none.
    assert [s.level for s in cv.skills] == ["basic", None]


def test_build_moves_stretch_paths_with_the_sort():
    stretch = Stretch(path="experience[1].bullets[0]", before="Gépek kezelése")
    gone = Stretch(path="experience[2].bullets[0]", before="x")
    answer = _answer(stretches=[stretch, gone])
    cv, _ = build_tailored(answer, sample_cv())
    # Pick 1 (the current job) is drawn first after sorting.
    assert cv.stretches == [
        Stretch(path="experience[0].bullets[0]", before="Gépek kezelése")
    ]


# --- new_claims -----------------------------------------------------------------------


def _known():
    return vocabulary(sample_master_for_tailoring())


def test_vocabulary_folds_and_takes_numbers():
    known = _known()
    assert {"linux", "példa", "kft", "20", "2023", "03", "splunk", "basics"} <= known


def test_known_words_pass():
    assert new_claims("Managed Linux servers at Példa Kft.", _known()) == []


def test_new_tool_found():
    assert new_claims("Built dashboards in Grafana", _known()) == ["Grafana"]


def test_new_number_found():
    assert new_claims("Cut costs by 40%", _known()) == ["40"]


def test_known_number_passes():
    assert new_claims("Moved 20 servers", _known()) == []


def test_sentence_start_ignored():
    assert new_claims("Improved logging. Wrote scripts.", _known()) == []
    assert (
        new_claims("- Improved logging\n• Wrote scripts! Fixed bugs?", _known()) == []
    )


def test_colon_does_not_end_a_sentence():
    assert new_claims("Tools: Grafana", _known()) == ["Grafana"]


def test_known_abbreviation_does_not_end_a_sentence():
    text = "Riportok a Példa Kft. Grafana rendszerével"
    assert new_claims(text, _known()) == ["Grafana"]
    # A known word that ends a real sentence still does.
    assert new_claims("Moved 20 servers. Wrote scripts.", _known()) == []


def test_unknown_first_word_not_in_ad_passes():
    # The accepted limit: a capitalised first word is not a name by its letters.
    assert new_claims("Grafana dashboards for the team", _known()) == []


AD = (
    "We run Kubernetes clusters with Nginx in front. Experience with Grafana is a "
    "plus, and Linux is a must."
)


def test_ad_names():
    names = ad_names(AD)
    assert {"kubernetes", "nginx", "grafana", "linux"} <= names
    assert "we" not in names and "experience" not in names


def test_ad_name_found_at_any_position_and_case():
    names = ad_names(AD)
    known = _known()
    assert new_claims("Kubernetes fürtök üzemeltetése", known, ad_names=names) == [
        "Kubernetes"
    ]
    assert new_claims("Grafana dashboards for the team", known, ad_names=names) == [
        "Grafana"
    ]
    assert new_claims("Set up nginx proxies", known, ad_names=names) == ["nginx"]
    # Linux is in the ad but also in the master CV.
    assert new_claims("Linux servers", known, ad_names=names) == []


def test_tailor_marks_uses_ad_names():
    cv = _with(_built(), summary="Kubernetes fürtök üzemeltetése.")
    marks = tailor_marks(
        cv, sample_master_for_tailoring(), STYLE, ad_names=ad_names(AD)
    )
    assert marks == [Mark("summary", "red", "cv.mark.new_claim", "Kubernetes")]


def test_hungarian_suffix_on_known_name_passes():
    known = _known()
    text = "Dockerrel és Linuxon dolgoztam, a Splunkkal, Windowson és Linuxra is"
    assert new_claims(text, known | {"windows"}) == []
    assert new_claims("Dolgoztam Linuxware alatt", known) == ["Linuxware"]


def test_numbers_compared_whole():
    known = _known() | {"1", "5", "2"}
    assert new_claims("Saved 1.5 million", known) == ["1.5"]
    assert new_claims("Worked 2,000 hours", known) == ["2,000"]
    assert "2,000" in vocabulary(
        sample_master_for_tailoring().model_copy(update={"goal": "2,000 óra"})
    )


def test_camel_and_acronym():
    assert new_claims("Wrote PowerShell scripts for the SIEM", _known()) == [
        "PowerShell",
        "SIEM",
    ]
    assert new_claims("PowerShell scripts", _known()) == ["PowerShell"]


def test_symbols_kept():
    assert new_claims("Used C# and Node.js, then C#.", _known()) == ["C#", "Node.js"]


def test_lone_name_first_word_counts():
    assert new_claims("Grafana", _known(), lone=True) == ["Grafana"]
    assert new_claims("Linux", _known(), lone=True) == []


# --- tailor_marks ---------------------------------------------------------------------


def _with(cv: TailoredCV, **update) -> TailoredCV:
    return cv.model_copy(update=update)


def test_clean_cv_no_marks():
    assert tailor_marks(_built(), sample_master_for_tailoring(), STYLE) == []


def test_inline_edit_new_employer_is_red():
    cv = _built()
    jobs = list(cv.experience)
    jobs[1] = jobs[1].model_copy(
        update={"bullets": ["Hálózati hibákat kerestem az Acme Ltd. számára"]}
    )
    marks = tailor_marks(
        _with(cv, experience=jobs), sample_master_for_tailoring(), STYLE
    )
    assert marks == [
        Mark("experience[1].bullets", "red", "cv.mark.new_claim", "Acme, Ltd")
    ]


def test_new_claim_in_summary_and_description():
    cv = _built()
    projects = [cv.projects[0].model_copy(update={"description": "Saved 40% on it."})]
    cv = _with(cv, summary="Expert in Kubernetes.", projects=projects)
    marks = tailor_marks(cv, sample_master_for_tailoring(), STYLE)
    assert marks == [
        Mark("summary", "red", "cv.mark.new_claim", "Kubernetes"),
        Mark("projects[0].description", "red", "cv.mark.new_claim", "40"),
    ]


def test_the_goal_line_is_a_wish_not_a_claim():
    # The author, 2026-11-11: "Goal: to grow in DevOps" was a red new claim and the CV
    # could not be approved; the goal names where the person wants to go, not what
    # they have done. A name in the other lines still counts.
    cv = _with(
        _built(),
        summary="Expert in Kubernetes.\nGoal: to grow in DevOps and Terraform.",
    )
    marks = tailor_marks(cv, sample_master_for_tailoring(), STYLE)
    assert marks == [Mark("summary", "red", "cv.mark.new_claim", "Kubernetes")]
    hu = _with(_built(), summary="Célom: a DevOps területén fejlődni.")
    assert tailor_marks(hu, sample_master_for_tailoring(), STYLE) == []


def test_a_banned_phrase_in_the_goal_line_still_counts():
    # The goal skips only the new-claims check, not the rules.
    cv = _with(_built(), summary="Célom: egyre nagyobb felelősséget vállalni.")
    assert "cv.problem.banned: felelősséget vállal" in _problems(cv)


def test_a_doubled_word_is_yellow():
    # The author, 2026-11-11: "Technical technician and customer relations associate"
    # sounded weird; the check names it, in either language.
    cv = _with(_built(), summary="Technical technician with hands-on work.")
    marks = tailor_marks(cv, sample_master_for_tailoring(), STYLE)
    assert Mark("summary", "yellow", "cv.mark.doubled", "Technical technician") in marks


def test_skill_without_source_red():
    cv = _built()
    skill = cv.skills[0].model_copy(update={"sources": []})
    marks = tailor_marks(
        _with(cv, skills=[skill, cv.skills[1]]), sample_master_for_tailoring(), STYLE
    )
    assert marks == [Mark("skills[0]", "red", "cv.mark.no_source", "")]


def test_broader_name_yellow():
    # The spec's own 🟡 example: a skill with a source never gets a 🔴 new_claim;
    # its new words go into the broader_name detail, and confirming it unblocks.
    cv = _built()
    skill = cv.skills[1].model_copy(update={"name": "SIEM tools", "sources": [2]})
    marks = tailor_marks(
        _with(cv, skills=[cv.skills[0], skill]), sample_master_for_tailoring(), STYLE
    )
    assert marks == [
        Mark(
            "skills[1].name",
            "yellow",
            "cv.mark.broader_name",
            "new: SIEM; for: Splunk basics",
        )
    ]
    assert blocking(marks, set(), [])
    assert not blocking(marks, {"skills[1].name"}, [])


def test_skill_with_bad_source_only_stays_red():
    cv = _built()
    skill = cv.skills[1].model_copy(update={"name": "SIEM tools", "sources": [9]})
    marks = tailor_marks(
        _with(cv, skills=[cv.skills[0], skill]), sample_master_for_tailoring(), STYLE
    )
    assert Mark("skills[1]", "red", "cv.mark.no_source", "") in marks


def test_same_name_other_case_is_not_broader():
    cv = _built()
    skill = cv.skills[0].model_copy(update={"name": "LINUX"})
    marks = tailor_marks(
        _with(cv, skills=[skill, cv.skills[1]]), sample_master_for_tailoring(), STYLE
    )
    assert marks == []


def test_broader_name_of_known_words_only_yellow():
    cv = _built()
    skill = cv.skills[1].model_copy(update={"name": "Splunk", "sources": [2]})
    marks = tailor_marks(
        _with(cv, skills=[cv.skills[0], skill]), sample_master_for_tailoring(), STYLE
    )
    assert marks == [
        Mark("skills[1].name", "yellow", "cv.mark.broader_name", "Splunk basics")
    ]


def test_raised_level_yellow():
    cv = _built()
    jobs = list(cv.experience)
    jobs[0] = jobs[0].model_copy(
        update={"bullets": ["Led the migration of 20 servers"]}
    )
    marks = tailor_marks(
        _with(cv, experience=jobs), sample_master_for_tailoring(), STYLE
    )
    assert marks == [
        Mark("experience[0].bullets", "yellow", "cv.mark.raised_level", "led")
    ]


def test_lead_word_in_master_job_is_not_raised():
    master = sample_master_for_tailoring()
    first = master.experience[0].model_copy(
        update={"achievements": ["Managed the migration of 20 servers"]}
    )
    master = master.model_copy(update={"experience": [first, *master.experience[1:]]})
    cv = _built()
    jobs = list(cv.experience)
    jobs[0] = jobs[0].model_copy(update={"bullets": ["Managing 20 servers"]})
    assert tailor_marks(_with(cv, experience=jobs), master, STYLE) == []


def test_declared_stretch_yellow():
    cv = _with(
        _built(),
        stretches=[
            Stretch(path="experience[0].bullets[1]", before="Gépek kezelése"),
            Stretch(path="experience[5].bullets[0]", before="gone"),
        ],
    )
    marks = tailor_marks(cv, sample_master_for_tailoring(), STYLE)
    assert marks == [
        Mark("experience[0].bullets[1]", "yellow", "cv.mark.stretch", "Gépek kezelése")
    ]


# --- rule_problems --------------------------------------------------------------------


def _problems(cv: TailoredCV, language: Literal["hu", "en"] = "hu") -> list[str]:
    return rule_problems(cv, language=language, style=STYLE, contact=sample_contact())


def test_clean_cv_no_problems():
    assert _problems(_built()) == []


def test_banned_phrase():
    cv = _with(_built(), summary="Megbízható és Team Player rendszergazda jelölt.")
    assert _problems(cv) == ["cv.problem.banned: team player"]


def test_wrong_language_text():
    cv = _built()
    jobs = list(cv.experience)
    jobs[1] = jobs[1].model_copy(
        update={
            "bullets": ["Supported the users of the office", "Installed new laptops"]
        }
    )
    assert _problems(_with(cv, experience=jobs)) == [
        "cv.problem.language: experience[1].bullets"
    ]


def test_hungarian_bullets_need_a_first_person_verb():
    # The author, 2026-11-09: verbs ("eszkaláltam"), not nouns ("eszkalálása"), and
    # the same in every CV; the AI copied the master CV's noun style.
    cv = _built()
    jobs = list(cv.experience)
    jobs[0] = jobs[0].model_copy(
        update={"bullets": ["Ügyfélpanaszok eszkalálása", "Kezeltem a panaszokat"]}
    )
    assert _problems(_with(cv, experience=jobs)) == [
        "cv.problem.voice: experience[0].bullets[0]"
    ]
    # English bullets have no such ending: not checked.
    jobs[0] = jobs[0].model_copy(update={"bullets": ["Supported users"]})
    assert "voice" not in " ".join(_problems(_with(cv, experience=jobs), "en"))


def test_garbled_word_found():
    # A preview, 2026-11-09: the AI wrote "eszkal—tam" for "eszkaláltam" (the font
    # draws "á" fine): a dash inside a Hungarian word is never meant.
    cv = _built()
    jobs = list(cv.experience)
    jobs[0] = jobs[0].model_copy(update={"bullets": ["Panaszokat eszkal—tam"]})
    assert _problems(_with(cv, experience=jobs)) == [
        "cv.problem.garbled: experience[0].bullets"
    ]
    # A spaced dash between words is fine.
    ok = _with(cv, summary="Technikus – ügyfélkapcsolati háttérrel, IT felé tartó.")
    assert "garbled" not in " ".join(_problems(ok))


def test_english_text_with_hungarian_name_is_english():
    # "Példa" alone would make this short text 3 % Hungarian-only letters; names are
    # left out of the language check.
    cv = _with(_built(), summary="Helpdesk worker at Példa Kft. since 2023.")
    assert _problems(cv, language="en") == []


def test_short_text_language_not_checked():
    cv = _built()
    skills = [cv.skills[0].model_copy(update={"name": "Felhasználókat támogattam"})]
    cv = _with(
        cv, skills=skills, summary="Helpdesk worker who wants to administer servers."
    )
    jobs = [
        j.model_copy(update={"bullets": ["Supported users"]}) for j in cv.experience
    ]
    projects = [cv.projects[0].model_copy(update={"description": "A honeypot."})]
    assert _problems(_with(cv, experience=jobs, projects=projects), language="en") == []


def test_contact_found():
    cv = _with(_built(), summary="Írjon nekem: teszt@example.com, köszönöm szépen.")
    assert _problems(cv) == ["cv.problem.contact"]


def test_contact_phone_found():
    cv = _with(_built(), summary="Hívjon a +36 1 234 5678 számon, köszönöm szépen.")
    assert _problems(cv) == ["cv.problem.contact"]


def test_empty_summary():
    assert _problems(_with(_built(), summary="  ")) == ["cv.problem.no_summary"]


# --- blocking -------------------------------------------------------------------------

YELLOW = Mark("skills[1].name", "yellow", "cv.mark.broader_name", "Splunk")
RED = Mark("summary", "red", "cv.mark.new_claim", "Grafana")


def test_unconfirmed_yellow_blocks():
    assert blocking([YELLOW], set(), [])


def test_confirmed_yellow_ok():
    assert not blocking([YELLOW], {"skills[1].name"}, [])


def test_red_and_problems_block():
    assert blocking([RED], {"summary"}, [])
    assert blocking([], set(), ["cv.problem.no_summary"])
    assert not blocking([], set(), [])


def test_hyphenated_suffix_checked_by_parts():
    known = _known()
    assert new_claims("A Példa Kft.-nél és az Acme-nél", known) == ["Acme-nél"]
    assert new_claims("Linux-szerverek a 20-at", known) == []


def test_symbol_name_at_sentence_start():
    assert new_claims("C# scripts. C++ tools", _known()) == ["C#", "C++"]


def test_build_keeps_the_why_on_one_line():
    answer = sample_tailor_answer().model_copy(
        update={"why": "  Három évig\n támogattam   felhasználókat. "}
    )
    cv, _ = build_tailored(answer, sample_cv())
    assert cv.why == "Három évig támogattam felhasználókat."
