import tomllib
from typing import Any

import pytest

from job_finder.db.preferences import (
    enabled_preference_sets,
    example_preferences,
    list_preferences,
    replace_preferences,
    set_enabled,
    set_role_families,
)
from job_finder.db.searches import ensure_default_profile
from job_finder.extract.ai import prompt_version_for
from job_finder.rank.feed import families_read
from job_finder.rank.prefs import (
    MAX_FAMILIES,
    MAX_FAMILY_LENGTH,
    AdAge,
    Area,
    FieldCheck,
    Keywords,
    Languages,
    Preference,
    PreferenceError,
    RoleFamilies,
    RoleFamilyOther,
    clean_families,
    match_from_json,
    match_to_json,
    parse_preferences,
    role_families,
    union_role_families,
)

SENIOR = """
[[preference]]
label = "senior title"
group = "experience"
action = "hide"
on_card = true
keywords = ["senior", "szenior", "lead", "vezető", "manager"]
in = ["title"]
"""


def parse(toml: str):
    return parse_preferences(tomllib.loads(toml))


def one(**fields: Any) -> dict[str, Any]:
    entry = {"label": "x", "group": "other", "action": "boost", **fields}
    return {"preference": [entry]}


def test_parse_keywords_preference():
    (pref,) = parse(SENIOR)
    assert pref.label == "senior title"
    assert (pref.group, pref.action, pref.weight) == ("experience", "hide", 1)
    assert pref.on_card and pref.enabled and not pref.negate
    assert pref.match == Keywords(
        terms=("senior", "szenior", "lead", "vezető", "manager"), fields=("title",)
    )


def test_parse_each_match_kind():
    prefs = parse_preferences(
        {
            "preference": [
                {
                    "label": "a",
                    "group": "experience",
                    "action": "hide",
                    "field": "min_years_experience",
                    "op": ">=",
                    "value": 3,
                },
                {
                    "label": "b",
                    "group": "language",
                    "action": "push_down",
                    "weight": 2,
                    "languages_allowed": ["Hungarian", "english"],
                    "required_only": False,
                },
                {
                    "label": "c",
                    "group": "location",
                    "action": "hide",
                    "negate": True,
                    "area_settlements": ["Budapest"],
                    "area_counties": ["Budapest", "Pest"],
                },
                {
                    "label": "d",
                    "group": "experience",
                    "action": "boost",
                    "field": "education_required",
                    "op": "in",
                    "value": ["none", "secondary"],
                },
            ]
        }
    )
    assert [p.match for p in prefs] == [
        FieldCheck("min_years_experience", ">=", 3),
        Languages(allowed=("hungarian", "english"), required_only=False),
        Area(
            settlements=("Budapest",),
            counties=("Budapest", "Pest"),
            include_remote=True,
        ),
        FieldCheck("education_required", "in", ("none", "secondary")),
    ]
    assert prefs[1].weight == 2
    assert prefs[2].negate


def test_unknown_key_rejected_with_label():
    with pytest.raises(PreferenceError) as exc:
        parse(SENIOR.replace('in = ["title"]', 'in = ["title"]\ntitel = "x"'))
    assert str(exc.value) == "preference 1 ('senior title'): unknown key 'titel'"


def test_unknown_top_level_key_rejected():
    with pytest.raises(PreferenceError, match="unknown top-level key 'preferences'"):
        parse_preferences({"preferences": []})


def test_empty_file_rejected():
    with pytest.raises(PreferenceError, match=r"no \[\[preference\]\] entries"):
        parse_preferences({})


def test_two_match_kinds_rejected():
    with pytest.raises(
        PreferenceError, match="exactly one match kind, found keywords and field"
    ):
        parse_preferences(
            one(
                keywords=["a"],
                **{"in": ["title"]},
                field="student_job",
                op="==",
                value=True,
            )
        )


def test_no_match_kind_rejected():
    with pytest.raises(PreferenceError, match="exactly one match kind, found none"):
        parse_preferences(one())


