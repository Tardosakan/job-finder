import pytest
from factories import sample_cv

from job_finder.cv.mirror import Change, is_copied, split_edit
from job_finder.cv.model import MasterCV
from job_finder.cv.paths import set_at


@pytest.mark.parametrize(
    ("path", "value", "copied"),
    [
        ("contact.email", "a@b.hu", True),
        ("experience[0].employer", "Acme Kft.", True),
        ("experience[0].title", "Helpdesk", False),
        ("experience[2].tasks", ["Solved tickets"], False),
        ("skills[1].level", "advanced", True),
        ("skills[1].name", "pontosság", False),
        ("languages[0].level", "C1", True),
        ("languages[0].level", "felsőfok", False),
        ("languages[0].language", "angol", False),
        ("projects[0].tools", ["Python"], True),
        ("goal", "IT support technician", False),
    ],
)
def test_is_copied(path, value, copied):
    assert is_copied(path, value) is copied


def _en() -> MasterCV:
    """The sample CV standing in for the other language (only its words differ)."""
    cv = sample_cv()
    cv = set_at(cv, "goal", "I want to be a sysadmin.")
    return set_at(cv, "experience[0].title", "Helpdesk assistant")


def test_split_edit_copies_names_and_queues_words():
    before = sample_cv()
    after = set_at(before, "experience[0].employer", "Új Kft.")
    after = set_at(after, "experience[0].title", "Rendszergazda")
    target, changes = split_edit(before, after, _en(), "experience[0]")
    assert target.experience[0].employer == "Új Kft."
    assert target.experience[0].title == "Helpdesk assistant"
    assert changes == [
        Change("experience[0].title", "Rendszergazda", "Helpdesk assistant")
    ]


def test_split_edit_nothing_changed():
    cv = sample_cv()
    target, changes = split_edit(cv, cv, _en(), "experience[1]")
    assert target == _en()
    assert changes == []


def test_split_edit_a_list_is_one_change():
    before = sample_cv()
    after = set_at(before, "experience[1].tasks", ["Kábelezés", "Leltár"])
    _, changes = split_edit(before, after, _en(), "experience[1]")
    assert changes == [
        Change(
            "experience[1].tasks",
            ["Kábelezés", "Leltár"],
            ["Hálózati hibákat kerestem"],
        )
    ]


def test_split_edit_goal():
    before = sample_cv()
    after = set_at(before, "goal", "Hálózati mérnök szeretnék lenni.")
    _, changes = split_edit(before, after, _en(), "goal")
    assert changes == [
        Change("goal", "Hálózati mérnök szeretnék lenni.", "I want to be a sysadmin.")
    ]


def test_split_edit_new_item_queues_its_filled_words():
    # A new item: the target already holds it with the source's text (add_item).
    after = sample_cv()
    _, changes = split_edit(None, after, after, "education[0]")
    assert [c.path for c in changes] == ["education[0].degree", "education[0].field"]
    assert changes[1].was == "Mérnökinformatikus"


def test_birth_date_and_licence_are_copied():
    assert is_copied("contact.birth_date", "2002-10-28")
    assert is_copied("contact.driving_licence", "B")
