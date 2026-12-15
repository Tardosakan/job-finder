import json
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from job_finder.db.preferences import example_preferences
from job_finder.extract.facts import Facts, LanguageReq, Place
from job_finder.rank.prefs import (
    AdAge,
    Area,
    FieldCheck,
    Keywords,
    Languages,
    Match,
    Preference,
    RoleFamilies,
    RoleFamilyOther,
    parse_preferences,
)
from job_finder.rank.ranker import (
    JobView,
    ad_age,
    card_hidden,
    hidden_for_everyone,
    job_view,
    rank,
)

RECORDED = Path(__file__).parent / "fixtures" / "extract" / "facts_ok.json"


def facts(**overrides: Any) -> Facts:
    """Neutral facts (nothing known) with overrides."""
    base = {
        "work_mode": "unknown",
        "places": [],
        "min_years_experience": None,
        "entry_level_ok": False,
        "student_job": False,
        "education_required": "unknown",
        "education_preferred": "unknown",
        "languages": [],
        "skills_required": [],
        "skills_preferred": [],
        "key_tasks": [],
        "job_type": "",
        "salary_min_huf": None,
        "salary_max_huf": None,
        "salary_period": "unknown",
    }
    return Facts.model_validate({**base, **overrides})


def posting(**fields: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": 7,
        "title": "Rendszergazda",
        "company": "Példa Kft.",
        "location": None,
        "categories": "[]",
        "requirements": "[]",
        "experience": None,
        "salary": None,
        "employment": "[]",
        "tags": "[]",
    }
    for key, value in fields.items():
        row[key] = json.dumps(value) if isinstance(value, list) else value
    return row


def job(
    *, description: str | None = None, ai: Facts | None = None, **card: Any
) -> JobView:
    return job_view(posting(**card), description, ai)


def pref(
    label: str, match: Match, action: str = "boost", weight: int = 1, **flags: Any
) -> Preference:
    return Preference(
        label=label,
        group="other",
        match=match,
        action=action,  # type: ignore[arg-type]
        weight=weight,
        **flags,
    )


SKILLS = pref(
    "my skills",
    Keywords(
        terms=("linux", "sql", "dns", "biztonság*"),
        fields=("title", "description", "skills_required"),
        unless=("biztonsági őr*", "vagyonőr*"),
        per_term=True,
    ),
    weight=2,
)
ENTRY = pref("entry level", FieldCheck("entry_level_ok", "==", True), weight=3)
DEGREE = pref(
    "degree required", FieldCheck("education_required", "==", "degree"), "push_down", 3
)
SENIOR = pref(
    "senior title",
    Keywords(terms=("senior", "vezető"), fields=("title",)),
    "hide",
    on_card=True,
)
AREA = pref(
    "outside Budapest and Pest",
    Area(settlements=("Budapest",), counties=("Budapest", "Pest")),
    "hide",
    negate=True,
)


def reasons(ranking) -> list[str]:
    return [str(r) for r in ranking.reasons]


def test_score_sums_weights_and_lists_reasons():
    j = job(
        description="Linux szerverek, SQL adatbázisok",
        ai=facts(entry_level_ok=True),
    )
    ranking = rank(j, [SKILLS, ENTRY])
    assert ranking.score == 7
    assert not ranking.hidden
    assert reasons(ranking) == ["+4 my skills: linux, sql", "+3 entry level"]


def test_preferred_degree_is_not_required_degree():
    j = job(ai=facts(education_required="secondary", education_preferred="degree"))
    ranking = rank(j, [DEGREE])
    assert (ranking.score, ranking.reasons) == (0, ())


def test_required_degree_pushes_down():
    ranking = rank(job(ai=facts(education_required="degree")), [DEGREE])
    assert (ranking.score, reasons(ranking)) == (-3, ["-3 degree required"])


