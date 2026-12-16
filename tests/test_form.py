"""The filter form and its cleaning (docs/plan-filters-form.md)."""

import json
from datetime import date

import pytest
from factories import ai_facts, sample_contact, sample_cv

from job_finder.cv.model import Job, School, Skill
from job_finder.geo import counties
from job_finder.rank.form import (
    FilterForm,
    FilterSuggestion,
    clean_form,
    cv_education,
    cv_level,
    cv_preferences,
    draft_form,
    form_from_json,
    form_from_preferences,
    form_preferences,
    form_to_json,
    form_with,
    language_label,
    language_name,
)
from job_finder.rank.prefs import (
    CARD_FIELDS,
    AdAge,
    Area,
    FieldCheck,
    Keywords,
    Languages,
    Preference,
    PreferenceError,
    RoleFamilies,
    RoleFamilyOther,
    parse_preferences,
)
from job_finder.rank.ranker import job_view, rank


def _clean(**over):
    args = {
        "places": [], "remote_ok": False, "job_types": [], "level": None,
        "max_years": None, "languages": [], "hide_titles": [],
    }  # fmt: skip
    return clean_form(**{**args, **over})


def test_places_split_into_settlements_and_counties():
    form = _clean(places=["debrecen", "Hajdú-Bihar megye"])
    assert form.settlements == ("Debrecen",)
    assert form.counties == ("Hajdú-Bihar",)


def test_unknown_place_is_named_in_the_error():
    with pytest.raises(PreferenceError, match="Debrecenn"):
        _clean(places=["Debrecenn"])


def test_job_types_tidied_and_may_be_empty():
    assert _clean(job_types=[]).job_types == ()
    form = _clean(job_types=["  Field  tech ", "field tech", ""])
    assert form.job_types == ("Field tech",)
    with pytest.raises(PreferenceError):
        _clean(job_types=["x" * 61])
    with pytest.raises(PreferenceError):
        _clean(job_types=[f"t{i}" for i in range(13)])


def test_max_years_only_with_entry_or_junior():
    assert _clean(level="medior", max_years=3).max_years is None
    assert _clean(level="junior", max_years=3).max_years == 3
    assert _clean(level="entry", max_years=None).max_years is None
    for bad in (0, 31):
        with pytest.raises(PreferenceError):
            _clean(level="junior", max_years=bad)


def test_bad_level():
    with pytest.raises(PreferenceError):
        _clean(level="guru")


def test_languages_by_english_or_hungarian_name():
    form = _clean(languages=["angol", "English", "magyar"])
    assert form.languages == ("english", "hungarian")
    with pytest.raises(PreferenceError, match="klingon"):
        _clean(languages=["klingon"])


def test_language_name():
    assert language_name(" Német ") == "german"
    assert language_name("ukrán") == "ukrainian"
    assert language_name("klingon") is None


def test_hide_titles_tidied_and_limited():
    form = _clean(hide_titles=["  sales ", "SALES", "", "night  shift"])
    assert form.hide_titles == ("sales", "night shift")
    with pytest.raises(PreferenceError):
        _clean(hide_titles=[f"w{i}" for i in range(31)])
    with pytest.raises(PreferenceError):
        _clean(hide_titles=["x" * 61])


def test_json_round_trip():
    form = FilterForm(
        settlements=("Debrecen",), counties=("Pest",), remote_ok=True,
        job_types=("a",), level="junior", max_years=2,
        languages=("english",), hide_titles=("x",),
    )  # fmt: skip
    assert form_from_json(form_to_json(form)) == form
    assert form_from_json(form_to_json(FilterForm())) == FilterForm()


def test_counties():
    assert {"Pest", "Budapest"} <= counties()


# --- the form as preferences -------------------------------------------------


def _rows(form):
    return {p.label: p for p in form_preferences(form)}


def _check_valid(prefs):
    """The invariants parse_preferences enforces, on built rows."""
    labels = [p.label for p in prefs]
    assert len(labels) == len(set(labels))
    for p in prefs:
        assert p.label.strip() and p.weight >= 0
        if p.on_card:
            assert p.action == "hide"
            assert isinstance(p.match, Keywords)
            assert set(p.match.fields) <= CARD_FIELDS
        if isinstance(p.match, AdAge):
            assert p.action != "boost" and not p.negate
    assert sum(isinstance(p.match, RoleFamilies) for p in prefs) <= 1
    if any(isinstance(p.match, RoleFamilyOther) for p in prefs):
        assert any(isinstance(p.match, RoleFamilies) for p in prefs)


