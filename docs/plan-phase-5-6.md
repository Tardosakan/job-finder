# Ad Reading and Ranking (Phases 5–6) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** For each new posting the morning run collects, fetch the full ad once, have Claude Haiku read it into structured facts, and rank every active job by the user's own preferences, with a visible reason for every point. The result is shown by `job-finder ranked`.

**Architecture:** Two new core packages sit beside the collector. `extract/` holds the `Facts` model (pydantic), a card-only fallback and the Claude call. `rank/` holds Hungarian-aware keyword matching, preferences (TOML file ↔ DB) and a pure `rank()` function. `enrich.py` runs after `run_collect` in the same `collect` command. It marks same-site reposts, applies card-stage hides, fetches ad pages (JSON-LD `JobPosting`) through the existing `PoliteFetcher`, extracts facts and appends its own health problems to the run. Rankings are **computed on read**, so there is no ranking table to rebuild. Facts and preferences are both stored, so ranking stays a pure function of the two.

**Tech Stack:** Existing (Python 3.12, uv, httpx, beautifulsoup4, sqlite3, argparse, pytest, ruff, pyright), plus `anthropic` 1.x (built on `httpx2`), `pydantic` 2 and stdlib `tomllib`.

**Spec:** `docs/design.md`, phases 5–6 of §9. Read §5, §6 (extractions, preferences), §7, §8 (extractor only), §11 (reposts, work mode in location) and §12 before starting. *(The working tree currently shows `docs/design.md` as deleted, and an identical copy sits at `docs/superpowers-brainstorming-read-docs-bri-glowing-wombat.md`. Restore it with `git restore docs/design.md` and remove the copy before Task 1.)*

## Global Constraints

- Every Global Constraint of `docs/plan-phase-1-4.md` still applies. In particular: honest user-agent, ≥ 5 s between requests, never retry 403/429, no network in tests, anonymised fixtures only, and each task ends with `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run pyright` clean.
- Ad pages (`https://www.profession.hu/allas/...`) are allowed by robots.txt (checked 2026-10-18). Fetch each ad **at most once** (plus ≤ 2 retries of failed fetches on later days), only for postings found by saved searches, and at most `JOB_FINDER_MAX_DETAILS` (default **150**) per run.
- Extraction model: `claude-haiku-5-5` (spec: "cheap model, Claude Haiku tier"), override with `JOB_FINDER_EXTRACT_MODEL`. Use `output_config={"effort": "low", "format": {...}}`. Do **not** send `temperature`/`top_p` or `thinking: {"type": "disabled"}` (both return 400 on Haiku 5.5). Haiku 5.5 has no server-side refusal fallback, so a refusal counts as an invalid answer.
- `ANTHROPIC_API_KEY` is read only from the environment / `.env`. Never log it. Ad text sent to the API is the public ad only. No personal data goes to the API in these phases.
- Prompt changes bump `PROMPT_VERSION`. Old extractions are kept, and the newest `ok` row per posting wins.
- Migrations: new files `0002_details.sql`, `0003_preferences.sql`. `migrate._statements` splits on `;`, so **no semicolons inside SQL comments or string literals**.
- SQLite `lower()` only folds ASCII. Do every comparison of Hungarian text (`Ő`, `É`, …) in Python with `str.casefold()`.
- No field-specific defaults in code. Everything IT-specific lives in the packaged example preferences file, which is loaded only by `init --example`.
- Scores are plain sums of weights: no 0–100 normalisation. Every non-zero contribution produces a `Reason`.

## Review Focus

1. **A removed or expired ad**: 404/410 marks the posting closed, and it is not a parse failure. A 200 page *without* JobPosting JSON-LD (possible for expired ads, not seen yet) counts as a failed fetch, and is retried at most twice on later days. → Task 4 `test_gone_ad_marked_closed`, Task 2 `test_failed_detail_stops_being_pending_after_three_attempts`. After the first live run, Task 7 Step 7 checks the real failures.
2. **No API key, a rejected key, or an API outage**: cards and ad texts are still stored, and the run reports it (warning for a missing key, failed for a rejected one). Transient errors write **no** failure row, so the posting is retried tomorrow. → Task 6 `test_api_error_leaves_no_row`, `test_auth_error_stops_extraction`; Task 7 `test_missing_key_is_warning`.
3. **"Előny" vs "elvárás"** (required vs preferred): a preferred degree or language must never trigger a "required" rule. → Task 10 `test_preferred_degree_is_not_required_degree`, `test_required_german_hides_but_preferred_german_only_pushes_down`.
4. **Hungarian word forms and false friends**: `vezető` must not hit `vezetői engedély`, `biztonság*` must not boost `biztonsági őr`, `sql` must not hit `MSSQL`, `it` must not hit `Bitbucket`. → Task 8 parametrised table.
5. **A typo in the preferences file** (unknown key, unknown field, two match kinds, `on_card` on a non-card field) rejects the whole file with the preference's label in the message, and leaves the DB unchanged. → Task 9 `test_unknown_key_rejected_with_label`, `test_import_invalid_file_leaves_db_unchanged`.

---

## File Structure

```
src/job_finder/
  sources/base.py            # + AdDetail, AdGone, AdParseError, DetailSource (modify)
  sources/profession.py      # + ProfessionSource.fetch_ad() (modify)
  sources/profession_ad.py   # parse_ad_page(): JSON-LD JobPosting → AdDetail (new)
  db/migrations/0002_details.sql, 0003_preferences.sql (new)
  db/postings.py             # + mark_reposts(), active_postings() (modify)
  db/details.py              # posting_details: pending, save ok/failure, closed (new)
  db/extractions.py          # extractions + ai_calls (new)
  db/preferences.py          # replace/list/enable preferences (new)
  db/runs.py                 # + record_enrich() (modify)
  extract/__init__.py
  extract/facts.py           # Facts model, card_facts() fallback (new)
  extract/ai.py              # ClaudeExtractor, prompt, PROMPT_VERSION (new)
  rank/__init__.py
  rank/match.py              # term_pattern(), find_terms() (new)
  rank/prefs.py              # Preference model, TOML parsing, JSON (de)serialising (new)
  rank/ranker.py             # JobView, Reason, Ranking, rank(), card_hidden() (new)
  examples/it_support_preferences.toml   # the brief's rules as an example profile (new)
  enrich.py                  # fetch_details(), extract_pending(), run_enrich() (new)
  health.py                  # + evaluate_enrich() (modify)
  config.py                  # + extract settings (modify)
  cli.py                     # + enrich, show, usage, ranked, prefs; collect runs enrich (modify)
tests/
  fixtures/profession/ad_page.html, ad_page_no_jsonld.html
  fixtures/extract/api_ok.json, api_refusal.json, api_max_tokens.json
  test_profession_ad.py, test_details.py, test_reposts.py, test_enrich.py,
  test_facts.py, test_extract_ai.py, test_extract_run.py,
  test_match.py, test_prefs.py, test_ranker.py   (+ additions to test_cli.py, test_health.py)
```

---

## Phase 5: Detail fetch and AI extractor

### Task 1: Ad page parser

