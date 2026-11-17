# Ad Reads Through the Batches API Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `job-finder collect` and `job-finder enrich` read pending ads in one Message Batch at half price, with the same facts, rows and retry rules as today.

**Architecture:** `ClaudeExtractor` splits into `params()` (one ad → request) and `answer()` (response → facts). A new `extract_batch()` sends all pending ads as one batch, polls until it ends or 30 minutes pass, and returns one result per posting. `enrich.extract_pending(batch=True)` uses it, retries invalid answers with one live call, and logs batch calls as purpose `extract_batch`, which the cost code prices at half.

**Tech Stack:** Python, `anthropic` SDK (`client.messages.batches.*`), SQLite, pytest with `httpx2.MockTransport`.

**Spec:** `docs/superpowers/specs/2026-11-17-batch-ad-reads-design.md`

## Global Constraints

- Wait at most **30 minutes** (`BATCH_MAX_WAIT = 1800`); after a timeout, cancel and wait at most **2 more minutes** (`BATCH_CANCEL_WAIT = 120`).
- Batch answers are logged in `ai_calls` with purpose **`extract_batch`**; cost = half the normal price; group "ads".
- No schema change. No change to the worker (`job_read` stays a live call).
- `EXTRACT_ATTEMPTS` (2) keeps its meaning: batch try + at most one live retry.
- `poll_delay()` is **the user's function**: signature, docstring and tests only; the body is theirs.
- Tests never really sleep: clock and sleep are injected (`tests/conftest.py` `FakeTime`).
- The five checks (CLAUDE.md) pass before every commit.

## Review Focus

1. **Credit used up when the batch is created** → reads stop, the run reports "AI extraction stopped", and one `error` row with "credit balance" in it is logged so the 07:00 Discord credit warning still fires. (Task 3 test `test_batch_credit_error_stops_and_is_counted`.)
2. **The batch doesn't end in 30 minutes** → it is cancelled, finished answers are saved, the rest stay pending for the next run and are not saved twice. (Task 2 `test_batch_timeout_cancels_and_keeps_finished`, Task 3 `test_batch_missing_answers_stay_pending`.)
3. **No pending ads** → no batch is created at all. (Task 3 `test_batch_with_nothing_pending_sends_nothing`.)
4. **Results come back in any order, some errored or expired** → matched by `custom_id`, errored ones stay pending. (Task 2 `test_batch_results_matched_by_custom_id`.)
5. **An invalid batch answer, then a failing live retry (API down)** → the ad gets no row and stays pending, like the live path today. (Task 3 `test_batch_invalid_then_live_error_stays_pending`.)

---

### Task 1: Split `ClaudeExtractor` into request and answer

**Files:**
- Modify: `src/job_finder/extract/ai.py` (`ClaudeExtractor.extract`, ~lines 162-195)
- Test: `tests/test_extract_ai.py`

**Interfaces:**
- Produces: `ClaudeExtractor.params(self, ad: AdInput) -> dict[str, Any]` (model, max_tokens, system, output_config, messages — exactly what `extract` sends today) and `ClaudeExtractor.answer(self, message: anthropic.types.Message) -> tuple[Facts, Usage]` (raises `ExtractionInvalid` as today). `extract()` = `messages.create(**params(ad))` + `answer()`, error handling unchanged.

- [ ] **Step 1: Write the failing test** `test_params_are_what_extract_sends`: capture the request body via `extractor_for(recorded("api_ok.json"), captured)`, call `extract(AD)`, and assert `captured[0] == json.loads(json.dumps(extractor.params(AD)))`.
- [ ] **Step 2:** `uv run pytest tests/test_extract_ai.py -q` → the new test fails (`params` missing).
- [ ] **Step 3:** Add `params` and `answer`; make `extract` use them.
- [ ] **Step 4:** `uv run pytest tests/test_extract_ai.py -q` → all pass (old tests prove behaviour is unchanged).
- [ ] **Step 5:** Five checks, then `git commit -m "refactor: split the ad read into request and answer"`.

### Task 2: `extract_batch()` and the user's `poll_delay()`

**Files:**
- Modify: `src/job_finder/extract/ai.py`
- Test: `tests/test_extract_batch.py` (new)

