import re
from collections.abc import Callable, Iterable
from pathlib import Path

import pytest
from kinds import kind_of, skipped_by_default

PROFESSION_FIXTURES = Path(__file__).parent / "fixtures" / "profession"


@pytest.hookimpl(tryfirst=True)  # before pytest's own -m filter reads the marks
def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Mark each test unit, integration, e2e or performance (`tests/kinds.py`), and
    leave the slow kinds out unless `-m` or a named path asks for them."""
    sources: dict[Path, str] = {}
    markexpr = config.getoption("markexpr") or ""
    named = [
        (config.invocation_params.dir / arg.split("::")[0]).resolve()
        for arg in config.args
    ]
    kept: list[pytest.Item] = []
    left_out: list[pytest.Item] = []
    for item in items:
        if item.path not in sources:
            sources[item.path] = item.path.read_text(encoding="utf-8")
        fixtures = getattr(item, "fixturenames", ())
        kind = kind_of(item.path, sources[item.path], fixtures)
        item.add_marker(kind)
        if skipped_by_default(kind, item.path, markexpr, named):
            left_out.append(item)
        else:
            kept.append(item)
    if left_out:
        config.hook.pytest_deselected(items=left_out)
        items[:] = kept


class FakeTime:
    """Clock and sleep that advance together, recording every sleep."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def fake_time() -> FakeTime:
    return FakeTime()


@pytest.fixture
def profession_page() -> Callable[[Iterable[int]], str]:
    """Build a search page whose cards are copies of fixture card 3000001 with new ids."""
    short = (PROFESSION_FIXTURES / "page_short.html").read_text("utf-8")
    start = short.index('<div class="dsx-card dsx-job-card dsx-job-card-basic"')
    end = short.rindex("</div>\n\n</body>")
    shell_head, card, shell_tail = short[:start], short[start:end], short[end:]

    def build(ids: Iterable[int]) -> str:
        cards = "".join(re.sub(r"3000001", str(i), card) for i in ids)
        return shell_head + cards + shell_tail

    return build


@pytest.fixture
def db(tmp_path: Path):
    from job_finder.db import open_db

    conn = open_db(tmp_path / "t.db")
    yield conn
    conn.close()


@pytest.fixture
def v3_db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A database still at schema version 3, as on the Asus before phase 7."""
    import importlib

    from job_finder.db import open_db

    # The package re-exports the migrate() function under the module's name.
    migrate = importlib.import_module("job_finder.db.migrate")
    real = migrate._pending
    with monkeypatch.context() as m:
        m.setattr(migrate, "_pending", lambda current: real(current)[:3])
        open_db(tmp_path / "v3.db").close()
    return tmp_path / "v3.db"
