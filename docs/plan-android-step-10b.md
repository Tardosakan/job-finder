# Android step 10b: Filters, Me, the run status — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the app gains the web's last screens and lines: Filters (read-only), Me (the
greeting, the run's problems, a Filters item, Dark | Light), the run status line and
banners under the top bars, the Filters icon and the round Me button with its problem dot
in the Feed's bar, and the web's empty Feed ("That's all for today"). The theme choice
stays after the app closes (DataStore); the app always opens on Cards (decision 2a). The server gains `GET /api/status` and
`GET /api/filters`; `/api/feed` gains `hidden`.

**Architecture:** server: Pydantic models in `web/api.py` over what the pages already
build (`run_status()`, `next_run()`, `filter_lines()`); the Filters page and its API share
one helper. App: a `SettingsRepository` over a Preferences `DataStore` (one file, made once
by Hilt) gives a `Flow<Settings>`; a `SettingsViewModel` in the Activity's store hands it
to `JobFinderTheme` and Me. A `StatusViewModel`, also in the Activity's store (as the
Feed's), holds the latest run for the Feed, Saved and Me; which line or banner a run gets is
the pure function `statusLine()` (your function). Filters gets its own ViewModel per visit,
as Saved. Two new keys, `FiltersKey` and `MeKey`.

**Tech stack:** new: `androidx.datastore:datastore-preferences` 1.3.0 (stable; checked on
Google's Maven 2026-10-27), in the version catalog. Otherwise nothing new in the build:
Material 3 `BadgedBox` for the dot; the app's own Cards | List switch is reused for
Dark | Light (decision 5).

**Spec:** `docs/plan-android-app.md`, step 10b; `docs/plan-android-step-10a.md` (decision 1,
"Not in this step"). The look and words to copy: `templates/base.html` (status line and
banners, the Me button and its dot), `filters.html`, `me.html`, `feed.html` (the top bar's
actions, the empty Feed), `static/app.css`, `strings/en.toml` (`[status]`, `[me]`,
`[filters]`, `[feed.empty]`).

## Decided with the author (2026-10-27)

1. **Dark | Light, as the web.** Until one is picked, the app follows the phone's setting
   (as now). Once picked, it stays, also after the app closes. No third "Phone" choice.
2. **The empty Feed copies the web's in this step:** "That's all for today", how many jobs
   the filters hide, the next run's time, a Check filters button (opens Filters).
2a. **Cards | List is not kept** (changed after Task 2's phone check): the app always opens
   on Cards after it was closed; List stays only while the app is open (`rememberSaveable`,
   as before). The web keeps it in a cookie; the author prefers Cards as the start.

## Claude's calls (in this plan)

3. **The status texts are made in the app**, from `strings.xml` (plurals for "N new jobs"):
   the server sends the run's level, its time as text ("Today 07:00", already a server
   rule: `run_time()`), the new jobs' count and the problems. Which line or banner a run
   gets is a small rule worth writing yourself (`statusLine()`). The Filters lines stay
   server texts (decision 6 of the design: `filter_lines()` builds them), only the counts'
   headline ("N jobs hidden right now") is an app plural, as `to_decide`.
4. **The status is loaded once and shared:** `StatusViewModel` in the Activity's store;
   it loads with the Feed's first load and its pull to refresh, and when Saved or Me open.
   A failed status load keeps the last one (and logs); before any answer nothing shows (not
   "No run yet", which would be wrong).
5. **One switch component:** the Feed's Cards | List switch becomes `ChoiceSwitch` in
   `ui/`, reused by Me's Dark | Light (the web's `.jf-switch` is one style for both).
6. **The navigation:** the Feed's bar: Saved icon, Filters icon, then the round Me button
   (as the web's order). Saved and Filters also show the Me button (the web shows it in
   every bar); Me itself doesn't. Saved and Me open on top of the Feed (`[Feed, X]`, as
   `openSaved()`); Filters opens on top of whatever is there, so Me's Filters item gives
   `[Feed, Me, Filters]` and Back returns to Me (the web goes to the Feed: in an app, Back
   goes where you came from). `closeJob()` and `closeSaved()` become one `close(key)`.
