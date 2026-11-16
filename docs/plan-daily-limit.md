# A daily AI limit per account — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** no account can spend more than its daily allowance of Claude work; past it, the
worker refuses the account's requests until midnight, with a plain message.

**Architecture:** every AI call the worker logs now carries the account (`ai_calls.profile_id`,
migration 0019). Before running a request, the worker adds up the account's spend for the
local calendar day and refuses with `cv.error.daily_limit` when it has reached the
account's limit (`profiles.daily_limit_usd`, NULL = the settings default). This is the same
place and pattern as the monthly cap (`worker.process_next`, `cv.error.cap`), which is
checked first and wins. The web and the Android app already show a refused request's
message (`request_out()`, `error_text()`), and a refused CV mirror is already retryable.

**Tech Stack:** Python, SQLite migrations, argparse CLI, pytest.

**Spec:** `docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`, Part 1.

## Global Constraints

- The limit is in **US dollars per account per local calendar day** (the date part of
  `ai_calls.at`, which is stored with the local offset). Default **$0.50**, setting
  `ai_daily_limit_usd`, env `JOB_FINDER_AI_DAILY_LIMIT_USD`.
- Counted: every AI call the worker makes for the account, all `AI_KINDS` including
  `cv_mirror`. Not counted: the daily enrich (its calls have no account), calls with
  outcome `error` (0 tokens, so $0 by the price sum).
- The monthly cap (`ai_monthly_cap_usd`) stays and is checked first; its message wins.
- The web app's import rules stay (no `worker`, `cv.ai`, … in `web/`); only the worker and
  the CLI change behaviour. Only the CLI migrates.
- No Android change: the app shows the server's `message` text already.
- Prices come from `config.price_of()` only (one place).

## Review Focus

1. A call logged at 23:59 counts for that day; at 00:00 the next day the account starts at
   $0 → test in Task 1 (`test_account_spend_counts_only_today`).
2. A limit of 0 refuses every AI request of that account (pausing a tester) but never
   `cv_render` → test in Task 2 (`test_zero_limit_refuses_ai_but_not_render`).
3. The enrich's calls (no account) never count against anyone → test in Task 1.
4. One account at its limit does not block another → test in Task 2.
5. A bad CLI value (negative, not a number, unknown account) is a usage error, nothing
   saved → test in Task 3.

Known and accepted: calls logged before the migration have no account, so on deploy day
the account's earlier calls don't count.

---

### Task 1: Calls carry the account; the day's spend and the limit

**Files:**
- Create: `src/job_finder/db/migrations/0019_daily_limit.sql`
- Modify: `src/job_finder/db/extractions.py` (`log_ai_call`), `src/job_finder/worker.py`
  (`_log_call`), `src/job_finder/db/requests.py`, `src/job_finder/db/accounts.py`,
  `src/job_finder/config.py`
- Test: `tests/test_requests.py`, `tests/test_accounts.py`, `tests/test_db.py`,
  `tests/test_config.py` (or wherever `load_settings` is tested)

**Interfaces:**
- Produces:
  - `log_ai_call(..., profile_id: int | None = None)` (new keyword, stored).
  - `account_spend_usd(conn, profile_id: int, *, now: datetime) -> float` in
    `db/requests.py`: the priced sum of the account's `ai_calls` whose `substr(at, 1, 10)`
    is `now`'s local date. Shares the pricing loop with `worker_spend_usd()` (pull it into
    a private `_priced(rows) -> float`).
  - `daily_limit_of(conn, profile_id: int, *, default: float) -> float` and
    `set_daily_limit(conn, name: str, usd: float | None) -> Account` in `db/accounts.py`
    (`None` = back to the default; negative → `ValueError`; unknown name → `ValueError`,
    as `set_login` does).
  - `Settings.ai_daily_limit_usd: float = 0.50`, read from `JOB_FINDER_AI_DAILY_LIMIT_USD`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_db.py: bump both pins 18 → 19, and
