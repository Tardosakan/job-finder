# Android step 15: the CV, one language and easy to edit — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement
> this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the app's master CV shows one language with an EN | HU switch, short fold-out
sections, a visible ✎ Edit per item that opens the item on its own page, and + Add; an edit
in one approved CV reaches the other language by itself. From the author's phone list
(`docs/roadmap.md` §8, item 9).

**Architecture:** the server splits each edit into **copied** fields (names, dates, levels,
contact: written into the other language at once, no AI) and **translated** fields (queued
as one `cv_mirror` request the worker translates). Add and Remove change both languages at
once, so the two lists keep the same items in the same order. The app gets item summaries
from the server and a new edit page.

**Tech Stack:** Python 3.12, FastAPI, SQLite, Anthropic SDK (server); Kotlin, Jetpack
Compose, Retrofit (app `job-finder-android`).

**Spec:** `docs/superpowers/specs/2026-10-30-cv-one-language-design.md` (approved
2026-10-30).

## Global Constraints

- Mirroring only between **approved** CVs: the edited CV is approved and the other
  language has an approved CV. A draft edit stays in that draft. One language → nothing.
- Only **changed** fields reach the other language; unchanged fields there stay as they are.
- Copied vs translated follows `cv_translate`'s split (`TRANSLATE_PROMPT`, `_KEPT` in
  `cv/checks.py`): copied are `contact.*`, `experience[i].employer/start/end/current`,
  `education[i].school/start/end`, `skills[i].level`, `languages[i].level` when it is a
  CEFR level (`C1`), `projects[i].name/tools/start/end`,
  `qualifications[i].name/issuer/year`; everything else is translated.
- Last write wins per field: a mirror never overwrites a field changed in the target after
  the mirror was queued.
- `cv_mirror` is an AI kind: it counts toward `JOB_FINDER_AI_MONTHLY_CAP_USD`.
- `web` never imports `cv.ai` or `worker`; POSTs are JSON and same-site; the schema change
  is migration `0012`.

## Review Focus

1. **The target field was edited by hand before the mirror ran** → the mirror skips that
   field (last write wins), the rest still lands. Test in Task 5.
2. **An item removed or added while a mirror waits** (paths shift) → no crash, no write
   into the wrong item: the changed `was` value makes it skip. Test in Task 5.
3. **Save with nothing changed** → no request, no AI cost. Test in Task 3.
4. **The cost cap is reached** → the request is refused, the CV shows the line with Retry,
   and Retry queues it again. Tests in Tasks 4 and 5.
5. **A changed text holds an e-mail or phone number** → the worker fails it with
   `cv.error.contact_in_body`, as `_translate` does, and sends nothing to the AI. Test in
   Task 5.

## Claude's calls (from the spec's "Decided by Claude", plus the plan's own)

1. One request per Save, carrying `[{path, value, was}]` for the translated fields only
   (JSON in `ai_requests.input`). `was` is the target's value at queue time; the worker
   writes a field only while the target still holds `was`.
2. **Add** inserts the item in both languages at once (experience, education and projects
   at index 0, newest first; the other sections at the end). The target gets the source
   text; its translated fields are then mirrored like an edit.
3. **Retry** re-queues the newest failed or refused `cv_mirror` with the same input.
4. Item summaries (`title`, `subtitle`) are built on the server, so the app and the web
   page share them.
5. The mirror uses `CvReader`'s model (`CV_MODEL`); each call is a few lines, so the cost
   is small.
6. The app remembers the last language in its existing settings store.

---

### Task 1: `is_copied()` (your function)

**Files:** create `src/job_finder/cv/mirror.py`; test `tests/test_cv_mirror.py`.

Claude writes the signature, docstring and tests; the author writes the body.

```python
def is_copied(path: str, value: object) -> bool:
    """Is this CV field copied as it is into the other language (True), or translated
    (False)? path is like "experience[1].employer" or "contact.email"; value is the
    field's new value (a language level is copied only when it is a CEFR level like
    "C1"). The split is cv_translate's: checks.py's _KEPT and _cefr()."""
```