7. **No theme flash at start:** the Activity draws nothing until the settings are read
   (a few milliseconds); the window's own background follows the phone's dark setting
   (`values-night/themes.xml`), so the first frame isn't white in the dark.
8. **The greeting** is Me's headline: `greeting(null, hour)` ("Good evening"); the app
   knows no name yet. `MainActivity` stops logging it.

## Global constraints

- The web app doesn't change for the user; the Filters page's output stays the same (its
  tests stay green). Web-only deploy, as steps 6, 7 and 10a; new endpoints and one new
  `/api/feed` field, so the old app keeps working (deploy first, then the app).
- Every visible text in `strings.xml`, copied from `en.toml`; counts are `<plurals>`.
- Colours only through `MaterialTheme.colorScheme` or `JobFinderTheme.colors`. Banners as
  the web's `.jf-banner`: radius 16 dp, padding 16 dp, an icon; warning on
  `warningContainer`, error on `errorContainer`, the plain one on `surfaceContainerHigh`.
  The dot: 10 dp, `JobFinderTheme.colors` warning or `error`, as `.jf-avatar__dot`.
- Settings keys in one place (`SettingsRepository`); an unknown stored value reads as the
  default (no choice; Cards), never a crash.
- Checks: app `cmd.exe /c gradlew.bat spotlessCheck lintDebug testDebugUnitTest
  assembleDebug` → `BUILD SUCCESSFUL`; this repo's five checks.

## Review focus

1. **A failed run looks like a quiet day** (the web's rule: "A failed run must not look
   like a quiet day") → Task 3: `statusLine()` tests for each level; Task 4: the dot shows
   for warning, stuck and failed; an unknown level from a newer server counts as failed.
2. **The theme forgets the choice, or flashes** → Task 2: a test that a second
   repository on the same file reads the choice back; phone check: pick Light, close the
   app from Recents, open it: light from the first frame.
3. **Back goes somewhere odd** (Me → Filters → Back, a second tap on Me, Me from Saved) →
   Task 4: key tests.
4. **The status hides the feed's error, or "No run yet" shows when the Asus can't be
   reached** → Task 4: tests for a failed first load and a failed refresh.
5. **The empty Feed shows while today's run is still going** (the web shows only the
   "still going" banner then) → Task 6: tests.

---

### Task 1 (server): `/api/status`, `/api/filters`, `hidden` in `/api/feed`

**Files:**
- Modify: `src/job_finder/web/api.py` (new models and `status_out`, `filters_out`;
  `FeedOut.hidden`), `src/job_finder/web/app.py` (two routes; the Filters page and
  `/api/filters` share a `filters_now(conn)` helper inside `create_app`)
- Test: `tests/test_api.py`

**Interfaces:**
- Produces (JSON):
  ```python
  class RunOut(BaseModel):
      level: Literal["ok", "going", "stuck", "warning", "failed"]
      time: str              # RunStatus.when: "Today 07:00", "Tue 21 Oct 07:00"
      new: int
      problems: list[str]

  class NextRunOut(BaseModel):
      today: bool            # False: tomorrow
      time: str              # "07:00"

  class StatusOut(BaseModel):
      run: RunOut | None     # None before the first run
      next_run: NextRunOut

  class FilterLineOut(BaseModel):
      label: str
      effect: str            # "Hides", "+3", "−1 per 30 days"
      hides: str | None      # "Hides 9 jobs", "Would hide 4 jobs"; None for a weight rule

  class FiltersOut(BaseModel):
      hidden_now: int
      families: list[str]
      job_types: list[FilterLineOut]
      rules: list[FilterLineOut]
      off: list[FilterLineOut]   # all lists empty: no profile or no rules

  class FeedOut(BaseModel):  # the existing four fields, then:
      hidden: int            # len(result.hidden); 0 with no profile
  ```
  `time`, not `when`: `when` is a Kotlin keyword.