**Files:**
- Create: `src/job_finder/sources/profession_ad.py`, `tests/test_profession_ad.py`, `tests/fixtures/profession/ad_page.html`, `tests/fixtures/profession/ad_page_no_jsonld.html`
- Modify: `src/job_finder/sources/base.py`

**Interfaces:**
- Produces:
  ```python
  # sources/base.py
  @dataclass(frozen=True, slots=True)
  class AdDetail:
      text: str                    # ad description as plain text, one heading/item per line
      posted_on: date | None       # JSON-LD datePosted
      valid_through: date | None   # JSON-LD validThrough (date part)
      structured: dict[str, str]   # non-empty JSON-LD strings, see below
  class AdParseError(ValueError): """The page has no usable JobPosting."""
  # sources/profession_ad.py
  def parse_ad_page(html: str) -> AdDetail
  ```

Recon (2026-10-18): the ad page has one `<script type="application/ld+json">` whose object has `"@type": "JobPosting"`. Its `description` is HTML in which section headings are `<p>Feladatok</p>`, `<p>Amit kérünk</p>`, `<p>Előnyt jelent</p>`, `<p>Miért jó nálunk dolgozni?</p>`, `<p>Céginformáció:</p>`, and the items between them are separated by newlines. `structured` keeps these keys when present and non-empty: `title`, `experienceRequirements`, `educationRequirements`, `occupationalCategory`, `employmentType`, `workHours`, `jobBenefits`, `jobLocationType`, `hiringOrganization.name` → `"company"`, `jobLocation.address.addressLocality` → `"addressLocality"`, `jobLocation.address.addressRegion` → `"addressRegion"`. A real page is saved for reference at `/tmp/claude-1000/-home-lauber-projects-job-finder/799de157-3eed-4e6a-8380-e47758494aec/scratchpad/recon/ad.html`. **Do not copy it into the repo.**

- [ ] **Step 1: Write the fixtures.** `ad_page.html` is a minimal page shell with one JSON-LD script holding an invented ad: title "Rendszergazda", company "Példa Kft.", `datePosted` "2026-10-15", `validThrough` "2026-11-15T15:16:38", `experienceRequirements` "1-3 év tapasztalat", `jobLocation.address.addressLocality` "Budapest". Its description has sections `Feladatok` (3 items), `Amit kérünk` (includes "Linux alapismeretek;" and "Középfokú angol nyelvtudás;") and `Előnyt jelent` (includes "Felsőfokú végzettség;"). Wrap the JSON-LD in a `@graph` list together with a `BreadcrumbList` object, the way the live page nests it. `ad_page_no_jsonld.html` is the same shell with no JSON-LD.
- [ ] **Step 2: Write the failing tests.**
  ```python
  def test_section_headings_are_own_lines():   # "Feladatok", "Amit kérünk", "Előnyt jelent" each in text.splitlines()
  def test_items_are_own_lines():              # "Linux alapismeretek;" in text.splitlines()
  def test_dates():                            # posted_on == date(2026,10,15), valid_through == date(2026,11,15)
  def test_structured_fields():                # structured["experienceRequirements"] == "1-3 év tapasztalat", ["company"] == "Példa Kft.", ["addressLocality"] == "Budapest"; empty strings are absent
  def test_plain_object_and_list_forms():      # inline HTML: JSON-LD as a bare object and as a top-level list both parse
  def test_page_without_jobposting_raises():   # ad_page_no_jsonld.html → AdParseError
  def test_empty_description_raises():         # JobPosting with description "" → AdParseError
  def test_broken_json_is_skipped():           # one invalid ld+json script before the valid one → still parses
  ```
- [ ] **Step 3: Run to verify fail.** `uv run pytest tests/test_profession_ad.py -v` → ImportError.
- [ ] **Step 4: Implement `parse_ad_page`.** Walk every ld+json script (catch `json.JSONDecodeError`), flatten `@graph` or a list, and take the first object whose `@type` is `"JobPosting"`. Convert the description with `BeautifulSoup(desc, "html.parser")`: turn each `<p>` and `<br>` into a line break, then `get_text()`, split into lines, `_clean` each line and drop empty ones. Parse dates with `date.fromisoformat(value[:10])`; a bad value gives `None`.
- [ ] **Step 5: Run to verify pass**, plus ruff and pyright.
- [ ] **Step 6: Commit.** `git commit -m "feat: parse profession.hu ad pages from JobPosting JSON-LD"`

---

### Task 2: Details schema and storage

**Files:**
- Create: `src/job_finder/db/migrations/0002_details.sql`, `src/job_finder/db/details.py`, `tests/test_details.py`

**Interfaces:**
- Consumes: `AdDetail` (Task 1).
- Produces:
  ```python
  MAX_DETAIL_ATTEMPTS = 3
  def pending_details(conn, *, since: date, limit: int) -> list[sqlite3.Row]   # full postings rows (Task 11 ranks them on card fields)
  def save_detail(conn, posting_id: int, detail: AdDetail, *, fetched_at: datetime) -> None
  def save_detail_failure(conn, posting_id: int, error: str, *, fetched_at: datetime) -> None
  def mark_closed(conn, posting_id: int, *, closed_on: date) -> None
  def get_detail(conn, posting_id: int) -> sqlite3.Row | None
  ```

`0002_details.sql`:
```sql
ALTER TABLE postings ADD COLUMN closed_at TEXT;
CREATE TABLE posting_details (
    posting_id INTEGER PRIMARY KEY REFERENCES postings (id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (status IN ('ok', 'failed')),
    text TEXT,
    structured TEXT NOT NULL DEFAULT '{}',
    posted_on TEXT,
    valid_through TEXT,
    error TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    fetched_at TEXT NOT NULL
);
CREATE TABLE extractions (
    id INTEGER PRIMARY KEY,
    posting_id INTEGER NOT NULL REFERENCES postings (id) ON DELETE CASCADE,
    model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ok', 'failed')),
    facts TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (posting_id, prompt_version)
);
CREATE TABLE ai_calls (
    id INTEGER PRIMARY KEY,
    run_id INTEGER REFERENCES runs (id) ON DELETE SET NULL,
    posting_id INTEGER REFERENCES postings (id) ON DELETE SET NULL,
    purpose TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('ok', 'invalid', 'error')),
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    at TEXT NOT NULL
);
ALTER TABLE runs ADD COLUMN ads_fetched INTEGER NOT NULL DEFAULT 0;
ALTER TABLE runs ADD COLUMN ads_failed INTEGER NOT NULL DEFAULT 0;
ALTER TABLE runs ADD COLUMN facts_extracted INTEGER NOT NULL DEFAULT 0;
ALTER TABLE runs ADD COLUMN facts_failed INTEGER NOT NULL DEFAULT 0
```

`pending_details` returns postings with `duplicate_of IS NULL`, `closed_at IS NULL` and `first_seen >= since`, which either have no detail row or have `status = 'failed' AND attempts < MAX_DETAIL_ATTEMPTS`. They are ordered newest `first_seen` first, then `id`. `save_detail` upserts `status='ok'` and keeps the `attempts` count, adding 1. `save_detail_failure` upserts `status='failed'`, `attempts + 1`. Callers commit.

