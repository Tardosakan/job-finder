import pytest

from job_finder.sources.posted_dates import posted_year_guessed


@pytest.mark.parametrize(
    ("text", "guessed"),
    [
        ("Szeptember 30.", True),  # month and day: the year is guessed
        ("  Október   17. ", True),
        ("Február 29.", True),
        ("Ma 08:15", False),  # today: exact
        ("Tegnap 02:19", False),  # yesterday: exact
        ("valami más", False),  # no date at all
        ("", False),
    ],
)
def test_posted_year_guessed(text: str, guessed: bool):
    assert posted_year_guessed(text) is guessed