- [x] **Step 1: Tests:** `contact.email` → True; `experience[0].employer` → True;
  `experience[0].title` → False; `experience[2].tasks` → False; `skills[1].level` → True;
  `skills[1].name` → False; `languages[0].level` with `"C1"` → True, with `"felsőfok"` →
  False; `languages[0].language` → False; `projects[0].tools` → True; `goal` → False.
- [x] **Step 2: The body** (the author). Run `uv run pytest tests/test_cv_mirror.py`.

### Task 2: splitting an edit

**Files:** `src/job_finder/cv/mirror.py`; test `tests/test_cv_mirror.py`.

**Interfaces — produces:**

```python
@dataclass(frozen=True)
class Change:
    path: str                      # a leaf, e.g. "experience[1].title"
    value: str | list[str] | None  # the new source value
    was: str | list[str] | None    # the target's value when queued

def split_edit(
    before: MasterCV, after: MasterCV, target: MasterCV, item: str
) -> tuple[MasterCV, list[Change]]:
    """The leaf fields under `item` ("experience[1]", or "goal") that differ between
    before and after: copied ones are written into target (returned); translated ones
    come back as Changes (value from after, was from target)."""
```

- [x] **Step 1: Tests:** a changed `employer` and `title` → target's employer set,
  one Change for `title` with `was` = target's title; nothing changed → target unchanged,
  `[]`; a changed `tasks` list → one Change with the whole list; `goal` → one Change.
- [x] **Step 2: Implement** with `get_at`/`set_at` from `cv/paths.py` and Task 1's
  `is_copied()`.
- [x] **Step 3: Run** the five checks. **Commit:** `feat: split a CV edit into copied and
  translated fields`.

### Task 3: the request kind and mirroring in the store

**Files:** create `src/job_finder/db/migrations/0012_cv_mirror.sql`; modify
`src/job_finder/db/requests.py` (`Kind`, `AI_KINDS`), `src/job_finder/db/cv.py`; tests
`tests/test_db.py` (schema 12), `tests/test_cv_store.py`.

**Interfaces — produces** (in `db/cv.py`; each returns the edited `StoredCv` or None):

```python
def edit_field(conn, profile_id, cv_id, path, value, *, at: datetime) -> StoredCv | None
def save_item(conn, profile_id, cv_id, item: str, values: dict[str, object], *, at: datetime) -> StoredCv | None
def add_item(conn, profile_id, cv_id, section: str, values: dict[str, object], *, at: datetime) -> StoredCv | None
def remove_item(conn, profile_id, cv_id, path) -> StoredCv | None   # unchanged signature
def mirror_target(conn, profile_id, cv: StoredCv) -> StoredCv | None  # the other approved CV, or None
```

- [x] **Step 1: Migration:** rebuild `ai_requests` as `0010` did, with `'cv_mirror'` added
  to the `kind` CHECK; `test_db.py` pins schema 12.
- [x] **Step 2: Tests** (`test_cv_store.py`): with EN and HU approved, `save_item` on EN
  `experience[0]` changing employer and title → HU's employer changed at once, one queued
  `cv_mirror` with `source_cv_id` = EN and input `[{"path": "experience[0].title", ...}]`;
  only a date changed → no request; nothing changed → no request; HU only a draft → no
  change to HU, no request; `edit_field("contact.phone")` → copied into HU, no request;
  `remove_item` on EN → removed from HU too; `add_item("experience", ...)` → index 0 in
  both, HU holds the EN text until the mirror, one request for its translated fields;
  `add_item("skills", ...)` → at the end of both.
- [x] **Step 3: Implement:** each edit loads the target with `mirror_target()`, runs
  `split_edit()`, saves both rows, and queues one request when there are Changes
  (`queue_request(..., input=json.dumps([asdict(c) ...]).encode())`). Unsure paths shift on
  both sides as `remove_item` does today.
- [x] **Step 4: Run** the five checks. **Commit:** `feat: an approved CV edit reaches the
  other language`.

### Task 4: the API

**Files:** `src/job_finder/web/cv.py`, `src/job_finder/web/app.py`, the strings file the
`cv.*` keys live in; tests `tests/test_cv_web.py`, `tests/test_api.py`.