@pytest.mark.parametrize(
    "fields",
    [
        {"action": "boost", "on_card": True, "keywords": ["a"], "in": ["title"]},
        {"action": "hide", "on_card": True, "keywords": ["a"], "in": ["description"]},
        {
            "action": "hide",
            "on_card": True,
            "field": "student_job",
            "op": "==",
            "value": True,
        },
    ],
)
def test_on_card_requires_card_fields_and_hide(fields):
    with pytest.raises(PreferenceError, match="on_card"):
        parse_preferences(one(**fields))


def test_unknown_text_field_rejected():
    with pytest.raises(PreferenceError, match="unknown field 'titel' in 'in'"):
        parse_preferences(one(keywords=["a"], **{"in": ["titel"]}))


@pytest.mark.parametrize(
    "fields, message",
    [
        (
            {"field": "education_required", "op": "==", "value": "degre"},
            "value 'degre'",
        ),
        (
            {"field": "min_years_experience", "op": ">=", "value": "3"},
            "needs a whole number",
        ),
        ({"field": "student_job", "op": "==", "value": 1}, "needs true or false"),
        ({"field": "work_mode", "op": "in", "value": "remote"}, "needs a list"),
        ({"field": "work_mode", "op": ">=", "value": "remote"}, "op '>=' works only"),
        ({"field": "salary", "op": "==", "value": True}, "unknown field 'salary'"),
    ],
)
def test_field_check_values_validated(fields, message):
    with pytest.raises(PreferenceError, match=message):
        parse_preferences(one(**fields))


@pytest.mark.parametrize(
    "fields, message",
    [
        ({"group": "skills"}, "unknown group 'skills'"),
        ({"action": "promote"}, "unknown action 'promote'"),
        ({"weight": -1}, "weight must be a whole number >= 0"),
        ({"weight": True}, "weight must be a whole number >= 0"),
        ({"label": ""}, "label must not be empty"),
    ],
)
def test_common_keys_validated(fields, message):
    entry = {
        "label": "x",
        "group": "other",
        "action": "boost",
        "keywords": ["a"],
        "in": ["title"],
    }
    with pytest.raises(PreferenceError, match=message):
        parse_preferences({"preference": [{**entry, **fields}]})


def test_duplicate_label_rejected():
    with pytest.raises(PreferenceError, match="label already used by preference 1"):
        parse(SENIOR + SENIOR)


def test_match_json_round_trip():
    matches = [
        Keywords(
            terms=("biztonság*",),
            fields=("title", "description"),
            unless=("biztonsági őr*",),
            per_term=True,
        ),
        FieldCheck("education_required", "in", ("none", "secondary")),
        FieldCheck("min_years_experience", ">=", 3),
        FieldCheck("student_job", "==", True),
        Languages(allowed=("hungarian", "english"), required_only=False),
        Area(settlements=("Budapest",), counties=("Pest",), include_remote=False),
        AdAge(steps=(30, 90, 365)),
        RoleFamilies(("IT support / helpdesk", "network")),
        RoleFamilyOther(),
    ]
    for match in matches:
        assert match_from_json(match_to_json(match)) == match


def test_example_file_parses():
    prefs = example_preferences()
    labels = [p.label for p in prefs]
    assert len(prefs) >= 10
    assert len(labels) == len(set(labels))
    assert {"hide", "boost", "push_down"} == {p.action for p in prefs}


def test_replace_and_list_keep_order(db):
    pid = ensure_default_profile(db)
    prefs = example_preferences()
    assert replace_preferences(db, pid, prefs) == 0
    db.commit()
    stored = list_preferences(db, pid)
    assert [p.label for p in stored] == [p.label for p in prefs]
    assert [p.match for p in stored] == [p.match for p in prefs]
    assert all(p.id is not None for p in stored)
    assert replace_preferences(db, pid, parse(SENIOR)) == len(prefs)
    assert [p.label for p in list_preferences(db, pid)] == ["senior title"]


