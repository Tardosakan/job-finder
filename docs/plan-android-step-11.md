# Android step 11: UI tests for the main screens — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** tests that draw the app's main screens (Feed in Cards and List, the detail,
Saved, Filters, Me) with made-up jobs, then tap, swipe and read them as a user would, and
check what the screen shows and which action it reports. They run on the PC inside the
existing checks, with no phone. The last step of the Android path
(`docs/plan-android-app.md`, step 11).

**Architecture:** each test draws one stateless `…Screen` composable (`FeedScreen`,
`CardStack`, `JobDetailScreen`, `SavedScreen`, `FiltersScreen`, `MeScreen`) with a state
built from `sampleJobs` / `sampleJobDetail` and lambdas that write down what they were
called with. No ViewModel, no Hilt, no network: those are covered by the unit tests since
steps 4–8. Texts are found through `R.string` (never typed in English in a test), icons
by their content description; a `testTag` only where neither exists.

**Tech stack:** new: **Robolectric 4.17** (stable, 2026-09-10; checked on Maven Central
2026-10-27): an Android stand-in that runs on the PC's JVM, so Compose tests run in
`testDebugUnitTest`. Already in the build, now also for `test`: `compose-ui-test-junit4`
(from the BOM), `androidx.test.ext:junit` (the `AndroidJUnit4` runner);
`ui-test-manifest` is already `debugImplementation`.

