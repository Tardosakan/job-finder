# Android step 8: Hilt replaces the manual wiring — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the app builds its objects (the repository, the ViewModels, the error log) through
Hilt instead of by hand in `MainActivity` and `AppNav`. Nothing on screen changes, and the
API doesn't change.

**Architecture:** Hilt makes one object graph for the app (`@HiltAndroidApp` on a new
`JobFinderApp`). One module, `AppModule`, says how to make the two things Hilt can't make
alone: the repository (from the server address; `null` when there is none, as today) and
the `ErrorLog` (Logcat). The three ViewModels become `@HiltViewModel` with `@Inject`
constructors; `JobDetailViewModel` needs the job id at runtime, so it uses **assisted
injection** (Hilt fills in the repository and log, the screen passes the id). `AppNav` asks
for them with `hiltViewModel()`, in the same places as today, so each lives as long as
before: the Feed's in the Activity, Saved's and the detail's in their back stack entry.
The ViewModels' constructors stay usable by hand, so the unit tests keep building them
directly with fakes (that is the point of DI: Hilt in the app, plain objects in tests).

**Tech stack:** Dagger Hilt (`com.google.dagger:hilt-android` + `hilt-android-compiler`
through KSP, the Gradle plugin `com.google.dagger.hilt.android`), KSP
(`com.google.devtools.ksp`), `androidx.hilt:hilt-lifecycle-viewmodel-compose`
(`hiltViewModel()`). Versions: the newest stable on the day, at least Dagger 2.60.1 (2.59+
is needed for AGP 9) and androidx.hilt 1.4.0 (needs AGP ≥ 9.2, we have 9.4.1); KSP's newest
stable from `github.com/google/ksp/releases` that supports AGP 9's built-in Kotlin.

**Spec:** `docs/plan-android-app.md`, step 8 row ("Hilt replaces the manual wiring", no API
change), decision 5 ("Dependency injection: manual first, then Hilt").

## Global constraints

- No visible change: same screens, same texts, same behaviour; the 122 unit tests stay
  green (only the lambdas passed as the error log change shape, Task 2).
- No `kapt` (app `CLAUDE.md`): annotation processing through KSP only. Every version in
  `gradle/libs.versions.toml`.
- `FeedRepository?` stays nullable end to end: `null` = no usable server address, and the
  screens say so as today (`Problem.NoServer`, `DetailProblem.LoadFailed`).
- The repository is a `@Singleton` (one OkHttp client for the app). The `ErrorLog` writes
  `Log.w("JobFinder", message, e)`.
- Each ViewModel keeps its own Logcat message, moved from `AppNav` into the ViewModel:
  Feed "Couldn't load or save the feed", Saved "Couldn't load or mark Saved", detail
  "Couldn't load job $id". `AppNav`'s link failure keeps "Couldn't open $url".
- ViewModel scopes as today: `FeedViewModel` in the Activity's store (outside
  `NavDisplay`), `SavedViewModel` and `JobDetailViewModel` in their entry's store.
- The `factory()` companions go (Hilt makes the factories).
- Checks: app `cmd.exe /c gradlew.bat spotlessCheck lintDebug testDebugUnitTest
  assembleDebug` → `BUILD SUCCESSFUL`; this repo's five checks for the docs.

## Review focus

