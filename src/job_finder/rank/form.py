"""The filter form a person sets in the app, and its cleaning (docs/plan-filters-form.md).

Web-safe: imports only geo, prefs, extract.facts and cv.model (pydantic).
"""

import json
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import date
from typing import Literal, get_args

from job_finder.cv.model import Contact, Job, MasterCV
from job_finder.extract.facts import Education, normalise_county
from job_finder.geo import counties, find_town, fold, home_town
from job_finder.rank.prefs import (
    MAX_FAMILIES,
    MAX_FAMILY_LENGTH,
    AdAge,
    Area,
    FieldCheck,
    FoundNotMyJobs,
    Keywords,
    Languages,
    MyJobs,
    NotMyJobs,
    Preference,
    PreferenceError,
    RoleFamilies,
    RoleFamilyOther,
    tidy_words,
)

# "entry_junior": both picked (2026-12-14), each with the strong boost.
Level = Literal["entry", "junior", "entry_junior", "medior", "senior"]
# The levels that ask for the years limit and push senior titles down.
EARLY_LEVELS = ("entry", "junior", "entry_junior")
FilterState = Literal["empty", "filled", "confirmed"]

MAX_HIDE_TITLES = 30
MAX_HIDE_LENGTH = 60
MAX_PLACE_LENGTH = 80  # "Budapest XIII. kerület" and longer county names fit
MAX_LANGUAGE_LENGTH = 40
MAX_SKILL_LENGTH = 60
MIN_YEARS, MAX_YEARS = 1, 30

# English name -> its Hungarian name: the EU languages plus a few more.
_LANGUAGES: dict[str, str] = {
    "bulgarian": "bolgár", "croatian": "horvát", "czech": "cseh", "danish": "dán",
    "dutch": "holland", "english": "angol", "estonian": "észt", "finnish": "finn",
    "french": "francia", "german": "német", "greek": "görög", "hungarian": "magyar",
    "irish": "ír", "italian": "olasz", "latvian": "lett", "lithuanian": "litván",
    "maltese": "máltai", "polish": "lengyel", "portuguese": "portugál",
    "romanian": "román", "slovak": "szlovák", "slovenian": "szlovén",
    "spanish": "spanyol", "swedish": "svéd", "ukrainian": "ukrán", "russian": "orosz",
    "serbian": "szerb", "turkish": "török", "chinese": "kínai", "japanese": "japán",
    "arabic": "arab",
}  # fmt: skip
_LANGUAGE_BY_NAME: dict[str, str] = {
    fold(name): english
    for english, hungarian in _LANGUAGES.items()
    for name in (english, hungarian)
}


# The student switch's words until the person changes them: a job with one in its title
# or company is hidden before the AI has read the ad.
STUDENT_WORDS = (
    "diákmunk*", "gyakornok*", "intern", "internship*",
    "iskolaszövetkezet*", "diákszövetkezet*", "diák szövetkezet*",
)  # fmt: skip


@dataclass(frozen=True)
class FilterForm:
    settlements: tuple[str, ...] = ()
    counties: tuple[str, ...] = ()
    remote_ok: bool = False
    job_types: tuple[str, ...] = ()
    level: Level | None = None
    max_years: int | None = None  # only with entry/junior (EARLY_LEVELS)
    languages: tuple[str, ...] = ()  # English lowercase
    hide_titles: tuple[str, ...] = ()
    hide_students: bool = False  # student work and internships
    student_words: tuple[str, ...] = STUDENT_WORDS  # empty: only the AI's fact


def language_name(text: str) -> str | None:
    """ "angol" or "English" -> "english"; None for a language not in the table."""
    return _LANGUAGE_BY_NAME.get(fold(" ".join(text.split())))


def language_label(language: str, ui: str) -> str:
    """How a stored language (English lowercase, "english") is shown in the app's
    language `ui` ("en" or "hu"): "English" in English, "angol" in Hungarian. A
    language not in `_LANGUAGES` is shown as stored."""
    if language not in _LANGUAGES:
        return language
    if ui == "hu":
        return _LANGUAGES[language]
    return language.capitalize()


