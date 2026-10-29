# Android step 14: job types edited in the app (in-app Filters) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement
> this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** on the app's Filters screen, the author removes a job type (✕ on its chip) or
types a new one; the server saves the list, and the next morning run reads the ads with it.
From the author's phone list (`docs/roadmap.md` §8, item 9).

**Architecture:** one new JSON POST on the server that rewrites the account's
`role_families` rule; the app's Filters screen gets editable chips. No migration (the list
lives in `preferences.match` as now), no new library. The re-read needs nothing new: a new
list gives a new `prompt_version_for()`, so the next `enrich` re-reads the open jobs
(`examples/it_support_preferences.toml`: "Editing the list re-reads open jobs").

## The author's answers (2026-10-29)

- An option in the Filters tab to change the job types; "for now I just want the feature".
  It takes effect at the next morning run. Job types only: the other rules' on/off
  switches wait for a later plan.
- Said to the author: job types don't change what is collected (the saved searches do),
  only how the feed ranks it.

## Claude's calls

1. **Own words, not a catalogue:** chips for the current types, ✕ removes one, a text field
   and "Add" add one (the app stays field-neutral, `docs/design.md`).
2. **Each change saves at once** (no Save button). The app sends the **whole list**, so a
   repeat is harmless. Many edits in one day still cost **one** re-read: it happens at the
   morning run.
3. **The last type can't be removed** (its ✕ is disabled): `role_families` must not be
   empty (`rank/prefs.py`). There is no Add with an empty field.
4. **The answer is the fresh `FiltersOut`**, so the screen shows the saved list and the new
   hide counts with no second GET.
5. **No `role_families` rule** (an account that imported a file without one): **409**, and
   the app shows the read-only screen as now (no chips to edit).
6. **The web's Filters page stays read-only** (no web-only polish, roadmap §8 item 5.1).
7. **`job-finder prefs import` still replaces everything**, the app's job types too. The
   CLI help and `docs/usage.md` say so.
8. **Between the save and the morning run:** a job read with a removed type stops getting
   its boost at once (an old read is neutral, `_role_family()`); a new type matches nothing
   until the re-read. A line under the chips says "Changes apply from the next morning
   run."

---

### Task 1: `clean_families()` (planned as your function; Claude wrote it, the author asked)

**Files:** `src/job_finder/rank/prefs.py`, `tests/test_prefs.py`.

Claude writes the signature, docstring and tests; the author writes the body.

```python
MAX_FAMILIES = 12
MAX_FAMILY_LENGTH = 60


def clean_families(raw: Sequence[str]) -> tuple[str, ...]:
    """The job types as typed in the app, tidied: spaces trimmed and runs of spaces made
    one, empty ones dropped, a repeat (same words, any case) dropped, keeping the first,
    in the order given. PreferenceError when none is left, more than MAX_FAMILIES, or one
    is longer than MAX_FAMILY_LENGTH."""
```

- [x] **Step 1: Tests** (Claude): `["  IT  support ", "network"]` → `("IT support",
  "network")`; `["network", "Network"]` → `("network",)`; `["", "  "]` → error; 13 names →
  error; a 61-character name → error; order kept.
- [x] **Step 2: The body** (Claude, at the author's request). Run `uv run pytest tests/test_prefs.py`.

### Task 2: saving the list

**Files:** `src/job_finder/db/preferences.py`, `tests/test_prefs.py` (beside the
`set_enabled` tests).

- [x] **Step 1: Tests:** `set_role_families(conn, pid, ("a", "b"))` returns True and
  `list_preferences` gives a `RoleFamilies(("a", "b"))` match at the same position, label
  and weight; another account's rule is untouched; an account with no such rule → False;
  `families_read(conn)` changes, so `prompt_version_for()` does too.
- [x] **Step 2: Implement** `set_role_families()`: find the account's `RoleFamilies` row,
  `UPDATE preferences SET match = ?` with `match_to_json(RoleFamilies(families))`.
- [x] **Step 3: Run** the five checks. **Commit:** `feat: save an account's job types`.

### Task 3: `POST /api/filters/families`

**Files:** `src/job_finder/web/api.py` (`FamiliesIn`), `src/job_finder/web/app.py`,
`src/job_finder/cli.py` (the `prefs import` help), `docs/usage.md`; tests `tests/test_api.py`.

- [x] **Step 1: Tests:** a POST with `{"families": [" network ", "IT support"]}` answers
  200 with `families == ["network", "IT support"]` and the GET then shows the same; an
  empty list → 422 with the error text; no `role_families` rule → 409; another account's
  list unchanged; a form POST and a cross-site POST are refused (as the other POSTs).
- [x] **Step 2: Implement:** `class FamiliesIn(BaseModel): families: list[str]`; the route
  calls `clean_families()` (PreferenceError → 422), `set_role_families()` in `writing()`
  (False → 409), then returns `filters_out(filters_now(...))`.
- [x] **Step 3: Run** the five checks. **Commit:** `feat: POST /api/filters/families`.

### Task 4: the app's editable job types

Repo `job-finder-android`. **Files:** `data/network/FeedApi.kt`, `data/network/FiltersDto.kt`
(`FamiliesIn`), `data/FeedRepository.kt`, `ui/filters/FiltersUiState.kt`,
`ui/filters/FiltersViewModel.kt`, `ui/filters/FiltersScreen.kt`, `ui/filters/FiltersRoute.kt`,
`res/values/strings.xml`; tests `FeedApiTest.kt`, `FeedRepositoryTest.kt`,
`FiltersViewModelTest.kt`, `FiltersScreenTest.kt`.

- [x] **Step 1: Tests:** the API sends `{"families":[...]}` to `api/filters/families`;
  ViewModel: `remove("network")` and `add("help desk")` send the whole new list, show the
  server's answer, keep the old list on a failure with a "Couldn't save" notice, and ignore
  a second change while one saves; a blank `add` does nothing; Screen: one chip per type
  with ✕, the last ✕ disabled, Add disabled while the field is blank, the "next morning
  run" line shown.
- [x] **Step 2: Implement:** `Ready.saving` and `Ready.saveFailed`; `InputChip`s in place of
  the job-type `FactTags`; an `OutlinedTextField` + "Add" (keyboard Done adds too);
  `filters_how_to_change` now covers only the other rules.
- [x] **Step 3: Run** the app checks. **Commit:** `feat: edit job types on the Filters screen`.

### Task 5: on the Asus and the phone

- [x] Deploy the server (2026-10-29: `1402 passed` on the Asus, web and worker
  restarted). Still open: install the app, then: remove a
  type and add one on the phone, check the Asus with `job-finder prefs list`, and after
  the next morning run check that the feed's job-type reasons use the new list.
- [ ] `docs/history.md` entry (rollback targets), roadmap §8 item 9 updated.

## Log

- 2026-10-29, Tasks 1–2: the author asked Claude to write `clean_families()`, so it is
  not on CLAUDE.md's "written by me" list.
- Task 3: `FamiliesIn` sits in `app.py` beside `SettingsIn` (not `api.py`); the 422 is one
  text for every reason ("Give 1 to 12 job types, each at most 60 characters.").
- Task 4: the last chip has no ✕ (rather than a disabled chip); a tap on a chip removes it
  too. A save cancels a load still running (its old list would overwrite the new one). A
  failed save is a red line under the field, not a snackbar. FeedRepositoryTest got no new
  test: `saveFamilies()` is one line, covered by the ViewModel tests through the fake.