**Spec:** `docs/plan-android-app.md`, step 11, decision 5 ("Compose UI tests come as their
own step").

## Decided with the author (2026-10-27)

1. **On the PC with Robolectric**, not on the phone: the tests are part of every commit's
   checks (`testDebugUnitTest`). Device tests (`connectedDebugAndroidTest`) are not set up
   in this step.

## Claude's calls (in this plan)

2. **Screens, not the whole app:** tests draw one `…Screen` with a made-up state. The
   back stack is already tested as plain lists (`KeysTest`); a whole-app test would need
   Hilt's test setup and a fake server, more new ideas than one step should hold.
3. **Find things the way a user (and TalkBack) does:** by text from `R.string` and by
   content description. That also checks the accessibility labels. A small helper in the
   tests, `text(R.string.x)`, reads a string from the app's resources.
4. **Check the callback, not only the screen:** a tap test checks that the lambda got the
   right id and choice (`onDecide(7, LIKE)`), so a button wired to the wrong job fails.
5. **One test file per screen**, beside the existing unit tests
   (`app/src/test/java/…/ui/<screen>/<Screen>ScreenTest.kt`).

## Global constraints

- Made-up jobs only (`sampleJobs`, `sampleJobDetail`, or new ones in the test), never a
  real ad.
- No new `testTag`s unless a node has no text and no content description; each one added
  is named in the Log.
- No change to what the app shows. If a test finds a bug, the fix is its own commit,
  named in the Log.
- Checks: app `cmd.exe /c gradlew.bat spotlessCheck lintDebug testDebugUnitTest
  assembleDebug` → `BUILD SUCCESSFUL`; this repo's five checks for the docs commits.

## Review focus

1. **A test that passes while checking nothing** (finds a node but never asserts, or an
   assert on the wrong node) → each new test is first seen failing: Step 2 of each task
   breaks the screen on purpose or asserts the opposite, and the test must go red.
2. **Flaky tests** (animations, the swipe's spring) → swipes use `performTouchInput {
   swipeRight() }` with the test clock (`mainClock`); each test file runs 3 times in a
   row green in Task 2.
3. **Strings typed in English in the tests** → `git grep` in Task 6 for quoted UI words
   in `src/test/…/*ScreenTest.kt`.
4. **The checks get slow** → note `testDebugUnitTest`'s time before and after in the Log.

---

### Task 1 (app): Robolectric, and a first test (Me's greeting)

New ideas: **Robolectric** (a fake Android that runs on the PC: in C#, like testing a
Blazor component with **bUnit**, which draws it without a browser); the **compose test
rule** (`createComposeRule()`: it draws a composable in the test, ≈ bUnit's
`RenderComponent<T>()`); **finders and assertions**
(`onNodeWithText("…").assertIsDisplayed()`, ≈ `cut.Find("h1").MarkupMatches(…)`).

**Files (app repo):**
- Modify: `gradle/libs.versions.toml` (`robolectric = "4.17"`, the library),
  `app/build.gradle.kts` (`testImplementation`: Robolectric, the Compose BOM platform,
  `compose-ui-test-junit4`, `androidx-junit`; `testOptions.unitTests.isIncludeAndroidResources
  = true`)
- Create: `app/src/test/java/…/ui/UiTest.kt` (the `text(@StringRes id)` helper),
  `app/src/test/java/…/ui/me/MeScreenTest.kt`, maybe
  `app/src/test/resources/robolectric.properties` (see Step 3)

**Interfaces:**
```kotlin
// ui/UiTest.kt (test source set)
/** The app's string [id], as the screen shows it (no English typed in tests). */
fun text(@StringRes id: Int, vararg args: Any): String

// ui/me/MeScreenTest.kt
@RunWith(AndroidJUnit4::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)   // Robolectric draws for real: Compose needs it
class MeScreenTest {
    @get:Rule val compose = createComposeRule()
    @Test fun showsTheGreeting()
}
```
- [x] **Step 1:** the build changes; one test: `MeScreen(greeting = "Good evening", …)` →
  the node with that text is displayed.
- [x] **Step 2:** run `cmd.exe /c gradlew.bat testDebugUnitTest --tests
  "io.github.tardosakan.jobfinder.ui.me.MeScreenTest"` (full class name: `cmd.exe`
  expands `*` patterns, 10b's Log) → PASS; then change the expected text → FAIL (the
  test really looks).
- [x] **Step 3:** if Robolectric says it doesn't know SDK 37: `robolectric.properties`
  with `sdk=36` (it tests against the newest Android it has; the app's code is the same).
  Note it in the Log.
- [x] **Step 4:** the checks (note `testDebugUnitTest`'s time before the change and now);
  commit `test: Robolectric and the first Compose UI test`.

### Task 2 (app): the Feed's cards: tap, swipe, and your test

New ideas: **gestures in a test** (`performTouchInput { swipeRight() }`, ≈ simulating a
drag in a UI automation test, but without a window); the **test clock**
(`compose.mainClock`: the test decides when animations move on).

**Files (app repo):**
- Create: `app/src/test/java/…/ui/feed/CardStackTest.kt`

**Interfaces:**
```kotlin
class CardStackTest {
    @Test fun showsTheTopJobsTitle()
    @Test fun tapOpensTheTopJob()            // onJobClick(top.id)
    @Test fun swipeRightLikesTheTopJob()     // onDecide(top.id, Swipe.LIKE)
    @Test fun swipeLeftPassesTheTopJob()     // your test
    @Test fun aShortDragDecidesNothing()     // a drag under the threshold: no onDecide
}
```
- [x] **Step 1 (Claude Code):** the first three tests and `aShortDragDecidesNothing`;
  `swipeLeftPassesTheTopJob` as an empty test with a `TODO()`.
- [x] **Step 2:** run → the four PASS, the TODO one FAILS. Break-check: swap LIKE and
  PASS in `CardStack` locally (not committed) → the swipe test goes red; swap back.
- [x] **Step 3: the author writes `swipeLeftPassesTheTopJob`** (5–8 lines; the author asked Claude to write it). Hints for a
  beginner:
  - A test has three parts: **set up** (draw the screen), **act** (do what a user does),
    **check** (look at the result). Copy the shape of `swipeRightLikesTheTopJob` above it.
  - `var decided: Pair<Long, Swipe>? = null` is a box that starts empty (`null`). The
    `onDecide` lambda fills it: `onDecide = { id, swipe -> decided = id to swipe }`.
    `id to swipe` makes a pair of two values.
  - `compose.onNodeWithText(job.title).performTouchInput { swipeLeft() }` finds the card
    by its title and drags it to the left.
  - `assertEquals(expected, actual)` fails the test when the two differ. Here the
    expected value is `sampleJobs.first().id to Swipe.PASS`.
- [x] **Step 4:** PASS; Claude reads it and suggests (not makes) changes. Run the class
  3 times → green each time (Review focus 2).
- [x] **Step 5:** the checks; commit `test: the Feed's cards`.

### Task 3 (app): the Feed screen: List, the empty Feed, Undo

**Files (app repo):**
- Create: `app/src/test/java/…/ui/feed/FeedScreenTest.kt`

**Interfaces:**
```kotlin
class FeedScreenTest {
    @Test fun listShowsEveryJobAndTapOpensIt()      // view = LIST: titles; tap → onJobClick
    @Test fun theSwitchAsksForTheList()             // tap "List" → onView(FeedView.LIST)
    @Test fun emptyFeedSaysDoneAndOpensFilters()    // jobs empty, hidden 3: done text,
                                                    // "hide 3" text, Check filters → onFilters
    @Test fun noDoneTextWhileTheRunIsGoing()        // runInProgress: no done text
    @Test fun aLikeOffersUndo()                     // notice = Liked: snackbar, Undo → onUndo
    @Test fun errorShowsItsMessage()                // Error(…) → messageRes's text
    @Test fun barOpensSavedFiltersAndMe()           // the three icons → their lambdas
}
```
- [x] **Step 1:** the tests.
- [x] **Step 2:** run → PASS; break-check one (e.g. expect `hidden` 4) → FAIL.
- [x] **Step 3:** the checks; commit `test: the Feed screen`.

### Task 4 (app): the detail and Saved

**Files (app repo):**
- Create: `app/src/test/java/…/ui/detail/JobDetailScreenTest.kt`,
  `app/src/test/java/…/ui/saved/SavedScreenTest.kt`

**Interfaces:**
```kotlin
class JobDetailScreenTest {
    @Test fun showsTheJob()                     // title, company, a "Why this score" line
    @Test fun buttonsDecide()                   // Interested → onDecide(LIKE); Not for me → PASS
    @Test fun errorOffersRetry()                // Error → retry button → onRetry
    @Test fun backGoesBack()
}
class SavedScreenTest {
    @Test fun showsTheSavedJobs()
    @Test fun markAppliedSendsTheDecisionId()   // → onMarkApplied(decisionId)
    @Test fun emptySavedSaysSo()
}
```
- [x] **Step 1:** the tests (made-up `SavedJob`s in the test file).
- [x] **Step 2:** run → PASS; break-check one → FAIL.
- [x] **Step 3:** the checks; commit `test: the detail and Saved`.

### Task 5 (app): Filters and Me

**Files (app repo):**
- Create: `app/src/test/java/…/ui/filters/FiltersScreenTest.kt`
- Modify: `app/src/test/java/…/ui/me/MeScreenTest.kt`

**Interfaces:**
```kotlin
class FiltersScreenTest {
    @Test fun showsTheHiddenCountAndEveryRule()  // the plural headline; labels, effects, hides
    @Test fun noRulesSaysSo()                    // Filters with empty lists → filters.empty
}
class MeScreenTest {  // + showsTheGreeting from Task 1
    @Test fun lightAsksForTheLightTheme()        // tap Light → onTheme(ThemeChoice.LIGHT)
    @Test fun filtersItemOpensFilters()
    @Test fun aWarningRunShowsItsProblems()      // each problem line; an OK run: no banner
}
```
- [x] **Step 1:** the tests.
- [x] **Step 2:** run → PASS; break-check one → FAIL.
- [x] **Step 3:** the checks; `git grep` for typed UI words in the `*ScreenTest.kt`
  files (Review focus 3); commit `test: Filters and Me`, push.

### Task 6: wrap up in this repo

- [x] **Step 1:** fill in the Log below.
- [x] **Step 2:** `docs/history.md` entry (newest first; no deploy in this step); in
  `docs/plan-android-app.md` mark 11 done (the Android path is finished); in the app
  repo's `CLAUDE.md`, one line on where the UI tests live and how to run one class.
- [x] **Step 3:** the five checks; commit `docs: Android step 11 done`, push. Offer the
  "where we are" note, then remind `/clear`.

## Not in this step (later)

- Tests on the phone or emulator (`connectedDebugAndroidTest`): same test code, another
  runner; worth it when something only breaks on a real device.
- Whole-app tests through `AppNav` with Hilt's test setup and a fake server.
- Screenshot tests (comparing pictures of the previews).
- Steps 6–8's, 10a's and 10b's minors (their Logs).

## Log (filled in while doing the step)

- `testDebugUnitTest` time (`--rerun`): before 4 s (188 tests), after Task 1 15 s (189),
  at the end 23 s (216: 28 UI tests); Robolectric's start is most of it.
- Robolectric SDK: 4.17 runs Android 17 (SDK 37), no `robolectric.properties` needed.
- Other findings:
  - Task 1: `createComposeRule()` is deprecated; the current one is
    `androidx.compose.ui.test.junit4.v2.createComposeRule` (a `StandardTestDispatcher`).
    Two build fixes: the JDK must open `jdk.internal.access` to Robolectric
    (`unitTests.all { jvmArgs(…) }`), and `ui-test-junit4` brings Espresso 3.5.0, which calls
    `InputManager.getInstance()` (gone in new Android): Espresso 3.7.0 added to `test`.
    App commit `2313678`.
  - Task 2: the author asked Claude to write `swipeLeftPassesTheTopJob`. Finding a card by
    its title finds the whole card (the merged tree), so swipes use the card's width. The
    break-check (LIKE and PASS swapped in `swipeOnRelease`) turned the swipe test red; 3
    runs green. ktlint wraps a `{}` default lambda over two lines: write `{ _ -> }`.
    App commit `1d60a2f`.
  - Task 3: all 7 green at once; a `calls` list records the lambdas in order. The Undo
    snackbar is found and tapped under the test clock (no waiting needed). A `plural()`
    helper beside `text()`. Break-check (expect 4 hidden, shown 3) → red. App commit
    `2774133`.
  - Task 4: 9 tests (the detail gained `goneOffersNoRetry`, Saved `tapOpensTheAd`). The
    detail's reasons sit below the screen: `performScrollToNode(hasText(…))` on the list
    first. Made-up `SavedJob`s with named arguments (ktlint puts each on its own line).
    Break-check (LIKE and PASS swapped in the expected calls) → red. App commit `d84a3d9`.
  - Task 5: 7 tests (Me gained `aGoodRunShowsNoBanner`). `plural()` takes extra values for
    the warning headline (time and count). Filters scrolls to each line (`seen()`).
    Break-check (8 new jobs expected, 9 shown) → red. No UI words typed in the tests, no
    `testTag` added. App commit `dbaad08`, pushed.