class FormError(PreferenceError):
    """A form entry the person can fix. `key` names its text in the web's catalogue
    (`filters.error.<key>`, filled with `values`), so the app shows it in the person's
    language; str() stays the English message the CLI prints."""

    def __init__(self, message: str, key: str, **values: object) -> None:
        super().__init__(message)
        self.key = key
        self.values = values


def _tidy(raw: Sequence[str], max_length: int, what: str) -> list[str]:
    """tidy_words(), its "too long" as a FormError."""
    for name in raw:
        word = " ".join(name.split())
        if len(word) > max_length:
            raise FormError(
                f"{what} is at most {max_length} characters: {word!r}",
                "too_long",
                length=max_length,
                word=word,
            )
    return tidy_words(raw, max_length, what)


def _county(name: str) -> str | None:
    key = fold(normalise_county(name))
    return next((c for c in counties() if fold(c) == key), None)


def _places(raw: Sequence[str]) -> tuple[list[str], list[str]]:
    settlements: list[str] = []
    county_list: list[str] = []
    for text in _tidy(raw, MAX_PLACE_LENGTH, "a place"):
        county = _county(text)
        # "Pest megye" is the county; a bare name that is a town is the town.
        is_county_word = text.casefold().endswith(("megye", "vármegye"))
        town = None if is_county_word else find_town(text)
        if town is not None:
            if town.name not in settlements:
                settlements.append(town.name)
        elif county is not None:
            if county not in county_list:
                county_list.append(county)
        else:
            raise FormError(f"unknown place: {text!r}", "place", word=text)
    return settlements, county_list


def form_places(form: FilterForm) -> list[str]:
    """The form's places as clean_form reads them back: towns by name, each county as
    "<name> megye" (a bare "Heves" would be read as the town)."""
    return [*form.settlements, *(f"{c} megye" for c in form.counties)]


def form_with(form: FilterForm, **changes) -> FilterForm:
    """The form with some fields changed, cleaned again by clean_form (a PreferenceError
    names the first bad entry). `changes` use FilterForm's field names."""
    return clean_form(
        places=form_places(form),
        remote_ok=changes.get("remote_ok", form.remote_ok),
        job_types=changes.get("job_types", form.job_types),
        level=changes.get("level", form.level),
        max_years=changes.get("max_years", form.max_years),
        languages=changes.get("languages", form.languages),
        hide_titles=changes.get("hide_titles", form.hide_titles),
        hide_students=changes.get("hide_students", form.hide_students),
        student_words=changes.get("student_words", form.student_words),
    )


def _title_words(raw: Sequence[str]) -> list[str]:
    words = _tidy(raw, MAX_HIDE_LENGTH, "a title word")
    if len(words) > MAX_HIDE_TITLES:
        raise FormError(
            f"at most {MAX_HIDE_TITLES} title words",
            "title_words",
            most=MAX_HIDE_TITLES,
        )
    return words


def clean_form(
    places: Sequence[str],
    remote_ok: bool,
    job_types: Sequence[str],
    level: str | None,
    max_years: int | None,
    languages: Sequence[str],
    hide_titles: Sequence[str],
    hide_students: bool = False,
    student_words: Sequence[str] = STUDENT_WORDS,
) -> FilterForm:
    """The form as typed, tidied. PreferenceError names the first bad entry."""
    settlements, county_list = _places(places)

    types = _tidy(job_types, MAX_FAMILY_LENGTH, "a job type")
    if len(types) > MAX_FAMILIES:
        raise FormError(
            f"at most {MAX_FAMILIES} job types", "job_types", most=MAX_FAMILIES
        )

    if level is not None and level not in get_args(Level):
        raise PreferenceError(f"unknown level {level!r}")
    if level in EARLY_LEVELS and max_years is not None:
        if (
            isinstance(max_years, bool)
            or not isinstance(max_years, int)
            or not MIN_YEARS <= max_years <= MAX_YEARS
        ):
            raise FormError(
                f"years of experience: a whole number {MIN_YEARS} to {MAX_YEARS}",
                "years",
                low=MIN_YEARS,
                high=MAX_YEARS,
            )
    else:
        max_years = None

    langs: list[str] = []
    for text in _tidy(languages, MAX_LANGUAGE_LENGTH, "a language"):
        english = language_name(text)
        if english is None:
            raise FormError(f"unknown language: {text!r}", "language", word=text)
        if english not in langs:
            langs.append(english)

    hide = _title_words(hide_titles)
    student = _title_words(student_words)

    return FilterForm(
        settlements=tuple(settlements),
        counties=tuple(county_list),
        remote_ok=bool(remote_ok),
        job_types=tuple(types),
        level=level,  # pyright: ignore[reportArgumentType]  # checked above
        max_years=max_years,
        languages=tuple(langs),
        hide_titles=tuple(hide),
        hide_students=bool(hide_students),
        student_words=tuple(student),
    )