- [x] **Step 1:** tests: `/api/status` with no run → `run is None` and a `next_run`; with
  an ok run → its level, time, new and problems; a running run past `RUN_GUARD` →
  `"stuck"`. `/api/filters` with the test profile → the same lines as the Filters page
  (labels, effects, hides), `hidden_now`; no profile → all empty and 0. `/api/feed` →
  `hidden` (one job hidden by a rule → 1). Both new GETs need the login (403 without).
- [x] **Step 2:** `uv run pytest tests/test_api.py` → FAIL.
- [x] **Step 3:** the code.
- [x] **Step 4:** the five checks; commit `feat(api): /api/status and /api/filters`, push.
- [x] **Step 5 (Asus): deploy, web-only** (`docs/plan-deploy-asus.md`: pull, tests,
  restart `job-finder-web`); note the rollback target. Then (WSL) curl both over the
  tailnet.

### Task 2 (app): the theme choice kept in DataStore

New ideas: **DataStore** (≈ a small settings file you read as a stream: in C#, like
`IOptionsMonitor<T>` over a JSON file you can also write; it never blocks the main thread,
every read is a `Flow`, every write a `suspend` call). Preferences keys (≈ typed keys of a
dictionary). `Flow.map` and `stateIn` (a cold stream turned into a `StateFlow` a screen can
read now).

**Files (app repo):**
- Modify: `gradle/libs.versions.toml`, `app/build.gradle.kts`, `…/di/AppModule.kt`,
  `…/MainActivity.kt`, `res/values/themes.xml`
- Create: `…/data/SettingsRepository.kt`, `…/model/Settings.kt`,
  `…/ui/SettingsViewModel.kt`, `res/values/colors.xml`, `res/values-night/colors.xml`
- Test: `…/data/SettingsRepositoryTest.kt`, `…/ui/SettingsViewModelTest.kt`

**Interfaces:**
- Produces:
  ```kotlin
  // model/Settings.kt
  enum class ThemeChoice { DARK, LIGHT }
  /** [theme] null: not chosen yet, follow the phone. */
  data class Settings(val theme: ThemeChoice? = null)   // Cards | List not kept (decision 2a)

  // data/SettingsRepository.kt
  class SettingsRepository(private val store: DataStore<Preferences>) {
      val settings: Flow<Settings>          // unknown stored text → the default
      suspend fun setTheme(theme: ThemeChoice)
  }

  // ui/SettingsViewModel.kt (@HiltViewModel)
  val settings: StateFlow<Settings?>        // null until read once
  fun setTheme(theme: ThemeChoice)
  ```
  Stored as text (`"dark"`), not the enum's position, so reordering the enum
  never changes a stored choice. Hilt: `@Provides @Singleton fun settingsStore(@ApplicationContext
  context): DataStore<Preferences>` (one file, `settings.preferences_pb`: two DataStores on
  one file throw) and `SettingsRepository`.
- `MainActivity` gets the `SettingsViewModel` (`by viewModels()`); `setContent` draws
  nothing while `settings` is null, then
  `JobFinderTheme(darkTheme = theme?.let { it == DARK } ?: isSystemInDarkTheme())`. Me
  (Task 5) gets the same ViewModel through `AppNav`.
- [x] **Step 1:** tests (JVM, a real DataStore on a JUnit `TemporaryFolder` file, run in
  `backgroundScope`): an empty store → `Settings()`; `setTheme(LIGHT)` → read back; a second
  repository on the same file reads LIGHT (kept after close); an unknown stored text →
  defaults. ViewModel: null, then the stored value. (`setView` and its tests were dropped
  with decision 2a.)
- [x] **Step 2:** FAIL.
- [x] **Step 3:** the code; the window background: `values/themes.xml` with
  `android:windowBackground` the light surface, `values-night/` the dark one (two colour
  resources; the only colours outside Compose).
