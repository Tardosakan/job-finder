# The web's master CV in one language, an item on its own page, the tailored CV folded — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Part 3, step 4 of the iPhone design: the web's Master CV shows one language
with an EN | HU switch, short fold-out sections, a visible ✎ Edit opening an item on its
own page, + Add, and the mirror's line with Retry; the tailored CV page folds the same
way, as the Android app does.

**Architecture:** No migration, no new API: `/api/cv/{id}/item`, `/add`, `/field`,
`/remove`, `/mirror/retry` and the item summaries (`ItemView.title/subtitle`, `blank`,
`CvStateOut.notes`) exist since Android step 15. The web adds a server-rendered edit page
(`GET /cv/{cv_id}/edit`), turns `cv.html` into `<details>` sections (one open at a time
with `name=`), and draws the tailored page's fields as text that opens a `<dialog>`
editor in a draft.

**Tech Stack:** FastAPI, Jinja2, plain JS, pytest + BeautifulSoup, Playwright (e2e).

**Spec:** `docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`, Part 3 item 4.
Android reference: `docs/plan-android-step-15.md` (Tasks 6–7 and the Log), the app's
`ui/cv/MasterCvScreen.kt`, `CvSections.kt`, `CvItemScreen.kt`, `CheckCvScreen.kt`.

## Global Constraints

- Every word comes from both catalogues (`web/strings/en.toml`, `hu.toml`, same keys,
  plurals with both forms); templates and scripts have no words of their own
  (`tests/test_strings.py`).
- Every request needs a known `Tailscale-User-Login`; an account sees only its own CVs
  (another account's `cv_id` → 404). GETs are `query_only`; POSTs are JSON.
- CSS/JS links go through `static_url()`. No migration. `web` imports no `cv.ai`,
  `cv.render`, `cv.pdf`, `worker`.
- The five checks before every commit (`CLAUDE.md`).

## Claude's calls (Android is the reference; nothing new invented)

1. **The language:** `/cv?language=hu|en`, remembered in a `jf_cv_language` cookie the
   same way as the Feed's `?view=`/`jf_view` (`prefs.js`'s `remember`). The query wins
   over the cookie; a language with no CV falls back to the first of `state.cvs` (Android:
   `languages.first()`). The switch shows only with two CVs; it is links (works without JS).
