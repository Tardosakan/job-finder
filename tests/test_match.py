import pytest

from job_finder.rank.match import find_terms, unglue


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


def test_unglue_splits_glued_list_items():
    # profession.hu's JSON-LD drops list separators: items run into each other.
    text = "feldolgozásaFirst level supportSzükség esetén továbbítás"
    assert unglue(text).splitlines() == [
        "feldolgozása",
        "First level support",
        "Szükség esetén továbbítás",
    ]


def test_unglue_splits_after_sentence_punctuation():
    assert unglue("Legalább középfokú végzettség.Angol nyelvtudás") == (
        "Legalább középfokú végzettség.\nAngol nyelvtudás"
    )


def test_uppercase_runs_not_split():
    assert unglue("MSSQL és SQLServer, IT support") == "MSSQL és SQLServer, IT support"


def test_unglue_leaves_clean_text_alone():
    assert unglue("Feladatok\nLinux szerverek üzemeltetése") == (
        "Feladatok\nLinux szerverek üzemeltetése"
    )


def test_the_regex_runs_only_when_the_word_is_there(monkeypatch):
    # Speed (R5 phone check: the Feed took 1.6 s on the Asus): most terms aren't in
    # most ads, and a plain substring test is ~17x cheaper than the regex.
    from job_finder.rank import match

    def no_regex(term: str):
        raise AssertionError(f"regex built for {term!r}")

    monkeypatch.setattr(match, "term_pattern", no_regex)
    text = "Rendszergazda munkatárs, hálózat üzemeltetés"
    assert (
        find_terms(text, ["python", "help desk", "c++"], unless=["biztonsági őr*"])
        == []
    )


def test_the_quick_check_keeps_multi_word_and_cased_terms():
    assert find_terms("HELP\n  DESK support", ["help desk"]) == ["help desk"]
    assert find_terms("Rendszergazdai munka", ["RENDSZERGAZDA*"]) == ["RENDSZERGAZDA"]