def test_security_guard_not_security_skill():
    guard = job(
        title="Biztonsági őr", description="Vagyonőr munka, biztonsági őr", ai=facts()
    )
    assert rank(guard, [SKILLS]).reasons == ()
    it_security = job(title="IT biztonsági szakértő", ai=facts())
    assert reasons(rank(it_security, [SKILLS])) == ["+2 my skills: biztonság"]


def test_required_german_hides_but_preferred_german_only_pushes_down():
    required_only = pref(
        "other language required", Languages(allowed=("hungarian", "english")), "hide"
    )
    mentioned = pref(
        "other language mentioned",
        Languages(allowed=("hungarian", "english"), required_only=False),
        "push_down",
    )
    german = LanguageReq(language="german", level="intermediate", required=True)
    preferred = german.model_copy(update={"required": False})

    hidden = rank(job(ai=facts(languages=[german])), [required_only, mentioned])
    assert hidden.hidden
    assert reasons(hidden) == [
        "✕ other language required: german",
        "-1 other language mentioned: german",
    ]

    pushed = rank(job(ai=facts(languages=[preferred])), [required_only, mentioned])
    assert not pushed.hidden
    assert reasons(pushed) == ["-1 other language mentioned: german"]


def test_hide_keeps_score_and_reason():
    j = job(title="Senior Linux rendszergazda", ai=facts(entry_level_ok=True))
    ranking = rank(j, [SKILLS, ENTRY, SENIOR])
    assert ranking.hidden
    assert reasons(ranking)[0] == "✕ senior title: senior"
    assert ranking.score == 5  # boosts still counted for the hidden pile


def test_unknown_location_not_hidden_by_negated_area():
    assert not rank(job(ai=facts()), [AREA]).hidden


def test_outside_area_hidden_inside_kept():
    debrecen = facts(
        work_mode="onsite", places=[Place(settlement="Debrecen", county="Hajdú-Bihar")]
    )
    assert rank(job(ai=debrecen), [AREA]).hidden
    budaors = facts(
        work_mode="hybrid", places=[Place(settlement="Budaörs", county="Pest")]
    )
    assert not rank(job(ai=budaors), [AREA]).hidden


def test_remote_outside_area_kept():
    remote = facts(
        work_mode="remote", places=[Place(settlement="Debrecen", county=None)]
    )
    assert not rank(job(ai=remote), [AREA]).hidden


def test_card_fallback_without_extraction():
    three_plus = pref("3+ years", FieldCheck("min_years_experience", ">=", 3), "hide")
    j = job(experience="3-5 év tapasztalat", requirements=["3-5 év tapasztalat"])
    assert j.facts_source == "card"
    assert rank(j, [three_plus]).hidden
    assert job(ai=facts()).facts_source == "ai"


def test_unknown_fact_never_matches():
    three_plus = pref("3+ years", FieldCheck("min_years_experience", ">=", 3), "hide")
    not_degree = pref("no degree", FieldCheck("education_required", "!=", "degree"))
    j = job(ai=facts())
    assert rank(j, [three_plus, not_degree]).reasons == ()


def test_salary_shown_from_card_text():
    shown = pref("salary shown", FieldCheck("salary_shown", "==", True))
    assert reasons(rank(job(salary="600 000 Ft/hó", ai=facts()), [shown])) == [
        "+1 salary shown"
    ]
    assert rank(job(ai=facts()), [shown]).reasons == ()


def test_disabled_preference_ignored():
    off = pref(
        "entry level", FieldCheck("entry_level_ok", "==", True), weight=3, enabled=False
    )
    assert rank(job(ai=facts(entry_level_ok=True)), [off]).score == 0


def test_card_hidden_uses_only_on_card_prefs():
    j = job(title="Senior rendszergazda")
    reason = card_hidden(j, [ENTRY, SENIOR])
    assert reason is not None and str(reason) == "✕ senior title: senior"
    description_hide = pref(
        "senior in ad", Keywords(terms=("senior",), fields=("description",)), "hide"
    )
    assert card_hidden(job(description="senior"), [description_hide]) is None


