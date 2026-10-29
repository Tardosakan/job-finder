"""Adapters found by name, and which of them `sources.toml` turns on.

An adapter is any module in `job_finder.sources` with a module-level `ADAPTER`. Nothing
else imports adapter modules, so deleting one (for a public repo, say) leaves a working app.
"""

import importlib
import pkgutil
import re
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from job_finder.http import PoliteFetcher
from job_finder.sources.base import AlertParser, ApplyParser, Collector, Terms
from job_finder.sources.places import DEFAULT_RULE, PlaceRule


@dataclass(frozen=True)
class AdapterSpec:
    name: str  # the `source` column of postings and saved searches; the TOML table name
    display_name: str
    terms: Terms
    build: Callable[[PoliteFetcher, Mapping[str, Any]], Collector]
    # The keys its [sources.<name>] table may hold besides `enabled`.
    settings: frozenset[str] = field(default_factory=frozenset)


class SourceConfigError(ValueError):
    """`sources.toml` is unreadable or names something that does not exist."""


# An adapter with this setting reads job boards; its boards come from the profiles.
BOARDS = "boards"


@dataclass(frozen=True, order=True)
class Board:
    ats: str  # the adapter's name
    board: str  # the company's board name on that ATS
    company: str | None  # shown instead of the feed's own company name


@dataclass(frozen=True)
class ProfileConfig:
    name: str  # as in the DB's profiles table
    rule: PlaceRule  # where its person wants to work
    follow: tuple[Board, ...]
    # The address its site emails application confirmations to (lower case).
    email: str | None = None


@dataclass(frozen=True)
class SourceConfig:
    sources: dict[str, dict[str, Any]]  # enabled adapter name -> its build settings
    profiles: dict[str, ProfileConfig]  # empty: no [profiles.*], the defaults apply


def available(package: str = "job_finder.sources") -> dict[str, AdapterSpec]:
    found: dict[str, AdapterSpec] = {}
    for module in pkgutil.iter_modules(importlib.import_module(package).__path__):
        spec = getattr(
            importlib.import_module(f"{package}.{module.name}"), "ADAPTER", None
        )
        if not isinstance(spec, AdapterSpec):
            continue
        if spec.name in found:
            raise ValueError(f"two adapters are named {spec.name!r}")
        found[spec.name] = spec
    return found


def alert_parsers(package: str = "job_finder.sources") -> list[AlertParser]:
    """Every module's ALERT_PARSER: how the email adapter reads each site's alerts."""
    return _module_values(package, "ALERT_PARSER", AlertParser)


def apply_parsers(package: str = "job_finder.sources") -> list[ApplyParser]:
    """Every module's APPLY_PARSER: how the email adapter reads application confirmations."""
    return _module_values(package, "APPLY_PARSER", ApplyParser)


def _module_values[T](package: str, name: str, kind: type[T]) -> list[T]:
    found: list[T] = []
    for module in pkgutil.iter_modules(importlib.import_module(package).__path__):
        value = getattr(importlib.import_module(f"{package}.{module.name}"), name, None)
        if isinstance(value, kind):
            found.append(value)
    return found


def load_source_config(
    path: Path, specs: Mapping[str, AdapterSpec]
) -> dict[str, dict[str, Any]]:
    """Enabled adapter name -> its settings. A missing file turns everything off."""
    return load_config(path, specs).sources


def load_config(path: Path, specs: Mapping[str, AdapterSpec]) -> SourceConfig:
    """The adapters to run and the profiles' places and boards. No file: nothing runs."""
    if not path.exists():
        return SourceConfig({}, {})
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise SourceConfigError(f"{path.name}: {exc}") from exc
    extra = set(data) - {"sources", "profiles"}
    if extra:
        raise SourceConfigError(
            f"{path.name}: unknown top-level key(s) {sorted(extra)};"
            " use [sources.<name>] or [profiles.<name>]"
        )
    profiles = _profiles(path.name, data.get("profiles", {}), specs)
    # One entry per board, read once; a company name given by any profile is kept.
    followed: dict[str, dict[str, Board]] = {}
    for profile in profiles.values():
        for board in profile.follow:
            known = followed.setdefault(board.ats, {}).get(board.board)
            if known is None or known.company is None:
                followed[board.ats][board.board] = board
    tables = data.get("sources", {})
    if not isinstance(tables, dict):
        raise SourceConfigError(f"{path.name}: sources must be a table")
    enabled: dict[str, dict[str, Any]] = {}
    for name, table in tables.items():
        spec = specs.get(name)
        if spec is None:
            raise SourceConfigError(
                f"{path.name}: no adapter named {name!r} (known: {sorted(specs)})"
            )
        if not isinstance(table, dict):
            raise SourceConfigError(f"{path.name}: sources.{name} must be a table")
        settings = dict(table)
        on = settings.pop("enabled", not spec.terms.forbidden)
        if not isinstance(on, bool):
            raise SourceConfigError(
                f"{path.name}: sources.{name}.enabled must be true or false"
            )
        if BOARDS in settings:
            raise SourceConfigError(
                f"{path.name}: sources.{name}.{BOARDS}: boards go under"
                f" [profiles.<name>.follow] as {name} = [...]"
            )
        unknown = set(settings) - spec.settings
        if unknown:
            raise SourceConfigError(
                f"{path.name}: sources.{name} has unknown setting(s) {sorted(unknown)}"
            )
        if on:
            enabled[name] = settings
        else:
            followed.pop(name, None)
    # Following a board turns its adapter on; only `enabled = false` turns it off.
    # A forbidden one still needs its own `enabled = true`.
    for name, boards in followed.items():
        if specs[name].terms.forbidden and name not in enabled:
            continue
        enabled.setdefault(name, {})[BOARDS] = tuple(sorted(boards.values()))
    return SourceConfig(enabled, profiles)


