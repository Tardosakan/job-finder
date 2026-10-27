# Phase 9b: master CV and the worker — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Date: 2026-10-27 · **Spec:** `docs/superpowers/specs/2026-10-27-accounts-and-cv-design.md`,
part 2 ("Master CV and the worker"); roadmap §3.5 and 9b/9c. Parts 3–5 get their own plans.

**Goal:** the author uploads their CV PDF from the phone; a separate worker reads it into a
structured master CV, marks what it is unsure of, and after the author's one review and
approval makes the second language (HU ↔ EN) for one more review. This master CV is the
set of facts every tailored CV (part 3) is checked against.

**Architecture:** the web app only writes **request rows** (`ai_requests`, migration 0009)
and reads results; it stays offline and imports no AI or PDF code. A new
`job-finder worker` (its own systemd unit, outbound only to the Anthropic API) claims
queued rows, reads the PDF's text with `pypdf`, calls Claude with a strict JSON schema,
and stores a draft in `master_cvs`. Contact details come back in their own field and are
stored apart from the CV body, so no later AI call can get them. Code checks (dates,
empty sections, translation diff) add to the AI's own "unsure" marks. A monthly cost cap
on the worker's spend refuses requests above it. The review screen is a PWA page `/cv`
(the Android design's rule: prototype on the web first; the app's screens are part 4).

**Tech Stack:** Python 3.12, SQLite (numbered migrations), FastAPI + Jinja2 + plain JS,
`anthropic` SDK (structured outputs), `pypdf` (new runtime dependency), pytest.

## Global Constraints

- The five checks (`CLAUDE.md`) pass before every commit.
- Schema change only as `db/migrations/0009_master_cv.sql`; only the CLI migrates. The
  migration runner splits on `;`, so no triggers or `;` inside strings.
- Web app rules unchanged: known `Tailscale-User-Login`, POSTs JSON and not cross-site,
  GETs `query_only`, each route sees only its account's rows (another account's id → 404).
  The PDF goes up as base64 **inside JSON** (`{"filename", "pdf_base64"}`), so the
  JSON-only CSRF rule stays as it is.
- The web app never imports `job_finder.cv.ai`, `job_finder.cv.pdf`, `job_finder.worker`
  (add them to `COSTLY` in `tests/test_web.py`), nor `anthropic` or `pypdf`.
- Real CVs never go into the repo. Tests use a made-up person ("Teszt Elek",
  `teszt@example.com`, `+36 1 234 5678`); test PDFs are built in code, not committed.
- **Contact details** (name, email, phone, place, links) live only in
  `master_cvs.contact`. The import call may see them once (spec); the translate call and
  every later call get `cv` only. A test asserts the contact strings are absent from the
  translate request.
- **The uploaded PDF is deleted** (`ai_requests.input = NULL`, under
  `PRAGMA secure_delete = ON` so the bytes don't stay in free pages) when the import
  fails, when a newer upload replaces it, and when that account's master CV is approved.
  Backups taken in between still hold it (14 days); `docs/history.md` notes this.
- Models: `CV_MODEL = "claude-opus-5-5"` in `config.py` (env `JOB_FINDER_CV_MODEL`),
  `output_config = {"effort": "medium", "format": {"type": "json_schema", ...}}`,
  `max_tokens=16000`, with `betas=["server-side-fallback-2026-07-01"]` and
  `fallbacks="default"` (so a classifier refusal is retried on a fallback model instead of
  failing). Import ≈ 5k tokens in, ≤ 8k out ≈ $0.18 once; the cap is what bounds it.
- Cost cap: env `JOB_FINDER_AI_MONTHLY_CAP_USD`, default `5.0`. It counts the calendar
  month's `ai_calls` whose `purpose` starts with `cv_` (the worker's), priced by
  `PRICES_PER_MTOK` (moved from `cli.py` to `config.py`; add
  `"claude-opus-5-5": (4.00, 20.00)`, `"claude-sonnet-5-5": (2.00, 10.00)`). A model
  missing from the table is priced at the highest listed rate.
- Languages: a master CV is `'hu'` or `'en'`. An import keeps the PDF's language when it is
  Hungarian or English; any other language is read into English.
- Limits: PDF ≤ 5 MB decoded, ≤ 10 pages, must start with `%PDF-`. "Scanned" = the text
  layer has fewer than 300 non-space characters in total.