def _of(prefs, match_type):
    return [p for p in prefs if isinstance(p.match, match_type)]


def test_empty_form_gives_only_the_two_fixed_rules():
    prefs = form_preferences(FilterForm())
    assert [(p.action, p.weight) for p in prefs] == [("boost", 1), ("push_down", 3)]
    assert prefs[0].match == FieldCheck("salary_shown", "==", True)
    assert prefs[1].match == AdAge((30, 90, 365))


def test_places_make_one_negated_area_hide():
    form = FilterForm(settlements=("Szeged",), counties=("Pest",), remote_ok=True)
    (area,) = _of(form_preferences(form), Area)
    assert area.action == "hide" and area.negate and area.group == "location"
    assert area.match == Area(("Szeged",), ("Pest",), include_remote=True)
    (area,) = _of(form_preferences(FilterForm(counties=("Pest",))), Area)
    assert area.match == Area((), ("Pest",), include_remote=False)
    assert not _of(form_preferences(FilterForm(remote_ok=True)), Area)


def test_job_types_boost_and_other_push_down():
    prefs = form_preferences(FilterForm(job_types=("Field tech", "Helpdesk")))
    (mine,) = _of(prefs, RoleFamilies)
    assert mine.match == RoleFamilies(("Field tech", "Helpdesk"))
    assert (mine.action, mine.weight) == ("boost", 3)
    (other,) = _of(prefs, RoleFamilyOther)
    assert (other.action, other.weight) == ("push_down", 8)
    _check_valid(prefs)


def _level_rows(level):
    prefs = form_preferences(FilterForm(level=level))
    return [(p.match, p.action, p.weight) for p in prefs[:-2]]  # minus fixed


def test_each_level_gives_its_rows():
    entry_ok = FieldCheck("entry_level_ok", "==", True)
    junior = Keywords(("junior",), ("title",))
    senior = Keywords(("senior", "szenior", "lead"), ("title",))
    medior = Keywords(("medior", "mid-level", "mid level"), ("title",))
    # Entry or Junior push titles that ask for more to the bottom (2026-12-14).
    above = [(senior, "push_down", 8), (medior, "push_down", 8)]
    assert _level_rows("entry") == [
        (entry_ok, "boost", 6),
        (junior, "boost", 2),
        *above,
    ]
    assert _level_rows("junior") == [
        (junior, "boost", 6),
        (entry_ok, "boost", 2),
        *above,
    ]
    assert _level_rows("entry_junior") == [
        (entry_ok, "boost", 6),
        (junior, "boost", 6),
        *above,
    ]
    assert _level_rows("medior") == [
        (Keywords(("medior", "mid-level", "mid level"), ("title",)), "boost", 6)
    ]
    assert _level_rows("senior") == [
        (Keywords(("senior", "szenior", "lead"), ("title",)), "boost", 6)
    ]
    assert _level_rows(None) == []


def test_max_years_hides_at_that_many_years():
    for level in ("entry", "junior", "entry_junior"):
        prefs = form_preferences(FilterForm(level=level, max_years=3))
        (years,) = [
            p for p in prefs if p.match == FieldCheck("min_years_experience", ">=", 3)
        ]
        assert years.action == "hide" and not years.on_card
    # a stale max_years under medior makes no rule
    stale = FilterForm(level="medior", max_years=3)
    assert not [
        p for p in form_preferences(stale) if isinstance(p.match, FieldCheck)
        and p.match.field == "min_years_experience"
    ]  # fmt: skip


def test_languages_make_a_required_hide_and_a_mentioned_push_down():
    prefs = form_preferences(FilterForm(languages=("english", "hungarian")))
    hide, mention = _of(prefs, Languages)
    assert hide.action == "hide" and hide.match == Languages(("english", "hungarian"))
    assert mention.action == "push_down" and mention.weight == 1
    assert mention.match == Languages(("english", "hungarian"), required_only=False)
    assert not _of(form_preferences(FilterForm()), Languages)


def test_hide_words_are_one_card_hide():
    (rule,) = [
        p
        for p in form_preferences(FilterForm(hide_titles=("sales", "night shift")))
        if isinstance(p.match, Keywords)
    ]
    assert rule.match == Keywords(("sales", "night shift"), ("title", "categories"))
    assert rule.action == "hide" and rule.on_card