1. **No server address** (empty or `http://` in `local.properties`): the app must start
   and show the no-server message, not crash because Hilt was given `null`. → Task 2:
   `repositoryFor()`'s tests; the nullable binding is checked by Dagger at build time
   (Task 3's build); phone check 6.
2. **The detail shows the wrong job** (one ViewModel shared by two entries, or the id not
   passed): → Task 3: assisted injection per entry; phone check 2 opens two jobs in a row.
3. **The Feed reloads after a tab trip or a turn of the phone** (its ViewModel moved into
   an entry by mistake): → Task 3: `hiltViewModel()` for the Feed stays outside
   `NavDisplay`; phone checks 3 and 4.
4. **Saved shows an old list** (its ViewModel now kept for the app's life): → Task 3:
   made inside `entry<SavedKey>`; phone check 4.
5. **Failures no longer reach Logcat** (the `ErrorLog` not bound, or a no-op bound): →
   Task 2: `AppModule`'s binding; phone check 5 reads Logcat.

---

### Task 1 (app): Hilt and KSP in the build

New ideas: Gradle plugins vs libraries; an annotation processor (KSP) that writes code at
build time (≈ C# source generators); the `Application` class (one per app, made before any
Activity).

**Files (app repo):**
- Modify: `gradle/libs.versions.toml`, `build.gradle.kts`, `app/build.gradle.kts`,
  `app/src/main/AndroidManifest.xml`, `…/MainActivity.kt`
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/JobFinderApp.kt`

**Interfaces:**
- Produces: `@HiltAndroidApp class JobFinderApp : Application()` (empty body), named in the
  manifest's `<application android:name=".JobFinderApp">`; `MainActivity` gains
  `@AndroidEntryPoint` (still builds its repository by hand in this task).
- Catalog names: versions `hilt`, `hiltAndroidx`, `ksp`; libraries `hilt-android`,
  `hilt-android-compiler`, `androidx-hilt-lifecycle-viewmodel-compose`; plugins
  `hilt-android`, `ksp` (both `apply false` in the root build file, applied in `app`).

- [x] **Step 1 (Claude Code):** look up the versions (Tech stack above), add them to the
  catalog, the plugins and dependencies (`ksp(libs.hilt.android.compiler)`), the app class
  and the two annotations.
- [x] **Step 2:** the checks → `BUILD SUCCESSFUL` (an AGP / KSP mismatch shows here).
- [x] **Step 3 (Android Studio, phone over USB): Run ▶.** The Feed loads as before.
- [x] **Step 4:** commit `build: add Hilt and KSP`.

### Task 2 (app): `ErrorLog`, `AppModule` and `repositoryFor()` (your function)

New ideas: a `fun interface` (≈ a C# delegate type with a name); a Hilt `@Module`
(`@Provides` = "this is how to make one of these"; `@Singleton` = make it once); `?.let`.

**Files (app repo):**
- Create: `…/ErrorLog.kt`, `…/di/AppModule.kt`
- Modify: `…/data/ServerAddress.kt`
- Test: `app/src/test/…/data/ServerAddressTest.kt`

**Interfaces:**
- Produces:
  ```kotlin
  // ErrorLog.kt
  /** Where failures go: Logcat in the app, a list in tests. */
  fun interface ErrorLog { fun log(message: String, e: Exception) }

  // ServerAddress.kt, beside baseUrl()
  /** The repository for server address [raw], or null when [baseUrl] can't use it. */
  fun repositoryFor(raw: String): FeedRepository?

  // di/AppModule.kt
  @Module @InstallIn(SingletonComponent::class)
  object AppModule {
      @Provides @Singleton fun repository(): FeedRepository? = repositoryFor(BuildConfig.SERVER_URL)
      @Provides fun errorLog(): ErrorLog   // Log.w("JobFinder", message, e)
  }
  ```

- [x] **Step 1 (Claude Code): `repositoryFor()` as a `TODO()` stub, and its tests** in
  `ServerAddressTest`: `repositoryForEmptyIsNull` (`""`), `repositoryForHttpIsNull`
  (`"http://asus.example.ts.net"`), `repositoryForHttpsIsARepository`
  (`"https://asus.example.ts.net"` → not null).
- [x] **Step 2:** FAIL (`NotImplementedError`).
- [x] **Step 3: the author writes `repositoryFor()`'s body** (one line). Hints for a
  beginner: `baseUrl(raw)` gives a `String?`: the address, or `null`. `x?.let { … }` runs
  the `{ … }` only when `x` isn't null, with `it` = `x`, and gives what the `{ … }` gives;
  when `x` is null it gives `null` without running it: `"ab"?.let { it.length } == 2`,
  `null?.let { it.length } == null`. The repository is made as `MainActivity` makes it
  today: `FeedRepository(createFeedApi(address))`.
- [x] **Step 4:** PASS; Claude reads it and suggests (not makes) changes.
- [x] **Step 5 (Claude Code): `ErrorLog` and `AppModule`.** The checks; commit `feat:
  ErrorLog, AppModule and repositoryFor() (written by the author)`.

### Task 3 (app): Hilt makes the ViewModels; the manual wiring goes

New ideas: `@HiltViewModel` + `@Inject constructor`; assisted injection (`@AssistedInject`,
`@Assisted`, `@AssistedFactory`) for a value only known at runtime; `hiltViewModel()` and
which store it uses; a lambda for a `fun interface` (`{ _, e -> errors += e }`).

**Files (app repo):**
- Modify: `…/ui/feed/FeedViewModel.kt`, `…/ui/saved/SavedViewModel.kt`,
  `…/ui/detail/JobDetailViewModel.kt`, `…/navigation/AppNav.kt`, `…/MainActivity.kt`
- Test: `FeedViewModelTest.kt`, `FeedDecisionsTest.kt`, `SavedViewModelTest.kt`,
  `JobDetailViewModelTest.kt` (only how the ViewModel is built)

**Interfaces:**
- Consumes: `ErrorLog`, `AppModule`'s bindings (Task 2).
- Produces:
  ```kotlin
  @HiltViewModel
  class FeedViewModel @Inject constructor(
      private val repository: FeedRepository?, private val errorLog: ErrorLog = ErrorLog { _, _ -> }
  ) : ViewModel()                        // SavedViewModel: the same shape
  @HiltViewModel(assistedFactory = JobDetailViewModel.Factory::class)
  class JobDetailViewModel @AssistedInject constructor(
      @Assisted private val id: Long, private val repository: FeedRepository?,
      private val errorLog: ErrorLog = ErrorLog { _, _ -> }
  ) : ViewModel() {
      @AssistedFactory interface Factory { fun create(id: Long): JobDetailViewModel }
  }
  @Composable fun AppNav(header: String, errorLog: ErrorLog)   // no repository
  ```
  In `AppNav`: `val feed: FeedViewModel = hiltViewModel()` where `viewModel(factory = …)`
  is now; `hiltViewModel<SavedViewModel>()` in `entry<SavedKey>`;
  `hiltViewModel<JobDetailViewModel, JobDetailViewModel.Factory>(creationCallback = {
  it.create(key.id) })` in `entry<JobKey>`. `AppNav` gets the `ErrorLog` for "Couldn't
  open $url" from `MainActivity` (`@Inject lateinit var errorLog: ErrorLog`), passed as a
  parameter: `AppNav(header, errorLog)`.

- [x] **Step 1 (Claude Code): the tests first.** In the four test files, the lambdas
  become `ErrorLog`s: `{ errors += it }` → `{ _, e -> errors += e }`. In
  `FeedViewModelTest`, `SavedViewModelTest` and `JobDetailViewModelTest`, the test that
  checks "logged once" also checks the message (the Global constraints' text).
- [x] **Step 2:** FAIL (doesn't compile: the constructors still take a function).
- [x] **Step 3 (Claude Code): the ViewModels** as in Interfaces, each calling
  `errorLog.log(<its message>, e)` where it called `logError(e)`; the `factory()`
  companions go. PASS.
- [x] **Step 4 (Claude Code): `AppNav` and `MainActivity`** as in Interfaces;
  `MainActivity` no longer builds the repository (the "step 8 moves this into Hilt"
  comment goes). `AppNav`'s KDoc loses `@param repository` / `@param logError`.
- [x] **Step 5:** the checks (Dagger checks the whole graph here: a missing or non-null
  binding fails the build).
- [x] **Step 6 (Android Studio, phone over USB, Tailscale on): Run ▶.** Check:
  1. The Feed loads; pull to refresh works.
  2. Open a job, Back, open another: each detail shows its own job.
  3. "Not for me" on a job from its detail: it leaves the Feed, Undo brings it back.
  4. Saved, then Feed: the Feed keeps its scroll spot (not reloaded). "Interested" on a
     job, then Saved: it is there (Saved loaded afresh). Turn the phone on the Feed: the
     list stays. (Undo the Interested in the Feed afterwards, or keep it.)
  5. Tailscale off, pull to refresh: the error as before, and Logcat (filter `JobFinder`)
     shows "Couldn't load or save the feed". Tailscale on.
  6. In `local.properties`, comment out `jobfinder.serverUrl`, Run ▶: the no-server message,
     no crash. Put it back, Run ▶ again.
- [x] **Step 7:** the checks; `git grep -n "ts\.net"`; commit `feat: Hilt builds the
  ViewModels and the repository`, push.

### Task 4: wrap up in this repo

- [x] **Step 1:** fill in the Log below.
- [x] **Step 2:** `docs/history.md` entry (newest first; no deploy in this step); in
  `docs/plan-android-app.md` mark step 8 done; add `repositoryFor()` to "Written by me" in
  `CLAUDE.md` (if the author wrote it).
- [x] **Step 3:** the five checks; commit `docs: Android step 8 done`, push. Offer the
  "where we are" note, then remind `/clear`.

## Not in this step

- Hilt tests (`hilt-android-testing`, a test graph with fakes): they run as instrumented
  or Robolectric tests; they come with step 11's UI tests if needed.
- Steps 6–7's minors (their Logs), unless one bites while trying this step.

## Log (filled in while doing the step)

- Versions pinned (Task 1): Dagger/Hilt 2.60.1, androidx.hilt 1.4.0, KSP 2.3.12 (newest
  stable on 2026-10-26; AGP 9.4.1, Kotlin 2.4.21). No warnings; the app started as before.
- Phone check (Task 3 Step 6): 2026-10-26, over USB: checks 1–6 pass (6: no server
  address shows the no-server message, no crash).
- Other findings:
  - Task 2: the author asked Claude to write `repositoryFor()`, so it is not in "Written
    by me".
  - Task 3: the tests that check "logged" now also check the message (125 unit tests).
  - Final review (a fresh reviewer): no Critical or Important findings. It checked that
    Dagger (KSP) treats the Kotlin `FeedRepository?` as nullable (no null check in the
    generated code; the `@Singleton` keeps a null too) and ran `assembleRelease` (R8):
    builds. Minors left for later: the ViewModels' silent default `ErrorLog { _, _ -> }`
    (only tests use it); `TAG` "JobFinder" in both `MainActivity` and `AppModule`; the
    Feed logs one message for load, save and undo failures; the `ErrorLog` binding has no
    scope (a new lambda per injection, harmless). Not judged: the release APK on a phone;
    Hilt graph tests (step 11).
  - App commits `ef3e67a`..`f5722cc`. No server change, no deploy.
