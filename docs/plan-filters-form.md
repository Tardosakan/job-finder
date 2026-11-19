# Filters as a form, set by each person — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** each person sets their filters on the phone as a five-section form (Where, Job
types, My level, Languages I speak, Hide titles with), filled in from their CV once it is
approved; the form is saved as that account's preferences.

**Architecture:** the form is stored per account as JSON on `profiles` with a state
(`empty` / `filled` / `confirmed`). Saving it regenerates the account's `preferences`
rows (`form_preferences()`), so the ranker, reason lines, fingerprints and Filters' hide
counts work unchanged. Skills and education are not stored: `account_preferences()` adds
them live from the approved CV at ranking time. The CV fill-in is a new worker request
(`filters_draft`); the web only queues it.

**Tech Stack:** Python 3.12, SQLite, FastAPI + pydantic, the Anthropic SDK (worker only);
Kotlin + Jetpack Compose in `job-finder-android`.

**Spec:** `docs/superpowers/specs/2026-11-12-filters-form-design.md`.

## Global Constraints

- The web app never imports `enrich`, `pipeline`, `extract.ai`, `cv.ai`, `cv.pdf`,
  `cv.render` or `worker`; the fill-in goes through an `ai_requests` row (tests enforce it).
- POSTs are JSON and not cross-site; every request is checked against its
  `Tailscale-User-Login` and sees only its account; GETs open the DB `query_only`.
- Schema change = migration `0013_filters_form.sql`; only the CLI migrates; `web` refuses
  the old schema.
- Field-neutral: job types, places, title words and languages are the person's own words;
  the level words (junior, medior, senior, lead) are the only built-in words.
- The web Filters page stays read-only.
- `cv_level()` is **the author's function**: Claude writes signature, docstring and tests.
- All five checks clean before every commit.

## Review Focus

1. **A place the town table doesn't know** ("Debrecenn") → 422 with a clear text, nothing
   saved. Test in Task 1.
2. **The installed app's job-types POST on an account with a form** keeps the rest of
   the form and updates its job types. Test in Task 5.
3. **A CV approved again** (the other language, a re-import) after filters are set → no
   new draft. Test in Task 4.
4. **A form but no approved CV** (filled in by hand) → no skill and no education rule, no
   crash. Test in Task 3.
5. **Level changed from Entry to Medior with a years limit set** → the years rule goes
   (a hidden job comes back). Test in Task 2.

## Claude's calls (beyond the spec's)

- **Level table** (the spec left "fits the level" to the builder). Points as today:
  | Level | Moves up |
  |---|---|
  | entry | `entry_level_ok == true` +6; `junior` in the title +2 |
  | junior | `junior` in the title +6; `entry_level_ok == true` +2 |
  | medior | `medior`, `mid-level`, `mid level` in the title +6 |
  | senior | `senior`, `szenior`, `lead` in the title +6 |