def form_to_json(form: FilterForm) -> str:
    return json.dumps(asdict(form), ensure_ascii=False)


def form_from_json(text: str) -> FilterForm:
    data = json.loads(text)
    return FilterForm(
        settlements=tuple(data["settlements"]),
        counties=tuple(data["counties"]),
        remote_ok=data["remote_ok"],
        job_types=tuple(data["job_types"]),
        level=data["level"],
        max_years=data["max_years"],
        languages=tuple(data["languages"]),
        hide_titles=tuple(data["hide_titles"]),
        # Both absent in a form saved before 2026-12-16.
        hide_students=data.get("hide_students", False),
        student_words=tuple(data.get("student_words", STUDENT_WORDS)),
    )


# --- the form as preferences -------------------------------------------------

_ENTRY_OK = FieldCheck("entry_level_ok", "==", True)
_JUNIOR = Keywords(("junior",), ("title",))
_MEDIOR = Keywords(("medior", "mid-level", "mid level"), ("title",))
_SENIOR = Keywords(("senior", "szenior", "lead"), ("title",))
_STUDENT_JOB = FieldCheck("student_job", "==", True)
_SALARY_SHOWN = FieldCheck("salary_shown", "==", True)
_OLD_AD_STEPS = (30, 90, 365)
_SKILL_FIELDS = (
    "title", "description", "skills_required", "skills_preferred", "tags",
    "key_tasks", "qualifications_required", "qualifications_preferred",
)  # fmt: skip

_LABEL_AREA = "outside my places"
_LABEL_TYPE = "my job type"
_LABEL_TYPE_OTHER = "other job type"
_LABEL_TYPE_FOUND = "found by my search, other job type"
_LABEL_YEARS = "years of experience required"
_LABEL_LANG_REQUIRED = "other language required"
_LABEL_LANG_MENTIONED = "other language mentioned"
_LABEL_HIDE = "hidden title words"
_LABEL_STUDENT = "student job"
_LABEL_STUDENT_WORDS = "student job or internship in the title or company"
_LABEL_SKILLS = "my skills"
_LABEL_EDUCATION = "more education than mine"


def _level_rows(level: Level) -> list[Preference]:
    def entry(weight: int) -> Preference:
        return Preference("entry level", "experience", _ENTRY_OK, "boost", weight)

    def junior(weight: int) -> Preference:
        return Preference("junior title", "experience", _JUNIOR, "boost", weight)

    # Entry or junior: titles that ask for more go to the bottom (2026-12-14).
    above = [
        Preference("senior or lead title", "experience", _SENIOR, "push_down", 8),
        Preference("medior title", "experience", _MEDIOR, "push_down", 8),
    ]
    if level == "entry":
        return [entry(6), junior(2), *above]
    if level == "junior":
        return [junior(6), entry(2), *above]
    if level == "entry_junior":
        return [entry(6), junior(6), *above]
    if level == "medior":
        return [Preference("medior title", "experience", _MEDIOR, "boost", 6)]
    return [Preference("senior title", "experience", _SENIOR, "boost", 6)]


