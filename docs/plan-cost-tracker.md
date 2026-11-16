# The AI cost tracker and the log fix — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** when Anthropic refuses a call, the log and `ai_calls` keep its message, and
credit errors are spotted. Every morning a Discord message in its own channel says what
the AI cost yesterday and this month, and warns when calls failed for credit.
`job-finder usage` splits the cost by purpose and can write CSV for a spreadsheet.

**Architecture:** server only, no app change. One helper turns an Anthropic error into
`ExtractorUnavailable` with the message and a `credit` flag. Migration 0018 adds
`ai_calls.error`. A new module `costs.py` sums `ai_calls` rows into dollars per purpose
group. The morning `collect` sends the cost message, because the worker's unit may only
reach Anthropic (`IPAddressAllow` in `job-finder-worker.service`), not Discord.

**Tech Stack:** Python, SQLite, `anthropic` SDK, `httpx` (Discord), argparse.

**Spec:** the chat of 2026-11-16 (the author approved the design: daily Discord message
in its own channel, nothing in the app, data usable as a table, warn when calls fail for
credit). Roadmap: `docs/roadmap.md` §8 item 13 (5) "Claude API cost per day".

## Not in this plan

- Anything in the Android app or the web app (the author: "I don't want it in the app").
- The real Anthropic balance: a normal API key can't read it. We only know our own spend.
- A Discord alert straight from the worker during the day: its unit can't reach Discord.
  A credit failure in the worker reaches Discord at the next morning run; the phone
  still shows `cv.error.ai_down` right away.
- A new phone message for "credit empty" (would need an app string).

## Global Constraints

- The five checks (`CLAUDE.md`) before every commit; test-first.
- A credit error is an Anthropic `APIStatusError` whose message contains
  `credit balance` (case-insensitive). Today's text: "Your credit balance is too low to
  access the Anthropic API. Please go to Plans & Billing to upgrade or purchase credits."
- The reason keeps at most **200** characters of Anthropic's message:
  `HTTP <status>: <message>`.
- New setting `DISCORD_COST_WEBHOOK_URL` → `Settings.discord_cost_webhook_url`. Unset:
  the cost message goes to `DISCORD_WEBHOOK_URL`. Both unset: no message.
- Never log a webhook URL (see `notify.send_discord`).
- Purpose groups in the message: **ads** = `extract`, `job_read`; **CVs** = every
  `cv_*`; **other** = everything else (`filters_draft`, …).
- The web app still must not import `enrich`, `worker`, `extract.ai`, `cv.ai`
  (`costs.py` is imported only by the CLI).

## Review Focus

1. **A day with no AI calls and no failures:** no cost message (no daily noise). Test
   `test_no_calls_no_cost_message` (Task 4).
2. **A model missing from `PRICES_PER_MTOK`:** counted at the highest price, as
   `price_of()` does for the cap, and the CSV still has a number. Test
   `test_unknown_model_counts_at_highest_price` (Task 3).
3. **A credit error in the morning's own ad reading:** enrich stops at once (fatal), not
   after `MAX_ERRORS_IN_ROW` calls. Test `test_credit_error_is_fatal` (Task 1).
4. **An Anthropic error with no JSON body** (proxy page, empty body): the reason is still
   `HTTP <status>` and nothing crashes. Test `test_error_without_body` (Task 1).
5. **Discord is down at 07:00:** the run's result and exit code don't change. Test
   `test_cost_message_failure_keeps_exit_code` (Task 4).

---

### Task 1: Anthropic's message in the reason, and the credit flag

**Files:**
- Modify: `src/job_finder/extract/ai.py:106-156` (the class and its `except` blocks)
- Modify: `src/job_finder/cv/ai.py:396-405`, `src/job_finder/extract/heading.py:84-91`
- Test: `tests/test_extract_ai.py`, `tests/test_cv_ai.py`

**Interfaces:**
- Produces: `ExtractorUnavailable(reason: str, *, fatal: bool, credit: bool = False)`
  with `.credit`; `unavailable_from(exc: anthropic.APIStatusError) -> ExtractorUnavailable`
  in `extract/ai.py`; constant `CREDIT_PHRASE = "credit balance"`.