def test_generated_rows_are_valid_and_labels_unique():
    form = FilterForm(
        settlements=("Szeged",), counties=("Pest",), remote_ok=True,
        job_types=("a", "b"), level="entry", max_years=3,
        languages=("english",), hide_titles=("sales",),
    )  # fmt: skip
    prefs = form_preferences(form) + cv_preferences(sample_cv())
    _check_valid(prefs)
    for level in (None, "entry", "junior", "medior", "senior"):
        _check_valid(form_preferences(FilterForm(level=level, job_types=("a",))))


def test_cv_skills_make_a_per_term_boost():
    cv = sample_cv()
    (rule,) = [p for p in cv_preferences(cv) if isinstance(p.match, Keywords)]
    assert rule.match == Keywords(
        ("Linux", "Splunk"),
        ("title", "description", "skills_required", "skills_preferred", "tags",
         "key_tasks", "qualifications_required", "qualifications_preferred"),
        per_term=True,
    )  # fmt: skip
    assert (rule.action, rule.weight, rule.group) == ("boost", 1, "skill")
    assert not [p for p in cv_preferences(cv.model_copy(update={"skills": []}))
                if isinstance(p.match, Keywords)]  # fmt: skip


def _school(name="X", degree=None, field=None):
    return School(school=name, degree=degree, field=field, start=None, end=None)


def _edu_cv(*schools):
    return sample_cv().model_copy(update={"education": list(schools)})


def _edu_rules(cv):
    return [p for p in cv_preferences(cv) if isinstance(p.match, FieldCheck)]


def test_cv_education_words():
    assert cv_education(_edu_cv(_school("Teszt Egyetem", "BSc"))) == "degree"
    assert cv_education(_edu_cv(_school("Főiskola"))) == "degree"
    assert cv_education(_edu_cv(_school("X", "MSc"))) == "degree"
    assert cv_education(_edu_cv(_school("Y", "OKJ technikus"))) == "vocational"
    assert cv_education(_edu_cv(_school("Z", "szakképesítés"))) == "vocational"
    assert cv_education(_edu_cv(_school("Gimnázium", "érettségi"))) == "secondary"
    assert cv_education(_edu_cv(_school("Gimnázium"), _school("Y", "MSc"))) == "degree"
    assert cv_education(_edu_cv()) == "unknown"
    assert cv_education(_edu_cv(_school("Valami"))) == "unknown"


def test_cv_education_rules():
    assert not _edu_rules(_edu_cv(_school("Teszt Egyetem", "BSc")))
    assert not _edu_rules(_edu_cv())
    (rule,) = _edu_rules(_edu_cv(_school("Gimnázium", "érettségi")))
    assert rule.action == "push_down" and rule.weight == 2
    assert rule.match == FieldCheck(
        "education_required", "in", ("vocational", "degree")
    )
    (rule,) = _edu_rules(_edu_cv(_school("Y", "OKJ")))
    assert rule.match == FieldCheck("education_required", "==", "degree")
    assert rule.weight == 2


def test_cv_preferences_valid_and_labels_apart_from_the_form():
    cv = sample_cv().model_copy(update={"skills": [Skill(name="Linux", level=None)]})
    _check_valid(form_preferences(FilterForm(level="entry")) + cv_preferences(cv))


_AUTHOR_RULES = """
[[preference]]
label = "senior title"
group = "experience"
action = "hide"
on_card = true
keywords = ["senior", "szenior", "lead", "vezető", "manager"]
in = ["title"]

[[preference]]
label = "student job title"
group = "job_type"
action = "hide"
on_card = true
keywords = ["diákmunka", "gyakornok*"]
in = ["title"]

[[preference]]
label = "student job"
group = "job_type"
action = "hide"
field = "student_job"
op = "=="
value = true

[[preference]]
label = "3+ years required"
group = "experience"
action = "hide"
field = "min_years_experience"
op = ">="
value = 3

[[preference]]
label = "outside my area"
group = "location"
action = "hide"
negate = true
area_settlements = ["Szeged"]
area_counties = ["Csongrád-Csanád"]
include_remote = true

[[preference]]
label = "other language required"
group = "language"
action = "hide"
languages_allowed = ["hungarian", "english"]

[[preference]]
label = "my skills"
group = "skill"
action = "boost"
weight = 1
per_term = true
keywords = ["linux", "python"]
in = ["title", "description"]

[[preference]]
label = "entry level"
group = "experience"
action = "boost"
weight = 6
field = "entry_level_ok"
op = "=="
value = true

[[preference]]
label = "junior title"
group = "experience"
action = "boost"
weight = 2
keywords = ["junior"]
in = ["title"]

[[preference]]
label = "salary shown"
group = "salary"
action = "boost"
weight = 1
field = "salary_shown"
op = "=="
value = true

[[preference]]
label = "my job type"
group = "job_type"
action = "boost"
weight = 3
role_families = ["IT support", "network"]

[[preference]]
label = "other job type"
group = "job_type"
action = "push_down"
weight = 8
role_family_other = true

[[preference]]
label = "degree required"
group = "experience"
action = "push_down"
weight = 1
field = "education_required"
op = "=="
value = "degree"

[[preference]]
label = "vocational qualification required"
group = "experience"
action = "push_down"
weight = 2
field = "education_required"
op = "=="
value = "vocational"

[[preference]]
label = "other language mentioned"
group = "language"
action = "push_down"
weight = 1
languages_allowed = ["hungarian", "english"]
required_only = false

[[preference]]
label = "developer role"
group = "job_type"
action = "push_down"
weight = 3
keywords = ["fejlesztő", "developer"]
in = ["title"]

[[preference]]
label = "old ad"
group = "other"
action = "push_down"
weight = 3
older_than_days = [30, 90, 365]
"""