def form_preferences(form: FilterForm) -> list[Preference]:
    """The form as the rows the ranker reads (no CV rows: see cv_preferences)."""
    prefs: list[Preference] = []
    if form.settlements or form.counties:
        prefs.append(
            Preference(
                _LABEL_AREA,
                "location",
                Area(form.settlements, form.counties, form.remote_ok),
                "hide",
                1,
                negate=True,
            )
        )
    if form.job_types:
        prefs.append(
            Preference(
                _LABEL_TYPE, "job_type", RoleFamilies(form.job_types), "boost", 3
            )
        )
        prefs.append(
            Preference(_LABEL_TYPE_OTHER, "job_type", RoleFamilyOther(), "push_down", 8)
        )
    if form.level is not None:
        prefs.extend(_level_rows(form.level))
        if form.level in EARLY_LEVELS and form.max_years is not None:
            prefs.append(
                Preference(
                    _LABEL_YEARS,
                    "experience",
                    FieldCheck("min_years_experience", ">=", form.max_years),
                    "hide",
                    1,
                )
            )
    if form.languages:
        prefs.append(
            Preference(
                _LABEL_LANG_REQUIRED, "language", Languages(form.languages), "hide", 1
            )
        )
        prefs.append(
            Preference(
                _LABEL_LANG_MENTIONED,
                "language",
                Languages(form.languages, required_only=False),
                "push_down",
                1,
            )
        )
    if form.hide_titles:
        prefs.append(
            Preference(
                _LABEL_HIDE,
                "job_type",
                Keywords(form.hide_titles, ("title", "categories")),
                "hide",
                1,
                on_card=True,
            )
        )
    if form.hide_students:
        prefs.append(Preference(_LABEL_STUDENT, "job_type", _STUDENT_JOB, "hide", 1))
        if form.student_words:
            prefs.append(
                Preference(
                    _LABEL_STUDENT_WORDS,
                    "job_type",
                    Keywords(form.student_words, ("title", "company")),
                    "hide",
                    1,
                    on_card=True,
                )
            )
    prefs.append(Preference("salary shown", "salary", _SALARY_SHOWN, "boost", 1))
    prefs.append(Preference("old ad", "other", AdAge(_OLD_AD_STEPS), "push_down", 3))
    return prefs


# Words in a school's name, degree or field, folded. Long ones match as a part of a
# word ("egyetem" in "Debreceni Egyetem"); short ones only as a whole word.
_DEGREE_PARTS = ("egyetem", "foiskola", "diploma", "bachelor", "master", "university")
_DEGREE_WORDS = {"bsc", "msc", "ba", "ma", "phd", "mba"}
_VOCATIONAL_PARTS = ("szakkepesites", "technikus", "technikum", "szakkepzo")
_VOCATIONAL_WORDS = {"okj"}
_SECONDARY_PARTS = ("erettsegi", "gimnazium", "kozepiskola", "szakkozep")
_RANK: dict[Education, int] = {
    "unknown": 0, "none": 0, "secondary": 1, "vocational": 2, "degree": 3,
}  # fmt: skip


def _school_level(text: str) -> Education:
    folded = fold(text)
    words = set(re.findall(r"\w+", folded))
    if words & _DEGREE_WORDS or any(p in folded for p in _DEGREE_PARTS):
        return "degree"
    if words & _VOCATIONAL_WORDS or any(p in folded for p in _VOCATIONAL_PARTS):
        return "vocational"
    if any(p in folded for p in _SECONDARY_PARTS):
        return "secondary"
    return "unknown"


def cv_education(cv: MasterCV) -> Education:
    """The highest school on the CV by its words; "unknown" if none is recognised."""
    best: Education = "unknown"
    for school in cv.education:
        text = " ".join(
            part for part in (school.school, school.degree, school.field) if part
        )
        level = _school_level(text)
        if _RANK[level] > _RANK[best]:
            best = level
    return best


def cv_preferences(cv: MasterCV) -> list[Preference]:
    """The rows read from the approved CV: its skills, and education above its own.
    Never raises on the CV's text: an unusable skill is left out."""
    prefs: list[Preference] = []
    # CV text is not checked input: a skill that is too long is dropped (a cut name would
    # not match ads), never an error.
    skills = tidy_words(
        [
            name
            for s in cv.skills
            if len(name := " ".join(s.name.split())) <= MAX_SKILL_LENGTH
        ],
        MAX_SKILL_LENGTH,
        "a skill",
    )
    if skills:
        prefs.append(
            Preference(
                _LABEL_SKILLS,
                "skill",
                Keywords(tuple(skills), _SKILL_FIELDS, per_term=True),  # pyright: ignore[reportArgumentType]
                "boost",
                1,
            )
        )
    above = {"secondary": ("vocational", "degree"), "vocational": ("degree",)}.get(
        cv_education(cv)
    )
    if above:
        check = (
            FieldCheck("education_required", "==", above[0])
            if len(above) == 1
            else FieldCheck("education_required", "in", above)
        )
        prefs.append(Preference(_LABEL_EDUCATION, "experience", check, "push_down", 2))
    return prefs


