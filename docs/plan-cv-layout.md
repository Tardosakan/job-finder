# CV layout B, the title in the CV's language, birth date and licence — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement
> this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** every tailored CV gets the calm left-column layout B, one language throughout
(the line under the name included), and a small line with the birth date and driving
licence, which the author edits in the phone app's CV screen.

**Architecture:** two new optional contact fields (stored in the existing JSON, no
migration; the server's generic field list brings them to the web page and the phone's
edit page). The tailoring AI also writes the line under the name; the ad's shortened title
stays as the fallback. The Typst template is redrawn as rows: label left, content right.

**Tech Stack:** Python 3.12, Pydantic, Anthropic SDK, Typst (`typst` package), pypdf;
the Android app needs no code (Task 5 checks it).

**Spec:** `docs/superpowers/specs/2026-11-09-cv-layout-design.md` (approved 2026-11-09).
Starts after Android step 15 is finished on the phone (`docs/plan-android-step-15.md`).

## Global Constraints

- One language per CV: nothing visible on a Hungarian CV is English, and the other way.
- The birth date/licence line shows on **both** languages; an empty field is left out;
  both empty → no line.
- Contact JSON rows stored before this change must still load (no migration).
- `Contact` stays strict for the AI schema: no defaults on its fields (`model.py`'s
  `_STRICT` rule); old rows are filled in when loaded.
- Every prompt or schema change bumps its version in `cv/ai.py`.
- `web` never imports `cv.ai`, `cv.render`, `cv.pdf` or `worker` (tests enforce it).
- Text in the PDF still reads top to bottom in order (label, then its content): no
  separate text column.
- The 2-page limit (`sections.max_pages`) stays.

## Review Focus

1. **A contact row stored before this change** (no `birth_date` key) → loads with both
   new fields empty, the web page and the app show them empty. Test in Task 1.
2. **A birth date typed as "2002.10.28" or "28/10/2002"** → refused with a plain message
   naming the field, the page stays open. Test in Task 1.
3. **The AI leaves the title empty, or writes one over 60 characters** → the ad's short
   title is used, or the line is cut at a word. Test in Task 3.
4. **A tailored CV stored before this change** (no `headline` key) → redrawing it after an
   edit still works and uses the ad's short title. Test in Task 3.
5. **A CV with many jobs** in layout B → still within the page limit or reported
   `too_long` as today; no row split across pages mid-entry. Test in Task 4.

## Claude's calls (from the spec, plus the plan's own)

1. `birth_date` is `YYYY-MM-DD`; `driving_licence` is free text ("B", "B, C").
2. The title is a new `headline` in the tailoring answer; `TailoredCV.headline` defaults
   to `""` so old rows load (it is not part of an AI schema).
3. The title is **not** editable on the tailored CV page (not asked for); if the AI's
   line is wrong, "make again" fixes it. Easy to add to `EDITABLE` later.
4. Hungarian dates: "2002. október 28."; English: "28 October 2002".

## Your function

**`long_date(value: str, language: str) -> str`** in `cv/render.py` (Task 4): turns
`"2002-10-28"` into `"2002. október 28."` (hu) or `"28 October 2002"` (en). Signature,
docstring and tests are ready before you write the body.

---

### Task 1: the two contact fields

**Files:** modify `src/job_finder/cv/model.py`, `src/job_finder/db/cv.py:391,418`,
`src/job_finder/web/cv.py:56` (`_FIELDS`), `src/job_finder/web/strings/en.toml`
(`[cv.field]`); tests `tests/test_cv_model.py`, `tests/test_cv_store.py`,
`tests/test_cv_web.py`.

**Interfaces — produces:**
- `Contact.birth_date: str | None` (validated `YYYY-MM-DD`, description "Birth date as
  YYYY-MM-DD; empty when the CV gives none.") and `Contact.driving_licence: str | None`
  (description "Driving licence categories as written, e.g. B.").
- `load_contact(raw: str) -> Contact` in `cv/model.py`: the stored JSON, missing keys
  filled with `None`.

- [ ] **Step 1: Tests:**
  - `test_contact_birth_date_must_be_full_date`: `"2002-10-28"` passes; `"2002.10.28"`,
    `"2002-10"` and `"2002-13-01"` raise `ValidationError`.
  - `test_load_contact_fills_missing_fields`: an old row's JSON (no new keys) →
    `birth_date is None and driving_licence is None`.
  - `test_import_schema_has_contact_birth_date`: `"birth_date"` and `"driving_licence"`
    are in `IMPORT_SCHEMA`'s contact `required` list.
  - store: `edit_field(…, "contact.birth_date", "28/10/2002")` raises `BadPath`;
    `"2002-10-28"` is stored and read back.
  - web: `GET /api/cv` lists `contact.birth_date` and `contact.driving_licence` as `text`
    fields labelled "Birth date (YYYY-MM-DD)" and "Driving licence".
  - mirror: `is_copied("contact.birth_date", "2002-10-28")` is `True` (already true for
    every contact field; the test pins it).
- [ ] **Step 2: Run** them: they fail.
- [ ] **Step 3: Implement:** the fields with a `_birth_date` validator beside `_cv_date`
  (use `date.fromisoformat` so a 13th month fails); `load_contact()` and use it at both
  `db/cv.py` reads; the two `_FIELDS` entries and labels.
- [ ] **Step 4: Run** the five checks. **Commit:** `feat: birth date and driving licence
  in the CV contact`.

### Task 2: the import reads them

**Files:** modify `src/job_finder/cv/ai.py` (`IMPORT_PROMPT`, `CV_IMPORT_VERSION`); test
`tests/test_cv_ai.py`.

- [ ] **Step 1: Test** `test_import_prompt_puts_licence_in_contact`: `IMPORT_PROMPT`
  names birth date and driving licence in the contact rule and says a driving licence is
  not a qualification; `CV_IMPORT_VERSION == "cv-import-v2"`.
- [ ] **Step 2: Implement:** the contact rule becomes "Contact details (name, email,
  phone, home town, profile links, birth date as YYYY-MM-DD, driving licence categories)
  go only in contact, never in any other field. A driving licence is never a
  qualification." Change `Qualification.name`'s description to "Certificate or licence
  (not a driving licence)." (a schema change, covered by the same bump).
