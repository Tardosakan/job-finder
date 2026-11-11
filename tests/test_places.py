import pytest
from factories import card

from job_finder.sources import places, profession_ad
from job_finder.sources.base import JobCard
from job_finder.sources.places import DEFAULT_RULE, CardPlace, PlaceRule
from job_finder.sources.text import html_to_text


def place(countries: set[str], text: str, remote: bool | None) -> CardPlace:
    return CardPlace(frozenset(countries), text, remote)


@pytest.mark.parametrize(
    ("given", "verdict"),
    [
        (place({"HU"}, "Budapest, Hungary", False), "keep"),
        (place({"HU"}, "Budapest", None), "keep"),
        (place({"AT"}, "Vienna, Austria", False), "drop"),
        (place({"US"}, "Remote - US", True), "drop"),
        (place(set(), "Remote - EMEA", True), "keep"),
        (place(set(), "Remote - Europe", True), "keep"),
        (place(set(), "Remote - Worldwide", True), "keep"),
        (place(set(), "Remote", True), "unclear"),
        (None, "unclear"),
        (place(set(), "", None), "unclear"),
        (place({"DE", "HU"}, "Remote - Germany, Hungary", True), "keep"),
        # The author's answers: a specific other country is a drop ...
        (place({"DE"}, "Remote - Germany", True), "drop"),
        # ... and when the code and the text disagree, either one is enough to keep.
        (place({"US"}, "Remote - EMEA", True), "keep"),
        (place({"US"}, "Remote - Hungary", True), "keep"),
    ],
    ids=repr,
)
def test_place_verdict(given: CardPlace | None, verdict: str) -> None:
    assert places.place_verdict(given, DEFAULT_RULE) == verdict


def test_place_verdict_follows_the_rule() -> None:
    vienna = PlaceRule(frozenset({"AT"}), ())
    assert places.place_verdict(place({"AT"}, "Vienna, Austria", False), vienna) == (
        "keep"
    )
    assert places.place_verdict(place({"HU"}, "Budapest", False), vienna) == "drop"


def test_default_rule() -> None:
    assert DEFAULT_RULE == PlaceRule(frozenset({"HU"}), ("EU", "EMEA", "Europe"))


@pytest.mark.parametrize(
    ("text", "countries"),
    [
        ("Budapest, Hungary", {"HU"}),
        ("Budapest", {"HU"}),
        ("budapest", {"HU"}),
        ("Magyarország", {"HU"}),
        ("Remote - US", {"US"}),
        ("Remote - USA", {"US"}),
        ("London, United Kingdom", {"GB"}),
        ("Berlin, Germany; Vienna, Austria", {"DE", "AT"}),
        ("Toronto, Canada", {"CA"}),
        ("Shenzhen, China", {"CN"}),  # #146: no country found, so it was kept
        ("Bengaluru, India", {"IN"}),
        ("Singapore", {"SG"}),
        ("Zürich, Switzerland", {"CH"}),
        ("Belgrade, Serbia", {"RS"}),
        ("Remote IN Europe", set()),  # a code that is also a word counts only by name
        ("Remote - EMEA", set()),
        ("Hungarian speaking", set()),  # a word that starts like a name is not it
        ("", set()),
    ],
)
def test_countries_in(text: str, countries: set[str]) -> None:
    assert places.countries_in(text) == frozenset(countries)


def test_greenhouse_style_place_outside_europe_is_dropped() -> None:
    # Greenhouse gives only text: a named country outside the rule must drop the job.
    text = "Shenzhen, China"
    place = CardPlace(places.countries_in(text), text, None)
    assert places.place_verdict(place, DEFAULT_RULE) == "drop"


def test_mentions_whole_words_only() -> None:
    assert places.mentions("Remote - EMEA", ["emea"])
    assert places.mentions("Remote (Europe)", ["Europe"])
    assert not places.mentions("Remote - European Union", ["Europe"])
    assert not places.mentions("Remote", ["EU"])


def _verdicts(monkeypatch: pytest.MonkeyPatch, by_rule: dict[PlaceRule, str]) -> None:
    monkeypatch.setattr(places, "place_verdict", lambda _place, rule: by_rule[rule])


A = PlaceRule(frozenset({"HU"}), ())
B = PlaceRule(frozenset({"AT"}), ())


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("keep", "drop", (True, False)),
        ("drop", "keep", (True, False)),
        ("unclear", "keep", (True, False)),  # a plain keep wins over unclear
        ("unclear", "drop", (True, True)),
        ("drop", "drop", (False, False)),
    ],
)
def test_keep_any_rule(
    monkeypatch: pytest.MonkeyPatch, a: str, b: str, expected: tuple[bool, bool]
) -> None:
    _verdicts(monkeypatch, {A: a, B: b})
    assert places.keep(place({"HU"}, "x", True), [A, B]) == expected


def test_job_card_has_place_and_feed_text() -> None:
    plain = card(1)
    assert plain.place is None and plain.feed_text is None
    where = place({"HU"}, "Budapest", False)
    fields = {f: getattr(plain, f) for f in JobCard.__dataclass_fields__}
    full = JobCard(**{**fields, "place": where, "feed_text": "Ad text"})
    assert full.place == where and full.feed_text == "Ad text"


def test_text_moved_unchanged() -> None:
    html = (
        "<p>Feladatok</p>Tesztelés<br>sorban.<ul><li>Egy</li><li><b>Két</b>tő</li></ul>"
    )
    assert html_to_text(html) == "Feladatok\nTesztelés\nsorban.\nEgy\nKéttő"
    assert profession_ad.html_to_text is html_to_text


@pytest.mark.parametrize(
    "where",
    [
        None,
        place(set(), "Debrecen", None),  # a town the table doesn't know
        place(set(), "Europe", False),  # a region, but on site
    ],
    ids=repr,
)
def test_unknown_place_is_kept_but_not_marked_remote(where) -> None:
    assert places.keep(where, [DEFAULT_RULE]) == (True, False)


def test_plain_remote_is_kept_and_marked() -> None:
    assert places.keep(place(set(), "Remote", True), [DEFAULT_RULE]) == (True, True)
