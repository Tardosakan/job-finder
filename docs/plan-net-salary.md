# Net salary next to the expected salary — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the apply kit's Expected salary note shows the monthly net ("≈ 640 000 Ft
nettó/hó"), worked out for the account's age; the typed Settings figure is formatted like
a worked-out ask.

**Architecture:** pure functions in `apply_values.py` (the net, the under-25 check, a
parser for the typed figure); `web/apply.worked_out()` gets the birth date and adds the
net to the note; `web/app.py` passes the approved master CV's `contact.birth_date`. No
migration, no AI, server only (the kit field's `note` already shows on web and Android).

**Tech Stack:** Python 3.12, FastAPI, pytest.

**Spec:** `docs/superpowers/specs/2026-12-14-net-salary-design.md`

## Global Constraints

- TB járulék **18.5 %** of gross at every age; SZJA **15 %**.
- Under 25: SZJA only on the part of gross above the year's limit; **2026: 715 765 Ft**.
  A year without an entry uses the latest known year.
- Under 25 lasts to the **end of the month of the 25th birthday**.
- No birth date → the standard rule. Net rounded to the **nearest 10 000 Ft** (half up).
- The copied value stays **gross**. Allowances (family, first marriage, mothers) are out.
- Note copy: en `≈ {amount} net per month`, hu `≈ {amount} nettó/hó`, with `{amount}`
  as `640 000 Ft`; joined after an existing note with ` · `.

## Review Focus

1. Typed figure "megegyezés szerint" or empty: shown as typed, no net, no crash.
2. Typed figure with a unit or separators ("700 000 Ft", "700.000", "700,000 HUF"):
   read as 700 000.
3. The month after the 25th birthday: standard rule (the boundary is month-based, not day).
4. A gross figure under the limit, under 25: no SZJA at all (net 81.5 %).
5. A malformed stored birth date can't happen (`BirthDate` validates), but `None` must work.

---

### Task 1: The net math (`apply_values.py`) — **your function: `net_monthly()`**

**Files:**
- Modify: `src/job_finder/apply_values.py` (a "Net salary" block after `salary_text`)
- Test: `tests/test_apply_values.py`

**Interfaces:**
- Produces:
  - `YOUNG_LIMITS: dict[int, int] = {2026: 715_765}`
  - `young_limit(year: int) -> int` — the entry for `year`, else the latest year before
    it (else the earliest entry).
  - `under_25(birth: date, today: date) -> bool`
  - `net_monthly(gross: int, birth: date | None, today: date) -> int` (**your function**)
  - `typed_monthly(text: str) -> int | None` — a plain number with optional spaces,
    `.`/`,` separators and an optional `Ft`/`HUF` (any case); else `None`.

- [ ] **Step 1: Write the failing tests**

```python
BORN = date(2002, 10, 28)

def test_under_25_until_the_end_of_the_birthday_month():
    assert under_25(BORN, date(2027, 10, 31))
    assert not under_25(BORN, date(2027, 11, 1))
    assert under_25(BORN, date(2026, 12, 14))

def test_young_limit_falls_back_to_the_latest_year():
    assert young_limit(2026) == 715_765
    assert young_limit(2027) == 715_765

@pytest.mark.parametrize(
    ("gross", "birth", "today", "net"),
    [
        (800_000, None, date(2026, 12, 14), 530_000),   # 66.5 %: 532 000
        (800_000, BORN, date(2026, 12, 14), 640_000),   # 639 365
        (600_000, BORN, date(2026, 12, 14), 490_000),   # under the limit: 489 000
        (800_000, BORN, date(2027, 11, 1), 530_000),    # 25 and past the month
        (635_000, None, date(2026, 12, 14), 420_000),   # 422 275, nearest
    ],
)
def test_net_monthly(gross, birth, today, net):
    assert net_monthly(gross, birth, today) == net

@pytest.mark.parametrize(
    ("text", "value"),
    [("800000", 800_000), ("700 000 Ft", 700_000), ("700.000", 700_000),
     ("700,000 HUF", 700_000), ("megegyezés szerint", None), ("", None)],
)
def test_typed_monthly(text, value):
    assert typed_monthly(text) == value
```

- [ ] **Step 2:** `uv run pytest tests/test_apply_values.py -q` → FAIL (names not defined).
- [ ] **Step 3:** Write `YOUNG_LIMITS`, `young_limit`, `under_25`, `typed_monthly`; give
  `net_monthly` its signature and docstring with `raise NotImplementedError`.
- [ ] **Step 4: Your function.** The author writes the body of `net_monthly()`:
  TB on all of gross; SZJA on all of gross, or under 25 only on `max(0, gross − limit)`;
  round half up to 10 000.
- [ ] **Step 5:** `uv run pytest tests/test_apply_values.py -q` → PASS.
- [ ] **Step 6:** Commit `feat(apply): the net monthly pay, by age (under-25 SZJA rule)`.

### Task 2: The kit shows it (`web/apply.py`, `web/app.py`, strings)

**Files:**
- Modify: `src/job_finder/web/apply.py` (`worked_out`), `src/job_finder/web/app.py:745`,
  `src/job_finder/web/strings/en.toml`, `hu.toml` (next to `salary_from_similar`)
- Test: `tests/test_apply_web.py`

**Interfaces:**
- Consumes: `net_monthly`, `typed_monthly`, `salary_text` (Task 1).
- Produces: `worked_out(..., birth: date | None = None)`; string key `apply.salary_net`.

- [ ] **Step 1: Write the failing tests** (update the fixed-mode one)

```python
# in test_salary_from_the_ads_own_range_and_the_fixed_mode, fixed mode with "700 000 Ft":
assert (salary["value"], salary["note"]) == ("700 000 Ft bruttó/hó", "≈ 470 000 Ft nettó/hó")
# (no birth date in the test's CV → 66.5 %: 465 500 → 470 000; UI language hu)

def test_net_follows_the_birth_date(): ...
    # worked_out(details fixed "800000", birth=date(2002, 10, 28), today=date(2026, 12, 14),
    #            language="hu") → salary "800 000 Ft bruttó/hó", note ends "640 000 Ft nettó/hó"

def test_typed_words_get_no_net(): ...
    # fixed "megegyezés szerint" → value as typed, note ""

def test_net_joins_the_existing_note(): ...
    # suggest from a range → note == f"{t('apply.salary_from_range')} · ≈ … nettó/hó"
```

Use the UI language the existing tests run in for the expected note text.

- [ ] **Step 2:** `uv run pytest tests/test_apply_web.py -q` → FAIL.
- [ ] **Step 3:** In `worked_out`: when no ask applies, `typed_monthly(details.salary)`
  formats a number with `salary_text`; whenever the gross is a number, append
  `t("apply.salary_net", amount=…)` (amount `f"{net:,} Ft"` with spaces) to the note,
  joined by ` · `. In `app.py`, pass `birth=date.fromisoformat(contact.birth_date)` when
  the contact has one.
- [ ] **Step 4:** the five checks (CLAUDE.md) → all clean.
- [ ] **Step 5:** In `docs/plan-apply-values.md`, one line under Expected salary linking this
  plan. Commit `feat(apply): the expected salary shows the net per month`.