def test_job_view_reads_card_columns():
    j = job(
        categories=["IT üzemeltetés", "Rendszergazda"],
        tags=["ITIL"],
        requirements=["1-3 év tapasztalat", "Angol középfok"],
        experience="1-3 év tapasztalat",
        salary="500 000 Ft",
    )
    assert j.posting_id == 7
    assert j.categories == ("IT üzemeltetés", "Rendszergazda")
    assert j.tags == ("ITIL",)
    assert j.card_text == "1-3 év tapasztalat · Angol középfok · 500 000 Ft"


def test_example_profile_on_sample_jobs():
    prefs = example_preferences()
    helpdesk = rank(
        job(
            title="Junior helpdesk munkatárs",
            description="Windows és Linux gépek, jegykezelés",
            ai=facts(
                work_mode="hybrid",
                places=[Place(settlement="Budapest", county="Budapest")],
                entry_level_ok=True,
                min_years_experience=0,
                languages=[
                    LanguageReq(language="english", level="intermediate", required=True)
                ],
            ),
        ),
        prefs,
    )
    assert not helpdesk.hidden and helpdesk.score > 0
    devops = rank(job(title="Senior DevOps mérnök", ai=facts()), prefs)
    assert devops.hidden
    warehouse = rank(job(title="Raktári munkatárs", ai=facts()), prefs)
    assert warehouse.hidden


def test_work_mode_without_place_is_not_outside_area():
    # Real card "Hibrid •": hybrid, but the place is not given.
    assert not rank(job(ai=facts(work_mode="hybrid")), [AREA]).hidden
    assert not rank(job(location="Hibrid •"), [AREA]).hidden


def test_card_fills_gaps_in_ai_facts():
    # Real case: the ad text never names the town; the card says "Hibrid • Miskolc".
    j = job(location="Hibrid • Miskolc", experience="3-5 év tapasztalat", ai=facts())
    assert j.facts_source == "ai"
    assert j.facts.places == [Place(settlement="Miskolc", county=None)]
    assert (j.facts.work_mode, j.facts.min_years_experience) == ("hybrid", 3)
    # From the card alone the county is unknown, so the job is not called "outside".
    assert not rank(j, [AREA]).hidden


def test_ad_address_fills_place_before_the_card():
    address = {
        "addressLocality": "Miskolc",
        "addressRegion": "Borsod-Abaúj-Zemplén megye",
    }
    j = job_view(posting(location="Hibrid • Miskolc"), "ad", facts(), address)
    assert j.facts.places == [
        Place(settlement="Miskolc", county="Borsod-Abaúj-Zemplén")
    ]
    assert rank(j, [AREA]).hidden


def test_budaors_from_ad_address_is_inside_pest():
    # Bug #4 with the ad read: its JSON-LD says "Pest megye".
    address = {"addressLocality": "Budaörs", "addressRegion": "Pest megye"}
    j = job_view(posting(location="Budaörs"), "ad", facts(), address)
    assert j.facts.places == [Place(settlement="Budaörs", county="Pest")]
    assert not rank(j, [AREA]).hidden


def test_ai_facts_win_where_they_have_a_value():
    ai = facts(
        work_mode="remote",
        places=[Place(settlement="Budapest", county="Budapest")],
        min_years_experience=1,
    )
    j = job(location="Debrecen", experience="3-5 év tapasztalat", ai=ai)
    assert j.facts.places == [Place(settlement="Budapest", county="Budapest")]
    assert (j.facts.work_mode, j.facts.min_years_experience) == ("remote", 1)


def test_town_with_unknown_county_is_not_outside():
    # Bug #4: the AI found no place, the card says only "Budaörs" (county unknown).
    assert not rank(job(location="Budaörs", ai=facts()), [AREA]).hidden


def test_ai_county_with_megye_suffix_is_inside_pest():
    # Review finding: "Pest megye" from the AI must not read as outside Pest.
    ai = facts(
        work_mode="onsite", places=[Place(settlement="Budaörs", county="Pest vármegye")]
    )
    assert not rank(job(ai=ai), [AREA]).hidden


