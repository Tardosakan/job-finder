# Android step 4: loading, errors and pull to refresh — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the Feed has real states: loading, the jobs, an error you can retry, and pull to
refresh. The jobs survive turning the phone (step 3's `produceState` reloads them).

**Architecture:** app only, no API change. A `FeedViewModel` owns the loading and exposes
one `uiState: StateFlow<FeedUiState>`; `FeedUiState` is a sealed interface (Loading /
Ready / Error). Two small pure functions say how a state changes when a load starts or
fails, so the rules are tested without coroutines. The screen splits in two (Google's
pattern): `FeedRoute` gets the ViewModel and collects the state, `FeedScreen` only draws a
state (so previews show each one). Wiring stays manual: `MainActivity` builds the
repository and hands it to the ViewModel's factory (step 8 is Hilt).

**Tech stack:** new (Google Maven, checked 2026-10-26, same version as the
`lifecycle-runtime-ktx` already there): `androidx.lifecycle:lifecycle-viewmodel-compose`
2.11.0 (`viewModel()`, `viewModelFactory`) and `androidx.lifecycle:lifecycle-runtime-compose`
2.11.0 (`collectAsStateWithLifecycle`). Pull to refresh: Material 3's `PullToRefreshBox`
(in the Compose BOM already). Tests: `kotlinx-coroutines-test` (already there).

**Spec:** `docs/plan-android-app.md`, step 4 row ("ViewModel, `StateFlow`, a sealed
`UiState` (Loading / Ready / Error)"), decision 5 (State, Tests).

## Global constraints

- The states, decided here:
  ```kotlin
  sealed interface FeedUiState {
      data object Loading : FeedUiState
      data class Ready(val jobs: List<Job>, val refreshing: Boolean = false, val refreshFailed: Boolean = false) : FeedUiState
      data class Error(val problem: Problem) : FeedUiState
  }
  enum class Problem { NoServer, LoadFailed }
  ```
  A failed refresh keeps the jobs on screen (`Ready(…, refreshFailed = true)`); only a
  failure with nothing to show is `Error`. `NoServer` (no usable address in
  `local.properties`) is final: refreshing it does nothing.
- The ViewModel holds no Android texts (no `R.string`, no `Context`): the screen turns a
  state into words. It doesn't call `android.util.Log` either (unit tests run on the JVM,
  where `Log` throws); it gets a `logError` function instead.
- Only `IOException`, `HttpException`, `SerializationException` are caught, as in step 3:
  a `CancellationException` must pass (the ViewModel's scope is cancelled when it dies).
- Texts (`strings.xml`): `feed_loading` "Loading jobs…" (as now); `feed_error` becomes
  "Couldn't reach the Asus. Is Tailscale on? Pull down to try again."; new
  `feed_refresh_error` "Couldn't refresh. These are the jobs from before.";
  `feed_no_server` and `feed_empty` as now.
- App tests use made-up jobs ("Minta Kft."), never the server; nothing with the real
  tailnet name is committed (`git grep -n "ts\.net"` shows only `<tailnet>`).
- Checks: `cmd.exe /c gradlew.bat spotlessCheck lintDebug testDebugUnitTest assembleDebug`
  → `BUILD SUCCESSFUL`. This repo's five checks for the docs commits.

## Review focus

1. **Two loads at once**: pulling again while a load runs starts a second request, and the
   slower one wins (old jobs over new). → Task 2: `refresh()` while loading is ignored.
2. **The jobs vanish on a failed refresh** (Tailscale off for a moment wipes the list). →
   Task 1: `failedState(Ready)` keeps the jobs.
3. **A reload on every rotation or return to the app** (the ViewModel built inside the
   composable without `viewModel()`, or the load started from the screen instead of the
   ViewModel's `init`). → Task 3's phone check: turn the phone, no "Loading jobs…".
4. **The error screen can't be pulled**: pull to refresh needs a scrollable child; with
   one text line it must still react. → `FeedScreen` keeps the `LazyColumn` in every
   state; Task 3's phone check pulls from the error.
5. **A test that hangs or passes by luck** because `viewModelScope` uses `Dispatchers.Main`,
   which a JVM test doesn't have. → Task 2's `MainDispatcherRule` swaps in a test
   dispatcher; tests step it with `advanceUntilIdle()`.

---

### Task 1 (app): `FeedUiState` and `failedState()` — your function

New ideas: a sealed interface (a closed set of kinds: the compiler knows every one, so a
`when` over it needs no `else`); `data object` (a single value with a readable
`toString()`); `copy()` on a data class (a changed copy, the old one untouched); `is`
checks in a `when`, after which Kotlin treats the value as that kind (a "smart cast").

**Files (app repo):**
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/ui/feed/FeedUiState.kt`
- Test: `app/src/test/java/io/github/tardosakan/jobfinder/ui/feed/FeedUiStateTest.kt`

**Interfaces:**
- Produces: `FeedUiState`, `Problem` (exactly as in Global constraints);
  `fun startedState(previous: FeedUiState): FeedUiState` (Claude writes it): `Ready` →
  `copy(refreshing = true, refreshFailed = false)`, anything else → `Loading`;
  `fun failedState(previous: FeedUiState): FeedUiState` (the author writes it).

- [x] **Step 1 (Claude Code): the file, `startedState()`, a `TODO()` stub for
  `failedState()`, and tests:**
  `startedState(Loading) == Loading`; `startedState(Error(LoadFailed)) == Loading`;
  `startedState(Ready(jobs, refreshFailed = true)) == Ready(jobs, refreshing = true)`;
  `failedState(Loading) == Error(LoadFailed)`;
  `failedState(Error(LoadFailed)) == Error(LoadFailed)`;
  `failedState(Ready(jobs, refreshing = true)) == Ready(jobs, refreshFailed = true)`
  (the jobs stay, Review focus 2). Jobs: two made-up `Job`s.
- [x] **Step 2:** run them: the `startedState` tests PASS, the `failedState` ones FAIL
  (`NotImplementedError`).
- [x] **Step 3: the author writes `failedState()`'s body** (3–5 lines). Hints for a
  beginner: a `when (previous) { is … -> … }` expression; inside the `Ready` branch,
  `previous` is a `Ready`, so `previous.copy(…)` works; what should the other two
  kinds become?
- [x] **Step 4:** PASS; Claude reads it and suggests (not makes) changes.
- [x] **Step 5:** the checks; commit `feat: FeedUiState and failedState() (written by the author)`.

### Task 2 (app): `FeedViewModel`

New ideas: a `ViewModel` (an object Android keeps alive while the screen exists, also
across a turn of the phone; ≈ a view model in WPF/MAUI that the framework owns); a
`StateFlow` (a value you can watch: always has one, sends each new one; ≈ an
`INotifyPropertyChanged` property, or a `BehaviorSubject` in Rx); `MutableStateFlow`
kept private, read-only outside (≈ a private setter); `viewModelScope.launch` (≈ fire a
`Task` that is cancelled when the view model is disposed); a factory for a ViewModel
with constructor arguments (manual DI); a JUnit rule (≈ an xUnit fixture that runs
around each test).

**Files (app repo):**
- Modify: `gradle/libs.versions.toml`, `app/build.gradle.kts` (the two lifecycle
  libraries, `version.ref = "lifecycleRuntimeKtx"`)
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/ui/feed/FeedViewModel.kt`
- Create (tests): `app/src/test/java/io/github/tardosakan/jobfinder/MainDispatcherRule.kt`,
  `app/src/test/java/io/github/tardosakan/jobfinder/data/FakeFeedApi.kt` (moved out of
  `FeedRepositoryTest.kt`, now `internal`, its answer and error `var`s so a test can change
  them between loads)
- Test: `app/src/test/java/io/github/tardosakan/jobfinder/ui/feed/FeedViewModelTest.kt`

**Interfaces:**
- Consumes: `FeedRepository` (step 3), `startedState()`, `failedState()` (Task 1).
- Produces: `class FeedViewModel(private val repository: FeedRepository?, private val logError: (Exception) -> Unit = {}) : ViewModel()`
  with `val uiState: StateFlow<FeedUiState>` and `fun refresh()`; the first load starts in
  `init`. `repository == null` → `Error(NoServer)` and nothing is loaded.
  `companion object { fun factory(repository: FeedRepository?, logError: (Exception) -> Unit): ViewModelProvider.Factory }`
  (with `viewModelFactory { initializer { … } }`).
- Produces (tests): `class MainDispatcherRule(val dispatcher: TestDispatcher = StandardTestDispatcher()) : TestWatcher()`
  (`Dispatchers.setMain` before, `resetMain` after); tests use `runTest(rule.dispatcher)`.

- [x] **Step 1 (Claude Code): the libraries;** `assembleDebug` still passes.
- [x] **Step 2 (Claude Code): move `FakeFeedApi`;** `FeedRepositoryTest` still passes.
- [x] **Step 3 (Claude Code): tests** (each with `advanceUntilIdle()` between steps):
  - `startsLoadingThenShowsTheJobs`: `Loading` right after creation, then `Ready(jobs)`.
  - `noServerIsAnErrorAndLoadsNothing`: `FeedViewModel(null)` → `Error(NoServer)`;
    `refresh()` changes nothing.
  - `aFailedFirstLoadIsAnError`: the fake throws `IOException` → `Error(LoadFailed)`, and
    `logError` got that exception. Same for an `HttpException` (a 500 built with
    `Response.error(500, "".toResponseBody())`) and a `SerializationException`.
  - `refreshKeepsTheJobsWhileLoading`: from `Ready(old)`, `refresh()` →
    `Ready(old, refreshing = true)`, then `Ready(new)`.
  - `aFailedRefreshKeepsTheJobs`: from `Ready(old)`, the fake now throws →
    `Ready(old, refreshFailed = true)`.
  - `refreshAfterAnErrorTriesAgain`: `Error(LoadFailed)` → `refresh()` → `Loading` →
    `Ready(jobs)`.
  - `refreshWhileLoadingIsIgnored`: `refresh()` twice before `advanceUntilIdle()` → the
    fake was asked once (`api.sorts.size == 1` after creation's load; Review focus 1).
- [x] **Step 4:** FAIL (doesn't compile).
- [x] **Step 5 (Claude Code): write `FeedViewModel`.** `refresh()` returns early when a
  load is running (keep the `Job` from `launch` and check `isActive`) or when there is no
  repository; else state = `startedState(it)`, load, then `Ready(jobs)` or
  `failedState(it)` + `logError(e)`, catching only the three exceptions.
- [x] **Step 6:** PASS. Walk through with the author: where the coroutine runs, why the
  state is private-mutable, what `init` does on a turn of the phone (nothing: the same
  ViewModel comes back).
- [x] **Step 7:** the checks; commit `feat: FeedViewModel with one StateFlow`.

### Task 3 (app): the screen, pull to refresh, on the phone

New ideas: `collectAsStateWithLifecycle` (watches the `StateFlow` only while the app is
visible); `viewModel(factory = …)` (gets the screen's ViewModel, the same one after a
turn); "route" and "screen" (one composable knows the ViewModel, the other only draws);
`PullToRefreshBox`; a lambda passed down for an event (`onRefresh`; ≈ a C# `Action`
callback); an exhaustive `when` over the sealed state in UI code.

**Files (app repo):**
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/ui/feed/FeedRoute.kt`
- Modify: `…/ui/feed/FeedScreen.kt`, `…/MainActivity.kt`, `app/src/main/res/values/strings.xml`

**Interfaces:**
- Consumes: `FeedViewModel`, `FeedUiState` (Tasks 1–2).
- Produces: `@Composable fun FeedRoute(viewModel: FeedViewModel, header: String, contentPadding: PaddingValues)`;
  `@Composable fun FeedScreen(state: FeedUiState, header: String, onRefresh: () -> Unit, modifier: Modifier = Modifier, contentPadding: PaddingValues = PaddingValues())`.

- [x] **Step 1 (Claude Code): `FeedScreen` draws a state.** A `PullToRefreshBox` around
  the existing `LazyColumn` (opt in to `ExperimentalMaterial3Api` if the compiler asks).
  Its spinner shows for `Loading` and `Ready(refreshing = true)`. The message line:
  `Loading` → `feed_loading`; `Error(NoServer)` → `feed_no_server`; `Error(LoadFailed)`
  → `feed_error`; `Ready(refreshFailed = true)` → `feed_refresh_error`; `Ready` with no
  jobs → `feed_empty`; else none. The rows show for `Ready` only. The `LazyColumn` stays
  in every state (Review focus 4). Previews: Ready, Dark, Empty, Loading, Error, Refresh
  failed. The texts in `strings.xml` as in Global constraints.
- [x] **Step 2 (Claude Code): `FeedRoute` and `MainActivity`.** `FeedRoute` collects
  `viewModel.uiState` with `collectAsStateWithLifecycle()` and passes
  `viewModel::refresh` as `onRefresh`. `MainActivity`: `LiveFeed`, `loadFeed` and `failed`
  go; inside `setContent`, `viewModel<FeedViewModel>(factory = FeedViewModel.factory(repository) { Log.w(TAG, "Couldn't load the feed", it) })`
  and `FeedRoute(…)`. The comment about step 4 becomes "step 8 moves this into Hilt".
- [x] **Step 3:** the checks.
- [x] **Step 4 (Android Studio, phone over USB, Tailscale on): Run ▶.** Check:
  1. "Loading jobs…" with the spinner, then the jobs (as in step 3).
  2. Pull down: the spinner, the list stays, then the fresh list.
  3. Turn the phone (auto-rotate on): the list stays, no "Loading jobs…" (Review focus 3).
  4. Tailscale off, pull: the jobs stay, with "Couldn't refresh…"; Logcat (`JobFinder`)
     shows why.
  5. Close the app (swipe it away), Tailscale still off, open it: the error line; Tailscale
     on, pull from the error: the jobs come (Review focus 4).
- [ ] **Step 5 (optional, PowerShell): the emulator** with
  `emulator -avd <name> -dns-server 100.100.100.100` (open since step 1); Run ▶ on it.
- [x] **Step 6:** the checks; `git grep -n "ts\.net"`; commit `feat: Feed states and pull
  to refresh`, push.

### Task 4: wrap up in this repo

- [x] **Step 1:** fill in the Log below.
- [x] **Step 2:** `docs/history.md` entry (newest first; no deploy this step); in
  `docs/plan-android-app.md` mark step 4 done; add `failedState()` to "Written by me" in
  `CLAUDE.md`.
- [x] **Step 3:** the five checks; commit `docs: Android step 4 done`, push. Offer the
  "where we are" note, then remind `/clear`.

## Log (filled in while doing the step)

- Phone check (Task 3 Step 4): 2026-10-26, over USB, all five checks pass: the load and
  pull to refresh; turning the phone keeps the list (no reload); Tailscale off + pull keeps
  the jobs with "Couldn't refresh…"; a cold start offline shows the error, and pulling
  after Tailscale is back loads the jobs. Pulling with the same jobs looks like nothing
  happened; the Tailscale-off pull is what proves it calls the server.
- Emulator (Task 3 Step 5): skipped (optional; the phone covers it).
- Other findings:
  - 2026-10-26, Task 1: the author asked Claude to write `failedState()`, so it is not in
    "Written by me".
  - Task 3: `messageRes(state)` (state → text id) added beside the plan, with its own unit
    test, so the screen's one piece of logic is tested before step 11's UI tests.
  - The formatter wraps a long `if` expression badly; a small named function
    (`initialState()`) reads better.
  - App commits `e4bc06d`..`aa2bc86`; 49 unit tests. Final review (a fresh reviewer): no
    critical or important findings. Minors left for later: an exception other than the three
    caught (e.g. an empty 200 body) still crashes the app, as in step 3; each turn of the
    phone builds an unused Retrofit client in `onCreate` (step 8, Hilt, removes it);
    `feed_error`'s "Pull down to try again" also shows for a lasting error like a 403.