_PROFILE_KEYS = {"countries", "remote_regions", "follow", "email"}
_COUNTRY = re.compile(r"[A-Z]{2}")


def _profiles(
    file: str, tables: object, specs: Mapping[str, AdapterSpec]
) -> dict[str, ProfileConfig]:
    if not isinstance(tables, dict):
        raise SourceConfigError(f"{file}: profiles must be a table")
    profiles: dict[str, ProfileConfig] = {}
    for name, table in tables.items():
        where = f"{file}: profiles.{name}"
        if not isinstance(table, dict):
            raise SourceConfigError(f"{where} must be a table")
        unknown = set(table) - _PROFILE_KEYS
        if unknown:
            raise SourceConfigError(f"{where} has unknown key(s) {sorted(unknown)}")
        countries = _strings(where, "countries", table, sorted(DEFAULT_RULE.countries))
        bad = [c for c in countries if not _COUNTRY.fullmatch(c)]
        if bad:
            raise SourceConfigError(
                f'{where}.countries: {bad} are not two-letter ISO codes like "HU"'
            )
        regions = _strings(where, "remote_regions", table, DEFAULT_RULE.remote_regions)
        rule = PlaceRule(frozenset(countries), tuple(regions))
        email = _email(where, table.get("email"))
        owner = next(
            (p.name for p in profiles.values() if email and p.email == email), None
        )
        if owner is not None:
            raise SourceConfigError(
                f"{where}.email {email!r} is also profiles.{owner}'s"
            )
        profiles[name] = ProfileConfig(
            name, rule, _follow(where, table.get("follow", {}), specs), email
        )
    return profiles


def _email(where: str, value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or "@" not in value:
        raise SourceConfigError(
            f'{where}.email must be an address like "you@example.com"'
        )
    return value.strip().lower()


def _strings(
    where: str, key: str, table: dict[str, Any], default: Sequence[str]
) -> list[str]:
    value = table.get(key, list(default))
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise SourceConfigError(f"{where}.{key} must be a list of strings")
    return value


def _follow(
    where: str, follow: object, specs: Mapping[str, AdapterSpec]
) -> tuple[Board, ...]:
    if not isinstance(follow, dict):
        raise SourceConfigError(f"{where}.follow must be a table")
    boards: list[Board] = []
    for ats, entries in follow.items():
        spec = specs.get(ats)
        if spec is None or BOARDS not in spec.settings:
            known = sorted(n for n, s in specs.items() if BOARDS in s.settings)
            raise SourceConfigError(
                f"{where}.follow: {ats!r} is not a job-board source (known: {known})"
            )
        if not isinstance(entries, list):
            raise SourceConfigError(f"{where}.follow.{ats} must be a list of boards")
        for entry in entries:
            boards.append(_board(f"{where}.follow.{ats}", ats, entry))
    return tuple(boards)


def _board(where: str, ats: str, entry: object) -> Board:
    if isinstance(entry, str) and entry:
        return Board(ats, entry, None)
    if isinstance(entry, dict) and set(entry) <= {"board", "company"}:
        board, company = entry.get("board"), entry.get("company")
        if isinstance(board, str) and board and isinstance(company, str | None):
            return Board(ats, board, company or None)
    raise SourceConfigError(
        f'{where}: {entry!r} is not a board: use "name" or'
        ' { board = "name", company = "Shown name" }'
    )