- [x] **Step 4:** the checks; phone check: switch to List, close the app from Recents,
  open: List (it did; then the author chose Cards at every start, decision 2a). Commit
  `feat: the theme choice kept with DataStore`.

### Task 3 (app): `statusLine()` (your function)

New ideas: a `sealed interface` with data classes as its cases (seen in step 4's
`FeedUiState`; here you write the `when` that picks one), `when` with no subject (each
branch its own condition).

**Files (app repo):**
- Create: `…/model/RunStatus.kt`, `…/ui/status/StatusLine.kt`
- Test: `…/ui/status/StatusLineTest.kt`

**Interfaces:**
- Produces:
  ```kotlin
  // model/RunStatus.kt
  enum class RunLevel { OK, GOING, STUCK, WARNING, FAILED }
  data class RunStatus(val level: RunLevel, val time: String, val new: Int, val problems: List<String>)

  // ui/status/StatusLine.kt
  /** What the top of the Feed and Saved shows for the latest run, as the web's base.html. */
  sealed interface StatusLine {
      data object NoRun : StatusLine                          // "No run yet."
      data class NoneNew(val time: String) : StatusLine       // "Today 07:00, no new jobs"
      data class NewJobs(val time: String, val new: Int) : StatusLine   // "…, 3 new jobs"
      data object Going : StatusLine                          // the plain banner
      data object Problem : StatusLine                        // nothing here: Me shows it, the dot points there
  }

  /**
   * The line for [run] (null: no run yet). A run with problems (warning, stuck, failed)
   * shows no line at all: [StatusLine.Problem], and Me shows the banner.
   */
  fun statusLine(run: RunStatus?): StatusLine
  ```
- [x] **Step 1 (Claude Code):** the stub (`TODO()`) and tests: null → `NoRun`; OK with 3
  new → `NewJobs("Today 07:00", 3)`; OK with 0 → `NoneNew`; GOING → `Going`; WARNING,
  STUCK and FAILED → `Problem` (also WARNING with new jobs).
- [x] **Step 2:** FAIL (`NotImplementedError`).
- [x] **Step 3: the author writes the body** (5–8 lines; the author asked Claude to write it). Hints for a beginner:
  - `run == null` is the first thing to check; `if (run == null) return StatusLine.NoRun`
    leaves the function early. After that line Kotlin knows `run` is not null.
  - `when (run.level) { … }` picks a branch by the level, one line per case:
    `RunLevel.GOING -> StatusLine.Going`. Several cases can share a branch with commas:
    `RunLevel.WARNING, RunLevel.STUCK, RunLevel.FAILED -> …`.
  - The OK branch has two answers, so it needs an `if` inside:
    `RunLevel.OK -> if (run.new > 0) StatusLine.NewJobs(run.time, run.new) else …`.
  - `return when (…) { … }`: `when` gives a value, like `if`, so it can be returned whole.
    Kotlin checks that every level has a branch; a missing one doesn't compile.
- [x] **Step 4:** PASS; Claude reads it and suggests (not makes) changes.
- [x] **Step 5:** the checks; commit `feat: statusLine()`.

### Task 4 (app): the status, the Me button, the new keys

New ideas: `BadgedBox` (a small mark over an icon, ≈ a WPF `Adorner`); a ViewModel shared
by several screens (the Activity's store, as the Feed's since step 6).

**Files (app repo):**
- Modify: `…/data/network/FeedApi.kt`, `…/data/FeedRepository.kt`,
  `…/navigation/Keys.kt`, `…/navigation/AppNav.kt`, `…/ui/TopBar.kt`,
  `…/ui/feed/FeedScreen.kt`, `…/ui/feed/FeedRoute.kt`, `…/ui/saved/SavedScreen.kt`,
  `…/ui/saved/SavedRoute.kt`, `res/values/strings.xml`
