# Android step 18: add a job in the app — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the phone does what the web Saved page does for hand-added jobs: "＋ Add job" in
Saved's top bar opens a paste form; the job shows "Reading the ad…", then works like any
saved job; a ⋮ menu on its row edits the title/company or removes it; Try again re-reads.

**Architecture:** app only; the server's `/api/added` routes and `/api/saved`'s `added`
and `reading` fields exist (`docs/plan-add-job.md`). `FeedApi` gets the four routes,
`FeedRepository` passes them through, `SavedJob` gets `added` and `reading`. A new
`AddJobKey` screen (its own ViewModel) sits on top of Saved; Saved's ViewModel gets
`readAgain`, `editHeading` and `remove`, and polls while a job is read. A tap on an added
row opens the existing detail screen without its swipe bar.

**Tech Stack:** Kotlin, Jetpack Compose, Navigation 3, Hilt, Retrofit +
kotlinx.serialization (app `job-finder-android`, branch `feat/add-job`).

**Spec:** `docs/superpowers/specs/2026-11-13-android-add-job-design.md`

## Global Constraints

- App checks before every commit (PowerShell, in the app folder):
  `.\gradlew.bat spotlessCheck lintDebug testDebugUnitTest assembleDebug`. Test-first.
- No server change. The new DTO fields have defaults, so an older server still parses.
- Strings in `res/values/strings.xml` only (the app is English), the web's wording
  (`src/job_finder/web/strings/en.toml`, `[added]` and `saved.*`):
  `saved_add` "Add job" (the button; "＋" is the `ic_add` icon), `add_title` "Add a job",
  `add_intro` "Copy the whole ad from anywhere and paste it here. The title, company and
  details are read from it; you can fix the title later.", `add_text_label` "The ad",
  `add_link_label` "Link (optional)", `add_save` "Save", `add_paste` "Paste",
  `add_chars` "%1$d characters", `add_short` "Under 600 characters: too short for a CV,
  but it's saved.", `add_too_long` "That's too long: at most 30,000 characters.",
  `add_failed` "Couldn't save. Try again.", `saved_added` "Added", `saved_added_job`
  "Added job", `saved_reading` "Reading the ad…", `saved_unread` "Couldn't read the ad",
  `saved_more` "More" (the ⋮ button's TalkBack label), `saved_edit` "Edit",
  `saved_remove` "Remove", `saved_remove_confirm` "Remove this job? Its text and CV go
  too.", `saved_cancel` "Cancel", `added_title_label` "Job title",
  `added_company_label` "Company", `saved_action_failed` "Couldn't do that. Try again.",
  `saved_remove_applied` "An applied job stays: it can't be removed."
- Limits as the server's: paste at most `MAX_PASTE_CHARS = 30_000`, short under
  `MIN_AD_CHARS = 600` non-space characters; title 1–200 characters, company 0–200.
- The clipboard is read only when Paste is tapped.
- Test jobs are made up ("Minta Kft.", "Példa Kft."), never a real ad.

## Review Focus

1. **Save tapped twice** (or Save, then ✕ at once) → one job, and the form closes only
   after the server said yes. Test `secondSaveWhileSavingDoesNothing` (Task 3).
2. **The phone turns while typing** a long paste → the text and link stay. Test
   `textSurvivesTheSavedState` (Task 3, `SavedStateHandle`).
3. **An older server** (no `added`, no `reading`) → Saved parses, no ⋮ menu, no reading
   line. Test `savedFromAnOlderServerHasNoAddedJobs` (Task 1).
4. **Remove while a poll is loading** → the removed row does not come back from the older
   list. Test `removedRowStaysGoneAfterAnOlderLoad` (Task 4).
5. **Edit with a blank title** → Save in the dialog is disabled, nothing is sent. Test
   `editSaveDisabledForBlankTitle` (Task 4).

---

### Task 1: the API, the repository and the model

**Files:** `data/network/FeedApi.kt`, `data/network/SavedDto.kt`, create
`data/network/AddedDto.kt`, `data/FeedRepository.kt`, `model/SavedJob.kt`; tests
`data/network/FeedApiTest.kt`, `data/FeedRepositoryTest.kt`, `data/FakeFeedApi.kt`.

**Produces:**
- `AddedInDto(text: String, link: String?)`, `AddedOutDto(decisionId, postingId, short)`
  (`@SerialName` snake case), `HeadingInDto(title: String, company: String?)`.
- `FeedApi`: `@POST("api/added") add(@Body body: AddedInDto): AddedOutDto`;
  `@POST("api/added/{id}/heading") heading(@Path("id") decisionId: Long, @Body body:
  HeadingInDto)`; `readAgain(decisionId)` (`api/added/{id}/read`) and
  `removeAdded(decisionId)` (`api/added/{id}/remove`), both with the JSON header by hand,
  as `makeCv`. The three 204 routes return `Unit`.
- `SavedRowDto.added: Boolean = false`, `SavedRowDto.reading: String? = null`.
- `enum class Reading { READING, FAILED }` in `model/SavedJob.kt`; `SavedJob.added:
  Boolean = false`, `SavedJob.reading: Reading? = null` (last, defaults). `"queued"` and
  `"working"` → `READING`, `"failed"` → `FAILED`, anything else → `null`.
- `FeedRepository`: `addJob(text: String, link: String?): Long` (the decision id; the
  link `null` when blank), `readAgain(decisionId: Long)`, `setHeading(decisionId: Long,
  title: String, company: String?)` (company `null` when blank), `removeAdded(decisionId:
  Long)`.

- [ ] **Step 1: Tests.** `FeedApiTest`: `addSendsTheTextAndLink` (the request body is
  `{"text":"…","link":null}` at `/api/added`; the answer parses), `headingPostsJson`,
  `readAgainAndRemoveSendJsonHeader` (204 → no exception; `Content-Type` is JSON).
  `FeedRepositoryTest`: `savedReadsAddedAndReading` (`"added": true, "reading":
  "working"` → `added`, `READING`; `"failed"` → `FAILED`), `savedFromAnOlderServerHasNoAddedJobs`
  (neither key → `false`, `null`), `blankLinkAndCompanyAreSentAsNull`.
- [ ] **Step 2: Run** `.\gradlew.bat testDebugUnitTest`: FAIL (no such members).
- [ ] **Step 3: Implement** the above; `FakeFeedApi` records the calls.
- [ ] **Step 4: Run** the app checks. **Commit:** `feat: the app reads and sends added jobs`.

### Task 2: **your function** `pasteHint()`

**Files:** create `ui/add/PasteHint.kt`; test `ui/add/PasteHintTest.kt`.

**Produces** (Claude writes this file with `TODO("your function")` as the body, and the
tests; the author writes the body):

```kotlin
/** The most the server takes, in characters, after trimming. */
const val MAX_PASTE_CHARS = 30_000

/** Under this many non-space characters, no CV can be made (the server's MIN_AD_CHARS). */
const val MIN_AD_CHARS = 600

/** What the Add form says under the box. */
sealed interface PasteHint {
    data object Empty : PasteHint              // nothing pasted yet: Save waits
    data class Count(val chars: Int) : PasteHint   // "1,284 characters"
    data class Short(val chars: Int) : PasteHint   // the "too short for a CV" line
    data class TooLong(val chars: Int) : PasteHint // the "too long" line: Save waits
}

/**
 * What to say about [text]: blank (only spaces/newlines) → Empty; over MAX_PASTE_CHARS
 * after trim() → TooLong; fewer than MIN_AD_CHARS non-space characters → Short;
 * otherwise Count. `chars` is the trimmed text's length.
 */
fun pasteHint(text: String): PasteHint
```

- [ ] **Step 1: Tests:** `emptyIsEmpty` (`""`), `onlySpacesIsEmpty` (`"  \n\t "`),
  `aShortAd` (`"Python fejlesztő"` → `Short(16)`), `spacesDontCountForShort` (599 `"a"`
  with spaces between → `Short`), `exactly600IsEnough` (600 `"a"` → `Count(600)`),
  `trimmedBeforeCounting` (`"\n" + 600 "a" + "\n"` → `Count(600)`), `overTheCap`
  (30,001 `"a"` → `TooLong(30001)`), `atTheCap` (30,000 → `Count(30000)`).
- [ ] **Step 2: Run** `.\gradlew.bat testDebugUnitTest --tests "*PasteHintTest"`: FAIL
  (`TODO`). Hand over to the author with a beginner's walk-through (`trim()`,
  `isBlank()`, `length`, `count { !it.isWhitespace() }`, `when` with `->`, returning a
  `data class`).
