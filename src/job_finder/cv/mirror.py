"""An edit in one approved CV, made in the other language too (Android step 15).

Copied fields (names, dates, levels, contact details) are written into the other CV at
once; translated fields (titles, tasks, the summary) go to the worker as a cv_mirror
request. The split is cv_translate's (checks.py).
"""

from dataclasses import dataclass
from typing import cast

from job_finder.cv.checks import _KEPT, _cefr
from job_finder.cv.model import MasterCV
from job_finder.cv.paths import get_at, set_at

type Value = str | list[str] | bool | None


@dataclass(frozen=True)
class Change:
    """One translated field to mirror: its new source value, and the target's value
    when queued (the worker writes it only while the target still holds that)."""

    path: str  # a leaf, e.g. "experience[1].title"
    value: Value
    was: Value
    # The target item's copied fields when queued: an empty `was` alone can't tell the
    # item from another that moved into its path.
    item: dict[str, object] | None = None


def is_copied(path: str, value: object) -> bool:
    """Is this CV field copied as it is into the other language (True), or translated
    (False)? path is like "experience[1].employer" or "contact.email"; value is the
    field's new value (a language level is copied only when it is a CEFR level like
    "C1"). The split is cv_translate's: checks.py's _KEPT and _cefr()."""
    section = path.split("[")[0].split(".")[0]
    field = path.split(".")[-1]
    if section == "contact":
        return True
    if section == "languages" and field == "level":
        return isinstance(value, str) and _cefr(value)
    return "." in path and field in _KEPT.get(section, ())


def item_path(path: str) -> str | None:
    """The item a leaf belongs to ("experience[1]"); None for goal."""
    return path.rsplit(".", 1)[0] if "." in path else None


def copied_fields(cv: MasterCV, item: str) -> dict[str, object]:
    """An item's copied fields: what pairs it with its twin in the other language."""
    found = get_at(cv, item)
    assert isinstance(found, dict)
    return {k: v for k, v in found.items() if is_copied(f"{item}.{k}", v)}


def aligned(a: MasterCV, b: MasterCV) -> bool:
    """Do the two languages pair item for item: the same number of items in each list,
    and the same copied fields (names, dates) at each index? Edits mirror by index, so
    only then."""
    for name, value in a:
        if not isinstance(value, list):
            continue
        other = getattr(b, name)
        if len(other) != len(value):
            return False
        for i in range(len(value)):
            if copied_fields(a, f"{name}[{i}]") != copied_fields(b, f"{name}[{i}]"):
                return False
    return True


def split_edit(
    before: MasterCV | None, after: MasterCV, target: MasterCV, item: str
) -> tuple[MasterCV, list[Change]]:
    """The leaf fields under `item` ("experience[1]", or "goal") that differ between
    before and after: copied ones are written into target (returned); translated ones
    come back as Changes (value from after, was from target). before None is a new
    item (add_item): every filled field counts as changed."""
    new = get_at(after, item)
    leaves = (
        [(f"{item}.{name}", value) for name, value in new.items()]
        if isinstance(new, dict)
        else [(item, new)]
    )
    changes: list[Change] = []
    for path, found in leaves:
        value = cast(Value, found)  # a leaf of a MasterCV holds one of these
        if before is None:
            if value in (None, "", []):
                continue
        elif get_at(before, path) == value:
            continue
        if is_copied(path, value):
            target = set_at(target, path, value)
        else:
            changes.append(Change(path, value, cast(Value, get_at(target, path))))
    return target, changes