- [ ] **Step 3: Run** the five checks. **Commit:** `feat: the CV import reads birth date
  and driving licence`.

### Task 3: the title in the CV's language

**Files:** modify `src/job_finder/cv/tailored.py` (`TailorAnswer`, `TailoredCV`,
`build_tailored`), `src/job_finder/cv/ai.py` (`TAILOR_PROMPT`, `CV_TAILOR_VERSION`),
`src/job_finder/cv/headline.py`, `src/job_finder/worker.py:456,491,556`; tests
`tests/test_cv_headline.py`, `tests/test_cv_ai.py`, `tests/test_worker.py`.

**Interfaces — produces:**
- `TailorAnswer.headline: str` (description "The job applied for, in short, in the CV's
  language, e.g. Alkalmazástámogatási specialista.").
- `TailoredCV.headline: str = ""`, filled by `build_tailored` from the answer.
- `headline_for(written: str, ad_title: str) -> str` in `cv/headline.py`: `written` cut
  like `short_title()` (≤ `MAX_LENGTH` at a word); when that is `""`,
  `short_title(ad_title)`.

- [ ] **Step 1: Tests:**
  - `test_headline_for_prefers_written`: `("Alkalmazástámogatási specialista",
    "Application Support Specialist")` → the Hungarian one.
  - `test_headline_for_falls_back`: `("", "Application Support Specialist (m/f)")` →
    `"Application Support Specialist"`; a 90-character `written` → ≤ 60, ends at a word.
  - `test_old_tailored_row_loads`: a `TailoredCV` JSON without `headline` → `""`.
  - `test_tailor_prompt_asks_headline`: the prompt asks for the title in the CV's
    language; `CV_TAILOR_VERSION == "cv-tailor-v3"`.
  - worker (with `_record_headlines`): a fake answer with headline
    `"Alkalmazástámogatási specialista"` → `render_pdf` gets it; a stored tailored CV
    without one, redrawn after an edit → gets the ad's short title.
- [ ] **Step 2: Run** them: they fail.
- [ ] **Step 3: Implement:** the prompt gains "headline: the job you write this CV for,
  as the ad names it, in short, in the CV's language (translate an English title for a
  Hungarian CV, and the other way)."; `_headline()` in the worker becomes
  `headline_for(cv.headline, <ad title>)` at both draw sites.
- [ ] **Step 4: Run** the five checks. **Commit:** `feat: the line under the name in the
  CV's language`.

### Task 4: layout B and the birth date line

**Files:** modify `src/job_finder/cv/template.typ`, `src/job_finder/cv/render.py`
(`_data`); test `tests/test_cv_render.py`.

**Interfaces — produces:** `long_date(value: str, language: str) -> str` (**your
function**) and `personal_line(contact: Contact, language: str) -> str` in
`cv/render.py`; `_data()` gains `"personal": personal_line(...)`.