- Create: `…/data/network/StatusDto.kt`, `…/ui/status/StatusViewModel.kt`,
  `…/ui/status/StatusBar.kt` (the line or banner), `…/ui/MeButton.kt`, drawables
  `ic_tune`, `ic_person`, `ic_check_circle` (if missing), `ic_warning`, `ic_error`
- Test: `FeedApiTest.kt`, `FeedRepositoryTest.kt`, `…/ui/status/StatusViewModelTest.kt`,
  `KeysTest.kt`

**Interfaces:**
- Produces:
  ```kotlin
  // FeedApi: @GET("api/status") suspend fun status(): StatusDto
  // FeedRepository: suspend fun status(): Status       (unknown level → RunLevel.FAILED)
  data class NextRun(val today: Boolean, val time: String)
  data class Status(val run: RunStatus?, val nextRun: NextRun)   // model/RunStatus.kt

  // StatusViewModel (@HiltViewModel): val status: StateFlow<Status?>  (null: no answer yet)
  //   fun refresh()   a failure keeps the last status and is logged

  // Keys.kt
  @Serializable data object FiltersKey : NavKey
  @Serializable data object MeKey : NavKey
  fun MutableList<NavKey>.openMe()        // [Feed, Me], as openSaved()
  fun MutableList<NavKey>.openFilters()   // on top, unless already on top
  fun MutableList<NavKey>.close(key: NavKey): Boolean   // replaces closeJob and closeSaved

  // MeButton: the round person button; a dot when hasProblem; its label "Me" or
  // "Me: the last run had problems" (status.me_problem)
  @Composable fun MeButton(hasProblem: Boolean, warningOnly: Boolean, onClick: () -> Unit)
  ```
- The Feed's bar: Saved, Filters, Me. Saved's bar gains Me. Under the Feed's and Saved's
  bars: `StatusBar(statusLine(run))` (nothing for `Problem`, nothing while `status` is null).
  The Feed's `onRefresh` and its first load also refresh the status; Saved's entry refreshes
  it when shown.
- [x] **Step 1:** tests: the DTO parses a run, `"run": null`, and an unknown level;
  `StatusViewModel` null → status; a failed refresh keeps the old one; a failed first load
  stays null. Keys: `openMe` from `[Feed, Saved]` → `[Feed, Me]`, twice → one Me;
  `openFilters` from `[Feed, Me]` → `[Feed, Me, Filters]`, twice → one; `close` only the top.
- [x] **Step 2:** FAIL.
- [x] **Step 3:** the code; previews of the line, the going banner, the Me button with
  each dot, both themes.
- [x] **Step 4:** the checks; commit `feat: the run status and the Me button`.

### Task 5 (app): Filters and Me

New ideas: none new; a third list screen with its own ViewModel (as Saved, step 7), and a
reused component (`ChoiceSwitch`).

**Files (app repo):**
- Modify: `…/data/network/FeedApi.kt`, `…/data/FeedRepository.kt`,
  `…/navigation/AppNav.kt`, `…/ui/feed/FeedScreen.kt` (`FeedViewSwitch` → `ChoiceSwitch`),
  `…/MainActivity.kt` (no greeting log), `res/values/strings.xml`
- Create: `…/data/network/FiltersDto.kt`, `…/model/Filters.kt`,
  `…/ui/ChoiceSwitch.kt`, `…/ui/filters/FiltersViewModel.kt`, `FiltersUiState.kt`,
  `FiltersRoute.kt`, `FiltersScreen.kt`, `…/ui/me/MeRoute.kt`, `MeScreen.kt`, drawables
  `ic_visibility_off`, `ic_check`, `ic_chevron_right`, `ic_dark_mode`, `ic_light_mode`
- Test: `FeedApiTest.kt`, `FeedRepositoryTest.kt`, `…/ui/filters/FiltersViewModelTest.kt`