2. **Sections:** `<details name="cv-section">` (one open at a time, as Android's cards),
   all closed, except `?open=<section>` which renders that one open (the way back from
   the edit page). A closed section shows its line: "3 jobs" (`tn("cv.count.<name>")`), or
   a one-record section's first filled text cut at 40 characters with "…"; and a ⚠ when a
   field or the section has a flag.
3. **An item row:** its title (or "—"), subtitle, its first field flag, and a "✎ Edit"
   link. A list section ends with "+ Add". Contact and Summary have one row each.
4. **The edit page** `GET /cv/{cv_id}/edit?item=experience[0]` (a list item),
   `?item=contact` / `?item=goal` (the one-record sections), `?section=skills` (Add, from
   the section's `blank`). Save sends only the changed fields: a list item through
   `/item` (check fields as booleans), Add through `/add`, contact/summary one `/field` per
   changed field (as Android's Log says). Nothing changed → no POST. Success, Cancel and
   the top bar's Back all go to `/cv?language=<cv's language>&open=<section>`. A 422 shows
   its text under the form and the typed values stay. Remove (an existing list item only)
   asks `confirm_remove`, then `/remove`, then back.
5. **The mirror line:** each `state.requests` line as today; one with `retry` gets a
   Retry button (`POST /api/cv/mirror/retry`, then reload). `state.notes` show under them.
6. **The tailored page:** the same `<details>` sections; a closed one shows its item count
   (`tn("cv.tailored.count", n)`) or the summary's first text, and a red ⛔/yellow ⚠ icon
   for its worst unconfirmed mark. Open, an item shows head, sub, each field as label over
   its text, marks and Confirm/Remove as today. In a draft each field is a button that
   opens one `<dialog>` with its input (text, textarea for `area`/`lines`); Save posts
   `/field` and reloads with `?open=<section>`; Cancel closes it. Approved: plain text.
7. Edit page title: the section's title. The "Master CV" heading text stays as it is.

## Review Focus

1. **A cookie or `?language=` naming a language with no CV** → the first CV shows, no
   500. Test in Task 1.
2. **An edit URL for another account's CV, an item past the end (`experience[9]`), a list
   section given as `item=skills`, or an unknown `section=`** → the 404 page, never a 500
   or another account's text. Test in Task 2.
3. **Save with nothing changed** → no POST, no `cv_mirror` queued, back to the list.
   Test in Task 2 (e2e).
4. **A refused Save (422)** → the message under the form, the page stays with the typed
   values. Test in Task 2 (e2e).
5. **A Hungarian account** sees Hungarian counts and buttons on both pages. Tests in
   Tasks 1 and 3.

---

### Task 1: the Master CV list in one language

**Files:**
- Modify: `src/job_finder/web/cv.py` (beside `cv_sections`), `src/job_finder/web/app.py`
  (`GET /cv`, ~line 829), `src/job_finder/web/templates/cv.html`,
  `src/job_finder/web/static/cv.js`, `src/job_finder/web/static/prefs.js` (or cv.js: the
  cookie), `src/job_finder/web/static/app.css`, `web/strings/en.toml`, `hu.toml`
- Test: `tests/test_cv_web.py`

**Interfaces — produces** (in `web/cv.py`):
- `CV_LANGUAGE_COOKIE = "jf_cv_language"`
- `section_line(section: SectionView) -> str` — Claude's call 2's closed line.
- `section_flagged(section: SectionView) -> bool` — the section or any field has a flag.
- `shown_cv(cvs: list[CvOut], wanted: str | None) -> CvOut | None` — the CV in `wanted`,
  else the first; `None` with no CV.
- The `/cv` context: `state`, `cv` (the shown `CvOut` or None), `sections`
  (`cv_sections` of it), `languages`, `open` (the `?open=` name or None).
- Strings: `cv.count.{experience,education,skills,languages,projects,portfolio,qualifications}`
  (plurals), `cv.edit`, `cv.add`, `cv.mirror_retry`, `cv.flagged`.

- [x] **Step 1: Failing tests** (`tests/test_cv_web.py`, with the file's EN+HU approved
  setup):
  - `test_cv_page_shows_one_language_with_a_switch`: `/cv` has one `[data-cv]`, a
    `.jf-switch` with links `?language=en` and `?language=hu`, the first `aria-current`.
  - `test_cv_page_language_from_query_then_cookie`: `?language=hu` shows the HU id; a
    `jf_cv_language=hu` cookie alone shows HU; `?language=en` beats the cookie.
  - `test_cv_page_unknown_language_falls_back` (Review Focus 1): only an EN CV and
    `?language=hu` → 200, the EN CV, no switch.
  - `test_cv_sections_closed_with_counts`: every `details.cv-section` without `open`;
    three jobs → the summary says "3 jobs"; Summary's line is its first 39 chars + "…".
  - `test_cv_page_opens_the_asked_section`: `?open=experience` → that `details` has `open`.
  - `test_cv_item_rows_have_edit_links`: a job row shows "Helpdesk – Acme Kft." and its
    dates and links `/cv/{id}/edit?item=experience[0]`; Skills ends with a link
    `/cv/{id}/edit?section=skills`; Contact's row links `?item=contact`.
  - `test_cv_page_mirror_retry_button`: a refused `cv_mirror` → a `[data-mirror-retry]`
    button; `state.notes` text shown.
  - `test_cv_page_speaks_hungarian` (Review Focus 5): a `hu` account → "3 munkahely"-style
    count from `hu.toml` and the HU Edit word.
- [x] **Step 2: Run** `uv run pytest tests/test_cv_web.py -k "cv_page or cv_sections or
  cv_item_rows" -v`: FAIL.
- [x] **Step 3: Implement** the three functions, the route, the template (keep upload,
  approve, request banners), `cv.js` (drop the inline field inputs and `/field` saving;
  add Retry; remove stays only on the edit page), the cookie on a switch tap, CSS for the
  rows (title/subtitle/flag left, Edit right) and the `<details>` chevron. Strings in both
  catalogues.
- [x] **Step 4: Run** the five checks. **Commit:** `feat: the web's CV in one language, short sections`.

### Task 2: an item on its own page

**Files:**
- Create: `src/job_finder/web/templates/cv_item.html`, `src/job_finder/web/static/cv_item.js`,
  `tests/e2e/test_cv.py`
- Modify: `src/job_finder/web/cv.py`, `src/job_finder/web/app.py`, `app.css`, catalogues
- Test: `tests/test_cv_web.py`

**Interfaces — produces:**
- `edit_target(sections: list[SectionView], item: str | None, section: str | None) -> tuple[SectionView, ItemView, bool] | None`
  in `web/cv.py`: the section, the item to fill in (an existing one, or the section's
  `blank` for Add) and whether it is new; `None` for anything else (404).
- `GET /cv/{cv_id}/edit` renders `cv_item.html` with `cv`, `section`, `item`, `new`,
  `back` (`/cv?language=..&open=..`). Its root carries `data-cv`, `data-item` (or
  `data-section` for Add), `data-kind` = `list` | `record` | `add`, `data-back`.
- Strings: `cv.save`, `cv.cancel`, `cv.lines_hint`.

- [x] **Step 1: Failing tests** (`tests/test_cv_web.py`):
  - `test_edit_page_shows_every_field_of_the_item`: `?item=experience[0]` → inputs for
    title, employer, start, end, a checkbox for `current`, a textarea for tasks (one per
    line), Save, Cancel and Remove; Cancel's href is `/cv?language=en&open=experience`.
  - `test_edit_page_for_add_is_empty_without_remove`: `?section=skills` → empty inputs,
    a select for level, no Remove.
  - `test_edit_page_contact_has_no_remove`: `?item=contact` → contact fields, no Remove.
  - `test_edit_page_404s` (Review Focus 2): another account's CV; `experience[9]`;
    `item=skills`; `section=contact`; `section=nope`; no `item` nor `section` → 404 each.
- [x] **Step 2: Run them:** FAIL.
- [x] **Step 3: Implement** `edit_target`, the route, the template (the old `field_input`
  macro moves here, inputs ≥ 16 px), `cv_item.js` (Claude's call 4: compare each input
  with its rendered value, send only changed; 422 → `.cv-error`; Remove).
- [x] **Step 4: E2E** `tests/e2e/test_cv.py` (marker `e2e`, the existing e2e fixtures):
  `test_edit_a_job_title_goes_back_with_the_section_open`: open Experience, Edit, change
  the title, Save → back on `/cv` with Experience open and the new title, one `cv_mirror`
  row in the DB; `test_save_with_nothing_changed_sends_nothing` (Review Focus 3): Save →
  back, no `cv_mirror` row; `test_refused_save_keeps_the_typed_values` (Review Focus 4):
  clear a required field, Save → the error under the form, the URL unchanged, the other
  typed text still there; `test_add_a_skill`: + Add in Skills, fill, Save → its row shows.
- [x] **Step 5: Run** the five checks and `uv run pytest tests/e2e/test_cv.py -m e2e`.
  **Commit:** `feat: edit a CV item on its own web page`.

### Task 3: the tailored CV folded

**Files:**
- Modify: `src/job_finder/web/tailored.py`, `app.py` (`/cv/tailored/{id}`: `open`),
  `templates/tailored.html`, `static/tailored.js`, `app.css`, catalogues
- Test: `tests/test_tailored_web.py`

**Interfaces — produces** (in `web/tailored.py`):
- `section_alert(section: SectionView) -> Literal["blocked", "confirm"] | None` — red
  beats an unconfirmed yellow (item and field marks).
- `section_line(section: SectionView) -> str` — the count or the summary's first text,
  40 characters as in Task 1.
- Strings: `cv.tailored.count` (plural), `cv.tailored.blocked`, `cv.tailored.to_confirm`,
  `cv.tailored.edit` (the dialog's aria label) — reuse `cv.save`, `cv.cancel`.

- [x] **Step 1: Failing tests:**
  - `test_tailored_sections_fold_with_marks`: a draft with a red mark in experience →
    every section closed, Experience's summary has the blocked icon/label and "2 jobs".
  - `test_tailored_draft_fields_open_an_editor`: a draft → each field is a
    `button[data-edit="<path>"]` showing its value; one `<dialog>` on the page.
  - `test_tailored_approved_is_plain_text`: approved → no `[data-edit]`, no `<dialog>`.
  - `test_tailored_opens_the_asked_section`: `?open=skills` → that `details` open.
  - `test_tailored_speaks_hungarian`: a `hu` account → the HU count word.
- [x] **Step 2: Run them:** FAIL.
- [x] **Step 3: Implement** (Claude's call 6); `tailored.js` fills the dialog from the
  button's data (path, kind, value as JSON), saves with `/field`, reloads to
  `?open=<section>`; Confirm/Remove/Approve reload the same way.
- [x] **Step 4: Run** the five checks and the e2e tests. **Commit:** `feat: the tailored CV page folds like the master CV`.

### Task 4: docs, then the Asus and the phone

- [x] Final whole-branch review; fixes; merge into `main`, push.
- [x] `docs/history.md` entry (rollback targets: server `a19332f`, schema 20, unchanged),
  `docs/architecture.md` (`cv_item.html`, `cv_item.js`), the design's Part 3 line, the
  "Where we are" note.
- [ ] The author: deploy (`docs/plan-deploy-asus.md`; no migration), then on the phone:
  EN | HU, open a section, Edit a job title and see "Hungarian updating…", Add and Remove
  a skill, a tailored draft's field edit.

## Log

- Task 1: the language cookie is set by the server on `?language=` (works without JS);
  the switch has its own label `cv.language_switch`; upload moved to the bottom.
- Task 2: an empty Add sends nothing, like an unchanged Save; the CV page's Back goes to
  Me; Save leaves the edit page with `location.replace` (Back doesn't reopen it).
- Task 3: the closed tailored sections reuse `cv.count.*`; two e2e tests for the dialog.
- Final review (self): `dialog.returnValue` reset on each opening (Escape keeps the last
  one in some browsers). Deferred minors: contact/summary save field by field (a refused
  second field leaves the first saved); "nothing changed" compares with the page as
  loaded (both as Android).