def test_card_pályakezdő_keeps_entry_level_with_ai_facts():
    # Review finding: the AI said nothing about beginners; the card says "Pályakezdő".
    j = job(experience="Pályakezdő/friss diplomás", ai=facts(entry_level_ok=False))
    assert j.facts.entry_level_ok
    assert reasons(rank(j, [ENTRY])) == ["+3 entry level"]


def test_glued_skill_found_in_description():
    # Real case #4: "...feldolgozásaHelpdesk..." hid the helpdesk skill.
    helpdesk = pref(
        "my skills",
        Keywords(terms=("helpdesk",), fields=("description",), per_term=True),
        weight=2,
    )
    j = job(description="bejelentések feldolgozásaHelpdesk szolgáltatás", ai=facts())
    assert reasons(rank(j, [helpdesk])) == ["+2 my skills: helpdesk"]


def test_camelcase_product_still_matches():
    # Un-gluing splits "PowerShell"; the stored text is still searched as well.
    ps = pref("powershell", Keywords(terms=("powershell",), fields=("description",)))
    assert (
        rank(job(description="PowerShell scriptek írása", ai=facts()), [ps]).score == 1
    )


def test_unglued_view_does_not_double_count():
    skills = pref(
        "my skills",
        Keywords(terms=("linux",), fields=("description",), per_term=True),
        weight=2,
    )
    j = job(description="Linux szerverekWindows kliensek, Linux", ai=facts())
    assert reasons(rank(j, [skills])) == ["+2 my skills: linux"]


def test_unless_applies_to_unglued_view():
    j = job(description="Jegyek kezeléseBiztonsági őr szolgálat", ai=facts())
    assert rank(j, [SKILLS]).reasons == ()


def test_example_skills_rule_reads_ai_key_tasks():
    # English ads say "hardware"; the AI's key tasks say "Hardver ...", matching "hardver*".
    skills = next(p for p in example_preferences() if p.label == "my skills")
    j = job(
        description="Troubleshoot and resolve hardware issues",
        ai=facts(key_tasks=["Hardver- és szoftverhibák elhárítása"]),
    )
    assert "hardver" in reasons(rank(j, [skills]))[0]


def test_place_unclear_preference():
    unclear = pref(
        "region not stated", FieldCheck("place_unclear", "==", True), "push_down"
    )
    assert reasons(rank(job(place_unclear=1, ai=facts()), [unclear])) == [
        "-1 region not stated"
    ]
    assert rank(job(place_unclear=0, ai=facts()), [unclear]).reasons == ()
    assert rank(job(ai=facts()), [unclear]).reasons == ()  # a row without the column
    (parsed,) = parse_preferences(
        {
            "preference": [
                {
                    "label": "region not stated",
                    "group": "other",
                    "action": "push_down",
                    "weight": 1,
                    "field": "place_unclear",
                    "op": "==",
                    "value": True,
                }
            ]
        }
    )
    assert parsed.match == FieldCheck("place_unclear", "==", True)


def test_example_profile_pushes_unclear_region_down():
    (rule,) = [
        p
        for p in example_preferences()
        if isinstance(p.match, FieldCheck) and p.match.field == "place_unclear"
    ]
    assert (rule.action, rule.weight) == ("push_down", 1)
    assert rule.match == FieldCheck("place_unclear", "==", True)


# --- role families (docs/plan-ranking-families.md §3) ----------------------------

FAMILIES = ("IT support / helpdesk", "security analyst / SOC")
MY_JOB_TYPE = pref("my job type", RoleFamilies(FAMILIES), "boost", 3)
OTHER_JOB_TYPE = pref("other job type", RoleFamilyOther(), "push_down", 8)
JOB_TYPES = [MY_JOB_TYPE, OTHER_JOB_TYPE]


def test_family_in_the_list_boosts():
    ranking = rank(job(ai=facts(role_family="security analyst / SOC")), JOB_TYPES)
    assert reasons(ranking) == ["+3 my job type: security analyst / SOC"]
    assert ranking.score == 3