def test_import_invalid_file_leaves_db_unchanged(db, tmp_path):
    from job_finder.rank.prefs import load_preferences_file

    pid = ensure_default_profile(db)
    replace_preferences(db, pid, parse(SENIOR))
    db.commit()
    bad = tmp_path / "prefs.toml"
    bad.write_text(SENIOR.replace('action = "hide"', 'action = "hyde"'), "utf-8")
    with pytest.raises(PreferenceError):
        replace_preferences(db, pid, load_preferences_file(bad))
    assert [p.action for p in list_preferences(db, pid)] == ["hide"]


def test_broken_toml_names_the_file(tmp_path):
    from job_finder.rank.prefs import load_preferences_file

    bad = tmp_path / "prefs.toml"
    bad.write_text("[[preference]\n", "utf-8")
    with pytest.raises(PreferenceError, match="prefs.toml"):
        load_preferences_file(bad)


def test_set_enabled(db):
    pid = ensure_default_profile(db)
    replace_preferences(db, pid, parse(SENIOR))
    (pref,) = list_preferences(db, pid)
    assert pref.id is not None
    assert set_enabled(db, pid, pref.id, False)
    assert list_preferences(db, pid, enabled_only=True) == []
    assert not set_enabled(db, pid, 999, True)
    assert not set_enabled(db, pid + 1, pref.id, True)  # another account's id


def test_area_counties_suffix_removed():
    (pref,) = parse_preferences(
        one(action="hide", negate=True, area_counties=["Pest megye", "Budapest"])
    )
    assert isinstance(pref.match, Area)
    assert pref.match.counties == ("Pest", "Budapest")


FAMILIES_ENTRY = {
    "label": "my job type",
    "group": "job_type",
    "action": "boost",
    "weight": 3,
    "role_families": ["IT support / helpdesk", " network "],
}
OTHER_ENTRY = {
    "label": "other job type",
    "group": "job_type",
    "action": "push_down",
    "weight": 8,
    "role_family_other": True,
}


def test_parse_role_families_and_other():
    wanted, other = parse_preferences({"preference": [FAMILIES_ENTRY, OTHER_ENTRY]})
    assert wanted.match == RoleFamilies(("IT support / helpdesk", "network"))
    assert (wanted.action, wanted.weight) == ("boost", 3)
    assert other.match == RoleFamilyOther()
    assert (other.action, other.weight) == ("push_down", 8)


def test_second_role_families_entry_rejected():
    second = {**FAMILIES_ENTRY, "label": "more job types"}
    with pytest.raises(PreferenceError, match="only one role_families"):
        parse_preferences({"preference": [FAMILIES_ENTRY, second]})


def test_role_family_other_needs_role_families():
    with pytest.raises(PreferenceError, match="role_family_other needs"):
        parse_preferences({"preference": [OTHER_ENTRY]})


def test_role_family_other_must_be_true():
    entry = {**OTHER_ENTRY, "role_family_other": False}
    with pytest.raises(PreferenceError, match="role_family_other must be true"):
        parse_preferences({"preference": [FAMILIES_ENTRY, entry]})


@pytest.mark.parametrize(
    "families, message",
    [
        ([], "role_families must not be empty"),
        (["network", "Network"], "named twice"),
        (["network", "Other"], "'other' is the answer"),
        (["network", 3], "must be a list of strings"),
    ],
)
def test_role_family_names_validated(families, message):
    entry = {**FAMILIES_ENTRY, "role_families": families}
    with pytest.raises(PreferenceError, match=message):
        parse_preferences({"preference": [entry]})


def test_role_families_of_enabled_prefs():
    wanted, other = parse_preferences({"preference": [FAMILIES_ENTRY, OTHER_ENTRY]})
    assert role_families([wanted, other]) == ("IT support / helpdesk", "network")
    assert role_families([other]) == ()
    disabled = parse_preferences({"preference": [{**FAMILIES_ENTRY, "enabled": False}]})
    assert role_families(disabled) == ()


def test_example_file_has_role_families():
    prefs = example_preferences()
    assert role_families(prefs)
    assert any(isinstance(p.match, RoleFamilyOther) for p in prefs)


