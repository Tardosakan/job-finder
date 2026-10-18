# Extraction Prompt v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the AI extractor the ad page's own structured data (address with county, experience band, education, card location), so the facts stop missing what the ad text leaves out, then re-read every ad with the new prompt.

**Architecture:** The extractor input becomes an `AdInput` (title, ad text, labelled page data). `enrich` builds it from the posting row and its stored JSON-LD fields, and `user_message()` renders it. `PROMPT_VERSION` moves to `extract-v2`, so every read ad becomes pending again. The v1 rows stay, and the newest `ok` row wins. The ranker's gap-filling (place, work mode, years, entry level from the card) stays as a safety net.

**Tech Stack:** As phases 5–6. No new dependencies, no migration.

**Spec:** `docs/design.md` §8 (extractor; "exact prompt wording" is the builder's call per §10). Follow-up from the phase 5–6 final review.

## Why (evidence from the first 100 real extractions, v1)

- **No place:** 43 of 100 had `places = []`, because the ad text never names the town. The JSON-LD `addressLocality`/`addressRegion` ("Budaörs" / "Pest megye") is on every ad page.
- **Entry level lost:** "Pályakezdő" is on the card but was not in the AI input, so `entry_level_ok` was False unless the text repeated it.
- **#67 Szekszárd:** the AI listed Budapest *and* Szekszárd. The page address says Szekszárd only (Budapest is likely the company's seat).

## Global Constraints

- All Global Constraints of `docs/plan-phase-5-6.md` apply: model `claude-haiku-5-5`, `effort: "low"`, strict JSON schema, no `temperature`/`thinking`, no personal data sent, tests never touch the network.
- Only the ad's public fields go to the API: title, ad text, JSON-LD fields already stored in `posting_details.structured`, and the card's location, experience and requirements.
- Re-reading is paid. ~100 ads at about $0.0006–0.0008 each, under $0.10 in total, within one `enrich` run (cap 150).

## Review Focus

1. **An ad with no stored JSON-LD fields** (`structured = '{}'`) still gets a valid message: page lines from the card only, or no page block. → `test_user_message_without_page_data`.
2. **Messy JSON-LD values**: `employmentType` of `", Alkalmazotti jogviszony"` (leading comma, seen live), and empty strings, are cleaned or skipped. → `test_page_lines_clean_values`.
3. **v2 failing for one ad** leaves its v1 facts in use. `latest_facts` takes the newest `ok` row of any version. → `test_v1_facts_kept_when_v2_fails`.

---

### Task 1: Page data in the extractor input, prompt v2

**Files:**
- Modify: `src/job_finder/extract/ai.py`, `src/job_finder/enrich.py`, `src/job_finder/db/extractions.py`
- Test: `tests/test_extract_ai.py`, `tests/test_extract_run.py`

**Interfaces:**
- Produces:
  ```python
  # extract/ai.py
  PROMPT_VERSION = "extract-v2"
  @dataclass(frozen=True)
  class AdInput:
      title: str
      text: str
      page: tuple[tuple[str, str], ...] = ()   # (label, value), only non-empty values
  def user_message(ad: AdInput) -> str
  class FactExtractor(Protocol):  # extract(self, ad: AdInput) -> tuple[Facts, Usage]
  # enrich.py
  def ad_input(row: sqlite3.Row | Mapping[str, Any]) -> AdInput   # from a pending_extractions row
  # db/extractions.py: pending_extractions rows add structured, location, experience, requirements
  ```

**Page lines, in this order, each only if non-empty:**

| Label | Value |
|---|---|
| `Location` | `addressLocality`, plus ` (addressRegion)` when present |
| `Card location` | `postings.location` (carries "Hibrid" / "Távmunka") |
| `Experience` | JSON-LD `experienceRequirements`, else `postings.experience` |
| `Card requirements` | `postings.requirements` joined with ` · ` |
| `Education` | `educationRequirements` |
| `Category` | `occupationalCategory` |
| `Employment` | `employmentType`, stripped of leading/trailing `,` and spaces |

`user_message` (exact):
```
Cím: {title}

Page data (the job site's own fields):
- {label}: {value}
...

Ad text:
{text}
```
Without page lines, the "Page data" block is left out: `Cím: {title}\n\nAd text:\n{text}`.

**SYSTEM_PROMPT additions** (the wording is the builder's call): the page data block is the site's structured data. Use it for places (settlement and county), work mode and the experience band when the ad text does not say otherwise; the ad text decides required vs preferred. Card requirements are requirements. Places are where the work is done, not the company's seat. Counties are written without "megye"/"vármegye".

- [ ] **Step 1: Write the failing tests:**
  ```python
  def test_user_message_lists_page_data():      # exact string for an AdInput with 3 page lines
  def test_user_message_without_page_data():    # exact "Cím: X\n\nAd text:\nY"
  def test_request_shape():                      # (update) messages[0].content == user_message(ad); PROMPT_VERSION "extract-v2"
  def test_page_lines_clean_values():            # ad_input(row): employmentType ", Alkalmazotti jogviszony" → "Alkalmazotti jogviszony"; empty JSON-LD values skipped; Location "Budaörs (Pest megye)"
  def test_ad_input_falls_back_to_card_experience():   # structured "{}" → Experience from postings.experience
  def test_extract_pending_passes_page_data():   # ScriptedExtractor records AdInput; its page has ("Location", "Budaörs (Pest megye)")
  def test_v1_facts_kept_when_v2_fails():        # ok v1 row, then v2 invalid twice → latest_facts == v1 facts
  ```
- [ ] **Step 2: Run to verify fail.** `uv run pytest tests/test_extract_ai.py tests/test_extract_run.py -q`
- [ ] **Step 3: Implement** `AdInput`, `user_message`, `ad_input`, the extended `pending_extractions` and the v2 system prompt.
- [ ] **Step 4: Run to verify pass**, plus the full suite, ruff and pyright.
- [ ] **Step 5: Commit.** `git commit -m "feat: extraction prompt v2 with the ad page's structured data"`

### Task 2: Re-read all ads and compare (live, paid)

- [ ] **Step 1:** Back up the DB to `job-finder-backup-v1.db` (SQLite backup API).
- [ ] **Step 2:** `uv run job-finder enrich --limit 200`. Expect about 100 AI reads, ≈ $0.06–0.08, and `ok` or a warning.
- [ ] **Step 3:** Compare v1 and v2 for the same postings: empty places, `entry_level_ok`, education required/preferred, counties with a suffix, and #67's places. Then run `ranked` (shown/hidden counts and top 10) before and after.
- [ ] **Step 4:** README: mention that a `PROMPT_VERSION` change re-reads every ad on the next `enrich`, and roughly what that costs. Commit.