def test_other_pushes_down_with_the_ai_job_type():
    ai = facts(role_family="other", job_type="bérszámfejtő")
    ranking = rank(job(ai=ai), JOB_TYPES)
    assert reasons(ranking) == ["-8 other job type: bérszámfejtő"]
    assert ranking.score == -8 and not ranking.hidden


def test_other_without_job_type_shows_the_title():
    ai = facts(role_family="other", job_type="")
    ranking = rank(job(ai=ai, title="Junior Payroll Specialist"), JOB_TYPES)
    assert reasons(ranking) == ["-8 other job type: Junior Payroll Specialist"]


def test_card_only_job_has_no_family_reason():
    assert rank(job(), JOB_TYPES).reasons == ()


def test_ai_facts_without_role_family_have_no_family_reason():
    assert rank(job(ai=facts()), JOB_TYPES).reasons == ()


def test_family_no_longer_in_the_list_is_unknown():
    # Read before the list was edited: neutral until the next read.
    ai = facts(role_family="network")
    assert rank(job(ai=ai), JOB_TYPES).reasons == ()


def test_another_accounts_family_is_other_for_me():
    # Anna's "nursing" is in the list the AI read against (the union of all
    # accounts' lists), but not in mine: for me the job is "other".
    view = job_view(
        posting(title="Ápoló"),
        None,
        facts(role_family="nursing", job_type="ápoló"),
        families_read=(*FAMILIES, "nursing"),
    )
    ranking = rank(view, JOB_TYPES)
    assert reasons(ranking) == ["-8 other job type: ápoló"]


def test_family_read_by_no_list_stays_unknown():
    # Not in any account's current list: read before a list was edited.
    view = job_view(
        posting(), None, facts(role_family="network"), families_read=FAMILIES
    )
    assert rank(view, JOB_TYPES).reasons == ()


def test_other_needs_an_enabled_family_list():
    ai = facts(role_family="other", job_type="bérszámfejtő")
    disabled = pref("my job type", RoleFamilies(FAMILIES), "boost", 3, enabled=False)
    assert rank(job(ai=ai), [disabled, OTHER_JOB_TYPE]).reasons == ()


def test_family_reasons_add_to_the_others():
    entry = pref("entry level", FieldCheck("entry_level_ok", "==", True), weight=3)
    junior = pref("junior title", Keywords(("junior",), ("title",)), weight=2)
    ai = facts(role_family="other", job_type="bérszámfejtő", entry_level_ok=True)
    payroll = rank(
        job(ai=ai, title="Junior Payroll Specialist"), [*JOB_TYPES, entry, junior]
    )
    ai = facts(role_family="IT support / helpdesk", entry_level_ok=True)
    helpdesk = rank(job(ai=ai, title="Helpdesk munkatárs"), [*JOB_TYPES, entry, junior])
    assert payroll.score == 3 + 2 - 8
    assert helpdesk.score == 3 + 3
    assert reasons(payroll)[0] == "-8 other job type: bérszámfejtő"


# --- ad age (docs/plan-ad-age.md) ----------------------------------------------

TODAY = date(2026, 10, 22)
SEEN = date(2026, 10, 20)


