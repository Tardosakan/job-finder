"""Preferences: what the user wants hidden, pushed down or boosted, read from TOML."""

import json
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib.resources.abc import Traversable
from itertools import pairwise
from pathlib import Path
from typing import Any, Literal, get_args

from job_finder.extract.facts import Education, WorkMode, normalise_county

Action = Literal["hide", "push_down", "boost"]
Group = Literal[
    "location",
    "experience",
    "language",
    "job_type",
    "category",
    "skill",
    "salary",
    "other",
]
TextField = Literal[
    "title", "company", "categories", "tags", "card", "description",
    "skills_required", "skills_preferred", "key_tasks", "job_type",
    "qualifications_required", "qualifications_preferred",
]  # fmt: skip
FactField = Literal[
    "min_years_experience", "entry_level_ok", "student_job", "education_required",
    "education_preferred", "work_mode", "salary_shown", "place_unclear",
]  # fmt: skip
Op = Literal["==", "!=", ">=", "<=", "in"]

# Fields a job card shows unambiguously: safe for hiding before the ad is fetched.
CARD_FIELDS: frozenset[str] = frozenset({"title", "company", "categories"})

# Allowed values per fact field: int, bool, or one of a fixed set of words.
_FIELD_VALUES: dict[str, type | tuple[str, ...]] = {
    "min_years_experience": int,
    "entry_level_ok": bool,
    "student_job": bool,
    "salary_shown": bool,
    "place_unclear": bool,  # remote, region not stated (the posting's mark, not a fact)
    "education_required": get_args(Education),
    "education_preferred": get_args(Education),
    "work_mode": get_args(WorkMode),
}


@dataclass(frozen=True)
class Keywords:
    terms: tuple[str, ...]
    fields: tuple[TextField, ...]
    unless: tuple[str, ...] = ()
    per_term: bool = False  # weight counts once per term found


@dataclass(frozen=True)
class FieldCheck:
    field: FactField
    op: Op
    value: str | int | bool | tuple[str, ...]


@dataclass(frozen=True)
class Languages:
    """Matches when the ad names a language outside `allowed`."""

    allowed: tuple[str, ...]
    required_only: bool = True


@dataclass(frozen=True)
class Area:
    settlements: tuple[str, ...] = ()
    counties: tuple[str, ...] = ()
    include_remote: bool = True


@dataclass(frozen=True)
class RoleFamilies:
    """Matches when the AI put the job in one of these families (the profile's list).

    The names are the user's own words: any field, never a list in code.
    """

    families: tuple[str, ...]


@dataclass(frozen=True)
class RoleFamilyOther:
    """Matches when the AI found none of the profile's role families fits the job."""


@dataclass(frozen=True)
class AdAge:
    """Matches an ad older than the first step; each step passed counts once more.

    steps: days, ascending ("older than" is strict: day 30 passes no 30-day step).
    """

    steps: tuple[int, ...]


@dataclass(frozen=True)
class MyJobs:
    """Matches an ad that is one of these list jobs (`job_finder.jobs` ids): its title or
    the AI's job title holds one of a job's names. Built live from the account's picked
    jobs, never stored."""

    jobs: tuple[str, ...]


@dataclass(frozen=True)
class NotMyJobs:
    """Matches an ad that is none of these list jobs and that none of their search
    keywords found (one they did find is FoundNotMyJobs)."""

    jobs: tuple[str, ...]


@dataclass(frozen=True)
class FoundNotMyJobs:
    """Matches an ad that one of these list jobs' search keywords found but that is none
    of the jobs: profession.hu's search is loose ("műszerész" finds body repairers)."""

    jobs: tuple[str, ...]


Match = (
    Keywords
    | FieldCheck
    | Languages
    | Area
    | RoleFamilies
    | RoleFamilyOther
    | AdAge
    | MyJobs
    | NotMyJobs
    | FoundNotMyJobs
)