- [ ] **Step 1: Write the failing tests** (use the `db` fixture and `factories.card` + `upsert_cards`):
  ```python
  def test_migration_2_applies():                         # PRAGMA user_version == 2, tables exist
  def test_new_posting_is_pending():
  def test_saved_detail_not_pending_and_readable():       # get_detail(...)["text"] == detail.text, status "ok"
  def test_failed_detail_stops_being_pending_after_three_attempts():
  def test_success_after_failure_overwrites():            # status ok, error NULL
  def test_closed_duplicate_and_old_postings_not_pending():
  def test_limit_and_newest_first():
  ```
- [ ] **Step 2: Run to verify fail.**
- [ ] **Step 3: Implement** the migration and `db/details.py`.
- [ ] **Step 4: Run to verify pass.** The existing `test_db.py` user_version assertion may need to change from 1 to 2.
- [ ] **Step 5: Commit.** `git commit -m "feat: posting details, extractions and ai_calls tables"`

---

### Task 3: Same-site reposts

**Files:**
- Modify: `src/job_finder/db/postings.py`
- Test: `tests/test_reposts.py`

**Interfaces:**
- Produces: `def mark_reposts(conn: sqlite3.Connection, *, window_days: int = 3) -> int` (number of postings newly marked)

Spec §11: an employer reposts the same ad under a new id. Group postings by `source` plus the casefolded, whitespace-collapsed `title`, `company` and `location` (in Python). Within a group, order by (`posted_on` or `first_seen`, `id`). The first posting is the canonical one. Every later posting whose date is ≤ `window_days` after the canonical posting's date gets `duplicate_of = canonical id`. A posting further away starts a new group: treat it as a new hiring round. Postings already marked are never re-marked. A posting with no company is never marked as a repost.

- [ ] **Step 1: Write the failing tests:**
  ```python
  def test_repost_two_minutes_apart_marked():      # same title/company/location, ids 3029244 & 3029265 → later id duplicate_of earlier; returns 1
  def test_case_and_accent_case_folded():          # "IT BIZTONSÁGI SZAKÉRTŐ" vs "IT biztonsági szakértő" → marked
  def test_different_company_not_marked():
  def test_thirty_days_apart_not_marked():
  def test_missing_company_never_marked():
  def test_second_call_marks_nothing():            # returns 0
  ```
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit.** `git commit -m "feat: mark same-site reposts as duplicates"`

---

### Task 4: Fetching ad pages

**Files:**
- Modify: `src/job_finder/sources/base.py`, `src/job_finder/sources/profession.py`
- Create: `src/job_finder/enrich.py`, `tests/test_enrich.py`
- Test: add to `tests/test_profession_source.py`

**Interfaces:**
- Consumes: `parse_ad_page` (T1), `pending_details`/`save_detail`/`save_detail_failure`/`mark_closed` (T2), `mark_reposts` (T3), `PoliteFetcher`, `FetchError`, `SourceBlocked`.
- Produces:
  ```python
  # sources/base.py
  class AdGone(Exception): """HTTP 404/410: the ad was taken down."""
  class DetailSource(Protocol):
      name: str
      def fetch_ad(self, url: str) -> AdDetail: ...   # raises AdGone, SourceBlocked, FetchError, AdParseError
  # enrich.py
  @dataclass
  class DetailStats:
      fetched: int = 0
      failed: int = 0
      closed: int = 0
      skipped_card: int = 0           # used from Task 11
      blocked: dict[str, int] = field(default_factory=dict)
  def fetch_details(
      conn, sources: Mapping[str, DetailSource], *, now: Callable[[], datetime],
      since: date, limit: int, skip_sources: Collection[str] = (),
  ) -> DetailStats
  ```

`ProfessionSource.fetch_ad`: 403/429 → `SourceBlocked(self.name, code)`, 404/410 → `AdGone`, any other non-200 → `FetchError(f"{url}: unexpected HTTP {code}")`, 200 → `parse_ad_page(response.text)`.

`fetch_details`: for each `pending_details(...)` row, skip sources in `skip_sources` or `stats.blocked`, plus unknown sources. On `AdGone`, call `mark_closed` and count `closed`. On `SourceBlocked`, record it in `blocked` and stop that source. Any other exception (`FetchError`, `AdParseError`, or a crash, logged with `log.exception`) calls `save_detail_failure` with `f"{type(exc).__name__}: {exc}"` and counts `failed`. **Commit after every ad.**

- [ ] **Step 1: Write the failing tests.** `test_profession_source.py` (httpx `MockTransport`, as the existing tests do): `test_fetch_ad_parses_page`, `test_fetch_ad_404_and_410_raise_gone`, `test_fetch_ad_403_raises_blocked`. `test_enrich.py` with a `FakeDetailSource` (dict url → AdDetail | Exception, records calls):
  ```python
  def test_details_saved_and_second_run_fetches_nothing():
  def test_gone_ad_marked_closed():
  def test_blocked_stops_source():            # 3 pending, 1st raises SourceBlocked(403) → 1 call, blocked == {"profession": 403}
  def test_crash_in_one_ad_does_not_stop_others():   # RuntimeError on 1st → failed 1, fetched 2
  def test_skip_sources_fetches_nothing():
  def test_limit_respected():
  ```
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit.** `git commit -m "feat: fetch ad pages for new postings"`

---

### Task 5: Facts model and card fallback

**Files:**
- Create: `src/job_finder/extract/__init__.py`, `src/job_finder/extract/facts.py`, `tests/test_facts.py`, `tests/fixtures/extract/facts_ok.json`
- Modify: `pyproject.toml`, `uv.lock` via `uv add pydantic`

**Interfaces:**
- Produces:
  ```python
  Level = Literal["basic", "intermediate", "advanced", "native", "unspecified"]
  Education = Literal["none", "secondary", "vocational", "degree", "unknown"]
  WorkMode = Literal["onsite", "hybrid", "remote", "unknown"]
  class LanguageReq(BaseModel):      # model_config = ConfigDict(extra="forbid") on every model
      language: str                  # English name, lowercase: "english", "german"
      level: Level
      required: bool                 # False = "előny" (nice to have)
  class Place(BaseModel):
      settlement: str | None
      county: str | None             # without " megye"; "Budapest" for the capital
  class Facts(BaseModel):
      work_mode: WorkMode
      places: list[Place]
      min_years_experience: int | None
      entry_level_ok: bool
      student_job: bool
      education_required: Education
      education_preferred: Education
      languages: list[LanguageReq]
      skills_required: list[str]
      skills_preferred: list[str]
      key_tasks: list[str]
      job_type: str
      salary_min_huf: int | None
      salary_max_huf: int | None
      salary_period: Literal["month", "hour", "year", "unknown"]
  FACTS_SCHEMA: dict            # Facts.model_json_schema()
  def card_facts(posting: Mapping[str, Any]) -> Facts   # from a postings row
  ```

