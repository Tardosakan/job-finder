# Android step 2: a screen of made-up jobs — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the app shows a scrolling list of made-up jobs (score, title, company · place,
salary), like the web app's List, with previews in Android Studio. No network yet.

**Architecture:** still no layers: a `Job` data class, a hard-coded `sampleJobs` list, two
composables (`JobRow`, `FeedScreen`) and the score's formatting as plain Kotlin functions
with unit tests. `MainActivity` shows `FeedScreen(sampleJobs)`. In step 3 the list comes
from the API instead, so `Job`'s fields follow what the web's List row shows
(`RowInfo` in `src/job_finder/web/display.py`), cut to the essentials.

**Tech stack:** what step 1 set up (Kotlin 2.4.21, Compose BOM 2026.09.00, Material 3,
JUnit 4); **no new library**.

**Spec:** `docs/plan-android-app.md`, step 2 row ("Compose: composables, `LazyColumn`,
previews; data classes") and decisions 5 and 6.

## Global constraints

- App repo: `C:\Users\laube\projects\job-finder-android` (WSL:
  `/mnt/c/Users/laube/projects/job-finder-android`); its `CLAUDE.md` rules hold (git from
  WSL only, current ways only, checks command).
- Package `io.github.tardosakan.jobfinder`; new code goes in `model/`, `data/` and
  `ui/feed/` subpackages (Google's "by layer" folders, which step 3 fills further).
- Made-up jobs only (no real ads, no real company names): invent names like
  "Minta Kft.", "Példa Zrt.".
- Every text the app itself says goes in `res/values/strings.xml` (the design system's
  "one catalogue" rule), read with `stringResource(R.string.…)`. Job data (titles,
  company names) is data, not strings.
- Scores are signed with a real minus U+2212 (`+7`, `0`, `−4`), as in the web app
  (`display.signed()`). Titles wrap, never truncate (no `maxLines`).
- Colours: the template's Material theme for now (the design system's colours come in
  step 10). Score colour: `primary` for up, `tertiary` for down, `onSurfaceVariant` for 0.
- Decision 6 settled here: the API (step 3) sends the score as a number; the app signs it
  itself with Task 2's functions.
- The checks: `cmd.exe /c gradlew.bat spotlessCheck lintDebug testDebugUnitTest
  assembleDebug` → `BUILD SUCCESSFUL` (read the exit code, see step 1's Log).

## Review focus

1. **Two jobs with the same id**: `LazyColumn` with `key = { it.id }` crashes the app at
   runtime ("Key … was already used"). → Task 1 test: the ids in `sampleJobs` are unique.
2. **A long title or a big font** (Hungarian titles are long; phone font size at max):
   the title wraps, the score badge keeps its size and stays at the top. → Task 3
   preview with a long title at `fontScale = 2f`.
3. **No salary or no company/place**: the row shows no empty line or stray " · ".
   → Task 1 sample jobs include them; Task 3 preview of such a row.
4. **Score 0 and negative scores**: `0` has no sign, negatives use U+2212, not a hyphen.
   → Task 2 tests.
5. **The last row hidden behind the navigation bar** (edge-to-edge is on): the list's
   `contentPadding` takes the `Scaffold`'s inner padding. → Task 4 Step 4 phone check;
   an empty list shows a message, not a blank screen (Task 4 preview).

---

### Task 1: `Job` and the made-up jobs

New ideas: the `data class` (≈ a C# `record`: `equals`, `hashCode`, `toString` and
`copy()` (≈ `with`) for free), `List<T>` from `listOf()` (read-only, ≈
`IReadOnlyList<T>`), named arguments (as in C#), `Long`. Show `copy()` and `==` in the
test, since that is what makes a data class different from a plain class.

**Files (app repo):**
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/model/Job.kt`
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/data/SampleJobs.kt`
- Test: `app/src/test/java/io/github/tardosakan/jobfinder/data/SampleJobsTest.kt`

**Interfaces:**
- Produces: `data class Job(val id: Long, val title: String, val meta: String, val score: Int, val salary: String?)`
  with KDoc per field: `meta` is the server's "company · place · work mode" line (may be
  `""`), `salary` the short salary text ("650 000 – 800 000 Ft"), `null` when the ad
  names none.
- Produces: `val sampleJobs: List<Job>` (top level in `SampleJobs.kt`).

- [x] **Step 1 (Claude Code): write the test** `SampleJobsTest`:
  - `sampleJobs.map { it.id }.toSet().size == sampleJobs.size` (unique ids);
  - `sampleJobs.size >= 8`;
  - the list has at least one job each with: `score > 0`, `score == 0`, `score < 0`,
    `salary == null`, `meta == ""`, a title longer than 60 characters;
  - data class: `val a = sampleJobs[0]; assertEquals(a, a.copy()); assertNotEquals(a, a.copy(score = a.score + 1))`.
- [x] **Step 2: run it** `cmd.exe /c gradlew.bat testDebugUnitTest`: expected FAIL
  (does not compile: `Job` and `sampleJobs` unknown).
- [x] **Step 3 (Claude Code): write `Job.kt` and `SampleJobs.kt`.** 8–10 made-up jobs,
  ordered by score from high to low (as the Feed is), with named arguments. Mix fields
  so the cases above exist; texts look like the web's (`"Minta Kft. · Budapest · Hybrid"`,
  `"650 000 – 800 000 Ft"`).
- [x] **Step 4: run the tests:** PASS. Walk through `Job.kt` with the author (C# record
  side by side).
- [x] **Step 5:** the checks; commit `feat: Job data class and made-up jobs`.

### Task 2: the score's sign — your function

New ideas: `enum class` (as in C#), `when` without an argument (≈ a chain of `if`s, or a
switch with `when` guards), a `Char` / Unicode escape (`'\u2212'`, as in C#).

**Files (app repo):**
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/ui/feed/Score.kt`
- Test: `app/src/test/java/io/github/tardosakan/jobfinder/ui/feed/ScoreTest.kt`

**Interfaces:**
- Produces: `enum class ScoreSign { UP, ZERO, DOWN }`
- Produces: `fun signOf(score: Int): ScoreSign` (drives the colour, Task 3)
- Produces: `fun signed(score: Int): String` (the text, Task 3)

- [x] **Step 1 (Claude Code): write the tests** `ScoreTest`:
  - `signed(7) == "+7"`, `signed(0) == "0"`, `signed(-4) == "\u22124"`,
    `signed(-4) != "-4"` (the hyphen must not appear);
  - `signed(Int.MIN_VALUE) == "\u22122147483648"` (negating `MIN_VALUE` overflows in
    Kotlin as in C#: don't build the text from `-score`);
  - `signOf(3) == UP`, `signOf(0) == ZERO`, `signOf(-1) == DOWN`.
- [x] **Step 2 (Claude Code): the stubs**, signatures, KDoc, bodies `TODO()`. Run the
  tests: FAIL (`NotImplementedError`).
- [x] **Step 3: the author writes both bodies** (5–8 lines): a `when` over the ranges
  for `signOf`; `signed` builds on `signOf`. Hint: `score.toString()` of a negative number
  starts with a hyphen, which can be replaced.
- [x] **Step 4: run the tests:** PASS. Claude reads the code and suggests (not makes)
  changes.
- [x] **Step 5:** the checks; commit `feat: signed() and signOf() (written by the author)`.

### Task 3: `JobRow` and its previews

New ideas: a composable's shape (a function with `@Composable`, ≈ a Blazor component
whose parameters are its props), `Row` / `Column` (≈ a horizontal / vertical
`StackPanel`), `Modifier` (padding, width; the order matters), `MaterialTheme`'s
`colorScheme` and `typography`, `@Preview` (light, dark, big font): a design view that
runs the real function.

**Files (app repo):**
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/ui/feed/JobRow.kt`

**Interfaces:**
- Consumes: `Job` (Task 1), `signed()`, `signOf()`, `ScoreSign` (Task 2)
- Produces: `@Composable fun JobRow(job: Job, modifier: Modifier = Modifier)`

- [x] **Step 1 (Claude Code): write `JobRow`.** A `Row`: the score on the left (a fixed
  width box, `signed(job.score)`, colour from `signOf` as in Global constraints, a
  number-ish style such as `titleMedium`), then a `Column` with the title
  (`titleSmall`), `meta` (`bodySmall`, `onSurfaceVariant`) only when not empty, `salary`
  only when not null. Padding 16 dp sides, 12 dp top/bottom. `Alignment.Top`, so a
  wrapping title doesn't move the score.
- [x] **Step 2 (Claude Code): previews** in the same file, each wrapped in
  `JobFinderTheme`: a normal job; dark (`uiMode = UI_MODE_NIGHT_YES`); the long-title job
  at `fontScale = 2f`; the job with no salary and empty `meta`. Take them from
  `sampleJobs` by property (`first { it.salary == null }`), not by index.
- [x] **Step 3 (Android Studio): look at the previews** (Split view of `JobRow.kt`).
  Check against Review focus 2 and 3. Then the author changes one thing (a padding, a
  style) and watches the preview update; keep it or undo it.
- [x] **Step 4:** the checks; commit `feat: JobRow with previews`.

### Task 4: `FeedScreen` with `LazyColumn`, on the phone

New ideas: `LazyColumn` (≈ a virtualised `ListView`/`CollectionView`: only the visible
rows are built), `items(…, key = …)` and why the key matters, `item {}` for a header,
`contentPadding` and edge-to-edge, `stringResource` (≈ `.resx` resources).

**Files (app repo):**
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/ui/feed/FeedScreen.kt`
- Modify: `app/src/main/res/values/strings.xml` (add `feed_empty`: "No jobs yet. The next
  run fills this list.")
- Modify: `app/src/main/java/io/github/tardosakan/jobfinder/MainActivity.kt`
  (`GreetingText` and its preview go; `greeting()` stays, as the list's header)

**Interfaces:**
- Consumes: `JobRow` (Task 3), `sampleJobs` (Task 1), `greeting()` (step 1)
- Produces: `@Composable fun FeedScreen(jobs: List<Job>, header: String, modifier: Modifier = Modifier, contentPadding: PaddingValues = PaddingValues())`

- [x] **Step 1 (Claude Code): write `FeedScreen`.** A `LazyColumn` with
  `contentPadding`: an `item { }` with `header` (`titleLarge`, 16 dp padding), then
  `items(jobs, key = { it.id }) { JobRow(it) }` with a `HorizontalDivider` between rows.
  Empty `jobs`: the header, then `stringResource(R.string.feed_empty)`.
- [x] **Step 2 (Claude Code): previews:** the full list (`sampleJobs`), dark, and
  `emptyList()`.
- [x] **Step 3 (Claude Code): wire `MainActivity`:** inside the `Scaffold`,
  `FeedScreen(sampleJobs, header = text, contentPadding = innerPadding)` (no
  `Modifier.padding(innerPadding)`: the list scrolls under the bars, its content
  doesn't).
- [x] **Step 4 (Android Studio, phone over USB): Run ▶.** Check: the greeting, then all
  jobs; scroll to the end: the last row is fully above the navigation bar (Review focus
  5). Try a big font (phone Settings → Display → Font size): titles wrap. Note: the
  phone's colours differ from the preview (the template's dynamic colour takes the
  wallpaper's on Android 12+; step 10 replaces it).
- [x] **Step 5:** the checks; commit `feat: Feed screen of made-up jobs`, push.

### Task 5: wrap up in this repo

- [x] **Step 1:** fill in the Log below.
- [x] **Step 2:** `docs/history.md` entry (newest first); in `docs/plan-android-app.md`
  mark step 2 done; add `signed()`/`signOf()` to "Written by me" in `CLAUDE.md`.
- [x] **Step 3:** this repo's five checks; commit `docs: Android step 2 done`, push.
  Offer the "where we are" note, then remind `/clear`.

## Log (filled in while doing the step)

- Phone check (Task 4 Step 4): 2026-10-26, over USB: the greeting, then the 8 jobs; the
  last row is fully above the navigation bar. The big-font check was not reported (the
  `fontScale = 2f` preview covers it).
- Other findings:
  - 2026-10-26, Task 1: the flaky `spotlessCheck` from step 1 found. Its `**/*.kts` target
    walked `app/build/` while lint wrote there ("Could not read path …
    lint_partial_results…"); `targetExclude` filters only after the walk. Targets are now
    `app/src/**/*.kt` and `*.gradle.kts`, `app/*.gradle.kts` (app commit `1b87ecd`).
  - No sample job has both no salary and empty `meta`; the "No salary, no company"
    preview makes one with `copy(meta = "")`. Previews wrap the row in `Surface` so dark
    previews get the theme's background.
  - The author tried the row's padding (16 → 12 dp) and set it back to 16.
  - ktlint here wants no trailing comma after the last argument; `spotlessApply` fixes it.