@dataclass(frozen=True)
class Preference:
    label: str
    group: Group
    match: Match
    action: Action
    weight: int
    negate: bool = False
    on_card: bool = False
    enabled: bool = True
    id: int | None = None


class PreferenceError(ValueError):
    """A preference file or entry that cannot be used; nothing is stored."""


_COMMON_KEYS = {"label", "group", "action", "weight", "negate", "on_card", "enabled"}
_KIND_KEYS = {
    "keywords": {"keywords", "in", "unless", "per_term"},
    "field": {"field", "op", "value"},
    "languages": {"languages_allowed", "required_only"},
    "area": {"area_settlements", "area_counties", "include_remote"},
    "role_families": {"role_families"},
    "role_family_other": {"role_family_other"},
    "ad_age": {"older_than_days"},
}


def load_preferences_file(path: Path | Traversable) -> list[Preference]:
    try:
        data = tomllib.loads(path.read_text("utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise PreferenceError(f"{path.name}: {exc}") from exc
    return parse_preferences(data)


def parse_preferences(data: Mapping[str, Any]) -> list[Preference]:
    """All entries of a parsed file, or PreferenceError on the first problem."""
    for key in data:
        if key != "preference":
            raise PreferenceError(f"unknown top-level key {key!r}")
    entries = data.get("preference") or []
    if not entries:
        raise PreferenceError("no [[preference]] entries")
    prefs: list[Preference] = []
    seen: dict[str, int] = {}
    for number, entry in enumerate(entries, start=1):
        label = entry.get("label")
        where = f"preference {number}" + (f" ({label!r})" if label else "")
        try:
            pref = _parse_entry(entry)
        except PreferenceError as exc:
            raise PreferenceError(f"{where}: {exc}") from None
        if pref.label in seen:
            raise PreferenceError(
                f"{where}: label already used by preference {seen[pref.label]}"
            )
        seen[pref.label] = number
        prefs.append(pref)
    lists = [p for p in prefs if isinstance(p.match, RoleFamilies)]
    if len(lists) > 1:
        raise PreferenceError(
            f"only one role_families entry per profile, found {len(lists)}"
            f" ({', '.join(repr(p.label) for p in lists)})"
        )
    if not lists and any(isinstance(p.match, RoleFamilyOther) for p in prefs):
        raise PreferenceError("role_family_other needs a role_families entry")
    return prefs


def role_families(prefs: Sequence[Preference]) -> tuple[str, ...]:
    """The enabled role_families list, () if there is none: what the AI chooses from."""
    for pref in prefs:
        if pref.enabled and isinstance(pref.match, RoleFamilies):
            return pref.match.families
    return ()


def union_role_families(
    pref_sets: Sequence[Sequence[Preference]],
) -> tuple[str, ...]:
    """Every account's role families, each once and sorted: the one list the AI reads
    each ad against, since an ad is read once for all accounts."""
    return tuple(sorted({f for prefs in pref_sets for f in role_families(prefs)}))


MAX_FAMILIES = 12
MAX_FAMILY_LENGTH = 60


def tidy_words(raw: Sequence[str], max_length: int, what: str) -> list[str]:
    """Spaces trimmed and runs made one, empty ones dropped, a repeat (any case) dropped
    keeping the first, in order. PreferenceError when one is over max_length."""
    kept: list[str] = []
    seen: set[str] = set()
    for name in raw:
        name = " ".join(name.split())
        if not name or name.lower() in seen:
            continue
        if len(name) > max_length:
            raise PreferenceError(
                f"{what} is at most {max_length} characters: {name!r}"
            )
        seen.add(name.lower())
        kept.append(name)
    return kept


def clean_families(raw: Sequence[str]) -> tuple[str, ...]:
    """The job types as typed in the app, tidied: spaces trimmed and runs of spaces made
    one, empty ones dropped, a repeat (same words, any case) dropped, keeping the first,
    in the order given. PreferenceError when none is left, more than MAX_FAMILIES, or one
    is longer than MAX_FAMILY_LENGTH."""
    kept = tidy_words(raw, MAX_FAMILY_LENGTH, "a job type")
    if not kept:
        raise PreferenceError("at least one job type")
    if len(kept) > MAX_FAMILIES:
        raise PreferenceError(f"at most {MAX_FAMILIES} job types")
    return tuple(kept)


def _parse_entry(entry: Mapping[str, Any]) -> Preference:
    for key in entry:
        if key not in _COMMON_KEYS and not any(key in k for k in _KIND_KEYS.values()):
            raise PreferenceError(f"unknown key {key!r}")
    label = entry.get("label")
    if not isinstance(label, str) or not label.strip():
        raise PreferenceError("label must not be empty")
    group = _choice(entry.get("group"), Group, "group")
    action = _choice(entry.get("action"), Action, "action")
    weight = entry.get("weight", 1)
    if not isinstance(weight, int) or isinstance(weight, bool) or weight < 0:
        raise PreferenceError("weight must be a whole number >= 0")

    kinds = [kind for kind, keys in _KIND_KEYS.items() if keys & entry.keys()]
    if len(kinds) != 1:
        found = " and ".join(kinds) or "none"
        raise PreferenceError(f"needs exactly one match kind, found {found}")
    match = _MATCH_PARSERS[kinds[0]](entry)

    on_card = _flag(entry, "on_card", False)
    if on_card and not (
        action == "hide"
        and isinstance(match, Keywords)
        and set(match.fields) <= CARD_FIELDS
    ):
        raise PreferenceError(
            'on_card needs action = "hide" and keywords only in title, company'
            " or categories"
        )
    negate = _flag(entry, "negate", False)
    if isinstance(match, AdAge) and (action == "boost" or negate):
        raise PreferenceError(
            "older_than_days works only with push_down or hide, without negate"
            " (an old ad is never a boost)"
        )
    return Preference(
        label=label.strip(),
        group=group,
        match=match,
        action=action,
        weight=weight,
        negate=negate,
        on_card=on_card,
        enabled=_flag(entry, "enabled", True),
    )


def _keywords(entry: Mapping[str, Any]) -> Keywords:
    terms = _words(entry, "keywords")
    if not terms:
        raise PreferenceError("keywords must not be empty")
    fields = _words(entry, "in")
    if not fields:
        raise PreferenceError("keywords need 'in' (where to look)")
    for name in fields:
        _choice(name, TextField, "field", where="in 'in'")
    return Keywords(
        terms=terms,
        fields=fields,  # pyright: ignore[reportArgumentType]  # checked above
        unless=_words(entry, "unless"),
        per_term=_flag(entry, "per_term", False),
    )


def _field_check(entry: Mapping[str, Any]) -> FieldCheck:
    field = _choice(entry.get("field"), FactField, "field")
    op = _choice(entry.get("op"), Op, "op")
    value: Any = entry.get("value")  # validated by _check_value below
    allowed = _FIELD_VALUES[field]
    if op in (">=", "<=") and allowed is not int:
        raise PreferenceError(f"op {op!r} works only with min_years_experience")
    if op == "in":
        if not isinstance(value, list) or not value:
            raise PreferenceError("op 'in' needs a list of values")
        for item in value:
            _check_value(field, allowed, item)
        return FieldCheck(field, op, tuple(value))
    _check_value(field, allowed, value)
    return FieldCheck(field, op, value)


def _check_value(field: str, allowed: type | tuple[str, ...], value: Any) -> None:
    if allowed is int:
        if not isinstance(value, int) or isinstance(value, bool):
            raise PreferenceError(f"{field} needs a whole number")
    elif allowed is bool:
        if not isinstance(value, bool):
            raise PreferenceError(f"{field} needs true or false")
    elif isinstance(allowed, tuple) and value not in allowed:
        raise PreferenceError(
            f"{field}: value {value!r} is not one of {', '.join(allowed)}"
        )


def _languages(entry: Mapping[str, Any]) -> Languages:
    allowed = tuple(name.casefold() for name in _words(entry, "languages_allowed"))
    if not allowed:
        raise PreferenceError("languages_allowed must not be empty")
    return Languages(allowed, _flag(entry, "required_only", True))


def _area(entry: Mapping[str, Any]) -> Area:
    settlements = _words(entry, "area_settlements")
    counties = tuple(normalise_county(c) for c in _words(entry, "area_counties"))
    if not settlements and not counties:
        raise PreferenceError("an area needs area_settlements or area_counties")
    return Area(settlements, counties, _flag(entry, "include_remote", True))


def _role_families(entry: Mapping[str, Any]) -> RoleFamilies:
    families = _words(entry, "role_families")
    if not families:
        raise PreferenceError("role_families must not be empty")
    seen: set[str] = set()
    for name in families:
        folded = name.casefold()
        if folded == "other":
            raise PreferenceError(
                "role_families: 'other' is the answer for jobs outside the list,"
                " not a family"
            )
        if folded in seen:
            raise PreferenceError(f"role_families: {name!r} named twice")
        seen.add(folded)
    return RoleFamilies(families)


def _role_family_other(entry: Mapping[str, Any]) -> RoleFamilyOther:
    if entry.get("role_family_other") is not True:
        raise PreferenceError("role_family_other must be true")
    return RoleFamilyOther()


def _ad_age(entry: Mapping[str, Any]) -> AdAge:
    steps = entry.get("older_than_days")
    if (
        not isinstance(steps, list)
        or not steps
        or not all(isinstance(d, int) and not isinstance(d, bool) for d in steps)
    ):
        raise PreferenceError("older_than_days must be a list of whole numbers (days)")
    if steps[0] <= 0 or any(a >= b for a, b in pairwise(steps)):
        raise PreferenceError(
            "older_than_days must be above 0, each step bigger than the one before"
        )
    return AdAge(tuple(steps))


_MATCH_PARSERS = {
    "keywords": _keywords,
    "field": _field_check,
    "languages": _languages,
    "area": _area,
    "role_families": _role_families,
    "role_family_other": _role_family_other,
    "ad_age": _ad_age,
}


def _choice(value: Any, options: Any, name: str, *, where: str = "") -> Any:
    if value not in get_args(options):
        suffix = f" {where}" if where else ""
        raise PreferenceError(f"unknown {name} {value!r}{suffix}")
    return value


def _words(entry: Mapping[str, Any], key: str) -> tuple[str, ...]:
    value = entry.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise PreferenceError(f"{key} must be a list of strings")
    return tuple(word for v in value if (word := " ".join(v.split())))


def _flag(entry: Mapping[str, Any], key: str, default: bool) -> bool:
    value = entry.get(key, default)
    if not isinstance(value, bool):
        raise PreferenceError(f"{key} must be true or false")
    return value


def match_to_json(match: Match) -> str:
    kind = {
        Keywords: "keywords",
        FieldCheck: "field",
        Languages: "languages",
        Area: "area",
        RoleFamilies: "role_families",
        RoleFamilyOther: "role_family_other",
        AdAge: "ad_age",
        MyJobs: "my_jobs",
        NotMyJobs: "not_my_jobs",
        FoundNotMyJobs: "found_not_my_jobs",
    }
    fields = {
        name: list(value) if isinstance(value, tuple) else value
        for name, value in vars(match).items()
    }
    return json.dumps({"kind": kind[type(match)], **fields}, ensure_ascii=False)


def match_from_json(text: str) -> Match:
    data = json.loads(text)
    kind = data.pop("kind")
    data = {k: tuple(v) if isinstance(v, list) else v for k, v in data.items()}
    cls = {
        "keywords": Keywords,
        "field": FieldCheck,
        "languages": Languages,
        "area": Area,
        "role_families": RoleFamilies,
        "role_family_other": RoleFamilyOther,
        "ad_age": AdAge,
        "my_jobs": MyJobs,
        "not_my_jobs": NotMyJobs,
        "found_not_my_jobs": FoundNotMyJobs,
    }
    return cls[kind](**data)