def test_form_from_the_authors_rules():
    form, notes = form_from_preferences(parse_preferences(_parse_toml()))
    assert form == FilterForm(
        settlements=("Szeged",), counties=("Csongrád-Csanád",), remote_ok=True,
        job_types=("IT support", "network"), level="entry", max_years=3,
        languages=("hungarian", "english"),
        hide_titles=("senior", "szenior", "lead", "vezető", "manager",
                     "diákmunka", "gyakornok*"),
        hide_students=True, student_words=(),
    )  # fmt: skip
    text = "\n".join(notes)
    for label in (
        "my skills", "degree required",
        "vocational qualification required", "developer role",
    ):  # fmt: skip
        assert f"{label}" in text
    assert len(notes) == 4


def test_form_from_preferences_tidies_hide_terms_so_the_form_can_be_saved():
    rule = Preference(
        "hide words", "other", Keywords(("  sales   rep ", "x" * 61, "Sales Rep", " "),
                                        ("title",)), "hide", 1,
    )  # fmt: skip
    form, notes = form_from_preferences([rule])
    assert form.hide_titles == ("sales rep",)
    assert len(notes) == 1 and "x" * 61 in notes[0]
    # What comes out can be cleaned by the form's own rules without an error.
    assert _clean(hide_titles=list(form.hide_titles)).hide_titles == form.hide_titles


def _parse_toml():
    import tomllib

    return tomllib.loads(_AUTHOR_RULES)


def _hidden_as_student(title="Data Analyst", company="X Kft.", facts=None) -> bool:
    prefs = form_preferences(FilterForm(hide_students=True))
    row = {
        "id": 1, "title": title, "company": company, "location": None,
        "categories": "[]", "requirements": "[]", "experience": None, "salary": None,
        "employment": "[]", "tags": "[]",
    }  # fmt: skip
    return rank(job_view(row, None, facts), prefs).hidden


def test_hide_students_is_off_by_default():
    assert FilterForm().hide_students is False
    assert len(form_preferences(FilterForm())) == 2  # only the fixed rules


def test_an_older_saved_form_has_the_student_switch_off():
    data = json.loads(form_to_json(FilterForm(remote_ok=True)))
    del data["hide_students"], data["student_words"]
    assert form_from_json(json.dumps(data)) == FilterForm(remote_ok=True)


def test_form_with_keeps_the_student_switch_and_words():
    form = form_with(
        FilterForm(hide_students=True, student_words=("stage",)), level="entry"
    )
    assert form.hide_students and form.student_words == ("stage",)


def test_student_words_are_the_persons_own():
    own = form_preferences(FilterForm(hide_students=True, student_words=("stage",)))
    (words,) = _of(own, Keywords)
    assert words.match == Keywords(("stage",), ("title", "company"))
    assert words.on_card
    # No words: only the AI's fact is left.
    none = form_preferences(FilterForm(hide_students=True, student_words=()))
    assert not _of(none, Keywords)
    assert FieldCheck("student_job", "==", True) in [p.match for p in none]
    # Words with the switch off hide nothing.
    assert not _of(form_preferences(FilterForm(student_words=("stage",))), Keywords)