@pytest.mark.parametrize(
    ("card", "guessed", "page", "first_seen", "expected"),
    [
        # a board's date only
        (date(2023, 4, 21), False, None, SEEN, (1280, "posted 2023-04-21")),
        # the ad page's date wins over the card's
        (date(2026, 1, 1), False, date(2026, 6, 10), SEEN, (134, "posted 2026-06-10")),
        # a guessed-year card date is no date, even when it is the earlier one
        (date(2025, 10, 23), True, None, SEEN, (2, "seen since 2026-10-20")),
        # a guessed-year card date and the ad page's date: the page's
        (date(2025, 10, 23), True, date(2026, 6, 10), SEEN, (134, "posted 2026-06-10")),
        # seen before its date says it was posted: refreshed, so first_seen
        (
            date(2026, 10, 15),
            False,
            None,
            date(2026, 9, 1),
            (51, "seen since 2026-09-01"),
        ),
        # posted on the day it was first seen: the date says "posted"
        (SEEN, False, None, SEEN, (2, "posted 2026-10-20")),
        # garbage before 2000 is ignored
        (date(1970, 1, 1), False, None, SEEN, (2, "seen since 2026-10-20")),
        # no date at all (an email alert)
        (None, False, None, SEEN, (2, "seen since 2026-10-20")),
        # first seen "after today" (a clock slip): 0 days, never negative
        (None, False, None, date(2026, 10, 23), (0, "seen since 2026-10-23")),
    ],
)
def test_ad_age(card, guessed, page, first_seen, expected):
    assert ad_age(card, guessed, page, first_seen, TODAY) == expected


OLD_AD = pref("old ad", AdAge((30, 90, 365)), "push_down", 3)


def aged(
    *, first_seen: date, posted_on: date | None = None, guessed: bool = False
) -> JobView:
    row = posting(
        first_seen=first_seen.isoformat(),
        posted_on=posted_on.isoformat() if posted_on else None,
        posted_on_guessed=int(guessed),
    )
    return job_view(row, None, None, today=TODAY)


@pytest.mark.parametrize(("days", "points"), [(30, 0), (31, -3), (91, -6), (400, -9)])
def test_each_step_passed_pushes_down_once_more(days, points):
    ranking = rank(aged(first_seen=TODAY - timedelta(days=days)), [OLD_AD])
    assert ranking.score == points


@pytest.mark.parametrize(
    ("view", "line"),
    [
        (aged(first_seen=SEEN, posted_on=date(2023, 4, 21)), "-9 old ad: 3 years (posted 2023-04-21)"),
        (aged(first_seen=SEEN, posted_on=date(2026, 6, 10)), "-6 old ad: 4 months (posted 2026-06-10)"),
        (aged(first_seen=date(2026, 9, 7)), "-3 old ad: 45 days (seen since 2026-09-07)"),
        (aged(first_seen=SEEN, posted_on=date(2025, 10, 23), guessed=True), None),
    ],
)  # fmt: skip
def test_old_ad_reason_lines(view, line):
    reasons = [str(r) for r in rank(view, [OLD_AD]).reasons]
    assert reasons == ([line] if line else [])


def test_old_ad_can_be_hidden():
    cut_off = pref("old ad", AdAge((730,)), "hide")
    ranking = rank(aged(first_seen=SEEN, posted_on=date(2023, 4, 21)), [cut_off])
    assert ranking.hidden
    assert [str(r) for r in ranking.reasons] == [
        "✕ old ad: 3 years (posted 2023-04-21)"
    ]


def test_ad_page_date_reaches_the_age():
    row = posting(first_seen=SEEN.isoformat(), posted_on=None, posted_on_guessed=0)
    view = job_view(row, "ad", None, today=TODAY, page_posted_on="2026-06-10")
    assert rank(view, [OLD_AD]).score == -6


def test_age_not_looked_at_without_today():
    view = job_view(posting(first_seen="2023-04-21"), None, None)
    assert rank(view, [OLD_AD]).reasons == ()


def test_the_ad_text_is_unglued_once_per_job_however_many_rules(monkeypatch):
    # Speed (R5 phone check: the Feed took 1.6 s on the Asus): splitting glued list
    # items scans the whole ad, so it runs once per ad, never once per rule, and
    # never for a rule that doesn't read the ad text.
    from job_finder.rank import ranker

    calls: list[str] = []
    real = ranker.unglue

    def counting(text: str) -> str:
        calls.append(text)
        return real(text)

    monkeypatch.setattr(ranker, "unglue", counting)
    ranker._description.cache_clear()
    view = job(description="Feladatok: hálózatüzemeltetésFirst level support")
    on_title = [pref(f"t{n}", Keywords((f"x{n}",), ("title",))) for n in range(5)]
    on_ad = [pref(f"d{n}", Keywords((f"y{n}",), ("description",))) for n in range(5)]
    rank(view, on_title)
    assert calls == []
    rank(view, on_ad)
    rank(view, on_ad)
    assert len(calls) == 1


