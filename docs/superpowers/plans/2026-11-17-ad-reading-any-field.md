# Reading ads in any field — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Part 3c of the iPhone design: the AI reads an accountant's, a nurse's or a
driver's ad as well as an IT one (roadmap §8 "Not tech-specific" items 1 and 2).

**Architecture:** The prompt (`extract/ai.py`) loses its IT-only examples and its
"Hungarian job site" framing; the facts schema (`extract/facts.py`) says "skills, tools,
methods" and gains `qualifications_required` / `qualifications_preferred` (certificates,
licences). Facts are stored as JSON (`extractions.facts`), so the new lists default to
`[]` and old rows still load: no migration. The detail's Requirements, the CV maker's
"has a requirement" check and the preference text fields learn the new lists.
`PROMPT_VERSION` goes to `extract-v7`, so the next run re-reads.

**Tech Stack:** pydantic, the Anthropic SDK (structured output), pytest.

**Spec:** `docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`, Part 3c;
`docs/roadmap.md` §8 "Not tech-specific".

## Global Constraints

- Real ads never go into the repo: tests use made-up ad texts.
- A prompt change bumps `PROMPT_VERSION`; then (the author, on the Asus) `job-finder
  enrich --limit 200` and `uv run python local/fact_checks.py`, plus a check per fix.
- Every word in both catalogues (`strings/en.toml`, `hu.toml`, same keys).
- The five checks before every commit.

## Review Focus

1. A facts row stored before v7 (no qualification keys) loads, shows and ranks as before.
2. A driving licence ("B kategóriás jogosítvány") lands in qualifications, not skills.
3. An English ATS ad from an international employer: the prompt no longer calls it a
   Hungarian job-site ad, and `job_type` stays Hungarian words (the role families and the
   feed depend on it).
4. Card-text preferences that match `skills_required` today still match the same ads
   (the new lists add text fields, they take none away).
5. An ad whose only requirement is a licence counts as "has a requirement" for the CV maker.

---

### Task 1: The prompt and the schema

**Files:** `src/job_finder/extract/ai.py`, `src/job_finder/extract/facts.py`; tests
`tests/test_extract_ai.py`, `tests/test_facts.py`.

**Interfaces (produces):** `Facts.qualifications_required: list[str] = []`,
`Facts.qualifications_preferred: list[str] = []`; `PROMPT_VERSION = "extract-v7"`.

Prompt changes (exact copy):
- First line: "You read one job ad (from a job site, a job-alert email or an employer's
  careers page) and record facts about it in the given JSON schema. Ads are usually in
  Hungarian, sometimes in English."
- Skills rule: "Skills are short names of skills, tools and methods as written in the ad,
  from any field (e.g. \"Excel\", \"SAP\", \"könyvelés\", \"Linux\", \"betegápolás\")."
- New rule: "Qualifications are certificates, licences and professional titles the ad
  names (e.g. \"B kategóriás jogosítvány\", \"mérlegképes könyvelő\", \"ACCA\",
  \"targoncavezetői engedély\"). Keep them out of skills. Required and preferred follow
  the same split as skills."
- job_type rule: "1-4 Hungarian words, e.g. \"rendszergazda\", \"bérszámfejtő\",
  \"ápoló\", \"raktári munkatárs\". Hungarian even when the ad is in English."

Schema descriptions: `skills_required` "Required skills, tools and methods, short names as
written."; `skills_preferred` "Skills, tools and methods that are only an advantage.";
`qualifications_required` "Required certificates, licences, professional titles.";
`qualifications_preferred` "Certificates, licences, titles that are only an advantage."

- [ ] **Step 1: Failing tests.** `test_prompt_examples_span_fields` (the prompt names
  "könyvelés", "ápoló" and "jogosítvány"; it no longer says "Hungarian job site" or
  "Active Directory"); `test_prompt_version_is_v7`; `test_old_facts_load_without_
  qualifications` (a v6-shaped JSON → both lists `[]`); `test_schema_has_qualifications`
  (the JSON schema sent to the model lists both, as arrays of strings, in `required` like
  the other fields if the schema builder requires every field).
- [ ] **Step 2:** Run them; they fail.
- [ ] **Step 3:** Change the prompt and the schema as above.
- [ ] **Step 4:** Tests pass (fix any test pinning v6 or the old wording); the five checks.
- [ ] **Step 5:** Commit `feat: the ad reader speaks for any field (prompt v7, qualifications)`.

### Task 2: Where the new facts show and count

**Files:** `src/job_finder/web/display.py` (`_requirements`), `src/job_finder/cv/ad.py`
(`_has_requirement`), `src/job_finder/rank/prefs.py` (`TextField`),
`src/job_finder/rank/ranker.py` (the text-field table), both catalogues; tests
`tests/test_display.py`, `tests/test_cv_ad.py`, `tests/test_ranker.py`.

Strings: `requirements.qualifications` "Qualifications" (HU "Képesítések").

- [ ] **Step 1: Failing tests.** `test_requirements_show_qualifications` (facts with
  `qualifications_required=["B kategóriás jogosítvány"]` → a "Qualifications" line after
  Skills; none → no line); `test_licence_alone_is_a_requirement` (`ad_problem` is not
  `ad_vague` for an ad with key tasks and only a qualification); `test_text_pref_matches_
  qualifications` (a preference on `qualifications_required` containing "jogosítvány"
  matches that ad).
- [ ] **Step 2:** Run them; they fail.
- [ ] **Step 3:** Add the line (required ones only, as Skills), the check, and the two
  `TextField` names with their ranker getters (`"\n".join(...)`).
- [ ] **Step 4:** Tests pass; the five checks.
- [ ] **Step 5:** Commit `feat: qualifications in the detail, the CV check and the filters`.

### Task 3: Docs, and the author's re-read

**Files:** `docs/roadmap.md` §8 "Not tech-specific" (items 1 and 2 done, item 3 covered
by the Filters form from the CV), the plan's log.

- [ ] **Step 1:** Mark items 1–2 done with the date and this plan's link.
- [ ] **Step 2:** Commit `docs: reading ads in any field done`.

**The author, after the deploy (Asus):** add one non-IT keyword in My searches (e.g.
"könyvelő") so the next run brings such ads; then `job-finder enrich --limit 200`,
`uv run python local/fact_checks.py`, and add checks for two non-IT ads (a licence in
qualifications, a non-IT skill). The re-read costs about $0.06–0.12.
