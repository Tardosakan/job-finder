# Skill Matching Despite Glued Ad Text: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Recover the keyword matches that profession.hu's glued ad text hides ("feldolgozásaFirst level support"), without fetching any page again.

**Architecture:** No schema change, no AI call. Two levers, both in the ranker's text lookup:
1. Keyword rules can already search the AI's lists (`in = ["skills_required", "skills_preferred", "key_tasks"]`), and the example "my skills" rule already does.
2. New: the ranker matches the description twice, as stored and with the glue split ("feldolgozása⏎First"), and takes the union. The union keeps CamelCase product names ("PowerShell", "SharePoint") matchable.

**Tech Stack:** As before; `re` only.

**Spec:** `docs/design.md` §7 (keyword preferences, whole-word matching). Follow-up to `docs/plan-prompt-v2.md`. The cause was found there: the JSON-LD `description` on profession.hu drops list separators, while the visible page keeps them.

## Measured on the user's 100 ads (2026-10-18, "my skills" rule, prompt v4 facts)

| | term matches |
|---|---|
| hidden in the description by glued text | 16 |
| already found through `skills_required` / `skills_preferred` | 10 |
| **still lost**, found only once the glue is split | **6** (e.g. #4 helpdesk, #15 sql, #77 biztonság + hardver, #89 hálózat) |

## Global Constraints

- The constraints of `docs/plan-phase-5-6.md` apply. No network, no AI calls, no migration.
- Stored ad text is never changed: un-gluing happens only at match time.
- A term that matches today must still match: the stored text stays one of the two views.

## Review Focus

1. **CamelCase names** ("PowerShell", "SharePoint", "JavaScript") still match their one-word term, and also a split term ("power shell") only if the user wrote that. → `test_camelcase_product_still_matches`.
2. **No double counting:** a term found in both views counts once for `per_term` rules. → `test_unglued_view_does_not_double_count`.
3. **`unless` blanks false friends in both views** ("biztonsági őr" glued to the next item). → `test_unless_applies_to_unglued_view`.
4. **Abbreviations are not split:** "MSSQL" and "SQLServer" have no lowercase→Uppercase join inside the uppercase run, so `sql` still does not hit "MSSQL". → existing Task 8 table, plus `test_uppercase_runs_not_split`.

---

### Task 1: Un-glued second view of the description

**Files:** Modify `src/job_finder/rank/match.py`, `src/job_finder/rank/ranker.py`. Test `tests/test_match.py`, `tests/test_ranker.py`.

**Interfaces:**
- Produces: `def unglue(text: str) -> str` in `rank/match.py`. It inserts a line break where a lowercase letter, or one of `.;:!?)`, is directly followed by an uppercase letter and a lowercase one (Hungarian accents included): `"feldolgozásaFirst"` → `"feldolgozása\nFirst"`, `"végzettség.Angol"` → `"végzettség.\nAngol"`.
- `ranker._text(job, "description")` returns `text + "\n" + unglue(text)` when they differ. `find_terms` already de-duplicates, so per-term counts stay right.

- [ ] **Step 1: Failing tests:**
  ```python
  def test_unglue_splits_glued_list_items():      # "feldolgozásaFirst level supportSzükség" → 3 lines
  def test_uppercase_runs_not_split():            # unglue("MSSQL és SQLServer") == "MSSQL és SQLServer"
  def test_camelcase_product_still_matches():     # job description "PowerShell scriptek" + term "powershell" → found
  def test_glued_skill_found_in_description():    # description "feldolgozásaHelpdesk támogatás", term "helpdesk" → +weight
  def test_unglued_view_does_not_double_count():  # per_term rule, "Linux" appears in both views → counted once
  def test_unless_applies_to_unglued_view():      # "…kezeléseBiztonsági őr" with unless "biztonsági őr*" → no biztonság match
  ```
- [ ] **Step 2–4:** fail → implement → pass; full suite, ruff, pyright.
- [ ] **Step 5: Commit.** `git commit -m "feat: match keywords in glued ad text too"`

### Task 2: Check on real data, and which fields to search

- [ ] **Step 1:** Re-run the measurement above. Expect "still lost" to drop to 0, and a few matches newly found anywhere else.
- [ ] **Step 2:** Measure whether adding `key_tasks` to the "my skills" `in` list finds more correct matches. If it clearly helps, add it to the example file and suggest it for `my-preferences.toml`; the user decides on their own file.
- [ ] **Step 3:** Compare `ranked` before and after. `uv run python local/fact_checks.py` must still pass 8/8; facts are untouched, so this is a sanity check.
- [ ] **Step 4:** README: one line under "Preferences and ranking" saying keyword rules also see list items that the site glues together. Commit.

## Not in this plan

- Reading the visible ad body instead of the JSON-LD description (clean `<li>` items, but layouts differ per employer template): deferred by the user.