- UI strings go in `web/strings/en.toml` (the app's string file), CSS/JS through
  `static_url()`.

## Review Focus

1. **A scanned, encrypted or broken PDF** → the request ends `failed` with a plain message
  (`cv.error.scanned` / `cv.error.encrypted` / `cv.error.unreadable`), no AI call is made,
  the PDF bytes are gone → tests in Task 3 and Task 4.
2. **The worker dies mid-request** (a row left `running`) → on the next start it becomes
  `failed` ("the worker restarted"), so the phone stops waiting → test in Task 4.
3. **Over the cap** → the request (and every queued one behind it) ends `refused`
  without an API call, and the page says so with the cap and the month's spend → test in
  Task 4.
4. **A translation that invents or drops** (an extra job, a changed date, a raised skill
  level, a new skill) is rejected by code: one retry, then `failed` → test in Task 3.
5. **Account B uses account A's CV id** (field edit, remove, approve) → 404, A's row
  unchanged; a second upload while one is queued/running → 409 → tests in Task 5.

## Files

- Create `src/job_finder/db/migrations/0009_master_cv.sql` — `ai_requests`, `master_cvs`.
- Create `src/job_finder/db/requests.py` — queue a request, claim, finish, latest per kind,
  drop the PDF; `worker_spend_usd()`.
- Create `src/job_finder/cv/__init__.py`, `cv/model.py` — `MasterCV`, `Contact`, the strict
  schemas (web-safe: pydantic only).
- Create `src/job_finder/cv/checks.py` — `Flag`, `cv_flags()`, `date_flags()` (**your
  function**), `translation_problems()`.
- Create `src/job_finder/cv/paths.py` — read/set/remove a field by path (`experience[1].end`).
- Create `src/job_finder/db/cv.py` — store, get, edit, approve master CVs.
- Create `src/job_finder/cv/pdf.py` — `pdf_text()` (worker only, `pypdf`).
- Create `src/job_finder/cv/ai.py` — `CvReader`: `read_cv()`, `translate_cv()` (worker only).
- Create `src/job_finder/worker.py` — `process_next()`, `run_worker()`.
- Modify `src/job_finder/config.py` — `CV_MODEL`, `PRICES_PER_MTOK`, `cv_model`,
  `ai_monthly_cap_usd`, `worker_poll_seconds` (3.0).
- Modify `src/job_finder/cli.py` — `worker [--once]`; `_usage` imports `PRICES_PER_MTOK`
  from `config`.
- Modify `src/job_finder/web/app.py`, `web/api.py` — the `/cv` page and `/api/cv*` routes.
- Create `src/job_finder/web/templates/cv.html`, `web/static/cv.js`; modify `me.html`
  (a "Master CV" item), `web/strings/en.toml`, `web/static/app.css`.
- Create `deploy/systemd/job-finder-worker.service`.
- Tests: `tests/test_requests.py`, `tests/test_cv_model.py`, `tests/test_cv_checks.py`,
  `tests/test_cv_store.py`, `tests/test_cv_pdf.py`, `tests/test_cv_ai.py`,
  `tests/test_worker.py`, `tests/test_cv_web.py`; `tests/factories.py` gets `make_pdf()`
  and `sample_cv()`; `tests/test_web.py` (`COSTLY`), `tests/test_deploy.py` (the unit).
- Docs: `docs/architecture.md`, `docs/history.md`, `docs/usage.md`, `CLAUDE.md`
  ("Where we are", web-app rule: the worker), `docs/plan-deploy-asus.md` (the new unit).

---

### Task 1: Request rows, the master CV table and the cost cap

**Files:**
- Create: `src/job_finder/db/migrations/0009_master_cv.sql`, `src/job_finder/db/requests.py`
- Modify: `src/job_finder/config.py`, `src/job_finder/cli.py` (`PRICES_PER_MTOK` import only)
- Test: `tests/test_requests.py`, `tests/test_db.py` (latest version is 9)

**Interfaces:**
- Produces (migration 0009):
  ```sql
  CREATE TABLE ai_requests (
      id INTEGER PRIMARY KEY,
      profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
      kind TEXT NOT NULL CHECK (kind IN ('cv_import', 'cv_translate')),
      status TEXT NOT NULL DEFAULT 'queued'
          CHECK (status IN ('queued', 'running', 'done', 'failed', 'refused')),
      input BLOB,            -- cv_import: the uploaded PDF until it is deleted
      input_name TEXT,       -- its file name, for the page
      source_cv_id INTEGER REFERENCES master_cvs (id) ON DELETE CASCADE,  -- cv_translate
      result_cv_id INTEGER REFERENCES master_cvs (id) ON DELETE SET NULL,
      error TEXT,            -- a strings key (cv.error.*) the page shows
      created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT
  );
  CREATE INDEX ai_requests_queue ON ai_requests (status, id);
  CREATE TABLE master_cvs (
      id INTEGER PRIMARY KEY,
      profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
      language TEXT NOT NULL CHECK (language IN ('hu', 'en')),
      status TEXT NOT NULL CHECK (status IN ('draft', 'approved')),
      origin TEXT NOT NULL CHECK (origin IN ('import', 'translation')),
      cv TEXT NOT NULL,          -- MasterCV JSON, no contact details
      contact TEXT NOT NULL,     -- Contact JSON
      unsure TEXT NOT NULL DEFAULT '[]',  -- JSON list of paths the AI was unsure of
      created_at TEXT NOT NULL, approved_at TEXT,
      UNIQUE (profile_id, language, status)
  );
  ```
  (`master_cvs` is created first in the file, since `ai_requests` references it.)
- Produces in `db/requests.py`:
  - `Kind = Literal["cv_import", "cv_translate"]`, `Status = Literal[...]`
  - `@dataclass(frozen=True) class AiRequest: id, profile_id, kind, status, input_name, source_cv_id, result_cv_id, error, created_at` (no `input`: the bytes are read only by `request_input()`).
  - `queue_request(conn, profile_id, kind, *, at: datetime, input: bytes | None = None, input_name: str | None = None, source_cv_id: int | None = None) -> int`
  - `open_request(conn, profile_id, kind) -> AiRequest | None` — one `queued`/`running`.
  - `latest_request(conn, profile_id, kind) -> AiRequest | None`
  - `claim_next(conn, *, at) -> AiRequest | None` — oldest `queued` → `running`
    (`UPDATE … WHERE id = (SELECT … ORDER BY id LIMIT 1) RETURNING …`).
  - `request_input(conn, request_id) -> bytes | None`
  - `finish_request(conn, request_id, status: Status, *, at, error: str | None = None, result_cv_id: int | None = None) -> None`
  - `fail_stale(conn, *, at) -> int` — every `running` → `failed`, `error = "cv.error.restarted"`.
  - `drop_pdfs(conn, profile_id) -> None` — `PRAGMA secure_delete = ON`, then
    `UPDATE ai_requests SET input = NULL WHERE profile_id = ? AND input IS NOT NULL`.
  - `worker_spend_usd(conn, *, now: datetime) -> float` — this calendar month (local
    time, `substr(at, 1, 7)`), `purpose LIKE 'cv_%'`.
- Produces in `config.py`: `CV_MODEL`, `PRICES_PER_MTOK: dict[str, tuple[float, float]]`,
  `price_of(model) -> tuple[float, float]` (unknown → the highest pair),
  `Settings.cv_model`, `Settings.ai_monthly_cap_usd = 5.0`, `Settings.worker_poll_seconds = 3.0`
  with their env names (Global Constraints).

- [x] **Step 1: Write the failing tests** in `tests/test_requests.py`:
  - `test_queue_claim_finish`: queue two → `claim_next` returns the first, status `running`,
    `started_at` set; a second `claim_next` returns the second; a third returns `None`.
  - `test_open_request_ignores_finished`.
  - `test_fail_stale_marks_running_failed`: error `"cv.error.restarted"`, queued ones untouched.
  - `test_drop_pdfs_only_that_account`: two accounts with inputs; after `drop_pdfs(a)`,
    `request_input` is `None` for a's and the bytes for b's.
  - `test_worker_spend_counts_cv_calls_this_month`: `ai_calls` rows — `cv_import` on
    claude-opus-5-5 with 1,000,000 in / 100,000 out this month (= 4.00 + 2.00 = 6.00),
    an `extract` row this month (ignored), a `cv_import` row last month (ignored) →
    `pytest.approx(6.00)`.
  - `test_unknown_model_priced_at_highest`: `price_of("claude-new") == (4.00, 20.00)`.
  - In `tests/test_db.py`, the existing latest-version assertion becomes 9.
- [x] **Step 2: Run** `uv run pytest tests/test_requests.py tests/test_db.py -v` — FAIL
  (no module / version 8).
- [x] **Step 3: Implement** the migration, `db/requests.py` and the `config.py` additions;
  `cli._usage` uses `config.PRICES_PER_MTOK`.
- [x] **Step 4: Run** `uv run pytest -v` — PASS.
- [x] **Step 5: Five checks, commit** — `git commit -m "feat(db): AI request rows, master CV table, worker cost cap"`

### Task 2: The master CV model, its checks, and the store

**Files:**
- Create: `src/job_finder/cv/__init__.py`, `cv/model.py`, `cv/checks.py`, `cv/paths.py`, `src/job_finder/db/cv.py`
- Modify: `tests/factories.py` (`sample_cv()`)
- Test: `tests/test_cv_model.py`, `tests/test_cv_checks.py`, `tests/test_cv_store.py`

**Interfaces:**
- Produces in `cv/model.py` (pydantic, `extra="forbid"`; dates are strings matching
  `^\d{4}(-\d{2})?$`, i.e. `"2021"` or `"2021-05"`):
  - `Contact(name: str, email: str | None, phone: str | None, place: str | None, links: list[str])`
  - `Job(title, employer, place: str | None, start: str | None, end: str | None, current: bool, tasks: list[str], achievements: list[str])`
  - `School(school, degree: str | None, field: str | None, start, end)`
  - `Skill(name, level: Literal["basic", "intermediate", "advanced", "expert"] | None)`
  - `Language(language, level: str | None)` — as written (`"C1"`, `"felsőfok"`).
  - `Project(name, description: str | None, tools: list[str], start, end)`
  - `Qualification(name, issuer: str | None, year: str | None)` — certificates, licences,
    driving licence.
  - `MasterCV(goal: str | None, experience: list[Job], education: list[School], skills: list[Skill], languages: list[Language], projects: list[Project], qualifications: list[Qualification])`
  - `ImportAnswer(language: Literal["hu", "en"], contact: Contact, cv: MasterCV, unsure: list[str])`
  - `IMPORT_SCHEMA`, `CV_SCHEMA`: strict JSON schemas (every property required, no
    additional properties), built the way `extract/facts.py` builds `_MODEL_SCHEMA`.
- Produces in `cv/paths.py`: `class BadPath(ValueError)`; paths are `goal`,
  `skills[2].level`, `experience[0].tasks` (dots and `[i]` only).
  - `get_at(cv: MasterCV, path: str) -> object`
  - `set_at(cv: MasterCV, path: str, value: str | list[str] | None) -> MasterCV` — a new
    model, re-validated (a bad date or level raises `BadPath` with the pydantic reason;
    `""` becomes `None` for optional fields).
  - `remove_at(cv: MasterCV, path: str) -> MasterCV` — only a list item (`projects[1]`).
  - `valid_paths(cv, paths: Sequence[str]) -> list[str]` — keeps paths `get_at` resolves.
- Produces in `cv/checks.py`:
  - `@dataclass(frozen=True) class Flag: path: str; reason: str` (`reason` is a strings key).
  - `date_flags(section: str, items: Sequence[Job | School | Project], *, today: date) -> list[Flag]` — **your function** (below).
  - `cv_flags(cv: MasterCV, *, today: date) -> list[Flag]` — `date_flags` for experience,
    education and projects, plus: no experience and no education →
    `Flag("experience", "cv.flag.no_history")`; no skills → `Flag("skills", "cv.flag.empty")`;
    no languages → `Flag("languages", "cv.flag.empty")`; a job with no tasks →
    `Flag("experience[i].tasks", "cv.flag.empty")`; a job with neither `end` nor `current` →
    `Flag("experience[i].end", "cv.flag.no_end")`.
  - `translation_problems(source: MasterCV, out: MasterCV) -> list[str]` — the same number
    of items in every list (and of `tasks`/`achievements`/`tools` per item); equal
    dates, `current`, skill levels, qualification years; and equal names, which are never
    translated: `Job.employer`, `School.school`, `Skill.name`, `Project.name`,
    `Project.tools`, `Qualification.name`. Free text (titles, tasks, goal, language names)
    may differ. Returns readable problems (`"experience: 3 items, was 4"`); empty = fine.
- Produces in `db/cv.py`:
  - `@dataclass(frozen=True) class StoredCv: id, profile_id, language, status, origin, cv: MasterCV, contact: Contact, unsure: list[str], created_at, approved_at`
  - `save_draft(conn, profile_id, *, language, origin, cv, contact, unsure, at) -> int` —
    replaces that account's draft in that language.
  - `get_cv(conn, profile_id, cv_id) -> StoredCv | None` — `None` for another account's id.
  - `account_cvs(conn, profile_id) -> list[StoredCv]` — approved first, then drafts, `hu` before `en`.
  - `approved_cv(conn, profile_id, language) -> StoredCv | None` (part 3 uses it).
  - `edit_field(conn, profile_id, cv_id, path, value) -> StoredCv | None` — a path
    starting `contact.` edits `contact`; else `set_at`. The path leaves `unsure`.
  - `remove_item(conn, profile_id, cv_id, path) -> StoredCv | None` — `unsure` paths at
    or under it go; later indexes in that list shift down by one.
  - `approve(conn, profile_id, cv_id, *, at) -> StoredCv | None` — deletes the approved row
    of that language, turns the draft into it, clears `unsure`, calls
    `requests.drop_pdfs()`; approving an already approved row is a no-op returning it.

**Your function: `date_flags()`** in `cv/checks.py`. I prepare the signature, the
docstring and the tests; you write the body (about 10 lines). Building blocks:
- `for i, item in enumerate(items):` gives each item with its position, e.g. `0, job`.
- The path of a field is a string you build: `f"{section}[{i}].end"` → `"experience[0].end"`.
- Dates are strings like `"2021"` or `"2021-05"`. Strings compare letter by letter, so
  `"2020-03" < "2021"` is `True`, which is what you want; but `"2021" < "2021-05"` is also
  `True` although "2021" might mean any month of 2021. Decide what to do with a year-only
  date against a month of the same year (the tests say: no flag).
- `today` is a `date`; `today.strftime("%Y-%m")` gives `"2026-10"` to compare with.
- A flag is `Flag(path, reason)`; collect them in a list and return it.

The rules the tests pin: `end` before `start` → `Flag("<section>[i].end", "cv.flag.end_before_start")`;
`start` after this month → `"…start"`, `"cv.flag.future"`; `end` after this month →
`"…end"`, `"cv.flag.future"`; `current` true with an `end` → `"…end"`, `"cv.flag.current_with_end"`
(`School` and `Project` have no `current`: use `getattr(item, "current", False)`);
missing dates give no flag here (`cv_flags` handles `no_end`).

- [x] **Step 1: Write the failing tests:**
  - `tests/test_cv_model.py`: `test_import_schema_is_strict` (every object in
    `IMPORT_SCHEMA` has `additionalProperties: false` and all its properties required);
    `test_bad_date_rejected` (`"05/2021"` → `ValidationError`); `test_sample_cv_round_trips`.
  - `tests/test_cv_checks.py`, `date_flags` with `today=date(2026, 10, 27)`:
    `test_end_before_start` (`"2021-05"`→`"2020"`), `test_year_and_month_same_year_ok`
    (`start="2021-05", end="2021"` → `[]`), `test_future_start`, `test_future_end`
    (`"2026-11"` flagged, `"2026-10"` not), `test_current_with_end`, `test_missing_dates_no_flag`,
    `test_paths_name_the_section_and_index` (`projects[1].end`).
    `cv_flags`: `test_cv_flags_empty_sections`, `test_job_without_end_or_current`.
    `translation_problems`: `test_same_structure_ok`, `test_extra_job_found`,
    `test_changed_date_found`, `test_raised_level_found`, `test_renamed_skill_found`.
  - `tests/test_cv_store.py`: `test_paths_get_set_remove` (incl. `BadPath` on
    `experience[9].end`, on `skills[0].level = "guru"`, and `remove_at("goal")`);
    `test_save_draft_replaces_draft`; `test_other_account_gets_none` (get, edit, remove,
    approve with B's id on A's row → `None`, A's row unchanged);
    `test_edit_clears_unsure_path`; `test_remove_shifts_unsure_indexes`
    (`unsure = ["projects[2].name"]`, remove `projects[0]` → `["projects[1].name"]`);
    `test_contact_edit`; `test_approve_replaces_old_and_drops_pdfs`.
- [x] **Step 2: Run** `uv run pytest tests/test_cv_model.py tests/test_cv_checks.py tests/test_cv_store.py -v` — FAIL.
- [x] **Step 3: Implement** `cv/model.py`, `cv/paths.py`, `cv/checks.py` (with
  `date_flags` as a stub: `raise NotImplementedError  # your function`), `db/cv.py`.
- [x] **Step 4: Hand `date_flags()` to the author**; wait for the body. Then run
  `uv run pytest -v` — PASS.
- [x] **Step 5: Five checks, commit** — `git commit -m "feat(cv): master CV model, checks and store"`

### Task 3: Reading the PDF and the AI calls

**Files:**
- Create: `src/job_finder/cv/pdf.py`, `src/job_finder/cv/ai.py`
- Modify: `pyproject.toml`, `uv.lock` (`uv add pypdf`), `tests/factories.py` (`make_pdf()`)
- Test: `tests/test_cv_pdf.py`, `tests/test_cv_ai.py`

**Interfaces:**
- Consumes: Task 2's `MasterCV`, `Contact`, `ImportAnswer`, `IMPORT_SCHEMA`, `CV_SCHEMA`,
  `valid_paths`, `translation_problems`; `extract.ai.Usage`.
- Produces in `cv/pdf.py`:
  - `class PdfRefused(Exception)` with `.key`: `"cv.error.scanned"`, `"cv.error.encrypted"`,
    `"cv.error.unreadable"`, `"cv.error.too_many_pages"`.
  - `pdf_text(data: bytes) -> str` — pages joined with `"\n\n"`; ≤ 10 pages; encrypted →
    refused (no password tried); `pypdf.errors.PdfReadError` and any other `pypdf` error →
    `unreadable`; < 300 non-space characters → `scanned`.
- Produces in `cv/ai.py`:
  - `CV_IMPORT_VERSION = "cv-import-v1"`, `CV_TRANSLATE_VERSION = "cv-translate-v1"`.
  - `class CvInvalid(Exception)` (`reason`, `usage`) and reuse of
    `extract.ai.ExtractorUnavailable` for API errors (same mapping as `ClaudeExtractor`).
  - `class CvReader: __init__(client, *, model: str)`;
    `read_cv(text: str) -> tuple[ImportAnswer, Usage]` — `unsure` filtered through
    `valid_paths`; `translate_cv(cv: MasterCV, *, to: Literal["hu", "en"]) -> tuple[MasterCV, Usage]`
    — one retry when `translation_problems()` is non-empty (the retry's user message lists
    the problems); still wrong → `CvInvalid("translation changed facts: …")`. Usage of both
    tries is summed.
  - Calls: `client.beta.messages.create(model=…, max_tokens=16000, system=…, messages=[…], output_config={"effort": "medium", "format": {"type": "json_schema", "schema": …}}, betas=["server-side-fallback-2026-07-01"], fallbacks="default")`;
    `stop_reason` `refusal`/`max_tokens` → `CvInvalid`; parse the text block with
    `model_validate_json`.
- Prompt content the system prompts must carry (wording is the implementer's):
  - Import: record only what the CV states, never add or improve; newest first; dates as
    `YYYY` or `YYYY-MM`; a current job has `current: true` and no end; skill level only when
    the CV states or clearly shows one, else null; tool/skill names as written; contact
    details only in `contact`, never in other fields; `language` = the CV's language when
    Hungarian or English, otherwise write the CV in English and answer `en`; `unsure` lists
    the paths (`experience[1].end`) of every field read with doubt (layout broke a line,
    a date was ambiguous, a level guessed).
  - Translate: translate the text fields into the target language; keep names of
    employers, schools, tools, skills, certificates and projects exactly; keep every item,
    date, level and year; add and drop nothing.

- [x] **Step 1: `uv add pypdf`**, then in `tests/factories.py` write
  `make_pdf(lines: Sequence[str]) -> bytes` (a minimal one-page PDF with a Helvetica text
  stream, written by hand: catalog, pages, page, font, content, xref) and use
  `pypdf.PdfWriter` for a blank page and an encrypted copy in the tests.
- [x] **Step 2: Write the failing tests:**
  - `tests/test_cv_pdf.py`: `test_text_pdf_read` (lines from `make_pdf` come back),
    `test_blank_page_is_scanned`, `test_encrypted_refused`, `test_garbage_unreadable`
    (`b"%PDF-1.4 nonsense"`), `test_eleven_pages_refused`.
  - `tests/test_cv_ai.py` (a fake client in the style of `tests/test_extract_ai.py`,
    recording each `create` call): `test_read_cv_parses_and_filters_unsure`
    (an unsure path `experience[7].end` that doesn't exist is dropped);
    `test_read_cv_sends_strict_schema_and_fallbacks`; `test_refusal_is_invalid`;
    `test_translate_ok`; `test_translate_retries_once_then_fails` (two answers with an
    extra job → `CvInvalid`, two calls, usage summed); `test_translate_never_sees_contact`
    (the recorded request JSON contains none of "Teszt Elek", "teszt@example.com",
    "+36 1 234 5678").
- [x] **Step 3: Run** `uv run pytest tests/test_cv_pdf.py tests/test_cv_ai.py -v` — FAIL.
- [x] **Step 4: Implement** `cv/pdf.py` and `cv/ai.py`.
- [x] **Step 5: Run** `uv run pytest -v` — PASS.
- [x] **Step 6: Five checks, commit** (with `uv.lock`) — `git commit -m "feat(cv): read the CV PDF and the import/translate calls"`

### Task 4: The worker, its CLI command and systemd unit

**Files:**
- Create: `src/job_finder/worker.py`, `deploy/systemd/job-finder-worker.service`
- Modify: `src/job_finder/cli.py` (`worker`)
- Test: `tests/test_worker.py`, `tests/test_deploy.py`

**Interfaces:**
- Consumes: Task 1 (`claim_next`, `request_input`, `finish_request`, `fail_stale`,
  `drop_pdfs`, `queue_request`, `worker_spend_usd`), Task 2 (`save_draft`, `get_cv`;
  `cv_flags` is not stored, the page computes it), Task 3 (`pdf_text`, `CvReader`).
- Produces:
  - `process_next(conn, reader: CvReader, settings: Settings, *, now: datetime) -> bool`
    — `False` when the queue is empty. For one claimed request:
    1. spend ≥ cap → `refused`, `error = "cv.error.cap"`; nothing else.
    2. `cv_import`: `pdf_text` (on `PdfRefused`: `failed` with its key, `drop_pdfs`) →
       `read_cv` → `save_draft(origin="import")` → `done` with `result_cv_id`.
    3. `cv_translate`: the source CV (`get_cv`, must be approved; gone → `failed`,
       `"cv.error.source_gone"`) → `translate_cv(to=other language)` →
       `save_draft(origin="translation", contact=source.contact, unsure=[])`.
    4. Every AI call is logged with `log_ai_call(purpose=request.kind, run_id=None, posting_id=None, prompt_version=CV_*_VERSION, …)`,
       also for `CvInvalid` (`outcome="invalid"`, request `failed`, `"cv.error.ai_invalid"`).
       `ExtractorUnavailable` → `failed`, `"cv.error.ai_down"`.
    Each step commits, so a crash leaves at most one `running` row.
  - `run_worker(settings, *, once: bool, make_reader: Callable[[], CvReader], sleep=time.sleep) -> int`
    — opens the DB (CLI migrated it), `fail_stale` at start, then loops `process_next`;
    sleeps `worker_poll_seconds` when idle; `once` returns after the queue is empty.
    Exits non-zero without `ANTHROPIC_API_KEY`. SIGTERM ends the loop between requests.
  - **Translation is queued by approval, not by the worker:** Task 5's approve route queues
    `cv_translate` for an approved `import` CV when that account has no CV in the other
    language yet (approved or draft).
  - `job-finder worker [--once]`.
  - Unit `job-finder-worker.service`: like `job-finder-web.service` (system unit,
    `User=tardos`, `/srv/job-finder`, venv script `ExecStart=/srv/job-finder/.venv/bin/job-finder worker`,
    `ProtectSystem=strict`, `ReadWritePaths=/srv/job-finder/data`, `Restart=on-failure`,
    `OnFailure=job-finder-alert@%n.service`, `After=network-online.target`), plus
    `IPAddressDeny=any`, `IPAddressAllow=localhost 160.79.104.0/23 2607:6bc0::/48`
    (Anthropic's published API addresses; DNS goes to the local resolver). Step 5 checks
    the ranges against the Anthropic docs page before it is committed.

- [x] **Step 1: Write the failing tests** in `tests/test_worker.py` (a fake `CvReader`
  that counts calls; `make_pdf` from factories):
  - `test_import_makes_draft`: queued import → `done`, a `draft` `master_cvs` row,
    contact stored apart, one `ai_calls` row `purpose="cv_import"`; the PDF is still there
    (it goes on approval).
  - `test_scanned_pdf_fails_without_ai_call` (Review Focus 1): blank-page PDF → `failed`,
    `"cv.error.scanned"`, reader not called, `request_input` is `None`.
  - `test_over_cap_refused` (Review Focus 3): an `ai_calls` row costing more than the cap
    this month; two queued requests → both `refused`, `"cv.error.cap"`, reader not called.
  - `test_stale_running_failed_on_start` (Review Focus 2): a `running` row, `run_worker(once=True)`
    → `failed`, `"cv.error.restarted"`.
  - `test_translate_makes_other_language_draft` with the source's contact.
  - `test_ai_invalid_logged_and_failed`, `test_api_down_failed`.
  - `test_worker_needs_api_key`: `cli.main(["worker", "--once"])` without the key → exit 1, message.
  - In `tests/test_deploy.py`: the worker unit exists, has `IPAddressDeny=any`, no
    `ReadWritePaths` other than `/srv/job-finder/data`, and `ExecStart` ends in `job-finder worker`
    (follow the file's existing checks for the web unit).
- [x] **Step 2: Run** `uv run pytest tests/test_worker.py tests/test_deploy.py -v` — FAIL.
- [x] **Step 3: Implement** `worker.py`, the `worker` command, the unit.
- [x] **Step 4: Run** `uv run pytest -v` — PASS.
- [x] **Step 5: Check the IP ranges** in the unit against Anthropic's "IP addresses" docs
  page (outbound/API ranges); fix them if they differ.
- [x] **Step 6: Five checks, commit** — `git commit -m "feat(worker): the AI request worker and its unit"`

### Task 5: The web app: upload, review, edit, approve

**Files:**
- Modify: `src/job_finder/web/app.py`, `src/job_finder/web/api.py`, `web/templates/me.html`,
  `web/strings/en.toml`, `web/static/app.css`
- Create: `web/templates/cv.html`, `web/static/cv.js`
- Test: `tests/test_cv_web.py`, `tests/test_web.py` (`COSTLY` += `job_finder.cv.ai`,
  `job_finder.cv.pdf`, `job_finder.worker`, `pypdf`)

**Interfaces:**
- Consumes: Task 1 (`queue_request`, `open_request`, `latest_request`), Task 2 (`db/cv.py`,
  `cv_flags`, `BadPath`).
- Produces (all under the existing login/CSRF middleware; GETs on `reading()`, POSTs on `writing()`):
  - `GET /cv` — the page: the latest request per kind with its state (`queued`/`running`
    → "Reading your CV…" / "Making the English version…"; `failed`/`refused` → the
    `cv.error.*` text; `refused` also shows the cap and the month's spend), then each CV
    (`account_cvs`) as sections with every field editable; fields whose path is in `unsure`
    or in `cv_flags(cv, today=…)` are highlighted with the flag's text; a draft has an
    "Approve" button; list items have "Remove". No CV yet → the upload button only.
  - `GET /api/cv` → `CvStateOut(requests: list[RequestOut], cvs: list[CvOut])` with
    `CvOut(id, language, status, origin, cv: MasterCV, contact: Contact, highlights: list[HighlightOut(path, reason)])`.
  - `POST /api/cv/import` `{filename: str, pdf_base64: str}` → `RequestOut`; 400
    `cv.error.not_pdf` (bad base64 or no `%PDF-` start), 413 `cv.error.too_big` (> 5 MB),
    409 `cv.error.busy` (an open `cv_import` for the account). A new upload drops older
    PDFs (`drop_pdfs`) before storing its own.
  - `POST /api/cv/{cv_id}/field` `{path: str, value: str | list[str] | null}` → `CvOut`;
    `BadPath` → 422 with its reason; another account's id → 404.
  - `POST /api/cv/{cv_id}/remove` `{path: str}` → `CvOut`.
  - `POST /api/cv/{cv_id}/approve` `{}` → `CvOut`; queues `cv_translate` as Task 4 says.
  - `cv.js`: file input (`accept="application/pdf"`) → `FileReader.readAsDataURL` →
    strip the prefix → POST; while a request is open, poll `GET /api/cv` every 3 s and
    re-render; a field saves on `change` (textareas of list fields: one item per line);
    errors show in the page's banner (`jf-banner`). Strings through `js_strings`.
  - `me.html`: a "Master CV" item above Filters, linking `/cv`, its sub-line the state
    ("Not uploaded" / "Draft to check" / "Approved: HU, EN").

- [x] **Step 1: Write the failing tests** in `tests/test_cv_web.py` (the `TestClient`
  setup of `tests/test_web.py`, two accounts `a@example.com` and `b@example.com`):
  - `test_upload_queues_import`: 200, a `queued` row with the bytes and file name.
  - `test_upload_not_pdf_400`, `test_upload_too_big_413`, `test_second_upload_while_open_409` (Review Focus 5).
  - `test_upload_must_be_json`: a multipart POST → 415 (the middleware's rule holds).
  - `test_state_shows_highlights`: a draft with `unsure=["skills[0].level"]` and a job
    ending before it starts → both paths in `highlights`.
  - `test_edit_field_and_bad_value_422`.
  - `test_other_account_404` (Review Focus 5): B edits, removes and approves A's CV → 404
    each; A's row unchanged.
  - `test_approve_queues_translation_once`: approve the `hu` import → one `cv_translate`
    queued; approving again queues nothing.
  - `test_approve_translation_queues_nothing`.
  - `test_cv_page_renders` (upload button when empty; a highlighted field and an Approve
    button with a draft) and `test_me_links_cv`.
- [x] **Step 2: Run** `uv run pytest tests/test_cv_web.py tests/test_web.py -v` — FAIL.
- [x] **Step 3: Implement** routes, models, template, `cv.js`, strings, CSS.
- [x] **Step 4: Run** `uv run pytest -v` and the `node --check` loop — PASS.
- [x] **Step 5: Try it on the dev PC:** `uv run job-finder web` in one terminal and
  `uv run job-finder worker` in another, upload a made-up CV PDF, review, approve, wait
  for the English draft. (The real CV only on the Asus, Task 6.)
- [x] **Step 6: Five checks, commit** — `git commit -m "feat(web): master CV upload, review and approval"`

### Task 6: Docs and the deploy on the Asus

**Files:**
- Modify: `docs/architecture.md` (`cv/`, `worker.py`, `db/requests.py`, `db/cv.py`, the
  worker unit), `docs/usage.md` (uploading and checking the CV, `job-finder worker`),
  `docs/plan-deploy-asus.md` (installing the worker unit), `CLAUDE.md` (the worker in the
  rules: the web app writes request rows, only the worker calls the AI for CVs),
  `docs/history.md`, this plan's Log.

- [x] **Step 1: Update the docs** as listed; history notes that backups taken before
  approval hold the uploaded PDF for up to 14 days.
- [ ] **Step 2: Commit and push** — `git commit -m "docs: master CV and worker (9b)"`.
- [ ] **Step 3: Deploy** (the author, on the Asus, one step at a time, following
  `docs/plan-deploy-asus.md`): backup (`job-finder backup`) → `git pull` → `uv sync --frozen`
  → `job-finder init` (migrates to 9) → copy and enable `job-finder-worker.service` →
  restart `job-finder-web` → `systemctl status job-finder-worker` is active.
- [ ] **Step 4: First real run:** upload the real CV from the phone, review, approve,
  check the English draft; `job-finder usage` shows the cost. Record the rollback target
  (`34924fe` + the schema-8 backup) and the result in `docs/history.md`.

## Not in this plan

- **Plain-words updates** ("add my honeypot project"): roadmap 9c; a small step of its own
  after this one (the spec allows it). Until then, a missing item means correcting the
  PDF and uploading again, or editing an existing item.
- Adding a new item on the review screen (comes with plain-words updates).
- The Android screens and notifications for upload and review: part 4.
- Draft profile and suggested alerts from the CV (roadmap 9d, 9e).

## Log

- **Task 2:** `date_flags()` was written by Claude at the author's request, not by the
  author (so it is not in `CLAUDE.md`'s list).
- **Task 3:** the translation retry is a fresh one-turn request with the problems
  appended, not a reply in a conversation.
- **Task 4:** the worker never migrates and refuses an old schema (like `web`); it gets
  the CLI's connection. A missing `ANTHROPIC_API_KEY` exits 2 (the CLI's usage-error
  code). The unit's IP ranges matched Anthropic's docs page on 2026-10-27.
- **Task 5:** the API models and the page's view model are in `web/cv.py`. Approving an
  approved import again queues the translation when it failed (there was no way to retry).
- **Task 5, the real run on the dev PC** (made-up CV, real API, $0.08) found two things
  the tests could not:
  - the API refused `IMPORT_SCHEMA`: "The compiled grammar is too large". The AI schemas
    now carry no nullable unions (`""` = none; an optional enum gets `""`), and the models
    turn `""` into `None`. Both schemas checked against the API.
  - Hungarian soft skills ("pontossag") stayed Hungarian in the English CV, because a
    translation had to keep every skill name. Skill names may now be translated; each
    renamed one is highlighted on the English draft (`renamed_skills()`), and the prompt
    keeps tool names. `CV_TRANSLATE_VERSION` is `cv-translate-v2`.
- **Final review** (fresh reviewer): 0 Critical, 6 Important, all fixed in `7f28ba2`
  with tests that failed first: any PDF parser error is "unreadable" and any other error
  fails the request, not the worker; every failed or refused import drops its PDF, and
  the WAL is checkpointed after a drop (secure_delete alone left copies there); a
  refused translation can be retried; a newly approved import remakes a *translated*
  other language; CEFR levels and issuers must survive a translation, worded levels are
  highlighted; contact details in the CV body are highlighted and block the translation.
- **Deferred minors:** two uploads at the same instant both pass the busy check; the
  same file can't be re-picked after an error; Remove has no confirm; clearing a
  required field shows a raw 422; no body-size limit before the 5 MB check; editing an
  approved CV doesn't reach the other language; a manual `worker --once` next to the
  unit marks its running request "restarted"; no timeout on PDF parsing.