def test_student_words_tidied_and_limited():
    assert _clean(student_words=[" intern ", "INTERN", ""]).student_words == ("intern",)
    assert _clean(student_words=[]).student_words == ()
    with pytest.raises(PreferenceError):
        _clean(student_words=[f"w{i}" for i in range(31)])


@pytest.mark.parametrize(
    ("title", "company"),
    [
        ("Data Analytics Intern", "X Kft."),
        ("Marketing Internship", "X Kft."),
        ("Gyakornoki program", "X Kft."),
        ("Pultos diákmunka", "X Kft."),
        ("Data Analyst", "Minta-Diák Szövetkezet"),
        ("Data Analyst", "Példa Iskolaszövetkezet"),
    ],
)
def test_hide_students_by_title_or_company_before_the_ad_is_read(title, company):
    assert _hidden_as_student(title, company)


def test_hide_students_by_the_ais_fact():
    assert _hidden_as_student(facts=ai_facts(student_job=True))
    assert not _hidden_as_student(facts=ai_facts(student_job=False))


@pytest.mark.parametrize(
    "title", ["Internal Auditor", "Junior rendszergazda", "International Sales Trainee"]
)
def test_hide_students_keeps_other_jobs(title):
    assert not _hidden_as_student(title)


def test_form_round_trips_through_preferences():
    form = FilterForm(
        settlements=("Szeged",), counties=("Pest",), remote_ok=False,
        job_types=("a", "b"), level="junior", max_years=2,
        languages=("english",), hide_titles=("sales", "night shift"),
        hide_students=True, student_words=("stage", "intern"),
    )  # fmt: skip
    back, notes = form_from_preferences(form_preferences(form))
    assert back == form and notes == []
    for level in (None, "entry", "entry_junior", "medior", "senior"):
        f = FilterForm(level=level)
        assert form_from_preferences(form_preferences(f)) == (f, [])
    both = FilterForm(level="entry_junior", max_years=3)
    assert form_from_preferences(form_preferences(both)) == (both, [])


def test_negated_rules_stay_out_of_the_form():
    prefs = [
        Preference("not these", "job_type", Keywords(("sales",), ("title",)),
                   "hide", 1, negate=True, on_card=True),
        Preference("no salary", "salary", FieldCheck("salary_shown", "==", True),
                   "boost", 1, negate=True),
    ]  # fmt: skip
    form, notes = form_from_preferences(prefs)
    assert form == FilterForm()
    assert len(notes) == 2 and "not these" in notes[0] and "no salary" in notes[1]


# --- the level from the work history ------------------------------------------

TODAY = date(2026, 11, 12)


def _job(start, end, current=False) -> Job:
    return Job(
        title="t", employer="e", place=None, start=start, end=end, current=current,
        tasks=[], achievements=[],
    )  # fmt: skip


def test_cv_level_no_jobs_is_entry():
    assert cv_level([], TODAY) == "entry"


@pytest.mark.parametrize(
    ("jobs", "level"),
    [
        ([("2024-01", "2024-09")], "entry"),  # 8 months
        ([("2022-01", "2024-01")], "junior"),  # 2 years
        ([("2020-01", "2022-01"), ("2022-06", "2024-06")], "medior"),  # 2 + 2 years
        ([("2015-01", "2022-01")], "senior"),  # 7 years
        ([("2022", "2024")], "junior"),  # year only: 24 months
        ([("2024-01", "2024-12"), ("2025-01", "2025-12")], "junior"),  # 12 + 12
        ([("2024-01", "2024-12")], "junior"),  # both months count: a full year
        ([("2024-01", "2024-11")], "entry"),  # 11 months
    ],
)
def test_cv_level_adds_up_the_jobs(jobs, level):
    assert cv_level([_job(s, e) for s, e in jobs], TODAY) == level


def test_cv_level_a_current_job_counts_to_today():
    # 2023-03 to 2026-11 is 44 months: medior (to a past end it would be junior).
    assert cv_level([_job("2023-03", None, current=True)], TODAY) == "medior"


def test_cv_level_a_job_without_start_adds_nothing():
    jobs = [_job(None, "2024-01"), _job(None, None, current=True)]
    assert cv_level(jobs, TODAY) == "entry"
    assert cv_level([*jobs, _job("2022-01", "2024-01")], TODAY) == "junior"


def test_cv_level_a_job_with_end_before_start_adds_nothing():
    assert cv_level([_job("2024-06", "2023-01")], TODAY) == "entry"


# --- the draft from the CV ----------------------------------------------------

