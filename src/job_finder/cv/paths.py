"""Read and change one field of a CV (master or tailored) by its path, e.g. experience[1].end."""

import re
from collections.abc import Sequence

import pydantic
from pydantic import BaseModel

_STEP = re.compile(r"([a-z_]+)(?:\[(\d+)\])?")
_ITEM = re.compile(r"^(.*)\[(\d+)\]$")


class BadPath(ValueError):
    """The path names no field, or the new value doesn't fit it."""


def _steps(path: str) -> list[str | int]:
    steps: list[str | int] = []
    for part in path.split("."):
        match = _STEP.fullmatch(part)
        if not match:
            raise BadPath(f"no field {path!r}")
        steps.append(match.group(1))
        if match.group(2) is not None:
            steps.append(int(match.group(2)))
    return steps


def _walk(data: object, steps: Sequence[str | int], path: str) -> object:
    for step in steps:
        # Two branches, one per container type, so the type checker follows each.
        if isinstance(step, int) and isinstance(data, list) and step < len(data):  # noqa: SIM114
            data = data[step]
        elif isinstance(step, str) and isinstance(data, dict) and step in data:
            data = data[step]
        else:
            raise BadPath(f"no field {path!r}")
    return data


def get_at(cv: BaseModel, path: str) -> object:
    return _walk(cv.model_dump(), _steps(path), path)


def set_at[M: BaseModel](cv: M, path: str, value: str | list[str] | bool | None) -> M:
    """A new CV with the field changed; "" clears it (null)."""
    steps = _steps(path)
    data = cv.model_dump()
    parent = _walk(data, steps[:-1], path)
    last = steps[-1]
    if isinstance(last, int) or not isinstance(parent, dict) or last not in parent:
        raise BadPath(f"no field {path!r}")
    if isinstance(parent[last], (dict, list)) and not isinstance(value, list):
        raise BadPath(f"{path!r} is not a single value")
    parent[last] = None if value == "" else value
    return _validated(type(cv), data)


def remove_at[M: BaseModel](cv: M, path: str) -> M:
    """A new CV without one list item (projects[1])."""
    steps = _steps(path)
    if not isinstance(steps[-1], int):
        raise BadPath(f"{path!r} is not a list item")
    data = cv.model_dump()
    items = _walk(data, steps[:-1], path)
    if not isinstance(items, list) or steps[-1] >= len(items):
        raise BadPath(f"no field {path!r}")
    del items[steps[-1]]
    return _validated(type(cv), data)


def valid_paths(cv: BaseModel, paths: Sequence[str]) -> list[str]:
    """The paths that name a field of this CV, in their order."""
    kept = []
    for path in paths:
        try:
            get_at(cv, path)
        except BadPath:
            continue
        kept.append(path)
    return kept


def _validated[M: BaseModel](model: type[M], data: dict) -> M:
    try:
        return model.model_validate(data)
    except pydantic.ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"])
        raise BadPath(f"{where}: {first['msg']}") from exc


def shifted_path(path: str, removed: str) -> str | None:
    """`path` after the list item `removed` is gone; None if it was inside it."""
    if path == removed or path.startswith((removed + ".", removed + "[")):
        return None
    match = _ITEM.match(removed)
    assert match is not None  # remove_at accepted it, so it ends in [i]
    prefix, index = match.group(1) + "[", int(match.group(2))
    if not path.startswith(prefix):
        return path
    rest = path[len(prefix) :]
    number, _, tail = rest.partition("]")
    if not number.isdigit() or int(number) < index:
        return path
    return f"{prefix}{int(number) - 1}]{tail}"
