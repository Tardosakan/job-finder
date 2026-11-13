"""fallback_title(): the author's function (docs/plan-add-job.md, Task 3)."""

import pytest

from job_finder.added_title import fallback_title


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Rendszergazda", "Rendszergazda"),
        ("  Rendszergazda\n\nLeírás: a csapat…", "Rendszergazda"),
        ("\n\n   \nHelpdesk munkatárs\nMore text", "Helpdesk munkatárs"),
        ("\tJunior Python Developer  \r\nAbout us", "Junior Python Developer"),
        ("IT ", None),  # 2 characters after trimming
        ("abc", "abc"),  # 3 is enough
        ("x" * 80, "x" * 80),  # 80 is still a title
        ("x" * 81 + "\nRendszergazda", None),  # the first line decides
        ("OK\nRendszergazda", None),
        ("", None),
        ("   \n \n\t", None),
    ],
)
def test_fallback_title(text: str, expected: str | None) -> None:
    assert fallback_title(text) == expected
