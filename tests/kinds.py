"""Which kind of test a test is: unit, integration, e2e or performance.

`tests/conftest.py` marks every test with its kind, so `uv run pytest -m unit` runs the
unit tests alone. Automatic on purpose: a new test is labelled without anyone remembering.
"""

from collections.abc import Collection
from pathlib import Path
from typing import Literal

Kind = Literal["unit", "integration", "e2e", "performance"]

# Fixtures that hand a test a real database or the real web app.
INTEGRATION_FIXTURES = frozenset({"db", "db_path", "client", "v3_db_path"})
# What a test file's source holds when its tests use real parts together.
INTEGRATION_SIGNS = ("open_db(", "connect(", "TestClient(", "create_app(", "subprocess")


def kind_of(path: Path, module_source: str, fixtures: Collection[str]) -> Kind:
    """The folder decides first (e2e/, performance/); then real parts make it integration."""
    if "e2e" in path.parts:
        return "e2e"
    if "performance" in path.parts:
        return "performance"
    if INTEGRATION_FIXTURES.intersection(fixtures):
        return "integration"
    if any(sign in module_source for sign in INTEGRATION_SIGNS):
        return "integration"
    return "unit"