AGE_ENTRY = {
    "label": "old ad",
    "group": "other",
    "action": "push_down",
    "weight": 3,
    "older_than_days": [30, 90, 365],
}


def test_parse_ad_age():
    (pref,) = parse_preferences({"preference": [AGE_ENTRY]})
    assert pref.match == AdAge((30, 90, 365))
    assert (pref.action, pref.weight) == ("push_down", 3)


def test_ad_age_hide_with_one_step():
    entry = {**AGE_ENTRY, "action": "hide", "older_than_days": [730]}
    (pref,) = parse_preferences({"preference": [entry]})
    assert pref.match == AdAge((730,))


@pytest.mark.parametrize(
    "steps",
    [[], [90, 30], [30, 30], [0, 30], [-5], [30.5], ["30"], [True], "30"],
)
def test_ad_age_steps_validated(steps):
    entry = {**AGE_ENTRY, "older_than_days": steps}
    with pytest.raises(PreferenceError, match="older_than_days"):
        parse_preferences({"preference": [entry]})


@pytest.mark.parametrize(
    ("changes", "message"),
    [({"action": "boost"}, "boost"), ({"negate": True}, "negate")],
)
def test_ad_age_rejects_boost_and_negate(changes, message):
    entry = {**AGE_ENTRY, **changes}
    with pytest.raises(PreferenceError, match=message):
        parse_preferences({"preference": [entry]})


# Phase 9a: several accounts, one AI list of role families.


def _families(*names: str) -> list[Preference]:
    return [
        Preference(
            label="job types",
            group="job_type",
            match=RoleFamilies(names),
            action="boost",
            weight=2,
        )
    ]


def test_union_role_families():
    sets = [
        _families("it support", "soc"),
        [],
        _families("nursing", "it support"),
    ]
    assert union_role_families(sets) == ("it support", "nursing", "soc")
    assert union_role_families([]) == ()


def test_union_unchanged_by_account_without_families():
    mine = [_families("it support", "soc")]
    version = prompt_version_for(union_role_families(mine))
    assert prompt_version_for(union_role_families([*mine, []])) == version
    assert prompt_version_for(union_role_families([*mine, _families("nursing")])) != (
        version
    )


def test_enabled_preference_sets_one_per_account(db):
    from job_finder.db.accounts import add_account

    mine = ensure_default_profile(db)
    replace_preferences(db, mine, parse(SENIOR))
    add_account(db, "anna")
    sets = enabled_preference_sets(db)
    assert [[p.label for p in s] for s in sets] == [["senior title"], []]


# ---- clean_families(): the job types as typed in the app


def test_clean_families_trims_and_joins_spaces():
    assert clean_families(["  IT  support ", "network"]) == ("IT support", "network")


def test_clean_families_drops_a_repeat_in_any_case_keeping_the_first():
    assert clean_families(["network", "Network", "NETWORK "]) == ("network",)


def test_clean_families_drops_empty_ones_and_keeps_the_order():
    assert clean_families(["b", "", "  ", "a"]) == ("b", "a")


def test_clean_families_needs_one():
    with pytest.raises(PreferenceError):
        clean_families(["", "  "])
    with pytest.raises(PreferenceError):
        clean_families([])


def test_clean_families_at_most_max_families():
    names = [f"type {n}" for n in range(MAX_FAMILIES)]
    assert len(clean_families(names)) == MAX_FAMILIES
    with pytest.raises(PreferenceError):
        clean_families([*names, "one more"])


def test_clean_families_counts_after_dropping_repeats():
    names = [f"type {n}" for n in range(MAX_FAMILIES)]
    assert len(clean_families([*names, "TYPE 0"])) == MAX_FAMILIES


def test_clean_families_name_at_most_max_length():
    assert clean_families(["x" * MAX_FAMILY_LENGTH]) == ("x" * MAX_FAMILY_LENGTH,)
    with pytest.raises(PreferenceError):
        clean_families(["x" * (MAX_FAMILY_LENGTH + 1)])


