import sqlite3

import pytest

from job_finder.db.accounts import (
    account_by_name,
    account_for_login,
    add_account,
    cv_after_like,
    daily_limit_of,
    language,
    list_accounts,
    normalise_login,
    pay_period,
    set_daily_limit,
    set_language,
    set_login,
    set_pay_period,
)
from job_finder.db.searches import ensure_default_profile


def test_migration_adds_login_column(db):
    columns = {r["name"] for r in db.execute("PRAGMA table_info(profiles)")}
    assert "login" in columns
    assert db.execute("PRAGMA user_version").fetchone()[0] >= 8


def test_login_is_unique_when_set(db):
    insert = "INSERT INTO profiles (name, login, created_at) VALUES (?, ?, 'now')"
    db.execute(insert, ("a", None))
    db.execute(insert, ("b", None))  # several accounts without a login are fine
    db.execute(insert, ("c", "me@example.com"))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(insert, ("d", "me@example.com"))


def test_normalise_login():
    assert normalise_login(" Me@Example.COM ") == "me@example.com"
    with pytest.raises(ValueError):
        normalise_login("  ")


def test_add_and_find_account(db):
    add_account(db, "anna", login="Anna@Example.com")
    found = account_for_login(db, "anna@example.com ")
    assert found is not None and found.name == "anna"
    by_name = account_by_name(db, "anna")
    assert by_name is not None and by_name.login == "anna@example.com"


def test_unknown_login_finds_nothing(db):
    add_account(db, "anna", login="anna@example.com")
    assert account_for_login(db, "x@example.com") is None
    assert account_by_name(db, "nobody") is None


def test_list_accounts_in_id_order(db):
    ensure_default_profile(db)
    add_account(db, "anna")
    assert [(a.name, a.login) for a in list_accounts(db)] == [
        ("default", None),
        ("anna", None),
    ]


def test_set_login_on_default(db):
    ensure_default_profile(db)
    assert set_login(db, "default", "me@example.com").login == "me@example.com"
    # Setting the same login again is fine.
    assert set_login(db, "default", "ME@example.com").login == "me@example.com"


def test_set_login_taken_by_other_account(db):
    ensure_default_profile(db)
    add_account(db, "anna", login="anna@example.com")
    with pytest.raises(ValueError, match="anna"):
        set_login(db, "default", "ANNA@example.com")
    default = account_by_name(db, "default")
    assert default is not None and default.login is None


def test_set_login_unknown_account(db):
    with pytest.raises(ValueError, match="nobody"):
        set_login(db, "nobody", "me@example.com")


def test_add_account_taken_name(db):
    ensure_default_profile(db)
    with pytest.raises(ValueError, match="default"):
        add_account(db, "default")


def test_add_account_taken_login(db):
    add_account(db, "anna", login="anna@example.com")
    with pytest.raises(ValueError, match="anna"):
        add_account(db, "bob", login="Anna@example.com")


def test_add_account_empty_name(db):
    with pytest.raises(ValueError):
        add_account(db, "  ")


def test_pay_period_defaults_to_month(db):
    profile = ensure_default_profile(db)
    assert pay_period(db, profile) == "month"
    assert pay_period(db, 999) == "month"  # no such profile


def test_set_pay_period_round_trip(db):
    profile = ensure_default_profile(db)
    set_pay_period(db, profile, "week")
    assert pay_period(db, profile) == "week"


def test_daily_limit_default_and_set(db):
    a = add_account(db, "Teszt")
    assert daily_limit_of(db, a.id, default=0.5) == 0.5
    set_daily_limit(db, "Teszt", 2.0)
    assert daily_limit_of(db, a.id, default=0.5) == 2.0
    set_daily_limit(db, "Teszt", None)
    assert daily_limit_of(db, a.id, default=0.5) == 0.5


def test_daily_limit_rejects_negative_and_unknown(db):
    add_account(db, "Teszt")
    with pytest.raises(ValueError):
        set_daily_limit(db, "Teszt", -1)
    with pytest.raises(ValueError):
        set_daily_limit(db, "Nincs", 1)


# Part 2: the language each account speaks.


def test_existing_and_default_accounts_are_english(db):
    profile_id = ensure_default_profile(db)
    assert language(db, profile_id) == "en"
    assert language(db, 999) == "en"  # no such account: English, as pay_period()


def test_add_account_with_a_language(db):
    anna = add_account(db, "anna", login="anna@x", language="hu")
    assert anna.language == "hu"
    assert language(db, anna.id) == "hu"
    found = account_for_login(db, "anna@x")
    assert found is not None and found.language == "hu"
    assert add_account(db, "bob").language == "en"


def test_set_language(db):
    anna = add_account(db, "anna")
    set_language(db, anna.id, "hu")
    assert language(db, anna.id) == "hu"
    assert [a.language for a in list_accounts(db) if a.name == "anna"] == ["hu"]


def test_the_column_refuses_other_languages(db):
    anna = add_account(db, "anna")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE profiles SET language = 'de' WHERE id = ?", (anna.id,))


def test_add_account_can_start_without_the_cv_switch(db):
    anna = add_account(db, "anna", cv_after_like=False)
    assert cv_after_like(db, anna.id) is False
    assert cv_after_like(db, add_account(db, "bob").id) is True  # the default stays on