**Interfaces:**
- Produces:
  ```kotlin
  data class FilterLine(val label: String, val effect: String, val hides: String?)
  data class Filters(val hiddenNow: Int, val families: List<String>, val jobTypes: List<FilterLine>,
                     val rules: List<FilterLine>, val off: List<FilterLine>) {
      val isEmpty: Boolean   // no job types, rules or off: the "No rules yet" text
  }
  // FeedApi: @GET("api/filters") suspend fun filters(): FiltersDto
  // FeedRepository: suspend fun filters(): Filters
  // FiltersUiState: Loading | Ready(filters) | Error  (as Saved's); pull to refresh

  @Composable fun <T> ChoiceSwitch(choices: List<T>, selected: T, label: @Composable (T) -> String,
                                   icon: (T) -> Int, onSelect: (T) -> Unit)
  ```
- Filters, as `filters.html`: bar (Back, "Filters", Me); a banner ("N jobs hidden right
  now" bold, "A job can be hidden by more than one rule."); sections "Job types" (family
  tags with a check, then rules), "Rules", "Switched off" (muted); each rule: label, its
  hides tag (`visibility_off` + text; muted when off), the effect on the right; the "how to
  change" note. Empty: the `filters.empty` text.
- Me, as `me.html`: bar (Back, "Me"); the greeting (`titleLarge`); the problem banner when
  the run has problems (warning: `warningContainer`, "Tue 21 Oct 07:00, 3 new jobs, with
  problems"; stuck/failed: `errorContainer`; each problem on its own line; "Details: `job-finder
  runs` on the Asus."); the Filters item (`tune`, "Filters", "Every rule and how many jobs it
  hides", a chevron); "Appearance" with `ChoiceSwitch` Dark | Light, showing the theme in
  effect (the phone's until chosen). Me refreshes the status when shown.
- [x] **Step 1:** tests: the DTO and repository map every field (and empty lists);
  `FiltersViewModel` Loading → Ready, → Error, refresh.
- [x] **Step 2:** FAIL.
- [x] **Step 3:** the code; previews: Filters full, empty and off-only; Me with no problem,
  a warning, a failure; both themes.
- [x] **Step 4:** the checks; commit `feat: Filters and Me`.

### Task 6 (app): the empty Feed

**Files (app repo):**
- Modify: `…/data/network/FeedDto.kt`, `…/data/FeedRepository.kt`, `…/model/Feed.kt`,
  `…/ui/feed/FeedUiState.kt`, `…/ui/feed/FeedScreen.kt`, `res/values/strings.xml`
- Test: `FeedRepositoryTest.kt`, `FeedUiStateTest.kt`

**Interfaces:**
- Produces: `FeedDto.hidden: Int = 0` (an old server: 0); `Feed` and `FeedUiState.Ready`
  gain `hidden` and `runInProgress` (if not there yet). The rule:
  `fun FeedUiState.Ready.showsDone(): Boolean = jobs.isEmpty() && more == 0 && !runInProgress`.
- The empty Feed, as `feed.html`'s `.jf-empty`: "That's all for today"; "Your filters hide
  N of today's jobs" when `hidden > 0`; "Next run today at 07:00" / "…tomorrow at 07:00"
  from the status (left out while the status is unknown); a tonal "Check filters" button
  (`tune`) → `openFilters()`. Replaces `feed_empty`. While the run is going: no empty text
  (the status banner says it).
- [x] **Step 1:** tests: `showsDone()` for empty, empty while the run is going, rows left;
  the DTO's `hidden` and its absence.
- [x] **Step 2:** FAIL.
- [x] **Step 3:** the code; previews: empty with hidden jobs, with none, no status yet.
- [x] **Step 4:** the checks.
- [x] **Step 5 (Android Studio, phone over USB, Tailscale on): Run ▶.** Check:
  1. The Feed's bar: Saved, Filters, Me; the status line under it says what the web says
     (open the web on the PC to compare).
  2. Filters shows the same rules and counts as the web's Filters; Back goes to the Feed.
  3. Me: the greeting, the Filters item (Back from Filters returns to Me), Dark | Light
     switches at once; close the app from Recents and open it: the choice is kept, no flash.
  4. Cards | List: pick List, close the app, open it: Cards.
  5. Decide every card (or try in the evening when the feed is empty) — or, if the feed
     is long, check the empty Feed only in its preview: "That's all for today", the next
     run's time, Check filters opens Filters. Undo your test decisions after.
  6. A problem run can't be made on purpose: its banner and the dot are checked in the
     previews (and the next real warning).
- [x] **Step 6:** the checks; `git grep -n "ts\.net"`; commit `feat: the empty Feed`,
  push.

### Task 7: wrap up in this repo

- [x] **Step 1:** fill in the Log below.
- [x] **Step 2:** `docs/history.md` entry (newest first, with the deploy and its rollback
  target); in `docs/plan-android-app.md` mark 10b done; add `statusLine()` to "Written by
  me" in `CLAUDE.md` (if the author wrote it).
- [x] **Step 3:** the five checks; commit `docs: Android step 10b done`, push. Offer the
  "where we are" note, then remind `/clear`.

## Not in this step (later)

- Editing filters (the web has no editor either; the editable version comes on the web
  first).
- List's sort chips and the salary box above the List (from 10a's list).
- The Cards view's "Done with this page / Check for more" (cards past the web's
  `FEED_CARDS`): the app shows all the feed's cards.