STARTING_WORDS = ("senior", "szenior", "lead", "vezető", "manager")


def _cv_with(jobs, place: str | None = "Szeged"):
    cv = sample_cv().model_copy(update={"experience": jobs})
    return cv, sample_contact().model_copy(update={"place": place})


def test_draft_form_for_an_entry_cv():
    cv, contact = _cv_with([_job("2026-01", "2026-06")])
    suggestion = FilterSuggestion(["rendszergazda", " Helpdesk "], ["angol", "Magyar"])
    form = draft_form(cv, contact, suggestion, TODAY, "hu")
    assert form.settlements == ("Szeged",) and form.counties == ()
    assert form.remote_ok is True
    assert form.job_types == ()  # job types go to My searches (worker)
    assert (form.level, form.max_years) == ("entry", 3)
    assert form.languages == ("hungarian", "english")
    assert form.hide_titles == STARTING_WORDS


def test_draft_form_for_a_junior_cv_has_years_and_title_words():
    cv, contact = _cv_with([_job("2024-01", "2026-01")])
    form = draft_form(cv, contact, FilterSuggestion([], []), TODAY, "hu")
    assert (form.level, form.max_years) == ("junior", 3)
    assert form.hide_titles == STARTING_WORDS


@pytest.mark.parametrize(
    ("start", "level"), [("2022-01", "medior"), ("2010-01", "senior")]
)
def test_draft_form_for_medior_and_senior_has_no_years_or_title_words(start, level):
    cv, contact = _cv_with([_job(start, "2026-01")])
    form = draft_form(cv, contact, FilterSuggestion(["x"], []), TODAY, "hu")
    assert (form.level, form.max_years, form.hide_titles) == (level, None, ())


def test_draft_form_without_a_found_place_has_none():
    for place in (None, "Nowhereville"):
        cv, contact = _cv_with([], place=place)
        form = draft_form(cv, contact, FilterSuggestion([], []), TODAY, "hu")
        assert form.settlements == () and form.counties == ()
        assert form.remote_ok is True


def test_draft_form_drops_unknown_languages_and_leaves_job_types_out():
    cv, contact = _cv_with([])
    suggestion = FilterSuggestion(["", "a", "a"] + [f"t{i}" for i in range(20)],
                                  ["klingon", "német", "German"])  # fmt: skip
    form = draft_form(cv, contact, suggestion, TODAY, "en")
    assert form.languages == ("english", "german")
    assert form.job_types == ()


def test_draft_form_always_has_the_cvs_own_language():
    cv, contact = _cv_with([])
    only_english = FilterSuggestion([], ["angol"])
    hungarian = draft_form(cv, contact, only_english, TODAY, "hu")
    assert hungarian.languages == ("hungarian", "english")
    english = draft_form(cv, contact, FilterSuggestion([], ["Magyar"]), TODAY, "en")
    assert english.languages == ("english", "hungarian")
    nothing = draft_form(cv, contact, FilterSuggestion([], []), TODAY, "hu")
    assert nothing.languages == ("hungarian",)


# --- the CV rules never raise on CV data -------------------------------------

LONG_SKILL = (
    "Microsoft Office (Word, Excel, PowerPoint, Outlook) haladó szintű ismerete"
)


def test_cv_preferences_drops_a_skill_that_is_too_long_and_keeps_the_rest():
    assert len(LONG_SKILL) > 60
    skills = [Skill(name="Linux", level=None), Skill(name=LONG_SKILL, level=None), Skill(name=" ", level=None),
              Skill(name="Splunk", level=None)]  # fmt: skip
    cv = sample_cv().model_copy(update={"skills": skills})
    (rule,) = [p for p in cv_preferences(cv) if isinstance(p.match, Keywords)]
    assert isinstance(rule.match, Keywords)
    assert rule.match.terms == ("Linux", "Splunk")


def test_cv_preferences_with_only_unusable_skills_has_no_skill_rule():
    cv = sample_cv().model_copy(update={"skills": [Skill(name=LONG_SKILL, level=None)]})
    assert not [p for p in cv_preferences(cv) if isinstance(p.match, Keywords)]


def test_cv_education_survives_odd_text():
    odd = _school("́\x00" * 50, "ß" * 500, "�")
    assert cv_education(_edu_cv(odd)) == "unknown"


def test_language_label_follows_the_app_language():
    assert language_label("english", "en") == "English"
    assert language_label("english", "hu") == "angol"
    assert language_label("klingon", "hu") == "klingon"