Every field has **no default**, and every model forbids extra keys. That makes the JSON schema strict (all properties required, `additionalProperties: false`), as structured outputs need. Give each field a `Field(description=...)` that states the rule for the model, e.g. `min_years_experience`: *"Minimum years of experience the ad requires. 0 if it welcomes beginners (pályakezdő). null if not stated."*. After-validators normalise the model's answer: `language` is stripped and casefolded; `min_years_experience` outside 0–40 becomes `None`; negative salaries become `None`; list items are stripped and empty items dropped.

`card_facts` rules (card fields as stored by phase 1–4):

| Card value | Facts |
|---|---|
| `experience` "Pályakezdő/friss diplomás" or "Nem kell tapasztalat" | `min_years_experience=0`, `entry_level_ok=True` |
| `experience` "N-M év tapasztalat" / "N év feletti …" | `min_years_experience=N`, `entry_level_ok=False` |
| `requirements` item "<Nyelv> alapfok/középfok/felsőfok/anyanyelvi" | `LanguageReq(<english name>, basic/intermediate/advanced/native, required=True)`; map: angol→english, német→german, francia→french, spanyol→spanish, olasz→italian, orosz→russian, szlovák→slovak, cseh→czech, lengyel→polish, román→romanian, holland→dutch, portugál→portuguese, japán→japanese, kínai→chinese; unknown names are kept casefolded |
| `location` "Hibrid • Budapest XIII.kerület" | split on `•`: "Hibrid"→`hybrid`, "Távmunka"/"Home office"→`remote`, otherwise `onsite` if a place is present; place = the first word-run before a digit/roman numeral ("Budapest"); county "Budapest" when the settlement is Budapest, else `None` |
| `tags` | `skills_required` |
| `salary` text present | salaries stay `None`, `salary_period="unknown"` (the ranker's `salary_shown` reads the card text) |
| everything else | `unknown` / `False` / `[]` / `""` |

- [ ] **Step 1: Add the dependency.** `uv add pydantic`.
- [ ] **Step 2: Write the failing tests:**
  ```python
  @pytest.mark.parametrize("experience, years, entry", [("Pályakezdő/friss diplomás", 0, True), ("Nem kell tapasztalat", 0, True), ("1-3 év tapasztalat", 1, False), ("5-10 év tapasztalat", 5, False), (None, None, False)])
  def test_card_facts_experience(experience, years, entry):
  def test_card_facts_languages():       # ("Angol középfok", "Szlovák felsőfok") → english/intermediate, slovak/advanced, both required; "Nem kell nyelvtudás" → []
  def test_card_facts_hybrid_location(): # "Hibrid • Budapest XIII.kerület" → hybrid, [Place("Budapest","Budapest")]
  def test_card_facts_plain_location():  # "Debrecen" → onsite, [Place("Debrecen", None)]
  def test_recorded_facts_parse():       # facts_ok.json (an invented ad's facts) → Facts.model_validate_json
  def test_language_casefolded_and_bad_years_dropped():   # "English" → "english"; min_years 99 → None
  def test_unknown_work_mode_rejected(): # pydantic.ValidationError
  def test_schema_is_strict():           # every object in FACTS_SCHEMA (incl. $defs) has additionalProperties False and required == all property names
  ```
- [ ] **Step 3–5:** fail → implement → pass.
- [ ] **Step 6: Commit** (with `uv.lock`). `git commit -m "feat: facts model with card-field fallback"`

---

### Task 6: Claude extractor and extraction runs

**Files:**
- Create: `src/job_finder/extract/ai.py`, `src/job_finder/db/extractions.py`, `tests/test_extract_ai.py`, `tests/test_extract_run.py`, `tests/fixtures/extract/api_ok.json`, `api_refusal.json`, `api_max_tokens.json`
- Modify: `src/job_finder/enrich.py`, `pyproject.toml`/`uv.lock` via `uv add anthropic`

**Interfaces:**
- Consumes: `Facts`, `FACTS_SCHEMA` (T5); tables from T2.
- Produces:
  ```python
  # extract/ai.py
  EXTRACT_MODEL = "claude-haiku-5-5"
  PROMPT_VERSION = "extract-v1"
  @dataclass(frozen=True)
  class Usage:
      input_tokens: int
      output_tokens: int
  class ExtractionInvalid(Exception):        # the model answered, but not usably
      def __init__(self, reason: str, usage: Usage) -> None
  class ExtractorUnavailable(Exception):     # API could not be used
      def __init__(self, reason: str, *, fatal: bool) -> None   # fatal = do not try more ads this run
  class FactExtractor(Protocol):
      model: str
      def extract(self, title: str, ad_text: str) -> tuple[Facts, Usage]: ...
  class ClaudeExtractor:
      def __init__(self, client: anthropic.Anthropic, *, model: str = EXTRACT_MODEL) -> None
  # db/extractions.py
  def pending_extractions(conn, *, prompt_version: str, limit: int) -> list[sqlite3.Row]   # posting_id, title, text
  def save_extraction(conn, posting_id, *, model, prompt_version, facts: Facts | None, error: str | None, created_at: datetime) -> None
  def latest_facts(conn, posting_id: int) -> Facts | None
  def delete_failed(conn, *, prompt_version: str) -> int
  def log_ai_call(conn, *, run_id: int | None, posting_id: int | None, purpose: str, model: str, prompt_version: str, outcome: str, usage: Usage, at: datetime) -> None
  # enrich.py
  @dataclass
  class ExtractStats:
      extracted: int = 0
      failed: int = 0        # invalid twice → failed row
      errors: int = 0        # API errors, no row written
      stopped: str | None = None
  def extract_pending(conn, extractor: FactExtractor, *, run_id: int | None, now: Callable[[], datetime], limit: int) -> ExtractStats
  ```

**ClaudeExtractor.extract** calls `client.messages.create(model=…, max_tokens=4096, system=SYSTEM_PROMPT, output_config={"effort": "low", "format": {"type": "json_schema", "schema": FACTS_SCHEMA}}, messages=[{"role": "user", "content": f"Cím: {title}\n\n{ad_text}"}])`. If `stop_reason` is `"refusal"` or `"max_tokens"`, if there is no text block, or if `Facts.model_validate_json(text)` fails, it raises `ExtractionInvalid` (with usage). `anthropic.AuthenticationError` and `PermissionDeniedError` become `ExtractorUnavailable(..., fatal=True)`. Any other `anthropic.APIError` becomes `ExtractorUnavailable(..., fatal=False)`. The SDK has already retried those twice.

**SYSTEM_PROMPT** (exact wording is the builder's call, spec §10) must say: the ads are Hungarian (sometimes English); extract only what the ad states and never guess (unknown → null / "unknown" / []); "Amit kérünk / Elvárások" means required, "Előnyt jelent / Előny" means preferred, and languages and education follow the same split; split work mode ("Hibrid", "Távmunka", "Home office") from place; skills are short tool/technology names as written; `key_tasks` has at most 5 items; `job_type` is 1–4 Hungarian words.

**extract_pending**: for each pending row, make up to **2** attempts. Every attempt logs an `ai_calls` row (`ok`/`invalid`/`error`). If one succeeds, save `facts`. If both are invalid, save a failed row (`error` = the last reason). On `ExtractorUnavailable` write **no** extraction row and count `errors`. If it is fatal, or if there are 3 consecutive errors, set `stopped` to its reason and return. Commit after each posting. Pending rows are those with an `ok` detail, a posting that is not a duplicate and not closed, and no extraction row for `PROMPT_VERSION`. They are ordered newest first.

- [ ] **Step 1: Add the dependency.** `uv add anthropic`, then check with `uv run python -c "import anthropic, httpx2; print(anthropic.__version__)"` (expect 1.x).
- [ ] **Step 2: Write the fixtures.** `api_ok.json` is a full Messages API response body (`id`, `type: "message"`, `role`, `model`, `content: [{"type": "text", "text": "<facts JSON>"}]`, `stop_reason: "end_turn"`, `usage: {"input_tokens": 1800, "output_tokens": 350}`). `api_refusal.json` has `stop_reason: "refusal"`. `api_max_tokens.json` has a truncated text.
- [ ] **Step 3: Write the failing tests.** `test_extract_ai.py` builds a real client on a mock transport: `anthropic.Anthropic(api_key="test", max_retries=0, http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)))`.
  ```python
  def test_extract_returns_facts_and_usage():       # api_ok → Facts, Usage(1800, 350)
  def test_request_shape():                         # captured JSON body: model "claude-haiku-5-5", output_config.effort "low", output_config.format.schema == FACTS_SCHEMA, no "temperature", no "thinking"
  def test_refusal_is_invalid():
  def test_max_tokens_is_invalid():
  def test_schema_mismatch_is_invalid():            # text "{}" → ExtractionInvalid
  def test_401_is_fatal_unavailable():
  def test_500_is_nonfatal_unavailable():
  ```
  `test_extract_run.py` uses a `ScriptedExtractor` (a list of `Facts | Exception` to return/raise in order):
  ```python
  def test_success_saved_and_usage_logged():        # latest_facts == facts, 1 ai_calls row outcome "ok"
  def test_invalid_then_valid_retries_once():       # 2 ai_calls rows, extraction ok
  def test_invalid_twice_marks_failed_and_not_pending_again():
  def test_api_error_leaves_no_row():               # pending again next call
  def test_auth_error_stops_extraction():           # 2 pending, fatal on 1st → 1 call, stopped set
  def test_three_errors_in_a_row_stop():
  def test_new_prompt_version_makes_posting_pending():   # monkeypatch PROMPT_VERSION
  def test_delete_failed_allows_retry():
  ```
- [ ] **Step 4–6:** fail → implement → pass.
- [ ] **Step 7: Commit** (with `uv.lock`). `git commit -m "feat: Claude Haiku fact extraction with retry and usage log"`

---

### Task 7: Enrich step in the daily run, CLI and first live run

**Files:**
- Modify: `src/job_finder/enrich.py`, `src/job_finder/health.py`, `src/job_finder/db/runs.py`, `src/job_finder/config.py`, `src/job_finder/cli.py`, `README.md`, `CLAUDE.md`
- Test: `tests/test_health.py`, `tests/test_enrich.py`, `tests/test_cli.py`, `tests/test_config.py`

**Interfaces:**
- Consumes: everything above; `RunReport`, `format_alert`, `send_discord`.
- Produces:
  ```python
  # config.py: Settings gains
  extract_model: str          # JOB_FINDER_EXTRACT_MODEL, default EXTRACT_MODEL
  max_details: int            # JOB_FINDER_MAX_DETAILS, default 150
  detail_days: int            # JOB_FINDER_DETAIL_DAYS, default 14 (ads first seen longer ago are not fetched)
  anthropic_api_key: str | None   # ANTHROPIC_API_KEY; repr=False on the field
  # health.py
  def evaluate_enrich(details: DetailStats, extraction: ExtractStats | None, *, ai_enabled: bool) -> list[Problem]
  # enrich.py
  @dataclass
  class EnrichReport:
      details: DetailStats
      extraction: ExtractStats | None
      problems: list[Problem]
  def run_enrich(conn, run_id: int, sources: Mapping[str, DetailSource], extractor: FactExtractor | None,
                 *, now, since: date, max_details: int, skip_sources: Collection[str] = ()) -> EnrichReport
  # db/runs.py
  def record_enrich(conn, run_id: int, report: EnrichReport) -> str   # stores counts, appends problems, returns new status (worse of old/new)
  ```

`run_enrich` = `mark_reposts` → `fetch_details` → `extract_pending` (limit `max_details`; skipped when `extractor is None`) → `evaluate_enrich` → `record_enrich`.

**evaluate_enrich rules (exact messages):**

| Condition | Level | Message |
|---|---|---|
| each source in `details.blocked` | failed | `{source} refused ad pages (HTTP {code}); stopped fetching ads for this run.` |
| `failed ≥ 3` and `failed / (fetched + failed) > PARSE_ERROR_LIMIT` | failed | `{pct}% of ad pages could not be read - the ad page parser may need updating.` |
| `not ai_enabled` and `fetched > 0` | warning | `ANTHROPIC_API_KEY is not set - ads are not read by AI; ranking uses card fields only.` |
| `extraction.stopped` | failed | `AI extraction stopped: {stopped}` |
| `failed + errors > 0` and `(failed + errors) / (extracted + failed + errors) > 0.5` | warning | `AI extraction failed for {failed + errors} of {extracted + failed + errors} ads.` |

**CLI:**
- `collect [--no-enrich]`: after `run_collect`, unless `--no-enrich`, call `run_enrich` with `skip_sources=report.blocked`. The extractor is `ClaudeExtractor(anthropic.Anthropic(api_key=settings.anthropic_api_key), model=settings.extract_model)` when a key is set, else `None`. Merge the problems and status into the report **before** the Discord alert. Print `Ads read: {fetched}, closed: {closed}, failed: {failed}; AI facts: {extracted} (failed {failed}, errors {errors})`.
- `enrich [--limit N] [--retry-failed]`: a run of its own. `start_run` → (`delete_failed` if `--retry-failed`) → `run_enrich` → `finish_run` with status from the enrich problems only. Exit code 1 when failed.
- `show ID`: card fields, the detail status and text, and the latest facts as indented JSON with model and prompt version, or `facts: none (card fields used)`. Unknown id → `UsageError`.
- `usage [--days 30]`: per day and model, the call count, input/output tokens and an estimated cost from `PRICES_PER_MTOK = {"claude-haiku-5-5": (0.10, 0.50)}` (label it "estimate"; unknown model → `?`).
- `jobs` and `runs`: print `#id` before each job. `runs` adds `ads {ads_fetched}, AI {facts_extracted}`.

- [ ] **Step 1: Write the failing tests.** One test per row of the rules table, plus `test_healthy_enrich_has_no_problems` and `test_missing_key_is_warning`. `test_enrich.py::test_run_enrich_records_counts_and_worsens_status` (an ok run plus a blocked detail source → runs.status "failed"). CLI: `test_collect_runs_enrich_with_fake_sources` (inject sources whose object implements both `search` and `fetch_ad`; no key → warning printed), `test_collect_no_enrich`, `test_show_unknown_id_is_usage_error`, `test_usage_sums_tokens`. Config: `test_api_key_not_in_repr`.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Docs.** README: a "Reading the ads" section (what is fetched, at most 150 ads/run, ad text goes to the Anthropic API, `ANTHROPIC_API_KEY` in `.env`, `enrich`, `show`, `usage`, typical cost of a fraction of a cent per ad). Update CLAUDE.md "Project status" and "Architecture" with the `enrich.py` and `extract/` lines.
- [ ] **Step 6: Commit.** `git commit -m "feat: enrich step in the daily run: ad pages, AI facts, health"`
- [ ] **Step 7: Live check (user runs, pastes output).** `uv run job-finder enrich --limit 5`, then `uv run job-finder show <id>` for two of them. Compare the facts with the ad by eye: required vs preferred, work mode and years. Then run `uv run job-finder enrich` for the backlog of ~90, then `uv run job-finder usage`. Look at every `posting_details` row with `status='failed'`. If any is a 200 page for an expired ad, add a fixture for it and treat it as closed in `fetch_ad` (follow-up commit).

---

## Phase 6: Preferences and ranker

### Task 8: Hungarian-aware keyword matching

**Files:**
- Create: `src/job_finder/rank/__init__.py`, `src/job_finder/rank/match.py`, `tests/test_match.py`

**Interfaces:**
- Produces:
  ```python
  def term_pattern(term: str) -> re.Pattern[str]
  def find_terms(text: str, terms: Sequence[str], *, unless: Sequence[str] = ()) -> list[str]
      # terms (as written by the user, without "*") found in text, in input order, no repeats;
      # every match of an `unless` term is blanked out of the text first
  ```

Rules: matching ignores case (`re.IGNORECASE` plus a casefolded text), and accents matter (`a` ≠ `á`). A term ending in `*` is a stem and matches any word that starts with it (`biztonság*` → *biztonsági*). Any other term matches a whole word, optionally followed by a hyphenated suffix (`SQL` → *SQL-t*, *Linux-ot*). A space inside a term matches any run of whitespace. Word boundaries are `(?<!\w)` / `(?!\w)`, so `c++` and `.net` work. Escape everything except the trailing `*`.

*User contribution (learning mode): `term_pattern` is the 5–10 line heart of this task. Have the user write it from the rules and the test table below.*

- [ ] **Step 1: Write the failing tests:**
  ```python
  @pytest.mark.parametrize("text, term, found", [
      ("Linux rendszergazda", "linux", True),
      ("Linuxos tapasztalat", "linux", False),
      ("Linuxos tapasztalat", "linux*", True),
      ("SQL-t ismered", "sql", True),
      ("MSSQL adatbázis", "sql", False),
      ("IT support", "it", True),
      ("Bitbucket", "it", False),
      ("Vezető rendszergazda", "vezető", True),
      ("B kategóriás vezetői engedély", "vezető", False),
      ("SENIOR developer", "senior", True),
      ("C++ fejlesztő", "c++", True),
      ("help   desk munkatárs", "help desk", True),
      ("hálózatüzemeltető", "hálózat*", True),
      ("halozat", "hálózat*", False),
  ])
  def test_term_matching(text, term, found):
  def test_unless_blanks_false_friend():   # find_terms("Biztonsági őr", ["biztonság*"], unless=["biztonsági őr*", "vagyonőr*"]) == []
  def test_unless_keeps_real_match():      # "IT biztonsági szakértő" → ["biztonság"]
  def test_order_and_no_repeats():
  ```
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit.** `git commit -m "feat: whole-word and stem keyword matching for Hungarian text"`

---

### Task 9: Preferences: file format, storage, example profile

**Files:**
- Create: `src/job_finder/rank/prefs.py`, `src/job_finder/db/migrations/0003_preferences.sql`, `src/job_finder/db/preferences.py`, `src/job_finder/examples/__init__.py`, `src/job_finder/examples/it_support_preferences.toml`, `tests/test_prefs.py`
- Modify: `src/job_finder/cli.py` (`init --example` also loads the example preferences when the profile has none)

**Interfaces:**
- Produces:
  ```python
  Action = Literal["hide", "push_down", "boost"]
  Group = Literal["location", "experience", "language", "job_type", "category", "skill", "salary", "other"]
  TextField = Literal["title", "company", "categories", "tags", "card", "description",
                      "skills_required", "skills_preferred", "key_tasks", "job_type"]
  FactField = Literal["min_years_experience", "entry_level_ok", "student_job", "education_required",
                      "education_preferred", "work_mode", "salary_shown"]
  CARD_FIELDS: frozenset[TextField] = frozenset({"title", "company", "categories"})
  @dataclass(frozen=True)
  class Keywords:  terms: tuple[str, ...]; fields: tuple[TextField, ...]; unless: tuple[str, ...] = (); per_term: bool = False
  @dataclass(frozen=True)
  class FieldCheck: field: FactField; op: Literal["==", "!=", ">=", "<=", "in"]; value: str | int | bool | tuple[str, ...]
  @dataclass(frozen=True)
  class Languages: allowed: tuple[str, ...]; required_only: bool = True
  @dataclass(frozen=True)
  class Area: settlements: tuple[str, ...] = (); counties: tuple[str, ...] = (); include_remote: bool = True
  Match = Keywords | FieldCheck | Languages | Area
  @dataclass(frozen=True)
  class Preference:
      label: str; group: Group; match: Match; action: Action; weight: int
      negate: bool = False; on_card: bool = False; enabled: bool = True; id: int | None = None
  class PreferenceError(ValueError): ...
  def parse_preferences(data: Mapping[str, Any]) -> list[Preference]
  def load_preferences_file(path: Path | Traversable) -> list[Preference]
  def match_to_json(match: Match) -> str
  def match_from_json(text: str) -> Match
  # db/preferences.py
  def replace_preferences(conn, profile_id: int, prefs: Sequence[Preference]) -> int
  def list_preferences(conn, profile_id: int, *, enabled_only: bool = False) -> list[Preference]   # ordered by position
  def set_enabled(conn, pref_id: int, enabled: bool) -> bool
  def example_preferences() -> list[Preference]   # loads the packaged TOML via importlib.resources
  ```

**TOML format.** The match kind is the one key family present. Exactly one kind is allowed.
```toml
[[preference]]
label = "senior title"
group = "experience"
action = "hide"
on_card = true
keywords = ["senior", "szenior", "lead", "vezető", "manager"]
in = ["title"]

[[preference]]
label = "my skills"
group = "skill"
action = "boost"
weight = 2
per_term = true
keywords = ["linux", "python", "bash", "sql", "windows", "hardver*", "helpdesk", "jegykezel*", "hálózat*", "dns", "azure", "biztonság*", "siem"]
unless = ["biztonsági őr*", "vagyonőr*"]
in = ["title", "description", "skills_required", "skills_preferred", "tags"]

[[preference]]
label = "3+ years required"
group = "experience"
action = "hide"
field = "min_years_experience"
op = ">="
value = 3

[[preference]]
label = "outside Budapest and Pest"
group = "location"
action = "hide"
negate = true
area_settlements = ["Budapest"]
area_counties = ["Budapest", "Pest"]
include_remote = true

[[preference]]
label = "other language required"
group = "language"
action = "hide"
languages_allowed = ["hungarian", "english"]
```
Keys: `label` (required, unique), `group` (required), `action` (required), `weight` (int ≥ 0; default 1, ignored for hide), `negate`, `on_card`, `enabled`. Keyword kind: `keywords` + `in` (required) + `unless` + `per_term`. Field kind: `field` + `op` + `value`. Language kind: `languages_allowed` + `required_only`. Area kind: `area_settlements` / `area_counties` + `include_remote`. Validation errors name the preference: `preference 3 ('senior title'): unknown key 'titel'`. `on_card = true` requires `action = "hide"`, a keyword kind and `in ⊆ CARD_FIELDS`. `parse_preferences` raises on the **first** error, before anything is written.

**Example file:** the brief's rules (docs/brief.md "Filter rules and scoring"), expressed as above:
- hide: senior title (on_card); student job (keywords "diákmunka", "gyakornok*", "iskolaszövetkezet*" in title/description, on_card on a title-only twin); a field check `student_job == true`; assembly line/warehouse/sales/accounting (`"összeszerelő*"`, `"betanított"`, `"raktár*"`, `"értékesít*"`, `"könyvel*"` in title/categories, on_card); 3+ years; outside Budapest+Pest (remote ok); other language required.
- boost: my skills (per_term, weight 2); entry level (`entry_level_ok == true`, weight 3, plus keywords "pályakezdő", "junior", "nem kell tapasztalat" in title/card, weight 3); salary shown (`salary_shown == true`, weight 1).
- push_down: degree required (`education_required == "degree"`, weight 3); vocational qualification required (`education_required == "vocational"`, weight 2); other language mentioned (`languages_allowed` hungarian/english, `required_only = false`, weight 1).

*User contribution: the example weights are a judgement call. The user may tune them before committing.*

`0003_preferences.sql`:
```sql
CREATE TABLE preferences (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    label TEXT NOT NULL,
    pref_group TEXT NOT NULL,
    match TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('hide', 'push_down', 'boost')),
    weight INTEGER NOT NULL DEFAULT 1 CHECK (weight >= 0),
    negate INTEGER NOT NULL DEFAULT 0,
    on_card INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    UNIQUE (profile_id, label)
)
```
`match` JSON is `{"kind": "keywords" | "field" | "languages" | "area", ...fields}`.

- [ ] **Step 1: Write the failing tests:**
  ```python
  def test_parse_keywords_preference():            # senior example → Keywords(terms=(...), fields=("title",)), on_card True
  def test_parse_each_match_kind():                # field / languages / area examples
  def test_unknown_key_rejected_with_label():      # message == "preference 1 ('senior title'): unknown key 'titel'"
  def test_two_match_kinds_rejected():
  def test_no_match_kind_rejected():
  def test_on_card_requires_card_fields_and_hide():
  def test_unknown_text_field_rejected():
  def test_duplicate_label_rejected():
  def test_match_json_round_trip():                # every kind
  def test_example_file_parses():                  # example_preferences() non-empty, labels unique
  def test_replace_and_list_keep_order():
  def test_import_invalid_file_leaves_db_unchanged():
  def test_set_enabled():
  def test_init_example_loads_preferences_once():  # CLI: running `init --example` twice → same count
  ```
- [ ] **Step 2–4:** fail → implement → pass (the `test_db.py` user_version assertion becomes 3).
- [ ] **Step 5: Commit.** `git commit -m "feat: preferences file format, storage and example profile"`

---

### Task 10: Ranker

**Files:**
- Create: `src/job_finder/rank/ranker.py`, `tests/test_ranker.py`

**Interfaces:**
- Consumes: `Facts`, `card_facts` (T5), `find_terms` (T8), `Preference` + match kinds (T9).
- Produces:
  ```python
  @dataclass(frozen=True)
  class JobView:
      posting_id: int
      title: str
      company: str | None
      categories: tuple[str, ...]
      tags: tuple[str, ...]
      card_text: str              # requirements + experience + employment + salary, " · "-joined
      salary_text: str | None
      description: str | None     # posting_details.text
      facts: Facts
      facts_source: Literal["ai", "card"]
  def job_view(posting: Mapping[str, Any], detail_text: str | None, facts: Facts | None) -> JobView
      # posting = a postings row; its categories/tags/requirements/employment columns are JSON text
  @dataclass(frozen=True)
  class Reason:
      action: Action
      points: int                 # signed contribution: +w boost, -w push_down, 0 hide
      text: str                   # label, plus ": " + found terms/languages for keyword and language kinds
      def __str__(self) -> str    # "+4 my skills: linux, sql" / "-3 degree required" / "✕ senior title"
  @dataclass(frozen=True)
  class Ranking:
      score: int
      hidden: bool
      reasons: tuple[Reason, ...]  # hides first, then by |points| desc
  def rank(job: JobView, prefs: Sequence[Preference]) -> Ranking
  def card_hidden(job: JobView, prefs: Sequence[Preference]) -> Reason | None   # only enabled on_card prefs
  ```

The match semantics are tri-state: each kind returns `True`, `False` or `None` (unknown), and `negate` flips only `True` and `False`. Only `True` contributes.
- **Keywords**: `find_terms` over the joined texts of `fields` (`categories`, `tags` and the skills lists are joined with newlines; `description` is `None` → skipped). Points = `weight × len(found)` if `per_term`, else `weight`. If no field had any text → `None`.
- **FieldCheck**: compares against `facts.<field>`. `salary_shown` = `facts.salary_min_huf is not None or job.salary_text is not None`. A fact that is `None` (or `"unknown"` for the Literal fields) gives `None`. `in` means the value is in the tuple.
- **Languages**: the languages in `facts.languages` (only those with `required=True` if `required_only`) whose name is not in `allowed`. Some found → `True`, with the names in the reason. None found → `False`.
- **Area**: `None` if `facts.places` is empty and `work_mode` is `"unknown"`. `True` if any place's settlement or county casefold-equals a listed one, or if `include_remote` and `work_mode == "remote"`. Otherwise `False`.

`score` = sum of boost points − push_down points, computed even when the job is hidden. `hidden` = any hide matched. Disabled preferences are skipped.

- [ ] **Step 1: Write the failing tests** (build `Facts` with a small helper `facts(**overrides)`):
  ```python
  def test_score_sums_weights_and_lists_reasons():      # skills per_term w2 finds linux, sql; entry_level w3 → score 7; [str(r) for r in reasons] == ["+4 my skills: linux, sql", "+3 entry level"]
  def test_preferred_degree_is_not_required_degree():   # education_required "secondary", preferred "degree"; push_down education_required == "degree" → score 0, no reasons
  def test_security_guard_not_security_skill():         # title "Biztonsági őr" → no reason; title "IT biztonsági szakértő" → "+2 my skills: biztonság"
  def test_required_german_hides_but_preferred_german_only_pushes_down():
  def test_hide_keeps_score_and_reason():               # hidden True, reasons[0] str "✕ senior title", score still includes boosts
  def test_unknown_location_not_hidden_by_negated_area():
  def test_remote_outside_area_kept():
  def test_card_fallback_without_extraction():          # job_view(posting with experience "3-5 év tapasztalat", None, None) + hide min_years >= 3 → hidden; facts_source "card"
  def test_disabled_preference_ignored():
  def test_card_hidden_uses_only_on_card_prefs():
  def test_example_profile_on_sample_jobs():            # example_preferences() against 3 invented jobs: helpdesk junior Budapest → visible, positive; "Senior DevOps" → hidden; "Raktári munkatárs" → hidden
  ```
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit.** `git commit -m "feat: preference ranker with visible reasons"`

---

### Task 11: Card-stage hide before fetching ads

**Files:**
- Modify: `src/job_finder/enrich.py`, `src/job_finder/cli.py`
- Test: `tests/test_enrich.py`

**Interfaces:**
- Consumes: `card_hidden`, `job_view` (T10), `list_preferences` (T9), `pending_details` rows (T2).
- Produces: `fetch_details(..., prefs: Sequence[Preference] = ())` and `run_enrich(..., prefs: Sequence[Preference] = ())`. A pending ad hidden by `card_hidden(job_view(row, None, None), prefs)` is not fetched, and counts toward `DetailStats.skipped_card`. No row is written, so disabling the preference makes the ad pending again.

The CLI passes `list_preferences(conn, profile_id, enabled_only=True)` for the default profile. `collect` prints `skipped by card rules: {n}`.

- [ ] **Step 1: Write the failing tests:**
  ```python
  def test_card_hidden_ad_not_fetched():            # title "Senior rendszergazda" + on_card senior pref → 0 fetch calls, skipped_card 1
  def test_disabling_pref_makes_ad_pending_again():
  def test_non_card_prefs_do_not_block_fetch():     # a hide pref on description → still fetched
  ```
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit.** `git commit -m "feat: skip ad fetch for jobs hidden by card rules"`

---

### Task 12: `ranked` and `prefs` commands

**Files:**
- Modify: `src/job_finder/db/postings.py`, `src/job_finder/cli.py`, `README.md`, `CLAUDE.md`
- Test: `tests/test_cli.py`, `tests/test_db.py`

**Interfaces:**
- Consumes: `rank`, `job_view` (T10), `latest_facts`, `get_detail`, preferences db (T9).
- Produces:
  ```python
  # db/postings.py
  def active_postings(conn, *, seen_since: date, today: date) -> list[sqlite3.Row]
      # duplicate_of IS NULL, closed_at IS NULL, last_seen >= seen_since, and (no detail or valid_through IS NULL or valid_through >= today)
  ```

**CLI:**
- `ranked [--hidden] [--limit 30] [--days 7]`: rank every active posting (`seen_since = today - days`). By default, show the visible ones by score desc, then `first_seen` desc. `--hidden` shows only hidden ones, with their hide reasons first. Each entry:
  ```
    +7  #123  IT Ügyfélszolgálati munkatárs - MVM Informatika Zrt. · Budapest · posted 2026-10-15
            +4 my skills: linux, sql · +3 entry level            [facts: ai]
            https://www.profession.hu/allas/...
  ```
  The footer is `{visible} shown, {hidden} hidden (job-finder ranked --hidden)`. With no preferences, print `No preferences yet. Import some with: job-finder prefs import <file.toml>  (example: src/job_finder/examples/it_support_preferences.toml)` and list jobs unranked.
- `prefs list`: id, enabled, action, weight, group, label, one line each.
- `prefs import FILE`: `load_preferences_file`, then `replace_preferences`. Prints `Imported N preferences (replaced M).`. A `PreferenceError` becomes a `UsageError` and the DB is unchanged.
- `prefs enable ID` / `prefs disable ID`: unknown id → `UsageError`.
- `show ID` additionally prints the ranking with its reasons.

- [ ] **Step 1: Write the failing tests.** `test_active_postings_excludes_closed_duplicate_expired_and_old`; CLI: `test_ranked_orders_by_score_and_prints_reasons`, `test_ranked_hidden_lists_hide_reason`, `test_ranked_without_prefs_hints_import`, `test_prefs_import_list_disable`, `test_prefs_import_bad_file_exit_2_db_unchanged`.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Docs.** README: a "Preferences and ranking" section (the TOML format with one example of each kind, the actions, `on_card`, word forms with `*`, `unless`, the commands). Remove "Saved searches are keywords only" from the limitations only if it no longer holds; it still does. Add a limitation: "Distance-based location and the category list from the design are not built yet." Update CLAUDE.md status to "Phases 1–6" and the architecture lines for `rank/`.
- [ ] **Step 6: Commit.** `git commit -m "feat: ranked and prefs commands"`
- [ ] **Step 7: Live check (user).** `uv run job-finder init --example`, `uv run job-finder ranked`, `uv run job-finder ranked --hidden`. Read the reasons of the top 10 and the hidden 10. For each job that is wrongly ranked, decide whether the rule or the facts are wrong, adjust the TOML, and run `prefs import` again.

---

## Not in this plan (deliberately)

- `locations` gazetteer with coordinates and distance-from-point preferences (spec §6/§7). Needs a settlement dataset. Area-by-settlement/county covers the brief's rule. A later plan adds the dataset and an `Area.within_km` kind.
- `categories` + `source_category_map` (spec §6). Category preferences match profession.hu's own category text through `in = ["categories"]` until a second source makes a shared list worth having.
- `decisions` (swipe), web app, CV tailoring, application tracking: phases 7–9.

## Self-review notes

- Spec coverage: §9 phase 5 (detail fetch → T1, T2, T4; AI extractor → T5, T6; in the daily run → T7). Phase 6 (preferences → T9; ranker → T10; seeded from the brief → T9 example file; CLI ranked output with reasons → T12). §5 card filter before detail fetch → T11. §6 `posting_details`, `extractions` (model + prompt version, re-runnable) → T2/T6; `preferences` with group/match/action/weight/enabled → T9; derived ranking → T10/T12 (computed on read); hidden pile → `ranked --hidden`. §7 facts first, card fallback → T5 `card_facts` + T10 `job_view`; whole-word + inflection → T8; hard-hide only for marked card-safe prefs → T9 `on_card` validation + T11; plain sum, reasons → T10. §8 extractor: Haiku, strict JSON schema, retry once, then fail and fall back to card fields → T6/T10; token usage in DB → T6 `ai_calls` + T7 `usage`. §11 reposts → T3; work mode split from place → T5 (`work_mode` + `places`, card fallback splits on `•`). §12 "előny vs elvárás" and "biztonsági őr" ranker tests → T10; extractor tests with recorded responses → T6 fixtures.
- Health: the anti-goal "silent failure" extends to ad pages and the AI step via `evaluate_enrich` (T7).