- A name for the greeting (no setting for it yet).
- Steps 6–8's and 10a's minors (their Logs), unless one bites while trying this step.

## Log (filled in while doing the step)

- Deploy (Task 1 Step 5): 2026-10-27, web-only, `35c2618`; 1007 tests passed on the Asus;
  `job-finder-web` active after the restart. Rollback target: `767a246`. curl (WSL):
  `/api/status` → a `warning` run ("Yesterday 07:01", 9 new, one problem), `next_run`;
  `/api/filters` → `hidden_now` 257, 8 families, 2 job-type and 16 other rules;
  `/api/feed` → `to_decide` 73, `hidden` 257.
- Phone check (Task 6 Step 5): 2026-10-27, over USB: "looks good". Earlier checks, 2026-10-27, over USB: Task 4 (the
  orange dot for the warning run, no status line); Task 5 (Filters with the web's counts,
  Me's warning box, Me → Filters → Back to Me, Light kept after closing, no flash): "all
  good".
- Other findings:
  - Task 2: DataStore 1.3.0; `Settings` keeps only the theme (decision 2a), so `AppNav` and
    `FeedRoute` are unchanged. `cmd.exe` expands `--tests "*Settings*"` to
    `settings.gradle.kts`: name test classes in full. App commit `a45f2b1`.
  - Task 3: the author asked Claude to write `statusLine()`, so it is not in "Written by
    me". ktlint wraps a long `if … else` inside a `when` branch badly: put it on its own
    line after `->`. App commits `b6429bb`, `7f3dac0`.
  - Task 4: the dot is a plain `Box` over the circle, not `BadgedBox` (its place and ring
    copy `.jf-avatar__dot`: 12 dp, a 2 dp ring in the surface colour; warning = `tertiary`,
    the web's `--pass`). `MeButton` takes the run and asks `statusLine()` whether to show
    the dot. Filters and Me open empty screens (bar and Back) until Task 5. 174 unit
    tests. App commit `0238610`.
  - Task 5: `ChoiceSwitch(choices, selected, icon, label, onSelect)` (generic `<T>`)
    replaces `FeedViewSwitch`; the family tags reuse `FactTags` (a new `"check"` icon).
    Filters shows the Me button too; Me refreshes the status when opened. `MainActivity`
    no longer logs the greeting. 182 unit tests. App commit `60c40d8`.
  - Task 6: `hidden` and `runInProgress` go `FeedDto` → `Feed` → `FeedUiState.Ready`;
    `showsDone()` decides the empty block, which sits as the first `LazyColumn` item (so
    pull to refresh still works) in both views. `feed_empty` is gone: `messageRes()` says
    nothing for an empty Ready. 188 unit tests. App commit `fb640e5`.