- [x] **Step 1: Tests:** `POST /api/cv/{id}/item` `{"item": "experience[0]", "values":
  {...}}` → 200 with the new `CvOut`, HU's copied fields changed, a `cv_mirror` request
  queued; `POST /api/cv/{id}/add` `{"section": "skills", "values": {"name": "Bash",
  "level": ""}}` → added in both; a bad value → 422 with `bad_value_text()`; another
  account's CV → 404; form and cross-site POSTs refused. `GET /api/cv/view`: every item
  has `title` and `subtitle` (a job: `"Helpdesk – Acme Kft."`, `"2023 – now"`), and
  `state.requests` holds the newest `cv_mirror` with message `"Hungarian updating…"`
  while open; a refused one with the cap text; `POST /api/cv/mirror/retry` re-queues the
  newest failed or refused one (409 when there is none).
- [x] **Step 2: Implement:** `ItemIn(item: str, values: dict[str, ...])`, `AddIn(section,
  values)`; `cv_mirror` in `KINDS`, `_WORKING`, `_DONE`; `title`/`subtitle` on
  `ItemView`/`CvItemOut` with the spec's lines (job "title – employer" / dates; school
  "degree – school" / dates; skill "name · level"; language "language · level"; project
  "name" / dates; qualification "name · year"; contact the name; summary its first line).
  The web `/cv` page keeps working (its field edits now mirror through `edit_field`).
- [x] **Step 3: Run** the five checks. **Commit:** `feat: save and add CV items over the
  API`.

### Task 5: the worker translates the mirror

**Files:** `src/job_finder/cv/ai.py`, `src/job_finder/worker.py`; tests
`tests/test_cv_ai.py`, `tests/test_worker.py`.

**Interfaces — produces:**

```python
CV_MIRROR_VERSION = "cv-mirror-v1"

class CvReader:
    def translate_texts(
        self, texts: list[list[str]], *, to: Literal["hu", "en"]
    ) -> tuple[list[list[str]], Usage]:
        """Each field as its lines (a text field is one line); the same shape back.
        CvInvalid when the shape differs."""
```

- [x] **Step 1: Tests:** with a fake reader, a queued mirror of `title` and `tasks` → HU
  holds the translations, request `done`, one `ai_calls` row; HU's `title` edited by hand
  after queueing → that field skipped, `tasks` written; HU's item removed (paths shifted)
  → nothing written in the wrong item, request `done`; EN no longer approved or HU gone →
  `failed` with `cv.error.source_gone`; a text with the contact e-mail → `failed` with
  `cv.error.contact_in_body`, no AI call; the cap reached → `refused`; the AI answers a
  different shape → `failed` (`cv.error.ai_invalid`).
- [x] **Step 2: Implement:** `_mirror()` beside `_translate()`, dispatched in
  `process_next()`; `translate_texts()` with the `TRANSLATE_PROMPT` rules for wording and a
  strict `{"texts": [[str]]}` schema; set each field with `set_at()` only while
  `get_at(target, path) == change.was`.
- [x] **Step 3: Run** the five checks. **Commit:** `feat: the worker mirrors CV edits`.

### Task 6: the app's CV list (layout A)

Repo `job-finder-android`. **Files:** `data/network/CvDto.kt`, `data/network/CvApi.kt`,
`data/CvRepository.kt`, `model/Cv.kt`, `ui/cv/MasterCvUiState.kt`,
`ui/cv/MasterCvViewModel.kt`, `ui/cv/MasterCvScreen.kt`, `ui/cv/CvSections.kt`,
`res/values/strings.xml`; tests `MasterCvViewModelTest.kt`, `MasterCvScreenTest.kt`,
`CvSectionsTest.kt`.

- [x] **Step 1: Tests:** Screen: an EN | HU `ChoiceSwitch` when there are two CVs; every
  section starts folded with "Experience (3)"; an open section shows each item's title and
  subtitle and a "✎ Edit" button, not its fields; "+ Add" under list sections; the
  `cv_mirror` line with a "Retry" button when it failed. ViewModel: the picked language is
  saved and comes back on the next start; `retryMirror()` calls the API and refreshes.
- [x] **Step 2: Implement:** the DTOs gain `title`/`subtitle`; `cvMirrorRetry()` on
  `CvApi`; the field rows and `FieldEditor` dialog leave the master CV list (the check
  screen keeps them).
- [x] **Step 3: Run** the app checks. **Commit:** `feat: the CV in one language, short
  sections`.

