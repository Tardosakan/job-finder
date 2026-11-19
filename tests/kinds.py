"""Which kind of test a test is: unit, integration, e2e or performance.

`tests/conftest.py` marks every test with its kind, so `uv run pytest -m unit` runs the
unit tests alone. Automatic on purpose: a new test is labelled without anyone remembering.
"""

import ast
from collections.abc import Collection
from functools import cache
from pathlib import Path
from typing import Literal

Kind = Literal["unit", "integration", "e2e", "performance"]

# Fixtures that hand a test a real database or the real web app.
INTEGRATION_FIXTURES = frozenset({"db", "db_path", "client", "v3_db_path"})
# Calls in a test file's code (not its strings) that use real parts together.
INTEGRATION_CALLS = frozenset(
    {"open_db", "connect", "TestClient", "create_app", "cli.main"}
)
INTEGRATION_IMPORTS = frozenset({"subprocess"})


@cache
def _uses_real_parts(module_source: str) -> bool:
    """True when the code calls one of INTEGRATION_CALLS or imports subprocess.

    Read from the syntax tree, so a sign inside a string or a longer name
    (`does_not_connect(`) doesn't count."""
    try:
        tree = ast.parse(module_source)
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _call_name(node.func) in INTEGRATION_CALLS:
            return True
        if isinstance(node, ast.Import) and any(
            a.name.split(".")[0] in INTEGRATION_IMPORTS for a in node.names
        ):
            return True
        if (
            isinstance(node, ast.ImportFrom)
            and (node.module or "").split(".")[0] in INTEGRATION_IMPORTS
        ):
            return True
    return False


def _call_name(func: ast.expr) -> str:
    """open_db, sqlite3.connect -> connect, cli.main stays cli.main."""
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        if isinstance(func.value, ast.Name) and func.value.id == "cli":
            return f"cli.{func.attr}"
        return func.attr
    return ""


def _folders(path: Path) -> tuple[str, ...]:
    """The folders below the last `tests` folder (all of them when there is none)."""
    parts = path.parts[:-1]
    if "tests" in parts:
        parts = parts[len(parts) - parts[::-1].index("tests") :]
    return parts


def kind_of(path: Path, module_source: str, fixtures: Collection[str]) -> Kind:
    """The folder decides first (e2e/, performance/); then real parts make it integration."""
    folders = _folders(path)
    if "e2e" in folders:
        return "e2e"
    if "performance" in folders:
        return "performance"
    if INTEGRATION_FIXTURES.intersection(fixtures):
        return "integration"
    if _uses_real_parts(module_source):
        return "integration"
    return "unit"


# Slow kinds that a bare `pytest` leaves out (CI runs them on their own).
SLOW_KINDS = frozenset({"e2e", "performance"})


def skipped_by_default(
    kind: Kind, path: Path, markexpr: str, named: Collection[Path]
) -> bool:
    """Leave a slow test out unless asked for: by `-m`, or by naming its file or a
    folder inside e2e/ or performance/ on the command line."""
    if kind not in SLOW_KINDS or markexpr:
        return False
    return not any(
        (path == arg or arg in path.parents) and kind in _folders(arg / "x")
        for arg in named
    )