**Interfaces:**
- Consumes: Task 1's `params`, `answer`.
- Produces:
  - `BATCH_MAX_WAIT = 1800.0`, `BATCH_CANCEL_WAIT = 120.0`
  - `BatchResult = tuple[Facts, Usage] | ExtractionInvalid`
  - `def poll_delay(waited: float) -> float` — **your function**. Docstring: "Seconds to sleep before the next status check, given the seconds waited so far. Early checks catch the usual quick batch; later ones can be rarer." Body: `raise NotImplementedError`.
  - `ClaudeExtractor.extract_batch(self, ads: Mapping[int, AdInput], *, clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep, delay: Callable[[float], float] = poll_delay) -> dict[int, BatchResult]` — one entry per posting that got an answer; a missing posting id means "not read". `custom_id` is `f"posting-{posting_id}"`. Raises `ExtractorUnavailable` (via `unavailable_from` / the same `except` chain as `extract`) when creating or checking the batch fails.
  - `@runtime_checkable class BatchExtractor(FactExtractor, Protocol)` with that `extract_batch` signature.

- [ ] **Step 1: Write the failing tests** (a `MockTransport` handler that answers `POST /v1/messages/batches`, `GET /v1/messages/batches/{id}`, `POST …/cancel`, and the `results_url` as JSONL; build result lines from `recorded("api_ok.json")`):
  - `test_poll_delay_is_sane`: for `w` in `(0, 5, 60, 600, 1799)`: `0 < poll_delay(w) <= 60`; and `poll_delay(0) <= poll_delay(600)`.
  - `test_batch_sends_one_request_per_ad`: two ads → one create call with 2 requests, `custom_id`s `posting-1`, `posting-2`, each `params` equal to `extractor.params(ad)`.
  - `test_batch_results_matched_by_custom_id`: results in reverse order, one `errored`, one `expired`, one `succeeded` → only the succeeded posting is in the dict, with the right facts and usage.
  - `test_batch_invalid_answer_is_returned_not_raised`: a succeeded result with `stop_reason "max_tokens"` → the value is an `ExtractionInvalid`.
  - `test_batch_waits_with_poll_delay`: status `in_progress` twice then `ended`, `delay=lambda w: 7` → `fake_time.sleeps == [7, 7]`.
  - `test_batch_timeout_cancels_and_keeps_finished`: status never `ended` until cancel is sent, then `ended` with one succeeded result → cancel was called once, after `fake_time.now >= 1800`, and the finished posting is returned.
  - `test_batch_create_error_raises_unavailable`: create answers HTTP 400 with "Your credit balance is too low" → `ExtractorUnavailable` with `fatal` and `credit` True.
- [ ] **Step 2:** `uv run pytest tests/test_extract_batch.py -q` → fail (names missing).
- [ ] **Step 3:** Implement. Loop: retrieve; `ended` → read results; else if `clock() - start >= BATCH_MAX_WAIT` → cancel, then poll until `ended` or `BATCH_CANCEL_WAIT` more seconds; else `sleep(delay(waited))`. After a cancel that never ends, return `{}`.
- [ ] **Step 4:** Tests pass except `test_poll_delay_is_sane` (it waits for your body). Mark it `@pytest.mark.xfail(raises=NotImplementedError, strict=True)` until you write the body, so the five checks stay clean.
- [ ] **Step 5:** Five checks, `git commit -m "feat: read ads in one Message Batch"`.

### Task 3: Batch path in `enrich`

**Files:**
- Modify: `src/job_finder/enrich.py` (`extract_pending`, `_log_call`, `_extract_one`, `run_enrich`)
- Test: `tests/test_extract_run.py`

**Interfaces:**
- Consumes: `BatchExtractor`, `BatchResult` (Task 2).
- Produces: `extract_pending(..., batch: bool = False)` and `run_enrich(..., batch: bool = False)`. `_log_call` gains `purpose: str` (`"extract"` live, `"extract_batch"` for batch answers). `_extract_one` gains `attempts: int = EXTRACT_ATTEMPTS`.

Behaviour with `batch=True` and a `BatchExtractor`: nothing pending → no call. Else one `extract_batch` over all pending rows (`ad_input(row)`).
- `ExtractorUnavailable` → one `ai_calls` row (posting `None`, purpose `extract_batch`, outcome `error`, the reason), `stats.errors += 1`, `stats.stopped = reason`, return.
- facts → log `ok` (`extract_batch`), `save_extraction`, `extracted += 1`.
- `ExtractionInvalid` → log `invalid` (`extract_batch`, its usage), then `_extract_one(..., attempts=EXTRACT_ATTEMPTS - 1)` live, handled exactly like the live loop (including `ExtractorUnavailable`).
- missing → `errors += 1`, no row, no `ai_calls` row.
With `batch=False`, or an extractor without `extract_batch`: today's loop, unchanged.