### Task 7: the app's edit page

Repo `job-finder-android`. **Files:** create `ui/cv/CvItemRoute.kt`,
`ui/cv/CvItemScreen.kt`, `ui/cv/CvItemViewModel.kt`; modify `navigation/AppNav.kt`,
`data/network/CvApi.kt`, `data/CvRepository.kt`; tests `CvItemViewModelTest.kt`,
`CvItemScreenTest.kt`.

- [x] **Step 1: Tests:** the page shows every field of the item (tasks one per line, the
  `current` check, choices for levels); Save sends `api/cv/{id}/item` with the values and
  goes back; Add (no item path) sends `api/cv/{id}/add`; a 422 shows its text under the
  form and stays; Cancel and Back send nothing; 🗑 asks first, then calls remove and goes
  back; the CV screen, back from the page, has the same section open and scroll.
- [x] **Step 2: Implement** with the app's usual transitions (step 13).
- [x] **Step 3: Run** the app checks. **Commit:** `feat: edit a CV item on its own page`.

### Task 8: on the Asus and the phone

- [x] Back up the DB (schema 12), deploy the server, run `job-finder init` to migrate,
  restart web and worker (`docs/plan-deploy-asus.md`).
  - 2026-10-30 14:25: both repos pushed (server `3c8f35f`, app `f098c66`); on the Asus the
    timers, web and worker were **stopped** and backed up → `job-finder-2026-10-30.db`
    (schema 11, the rollback point).
  - 2026-10-31: `git pull` (`bfea359..1169606`), `uv sync --frozen`, pytest 1460 passed,
    `job-finder init` → `user_version` 12; all four units started and `active`.
- [x] Phone: switch EN/HU; edit a job's title in EN and see "Hungarian updating…", then the
  HU title translated; change a date and see it in HU at once; add a skill; remove it.
- [x] `docs/history.md` entry (rollback targets), roadmap §8 item 9, `docs/architecture.md`
  (`cv/mirror.py`, `cv_mirror`, schema 12), CLAUDE.md's "written by me" list.

## Log

- 2026-10-30, Task 1: the author asked Claude to write `is_copied()`, so it is not on
  CLAUDE.md's "written by me" list.
- Task 2: `split_edit(None, …)` is a new item (`add_item`); empty fields are skipped.
- Task 3: `drop_pdfs()` now clears only `cv_import` inputs (a failed mirror keeps its
  input for Retry). `save_item` takes only the changed fields; `add_item` fills the
  left-out ones empty.
- Task 4: each list section carries a `blank` item (the empty fields + Add fills in); a
  landed mirror shows no line; subtitles keep the stored dates ("2023-03 – now").
- Tasks 6–7: one app commit (`6d0977e`): the list's Edit needs the page. Contact and
  summary save field by field (`/field`); list items through `/item`. The closed section
  keeps its "3 jobs" line. Keeping the open section and scroll after Save comes from
  Nav3's decorators: checked on the phone (Task 8).
- Final review (Opus): fixed in `2021670` (server) and `f098c66` (app). A mirror now needs
  the two approved CVs to pair item for item (same item counts, same names and dates) and
  no draft waiting; otherwise the CV page says why edits stay in one language. Each change
  carries its item's copied fields, so a moved item fails the mirror
  (`cv.error.mirror_moved`) instead of taking the text. Retry sends every unsent failure;
  contact details or a moved item get their own message and no Retry.
- Deferred minors: the worker reads and replaces outside one transaction (a web edit in
  that millisecond is lost); an empty Add form adds an empty item; the edit page compares
  against the last loaded view; `0012` uses `INSERT … SELECT *`; stored text with spaces
  at its ends is resent once.
- 2026-11-12, Task 8: phone check passed (EN/HU switch, a title edit showed "Hungarian
  updating…" then the translation, a date reached HU at once, a skill added and removed).
  Open, from the author: the mirror translates too word for word. Likely cause: it gets
  only the changed lines, without the item around them (employer, tasks), so it has no
  context for a natural wording (`MIRROR_PROMPT`, `translate_texts()` in `cv/ai.py`).
  `is_copied()` was written by Claude (Task 1), so CLAUDE.md's list is unchanged.
