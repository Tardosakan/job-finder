# Pay period setting and the Settings screen: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every salary on the Feed shows in the period the profile picked (hour / week /
month / year), worked out where the ad gives another, plus the `weekly_hours` fact that
part-time conversion needs and a phone Settings screen that holds the choice.

**Architecture:** A small web-safe module `job_finder/pay.py` holds the hours rule and the
conversion. `web/display.py`'s `salary_view()` takes the profile's period and builds the
text. Web templates and the JSON API carry that text as they do today, so the phone's cards
don't change. The choice lives in `profiles.pay_period` (migration 0017), read and written
through `/api/settings`.

**Tech Stack:** Python 3 / FastAPI / Jinja / SQLite (this repo); Kotlin / Compose / Retrofit
/ Hilt (`job-finder-android`).

**Spec:** `docs/superpowers/specs/2026-11-15-pay-period-settings-design.md`

## Global Constraints

- Periods are exactly `hour | week | month | year`; the default is `month`.
- Full time (the ad states "Teljes munkaidő" alone) counts **40** h/week; a stated
  `weekly_hours` always wins; otherwise the hours are unknown. *Changed 2026-11-16
  (`fix/pay-hours`): an ad that doesn't say part time counts 40; only part time without
  hours stays unknown (the spec's §2).*
- Hours per month = weekly × **4.4**; a year = **12** months.
- Rounding when converted: hour to the nearest **10** Ft; week, month, year to the nearest
  **1 000** Ft; halves up. Not converted: the figure as the ad gives it.
- A converted figure starts with "≈ " and has the ad's own figure on the line below; an
  unconverted one has neither.
- All English words go in `web/strings/en.toml`; `tests/test_strings.py` fails on a missing
  or unused key.
- The web app never imports `extract.ai` and friends (CLAUDE.md, "Rules"); `pay.py` imports
  nothing from the project.
- Prompt change rule: bump `PROMPT_VERSION`, re-read with `job-finder enrich --limit 200`,
  run `uv run python local/fact_checks.py`, and add a check per fix.
- The five checks (CLAUDE.md) are clean before every commit.

## Review Focus

1. **An open range in another period** ("from 2 200 Ft/hr", chosen Month): the open end
   stays open, "≈ from 194 000". Test in Task 3.
2. **A full-time ad that also states its hours** (36 h/week): 36 wins over 40. Test in Task 2.
3. **Old facts without `weekly_hours`** (read before v6) still load and show as before.
   Test in Task 1.
4. **A profile row from before 0017**: reads as `month`. Test in Task 4.
5. **A POST with only one of the two settings** leaves the other one alone. Test in Task 4.

---

### Task 1: The `weekly_hours` fact

**Files:**
- Modify: `src/job_finder/extract/facts.py` (`Facts`, `facts_schema()`)
- Modify: `src/job_finder/extract/ai.py` (`PROMPT_VERSION`, `SYSTEM_PROMPT`)
- Test: `tests/test_facts.py`, `tests/test_extract_ai.py`

**Interfaces:**
- Produces: `Facts.weekly_hours: int | None` (default `None`).

- [ ] **Step 1: Write the failing tests**

```python
def test_facts_without_weekly_hours_still_load():
    facts = Facts.model_validate({**ai_facts().model_dump(exclude={"weekly_hours"})})
    assert facts.weekly_hours is None

def test_schema_always_asks_for_weekly_hours():
    assert "weekly_hours" in facts_schema(())["required"]
    assert "weekly_hours" in facts_schema(("software development",))["required"]

@pytest.mark.parametrize("value", [0, 81, -5])
def test_implausible_weekly_hours_are_dropped(value):
    assert ai_facts(weekly_hours=value).weekly_hours is None

def test_prompt_version_is_v6():
    assert PROMPT_VERSION == "extract-v6"
```

- [ ] **Step 2: Run them, expect FAIL** — `uv run pytest tests/test_facts.py tests/test_extract_ai.py -k "weekly or v6"`

- [ ] **Step 3: Implement**
  - `weekly_hours: int | None = Field(default=None, description="Working hours per week
    if the ad states them. Daily hours count × 5 (napi 4 óra → 20). A range counts its
    lower end (heti 20-30 óra → 20). null if not stated or flexible (rugalmas).")`,
    with the same "a default so old facts still load" comment as `role_family`.
  - A validator like `_plausible_years`: keep 1–80, else `None`.
  - `facts_schema()`: always append `"weekly_hours"` to `required` (strict outputs need
    every property required).
  - `SYSTEM_PROMPT`: one rule line, the same three cases as the description.
  - `PROMPT_VERSION = "extract-v6"`.
  - `factories.ai_facts` passes `weekly_hours` through if it builds `Facts` by keyword.

- [ ] **Step 4: Run, expect PASS**, then the five checks.

- [ ] **Step 5: Commit** — `feat: the weekly_hours fact (extract-v6)`

---

### Task 2: Hours and conversion (`pay.py`) — **your function: `convert_pay()`**

**Files:**
- Create: `src/job_finder/pay.py`
- Test: `tests/test_pay.py`

**Interfaces:**
- Produces:
  - `PayPeriod = Literal["hour", "week", "month", "year"]`, `PAY_PERIODS: tuple[PayPeriod, ...]`
  - `FULL_TIME_WEEKLY_HOURS = 40`, `WEEKS_PER_MONTH = 4.4`
  - `weekly_hours_of(employment: Sequence[str], facts: Facts) -> int | None`
  - `convert_pay(low: int | None, high: int | None, source: PayPeriod, target: PayPeriod, weekly_hours: int | None) -> tuple[int | None, int | None] | None`
    — `None` means "can't convert" (hour on one side, hours unknown).

- [ ] **Step 1: Write the failing tests** (`tests/test_pay.py`)

```python
@pytest.mark.parametrize("low, source, target, hours, expected", [
    (2200, "hour", "week", 20, 44_000),
    (2200, "hour", "month", 20, 194_000),      # 193 600
    (2200, "hour", "year", 20, 2_323_000),     # 2 323 200
    (600_000, "month", "hour", 40, 3_410),     # 3 409.09, nearest 10
    (600_000, "month", "week", 40, 136_000),   # 136 363.6
    (600_000, "month", "year", None, 7_200_000),  # no hours needed
    (7_200_000, "year", "month", None, 600_000),
    (44_000, "week", "month", None, 194_000),
    (880, "month", "hour", 40, 10),            # 5 → halves up to 10
    (2200, "month", "week", None, 1_000),      # 500 → halves up to 1 000
])
def test_convert_pay(low, source, target, hours, expected):
    assert convert_pay(low, low, source, target, hours) == (expected, expected)

def test_same_period_is_unchanged_and_unrounded():
    assert convert_pay(2205, 2215, "hour", "hour", None) == (2205, 2215)

@pytest.mark.parametrize("source, target", [("hour", "month"), ("year", "hour")])
def test_hour_without_hours_cannot_convert(source, target):
    assert convert_pay(2200, 2200, source, target, None) is None

def test_open_range_stays_open():
    assert convert_pay(400_000, None, "month", "year", None) == (4_800_000, None)

def test_weekly_hours_stated_wins_over_full_time():
    assert weekly_hours_of(("Teljes munkaidő",), ai_facts(weekly_hours=36)) == 36

@pytest.mark.parametrize("employment, hours, expected", [
    (("Teljes munkaidő",), None, 40),
    (("Részmunkaidő",), 20, 20),
    (("Részmunkaidő",), None, None),
    (("Teljes munkaidő", "Részmunkaidő"), None, None),
    (("Alkalmazotti jogviszony",), None, None),
])
def test_weekly_hours_of(employment, hours, expected):
    assert weekly_hours_of(employment, ai_facts(weekly_hours=hours)) == expected
```

- [ ] **Step 2: Run, expect FAIL** — `uv run pytest tests/test_pay.py`

- [ ] **Step 3: Write `weekly_hours_of()`** (Claude) — the three-line rule from Global
  Constraints, using the "Teljes munkaidő" / "Részmunkaidő" constants that `display.py`
  has today (`_FULL_TIME`, `_PART_TIME`: move them here and import them back).

- [ ] **Step 4: Prepare `convert_pay()`** (Claude): the signature, a docstring with the
  spec's table and the rounding rule, and `raise NotImplementedError`. **The author writes
  the body.** For the author, the building blocks:
  - each period's "months per one" (hour → `1 / (weekly × 4.4)`, week → `1 / 4.4`,
    month → `1`, year → `12`) turns any figure into a monthly one and back;
  - `None` passes through (an open end), so convert each end on its own;
  - rounding halves up to a step: `(x + step / 2) // step * step`, with step 10 for hour
    and 1 000 otherwise;
  - return early when `source == target` (no rounding), and `None` when hour is on either
    side and `weekly_hours is None`.