- [ ] **Step 3: The author writes the body.** Run the tests: PASS.
- [ ] **Step 4: Run** the app checks. **Commit:** `feat: what the Add form says under the
  box (pasteHint, written by the author)`.

### Task 3: the Add form and Saved's "＋ Add job"

**Files:** create `ui/add/AddJobUiState.kt`, `AddJobViewModel.kt`, `AddJobScreen.kt`,
`AddJobRoute.kt`; modify `navigation/Keys.kt`, `navigation/AppNav.kt`,
`ui/saved/SavedScreen.kt`, `ui/saved/SavedRoute.kt`; tests `ui/add/AddJobViewModelTest.kt`,
`ui/add/AddJobScreenTest.kt`, `ui/saved/SavedScreenTest.kt`, `navigation/KeysTest.kt`.

**Consumes:** `FeedRepository.addJob` (Task 1), `pasteHint` (Task 2).

**Produces:**
- `@Serializable data object AddJobKey : NavKey`; `fun MutableList<NavKey>.openAddJob()`:
  `[Feed, Saved, AddJob]`, a second tap adds nothing.
- `AddJobUiState(text: String = "", link: String = "", saving: Boolean = false,
  error: String? = null, @StringRes errorRes: Int? = null)` (the server's words, or ours); `val hint get() = pasteHint(text)`; `val canSave get() =
  !saving && hint !is PasteHint.Empty && hint !is PasteHint.TooLong`.
- `AddJobViewModel(repository: FeedRepository?, savedState: SavedStateHandle,
  errorLog: ErrorLog)` (Hilt, as `SavedViewModel`): `text(value)`, `link(value)`,
  `save()`; `val done: StateFlow<Boolean>` (true once added: the route closes the screen).
  `text` and `link` live in `savedState`. A 422's `problemText(e)` goes to `error`;
  another failure (or a 422 without words) → `errorRes = R.string.add_failed`.
- `SavedScreen` takes `onAdd: () -> Unit` in place of `onMe`; the top bar's action is a
  `FilledTonalButton` (`ic_add` + `saved_add`). `SavedRoute` loses `onMe`.
- `SavedRoute`'s `LaunchedEffect(Unit)` also calls `viewModel.refresh(quiet = true)`, so
  Saved loads again when the form closes (Navigation 3 composes only the top entry; on the
  first visit `refresh()`'s running-load guard skips the second load). Check on the phone.

The screen: a `TopAppBar` with ✕ (`ic_close`, closes), `add_title`, and a `TextButton`
"Save" (`enabled = canSave`); `add_intro`; an `OutlinedTextField` "The ad" (min 8 lines);
a row under it: a `TextButton` Paste (`LocalClipboard`/`ClipboardManager` text, appended
at the end of what is there, nothing when the clipboard has no text) and the hint
(`add_chars`, `add_short`, `add_too_long`; the error colour for the last two); the link
field (`KeyboardType.Uri`); the error, if any, under the box.

- [ ] **Step 1: Tests.** `AddJobViewModelTest`: `saveSendsTrimmedTextAndLink`,
  `doneAfterTheServerSaysYes`, `secondSaveWhileSavingDoesNothing` (a fake that waits:
  one call), `serverRefusalShowsItsWords` (422 with `{"detail": "Paste the ad first."}`
  → `error`, not done), `networkFailureShowsAddFailed`, `textSurvivesTheSavedState` (a
  new ViewModel on the same `SavedStateHandle` has the text and link).
  `AddJobScreenTest`: `saveWaitsForAPaste`, `shortPasteSaysSo`, `pasteFillsTheBox` (a
  test clipboard). `SavedScreenTest`: `addJobButtonCallsOnAdd`, `noMeButtonOnSaved`.
  `KeysTest`: `openAddJobSitsOnSaved`, `openAddJobTwiceAddsOne`.
- [ ] **Step 2: Run** `.\gradlew.bat testDebugUnitTest`: FAIL.
- [ ] **Step 3: Implement**; wire `entry<AddJobKey>` in `AppNav` (its own `hiltViewModel()`;
  `done` → `backStack.close(AddJobKey)`).
- [ ] **Step 4: Run** the app checks. **Commit:** `feat: add a job by pasting it (the form)`.

### Task 4: an added job's row: reading, Try again, ⋮ Edit / Remove

**Files:** `ui/saved/SavedRow.kt`, `ui/saved/SavedScreen.kt`, `ui/saved/SavedRoute.kt`,
`ui/saved/SavedViewModel.kt`, `ui/saved/SavedUiState.kt`; create
`ui/saved/HeadingDialog.kt`; tests `SavedViewModelTest.kt`, `SavedScreenTest.kt`.

**Consumes:** `SavedJob.added`, `SavedJob.reading`, the repository calls (Task 1).

**Produces:**
- `SavedViewModel.readAgain(decisionId: Long)`, `editHeading(decisionId: Long, title:
  String, company: String)`, `remove(decisionId: Long)`. After each: a quiet refresh
  (remove also takes the row out at once). 404 → the row goes + `SavedNotice.NotSaved`;
  remove's 409 → `SavedNotice.RemoveApplied`; other failures → `SavedNotice.ActionFailed`.
- `pollWhileMaking` also polls while any job's `reading == READING`.
- A remove remembers its id until the next load that started after it finished, so a
  load already running can't bring the row back.
- The row: title `job.title.ifBlank { stringResource(saved_added_job) }`; an "Added" tag
  (a small chip, as `StageChip` without icon) before the meta; `READING` → `ic_schedule` +
  `saved_reading` in place of the CV button; `FAILED` → `saved_unread` (error colour) and a
  Try again `TextButton` (`onReadAgain`); the CV button as now otherwise. A ⋮ `IconButton`
  (`saved_more`) at the top right of added rows only, with a `DropdownMenu`: Edit (opens
  `HeadingDialog`), Remove (only when `stage != APPLIED`; opens an `AlertDialog` with
  `saved_remove_confirm`, Remove / Cancel). The ⋮ sits beside the CV icon.
- `HeadingDialog(title: String, company: String?, onSave: (String, String) -> Unit,
  onDismiss: () -> Unit)`: two fields, Save enabled for a title of 1–200 characters after
  trim and a company of at most 200.

- [ ] **Step 1: Tests.** `SavedViewModelTest`: `readAgainThenLoads`,
  `pollsWhileReading`, `editSendsTitleAndCompany`, `removeTakesTheRowOut`,
  `removedRowStaysGoneAfterAnOlderLoad`, `removeAppliedSaysSo` (409),
  `goneJobGoesWithNotSaved` (404 on edit). `SavedScreenTest`: `addedRowShowsTagAndFallbackTitle`,
  `readingRowHasNoCvButton`, `failedReadOffersTryAgain`, `menuOnlyOnAddedRows`,
  `noRemoveForAnAppliedJob`, `removeAsksFirst` (Cancel → nothing; Remove → `onRemove(id)`),
  `editSaveDisabledForBlankTitle`.
- [ ] **Step 2: Run** `.\gradlew.bat testDebugUnitTest`: FAIL.
- [ ] **Step 3: Implement**; the notices' texts in `savedNoticeRes`.
- [ ] **Step 4: Run** the app checks. **Commit:** `feat: an added job's row (reading,
  Try again, Edit, Remove)`.

### Task 5: a tap on an added row opens its detail; Filters loses Me

**Files:** `navigation/Keys.kt`, `navigation/AppNav.kt`, `ui/saved/SavedScreen.kt`,
`ui/saved/SavedRoute.kt`, `ui/detail/JobDetailScreen.kt`, `ui/filters/FiltersScreen.kt`,
`ui/filters/FiltersRoute.kt`; tests `KeysTest.kt`, `SavedScreenTest.kt`,
`JobDetailScreenTest.kt`, `FiltersScreenTest.kt`.

**Produces:**
- `JobKey(val id: Long, val fromSaved: Boolean = false)`; `AppNav` passes
  `canDecide = !key.fromSaved && feedState.canDecide()`.
- `SavedScreen`'s `onOpen: (SavedJob) -> Unit`; `AppNav`: an added job →
  `backStack.openJob(job.postingId, fromSaved = true)` (stack `[Feed, Saved, Job]`), a
  found job → the browser with `job.url`, as now.
- The detail: no "Open ad" button when `job.url` is blank; the title text falls back to
  `saved_added_job` when blank.
- `FiltersScreen` and `FiltersRoute` lose `run`, `onMe` and the status ViewModel; the top
  bar has no action.

- [ ] **Step 1: Tests:** `KeysTest.openJobFromSaved`; `SavedScreenTest.tapOnAddedRowGivesTheJob`
  (and `tapOpensTheAd` still passes for a found job); `JobDetailScreenTest.noOpenAdWithoutALink`,
  `noDecisionBarFromSaved`; `FiltersScreenTest.noMeButtonOnFilters`.
- [ ] **Step 2: Run** `.\gradlew.bat testDebugUnitTest`: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the app checks. **Commit:** `feat: an added job opens its detail;
  no Me button on Filters`.

### Task 6: the phone check, merge, docs

- [ ] **Step 1:** install on the phone (`.\gradlew.bat installDebug`, the phone on the
  cable). The author checks: copy an ad in Chrome → Saved → ＋ Add job → Paste → Save →
  the row says "Reading the ad…", then its title; Edit the company; tap the row (detail,
  no swipe bar); Remove a second test job (asks first); Saved and Filters have no Me
  icon; turning the phone on the form keeps the text.
- [ ] **Step 2:** merge `feat/add-job` into the app's `main` (no-ff), push.
- [ ] **Step 3:** server repo: this plan's Log (rulings, deferred minors),
  `docs/history.md`, `docs/roadmap.md` §8 item 3 ("Android done"), CLAUDE.md "Where we
  are". Commit `docs: Android step 18 done`, push; then /graphify . --update.

## Log

Built 2026-11-13 on the app's `feat/add-job` (`b76cd6c..e1a0d49`), merged as `91e62d0`
and pushed; checked on the phone (the author: "it works"). Executed inline (the author's
choice); one fresh reviewer (Opus) at the end: no Critical, 2 Important, 5 Minor. Rulings,
fixes and deferred minors, from the build ledger:

- Ruling: order changed to T1, T2 prep, T4, T5, then the T2 handover, then T3 — T3 needs pasteHint working and the author writes it; T4/T5 do not depend on it — cost if wrong: none, same commits.
- Task 4: Ruling: removed ids are kept for the ViewModel's life, not "until the next load that started after" — the server deletes the job, so it never comes back anyway; simpler — cost: none.
- Task 4: Ruling: the failed-read Try again has its own string saved_read_again ("Try again") and its own line under the row — the row already holds Mark applied and the CV button — cost: one row taller.
- Task 4: Ruling: add_chars is "%1$s characters" (a formatted number, "1,284") not %1$d — the mockup shows the grouping — cost: none.
- Task 4: Ruling: SavedScreen/SavedRow take the new callbacks with defaults ({}), so previews and older tests stay — cost: a missed wiring compiles; SavedRoute wires all three.
- Task 5: Ruling: also openAdWithALink (a positive control, so noOpenAdWithoutALink's 'not found' means something) and anUnreadAddedJobShowsAddedJob (the detail title fallback the plan names) — cost: none.
- Task 2: Ruling: the author asked Claude to write pasteHint()'s body — not added to CLAUDE.md's "written by me" list — cost: none.
- Task 3: Ruling: new string add_close "Close" for the ✕ (TalkBack) — the plan's list missed it — cost: none.
- Task 3: Ruling: Paste puts the clip on a new line after what is there (not glued on) — two pasted parts of one ad stay apart — cost: an extra newline, trimmed by the server only at the ends.
- Task 3: Ruling: with no server address, Save fails with add_failed (checkNotNull) — the form never opens without Saved having a server anyway — cost: none.
- Task 3: Ruling: extra tests nothingToSaveSendsNothing, refusalWithoutWordsSaysAddFailed, typingClearsTheError, pasteAddsToTheEnd, saveSendsWhenThereIsAnAd, saveWaitsWhileSaving, tooLongSaysSoAndWaits, theServersWordsShow, closeCloses — each pins one behaviour the plan describes.
- Task 3: Ruling: Saved's reload on return is LaunchedEffect(Unit) in SavedRoute — relies on Navigation 3 composing only the top entry; to check on the phone (Task 6) — cost if wrong: the new job shows after a pull to refresh.
- Final: fixed Try again's 409 (already being read) said "An applied job stays" — readAgainWhileBeingReadJustReloads RED→GREEN, suite 499/499 (e1a0d49)
- Final: fixed ✕/Back while saving cancelled the add and dropped the paste — closeWaitsWhileSaving RED→GREEN (+ BackHandler while saving), suite 499/499 (e1a0d49)
- Final: fixed (re-graded Minor→Important: a crash) a huge paste in SavedStateHandle could crash on backgrounding — aHugePasteIsNotKeptInTheSavedState RED→GREEN, suite 499/499 (e1a0d49)
- Final: minor (deferred): save()'s catch for IllegalStateException also catches CancellationException (logs a false fault if the ViewModel is cleared mid-save; now rare, ✕/Back wait).
- Final: minor (deferred): a reload skipped because a poll's load is in flight can miss the new job or an edited title until the next pull (one round-trip window).
- Final: minor (deferred): turning the phone closes the Edit/Remove dialogs (editing/confirming use remember, not rememberSaveable).
- Final: minor (deferred): Paste's coerceToText runs on the main thread and pastes a content:// string for a non-text clip.
- Final: Ruling: Navigation 3 "only the top entry is composed" (the reload on return) — the reviewer confirmed it with these decorators; the phone check confirms it for real — cost: a pull to refresh.