- **Fixed points** (today's weights): job type +3, other job type −8, another language
  mentioned −1, salary shown +1, old ad −3 per step at 30 / 90 / 365 days, skills +1 per
  skill found, education above the CV's −2.
- **Starting title words** for the fill-in, Entry or Junior only: senior, szenior, lead,
  vezető, manager (the author's current list). Medior or Senior: none.
- **Places** are one list of chips; the server sorts each into a town (`geo.find_town`)
  or a county (`geo.counties()`).
- **Languages** are English lowercase names, as Haiku's facts use; Hungarian names are
  accepted and turned into them ("angol" → "english"). An unknown name → 422.
- **States:** `empty` → (CV fill-in) `filled` → ("Looks right") `confirmed`; a save by hand
  on `empty` makes it `confirmed`; a save on `filled` stays `filled`. Only `confirmed`
  accounts count for the card check. The migration marks every account that already has
  preferences `confirmed`.
- **`prefs import`, `prefs enable` and `prefs disable`** are refused for an account that
  has a form (the next save would undo them); `prefs import` on one without a form marks
  it `confirmed`.
- **The author's account is converted** by `job-finder filters convert` (dry run first,
  then `--write`), which also prints every rule it drops or whose points change.
- **The fill-in uses the CV reader's own model** through `Reader.suggest_filters()`.
- **The old `POST /api/filters/families`** stays for the installed app.

---

### Task 1: the form and its cleaning

**Files:** create `src/job_finder/rank/form.py`; modify `src/job_finder/geo.py`
(`counties()`); test `tests/test_form.py`.

**Interfaces — produces:**
```python
Level = Literal["entry", "junior", "medior", "senior"]
FilterState = Literal["empty", "filled", "confirmed"]

@dataclass(frozen=True)
class FilterForm:
    settlements: tuple[str, ...] = ()
    counties: tuple[str, ...] = ()
    remote_ok: bool = False
    job_types: tuple[str, ...] = ()
    level: Level | None = None
    max_years: int | None = None  # only with entry/junior
    languages: tuple[str, ...] = ()  # English lowercase
    hide_titles: tuple[str, ...] = ()

def clean_form(places: Sequence[str], remote_ok: bool, job_types: Sequence[str],
               level: str | None, max_years: int | None, languages: Sequence[str],
               hide_titles: Sequence[str]) -> FilterForm  # PreferenceError on bad input
def language_name(text: str) -> str | None
def form_to_json(form: FilterForm) -> str
def form_from_json(text: str) -> FilterForm
# geo.py
def counties() -> frozenset[str]
```

- [ ] **Step 1: Tests:** `clean_form(["debrecen", "Hajdú-Bihar megye"], …)` →
  `settlements == ("Debrecen",)`, `counties == ("Hajdú-Bihar",)`; `["Debrecenn"]` →
  `PreferenceError` naming "Debrecenn"; job types tidied as `clean_families()` does but
  `[]` allowed; `level="medior", max_years=3` → `max_years is None`; `max_years=0` or `31`
  → error; `languages=["angol", "English", "magyar"]` → `("english", "hungarian")`;
  `["klingon"]` → error; hide words trimmed, repeats (any case) dropped, at most 30,
  each at most 60 characters; `form_from_json(form_to_json(f)) == f`; `counties()`
  contains "Pest" and "Budapest".
- [ ] **Step 2: Run** `uv run pytest tests/test_form.py` → FAIL (no module).
- [ ] **Step 3: Implement** in `rank/form.py`; the language table covers the EU languages
  plus Ukrainian, Russian, Serbian, Turkish, Chinese, Japanese and Arabic, each with its
  Hungarian name. Share the word tidying with `clean_families()` (one private helper in
  `prefs.py`).
- [ ] **Step 4: Run** the five checks. **Commit:** `feat(filters): the form and its cleaning`.

### Task 2: the form as preferences

**Files:** modify `src/job_finder/rank/form.py`; test `tests/test_form.py`.

**Interfaces — consumes:** Task 1. **Produces:**
```python
def form_preferences(form: FilterForm) -> list[Preference]
def cv_preferences(cv: MasterCV) -> list[Preference]   # skills + education
def cv_education(cv: MasterCV) -> Education            # highest school, "unknown" if none
def form_from_preferences(prefs: Sequence[Preference]) -> tuple[FilterForm, list[str]]
```

- [ ] **Step 1: Tests:**
  - `form_preferences(FilterForm())` → only the two fixed rules (salary +1, old ad).
  - Places → one `Area` hide with `negate=True`, `include_remote=form.remote_ok`; no
    places → no area rule.
  - Job types → `RoleFamilies` boost 3 and `RoleFamilyOther` push_down 8.
  - Each level gives exactly the rows in the level table; `entry` + `max_years=3` adds a
    `min_years_experience >= 3` hide; **`medior` with `max_years=3` stored → no years
    rule** (Review Focus 5).
  - Languages → a required-only `Languages` hide and a mentioned `Languages` push_down 1.
  - Hide words → one `Keywords(fields=("title", "categories"))` hide, `on_card=True`.
  - Labels are unique (the table's `UNIQUE (profile_id, label)`); `parse_preferences`-
    style validation passes for every generated row.
  - `cv_preferences`: skills from the CV → `Keywords(per_term=True)` boost 1 over title,
    description, skills, tags and key tasks; a CV with a "BSc" degree → no education rule;
    a CV with only "érettségi" → push_down 2 when `education_required in ("vocational",
    "degree")`; no schools → no education rule.
  - `form_from_preferences` on a copy of the author's rule list (`my-preferences.toml`
    plus the job-type and old-ad rules) → the expected form, with `level="entry"` because
    the entry-level boost is there, and the returned
    notes name "student job", "my skills", the two education rules and "developer role".
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** `cv_education` maps degree/school text
  with a small word table (BSc, MSc, egyetem, főiskola → degree; OKJ, szakképesítés,
  technikus → vocational; érettségi, gimnázium → secondary).
- [ ] **Step 4: Run** the five checks. **Commit:** `feat(filters): the form as preferences`.

### Task 3: storing the form, and ranking with the CV

**Files:** create `src/job_finder/db/migrations/0013_filters_form.sql`; modify
`src/job_finder/db/preferences.py`, `src/job_finder/db/migrate.py` (`LATEST_VERSION`),
`src/job_finder/web/app.py` (the four `list_preferences(..., enabled_only=True)` calls),
`src/job_finder/cli.py` (the same calls; the card checks at lines ~442 and ~531);
tests `tests/test_db.py` (schema 13 pin), `tests/test_prefs.py`.

**Interfaces — produces:**
```python
def get_form(conn, profile_id: int) -> tuple[FilterForm | None, FilterState]
def save_form(conn, profile_id: int, form: FilterForm, state: FilterState) -> None
def set_filter_state(conn, profile_id: int, state: FilterState) -> None
def account_preferences(conn, profile_id: int) -> list[Preference]  # enabled rows + CV rules
def card_check_sets(conn) -> list[list[Preference]]  # confirmed accounts only
def account_cv(conn, profile_id: int) -> MasterCV | None  # approved, Hungarian first
```

- [ ] **Step 1: Tests:** the migration adds `profiles.filters` (TEXT NULL) and
  `profiles.filters_state` (`empty`/`filled`/`confirmed`, default `empty`), marks an account
  with preferences `confirmed`, and allows `ai_requests.kind = 'filters_draft'` (rebuild the
  table as `0012` does); `save_form` writes the JSON, the state and
  `form_preferences(form)` as rows; another account untouched; `account_preferences` adds
  `cv_preferences` only when the account has a form **and** an approved CV (**a form
  without a CV → just the rows**, Review Focus 4); an account without a form gets exactly
  its enabled rows (the author's before conversion); `card_check_sets` leaves out `empty`
  and `filled` accounts; `enabled_preference_sets` (job-type union) still has all.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement**; switch the feed, detail, decision and
  CLI ranking calls to `account_preferences`, and enrich's `pref_sets` to
  `card_check_sets`. The prompt version keeps using `enabled_preference_sets`.
- [ ] **Step 4: Run** the five checks. **Commit:** `feat(filters): store the form; rank with the CV's skills and education`.

### Task 4: the CV fill-in

**Files:** modify `src/job_finder/rank/form.py` (`cv_level`, `draft_form`),
`src/job_finder/cv/ai.py` (`suggest_filters`), `src/job_finder/worker.py`,
`src/job_finder/db/requests.py` (`Kind`, `AI_KINDS`), `src/job_finder/web/app.py`
(`cv_approve`); tests `tests/test_form.py`, `tests/test_worker.py`, `tests/test_api.py`.

**Interfaces — produces:**
```python
def cv_level(jobs: Sequence[Job], today: date) -> Level   # the author's function

@dataclass(frozen=True)
class FilterSuggestion:
    job_types: list[str]
    languages: list[str]

def draft_form(cv: MasterCV, suggestion: FilterSuggestion, today: date) -> FilterForm
# Reader protocol (worker.py) gains:
def suggest_filters(self, cv: MasterCV) -> tuple[FilterSuggestion, Usage]: ...
```

`cv_level` docstring (Claude writes it, the author writes the body): "The person's level
from their work history: add up the length of every job (`start` to `end`, or to `today`
when `current`); under 1 year → entry, under 3 → junior, under 6 → medior, otherwise
senior. A job with no start date counts as 0."

- [ ] **Step 1: Tests (Claude):** `cv_level([], today)` → `"entry"`; one 8-month job →
  `"entry"`; 2 years → `"junior"`; jobs of 2 + 2 years → `"medior"`; 7 years → `"senior"`;
  a current job counts to `today`; a job without `start` adds nothing.
- [ ] **Step 2: The body of `cv_level` (the author).** Run `uv run pytest tests/test_form.py -k cv_level`.
- [ ] **Step 3: Tests (Claude):** `draft_form` takes the place from `Contact.place`
  through `geo.home_town` (its town; none when not found), `remote_ok=True`, the level
  from `cv_level`, `max_years=3` for entry/junior, the starting title words for
  entry/junior only, the suggestion's job types through `clean_form`, the suggestion's
  languages with unknown ones dropped. Worker: a `filters_draft` request with a fake
  reader saves the draft with state `filled`; **a reader error → request failed, state
  still `empty`, no form**; a request for an account no longer `empty` → done, nothing
  changed. API: approving the first CV of an `empty` account queues `filters_draft` once;
  **approving again (other language, re-import) on a `filled` or `confirmed` account
  queues nothing** (Review Focus 3).
- [ ] **Step 4: Implement:** the prompt asks for 3–8 job types in the CV's own field, in
  the CV's language, and the languages the CV names as English lowercase names.
- [ ] **Step 5: Run** the five checks. **Commit:** `feat(filters): fill the form in from the approved CV`.

### Task 5: the API

**Files:** modify `src/job_finder/web/api.py` (`FormOut`, `FiltersOut.form`,
`FiltersOut.state`), `src/job_finder/web/app.py` (`FormIn`, routes),
`src/job_finder/web/strings/en.toml`; test `tests/test_api.py`.

**Interfaces — produces:** `GET /api/filters` adds `state: str` and `form: FormOut`
(`places`, `remote_ok`, `job_types`, `level`, `max_years`, `languages`, `hide_titles`;
all empty for an account without a form). `POST /api/filters/form` with `FormIn` (same
fields) → `FiltersOut`. `POST /api/filters/confirm` → `FiltersOut`.

- [ ] **Step 1: Tests:** a form POST saves and the GET shows it; a bad place or language
  → 422 with the error text, nothing saved; `empty` + save → `confirmed`; `filled` + save
  → `filled`; confirm → `confirmed`; **the old families POST on an account with a form
  changes only `form.job_types`** (Review Focus 2); another account untouched; a form
  POST from a form or cross-site is refused.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** the five checks.
  **Commit:** `feat(filters): read and save the form over the API`.

### Task 6: the CLI

**Files:** modify `src/job_finder/cli.py`, `docs/usage.md`; test `tests/test_cli.py`.

- [ ] **Step 1: Tests:** `prefs import`, `prefs enable` and `prefs disable` on an account
  with a form → `UsageError` saying the filters are set in the app; `prefs import` on one
  without a form marks it `confirmed`; `filters convert` prints the form and the notes
  and writes nothing; `filters convert --write` saves it as `confirmed`; a second
  `--write` is refused (the account has a form).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** the five checks.
  **Commit:** `feat(filters): prefs commands respect the form; filters convert`.

### Task 7: the app's Filters form

Repo `job-finder-android`. **Files:** `data/network/FeedApi.kt`,
`data/network/FiltersDto.kt` (`FormDto`, `FormIn`), `data/FeedRepository.kt`,
`ui/filters/FiltersUiState.kt`, `ui/filters/FiltersViewModel.kt`,
`ui/filters/FiltersScreen.kt`, `res/values/strings.xml`; tests `FeedApiTest.kt`,
`FiltersViewModelTest.kt`, `FiltersScreenTest.kt`.

- [x] **Step 1: Tests:** the API posts the whole form to `api/filters/form` and calls
  `api/filters/confirm`; ViewModel: each change (add or remove a chip, toggle remote, pick
  a level, change the years) sends the whole form, shows the server's answer, keeps the
  old one with a "Couldn't save" line on failure (422 shows the server's text), and
  ignores a change while one saves; Screen: the five sections in order; the years line
  only with Entry or Junior; the banner and "Looks right" only in `filled`; an `empty`
  account shows every section empty.
- [x] **Step 2: Implement** with the step 14 chips and field; the level as four
  `FilterChip`s; the years as a number field. The old rule list goes.
- [x] **Step 3: Run** the app checks. **Commit:** `feat: Filters as a form`.

### Task 8: on the Asus and the phone

- [x] Deploy as usual (`docs/plan-deploy-asus.md`): write down `git rev-parse --short
  HEAD`, stop the timers and web, `backup`, pull, `uv sync --frozen`, tests.
- [x] `uv run --frozen job-finder filters convert` (migrates to 13): check the form and
  the notes with the author; then `--write`.
- [x] `uv run --frozen job-finder ranked | head -20`: the top looks as before, apart from
  the skill and education changes the spec accepts.
- [ ] Start the timers, web and worker; install the app; on the phone: change a title
  word, check the feed; next morning, check the run log's skipped count looks normal.
- [x] `docs/history.md` entry (rollback: the backup + the written-down commit, since the
  old code refuses schema 13), roadmap §8 item 4 updated, the "Where we are" offer.

## Log

- 2026-11-12, built on branch `feat/filters-form`. Claude wrote `cv_level()` at the
  author's request (the author said to).
- 2026-11-12, final review fixes: a CV skill over 60 characters is dropped, not an
  error; counties go to the app as "<name> megye"; the CV fill-in always has the CV's
  own language; the first app save over hand-imported rules is refused (run
  `filters convert` first).
- 2026-11-12, deferred minors left as they are: `cv_education` can misread a word,
  `filters convert` matches "points change" only by meaning, some pyright ignores and
  docstrings are cosmetic, and a few edge cases have no test yet.
- 2026-11-12, `cv_level()` counts both the first and the last month (the author's
  call): a job from 2024-01 to 2024-12 is a full year, so junior.
- 2026-11-12, Task 7 built in `job-finder-android` on `feat/filters-form` (`456ffc5`, not
  merged; `cf67c4b` before it only wraps long lines). One `FormDto` serves both the
  answer and the POST body (same fields). A failed save shows under the section it came
  from. Tapping the picked level unpicks it. The years are saved with Set or Done, not on
  each keystroke. Language chips show "English" but send back "english". The new app
  needs the new server: deploy the server first (Task 8 already does).
- 2026-11-12, Task 8: deployed (`934f1fc`, convert `--write` on the author's account,
  `ranked` as expected, app `456ffc5` on the phone). Left: the next morning's skipped
  count. The form keeps Budapest as both town and county (the old rules had both); same
  jobs, two chips; the author can drop "Budapest megye" in the app.
- 2026-11-19: deferred minors handled by `docs/plan-minors-11-19.md` (see its Log).