- [ ] **Step 5: Run, expect PASS**, then the five checks.

- [ ] **Step 6: Commit** — `feat: pay.py, the hours rule and convert_pay()`

---

### Task 3: The salary in the chosen period (`display.py`, templates, API text)

**Files:**
- Modify: `src/job_finder/web/display.py` (`SalaryView`, `salary_view()`, `card_info()`,
  `row_info()`, `comparable_salary()`, `_hourly()` goes, `_hours_per_month()` goes,
  `HOURS_PER_MONTH` goes)
- Modify: `src/job_finder/web/templates/_job.html` (`salary_block`), `_card.html`, `_row.html`
- Modify: `src/job_finder/web/api.py` (`salary_lines()`, `feed_out()`, `job_out()`)
- Modify: `src/job_finder/web/strings/en.toml`
- Test: `tests/test_display.py`, `tests/test_api.py`

**Interfaces:**
- Consumes: `convert_pay()`, `weekly_hours_of()`, `PayPeriod` (Task 2); `Facts.weekly_hours` (Task 1).
- Produces:
  - `SalaryView(amount: str | None, unit: str, per: str | None, basis: str, short: str)`
    — `per` is the "Gross/mo" on the figure's line (replaces `per_hour`); `estimate` is gone.
  - `salary_view(view: JobView, employment: Sequence[str] = (), pay: PayPeriod = "month") -> SalaryView`
  - `card_info(job: FeedJob, pay: PayPeriod = "month")`
  - `row_info(job, summary, prefs, pay: PayPeriod = "month")`
  - `feed_out(result, prefs, sort, pay: PayPeriod = "month")`, `job_out(job, pay: PayPeriod = "month")`
  - Templates call `card_info(job, pay_period)`; routes put `pay_period` in the context (Task 4).