def test_hidden_for_everyone():
    senior = job(title="Senior rendszergazda")
    hides, keeps = [SENIOR], [ENTRY]
    assert hidden_for_everyone(senior, [hides, keeps]) is False
    assert hidden_for_everyone(senior, [hides, hides]) is True
    assert hidden_for_everyone(senior, [hides]) is True
    assert hidden_for_everyone(senior, []) is False  # nobody judged it yet: read it
    assert hidden_for_everyone(job(title="Rendszergazda"), [hides]) is False


def test_text_pref_matches_qualifications():
    licence = pref(
        "driving licence",
        Keywords(terms=("jogosítvány",), fields=("qualifications_required",)),
        weight=2,
    )
    j = job(ai=facts(qualifications_required=["B kategóriás jogosítvány"]))
    assert reasons(rank(j, [licence])) == ["+2 driving licence: jogosítvány"]
    assert rank(job(ai=facts()), [licence]).reasons == ()


def test_example_skills_also_read_qualifications():
    # extract-v7 moves certificates ("ITIL Foundation") out of skills.
    skills = next(p for p in example_preferences() if p.label == "my skills")
    assert isinstance(skills.match, Keywords)
    assert "qualifications_required" in skills.match.fields
    assert "qualifications_preferred" in skills.match.fields


# ---- my jobs from the job list (docs/superpowers/plans/2026-11-18-job-list.md) ------

from job_finder.rank.form import job_preferences

SYSADMIN = job_preferences(("system-administrator",))


def test_my_job_by_title_gets_three():
    ranking = rank(job(title="Rendszergazdát keresünk"), SYSADMIN)
    assert ranking.score == 3
    assert reasons(ranking) == ["+3 my job type: rendszergazda"]


def test_my_job_by_the_ais_job_title():
    ai = facts(job_type="rendszergazda")
    assert rank(job(title="Kolléga", ai=ai), SYSADMIN).score == 3


def test_found_by_my_jobs_keyword_but_another_job_is_pushed_down_four():
    # Changed 2026-12-15 (was 0, spec call 5a): profession.hu's search is loose, so
    # "műszerész" also brings body repairers. Half the -8: the search did find it.
    view = replace(job(title="Kolléga"), found_by=frozenset({"sysadmin"}))
    ranking = rank(view, SYSADMIN)
    assert ranking.score == -4
    assert reasons(ranking) == ["-4 found by my search, other job type"]


def test_found_by_my_jobs_keyword_and_my_job_gets_only_the_three():
    by_title = replace(job(title="Rendszergazda"), found_by=frozenset({"sysadmin"}))
    ai = facts(job_type="rendszergazda")
    by_ai = replace(job(title="Kolléga", ai=ai), found_by=frozenset({"sysadmin"}))
    assert rank(by_title, SYSADMIN).score == 3
    assert rank(by_ai, SYSADMIN).score == 3


def test_found_by_another_accounts_keyword_is_still_minus_eight():
    view = replace(job(title="Kolléga"), found_by=frozenset({"könyvelő"}))
    assert rank(view, SYSADMIN).score == -8


def test_not_my_job_is_pushed_down_eight():
    ranking = rank(job(title="Könyvelő"), SYSADMIN)
    assert ranking.score == -8
    assert reasons(ranking) == ["-8 other job type"]


def test_no_picked_jobs_no_rows():
    assert job_preferences(()) == []


def test_an_it_service_technician_is_an_it_technician():
    prefs = job_preferences(("it-technician",))
    assert rank(job(title="IT Szerviztechnikus (Budapest)"), prefs).score == 3
    assert rank(job(title="Szerviztechnikus"), prefs).score == -8