# --- preferences back to a form ----------------------------------------------


def form_from_preferences(prefs: Sequence[Preference]) -> tuple[FilterForm, list[str]]:
    """The form a rule list comes closest to, and a note for each enabled rule the form
    cannot hold (it is dropped when the form is saved)."""
    settlements: tuple[str, ...] = ()
    county_list: tuple[str, ...] = ()
    remote_ok = False
    job_types: tuple[str, ...] = ()
    entry = junior = medior = senior = 0
    years: int | None = None
    languages: tuple[str, ...] = ()
    hide: list[str] = []
    students = False
    student_words: tuple[str, ...] = ()
    taken: set[str] = set()
    notes: list[str] = []

    def take(slot: str) -> bool:
        """True the first time a slot is filled; a second rule for it is a note."""
        if slot in taken:
            return False
        taken.add(slot)
        return True

    for p in prefs:
        if not p.enabled:
            continue
        m = p.match
        kept = False
        if p.negate and not isinstance(m, Area):
            pass  # only the places rule is a negation; any other is a note
        elif isinstance(m, Area) and p.action == "hide" and p.negate:
            if take("area"):
                settlements, county_list, remote_ok = (
                    m.settlements, m.counties, m.include_remote,
                )  # fmt: skip
                kept = True
        elif isinstance(m, RoleFamilies) and p.action == "boost":
            if take("types"):
                job_types = m.families
                kept = True
        elif isinstance(m, RoleFamilyOther) and p.action == "push_down":
            kept = take("types other")
        elif m == _ENTRY_OK and p.action == "boost":
            entry, kept = p.weight, True
        elif m == _JUNIOR and p.action == "boost":
            junior, kept = p.weight, True
        elif m == _MEDIOR and p.action == "boost":
            medior, kept = p.weight, True
        elif m == _SENIOR and p.action == "boost":
            senior, kept = p.weight, True
        elif m in (_SENIOR, _MEDIOR) and p.action == "push_down":
            kept = True  # part of Entry or Junior: _level_rows() writes them again
        elif (
            isinstance(m, FieldCheck)
            and m.field == "min_years_experience"
            and m.op == ">="
            and p.action == "hide"
            and isinstance(m.value, int)
            and MIN_YEARS <= m.value <= MAX_YEARS
        ):
            if take("years"):
                years, kept = m.value, True
        elif m == _STUDENT_JOB and p.action == "hide":
            students = kept = True
        elif (
            isinstance(m, Keywords)
            and p.label == _LABEL_STUDENT_WORDS
            and p.action == "hide"
        ):
            if take("student words"):
                student_words, kept = m.terms, True
        elif isinstance(m, Languages) and p.action == "hide" and m.required_only:
            if take("languages"):
                languages, kept = m.allowed, True
        elif isinstance(m, Languages) and p.action == "push_down":
            kept = not m.required_only and take("languages mentioned")
        elif (
            isinstance(m, Keywords)
            and p.action == "hide"
            and set(m.fields) <= {"title", "categories"}
            and not m.unless
        ):
            for raw in m.terms:
                term = " ".join(raw.split())  # the same tidying clean_form does
                if len(term) > MAX_HIDE_LENGTH:
                    notes.append(f"{p.label}: {term!r} is too long for a title word")
                elif term and term.lower() not in {h.lower() for h in hide}:
                    hide.append(term)
            kept = True
        elif m == _SALARY_SHOWN and p.action == "boost":
            kept = take("salary")
        elif isinstance(m, AdAge) and p.action == "push_down":
            kept = take("old ad")
        if not kept:
            notes.append(f"{p.label}: the form has no place for it")

    level: Level | None = None
    if entry and junior and entry == junior:
        level = "entry_junior"
    elif entry or junior:
        level = "entry" if entry >= junior else "junior"
    elif medior:
        level = "medior"
    elif senior:
        level = "senior"
    if level not in EARLY_LEVELS and years is not None:
        notes.append(f"{_LABEL_YEARS}: the form has years only for Entry or Junior")
        years = None
    if len(hide) > MAX_HIDE_TITLES:
        notes.append(f"hidden title words: only the first {MAX_HIDE_TITLES} fit")
        hide = hide[:MAX_HIDE_TITLES]
    form = FilterForm(
        settlements=settlements,
        counties=county_list,
        remote_ok=remote_ok,
        job_types=job_types,
        level=level,
        max_years=years,
        languages=languages,
        hide_titles=tuple(hide),
        hide_students=students,
        student_words=student_words if students else STUDENT_WORDS,
    )
    return form, notes