**The rules** (the spec's §4):
- Period known (card "havi"/"óra", AI `month`/`hour`/`year`): convert to `pay`.
  - Converted: `amount` = `salary.approx` ("≈ {amount}"), `per` = the target's
    `salary.per.<basis>.<period>`, `basis` = `salary.in_ad` with the ad's short form
    ("2 200 Ft/hr gross in the ad"). For the AI's numbers the basis key is `unknown`.
  - Not converted (same period, or `convert_pay()` gave `None`): the ad's figure, `per` for
    its own period, `basis` = `""` for card text and `salary.basis.ai` for the AI's numbers.
- Period unknown (card per `None`, AI `unknown`), unparsed text, not posted: as today.
- `short` = "{amount} {salary.unit_per.<period>}{ short basis}", e.g. "≈ 194 000 Ft/mo
  gross"; `salary.unit_hour` goes.
- `row_info()`'s note: only `list.net_note` now (the estimate went into the figure).
- `comparable_salary()`: the hour branch uses `convert_pay(low, high, "hour", "month",
  weekly_hours_of(...))`; it takes the facts through `view.facts`. Everything else as today.
- `card_info()`'s employment tag: "{employment} · {card.weekly_hours}" when
  `facts.weekly_hours` is set ("Part time · 20 h/wk").

**Strings** (`en.toml`): add `salary.approx = "≈ {amount}"`, `salary.in_ad = "{figure} in
the ad"`, `[salary.per.gross]` / `[salary.per.net]` / `[salary.per.unknown]` each with
`hour/week/month/year` ("Gross/hr", "Gross/wk", "Gross/mo", "Gross/yr"; "Net/…"; "Per
hour", "Per week", "Per month", "Per year"), `[salary.unit_per]` ("Ft/hr", "Ft/wk",
"Ft/mo", "Ft/yr"), `card.weekly_hours = "{hours} h/wk"`. Remove `salary.month_estimate`,
`salary.unit_hour`, `[salary.per_hour]`, `salary.basis.gross_month`, `.net_month`,
`.month`, `.ai_month`, `.ai_year` once nothing uses them.

- [ ] **Step 1: Rewrite the salary tests in `tests/test_display.py`** for the new
  `SalaryView`. Keep each case; change what it expects. New ones:

```python
def test_salary_hourly_part_time_in_months(db, monkeypatch):
    card_text_parses_as(monkeypatch, CardSalary(2200, 2200, "gross", "hour"))
    job = feed_job(db, ai_facts(weekly_hours=20), salary="Br. 2 200 Ft/óra bér",
                   employment=PART_TIME)
    s = salary_view(job.view, PART_TIME, "month")
    assert (s.amount, s.per, s.basis) == (
        nb("≈ 194 000"), "Gross/mo", nb("2 200 Ft/hr gross in the ad"))
    assert s.short == nb("≈ 194 000 Ft/mo gross")

def test_salary_hourly_chosen_hour_is_the_ad_figure(db, monkeypatch):
    ...  # same job, pay="hour": ("2 200", "Gross/hr", "")

def test_salary_hourly_unknown_hours_stays_hourly(db, monkeypatch):
    ...  # PART_TIME, weekly_hours None, pay="month": ("2 200", "Gross/hr", ""), no "≈"

def test_salary_monthly_in_years(db, monkeypatch):
    ...  # CardSalary(600_000, 600_000, "gross", "month"), FULL_TIME, pay="year":
         # ("≈ 7 200 000", "Gross/yr", "600 000 Ft/mo gross in the ad")

def test_salary_open_range_in_months(db):
    ...  # AI salary_min_huf=2200, max None, "hour", weekly 20, pay="month":
         # amount "≈ from 194 000", per "Per month"

def test_salary_ai_month_unconverted_keeps_the_ai_note(db):
    ...  # AI 600 000 month, pay="month": ("600 000", "Per month",
         # "From the ad text, gross or net not stated")

def test_card_hours_tag_shows_weekly_hours(db):
    ...  # PART_TIME, weekly_hours=20 → the schedule fact "Part time · 20 h/wk"

def test_comparable_salary_part_time_with_hours(db):
    ...  # AI 2200/hour, PART_TIME, weekly_hours=20 → ComparableSalary(194_000, 194_000)
```

  And in `tests/test_api.py`: `salary_lines()` gives `["≈ 194 000 Ft · Gross/mo",
  "2 200 Ft/hr gross in the ad"]` for the part-time job, and `["600 000 Ft · Gross/mo"]`
  for a monthly one.

- [ ] **Step 2: Run, expect FAIL** — `uv run pytest tests/test_display.py tests/test_api.py`
- [ ] **Step 3: Implement** the rules above; `salary_block` shows `· {{ salary.per }}` and
  drops the estimate span; `salary_lines()` joins `amount unit · per`, then `basis` if any.
- [ ] **Step 4: Run, expect PASS**, then the five checks (`test_strings.py` catches
  leftover keys).
- [ ] **Step 5: Commit** — `feat: the salary in the chosen period`

---

### Task 4: Store the choice (migration 0017, routes, `/api/settings`)

**Files:**
- Create: `src/job_finder/db/migrations/0017_pay_period.sql`
- Modify: `src/job_finder/db/accounts.py`, `src/job_finder/web/app.py` (`SettingsIn`,
  `SettingsOut`, `/api/settings`, the feed / list / job routes, `/api/feed`, `/api/jobs/{id}`)
- Test: `tests/test_accounts.py`, `tests/test_api.py`, `tests/test_web.py`, `tests/test_db.py`

**Interfaces:**
- Consumes: `PayPeriod`, `PAY_PERIODS` (Task 2); `pay=` parameters (Task 3).
- Produces:
  - `pay_period(conn, profile_id: int) -> PayPeriod` (`"month"` for a missing row)
  - `set_pay_period(conn, profile_id: int, pay: PayPeriod) -> None`
  - `SettingsIn(cv_after_like: bool | None = None, pay_period: PayPeriod | None = None)`
  - `SettingsOut(cv_after_like: bool, pay_period: PayPeriod)`
  - `GET /api/settings -> SettingsOut`; `POST /api/settings` sets only the fields sent.

- [ ] **Step 1: Write the failing tests**
  - `test_pay_period_defaults_to_month` (a profile made before the setting reads `"month"`)
  - `test_set_pay_period_round_trip`
  - `test_migration_0017_refuses_an_unknown_period` (`UPDATE profiles SET pay_period =
    'day'` raises `sqlite3.IntegrityError`)
  - `test_api_settings_get` → `{"cv_after_like": true, "pay_period": "month"}`
  - `test_api_settings_post_pay_only_keeps_cv_after_like`
  - `test_api_settings_post_cv_only_keeps_pay_period` (the web's existing call)
  - `test_api_settings_rejects_unknown_period` → 422
  - `test_api_feed_uses_the_profile_period` and `test_feed_page_uses_the_profile_period`
    (set `"year"`, a monthly job shows "≈ 7 200 000")
- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement**
  - `0017_pay_period.sql`: `ALTER TABLE profiles ADD COLUMN pay_period TEXT NOT NULL
    DEFAULT 'month' CHECK (pay_period IN ('hour', 'week', 'month', 'year'));` with a
    one-line comment (SQLite allows a CHECK on an added column with a constant default).
  - The routes read `pay_period(conn, profile_of(request))` once and pass it on: `page(...,
    pay_period=...)` for the feed, and `feed_out(..., pay)`, `job_out(job, pay)`.
- [ ] **Step 4: Run, expect PASS**, then the five checks.
- [ ] **Step 5: Commit** — `feat: the pay period per profile (schema 17)`

---

### Task 5: Web: the Pay card on Me

**Files:**
- Modify: `src/job_finder/web/templates/me.html`, `src/job_finder/web/static/prefs.js`,
  `src/job_finder/web/app.py` (the `/me` route), `src/job_finder/web/strings/en.toml`
- Test: `tests/test_web.py`; `tests/e2e/` (one test)

**Interfaces:**
- Consumes: `GET/POST /api/settings`, `pay_period()` (Task 4).

- [ ] **Step 1: Write the failing tests**
  - `test_me_shows_the_pay_switch_with_the_saved_choice`: four `data-pay-choice` buttons,
    `aria-pressed="true"` only on the saved one.
  - e2e `test_pay_switch_saves_and_the_feed_follows`: tap Year on Me, open the Feed, a
    monthly job's figure starts with "≈".
- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement**
  - `me.html`: a `me-card` after Appearance: `<h2>` `me.pay`, a `jf-switch`
    `role="group"` with four `data-pay-choice` buttons (`me.pay_hour` "Hour", `…week`,
    `…month`, `…year`), then `me.pay_sub` as `jf-item__sub`.
  - `prefs.js`: like the CV switch, but **pressed at once**; POST `{pay_period}`; on a
    failure put the old one back and show `me.not_saved` ("Not saved") in a
    `role="status"` line. Strings reach JS through `js_strings()`.
  - Strings: `me.pay = "Pay"`, `me.pay_label = "Show pay as"`, the four choices,
    `me.pay_sub = "Pay given another way is worked out and marked ≈. Full time counts 40
    hours a week; part time the ad's hours."`, `me.not_saved = "Not saved"`.
- [ ] **Step 4: Run, expect PASS**: the five checks, and `uv run pytest tests/e2e -m e2e -k pay`.
- [ ] **Step 5: Commit** — `feat: web Me, the Pay card`

---

### Task 6: Phone: Settings screen (repo `job-finder-android`)

**Files:**
- Modify: `data/network/FeedApi.kt` (two calls), `data/SettingsRepository.kt`,
  `ui/SettingsViewModel.kt`, `navigation/Keys.kt` (`NotificationsKey` → `SettingsKey`),
  `navigation/AppNav.kt`, `ui/me/MeScreen.kt`, `res/values/strings.xml`
- Rename: `ui/me/NotificationsScreen.kt` → `ui/me/SettingsScreen.kt`
- Test: `test/.../data/SettingsRepositoryTest.kt`, `test/.../ui/SettingsViewModelTest.kt`,
  `test/.../navigation/KeysTest.kt`, `FakeFeedApi.kt`

**Interfaces:**
- Consumes: `GET /api/settings`, `POST /api/settings` with `{"pay_period": "<period>"}` (Task 4).
- Produces:
  - `enum class PayPeriod { HOUR, WEEK, MONTH, YEAR }` (JSON lower case)
  - `FeedApi.settings(): SettingsOut`, `FeedApi.saveSettings(body: SettingsIn): SettingsOut`
  - `SettingsViewModel.pay: StateFlow<PayPeriod?>` (null until loaded),
    `fun setPay(period: PayPeriod)`, and `payChanged: SharedFlow<Unit>` for the Feed.

- [ ] **Step 1: Write the failing tests**
  - `setPayShowsAtOnce`: after `setPay(WEEK)`, `pay` is `WEEK` before the fake API answers.
  - `setPayFailedPutsTheOldOneBack`: the fake throws → `pay` is the old value, and a
    "not saved" event goes out.
  - `setPayRefreshesTheFeed`: a successful save emits `payChanged` once.
  - `KeysTest`: `SettingsKey` round-trips like the other keys.
- [ ] **Step 2: Run, expect FAIL** — `./gradlew testDebugUnitTest` (Android Studio terminal)
- [ ] **Step 3: Implement**
  - `SettingsScreen`: top bar "Settings"; section **Notifications** with today's two
    `OnOff` rows (still DataStore); section **Pay**: a card "Show pay as", a four-part
    `SingleChoiceSegmentedButtonRow`, the note (`R.string.pay_sub`, the same words as the
    web).
  - Me: the Notifications item becomes **Settings**, sub "Notifications, pay".
  - `AppNav.kt`: collect `settings.payChanged` and call `feed.refresh()` (keeps the cards
    while loading).
- [ ] **Step 4: Run, expect PASS**; check on the phone: switch to Year, back to the Feed,
  the figures change without a spinner.
- [ ] **Step 5: Commit** (Android repo) — `feat: Settings screen with the pay choice`

---

### Task 7: Deploy, re-read, fact checks, docs

- [ ] **Step 1:** Deploy the server (`docs/plan-deploy-asus.md`); the CLI migrates to 17.
- [ ] **Step 2:** On the Asus: `job-finder enrich --limit 200` (extract-v6), then
  `uv run python local/fact_checks.py`; add checks for a weekly, a daily, a range and a
  flexible ad (`local/` is git-ignored: real ads stay out of the repo).
- [ ] **Step 3:** Docs: `docs/roadmap.md` §8 small open item 8 done (and this setting);
  `docs/architecture.md` (`pay.py`, schema 17, `/api/settings` GET); the top of
  `docs/history.md`; the rollback targets.
- [ ] **Step 4:** Commit and push both repos; `/graphify . --update`.
