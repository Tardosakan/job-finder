import pytest

from job_finder.rank.match import find_terms


@pytest.mark.parametrize(
    "text, term, found",
    [
        ("Linux rendszergazda", "linux", True),
        ("Linuxos tapasztalat", "linux", False),  # whole word only...
        ("Linuxos tapasztalat", "linux*", True),  # ...unless the term is a stem
        ("SQL-t ismered", "sql", True),  # hyphenated suffix
        ("MSSQL adatbázis", "sql", False),
        ("IT support", "it", True),
        ("Bitbucket", "it", False),
        ("Vezető rendszergazda", "vezető", True),
        ("B kategóriás vezetői engedély", "vezető", False),
        ("SENIOR developer", "senior", True),  # case does not matter
        ("C++ fejlesztő", "c++", True),  # special characters are literal
        (".NET fejlesztő", ".net", True),
        ("help   desk munkatárs", "help desk", True),  # any whitespace between words
        ("hálózatüzemeltető", "hálózat*", True),
        ("halozat", "hálózat*", False),  # accents matter
        ("Python3 fejlesztő", "python", False),  # a digit continues the word
    ],
)
def test_term_matching(text, term, found):
    assert bool(find_terms(text, [term])) == found


def test_found_terms_are_returned_without_star():
    assert find_terms("Linuxos tapasztalat", ["linux*"]) == ["linux"]


def test_unless_blanks_false_friend():
    assert (
        find_terms(
            "Biztonsági őr", ["biztonság*"], unless=["biztonsági őr*", "vagyonőr*"]
        )
        == []
    )


def test_unless_keeps_real_match():
    assert find_terms(
        "IT biztonsági szakértő", ["biztonság*"], unless=["biztonsági őr*"]
    ) == ["biztonság"]


def test_unless_blanks_only_its_own_occurrence():
    text = "Biztonsági őr helyett biztonsági elemző"
    assert find_terms(text, ["biztonság*"], unless=["biztonsági őr*"]) == ["biztonság"]


def test_order_and_no_repeats():
    text = "SQL, Linux, sql és még több SQL"
    assert find_terms(text, ["linux", "sql", "dns", "linux"]) == ["linux", "sql"]