- [ ] **Step 1: Write the failing tests** (give `ScriptedExtractor` an optional `batch: dict[int, BatchResult] | Exception` and an `extract_batch` that records the posting ids and returns/raises it):
  - `test_batch_saves_facts_and_logs_batch_purpose`: two ads answered → two `extractions` rows, `ai_calls` purposes `["extract_batch", "extract_batch"]`, no live calls.
  - `test_batch_with_nothing_pending_sends_nothing`: `extract_batch` never called.
  - `test_batch_invalid_is_retried_live_once`: one `ExtractionInvalid` + live answer `FACTS` → saved; outcomes `["invalid", "ok"]`, purposes `["extract_batch", "extract"]`.
  - `test_batch_invalid_then_live_error_stays_pending`: live retry raises `ExtractorUnavailable("HTTP 529", fatal=False)` → no row; posting still in `pending_extractions`.
  - `test_batch_missing_answers_stay_pending`: two ads, one answered → one row; `stats.errors == 1`; a second `run(..., batch=True)` sends only the missing posting.
  - `test_batch_credit_error_stops_and_is_counted`: `extract_batch` raises `ExtractorUnavailable("HTTP 400: Your credit balance is too low", fatal=True, credit=True)` → `stats.stopped` set; `credit_failures(db, since="2026-10-18")` == 1.
  - `test_live_mode_ignores_extract_batch`: `batch=False` with a batch-capable extractor → only `extract` used.
- [ ] **Step 2:** `uv run pytest tests/test_extract_run.py -q` → new tests fail.
- [ ] **Step 3:** Implement as above; pass `batch` through `run_enrich`.
- [ ] **Step 4:** `uv run pytest tests/test_extract_run.py tests/test_enrich.py -q` → pass.
- [ ] **Step 5:** Five checks, `git commit -m "feat: enrich reads pending ads in one batch"`.

### Task 4: Half price in the cost report, CLI wiring, docs

**Files:**
- Modify: `src/job_finder/costs.py` (`_AD_PURPOSES`, `usd`, `cost_message`), `src/job_finder/cli.py` (`_run_enrich`, the `enrich` parser, `_usage`), `docs/architecture.md`, `docs/history.md`
- Test: `tests/test_costs.py`, `tests/test_cli.py`

**Interfaces:**
- Produces: `BATCH_PURPOSES = frozenset({"extract_batch"})`; `usd(model, input_tokens, output_tokens, *, purpose: str = "") -> float` (half when `purpose in BATCH_PURPOSES`); `group_of("extract_batch") == "ads"`. `_run_enrich(..., batch: bool = True)`; `job-finder enrich --live` passes `batch=False`.

- [ ] **Step 1: Write the failing tests**:
  - `test_batch_purpose_costs_half`: `usd("claude-haiku-5-5", 1_000_000, 0, purpose="extract_batch") == 0.05`.
  - `test_batch_reads_count_as_ads`: `group_of("extract_batch") == "ads"`; a `cost_message` over one `extract_batch` row shows the halved amount under "ads".
  - `test_enrich_live_flag_reads_one_by_one` (in `tests/test_cli.py`, following how it already fakes `_run_enrich`/the extractor): `enrich --live` → `batch=False`; plain `enrich` and `collect` → `batch=True`.
- [ ] **Step 2:** Run them → fail.
- [ ] **Step 3:** Implement; pass `purpose=row["purpose"]` at every `usd(...)` call (`costs.py`, `cli.py` `_usage` twice). Add `--live` ("read ads one at a time, not in a batch").
- [ ] **Step 4:** Tests pass; five checks clean.
- [ ] **Step 5:** One line in `docs/architecture.md` under the extraction module (batch path, `extract_batch` purpose). Commit `git commit -m "feat: batch ad reads at half price in the cost report; enrich --live"`.

### Task 5: Your function, then deploy

- [ ] **Step 1 (you):** write `poll_delay()`'s body; remove the `xfail` mark; `uv run pytest tests/test_extract_batch.py -q` → pass.
- [ ] **Step 2:** Five checks, e2e (`uv run pytest tests/e2e -m e2e`), commit, merge, push.
- [ ] **Step 3 (Asus):** `git pull`, restart nothing but the next 07:00 run picks it up (the collect unit is `Type=oneshot` with no start timeout, so a 30-minute wait is fine). After the API top-up, check `job-finder usage --days 1` shows `extract_batch` rows.