def test_daily_limit_columns(db):
    cols = {r[1] for r in db.execute("PRAGMA table_info(ai_calls)")}
    assert "profile_id" in cols
    cols = {r[1] for r in db.execute("PRAGMA table_info(profiles)")}
    assert "daily_limit_usd" in cols

# tests/test_requests.py
def test_account_spend_counts_only_today(db):
    a, b = <two accounts>
    day = datetime(2026, 11, 17, 23, 59).astimezone()
    _call(db, a, Usage(1_000_000, 0), "claude-opus-5-5", at=day)          # $4.00
    _call(db, a, Usage(0, 100_000), "claude-opus-5-5", at=day - timedelta(days=1))
    _call(db, b, Usage(1_000_000, 0), "claude-haiku-5-5", at=day)         # b's
    _call(db, None, Usage(1_000_000, 0), "claude-opus-5-5", at=day)       # enrich
    assert account_spend_usd(db, a, now=day) == pytest.approx(4.00)
    assert account_spend_usd(db, a, now=day + timedelta(minutes=1)) == 0.0
```
(`_call` is a local helper around `log_ai_call(..., profile_id=...)`.)

```python
# tests/test_accounts.py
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
```

Plus a settings test: `JOB_FINDER_AI_DAILY_LIMIT_USD=1.5` → `1.5`; unset → `0.5`.

- [ ] **Step 2: Run them, expect FAIL** (`uv run pytest tests/test_db.py tests/test_requests.py tests/test_accounts.py -q`).

- [ ] **Step 3: Implement**
  - Migration 0019: `ALTER TABLE ai_calls ADD COLUMN profile_id INTEGER REFERENCES
    profiles (id) ON DELETE SET NULL;` and `ALTER TABLE profiles ADD COLUMN daily_limit_usd
    REAL CHECK (daily_limit_usd IS NULL OR daily_limit_usd >= 0);` with a two-line comment
    as the other migrations have. An index `ai_calls (profile_id, at)`.
  - `worker._log_call` passes `profile_id=request.profile_id`.
  - The functions and the setting above.

- [ ] **Step 4: Run the tests, expect PASS**, then the whole suite (`uv run pytest -q`).

- [ ] **Step 5: Commit** `feat: AI calls carry their account; a daily limit per account`

### Task 2: The worker refuses past the limit

**Files:**
- Modify: `src/job_finder/worker.py` (`process_next`), `src/job_finder/web/strings/en.toml`
  (`[cv.error]`), `src/job_finder/web/tailored.py` (`ERROR_KEYS`)
- Test: `tests/test_worker.py`, `tests/test_worker_added.py`, `tests/test_cv_web.py`

**Interfaces:**
- Consumes: `account_spend_usd`, `daily_limit_of`, `Settings.ai_daily_limit_usd` (Task 1).
- Produces: the error key `cv.error.daily_limit` on refused requests.

- [ ] **Step 1: Write the failing tests** (in `tests/test_worker.py`, modelled on
  `test_over_cap_refused`, with `_settings(tmp_path)` and `NOW`):

```python
def test_over_daily_limit_refused(db, tmp_path):
    a, _ = _import(db, make_pdf(CV_LINES))
    # $0.60 spent today by account a (Opus, 150k in): over the $0.50 default
    log_ai_call(db, ..., profile_id=a, usage=Usage(150_000, 0), at=NOW)
    db.commit()
    reader = FakeReader()
    while process_next(db, reader, _settings(tmp_path), now=NOW):
        pass
    assert _statuses(db) == [("refused", "cv.error.daily_limit")]
    assert reader.calls == []

def test_daily_limit_is_per_account(db, tmp_path):
    # account b spent $0.60 today; account a's import still runs
    ...
    assert _status(db, a, "cv_import") == ("done", None)

def test_monthly_cap_wins_over_daily_limit(db, tmp_path):
    # both over: the refusal says cv.error.cap
    ...

