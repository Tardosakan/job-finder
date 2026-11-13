# Add a job by hand (server + web) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** paste a whole job ad (and an optional link) on Saved; the job is saved at once,
the worker reads its title, company and facts, and "Make CV" works as for any saved job.

**Architecture:** a hand-added job is a `postings` row with `source = 'added'` and a new
`owner_id` (its account); every collector, feed and dedup query skips owned postings. The
pasted text is its `posting_details` row, and a like decision is made on save, so Saved
and the CV flow work unchanged. A new `ai_requests` kind, `job_read`, has the worker read
the heading (a new small Haiku call) and the facts (the existing extractor, unchanged).

**Tech Stack:** Python 3.12, SQLite, FastAPI + Jinja, plain JS (server repo). Android is
the next plan (`docs/plan-android-step-18.md`, written after the web is checked).

**Spec:** `docs/superpowers/specs/2026-11-13-add-job-by-hand-design.md`

## Correction to the spec (found while planning)

There is no "unsave" today: Saved only has Undo of the latest swipe (`undo_last`). So the
spec's "Unsave deletes it, Undo works" becomes: **Remove** (added jobs only, with a
confirm) deletes the job at once; a like of an added job undone by Undo leaves an orphan
posting that the worker's hourly cleanup deletes. The web Saved page has no detail view
(a row opens the ad's site), so the title/company edit sits on the Saved row.

## Global Constraints

- The five checks before every commit; test-first.
- Migration `0015_added_jobs.sql`, `LATEST_VERSION == 15`; only the CLI migrates.
- The web never imports `extract.ai`, `cv.ai`, `worker` or the new `extract.heading`
  (`tests/test_web.py::COSTLY` gets `job_finder.extract.heading`).
- The extraction prompt and `PROMPT_VERSION` don't change.
- Real ads never go into the repo: test ads are invented (as `docs/design/` "Minta Anna").
- Values: paste at most `MAX_PASTE_CHARS = 30_000` characters; the short warning uses
  `cv.ad.MIN_AD_CHARS` (600 non-space); title 1–200 characters, company 0–200 (empty →
  NULL); link empty or `http(s)://…`, at most 2,000 characters.
- `source = 'added'`, `source_id` = a random hex (`secrets.token_hex(8)`), `url = ''` when
  no link, `first_seen = last_seen =` the add day, `title = ''` until read.
- The fallback title shown for `title = ''` is the string `saved.added_job` = "Added job".
- POSTs are JSON and same-site (existing middleware); every query is scoped by the
  request's `profile_id`.

## Review Focus

1. **Another account** sees, edits, removes or makes a CV from an added job → 404 every
   time (Task 4 tests each route with a second account).
2. **The collector touches an added job:** fetches its link, closes it, marks it a
   duplicate, drops its text or re-extracts it → never (Task 2's "skipped by" test).
3. **A paste in another script or with odd whitespace** (only spaces/newlines, emoji,
   30,001 characters) → blank is refused (422), over the cap is refused, emoji kept as is.
4. **The AI fails or the cap is reached** while reading → the row shows "Couldn't read"
   with Try again; the title stays `fallback_title(text)` or "Added job" (Task 3).
5. **An applied added job** → Remove refused (409), its CV kept forever like other
   applied ones (Task 4).

---

### Task 1: Schema 15 and the added-job store

**Files:**
- Create: `src/job_finder/db/migrations/0015_added_jobs.sql`
- Create: `src/job_finder/db/added.py`
- Modify: `src/job_finder/db/requests.py` (`Kind`, `AI_KINDS` get `"job_read"`)
- Test: `tests/test_added_store.py`, `tests/test_db.py` (schema pin 14 → 15)

**Interfaces:**
- Produces:
  - `add_job(conn, profile_id: int, *, text: str, link: str | None, at: datetime) -> AddedJob`
    (`AddedJob(posting_id: int, decision_id: int)`, a NamedTuple): inserts the posting,
    its `posting_details` row (`status 'ok'`, `origin 'page'`, the text), a `like`
    decision (score 0, hidden 0, reasons `[]`, `facts_source 'ai'`, fingerprint `''`) and
    queues a `job_read` request with that `decision_id`. One transaction is the caller's.
  - `set_heading(conn, profile_id: int, decision_id: int, *, title: str, company: str | None) -> bool`
    (False: not this account's added job).
  - `remove_added(conn, profile_id: int, decision_id: int) -> Literal["removed", "applied", "unknown"]`
    (deletes the posting under `secure_delete`; cascades take details, extractions,
    decision, requests, CVs).
  - `drop_orphans(conn) -> int`: deletes owned postings with no decision.
  - `added_text(conn, decision_id: int) -> tuple[int, str] | None`: (posting id, text).

- [ ] **Step 1: Write the migration test and store tests** in `tests/test_added_store.py`:
  `test_add_job_saves_a_like_with_the_text` (Saved lists it via `saved_jobs()`, title
  `''`, `url ''` without a link, the request queued as `job_read`),
  `test_set_heading_only_for_the_owner`, `test_set_heading_empty_company_is_null`,
  `test_remove_added_deletes_everything` (no posting, details, extraction, decision,
  request left), `test_remove_added_refuses_applied` (→ `"applied"`, nothing deleted),
  `test_remove_added_found_job_is_unknown` (a collector posting → `"unknown"`),
  `test_drop_orphans_after_undo` (`undo_last` then `drop_orphans` → 1, found postings
  untouched). In `test_db.py`, the schema pin becomes 15.
- [ ] **Step 2: Run them:** `uv run pytest tests/test_added_store.py tests/test_db.py -q`
  → FAIL (no module / no column).
- [ ] **Step 3: Write `0015_added_jobs.sql`:** `ALTER TABLE postings ADD COLUMN owner_id
  INTEGER REFERENCES profiles (id) ON DELETE CASCADE;` an index on `owner_id`; rebuild
  `ai_requests` with `'job_read'` in the kind CHECK, as `0013_filters_form.sql` does.
- [ ] **Step 4: Write `db/added.py`** and add `"job_read"` to `Kind` and `AI_KINDS`.
- [ ] **Step 5: Run the tests** → PASS; then the five checks.
- [ ] **Step 6: Commit** `feat(db): hand-added jobs, schema 15`.

### Task 2: The collector, feed and dedup skip added jobs

**Files:**
- Modify: `src/job_finder/db/postings.py` (`active_postings`, `mark_reposts`,
  `_promote_reposts`, `_mark_cross_source`, `recent_postings`),
  `src/job_finder/db/details.py` (`pending_details`, `alert_detail_candidates`,
  `feed_detail_candidates`, `refetchable_postings`),
  `src/job_finder/db/extractions.py` (`pending_extractions`),
  `src/job_finder/db/tailored.py` (`_LIVE`)
- Test: `tests/test_added_store.py`

**Interfaces:**
- Consumes: `add_job()` (Task 1).
- Produces: owned postings are invisible to the collector and the feed; `job_live()` is
  True for an owned posting whatever its `last_seen`.

- [ ] **Step 1: Write `test_added_job_skipped_by_collector_and_feed`:** one added job,
  `today` 30 days after it; assert it is in none of `active_postings`, `pending_details`,
  `alert_detail_candidates`, `feed_detail_candidates`, `refetchable_postings`,
  `pending_extractions`, `recent_postings`, `ranked_jobs(...).visible + .hidden` (its
  owner's and another account's), and that `mark_duplicates()` leaves it and a found
  posting with the same title/company/place alone. And
  `test_added_job_stays_live` (`job_live()` True 30 days on; `expire()` keeps its draft
  CV until `keep_days`).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Add `owner_id IS NULL`** to each query above (`p.owner_id` where aliased);
  `_LIVE` becomes `(p.owner_id IS NOT NULL OR EXISTS (…))`. Then
  `grep -n "FROM postings" src/job_finder -r` and check every other hit (CLI reports,
  `applied.py`'s matching) — add the filter where a found-only list is meant, and note
  each choice in the commit message.
- [ ] **Step 4: Run** → PASS; the five checks.
- [ ] **Step 5: Commit** `feat: the collector and feed skip hand-added jobs`.

### Task 3: The worker reads an added job

**Files:**
- Create: `src/job_finder/extract/heading.py`
- Create: `src/job_finder/added_title.py` (**your function**)
- Modify: `src/job_finder/worker.py`, `src/job_finder/cli.py` (`_worker` builds the two
  readers), `tests/test_web.py` (`COSTLY` + `job_finder.extract.heading`)
- Test: `tests/test_heading_ai.py`, `tests/test_worker_added.py`, `tests/test_added_title.py`

**Interfaces:**
- Consumes: `added_text()`, `set_heading()` (Task 1); `FactExtractor`, `AdInput`,
  `EXTRACT_ATTEMPTS`, `save_extraction`, `log_ai_call` (existing).
- Produces:
  - `extract/heading.py`: `Heading(BaseModel)` with `title: str`, `company: str | None`;
    `HeadingReader` Protocol (`model: str`, `read_heading(text: str) -> tuple[Heading, Usage]`);
    `ClaudeHeadingReader(client, *, model=<the extractor's Haiku model>)`;
    `HEADING_PROMPT`, `HEADING_VERSION = "heading-1"`. The prompt: the job's own title as
    the ad names it (not a slogan or a section heading), the hiring company or null (a
    recruiter's name only when no employer is named); an answer that breaks the schema
    raises `ExtractionInvalid`.
  - `fallback_title(text: str) -> str | None` in `added_title.py`.
  - `run_worker(..., extractor: FactExtractor, heading: HeadingReader)` and
    `process_next(..., extractor=..., heading=...)` (keyword, default None like `tailor`).

- [ ] **Step 1: The author's function.** Claude writes `added_title.py` with the docstring, the signature and `raise NotImplementedError("your function")`, and
  `tests/test_added_title.py`: the first non-blank line, trimmed, when it is 3–80
  characters (`"  Rendszergazda\n\nLeírás…"` → `"Rendszergazda"`); `None` for a blank
  paste, a first line over 80 characters, or one under 3. Hand over with a beginner's
  walk-through (`str.splitlines()`, `strip()`, a `for` loop with an early `return`,
  `len()`). **The author writes the body.**
- [ ] **Step 2: Write the heading tests** (`test_heading_ai.py`, a fake client as in
  `test_extract_ai.py`): a valid answer → `Heading`; an invalid one → `ExtractionInvalid`.
- [ ] **Step 3: Write the worker tests** (`test_worker_added.py`, fakes for both readers):
  `test_job_read_sets_heading_and_facts` (title/company stored, an `extractions` row
  with the extractor's `prompt_version`, two `ai_calls`: purposes `heading` and
  `extract`); `test_job_read_heading_fails_uses_fallback` (title =
  `fallback_title(text)`, the request `failed` with `added.error.unread`, facts still
  read); `test_job_read_keeps_an_edited_title` (a title the author set first is not
  overwritten); `test_job_read_cancelled_when_removed`; `test_job_read_refused_over_cap`;
  `test_hourly_cleanup_drops_orphans`.
- [ ] **Step 4: Run** → FAIL.
- [ ] **Step 5: Write `extract/heading.py`** and the `job_read` branch in `process_next`
  (`_read_added`): heading first (`EXTRACT_ATTEMPTS` tries), then facts with
  `AdInput(title=<the title>, text=<the paste>, page=())`; `_expire` also calls
  `drop_orphans()`. The CLI's `_worker` builds `ClaudeHeadingReader` and the existing
  `ClaudeExtractor`.
- [ ] **Step 6: Run** → PASS (after the author's body); the five checks.
- [ ] **Step 7: Commit** `feat(worker): read hand-added jobs` (the author's function in its
  own commit, as before).

### Task 4: The JSON API

**Files:**
- Modify: `src/job_finder/web/app.py`, `src/job_finder/web/api.py` (models),
  `src/job_finder/rank/feed.py` (`added_job`), `src/job_finder/web/strings/en.toml`
- Test: `tests/test_added_web.py`

**Interfaces:**
- Consumes: Task 1's store; `MIN_AD_CHARS`.
- Produces (for the web page and the Android plan):
  - `POST /api/added` `{text: str, link: str | null}` → `AddedOut {decision_id, posting_id, short: bool}`;
    also queues `cv_tailor` after `job_read` when a like would (`cv_after_like` and an
    approved CV), in the same transaction.
  - `POST /api/added/{decision_id}/heading` `{title, company}` → 204.
  - `POST /api/added/{decision_id}/read` → 204 (Try again; 409 while one is open).
  - `POST /api/added/{decision_id}/remove` → 204; 409 when applied.
  - `GET /api/saved`: each job gains `added: bool` and `reading: "queued" | "working" | "failed" | null`.
  - `GET /api/jobs/{posting_id}`: answers for the account's own added job, through
    `added_job(conn, profile_id, posting_id, prefs, *, now) -> FeedJob | None` in `feed.py`.
  - Strings: `saved.added_job` "Added job", `saved.added` "Added", `saved.add` "Add a job",
    `saved.reading` "Reading the ad…", `saved.unread` "Couldn't read the ad",
    `saved.edit` "Edit", `saved.remove` "Remove", `added.*` for the form and errors
    (`added.blank`, `added.too_long`, `added.bad_link`, `added.short` "Under 600
    characters: too short for a CV, but it's saved", `added.error.unread`).

- [ ] **Step 1: Write the tests:** add → Saved lists it with `added: true`,
  `reading: "queued"`; blank / 30,001 characters / `ftp://x` → 422 with the strings;
  `short: true` under 600 non-space characters; every `{decision_id}` route and
  `/api/jobs/{posting_id}` → 404 for another account; remove applied → 409; heading
  validation (blank title, 201 characters → 422); `make_cv` on an added job queues
  `cv_tailor`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** the routes and models.
- [ ] **Step 4: Run** → PASS; the five checks (`test_web_never_imports_costly_modules`
  included).
- [ ] **Step 5: Commit** `feat(web): the API for hand-added jobs`.

### Task 5: The web Saved page

**Files:**
- Create: `src/job_finder/web/templates/added.html` (the form page, `GET /saved/add`)
- Modify: `src/job_finder/web/templates/saved.html`, `src/job_finder/web/static/saved.js`,
  `src/job_finder/web/static/app.css`, `src/job_finder/web/app.py` (`GET /saved/add`)
- Test: `tests/test_added_web.py` (HTML), `tests/e2e/test_added.py`

**Interfaces:**
- Consumes: Task 4's routes and strings.

- [ ] **Step 1: Write the tests:** `/saved` shows "Add a job" (also when Saved is empty);
  an added row shows the "Added" label, the fallback title when `title = ''`, no link
  when `url = ''`, Edit and Remove (Remove only when not applied), "Reading the ad…" or
  "Couldn't read the ad" + Try again; a found row shows none of them. E2E: paste an
  invented ad on `/saved/add`, Save → back on Saved with the reading row.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Build it:** the form page (a big textarea with a live count and the
  600-character warning, the link field, Save, Cancel), the row states, Edit as an inline
  form on the row (title, company, Save), Remove behind `confirm()`, and polling
  `/api/saved` every 3 s while a row is reading. Design-system classes (`jf-*`) only.
- [ ] **Step 4: Run** → PASS; the five checks; `uv run pytest tests/e2e -m e2e`.
- [ ] **Step 5: Commit** `feat(web): add a job by hand on Saved`.

### Task 6: Deploy, check and docs

- [ ] **Step 1:** final review (fresh reviewer) of the whole branch; fix Critical and
  Important.
- [ ] **Step 2:** merge to `main`, push; on the Asus: backup, pull, `job-finder init`
  (schema 15), restart `web` and `worker` (steps in `docs/plan-deploy-asus.md`).
- [ ] **Step 3:** the author's phone check: paste a real ad, see it read, make a CV.
- [ ] **Step 4:** docs: `docs/history.md` (newest first, rollback targets),
  `docs/architecture.md` (`db/added.py`, `extract/heading.py`), the roadmap's item 3, this
  plan's Log; then the Android plan, `docs/plan-android-step-18.md`.

## Log

Built 2026-11-13 on `feat/add-job` (`9c5a6cc..0521ea2`), merged as `7076896`, deployed the same evening (schema 15; checked on the phone). Rulings and the final review, from the build ledger:

- Ruling: set_heading from the worker must not overwrite an author-edited title — the worker sets the heading only while title = '' (T3 test "keeps an edited title") — if wrong, an AI title replaces nothing the author typed, low cost.
- Task 2: Ruling: _promote_reposts left unfiltered — it only walks postings that have duplicates, and owned postings can no longer be marked or be marked against — none if wrong beyond a wasted row.
- Task 2: Ruling: applied-email matching (all_likes) keeps added jobs — the spec only says the email "matches profession.hu"; a match marking an added job applied is the outcome the author wants — cost: a wrong match, same as for found jobs.
- Task 3: Ruling: both job_read AI calls log purpose 'job_read' (not 'heading'/'extract' as the plan said), told apart by prompt_version — so worker_spend_usd (now also counting job_read) keeps them under the monthly cap — cost if wrong: the daily usage report lists them under job_read.
- Task 3: Ruling: the worker takes facts_for(families) instead of a ready FactExtractor — the prompt version depends on every account's role families, which change with Filters — cost: one small object per added job.
- Task 3: Ruling: the author asked Claude to write fallback_title(); not added to CLAUDE.md's "written by me" list.
- Task 3: Ruling: "cancelled when removed" tests that Undo takes the queued request with it (cascade), so the worker finds nothing to do — the _Cancelled path stays for a removal mid-read.
- Task 4: Ruling: saved_jobs() gains `added` (owner_id IS NOT NULL) — the API needs it per row; one column more for its callers.
- Task 4: Ruling: the paste is stored trimmed at both ends — leading/trailing blank lines carry nothing — cost: none seen.
- Task 4: Ruling: the worker's error key added.error.unread is stored only, not in the catalogue — the row shows saved.unread instead; the strings test scans web/ only — cost: none.
- Task 4: Ruling: the page strings (saved.added/add/reading/unread/edit/remove/remove_confirm, added.title…company_label) move to Task 5, where they are used (strings test needs every key used); held in task5-strings.txt.
- Task 4: Ruling: added routes also used for the app's detail: /api/jobs/{id} tries added_job() first, then active_job().
- Task 5: Ruling: the character count is a JS string (js.added_chars) — the count changes as you type; the [added] form strings are server-rendered — cost: none.
- Task 5: Ruling: no placeholder in the link field — the strings test treats "https://" in a template as words of its own — cost: a little less hint.
- Task 5: Ruling: reading poll is its own 3 s loop over /api/saved, next to the 5 s CV poll — cost: two timers while both run.
- Final: fixed swipe reports/clear counting or deleting added jobs (all_decisions, swipe_counts, clear_decisions skip owned) — test_swipe_reports_leave_added_jobs_out, test_clearing_swipes_keeps_added_jobs RED→GREEN, suite 1786/1786
- Final: fixed Try again never re-reading a fallback title (postings.title_edited, set only by the author's edit) — test_try_again_reads_the_title_after_a_fallback RED→GREEN, suite 1786/1786
- Final: Ruling: applied-email matching keeps added jobs (the reviewer: the spec lists email matching as a non-goal) — the spec's non-goal is "don't build matching for them", not "block it"; an exact title+company match marking a pasted job applied is welcome — cost: a pasted copy of a found ad makes the email match twice and mark neither.
- Final: minor (deferred): over the cap, the row says "Added job" even when the paste has a good first line (the read never starts).
- Final: minor (deferred): removing a job mid-read logs a false "unexpected" failure (FK on save_extraction) instead of a cancel.
- Final: minor (deferred): Try again pays for the facts again when ok facts are already stored.
- Final: minor (deferred): adding a job makes it the newest decision, so Undo of the last feed swipe is refused until the next swipe.
- Final: minor (deferred): an API-key rejection still makes the second (facts) call.
- Final: minor (deferred): textarea maxlength counts UTF-16 units, the server code points (emoji-heavy pastes cut a little early in the browser).
- 2026-11-14, the six deferred minors fixed on `fix/add-job-minors`: over the cap the row
  takes the paste's first line as its title; a removal mid-read is a cancel (and a removal
  during the title read skips the facts call); Try again keeps ok facts of the same prompt
  version; an unreachable AI (or a rejected key) skips the second call; Undo counts swipes
  and added jobs apart (`undo_last`); the textarea has no `maxlength` (the server's
  "too long" shows under the form). Tests in `test_worker_added.py`, `test_decisions.py`.
