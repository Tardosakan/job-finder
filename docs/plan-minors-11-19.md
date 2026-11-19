# The deferred minors of 2026-11-19 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** close the deferred minors still open: the batch ad reads, the daily limit and the
monthly cap, the cost message, `convert_pay()`, and the Logs of five plans.

**Architecture:** small fixes in place, no new module and no migration (schema stays 22).
Two shared helpers: `expected_usd()` (what one worker request will likely cost, so a limit
is checked before the money is spent) and `resend_mirrors()` (moved out of the web so the
worker can resend a mirror refused for the daily limit).

**Tech Stack:** Python 3.14, SQLite, FastAPI, the `anthropic` SDK 2.x; Kotlin/Compose for
Part B.

**Spec:** the minors as the history and the Logs word them: `docs/history.md` entries
"Batch ad reads deployed" and "Where we are (the daily AI limit)"; the `## Log` of
`docs/plan-android-step-20.md`, `docs/plan-android-step-21.md`,
`docs/plan-minors-17-19.md`, `docs/plan-filters-form.md`, `docs/plan-ci.md`.

## Decided (2026-11-19, with the author)

- **No ad-text trimming.** Measured on the dev copy (100 ads): median 2,492 characters,
  p90 4,080, max 5,577. A cut at 3,000 saves ~10% of ad text ≈ 3% of the AI cost, and
  drops the end of 29 of 100 ads, where Hungarian ads put pay and hours ("Amit
  kínálunk"). Not worth it. Remove "Cost ideas left" from CLAUDE.md.
- **A profession.hu block still stops the whole source** (kept: polite).
- **Out of this plan:** a refused added-job read still says "Couldn't read the ad";
  `docs/plan-filters-form.md`'s minors name no concrete case ("a few edge cases") and stay
  as they are; `docs/plan-minors-17-19.md`'s rollback note to `f68bb47` is obsolete
  (schema 22 now) and is closed without code.

## Global Constraints

- The five checks clean before every commit (CLAUDE.md).
- No schema change. `web` never imports `worker`, `enrich`, `extract.ai` (tests enforce).
- New user-facing text in both `web/strings/en.toml` and `hu.toml`.
- `sw.js`'s `CACHE` bumped if `offline.html` changes (it should not here).

## Review Focus

1. A batch whose **creation** fails for a passing error is read one at a time; a batch
   that was created and then fails must **not** be read again live (it is paid for).
2. A limit of 0 refuses every AI request; a limit exactly reached refuses; `nan`, `inf`
   and negative env values stop the CLI at start-up with a clear message.
3. A mirror refused for the daily limit is resent once the next day (not every hour,
   not twice); one refused for another reason waits for Retry as before.
4. The cost message near a clock change (2026-10-25 and 2026-03-29, Europe/Budapest)
   counts exactly 24 hours of credit failures.
5. `convert_pay()` gives the same numbers as today for every non-half case.

---

## Part A: the server (this repo)

### Task 1: The batch: count unanswered ads, fall back when the batch can't start

**Files:**
- Modify: `src/job_finder/extract/ai.py` (`extract_batch`, new `BatchNotStarted`)
- Modify: `src/job_finder/enrich.py` (`extract_pending`, `_extract_batched`)
- Test: `tests/test_extract_batch.py`,
  `tests/test_enrich.py`

**Interfaces:**
- Produces: `class BatchNotStarted(ExtractorUnavailable)` in `extract/ai.py`, raised by
  `extract_batch` only when `batches.create` fails with a non-fatal error (fatal errors
  stay plain `ExtractorUnavailable(fatal=True)`).
- Produces: `_extract_live(conn, extractor, pending, *, run_id, now) -> ExtractStats` in
  `enrich.py`: today's one-at-a-time loop, moved out of `extract_pending` unchanged.

- [ ] **Step 1: Failing tests**
  - `test_batch_logs_unanswered_kinds`: a fake batch with results succeeded ×1, errored ×2,
    expired ×1 → `caplog` has one WARNING naming `2 errored` and `1 expired`.
  - `test_batch_create_passing_error_raises_not_started`: `batches.create` raises
    `anthropic.APIConnectionError` → `BatchNotStarted`, `fatal is False`.
  - `test_batch_create_credit_error_stays_fatal`: create raises a 400 with "credit balance"
    → `ExtractorUnavailable` with `fatal=True`, not `BatchNotStarted`.
  - `test_batched_falls_back_to_live_when_not_started` (enrich): extractor whose
    `extract_batch` raises `BatchNotStarted` and whose `extract` answers → every pending
    ad saved, `stats.stopped is None`, one `ai_calls` row `extract_batch`/`error` and the
    ads' rows with purpose `extract`.
  - `test_batched_error_after_create_does_not_go_live`: `extract_batch` raises a plain
    non-fatal `ExtractorUnavailable` → `extractor.extract` never called (Review Focus 1).
  - `test_batched_logs_ads_left_pending`: results missing 2 of 3 ads → a WARNING
    "2 ads without an answer stay pending".
- [ ] **Step 2: Run them, see them fail.** `uv run pytest tests/test_enrich.py tests/test_extract_batch.py -k "batch" -v`
- [ ] **Step 3: Implement.** Give `batches.create` its own `with _api_errors()` and turn a
  non-fatal error there into `BatchNotStarted`. In the results loop, count
  `item.result.type` values other than `succeeded` (`errored`, `expired`, `canceled`) and
  log them once. In `_extract_batched`, catch `BatchNotStarted` first: log the call as
  today, then `return _extract_live(...)`.
- [ ] **Step 4: Tests pass**, then the five checks.
- [ ] **Step 5: Commit** `fix(enrich): a batch that can't start reads live; count unanswered ads`

### Task 2: The limits: check the request's likely cost, refuse bad env values

**Files:**
- Modify: `src/job_finder/worker.py` (`process_next`), `src/job_finder/config.py`,
  `src/job_finder/cli.py` (`_account_list`)
- Test: `tests/test_worker.py`, `tests/test_config.py`,
  `tests/test_accounts.py`

**Interfaces:**
- Produces in `worker.py`: `EXPECTED_USD: Mapping[Kind, float]` and
  `expected_usd(kind: Kind) -> float`. Values (from the `ai_calls` estimates, rounded up):
  `cv_import` 0.03, `cv_translate` 0.03, `cv_mirror` 0.03, `cv_tailor` 0.02,
  `filters_draft` 0.01, `job_read` 0.001.
- Rule for both the monthly cap and the daily limit: refuse when
  `spent + expected_usd(kind) > limit` (so a limit of 0 still refuses everything).

- [ ] **Step 1: Failing tests**
  - `test_daily_limit_refuses_when_the_request_would_cross_it`: limit 0.50, spent 0.49,
    a `cv_tailor` → refused `cv.error.daily_limit`.
  - `test_daily_limit_lets_a_request_that_fits`: spent 0.40, `cv_tailor` → done.
  - `test_monthly_cap_counts_the_request_too`: same shape for `cv.error.cap`.
  - `test_zero_limit_refuses_everything` (keep if it exists).
  - `test_env_limit_must_be_finite_and_not_negative`: for `JOB_FINDER_AI_DAILY_LIMIT_USD`
    and `JOB_FINDER_AI_MONTHLY_CAP_USD` each of `"-1"`, `"inf"`, `"nan"` →
    `load_settings` raises `ValueError` whose message names the variable.
  - `test_account_list_reads_the_limit_once`: an account with its own limit and one
    without → `$x.xx` and `$0.50*` as today (this pins the output; the change is the
    single read).
- [ ] **Step 2: Run them, see them fail.**
- [ ] **Step 3: Implement.** A small `_money(env, name, default) -> float` in `config.py`
  that refuses `not math.isfinite(v) or v < 0`. In `_account_list`, use the `own` value
  already read: `own if own is not None else default`; drop the `daily_limit_of` call.
- [ ] **Step 4: Tests pass**, then the five checks.
- [ ] **Step 5: Commit** `fix(limits): check the request's likely cost; refuse bad env limits`

### Task 3: Resend what the daily limit refused; say so on Filters

**Files:**
- Modify: `src/job_finder/db/requests.py` (new `resend_mirrors`), `src/job_finder/web/app.py`
  (`cv_mirror_retry` uses it), `src/job_finder/worker.py` (`run_worker`'s hourly step),
  `src/job_finder/web/api.py` (`FiltersOut`) and `filters_reply`, `src/job_finder/web/static/filters.js`,
  `src/job_finder/web/strings/en.toml`, `hu.toml`
- Test: `tests/test_worker.py`, the existing mirror Retry tests,
  `tests/test_filters.py`

**Interfaces:**
- Produces in `db/requests.py`: `resend_mirrors(conn, profile_id: int, *, at: datetime,
  final: Collection[str]) -> int`: today's body of the web's Retry loop (queue each unsent
  mirror again, oldest first, and empty the old row's `input`); returns how many.
- Produces in `worker.py`: `resend_refused(conn, settings, *, now: datetime) -> int`,
  called next to `_expire` in the hourly step and once at start-up. For each account:
  mirrors refused with `cv.error.daily_limit` on an earlier local day → `resend_mirrors`;
  the newest `filters_draft` refused with `cv.error.daily_limit` on an earlier day, form
  still `empty`, no open `filters_draft` → queue it again with the same `source_cv_id`.
  Skips an account whose spend today plus `expected_usd(kind)` passes its limit.
- Produces on `FiltersOut`: `draft_note: str | None`: the newest `filters_draft` of the
  account when the form is still empty: open → `filters.draft.working`; refused for the
  limit → `filters.draft.limit`; failed → `filters.draft.failed`; else None.
  - en: "Filling in your filters from your CV…" / "Today's AI limit is used up: your
    filters will be filled in from your CV tomorrow." / "Couldn't fill in your filters
    from your CV. Set them below."
  - hu: "A szűrőidet a CV-d alapján töltjük ki…" / "A mai AI-keret elfogyott: a szűrőidet
    holnap töltjük ki a CV-d alapján." / "Nem sikerült kitölteni a szűrőidet a CV-d
    alapján. Állítsd be őket lent."
  - The Android app ignores the new field (no app change needed).

- [ ] **Step 1: Failing tests**
  - `test_mirror_refused_for_the_limit_is_resent_the_next_day`: refused yesterday →
    one new queued `cv_mirror` with the old input; old row's input NULL.
  - `test_mirror_refused_today_waits`: refused today → nothing queued.
  - `test_resend_runs_once`: two calls → one new request (Review Focus 3).
  - `test_mirror_failed_for_another_reason_waits_for_retry`.
  - `test_filters_draft_refused_is_resent_while_the_form_is_empty`, and
    `..._not_when_the_form_was_saved`.
  - `test_resend_skips_an_account_still_over_its_limit`.
  - `test_filters_reply_says_the_limit_note` (en and hu) and `..._no_note_once_filled`.
  - The existing Retry endpoint tests stay green.
- [ ] **Step 2: Run them, see them fail.**
- [ ] **Step 3: Implement.** `filters.js` shows `draft_note` as one muted line above the
  form when present (the same style as the page's other notes).
- [ ] **Step 4: Tests pass**, the five checks, and `uv run pytest tests/e2e -m e2e -k filters`.
- [ ] **Step 5: Commit** `feat(worker): resend what the daily limit refused; Filters says so`

### Task 4: The cost message and `convert_pay()`

**Files:**
- Modify: `src/job_finder/costs.py`, `src/job_finder/db/extractions.py`
  (`credit_failures`), `src/job_finder/pay.py`
- Test: `tests/test_costs.py`, `tests/test_pay.py`

**Interfaces:**
- `credit_failures(conn, *, since: datetime) -> int` (was an ISO string): compares
  `julianday(at) >= julianday(?)`, so stamps with different UTC offsets compare as moments.

- [ ] **Step 1: Failing tests**
  - `test_credit_window_across_the_autumn_change`: now = 2026-10-25 07:00+01:00; a credit
    failure at 2026-10-24T07:30+02:00 (23.5 h before) counts; one at 06:30+02:00 (24.5 h)
    doesn't. Same for spring: now 2026-03-29 07:00+02:00.
  - `test_cost_message_names_other_failures`: yesterday only 3 `error` calls, none for
    credit → the message has "3 AI calls failed yesterday" (and no credit warning).
  - `test_convert_pay_rounds_an_exact_half_up`: pick a case that lands exactly on 5 Ft
    with `Fraction` but below it in float (search a few `(figure, weekly_hours)` pairs in
    the test: `40`-hour week, month → hour); expect the higher 10 Ft step.
  - Keep every existing `convert_pay` test (Review Focus 5).
- [ ] **Step 2: Run them, see them fail.**
- [ ] **Step 3: Implement.** `WEEKS_PER_MONTH` becomes `Fraction(22, 5)`; `months` holds
  `Fraction`s; `one()` rounds with `(converted + Fraction(step, 2)) // step * step`. In
  `cost_message`, sum `row["failed"]` of yesterday's rows minus credit ones of yesterday;
  when above 0 add `"{n} AI calls failed yesterday (not for credit): see job-finder usage."`.
- [ ] **Step 4: Tests pass**, then the five checks.
- [ ] **Step 5: Commit** `fix(costs): a clock change keeps 24 h; name non-credit failures; exact pay rounding`

### Task 5: The test kit and migrations (Logs of `plan-ci.md`, `plan-minors-17-19.md`)

**Files:**
- Modify: `tests/kinds.py`, `tests/test_kinds.py`, `tests/conftest.py`, `pyproject.toml`
  (`addopts`), `tests/e2e/conftest.py`, `tests/e2e/test_phone.py` (`swipe`),
  `.github/workflows/ci.yml`, `src/job_finder/db/migrate.py` (`_statements`)
- Test: `tests/test_kinds.py`, `tests/test_db.py`

- [ ] **Step 1: Failing tests**
  - `test_kind_reads_parts_below_tests_only`: `/x/e2e/repo/tests/test_pay.py` → not `e2e`.
  - `test_known_labels`: a `cli.main` test file is `integration`; `test_email_alerts.py`
    and `test_kinds.py` are `unit` (read each file first; if one really is the other kind,
    fix the expectation and say why in the Log).
  - `test_statements_trailing_block_comment`: `"CREATE TABLE a(x);\n/* end */\n"` →
    one statement.
- [ ] **Step 2: Run them, see them fail.**
- [ ] **Step 3: Implement.**
  - `kinds.py`: use the path relative to the `tests` folder.
  - `_statements`: after the last `;`, drop `/* … */` blocks and `--` lines before asking
    "anything left?".
  - The default deselect moves from `addopts` to `pytest_collection_modifyitems` in
    `tests/conftest.py`: e2e/performance items are deselected only when no `-m` was given
    and the item's file was not named on the command line. Check by hand:
    `uv run pytest tests/e2e/test_phone.py::test_swipe_right_saves_the_job` runs it;
    `uv run pytest` skips e2e; `uv run pytest -m unit` gives unit only.
  - E2E server output goes to a temp file, not a `PIPE`; the failure message reads it.
  - `swipe`: wait for the decision's own POST (its URL as `swipe.js` sends it).
  - CI: jobs run on `pull_request` only for forks
    (`github.event_name != 'pull_request' || github.event.pull_request.head.repo.fork`).
- [ ] **Step 4:** the five checks, the hand checks above, `uv run pytest tests/e2e -m e2e`.
- [ ] **Step 5: Commit** `test: kinds below tests/, -m and node ids, e2e output to a file; migrate: trailing block comment`

## Part B: the app (`job-finder-android`, built on Windows)

### Task 6: The app's minors (Logs of steps 20, 21 and minors 17–19)

Each one: a failing Robolectric/Compose test where it can be tested, then the fix; a fix
that turns out bigger than ~20 lines goes back to the author as a question instead.

- [ ] A fading-out List/Saved row is not tappable during its fade
  (`fadingRowIgnoresTaps`).
- [ ] After Undo, the old top card animates from 0.95 to full size, not one jump.
- [ ] Taps outside the growing shape don't reach the Feed during the grow
  (`tapBesideTheGrowDoesNothing`).
- [ ] `holdFor()`: remove it if the grow alone keeps the Feed (the Log says it does
  nothing), or fix its KDoc; same for `growClose()`'s ignored `targetContentZIndex`.
- [ ] Navigating during the grow keeps the clip (no one-frame flash) — test if possible,
  else a phone check.
- [ ] The grow starts from the icon's bounds, not the 48 dp touch target (phone check).
- [ ] Test: the catch-up with `/api/cv` down, then a CV change from the gap → 0 CV posts.
- [ ] `CvSeenStore.setBlockedSince`: rewrite the if/else so the formatter keeps it short.
- [ ] All app checks clean; commit per item group; phone check of the grow and Undo.

## Finish

- [ ] `docs/history.md` entry; CLAUDE.md "Deferred minors left" and "Cost ideas left"
  updated; each plan's Log gets "closed 2026-11-19 by `docs/plan-minors-11-19.md`".
- [ ] Deploy on the Asus after the night run proves `anthropic` 2.x (no migration).
- [ ] `/graphify . --update`.

## Log

- 2026-11-19: planned and built inline (native). Server `feat/minors-11-19`, app
  `feat/minors-11-19` (`bb89b5e`). Server 2631 tests, e2e 56; app 654 unit tests.
- Final review (fresh reviewer, Opus): 0 Critical, 0 Important, 5 Minor; Minor 2 (a bad
  `.env` value ended in a traceback) re-graded and fixed.
- Rulings: Undo eases the old top card from full size to 0.95 (the plan's line had the
  direction backwards; the step 20 Log is right); the autumn test example corrected
  (08:30+02:00 is 23.5 h before, 07:30+02:00 is 24.5 h); the Filters note is a template
  banner (the page is server-rendered); resend picks each account's newest refused
  request, so it fires once.
- Not done (the author's, each needs a phone check): a fading List/Saved row is
  tappable; taps beside the growing shape reach the Feed; a navigation during the grow
  drops the clip for one frame; the grow starts from the 48 dp touch target.
- Final: minor (deferred): `BatchNotStarted` may follow a create that did reach the
  server (timeout/5xx: an orphan batch bills cents); `resend_refused` checks room for one
  mirror but resends every unsent one; `CardStack`'s `previousTop` is state (one extra
  recomposition); CI tests a same-repo PR's branch head, not its merge result.
