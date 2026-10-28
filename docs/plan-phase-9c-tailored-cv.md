# Phase 9c: the tailored CV — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Date: 2026-10-27 · **Spec:** `docs/superpowers/specs/2026-10-27-accounts-and-cv-design.md`,
part 3 ("Tailored CV + cover letter"), **without the cover letter** (the author: most
employers don't ask for one; it comes later, see "Not in this plan"). Builds on 9b
(`docs/plan-phase-9b-master-cv.md`).

**Goal:** a like (or a "Make CV" tap on a saved job) has the worker write a CV tailored to
that ad from the approved master CV, in the language the ad wants; code checks every line
against the master CV; the author checks the highlighted changes on the phone, edits,
confirms the 🟡 items and approves; the approved CV is a text-based PDF.

**Architecture:** the web app queues a `cv_tailor` request row (kind added in migration
0010) tied to the like's decision, so undoing the like deletes the request and anything
made from it (`ON DELETE CASCADE`). The worker checks the ad text (code), picks the
language (code), and asks Claude only for **the words and the choice**: which master items
to show, in which order, rewritten bullets, a summary, skill names. **The facts are copied
by code** from the master CV (titles, employers, dates, places, levels, contact), so most
of the 🔴 zone can't be broken at all; what the AI writes freely (summary, bullets,
descriptions, skill names) goes through `new_claims()` and the other code rules. A failed
rule gets one retry; the result is stored as a draft with its problems. The PDF is made by
Typst in the worker; approve queues a `cv_render` that re-renders the edited text and
checks the page count. Marks (🔴/🟡) are computed on read by web-safe code, so an inline
edit re-checks at once. The check screen is a PWA page (the phone app's screens are part 4).

**Tech Stack:** Python 3.12, SQLite (numbered migrations), FastAPI + Jinja2 + plain JS,
`anthropic` SDK (structured outputs), `typst` (new runtime dependency, worker only), `pypdf`
(page count, text check), pytest.

## Global Constraints

- The five checks (`CLAUDE.md`) pass before every commit.
- Schema change only as `db/migrations/0010_tailored_cv.sql`; only the CLI migrates. No
  `;` inside strings or triggers (the runner splits on `;`).
- Web app rules unchanged (login, JSON + same-site POSTs, `query_only` GETs, another
  account's id → 404). The web app never imports `job_finder.cv.ai`, `job_finder.cv.render`,
  `job_finder.worker`, `typst`, `pypdf` or `anthropic` (`COSTLY` in `tests/test_web.py`
  gets `job_finder.cv.render` and `typst`).
- Real CVs and real ads never go into the repo. Tests use the made-up person from 9b
  ("Teszt Elek", `teszt@example.com`, `+36 1 234 5678`, `sample_cv()`), made-up ads.
- **The AI never gets the contact details** (as 9b's translate call): the tailor call gets
  the master CV body and the ad text only. The worker refuses with `cv.error.contact_in_body`
  when `contact_in_body()` finds them in the body. A test asserts the contact strings are
  absent from the request.
- Model: `TAILOR_MODEL = "claude-sonnet-5-5"` in `config.py` (env `JOB_FINDER_TAILOR_MODEL`),
  same call shape as `CvReader._ask` (structured outputs, `effort: "medium"`,
  `max_tokens=16000`, server-side fallback). ≈ 7k tokens in, ≤ 3k out ≈ $0.05 a CV, a retry
  doubles it. The 9b cap (`JOB_FINDER_AI_MONTHLY_CAP_USD`, purposes `cv_%`) covers it;
  `ai_calls.purpose = "cv_tailor"`. `cv_render` makes no AI call and is never refused by
  the cap.
- **Ad text is enough** (`ad_problem()`): the posting's ad text (`details.text`, status
  `ok`) has ≥ 600 non-space characters → else `cv.error.ad_short`; its latest facts exist →
  else `cv.error.ad_unread`; facts have `key_tasks` and at least one requirement
  (`skills_required`, `min_years_experience`, `education_required` not `none`/`unknown`,
  or `languages`) → else `cv.error.ad_vague`. All checked before any AI call.
- **Language:** `cv_language(ad_text)` (your function): the language the ad asks the CV
  in, else the ad's own language; `hu` or `en`. The approved master CV in that language is
  the source; none → `cv.error.no_master_hu` / `cv.error.no_master_en`, no AI call.
- **Editable on the check screen:** `summary`, `experience[i].bullets`,
  `projects[i].description`, `skills[i].name`, and removing a list item. Every other path
  (titles, employers, dates, levels, schools, languages, qualifications) is a fact:
  `cv.error.fact_field` ("change it in the master CV").
- Limits: CV ≤ the section set's `max_pages` (default 2); a liked-but-never-applied CV is
  deleted when its posting is closed, unseen for `LIVE_DAYS` (7), or 30 days after it was
  made, whichever is first. The PDF and the draft text are personal data: deleting uses
  `secure_delete` and a WAL checkpoint, as 9b's `drop_pdfs()`.
- UI strings in `web/strings/en.toml`, CSS/JS through `static_url()`.

## Review Focus

1. **The author undoes the like while the worker is writing** → the decision, the request
   and nothing else are gone; the worker's save hits the missing decision, logs
   "cancelled", stores nothing and keeps running → test in Task 6.
2. **An ad that is short, unread or vague** (a profession.hu alert with no ad page, a
   board feed that is one paragraph) → `failed` with its `cv.error.ad_*` key, no AI call;
   the Saved row says why → tests in Task 2 and Task 6.
3. **An English ad but only a Hungarian master CV approved** (or the reverse) →
   `cv.error.no_master_en`, no AI call → test in Task 6.
4. **An inline edit adds a number, a tool or an employer** that isn't in the master CV
   (`"…saved 40% on Splunk"`) → a 🔴 mark on that path at once, approve refused (409) →
   tests in Task 3 and Task 8.
5. **Edits make the CV longer than its page limit** → approve queues a render, which ends
   with the draft back on the screen and `cv.problem.too_long` → test in Task 6.

## Files

- Create `src/job_finder/db/migrations/0010_tailored_cv.sql` — `ai_requests` rebuilt (new
  kinds, `decision_id`), `tailored_cvs`, `profiles.cv_after_like`.
- Create `src/job_finder/db/tailored.py` — store, get, edit, confirm, approve, send, expire.
- Create `src/job_finder/cv/style.py` + `cv-style.example.toml` — section sets, banned
  phrases, lead words (web-safe); the git-ignored `cv-style.toml` extends them.
- Create `src/job_finder/cv/ad.py` — `looks_hungarian()`, `cv_language()` (**your
  function**), `ad_problem()` (web-safe).
- Create `src/job_finder/cv/tailored.py` — `TailorAnswer`, `TailoredCV`, `build_tailored()`
  (web-safe).
- Create `src/job_finder/cv/tailor_checks.py` — `Mark`, `new_claims()`, `tailor_marks()`,
  `rule_problems()` (web-safe).
- Modify `src/job_finder/cv/paths.py` — generic over any model; `shifted_path()` moved here
  from `db/cv.py`.
- Modify `src/job_finder/cv/ai.py` — `Tailor.tailor_cv()`; `_ask` shared.
- Create `src/job_finder/cv/render.py`, `src/job_finder/cv/template.typ` — the PDF (worker only).
- Modify `src/job_finder/worker.py` — `cv_tailor`, `cv_render`, hourly expiry.
- Modify `src/job_finder/config.py` — `TAILOR_MODEL`, `tailor_model`, `cv_style_path`.
- Modify `src/job_finder/db/requests.py` — the new kinds, `decision_id`, `AI_KINDS`.
- Modify `src/job_finder/web/app.py`, create `src/job_finder/web/tailored.py` (models and
  view), `web/templates/tailored.html`, `web/static/tailored.js`; modify `saved.html`,
  `saved.js`, `me.html`, `prefs.js` or a new toggle handler, `cv.js` (9b minors),
  `web/strings/en.toml`, `web/static/app.css`.
- Tests: `tests/test_tailored_store.py`, `tests/test_cv_style.py`, `tests/test_cv_ad.py`,
  `tests/test_tailor_checks.py`, `tests/test_tailor_ai.py`, `tests/test_cv_render.py`,
  `tests/test_tailored_web.py`; `tests/test_worker.py`, `tests/test_requests.py`,
  `tests/test_db.py` (version 10), `tests/test_web.py` (`COSTLY`), `tests/test_cv_web.py`
  (9b minors); `tests/factories.py` gets `sample_ad()` and `sample_tailor_answer()`.
- Docs: `docs/architecture.md`, `docs/usage.md`, `docs/history.md`, `CLAUDE.md`,
  `.gitignore` (`cv-style.toml`), this plan's Log.

---

### Task 1: Schema 10, the store and the style config

**Files:**
- Create: `src/job_finder/db/migrations/0010_tailored_cv.sql`, `src/job_finder/db/tailored.py`,
  `src/job_finder/cv/style.py`, `src/job_finder/cv/tailored.py` (models), `cv-style.example.toml`
- Modify: `src/job_finder/db/requests.py`, `src/job_finder/config.py`, `src/job_finder/cv/paths.py`,
  `src/job_finder/db/cv.py`, `tests/factories.py`, `.gitignore`
- Test: `tests/test_tailored_store.py`, `tests/test_cv_style.py`, `tests/test_requests.py`,
  `tests/test_db.py`

**Interfaces:**
- Produces (migration 0010):
  - `ai_requests` rebuilt (create `ai_requests_new`, copy every row, drop, rename,
    recreate `ai_requests_queue`): `kind IN ('cv_import', 'cv_translate', 'cv_tailor',
    'cv_render')`, plus `decision_id INTEGER REFERENCES decisions (id) ON DELETE CASCADE`
    and `tailored_id INTEGER REFERENCES tailored_cvs (id) ON DELETE CASCADE` (`cv_render`).
    `tailored_cvs` is created first.
  - ```sql
    CREATE TABLE tailored_cvs (
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
        decision_id INTEGER NOT NULL UNIQUE REFERENCES decisions (id) ON DELETE CASCADE,
        master_cv_id INTEGER REFERENCES master_cvs (id) ON DELETE SET NULL,
        language TEXT NOT NULL CHECK (language IN ('hu', 'en')),
        section_set TEXT NOT NULL,
        status TEXT NOT NULL
            CHECK (status IN ('draft', 'rendering', 'approved', 'sent')),
        cv TEXT NOT NULL,                     -- TailoredCV JSON
        confirmed TEXT NOT NULL DEFAULT '[]', -- 🟡 paths the author confirmed
        problems TEXT NOT NULL DEFAULT '[]',  -- rule failures the worker found (strings keys + detail)
        pdf BLOB,                             -- rendered from cv; NULL after an edit or once sent
        pages INTEGER,
        created_at TEXT NOT NULL, approved_at TEXT, sent_at TEXT
    );
    ```
  - `ALTER TABLE profiles ADD COLUMN cv_after_like INTEGER NOT NULL DEFAULT 1`.
- Produces in `db/requests.py`: `Kind` gains `"cv_tailor"`, `"cv_render"`;
  `AI_KINDS = frozenset({"cv_import", "cv_translate", "cv_tailor"})`; `AiRequest` gains
  `decision_id`, `tailored_id`; `queue_request(..., decision_id: int | None = None,
  tailored_id: int | None = None)`; `open_request_for(conn, profile_id, decision_id) ->
  AiRequest | None`; `latest_for_decisions(conn, profile_id) -> dict[int, AiRequest]`
  (the newest `cv_tailor` per decision, for the Saved page).
- Produces in `cv/tailored.py`: the models only (`TailorAnswer`, `TailoredCV` and their
  parts, `TAILOR_SCHEMA`, `EDITABLE`), as listed under Task 3; `build_tailored()` comes
  in Task 3. `tests/factories.py` gets `sample_tailored()`.
- Produces in `cv/paths.py`: Task 3's generic paths and `shifted_path()` (moved from
  `db/cv.py`, which now imports it).
- Produces in `db/tailored.py`:
  - `@dataclass(frozen=True) class StoredTailored: id, profile_id, decision_id, master_cv_id, language, section_set, status, cv: TailoredCV, confirmed: list[str], problems: list[str], pages: int | None, has_pdf: bool, created_at, approved_at, sent_at`
  - `save_tailored(conn, profile_id, decision_id, *, master_cv_id, language, section_set, cv, problems, pdf, pages, at) -> int` — replaces that decision's row (a retry or a new "Make CV").
  - `get_tailored(conn, profile_id, tailored_id) -> StoredTailored | None`; `tailored_for_decision(conn, profile_id, decision_id)`; `account_tailored(conn, profile_id) -> dict[int, StoredTailored]` keyed by decision.
  - `tailored_pdf(conn, profile_id, tailored_id) -> bytes | None` — only when `approved`.
  - `edit_tailored(conn, profile_id, tailored_id, path, value) -> StoredTailored | None` and
    `remove_tailored_item(...)` — only on `draft`; set `pdf = NULL, pages = NULL`; the path
    (and, on remove, every path under it) leaves `confirmed`, later indexes shift
    (`shifted_path()`); a fact path raises `BadPath("cv.error.fact_field")`.
  - `confirm(conn, profile_id, tailored_id, path) -> StoredTailored | None`.
  - `set_status(conn, tailored_id, status, *, at, problems=None, pdf=None, pages=None)` (worker).
  - `send(conn, profile_id, decision_id, *, at) -> None` — on "applied": an `approved` row
    → `sent`, `sent_at`, `pdf = NULL`; any other row is deleted; `secure_delete` on.
  - `expire(conn, *, now, keep_days=30, live_days=LIVE_DAYS) -> int` — deletes rows not
    `sent` made ≥ `keep_days` ago, or whose posting is closed or `last_seen` older than
    `live_days`; returns how many.
- Produces in `cv/style.py` (tomllib, web-safe):
  - `@dataclass(frozen=True) class SectionSet: name: str; families: tuple[str, ...]; sections: tuple[str, ...]; max_pages: int`
  - `@dataclass(frozen=True) class Style: section_sets: tuple[SectionSet, ...]; banned_phrases: tuple[str, ...]; lead_words: tuple[str, ...]`
  - `load_style(path: Path) -> Style` — built-in defaults; a file adds banned phrases and
    lead words and adds or replaces section sets by name; a missing file = the defaults;
    a bad file raises `ValueError` naming the key.
  - `section_set_for(style, role_family: str | None) -> SectionSet` — the first set whose
    `families` has it, else `default`.
  - Built-in defaults: `default` (`summary, experience, projects, skills, education,
    languages, qualifications`, 2 pages); `academic` (no families until the author adds
    some; `summary, education, experience, projects, qualifications, languages, skills`,
    3 pages). Banned: "I am writing to express my interest", "team player", "hardworking",
    "results-driven", "go-getter", "think outside the box", "csapatjátékos",
    "szorgalmas", "precíz és megbízható". Lead words (stems, matched case-folded):
    "led", "lead", "managed", "manage", "owned", "headed", "directed", "supervised",
    "responsible for", "vezet", "irányít", "felel", "menedzsel".
- Produces in `config.py`: `TAILOR_MODEL`, `Settings.tailor_model`, `Settings.cv_style_path = Path("cv-style.toml")` (env `JOB_FINDER_CV_STYLE`).

- [ ] **Step 1: Write the failing tests:**
  - `tests/test_db.py`: latest version 10; `test_migration_10_keeps_requests` (a 9b
    `cv_import` row with its PDF survives the rebuild, same id and bytes).
  - `tests/test_requests.py`: `test_undo_like_deletes_its_request` (a `cv_tailor` row with
    `decision_id`; delete the decision → the row is gone); `test_latest_for_decisions`.
  - `tests/test_tailored_store.py`: `test_save_replaces_decision_row`;
    `test_other_account_gets_none` (get, edit, remove, confirm, pdf); `test_edit_clears_pdf_and_confirm`;
    `test_fact_path_refused` (`experience[0].employer` → `BadPath`); `test_remove_shifts_confirmed`;
    `test_pdf_only_when_approved`; `test_send_keeps_text_drops_pdf`; `test_send_deletes_draft`;
    `test_expire_closed_unseen_and_old` (four rows: closed posting, `last_seen` 8 days ago,
    made 31 days ago, a fresh live one; plus a `sent` 40-day-old one → 3 deleted);
    `test_undo_like_deletes_tailored`.
  - `tests/test_cv_style.py`: `test_defaults_without_file`; `test_file_extends_banned_and_adds_set`;
    `test_bad_file_names_key` (`max_pages = "two"`); `test_section_set_for_family`.
- [ ] **Step 2: Run** `uv run pytest tests/test_db.py tests/test_requests.py tests/test_tailored_store.py tests/test_cv_style.py -v` — FAIL.
- [ ] **Step 3: Implement** the migration, `db/requests.py` changes, the `cv/tailored.py`
  models, the `paths.py` change, `db/tailored.py`, `cv/style.py`, `cv-style.example.toml`
  (the defaults, commented), `config.py`; `cv-style.toml` into `.gitignore`.
- [ ] **Step 4: Run** `uv run pytest -v` — PASS.
- [ ] **Step 5: Five checks, commit** — `git commit -m "feat(db): tailored CV table, new request kinds, CV style config"`

### Task 2: Is the ad enough, and which language

**Files:**
- Create: `src/job_finder/cv/ad.py`
- Modify: `tests/factories.py` (`sample_ad(lang: Literal["hu", "en"]) -> str`, ≥ 600 characters, made up)
- Test: `tests/test_cv_ad.py`

**Interfaces:**
- Consumes: `extract.facts.Facts`.
- Produces in `cv/ad.py` (web-safe, no AI):
  - `ASKS_ENGLISH: tuple[str, ...]` — case-folded phrases: "angol nyelvű önéletrajz",
    "angol nyelvű cv", "önéletrajzát angolul", "önéletrajz angolul", "cv in english",
    "english cv", "resume in english", "english-language cv".
  - `ASKS_HUNGARIAN: tuple[str, ...]` — "magyar nyelvű önéletrajz", "önéletrajzát
    magyarul", "cv in hungarian", "hungarian cv".
  - `looks_hungarian(text: str) -> bool` — true when at least 2 % of the letters are
    Hungarian-only (`őűáéíóöúü`) or at least 3 of the words "és", "a", "az", "hogy",
    "vagy", "nem", "egy", "valamint", "munka", "feladatok" appear as whole words.
  - `cv_language(ad_text: str) -> Literal["hu", "en"]` — **your function** (below).
  - `ad_problem(ad_text: str | None, facts: Facts | None) -> str | None` — the
    `cv.error.ad_*` key from Global Constraints, checked in that order, or `None`.

**Your function: `cv_language()`** in `cv/ad.py`. I prepare the signature, the docstring,
the two phrase lists, `looks_hungarian()` and the tests; you write the body (about 6
lines). Building blocks:
- `text.casefold()` makes the text lower case for comparing: `"CV in English".casefold()`
  → `"cv in english"`. The phrase lists are already lower case.
- `phrase in text` is `True` when the phrase appears anywhere in the text:
  `"english cv" in "please send your english cv"` → `True`.
- `any(...)` is `True` when at least one item is true:
  `any(p in text for p in ASKS_ENGLISH)` checks every English phrase in one line.
- `looks_hungarian(text)` answers `True` or `False` for the ad's own language.
- The answer is the string `"hu"` or `"en"`; `return "en"` ends the function there.

Decide the order: an ad can mention both ("magyar nyelvű és angol nyelvű önéletrajz").
The tests say: if the ad asks for English, the answer is English, even when it also
mentions Hungarian; a request beats the ad's own language.

- [ ] **Step 1: Write the failing tests** in `tests/test_cv_ad.py`:
  - `cv_language`: `test_hungarian_ad_is_hu` (`sample_ad("hu")`), `test_english_ad_is_en`,
    `test_hungarian_ad_asking_english_cv` (`sample_ad("hu") + " Angol nyelvű önéletrajzát várjuk."` → `"en"`),
    `test_english_ad_asking_hungarian_cv` → `"hu"`, `test_both_asked_english_wins`,
    `test_case_does_not_matter` (`"ENGLISH CV"`).
  - `looks_hungarian`: `test_accents_count`, `test_plain_hungarian_words` (an unaccented
    Hungarian sentence with "és", "a", "hogy"), `test_english_is_not`.
  - `ad_problem`: `test_short_ad` (599 non-space characters → `cv.error.ad_short`),
    `test_no_facts` → `ad_unread`, `test_no_tasks` / `test_no_requirements` → `ad_vague`,
    `test_education_unknown_is_no_requirement`, `test_good_ad_is_none`.
- [ ] **Step 2: Run** `uv run pytest tests/test_cv_ad.py -v` — FAIL.
- [ ] **Step 3: Implement** `ad.py` with `cv_language` as a stub
  (`raise NotImplementedError  # your function`).
- [ ] **Step 4: Hand `cv_language()` to the author**; wait for the body. Run
  `uv run pytest tests/test_cv_ad.py -v` — PASS.
- [ ] **Step 5: Five checks, commit** — `git commit -m "feat(cv): ad text check and CV language"`

### Task 3: The tailored CV model and its code checks

**Files:**
- Create: `src/job_finder/cv/tailor_checks.py`
- Modify: `src/job_finder/cv/tailored.py` (`build_tailored()`; the models are Task 1's),
  `tests/factories.py` (`sample_tailor_answer()`)
- Test: `tests/test_tailor_checks.py`, `tests/test_cv_store.py` (still passes)

**Interfaces:**
- Consumes: 9b's `MasterCV`, `Job`, `School`, `Language`, `Qualification`, `SkillLevel`,
  `_Record`, `_without_nulls`; Task 1's `Style`, `SectionSet`; Task 2's `looks_hungarian`.
- Produces in `cv/paths.py`: `get_at`, `set_at`, `remove_at`, `valid_paths` typed over a
  `TypeVar M bound to BaseModel` (same behaviour); `shifted_path(path: str, removed: str) -> str | None`.
- Produces in `cv/tailored.py` (pydantic, strict like `cv/model.py`):
  - What the AI answers (`TAILOR_SCHEMA = _without_nulls(TailorAnswer.model_json_schema())`):
    - `JobPick(source: int, bullets: list[str])` — `source` = index in the master's `experience`.
    - `ProjectPick(source: int, description: str)`
    - `SkillPick(name: str, sources: list[int])` — the master skills it stands for.
    - `Stretch(path: str, before: str)` — wording that raises a level, declared by the AI.
    - `TailorAnswer(summary: str, experience: list[JobPick], projects: list[ProjectPick], skills: list[SkillPick], education: list[int], languages: list[int], qualifications: list[int], stretches: list[Stretch])`
  - What is stored and rendered:
    - `TailoredJob(source, title, employer, place, start, end, current, bullets)` — all
      but `bullets` copied from the master job.
    - `TailoredProject(source, name, tools, start, end, description)`
    - `TailoredSkill(name, level: SkillLevel | None, sources: list[int])` — `level` = the
      highest level among its sources (code, never the AI).
    - `TailoredCV(summary: str, experience: list[TailoredJob], projects: list[TailoredProject], skills: list[TailoredSkill], education: list[School], languages: list[Language], qualifications: list[Qualification], stretches: list[Stretch])`
  - `build_tailored(answer: TailorAnswer, master: MasterCV) -> tuple[TailoredCV, list[str]]`
    — copies the facts; experience, projects and education sorted newest first by code
    (`current` first, then `end`, then `start`, as strings); an index that doesn't exist
    or appears twice is dropped and reported (`"experience: no item 7"`); returns the CV
    and these problems.
  - `EDITABLE = re.compile(r"summary|experience\[\d+\]\.bullets|projects\[\d+\]\.description|skills\[\d+\]\.name")` (full match).
- Produces in `cv/tailor_checks.py` (web-safe):
  - `@dataclass(frozen=True) class Mark: path: str; zone: Literal["red", "yellow"]; reason: str; detail: str` (`reason` a strings key).
  - `vocabulary(master: MasterCV) -> set[str]` — every word of every text field,
    case-folded, plus every number found in it (digits only, `"40%"` → `"40"`).
  - `new_claims(text: str, known: set[str]) -> list[str]` — the numbers, and the
    **name-like words**, of `text` that are not in `known`, in order, without repeats.
    A word is name-like when it has a digit, or an upper-case letter after its first
    letter (`PowerShell`, `SIEM`), or starts upper-case and is not the first word of a
    sentence (after `. ! ? :`, a line start or a bullet). Words split on spaces and
    `,;()/`; `+#.-` stay inside a word (`C#`, `Node.js`); trailing `.,:` go.
  - `tailor_marks(cv: TailoredCV, master: MasterCV, style: Style) -> list[Mark]`:
    - 🔴 `cv.mark.new_claim` on `summary`, each `experience[i].bullets`,
      `projects[i].description` and `skills[i].name` for every `new_claims()` hit
      (`detail` = the words, joined by ", ");
    - 🔴 `cv.mark.no_source` on a skill whose `sources` is empty;
    - 🟡 `cv.mark.broader_name` on a skill whose name (case-folded) isn't any of its
      sources' names (`detail` = those names);
    - 🟡 `cv.mark.raised_level` on `experience[i].bullets` when a bullet holds a lead
      word that the master job's tasks and achievements don't (`detail` = the word);
    - 🟡 `cv.mark.stretch` for each declared `Stretch` whose path is valid (`detail` = `before`).
  - `rule_problems(cv: TailoredCV, *, language: Literal["hu", "en"], style: Style, contact: Contact) -> list[str]`
    — banned phrases (case-folded, `"cv.problem.banned: team player"`); each free text of
    ≥ 6 words in the other language (`looks_hungarian` disagrees with `language`) →
    `"cv.problem.language: experience[1].bullets"`; any contact string (`contact_in_body`'s
    rule) → `"cv.problem.contact"`; an empty `summary` → `"cv.problem.no_summary"`.
  - `blocking(marks, confirmed, problems) -> bool` — any 🔴, any 🟡 whose path isn't in
    `confirmed`, or any problem.

- [ ] **Step 1: Write the failing tests** in `tests/test_tailor_checks.py` (`sample_cv()` as
  the master; it has Linux, Splunk basics, an employer "Példa Kft.", a "20 servers" achievement):
  - `test_build_copies_facts` (the AI's answer has no titles or dates; the result has the master's);
    `test_build_sorts_newest_first`; `test_build_drops_bad_and_double_index`;
    `test_skill_level_from_master` (two sources, `basic` and `intermediate` → `intermediate`).
  - `new_claims`: `test_known_words_pass` ("Managed Linux servers at Példa Kft."),
    `test_new_tool_found` ("Built dashboards in Grafana" → `["Grafana"]`),
    `test_new_number_found` ("Cut costs by 40%" → `["40"]`), `test_known_number_passes`
    ("20 servers"), `test_sentence_start_ignored` ("Improved logging. Wrote scripts."),
    `test_camel_and_acronym` (`PowerShell`, `SIEM`), `test_symbols_kept` (`C#`, `Node.js`).
  - `tailor_marks`: `test_inline_edit_new_employer_is_red`, `test_skill_without_source_red`,
    `test_broader_name_yellow` ("SIEM tools" from "Splunk basics"), `test_raised_level_yellow`
    ("Led the migration" where the master says "helped with the migration"),
    `test_declared_stretch_yellow`, `test_clean_cv_no_marks`.
  - `rule_problems`: `test_banned_phrase`, `test_wrong_language_text`, `test_contact_found`,
    `test_short_text_language_not_checked`.
  - `blocking`: `test_unconfirmed_yellow_blocks`, `test_confirmed_yellow_ok`.
- [ ] **Step 2: Run** `uv run pytest tests/test_tailor_checks.py -v` — FAIL.
- [ ] **Step 3: Implement** `build_tailored()` and `tailor_checks.py`.
- [ ] **Step 4: Run** `uv run pytest -v` — PASS (9b's tests unchanged).
- [ ] **Step 5: Five checks, commit** — `git commit -m "feat(cv): tailored CV model and its code checks"`

### Task 4: The tailor call

**Files:**
- Modify: `src/job_finder/cv/ai.py`
- Test: `tests/test_tailor_ai.py`

**Interfaces:**
- Consumes: Task 3 (`TailorAnswer`, `TAILOR_SCHEMA`), Task 1 (`SectionSet`).
- Produces in `cv/ai.py`:
  - `CV_TAILOR_VERSION = "cv-tailor-v1"`.
  - `_ask(client, model, system, message, schema) -> tuple[str, Usage]` — `CvReader._ask`
    moved to a module function (same errors), used by both classes.
  - `class Tailor: __init__(client, *, model: str = TAILOR_MODEL)`;
    `tailor_cv(master: MasterCV, ad_text: str, *, language: Literal["hu", "en"], sections: SectionSet, problems: Sequence[str] = ()) -> tuple[TailorAnswer, Usage]`
    — one call (the worker owns the retry); `problems` non-empty → appended to the user
    message as "Your last version broke these rules; fix them:" + one line each.
    Parse errors and `refusal`/`max_tokens` → `CvInvalid`, as `CvReader`.
- The user message: `Master CV (indexes are positions in each list):` + the master JSON,
  then `Job ad:` + the ad text, then `Write the CV in <Hungarian|English>. Sections, in this order: …`.
- Prompt content the system prompt must carry (wording is the implementer's):
  - Goal: get this person hired for this job. Sell as hard as is honest: the best matches
    first, the strongest true wording; formal and professional, like good CVs in this
    field; no casual words, jokes or emoji.
  - You choose and write; you don't state facts. Pick master items by index; leave out
    what doesn't help this job; order bullets by relevance. Titles, employers, dates,
    places and levels are filled in by code.
  - 🟢 allowed: reorder, choose what to stress, leave out, stronger verbs, the ad's own
    words for skills the person really has, a summary written for this job.
  - 🟡 when you raise a level ("helped with" → "managed") or give a skill a broader name
    ("Splunk basics" → "SIEM tools"), list it in `stretches` (path + the master's
    wording); the person must confirm each.
  - 🔴 never: a skill, tool, employer, job title, date, degree, certificate or number
    that the master CV doesn't have; never a higher skill level; never contact details;
    never the hiring company's name.
  - The test for every line: could the person defend it in an interview?
  - Avoid stock phrases (the banned list of the style is given in the message).
  - Summary: 2–4 sentences. Bullets: 2–5 per job, each one line where possible.

- [ ] **Step 1: Write the failing tests** in `tests/test_tailor_ai.py` (the fake client of
  `tests/test_cv_ai.py`): `test_tailor_parses_answer`; `test_sends_schema_model_and_fallbacks`
  (`model="claude-sonnet-5-5"`, `TAILOR_SCHEMA`); `test_problems_go_into_message`;
  `test_never_sees_contact` (none of the three contact strings in the recorded request);
  `test_refusal_is_invalid`; `test_read_cv_still_works` (the `_ask` move).
- [ ] **Step 2: Run** `uv run pytest tests/test_tailor_ai.py tests/test_cv_ai.py -v` — FAIL.
- [ ] **Step 3: Implement** `Tailor` and the `_ask` move.
- [ ] **Step 4: Run** `uv run pytest -v` — PASS.
- [ ] **Step 5: Five checks, commit** — `git commit -m "feat(cv): the tailor call"`

### Task 5: The PDF

**Files:**
- Create: `src/job_finder/cv/render.py`, `src/job_finder/cv/template.typ`
- Modify: `pyproject.toml`, `uv.lock` (`uv add typst`; package data includes `*.typ`)
- Test: `tests/test_cv_render.py`

**Interfaces:**
- Consumes: Task 3's `TailoredCV`, 9b's `Contact`, Task 1's `SectionSet`.
- Produces in `cv/render.py` (worker only):
  - `HEADINGS: dict[str, dict[str, str]]` — `hu`: Összefoglaló, Szakmai tapasztalat,
    Projektek, Készségek, Tanulmányok, Nyelvek, Képesítések; `en`: Summary, Experience,
    Projects, Skills, Education, Languages, Qualifications.
  - `render_pdf(cv: TailoredCV, contact: Contact, *, language, sections: SectionSet) -> tuple[bytes, int]`
    — `typst.compile({"main.typ": template, "cv.json": data})` (the template reads
    `json("cv.json")`; data = the CV, the contact, the headings, the section order, dates
    as `YYYY.MM` for `hu` and `MM/YYYY` for `en`, "jelenleg" / "present" for `current`);
    a fixed `timestamp` so the same CV gives the same bytes; the page count from `pypdf`.
- The template (one file, designed once, the spec's "Look"): A4, single column, the name
  as the title, one contact line (email · phone · place · links) inserted from `contact`,
  then the sections in the set's order, standard headings, no tables, icons, columns or
  text boxes; one of Typst's built-in fonts (no font files, no packages: the worker has no
  network for `@preview`). Empty sections are left out.

- [ ] **Step 1: `uv add typst`**, check `typst.compile` takes the dict form and `timestamp`
  in the locked version (the README of 0.15 does); add `*.typ` to the package data if the
  build backend doesn't include it.
- [ ] **Step 2: Write the failing tests** in `tests/test_cv_render.py`:
  `test_text_based_and_readable` (`pypdf` extracts the name, a heading and a bullet);
  `test_hungarian_letters_survive` (a bullet "Őrző-védő ügyintézés, űrlapok" comes back
  exactly); `test_section_order_follows_set`; `test_empty_section_left_out`;
  `test_contact_from_contact_only`; `test_page_count` (a CV with 40 long bullets → > 2
  pages); `test_same_input_same_bytes`.
- [ ] **Step 3: Run** `uv run pytest tests/test_cv_render.py -v` — FAIL.
- [ ] **Step 4: Implement** `render.py` and `template.typ`. Render `sample_tailored()` to a
  file in the scratchpad and look at it (the one design pass).
- [ ] **Step 5: Run** `uv run pytest -v` — PASS.
- [ ] **Step 6: Five checks, commit** (with `uv.lock`) — `git commit -m "feat(cv): render the tailored CV with Typst"`

### Task 6: The worker writes and renders

**Files:**
- Modify: `src/job_finder/worker.py`, `src/job_finder/cli.py` (the worker gets a `Tailor`
  next to the `CvReader`)
- Test: `tests/test_worker.py`

**Interfaces:**
- Consumes: Tasks 1–5.
- Produces:
  - The cap check applies only to `request.kind in AI_KINDS`.
  - `cv_tailor` (`_tailor(conn, tailor, request, settings, now)`):
    1. the decision (must be the account's `like`) and its posting's ad
       (`postings_with_ad`, `latest_facts`); `ad_problem()` → `failed` with its key;
    2. `language = cv_language(ad_text)`; `approved_cv(conn, profile_id, language)` → none:
       `cv.error.no_master_<language>`; `contact_in_body` → `cv.error.contact_in_body`;
    3. `sections = section_set_for(style, facts.role_family)`;
    4. up to two tries: `tailor_cv(..., problems=last)` → `build_tailored` →
       `rule_problems` + the 🔴 marks as problems (`"cv.problem.new_claim: experience[0].bullets: Grafana"`)
       → `render_pdf` → pages > `max_pages` adds `"cv.problem.too_long: 3 pages"`;
       no problems → stop. Each call logged (`purpose="cv_tailor"`, `CV_TAILOR_VERSION`).
    5. `save_tailored(status="draft", problems=<the last try's>, pdf, pages)`; the
       request `done` with nothing in `result_cv_id`. The draft is stored even with
       problems: the check screen shows them and approve stays off.
    6. The decision gone at save (`sqlite3.IntegrityError` on the foreign key, or
       `get` finds no decision) → log "request #n cancelled (like undone)", store
       nothing, no `finish_request` (its row went with the decision).
  - `cv_render` (`_render`): the `tailored_id` row must be `rendering`; `render_pdf` →
    pages ≤ `max_pages`: `approved`, `approved_at`, `pdf`, `pages`; else back to `draft`
    with `problems = ["cv.problem.too_long: N pages"]`, no pdf kept. Its request `done`.
  - `run_worker`: `expire()` at start and then at most once an hour when idle; logs the
    count; `checkpoint_wal` after it deleted anything.
  - `run_worker(..., reader: Reader, tailor: TailorLike, style: Style)` (`TailorLike`
    a Protocol like `Reader`); the CLI builds both with one `anthropic.Anthropic` client
    and `load_style(settings.cv_style_path)`.

- [ ] **Step 1: Write the failing tests** in `tests/test_worker.py` (a fake `Tailor`
  answering `sample_tailor_answer()`, counting calls; a posting with `sample_ad("hu")`,
  facts and a `like`; an approved `hu` master CV):
  - `test_tailor_makes_draft_with_pdf`: `done`, a `draft` row with a PDF, `pages` 1, no problems, one `ai_calls` row `cv_tailor`.
  - `test_short_ad_fails_without_ai` (Review Focus 2): `cv.error.ad_short`, tailor not called.
  - `test_no_master_in_language` (Review Focus 3): an English ad, only `hu` approved → `cv.error.no_master_en`.
  - `test_new_claim_retried_once`: the first answer adds "Grafana", the second doesn't → two calls, a clean draft; the second call's `problems` name Grafana.
  - `test_still_bad_after_retry_stored_with_problems`: both answers say "team player" → a draft with `cv.problem.banned: team player`.
  - `test_like_undone_while_writing` (Review Focus 1): the fake tailor deletes the decision inside its call → no `tailored_cvs` row, no exception, the next request is still processed.
  - `test_render_approves`; `test_render_too_long_back_to_draft` (Review Focus 5: a row
    edited to 40 long bullets, `rendering` → `draft`, `cv.problem.too_long`).
  - `test_cap_skips_render`: over the cap, a `cv_render` still runs, a `cv_tailor` is `refused`.
  - `test_expire_runs_at_start`.
- [ ] **Step 2: Run** `uv run pytest tests/test_worker.py -v` — FAIL.
- [ ] **Step 3: Implement** the two kinds, the expiry, the CLI wiring.
- [ ] **Step 4: Run** `uv run pytest -v` — PASS.
- [ ] **Step 5: Five checks, commit** — `git commit -m "feat(worker): write and render tailored CVs"`

### Task 7: The web app: the trigger, Saved and the setting

**Files:**
- Modify: `src/job_finder/web/app.py`, `web/templates/saved.html`, `web/static/saved.js`,
  `web/templates/me.html`, `web/strings/en.toml`, `web/static/app.css`
- Create: `src/job_finder/web/tailored.py` (models and view helpers)
- Test: `tests/test_tailored_web.py`, `tests/test_web.py` (`COSTLY`)

**Interfaces:**
- Consumes: Task 1 (`queue_request`, `open_request_for`, `latest_for_decisions`,
  `account_tailored`, `send`), 9b's `approved_cv`.
- Produces:
  - `decide()`: a `like`, with the account's `cv_after_like` on and at least one approved
    master CV, queues `cv_tailor` with its `decision_id` in the same transaction.
  - `POST /api/decisions/{decision_id}/cv` `{}` → `TailoredStateOut`: queues `cv_tailor`
    ("Make CV", and "Try again" after a failure); 404 not the account's like, 409
    `cv.error.busy` while one is open for that decision, 409 `cv.error.already_sent` once applied.
  - `applied()`: after `mark_applied`, `send(conn, profile_id, decision_id, at=…)`, then
    `empty_wal()`.
  - `POST /api/settings` `{cv_after_like: bool}` → `{cv_after_like}`; a `set_cv_after_like(conn, profile_id, on)` in `db/accounts.py`.
  - `TailoredStateOut(decision_id, stage: Literal["none", "queued", "working", "failed", "refused", "draft", "rendering", "approved", "sent"], error: str | None, tailored_id: int | None)`
    and `tailored_stage(request: AiRequest | None, stored: StoredTailored | None) -> TailoredStateOut`
    (the stored row wins over an older finished request; an open request wins over both).
  - Saved: each like gets a line under its title: "Make CV" button (`none`), "Writing
    your CV…" (`queued`/`working`, polled every 5 s while any row is open), the error text
    and "Try again" (`failed`/`refused`; `refused` with the cap and the month's spend),
    "CV to check" → `/cv/tailored/{id}` (`draft`), "CV ready" + "Open PDF" (`approved`),
    nothing new for `sent`.
  - Me: a switch "Make a CV after a like" (`aria-pressed`, posts the setting).

- [ ] **Step 1: Write the failing tests** in `tests/test_tailored_web.py` (two accounts as
  in `tests/test_cv_web.py`): `test_like_queues_tailor`; `test_like_with_setting_off_queues_nothing`;
  `test_like_without_master_queues_nothing`; `test_pass_queues_nothing`;
  `test_undo_removes_request`; `test_make_cv_queues_and_busy_409`; `test_make_cv_other_account_404`;
  `test_applied_sends_and_drops_pdf`; `test_setting_toggle`; `test_saved_shows_stages`
  (one row per stage in the rendered page); `test_stage_rules` (unit tests of `tailored_stage`).
  In `tests/test_web.py`, `COSTLY` += `job_finder.cv.render`, `typst`.
- [ ] **Step 2: Run** `uv run pytest tests/test_tailored_web.py tests/test_web.py -v` — FAIL.
- [ ] **Step 3: Implement** the routes, `web/tailored.py`, the Saved and Me changes.
- [ ] **Step 4: Run** `uv run pytest -v` and the `node --check` loop — PASS.
- [ ] **Step 5: Five checks, commit** — `git commit -m "feat(web): make a CV on a like, its state on Saved"`

### Task 8: The web app: the check screen

**Files:**
- Modify: `src/job_finder/web/app.py`, `src/job_finder/web/tailored.py`, `web/static/cv.js`,
  `web/strings/en.toml`, `web/static/app.css`
- Create: `web/templates/tailored.html`, `web/static/tailored.js`
- Test: `tests/test_tailored_web.py`, `tests/test_cv_web.py`

**Interfaces:**
- Consumes: Task 1 (`db/tailored.py`, `load_style` via `settings.cv_style_path`, read once
  at `create_app`), Task 3 (`tailor_marks`, `rule_problems`, `blocking`, `EDITABLE`),
  9b's `approved_cv`/`get_cv` for the master and contact.
- Produces:
  - `GET /cv/tailored/{tailored_id}` — the page: the job's title and company with "Open
    ad"; the problems (banner); each section in the set's order; editable fields
    (`EDITABLE`) as inputs/textareas (bullets one per line), facts as plain text; every
    mark on its field: 🔴 red with its words, 🟡 yellow with "was: …" and a "Confirm"
    button; "Remove" on list items (with a confirm); "Approve" enabled only when
    `blocking()` is false; on `approved`: "Open PDF", no edits. Another account's id or a
    deleted row → 404 page "This CV is gone (the like was undone or the ad closed)".
  - `GET /api/tailored/{id}` → `TailoredOut(id, decision_id, status, language, section_set, cv: TailoredCV, marks: list[MarkOut], problems: list[str], confirmed: list[str], can_approve: bool, pages)`.
    Marks are computed on every read against the **current** approved master in that
    language (`approved_cv`); none any more → a problem `cv.problem.master_gone` (blocking).
  - `POST /api/tailored/{id}/field` `{path, value}` → `TailoredOut`; a fact path or a bad
    value → 422 with the readable text (not the raw pydantic message); not a draft → 409.
  - `POST /api/tailored/{id}/remove` `{path}`, `POST /api/tailored/{id}/confirm` `{path}`
    (only a path with a 🟡 mark; else 422) → `TailoredOut`.
  - `POST /api/tailored/{id}/approve` `{}` → `TailoredOut`: `blocking()` → 409
    `cv.error.not_ready`; a PDF already there (no edit since the worker's render, pages ≤
    max) → `approved` at once; else `rendering` + a queued `cv_render`, the page polls
    every 3 s.
  - `GET /cv/tailored/{id}/pdf` — `approved` only (else 404), `application/pdf`,
    `Content-Disposition: inline; filename="CV - <company> - <title>.pdf"` (ASCII-folded),
    `Cache-Control: no-store`.
  - **9b minors fixed here** (the same widgets): clearing a required field on `/cv` shows
    the readable text, not the raw 422; "Remove" on `/cv` asks first.

- [ ] **Step 1: Write the failing tests** in `tests/test_tailored_web.py`:
  `test_page_renders_marks` (a draft with a 🔴 and a 🟡 → both shown, Approve disabled);
  `test_edit_new_number_is_red` (Review Focus 4: set a bullet to "Cut costs by 40%" → a
  `new_claim` mark with "40", `can_approve` false); `test_edit_fact_path_422`;
  `test_confirm_yellow_then_approve` (no PDF after the edit → `rendering` and one `cv_render` queued);
  `test_approve_with_fresh_pdf_is_immediate`; `test_approve_blocked_409`;
  `test_pdf_only_when_approved`; `test_other_account_404` (page, api, field, remove,
  confirm, approve, pdf); `test_master_gone_blocks`; `test_approved_is_read_only` (field → 409).
  In `tests/test_cv_web.py`: `test_clear_required_field_readable_error`.
- [ ] **Step 2: Run** `uv run pytest tests/test_tailored_web.py tests/test_cv_web.py -v` — FAIL.
- [ ] **Step 3: Implement** the routes, `tailored.html`, `tailored.js`, the `cv.js` fixes.
- [ ] **Step 4: Run** `uv run pytest -v` and the `node --check` loop — PASS.
- [ ] **Step 5: Try it on the dev PC:** `uv run job-finder web` and `uv run job-finder worker`
  in two terminals, a made-up master CV approved, like a job with a full ad, check,
  edit a bullet to add a made-up tool (red), confirm a 🟡, approve, open the PDF. Note the
  cost (`job-finder usage`).
- [ ] **Step 6: Five checks, commit** — `git commit -m "feat(web): the tailored CV check screen"`

### Task 9: Docs and the deploy on the Asus

**Files:**
- Modify: `docs/architecture.md` (`cv/` new modules, `db/tailored.py`, the worker's new
  kinds, `web/tailored.py`), `docs/usage.md` (making and checking a CV, `cv-style.toml`),
  `CLAUDE.md` (the web app's import ban gains `cv.render`; "Where we are"),
  `docs/history.md`, `docs/roadmap.md` §8 (the cover letter moved to later), this plan's Log.

- [ ] **Step 1: Update the docs** as listed.
- [ ] **Step 2: Commit and push** — `git commit -m "docs: tailored CV (9c)"`.
- [ ] **Step 3: Deploy** (the author, on the Asus, one step at a time, following
  `docs/plan-deploy-asus.md`): backup → `git pull` → `uv sync --frozen` (brings `typst`) →
  `job-finder init` (migrates to 10) → restart `job-finder-worker` and `job-finder-web`.
- [ ] **Step 4: First real run:** like one real job with a full ad, check the CV on the
  phone, approve, open the PDF; `job-finder usage` shows the cost. Record the rollback
  target (`3a550a4` + the schema-9 backup) and the result in `docs/history.md`.

## Not in this plan

- **The cover letter** (the author, 2026-10-27: most employers don't ask for one). When it
  comes: the spec's letter rules (≤ ~250 words, names the ad's company and role, 2–3
  concrete matches, a clear close) as more code rules, a "Copy letter" on the phone.
- The phone app's screens, the notification and the Android documents provider: part 4.
  Until then the web's "Open PDF" opens the file **inline**; if the phone's browser saves
  it to Downloads anyway, delete it after applying (the anti-goal holds only from part 4).
- Section sets for medicine and research that need master CV sections 9b doesn't read
  (publications, conferences, clinical experience): until then `academic` only changes
  the order and the page limit.
- Banned phrases and section sets per account (one `cv-style.toml` for now).
- Automatic "applied" from the email: part 5 (manual "Mark applied" already cleans up here).
- The 9b deferred minors not fixed in Task 8 stay in the 9b plan's Log.

## Log

- **Task 2:** `cv_language()` was written by Claude at the author's request, not by the
  author (so it is not in `CLAUDE.md`'s list).
- **Task 8, the run on the dev PC** (2026-10-28, made-up CV, real API): two tailored CVs
  (one `en`, one `hu`), both without marks; a made-up "Tableau" and "5" in a bullet
  turned 🔴 at once; approve → PDF fine. Cost: the master import + translation $0.05
  (Opus, 2 calls), the two tailored CVs $0.06 (Sonnet, 4 calls), so about $0.03 a CV.
  The dev DB needed `job-finder init` (it was on schema 4) and its jobs marked seen today
  (the feed shows only the last 7 days). Without `tailscale serve` the browser sends no
  `Tailscale-User-Login`: a throwaway local proxy that adds it did the job.
  Found, not fixed:
  - a summary said "reliable, **documented** processes"; "documented" is not in the
    master CV and no check flags it (the checks see tools, numbers and names, not
    ordinary words). Reading the summary stays the author's job.
  - the `hu` CV lists "Magyar – native": the translation left the language level in
    English.
- **New look (after Task 8, the author's choice from three mockups):** Lato (SIL OFL,
  shipped in `cv/fonts/`: Typst's embedded fonts are serif only), one teal accent,
  headings in capitals, the first job's title under the name, an optional round photo
  left of the name (`render_pdf(photo=...)`; none until photos can be uploaded, so the
  header has none). Kerning is off and the headings have no letter spacing: both broke
  the PDF's text ("T eszt", "Ö S S Z E FO G L A LÓ"). The files go to a temporary
  folder, because typst's dict-of-files form takes only UTF-8. **Next, its own step:**
  uploading the photo on `/cv` (stored per account, shown on the check screen).
- **Final review** (fresh reviewer, `3a550a4..907f56e`): 0 Critical, 5 Important, all
  fixed: a red and a yellow mark on one field now both show (`b261445`, with stretches
  that follow a removed item or an edited field); undo and `swipes --clear` delete the
  tailored CV under `secure_delete` and empty the WAL; the worker refuses a job that
  `expire()` would delete (`cv.error.ad_gone`, no AI call), and a seen repost keeps a
  CV (`job_live()`, the duplicate group); a pick `build_tailored()` dropped no longer
  blocks approval. Deferred minors:
  - an edited skill name with a new tool is 🟡 `broader_name`, not 🔴 (chosen in
    `26a450a` to settle the plan's "SIEM tools" case; the plan's Task 3 says 🔴);
  - a double tap on "Make CV" can queue two paid calls (the checks are plain SELECTs;
    `BEGIN IMMEDIATE` or a partial unique index would fix it); a double Approve is
    harmless;
  - a failed retry or a Typst error after the AI call throws the paid answer away;
  - after the master CV is approved again, marks compare against the new master by
    the old indexes (`master_cv_id` is NULL then): show "make it again" instead;
  - `check()` can 500 if the like is undone between two reads;
  - the retry message to the AI carries raw keys (`cv.problem.new_claim: …`);
  - `POST /api/decisions/{id}/cv` replaces an `approved`/`rendering` CV (the UI hides
    the button);
  - the instant Approve uses the PDF drawn at draft time, with that moment's contact.
- **First real CV on the Asus** (2026-10-28): the summary spoke about the author
  ("…, aki helyszíni technikusként …") while the bullets were in the first person.
  `cv-tailor-v2` asks for one voice, the person's own (Hungarian: first person singular
  verbs; English: no pronoun).