# --- the first draft, from the approved CV ------------------------------------

# Words an entry or junior person usually does not want in a title (the author's list).
_STARTING_HIDE = ("senior", "szenior", "lead", "vezető", "manager")
_STARTING_MAX_YEARS = 3


@dataclass(frozen=True)
class FilterSuggestion:
    """What the CV reader's model suggests; draft_form checks it."""

    job_types: list[str]
    languages: list[str]


def _month_number(text: str | None) -> int | None:
    """ "2023-03" -> months since year 0; "2023" counts as January; None if empty."""
    if not text:
        return None
    year, _, month = text.partition("-")
    return int(year) * 12 + (int(month) - 1 if month else 0)


def _months_worked(job: Job, today: date) -> int:
    start = _month_number(job.start)
    if start is None:
        return 0
    end = today.year * 12 + today.month - 1 if job.current else _month_number(job.end)
    if end is None:
        return 0
    return max(end - start + 1, 0)  # both the first and the last month count


def cv_level(jobs: Sequence[Job], today: date) -> Level:
    """The person's level from their work history: add up the length of every job
    (`start` to `end` with both months counted, or to `today` when `current`); under
    1 year → entry, under 3 → junior, under 6 → medior, otherwise senior. A job with
    no start date counts as 0."""
    years = sum(_months_worked(job, today) for job in jobs) / 12
    if years < 1:
        return "entry"
    if years < 3:
        return "junior"
    if years < 6:
        return "medior"
    return "senior"


# The approved CV's language code -> the form's language name.
_CV_LANGUAGE = {"hu": "hungarian", "en": "english"}


def draft_form(
    cv: MasterCV,
    contact: Contact,
    suggestion: FilterSuggestion,
    today: date,
    language: str,
) -> FilterForm:
    """The first form for an account, from its approved CV (written in `language`, "hu"
    or "en") and the model's suggestion. The CV's own language is always among the form's
    languages, first (CVs list only the foreign ones). Never raises: what the form cannot hold (an unknown language, a job type that is
    too long, more than the limit) is left out."""
    town = home_town(contact.place)
    level = cv_level(cv.experience, today)
    starting = level in ("entry", "junior")
    languages = [n for n in suggestion.languages if language_name(n) is not None]
    if own := _CV_LANGUAGE.get(language):
        languages.insert(0, own)
    return clean_form(
        places=[town.name] if town else [],
        remote_ok=True,
        job_types=(),  # the job types go to My searches as picked jobs (worker)
        level=level,
        max_years=_STARTING_MAX_YEARS if starting else None,
        languages=languages,
        hide_titles=_STARTING_HIDE if starting else (),
    )


def job_preferences(jobs: Sequence[str]) -> list[Preference]:
    """The account's picked jobs as ranking rows (built live, never stored): an ad that
    is one of them +3 ("my job type"), any other −8 ("other job type"), or −4 when one
    of their search keywords found it."""
    if not jobs:
        return []
    ids = tuple(jobs)
    return [
        Preference(_LABEL_TYPE, "job_type", MyJobs(ids), "boost", 3),
        Preference(_LABEL_TYPE_OTHER, "job_type", NotMyJobs(ids), "push_down", 8),
        Preference(_LABEL_TYPE_FOUND, "job_type", FoundNotMyJobs(ids), "push_down", 4),
    ]