def test_clean_families_length_counts_after_trimming():
    assert clean_families(["  " + "x" * MAX_FAMILY_LENGTH + "  "]) == (
        "x" * MAX_FAMILY_LENGTH,
    )


# ---- set_role_families(): the app's job types saved


def test_set_role_families_rewrites_only_the_list(db):
    pid = ensure_default_profile(db)
    replace_preferences(
        db, pid, parse_preferences({"preference": [FAMILIES_ENTRY, OTHER_ENTRY]})
    )
    assert set_role_families(db, pid, ("help desk", "network"))
    wanted, other = list_preferences(db, pid)
    assert wanted.match == RoleFamilies(("help desk", "network"))
    assert (wanted.label, wanted.action, wanted.weight) == ("my job type", "boost", 3)
    assert other.match == RoleFamilyOther()


def test_set_role_families_leaves_another_account_alone(db):
    from job_finder.db.accounts import add_account

    mine = ensure_default_profile(db)
    anna = add_account(db, "anna").id
    for pid in (mine, anna):
        replace_preferences(
            db, pid, parse_preferences({"preference": [FAMILIES_ENTRY]})
        )
    assert set_role_families(db, mine, ("help desk",))
    (theirs,) = list_preferences(db, anna)
    assert theirs.match == RoleFamilies(("IT support / helpdesk", "network"))


def test_set_role_families_without_the_rule(db):
    pid = ensure_default_profile(db)
    replace_preferences(db, pid, parse(SENIOR))
    assert not set_role_families(db, pid, ("help desk",))
    assert [p.label for p in list_preferences(db, pid)] == ["senior title"]


def test_set_role_families_changes_what_the_ai_reads(db):
    pid = ensure_default_profile(db)
    replace_preferences(db, pid, parse_preferences({"preference": [FAMILIES_ENTRY]}))
    before = prompt_version_for(families_read(db))
    set_role_families(db, pid, ("help desk",))
    assert families_read(db) == ("help desk",)
    assert prompt_version_for(families_read(db)) != before


# ---- the stored form, and ranking with the CV

from datetime import datetime

from factories import sample_contact, sample_cv

from job_finder.db import cv as cv_db
from job_finder.db.accounts import add_account
from job_finder.db.cv import CvLanguage
from job_finder.db.preferences import (
    account_cv,
    account_preferences,
    card_check_sets,
    get_form,
    save_form,
    set_filter_state,
)
from job_finder.rank.form import FilterForm, cv_preferences, form_preferences

FORM = FilterForm(job_types=("IT support",), level="junior", hide_titles=("senior",))
AT = datetime(2026, 11, 12, 9, 0)


def approve_cv(db, profile_id, language: CvLanguage = "hu"):
    cv_id = cv_db.save_draft(
        db,
        profile_id,
        language=language,
        origin="import",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=AT,
    )
    cv_db.approve(db, profile_id, cv_id, at=AT)


def labels(prefs):
    return [p.label for p in prefs]


def test_get_form_of_a_new_account_is_empty(db):
    pid = ensure_default_profile(db)
    assert get_form(db, pid) == (None, "empty")


def test_save_form_writes_json_state_and_rows(db):
    pid = ensure_default_profile(db)
    other = add_account(db, "anna").id
    replace_preferences(db, other, parse(SENIOR))
    replace_preferences(db, pid, parse(SENIOR))
    save_form(db, pid, FORM, "confirmed")
    assert get_form(db, pid) == (FORM, "confirmed")
    assert labels(list_preferences(db, pid)) == labels(form_preferences(FORM))
    assert labels(list_preferences(db, other)) == ["senior title"]
    assert get_form(db, other) == (None, "empty")


def test_set_filter_state_changes_only_the_state(db):
    pid = ensure_default_profile(db)
    save_form(db, pid, FORM, "filled")
    set_filter_state(db, pid, "confirmed")
    assert get_form(db, pid) == (FORM, "confirmed")


def test_account_preferences_without_a_form_is_the_enabled_rows(db):
    pid = ensure_default_profile(db)
    replace_preferences(db, pid, parse(SENIOR))
    approve_cv(db, pid)
    assert labels(account_preferences(db, pid)) == ["senior title"]


