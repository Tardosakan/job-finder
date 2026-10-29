# Android step 13: the author's phone fixes (part 1) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement
> this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** four fixes from the author's phone use (2026-10-29): a permanent Undo on the
cards and a short snackbar, List's sorts, Saved split into Saved and Applied, and screens
that open with their last data instead of a spinner.

**Architecture:** app only; the server already sends everything (`GET /api/feed?sort=`,
`SavedRowOut.applied`). No new library.

## The author's list (2026-10-29) and where each item goes

| Item | Here? |
|------|-------|
| Undo stays too long | Task 1 |
| An Undo button between Not interested and Interested (the author's idea) | Task 1 |
| List has no sort | Task 2 (recommended, salary, newest, experience) |
| Saved has no Applied part | Task 3 |
| Switching pages shows a spinner and lags | Task 4 |
| Filters: nothing to pick | Later: its own plan (a server endpoint that saves the job types) |
| CV: one language at a time, an edit that changes both, an edit button | Later: its own design (the server must translate an edit) |
| Sort by distance | Later: needs a home place and each job's place as a distance |
| Pick the CV on profession.hu | Built in step 12 (picker ☰ → Job Finder → Approved CVs); still to try on a real application |

## Claude's calls

1. **Cards: Undo is a button, not the snackbar's action.** The bar is
   `Not interested | Undo | Interested`; Undo is an outlined icon button, disabled when
   there is nothing to undo, enabled until the next decision or a successful Undo (as the
   web's `decide_bar`). The Cards snackbar then says "Liked" / "Passed" only.
2. **List keeps Undo in the snackbar** (no bar there), and every snackbar shows for
   **4 s** (`withTimeoutOrNull` around an `Indefinite` snackbar), whatever the phone's
   accessibility timeouts. A new decision starts a new 4 s (the notice carries a counter,
   so two Likes in a row are two notices).
3. **Sorts are the server's** (`score`, `salary`, `newest`, `experience`), as chips above
   List, labels as the web's (`list.sort.*`). Cards always ask for `score`. The chosen sort
   is kept with `rememberSaveable` (like Cards | List), not in DataStore.
4. **Saved: two headed groups in one list**, "Saved" (no `applied` date) then "Applied"
   (newest applied first), each with its count; a group with no rows is left out. Mark
   applied moves the row to Applied when the server answers.
5. **Last data first:** the repositories keep the last answer in memory (Saved, Filters,
   the master CV view, a job's detail by id). A new ViewModel starts `Ready` from it and
   refreshes quietly (no spinner); with nothing kept it starts `Loading` as now. Nothing is
   written to disk.

---

### Task 1: Undo on the cards, a 4 s snackbar

**Files:** `ui/feed/FeedUiState.kt`, `ui/feed/FeedViewModel.kt`, `ui/feed/CardStack.kt`,
`ui/feed/FeedScreen.kt`, `ui/feed/FeedRoute.kt`, `res/values/strings.xml`; tests
`FeedViewModelTest.kt`, `CardStackTest.kt`, `FeedScreenTest.kt`.

- [x] **Step 1: Tests:** ViewModel: after a saved decision `canUndo` is true; after Undo
  false; after a failed save false. CardStack: the Undo button is disabled with
  `canUndo = false`, a tap calls `onUndo` with `true`. FeedScreen: in Cards the snackbar has
  no action; the snackbar is gone after 4 s (advance the test clock).
- [x] **Step 2: Implement:** `Ready.canUndo` (set where `last` is set and cleared);
  `Ready.noticeId: Long` bumped with every notice, the `LaunchedEffect` keyed on it;
  CardStack takes `canUndo` and `onUndo`; FeedScreen picks the action by view.
- [x] **Step 3: Run** the app checks. **Commit:** `feat: an Undo button on the cards, a 4 s snackbar`.

### Task 2: List's sorts

**Files:** `ui/feed/FeedViewModel.kt`, `ui/feed/FeedScreen.kt`, `ui/feed/FeedRoute.kt`,
`ui/feed/FeedSort.kt` (new: the enum and its labels), `res/values/strings.xml`; tests
`FeedViewModelTest.kt`, `FeedScreenTest.kt`.

- [x] **Step 1: Tests:** `setSort(SALARY)` asks the fake API for `"salary"` and keeps the
  rows on screen while it loads; the same sort again does nothing; List shows four chips
  with the chosen one checked; Cards shows none.
- [x] **Step 2: Implement:** `enum class FeedSort(val api: String)`; the ViewModel keeps
  the sort and `refresh()` sends it; the route sends `SCORE` for Cards and the chosen one
  for List.
- [x] **Step 3: Run** the app checks. **Commit:** `feat: List's sorts`.

### Task 3: Saved and Applied

**Files:** `ui/saved/SavedScreen.kt`, `ui/saved/SavedGroups.kt` (new),
`res/values/strings.xml`; tests `SavedGroupsTest.kt` (new), `SavedScreenTest.kt`.

- [x] **Step 1: Tests:** `savedGroups()`: no applied date → Saved, in the server's order;
  an applied date → Applied, newest first; empty groups left out. Screen: both headings with
  counts; marking a row applied moves it under Applied.
- [x] **Step 2: Implement** `savedGroups(jobs: List<SavedJob>): List<SavedGroup>` and draw
  each group as a heading item plus its rows.
- [x] **Step 3: Run** the app checks. **Commit:** `feat: Saved split into Saved and Applied`.

### Task 4: screens open with their last data

**Files:** `data/FeedRepository.kt`, `data/CvRepository.kt`, `ui/saved/SavedViewModel.kt`,
`ui/filters/FiltersViewModel.kt`, `ui/cv/MasterCvViewModel.kt`,
`ui/detail/JobDetailViewModel.kt`; tests: each ViewModel's test file, `FeedRepositoryTest.kt`.

- [x] **Step 1: Tests:** a repository that answered once keeps that answer; a new
  ViewModel over it starts `Ready` with it and no spinner, then shows the fresh answer; a
  failed quiet refresh keeps the kept rows (marked `refreshFailed` as now).
- [x] **Step 2: Implement:** a `last…` property per answer in the repository, set on each
  successful call; each ViewModel's first state reads it.
- [x] **Step 3: Run** the app checks. **Commit:** `perf: screens open with their last data`.

### Task 5: docs, install, the phone check

- [x] Ticks here, the Log below, `docs/history.md`, `CLAUDE.md`'s "Where we are"; the
  later items stay in the table above and go to `docs/roadmap.md` §8.
- [x] Install on the phone; the author checks: the Undo button, the snackbar gone after
  4 s, each sort, Saved/Applied, Saved/Filters/Detail opening without a spinner on the
  second visit.

## Log

- **2026-10-29, Tasks 1–4 built** (app branch `step-13`: `9d30e8d`, `d138c60`, `83b5b95`,
  `cf1972c`; all app checks `BUILD SUCCESSFUL`). Calls made while building:
  - `canUndo` is its own `StateFlow` in `FeedViewModel`, not a `Ready` field (the tests
    compare whole `Ready` states).
  - No notice counter: a second Like within 4 s keeps the snackbar already showing.
  - Over the cards there is **no** Liked/Passed snackbar at all: it covered the new Undo
    button. List keeps it, with Undo. With no card left the snackbar offers Undo again.
  - "score" is labelled **Recommended** (the app shows no score).
  - Applied keeps the server's order: the API sends only the "Applied 22 Oct" text.
  - A job's detail that fails its quiet reload stays on screen, except a 404 (gone).
- **2026-10-29, final review** (a fresh reviewer over the whole branch): one critical find,
  fixed in `f71b7ed`: `sort` was declared below `init`, so on the phone (where
  `viewModelScope` starts the load inside the constructor) the first load read it unset and
  the Feed never loaded. `FeedStartTest` (an unconfined dispatcher, like the phone) was red,
  then green; 323 tests pass. Deferred minor: after Mark applied, the kept Saved list is the
  old one, so the next visit shows that job under Saved for a moment, until the quiet reload.

- **2026-10-29, phone check:** the author installed the build and checked it: looks good.