def test_zero_limit_refuses_ai_but_not_render(db, tmp_path):
    # set_daily_limit(db, <a's name>, 0): cv_tailor refused with daily_limit,
    # cv_render of an approved tailored CV done (as test_render... over the cap does)
    ...

def test_daily_limit_mirror_stays_retryable(db, tmp_path):
    # a refused cv_mirror (daily_limit) is listed by unsent_mirrors(...)
    ...
```

In `tests/test_worker_added.py`: a `job_read` over the daily limit is refused and the row
still gets its fallback title (as the cap test there). In `tests/test_cv_web.py`: a refused
request with `cv.error.daily_limit` comes out of `/api/cv` with the catalogue text below.

- [ ] **Step 2: Run them, expect FAIL.**

- [ ] **Step 3: Implement.** In `process_next`, right after the monthly-cap block and with
  the same body (`_name_unread` for `job_read`, `_end(..., "refused", ...)`):
  `request.kind in AI_KINDS and account_spend_usd(conn, request.profile_id, now=now) >=
  daily_limit_of(conn, request.profile_id, default=settings.ai_daily_limit_usd)`.
  The text, exact (`[cv.error]` in `en.toml`):
  `daily_limit = "Today's AI allowance for your account is used up. It starts again at midnight."`
  Add `"cv.error.daily_limit"` to `ERROR_KEYS` in `web/tailored.py`. `request_out()` and
  `error_text()` need no change (it has no placeholders).

- [ ] **Step 4: Run the tests, expect PASS**, then `uv run pytest -q`.

- [ ] **Step 5: Commit** `feat: the worker refuses an account's AI work past its daily limit`

### Task 3: The CLI sets and shows the limit

**Files:**
- Modify: `src/job_finder/cli.py` (the `account` subcommands, `_account_list`)
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `set_daily_limit`, `daily_limit_of`, `account_spend_usd` (Task 1).
- Produces: `job-finder account limit NAME USD`, `job-finder account limit NAME --default`.

- [ ] **Step 1: Write the failing tests**

```python
def test_account_limit_set_and_default(tmp_path, capsys):
    # account add Teszt; account limit Teszt 2 → prints "Teszt: $2.00 a day."
    # account limit Teszt --default → prints "Teszt: the default, $0.50 a day."
    ...

def test_account_limit_bad_values(tmp_path, capsys):
    # "-1", "abc", unknown name, and USD together with --default: each a usage error
    # (exit code as the other UsageError tests), the stored limit unchanged
    ...

def test_account_list_shows_limit_and_today(tmp_path, capsys):
    # columns: id, name, login, limit ("$0.50*" when it is the default), today ("$0.00")
    ...
```

- [ ] **Step 2: Run them, expect FAIL.**
- [ ] **Step 3: Implement** `_account_limit` (USD parsed with `float`, a mutually exclusive
  group USD | `--default`) and the two new `account list` columns; the header line becomes
  `  id  name          login                      limit   today`.
- [ ] **Step 4: Run the tests, expect PASS.**
- [ ] **Step 5: Commit** `feat: job-finder account limit; account list shows today's spend`

### Task 4: Docs, the five checks, deploy

**Files:**
- Modify: `docs/architecture.md` (`requests.py`, `worker`, `cli.py` lines), `docs/usage.md`
  (the `account limit` command and the env var), `.env.example` if it lists the AI cap,
  `docs/roadmap.md` §8 item 14 (the daily limit: done).

- [ ] **Step 1:** Update the docs above.
- [ ] **Step 2:** The five checks from `CLAUDE.md`, all clean.
- [ ] **Step 3:** Commit `docs: the daily AI limit`; merge to `main`, push.
- [ ] **Step 4 (the author, Asus):** the usual deploy from `docs/plan-deploy-asus.md`.
  Schema 18 → 19, so a backup first; then `job-finder account limit <your account> 5`
  so your own work is never stopped.
- [ ] **Step 5:** A `docs/history.md` entry: server commit, schema 19, rollback target
  `90b8bdf` with the backup (schema 19 can't run on the old code).