def test_account_preferences_form_without_cv_is_just_the_rows(db):
    pid = ensure_default_profile(db)
    save_form(db, pid, FORM, "confirmed")
    assert labels(account_preferences(db, pid)) == labels(form_preferences(FORM))


def test_account_preferences_adds_the_cv_rules(db):
    pid = ensure_default_profile(db)
    save_form(db, pid, FORM, "confirmed")
    approve_cv(db, pid)
    cv = account_cv(db, pid)
    assert cv is not None
    assert labels(account_preferences(db, pid)) == labels(
        form_preferences(FORM)
    ) + labels(cv_preferences(cv))


def test_account_preferences_ignores_another_accounts_cv(db):
    pid = ensure_default_profile(db)
    other = add_account(db, "anna").id
    save_form(db, pid, FORM, "confirmed")
    approve_cv(db, other)
    assert labels(account_preferences(db, pid)) == labels(form_preferences(FORM))


def test_account_cv_needs_an_approval_and_prefers_hungarian(db):
    pid = ensure_default_profile(db)
    assert account_cv(db, pid) is None
    cv_db.save_draft(
        db,
        pid,
        language="hu",
        origin="import",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=AT,
    )
    assert account_cv(db, pid) is None  # a draft is not approved
    english = sample_cv().model_copy(update={"goal": "English goal"})
    en_id = cv_db.save_draft(
        db,
        pid,
        language="en",
        origin="translation",
        cv=english,
        contact=sample_contact(),
        unsure=[],
        at=AT,
    )
    cv_db.approve(db, pid, en_id, at=AT)
    found = account_cv(db, pid)
    assert found is not None and found.goal == "English goal"
    approve_cv(db, pid, "hu")
    found = account_cv(db, pid)
    assert found is not None and found.goal != "English goal"


def test_card_check_sets_only_confirmed_accounts(db):
    mine = ensure_default_profile(db)
    filled = add_account(db, "anna").id
    confirmed = add_account(db, "bela").id
    save_form(db, mine, FORM, "empty")
    save_form(db, filled, FORM, "filled")
    save_form(db, confirmed, FORM, "confirmed")
    approve_cv(db, confirmed)
    sets = card_check_sets(db)
    assert len(sets) == 1
    assert labels(sets[0]) == labels(account_preferences(db, confirmed))
    assert len(enabled_preference_sets(db)) == 3


def approve_cv_with_skills(db, profile_id, skills):
    cv = sample_cv().model_copy(update={"skills": skills})
    cv_id = cv_db.save_draft(
        db,
        profile_id,
        language="hu",
        origin="import",
        cv=cv,
        contact=sample_contact(),
        unsure=[],
        at=AT,
    )
    cv_db.approve(db, profile_id, cv_id, at=AT)


def test_a_too_long_cv_skill_does_not_break_the_rules_or_the_card_checks(db):
    from job_finder.cv.model import Skill

    pid = ensure_default_profile(db)
    save_form(db, pid, FORM, "confirmed")
    approve_cv_with_skills(
        db,
        pid,
        [
            Skill(name="Linux", level=None),
            Skill(name="Office " + "haladó " * 15, level=None),
        ],
    )
    prefs = account_preferences(db, pid)
    assert "skills" in " ".join(labels(prefs)).lower() or len(prefs) > len(
        form_preferences(FORM)
    )
    assert len(card_check_sets(db)) == 1


def test_usage_lists_every_text_field():
    # docs/usage.md names the fields a keyword rule's `in` takes; a new one goes there too.
    from pathlib import Path
    from typing import get_args

    from job_finder.rank.prefs import TextField

    usage = (Path(__file__).parent.parent / "docs" / "usage.md").read_text("utf-8")
    sentence = usage.split("fields for `in`:", 1)[1].split(".", 1)[0]
    listed = {name.strip() for name in sentence.replace("\n", " ").split(",")}
    assert listed == set(get_args(TextField))