- [ ] **Step 1: Write the failing tests** in `tests/test_extract_ai.py`. Let the fake's
  error message be a parameter (today it's always `"x"`):

```python
CREDIT = "Your credit balance is too low to access the Anthropic API."

def test_reason_keeps_the_message():
    with pytest.raises(ExtractorUnavailable) as exc:
        extractor_for(500, message="Overloaded").extract(AD)
    assert exc.value.reason == "HTTP 500: Overloaded"
    assert not exc.value.credit

def test_credit_error_is_fatal():
    with pytest.raises(ExtractorUnavailable) as exc:
        extractor_for(400, message=CREDIT).extract(AD)
    assert exc.value.credit and exc.value.fatal
    assert exc.value.reason.startswith("HTTP 400: Your credit balance")

def test_long_message_is_cut_to_200():
    with pytest.raises(ExtractorUnavailable) as exc:
        extractor_for(400, message="a" * 500).extract(AD)
    assert exc.value.reason == "HTTP 400: " + "a" * 200

def test_error_without_body():  # the fake answers 502 with a plain-text body
    with pytest.raises(ExtractorUnavailable) as exc:
        extractor_for(502, body="Bad gateway").extract(AD)
    assert exc.value.reason.startswith("HTTP 502")
```

  In `tests/test_cv_ai.py`, one test: a 400 with `CREDIT` from `Tailor.tailor_cv` gives
  `credit=True`.

- [ ] **Step 2: Run them, expect FAIL** (`reason == "HTTP 500"`, no `credit`):
  `uv run pytest tests/test_extract_ai.py tests/test_cv_ai.py -v`

- [ ] **Step 3: Implement.** Add `credit` to `ExtractorUnavailable`. Write
  `unavailable_from()`: the message from `exc.body["error"]["message"]` when the body is
  that JSON shape, else none; `credit` when `CREDIT_PHRASE` is in it (casefold);
  `fatal = credit`. Use it in the three `except anthropic.APIStatusError` blocks (keep
  the 401/403 blocks before it as they are).

- [ ] **Step 4: Run the tests again, expect PASS**, then all five checks.

- [ ] **Step 5: Commit** `fix: keep Anthropic's error message and spot credit errors`

### Task 2: `ai_calls.error`, and the worker logs its failed calls

**Files:**
- Create: `src/job_finder/db/migrations/0018_ai_call_error.sql`
- Modify: `src/job_finder/db/extractions.py:74-100` (`log_ai_call`),
  `src/job_finder/enrich.py:186-188,218-237`, `src/job_finder/worker.py:684-686,817-819,825-845`
- Test: `tests/test_db.py:35` (17 → 18), `tests/test_enrich.py`, `tests/test_worker.py`

**Interfaces:**
- Consumes: `ExtractorUnavailable.reason` (Task 1).
- Produces: column `ai_calls.error TEXT` (NULL unless outcome is `error`);
  `log_ai_call(..., error: str | None = None)`.

- [ ] **Step 1: Write the failing tests.** `test_db.py`: `LATEST_VERSION == 18`.
  `test_enrich.py`: with a fake extractor raising
  `ExtractorUnavailable("HTTP 400: Your credit balance is too low", fatal=True, credit=True)`,
  the `ai_calls` row has `outcome == "error"` and that `error`.
  `test_worker.py` `test_failed_call_is_logged`: a `cv_tailor` request whose fake tailor
  raises the same → request ends `failed` with `cv.error.ai_down` **and** one `ai_calls`
  row `purpose="cv_tailor", outcome="error"`, the reason in `error`, 0 tokens. Same for
  the small reads (the `_AiDown` path at line 817).
- [ ] **Step 2: Run, expect FAIL** (no column; the worker logs nothing on failure).
- [ ] **Step 3: Implement.** Migration: `ALTER TABLE ai_calls ADD COLUMN error TEXT;`.
  `log_ai_call` writes `error`. Enrich's and the worker's `_log_call` take
  `error: str | None = None`; the `except ExtractorUnavailable` blocks log
  `outcome="error"`, `Usage(0, 0)`, `error=down.reason`. Worker spend doesn't change
  (0 tokens).
- [ ] **Step 4: Run, expect PASS**, then the five checks.
- [ ] **Step 5: Commit** `feat: ai_calls keeps why a call failed; the worker logs failed calls`

### Task 3: `costs.py` and the new `job-finder usage`

**Files:**
- Create: `src/job_finder/costs.py`
- Modify: `src/job_finder/db/extractions.py:103-110` (`usage_by_day` →
  `usage_rows`), `src/job_finder/cli.py:205-207,994-1011`
- Test: `tests/test_costs.py` (new), `tests/test_cli.py:234-258`

**Interfaces:**
- Produces:
  - `usage_rows(conn, *, since: str, until: str | None = None) -> list[sqlite3.Row]` with
    `day, purpose, model, calls, failed, input_tokens, output_tokens` (`failed` = outcome
    `error`), grouped by day, purpose and model, newest day first. `since` and `until`
    are ISO days, `until` exclusive.
  - `costs.usd(model: str, input_tokens: int, output_tokens: int) -> float` (prices from
    `config.price_of()`).
  - `costs.group_of(purpose: str) -> Literal["ads", "CVs", "other"]`.
  - `costs.CSV_HEADER = ("day", "purpose", "model", "calls", "failed", "input_tokens", "output_tokens", "usd")`.

- [ ] **Step 1: Write the failing tests.** `tests/test_costs.py`:
  `test_usd_haiku` (`usd("claude-haiku-5-5", 3000, 1000) == pytest.approx(0.0008)`),
  `test_unknown_model_counts_at_highest_price`, `test_group_of`
  (`extract`/`job_read` → ads, `cv_tailor` → CVs, `filters_draft` → other).
  `tests/test_cli.py`: update `test_usage_sums_tokens`: the line now has the purpose:
  `"extract  claude-haiku-5-5  calls 2  failed 0  in 3,000  out 1,000  ≈ $0.0008"`;
  new `test_usage_csv`: `usage --csv` prints `CSV_HEADER` as the first line and
  `<today>,extract,claude-haiku-5-5,2,0,3000,1000,0.0008` (4 decimals, no `$`).
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** `usage` gets `--csv` (`csv.writer` on stdout). The text
  form keeps the total line at the end. `usage_by_day` has no other caller: rename it.
- [ ] **Step 4: Run, expect PASS**, then the five checks.
- [ ] **Step 5: Commit** `feat: usage by purpose, and as CSV`

### Task 4: the morning cost message on Discord

**Files:**
- Modify: `src/job_finder/costs.py`, `src/job_finder/config.py:37,70`,
  `src/job_finder/cli.py:395-447` (`_collect`), `src/job_finder/db/extractions.py`
- Modify: `docs/plan-deploy-asus.md:206` (the `.env` example gets
  `DISCORD_COST_WEBHOOK_URL=`)
- Test: `tests/test_costs.py`, `tests/test_cli.py`, `tests/test_config.py`

**Interfaces:**
- Consumes: `usage_rows`, `usd`, `group_of` (Task 3); `ai_calls.error` (Task 2).
- Produces: `credit_failures(conn, *, since: str) -> int` in `db/extractions.py` (rows with
  `outcome = 'error' AND error LIKE '%credit balance%'` and `at >= since`);
  `costs.cost_message(conn, *, now: datetime, cap_usd: float) -> str | None`.

- [ ] **Step 1: Write the failing tests** (`tests/test_costs.py`, `now` = 2026-11-17 07:00):

```python
def test_cost_message(conn):
    # yesterday: one extract call ≈ $0.05, one cv_tailor ≈ $1.15; earlier this month $2.20 more
    assert cost_message(conn, now=NOW, cap_usd=5.0) == (
        "AI cost yesterday ≈ $1.20 (ads $0.05, CVs $1.15)\n"
        "This month ≈ $3.40 of the $5.00 cap"
    )

def test_credit_failures_add_a_warning(conn):
    # plus two error rows with a credit reason in the last 24 h
    assert cost_message(conn, now=NOW, cap_usd=5.0).endswith(
        "\n⚠ AI credit empty: 2 calls failed in the last 24 h. "
        "Top up at console.anthropic.com → Billing."
    )

def test_no_calls_no_cost_message(conn):
    assert cost_message(conn, now=NOW, cap_usd=5.0) is None
```

  `test_config.py`: `DISCORD_COST_WEBHOOK_URL` lands in `discord_cost_webhook_url`.
  `test_cli.py` (same `send_discord` fake as line 96): `test_cost_message_goes_to_cost_channel`
  (posted to the cost URL; with it unset, to the alert URL);
  `test_cost_message_failure_keeps_exit_code` (`send_discord` returns False → `collect`
  still exits 0).
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** "Yesterday" is the calendar day before `now`; "this month" is
  `now`'s month, all AI calls (not only the worker's, unlike `worker_spend_usd()`). Show
  a group only when it cost something; dollars with 2 decimals. In `_collect`, after the
  run's own alert, send `cost_message(...)` when it isn't None, to
  `settings.discord_cost_webhook_url or settings.discord_webhook_url`. Use
  `send_discord`; it already swallows Discord errors.
- [ ] **Step 4: Run, expect PASS**, then the five checks.
- [ ] **Step 5: Commit** `feat: the morning AI cost message on Discord`

### Task 5: check the prices, then deploy

- [ ] **Step 1: Check `PRICES_PER_MTOK`** (`config.py:19-23`) against Anthropic's current
  prices (the claude-api skill's pricing). If a price differs: fix it and the numbers in
  the tests that use it, run the five checks, commit `fix: current model prices`.
- [ ] **Step 2: The author:** in Discord, create a channel (e.g. `#ai-cost`) → its
  settings → Integrations → Webhooks → New Webhook → copy URL.
- [ ] **Step 3: Merge and push**, then deploy on the Asus as in `docs/plan-deploy-asus.md`:
  backup, `git pull`, `uv sync`, `job-finder init` (schema 18), add
  `DISCORD_COST_WEBHOOK_URL=<url>` to `/srv/job-finder/.env`, restart
  `job-finder-web` and `job-finder-worker` (the web app refuses the old schema).
- [ ] **Step 4: Check:** `uv run job-finder usage --days 3` shows purposes; the next
  07:00 run posts the cost message in the new channel (no extra manual `collect`: it
  would fetch the boards and spend credit again). Write the deploy in `docs/history.md`.
