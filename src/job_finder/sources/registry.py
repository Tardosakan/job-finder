"""Adapters found by name, and which of them `sources.toml` turns on.

An adapter is any module in `job_finder.sources` with a module-level `ADAPTER`. Nothing
else imports adapter modules, so deleting one (for a public repo, say) leaves a working app.
"""

import importlib
import pkgutil
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from job_finder.http import PoliteFetcher
from job_finder.sources.base import AlertParser, Collector, Terms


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
    found: list[AlertParser] = []
    for module in pkgutil.iter_modules(importlib.import_module(package).__path__):
        parser = getattr(
            importlib.import_module(f"{package}.{module.name}"), "ALERT_PARSER", None
        )
        if isinstance(parser, AlertParser):
            found.append(parser)
    return found


def load_source_config(
    path: Path, specs: Mapping[str, AdapterSpec]
) -> dict[str, dict[str, Any]]:
    """Enabled adapter name -> its settings. A missing file turns everything off."""
    if not path.exists():
        return {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise SourceConfigError(f"{path.name}: {exc}") from exc
    extra = set(data) - {"sources"}
    if extra:
        raise SourceConfigError(
            f"{path.name}: unknown top-level key(s) {sorted(extra)}; use [sources.<name>]"
        )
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
        unknown = set(settings) - spec.settings
        if unknown:
            raise SourceConfigError(
                f"{path.name}: sources.{name} has unknown setting(s) {sorted(unknown)}"
            )
        if on:
            enabled[name] = settings
    return enabled
