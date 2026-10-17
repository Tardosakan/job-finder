import re
from collections.abc import Callable, Iterable
from pathlib import Path

import pytest

PROFESSION_FIXTURES = Path(__file__).parent / "fixtures" / "profession"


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