- [ ] **Step 1: Tests:**
  - `long_date`: `("2002-10-28", "hu")` → `"2002. október 28."`; `("2002-10-28", "en")`
    → `"28 October 2002"`; `("2002-01-05", "hu")` → `"2002. január 5."` (no leading zero).
  - `personal_line`: both fields, hu → `"Született: 2002. október 28. · Jogosítvány: B"`;
    en → `"Born: 28 October 2002 · Driving licence: B"`; only the licence →
    `"Jogosítvány: B"`; neither → `""`.
  - the PDF text (pypdf) of a sample Hungarian CV: holds the personal line under the
    contact line; "SZAKMAI TAPASZTALAT" comes before the first job's title (reading order).
  - `test_many_jobs_page_count`: a CV with 8 jobs × 5 bullets → `render_pdf` returns its
    real page count, no error (the worker's `too_long` check stays in charge).
- [ ] **Step 2: Run** them: they fail. Then **the author writes `long_date()`'s body.**
- [ ] **Step 3: Implement** `personal_line()` and the template, as in the spec's goal 1:
  - a thin `rule` line under the header; the personal line in grey, smaller, under the
    contact line;
  - each section a `grid(columns: (32mm, 1fr))` row: the label upper case, letter-spaced
    (`tracking: 0.08em`), 8.5pt, `accent`; a thin `rule` line between rows;
  - jobs, projects, schools: an inner `grid(columns: (24mm, 1fr, auto))` with the span,
    the title in bold, the place right; the employer (or degree, or tools) on the next
    line in `grey`; bullets under it (markers in `grey`, not `accent`);
  - skills and languages side by side with `h(1.2em)` between them, the name not bold,
    the level in grey;
  - the accent only on section labels and the headline.
- [ ] **Step 4: Look at it:** render the test CV with and without a photo into the
  scratchpad and compare with the mockup's option B. Both fit the page limit they fit
  today.
- [ ] **Step 5: Run** the five checks. **Commit:** `feat: CV layout B with the birth date
  line`.

### Task 5: the phone app

Repo `job-finder-android`. The edit page draws the fields the server sends
(`CvItemScreen`), so no code should change.

- [ ] **Step 1: Test** in `CvItemScreenTest.kt`: a contact item whose fields include
  `contact.birth_date` and `contact.driving_licence` shows both as text fields with their
  labels, and Save sends them. If it passes as is, commit only the test: `test: the
  contact page shows birth date and licence`.

### Task 6: on the Asus and the phone

- [x] Back up the DB, deploy (`docs/plan-deploy-asus.md`), restart web and worker. No
  schema change: the rollback target is the commit before Task 1.
- [x] Phone: CV → Contact → ✎ Edit: type the birth date and "B", save; the other
  language's CV has them too (mirror). A wrong date shows the error text.
- [x] (Hungarian half) Save a job with an English title and a Hungarian ad, make its CV: layout B, the
  title in Hungarian, the personal line in Hungarian. Then one in English.
- [ ] If the old CV lists the driving licence under certificates, remove it there.
- [x] `docs/history.md` entry, `docs/roadmap.md` §8, CLAUDE.md's "written by me" list
  (`long_date()`), `docs/architecture.md` if a module's job changed.

## Log

- 2026-11-09, Tasks 1–5 done on branch `cv-layout` (app repo: branch `cv-layout`, one
  test). The author asked Claude to write `long_date()`, so it is not on CLAUDE.md's
  "written by me" list. The date column is 27 mm (24 wrapped "2023.03 – jelenleg"); long
  section names wrap in their column, as in the author's sample CV.
- Final review: a partial birth date ("1990") failed the whole import; now it is left
  empty and marked unsure (`ImportAnswer`), and the prompt asks for a full date only.
  Deferred minors: a long place squeezes the job title; a very long skill can't wrap; a
  licence still under certificates shows twice until removed; no check of the headline's
  language; `test_many_jobs_page_count` is weak.
- Known, older than this branch: `test_stale_rendering_back_to_draft_on_start` fails
  (fixed `NOW` vs the worker's real-clock hourly expiry).
- 2026-11-09/10, Task 6: deployed (`1925e2d`, backup `job-finder-2026-11-09.db` at
  18:20, rollback target `1169606`, no schema change); birth date and licence saved on
  the phone; the English-titled ad got a Hungarian headline. Not yet: an English CV, and
  the author still has to move the licence out of Képesítések in the master CV.
- Afterwards, from the author's look at real CVs and previews (`local/preview_cv.py`,
  git-ignored: the local prompt on the live master CV and saved ads, page 1 as PNG), and
  a source check of what each CV part should hold (profession.hu, Jobseeker HU,
  Europass, CareerBuilder/Harris 2013, Ladders 2018, university career guides):
  - `4fe38af`: the AI never saw the ad's title (the page text starts at the tasks), so
    it guessed the headline: the worker now sends "Title: …"; a merged skill takes its
    sources' lowest level (Python + C++ showed "haladó").
  - `9f666e7`, `57c0139`, `7c3b48e` (prompts `cv-tailor-v4` → `v7`): the summary is a
    profile under 35 words: a noun phrase with the direction from the master CV's goal,
    "Erősségeim:" with three pieces of concrete work, "Célom:" written for each ad with
    the job as a step; no languages, licence, year counts, unproven traits,
    "jelentkezem"; "kamatoztat" banned. Bullets: 2 to 3 per job, each fact in one place,
    a past tense verb in every Hungarian bullet (`cv.problem.voice`, code check), no
    closing full stop. Skills: technical first, at most two personal ones that a bullet
    shows, Hungarian words. No brackets: levels as "C++ – haladó".
  - `cfbda48`: the job header as the author chose in the browser (variant B): title in
    bold, the employer alone under it in grey, the place under the dates.
- For the author's master CV (not code): the licence out of Képesítések; the English
  level with proof ("B2/C1 – 2 év amerikai középiskola"); "pályakezdő" out of the goal;
  the MATE programme and whether it is ongoing; 1–2 results per job (the biggest gap
  the sources point to: the bullets are duties because the master CV has no results).
- Deferred: the headline's language is held only by the prompt (a code check would flag
  Hungarian titles without accents); the summary's 3-line shape and word count are not
  checked in code.
