# Android step 9: swipe cards — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the Feed tab shows the jobs as a stack of cards. Drag the top card right =
Interested, left = Not for me; a short drag springs back; a tap opens the detail. A
**Cards | List** switch on top of the Feed changes only the part below it: same page, same
jobs, same snackbar and Undo. No API change.

**Architecture:** all of it is UI. `FeedViewModel` already has `decide(id, swipe)` and
`undo()` (step 6), so a swipe is just another way to call `decide()`. The switch's choice
(`FeedView.CARDS` / `LIST`) is screen state, kept with `rememberSaveable` in `FeedRoute`
(it survives a turn of the phone and a trip to Saved; it is not kept after the app closes:
settings come with DataStore in step 10). `FeedScreen` gets a fixed top (header, the
switch, the message line) and below it either the list (as today) or a new `CardStack`.
`CardStack` draws the top card and the next one behind it, plus the two decision buttons
under them. The top card's horizontal offset is an `Animatable`, owned by `CardStack` so
the buttons can fly the card out too; the drag is read with `pointerInput` +
`detectHorizontalDragGestures` and drawn with `graphicsLayer` (move + tilt, no re-layout).
A release past 30 % of the card's width flies it out and then calls `decide()`; the rule
that says which way is a pure function, `swipeOnRelease()` (your function).

**Tech stack:** nothing new in the build. Compose foundation (`pointerInput`,
`detectHorizontalDragGestures`), Compose animation (`Animatable`, `spring`, `tween`),
`graphicsLayer`, Material 3 `SingleChoiceSegmentedButtonRow`, all from the Compose BOM
2026.09.00 already in the catalog.

**Spec:** `docs/plan-android-app.md`, step 9 row ("Swiping cards (drag gestures)", no API
change). The web's behaviour to copy: `src/job_finder/web/static/swipe.js` (threshold 30 %,
intent shown from 40 px, tilt ≤ 3°), its decisions in `docs/plan-phase-7-cards.md` §2.

## Decided with the author (2026-10-27)

1. **The card shows the Feed row's fields**: the score, title, the meta line (company ·
   place · work mode), the salary. That is what `/api/feed` sends, so the server doesn't
   change. The web card's richer front (facts, tasks, requirements, posted date) comes with
   step 10's layout work. A tap opens the full detail.
2. **A Cards | List switch on one page**: the header and the switch stay; only the part
   below changes between the card stack and the list. Cards is the default, as on the web.
   The switch looks like the web's Dark | Light switch on the Me page (Task 1).

## Global constraints

- No API change, no deploy. The 125 unit tests stay green.
- No new library. Every visible text in `strings.xml`.
- The list view looks and works as today, except that the header no longer scrolls away
  (it sits above the switch, outside the list).
- Decisions go only through `FeedViewModel.decide()`; nothing new in the ViewModel.
  Undo puts the job back on top of the stack (it goes back at its old index, which is 0
  for the top card).
- Pull to refresh works in both views (the cards sit in a `LazyColumn` item that fills it,
  so a vertical drag still reaches the refresh).
- Numbers, as on the web: release threshold 30 % of the card's width; the intent label
  from 40 dp; tilt = offset / 20 dp degrees, at most 3°. Fly-out: `tween(200)` to 1.5 ×
  the card's width; spring back: `spring()`.
- Checks: app `cmd.exe /c gradlew.bat spotlessCheck lintDebug testDebugUnitTest
  assembleDebug` → `BUILD SUCCESSFUL`; this repo's five checks for the docs.

## Review focus

1. **A tap turns into a decision, or a drag opens the detail**: → Task 3: the drag only
   starts after the touch slop (`detectHorizontalDragGestures`), the tap is `clickable`;
   phone check 2.
2. **The next card appears already moved or tilted** (the old card's offset kept): → Task
   3: the `Animatable` is made per job (`remember(job.id)`), and `key(job.id)` around the
   card; phone check 3 swipes several in a row.
3. **A vertical drag on a card no longer refreshes or scrolls**: → Task 3: only horizontal
   drags are taken; phone check 4.
4. **A fast second swipe or button tap decides the next job by mistake, or the same job
   twice**: → Task 3: while a card flies out, the drag and the buttons are ignored; phone
   check 3.
5. **Undo doesn't bring the card back** (or brings it back off screen): → Task 3: a put
   back job gets a fresh `Animatable` at 0; phone check 5.

---

### Task 1 (app): the Cards | List switch and a still card stack

New ideas: `rememberSaveable` (state that survives a turn of the phone; ≈ a C# view's
state you save in `OnSaveInstanceState`/restore yourself, done for you here); a segmented
button; `Box` for things drawn on top of each other (≈ a WPF `Grid` with all children in
one cell); `LazyItemScope.fillParentMaxSize()`.

**Files (app repo):**
- Create: `…/ui/feed/FeedView.kt`, `…/ui/feed/CardStack.kt`, `…/ui/feed/JobCard.kt`
- Modify: `…/ui/feed/FeedScreen.kt`, `…/ui/feed/FeedRoute.kt`, `res/values/strings.xml`

**Interfaces:**
- Produces:
  ```kotlin
  // FeedView.kt
  /** What the Feed shows below its switch. */
  enum class FeedView { CARDS, LIST }

  // JobCard.kt: one card's face (no gesture); tap: onClick
  @Composable fun JobCard(job: Job, onClick: () -> Unit, modifier: Modifier = Modifier)

  // CardStack.kt: the top card, the next one behind it, the two buttons under them
  @Composable fun CardStack(
      jobs: List<Job>, onJobClick: (Long) -> Unit, onDecide: (Long, Swipe) -> Unit,
      modifier: Modifier = Modifier
  )

  // FeedScreen gains
  view: FeedView, onView: (FeedView) -> Unit, onDecide: (Long, Swipe) -> Unit
  ```
  `FeedRoute`: `var view by rememberSaveable { mutableStateOf(FeedView.CARDS) }`, and
  `onDecide = viewModel::decide`.
- Strings: `feed_view_cards` "Cards", `feed_view_list` "List"; the buttons reuse
  `detail_pass` / `detail_like`.
- The switch looks like the web's (the Me page's Dark | Light, the Feed's Cards | List):
  a pill with an outline, two halves, the chosen one filled, an icon before each word.
  Material 3's `SegmentedButton` draws that; its `icon` slot shows our icon in both halves
  (not its default check mark). Icons as on the web: new vector drawables `ic_cards`
  (Material Symbols "style") and `ic_list` ("view_list"), made like step 7's tab icons.
  It sits centred above the cards or the list, under the header.
- The card: a Material 3 `ElevatedCard`, the score top right (`ScoreText`), the title
  (`titleLarge`, wraps), the meta line, the salary at the bottom. The card behind is drawn
  slightly smaller and lower (`graphicsLayer { scaleX = 0.95f; scaleY = 0.95f;
  translationY = … }`), so it peeks out under the top one. With no jobs, `CardStack` draws
  nothing (the message line already says "No jobs yet").

- [x] **Step 1 (Claude Code):** `FeedView`, `JobCard`, `CardStack` with the buttons
  deciding straight away (no animation yet), the switch and the new layout in
  `FeedScreen`; previews (cards, list, dark, a long title at font scale 2, the last card).
- [x] **Step 2:** the checks → `BUILD SUCCESSFUL`.
- [x] **Step 3 (Android Studio, phone over USB): Run ▶.** Cards show; the buttons decide
  (snackbar, Undo brings the card back); a tap opens the detail; List shows the list;
  pull to refresh works in both; turn the phone: the chosen view stays.
- [x] **Step 4:** commit `feat: Cards | List switch with a card stack`.

### Task 2 (app): `swipeOnRelease()` (your function)

New ideas: none new in Kotlin; a pure function that holds the rule, tested alone, so the
gesture code only asks it (the same split as `putBack()` and the ViewModel).

**Files (app repo):**
- Create: `…/ui/feed/Swiping.kt`
- Test: `app/src/test/…/ui/feed/SwipingTest.kt`

**Interfaces:**
- Produces:
  ```kotlin
  /** Share of the card's width a drag must pass for a release to decide (as on the web). */
  const val SWIPE_THRESHOLD = 0.3f

  /**
   * What releasing the card at [offsetX] (pixels, + = right) decides, on a card [width]
   * pixels wide: LIKE past the threshold to the right, PASS past it to the left, `null`
   * (spring back) otherwise. Exactly at the threshold is not past it.
   */
  fun swipeOnRelease(offsetX: Float, width: Float): Swipe?

  /** The card's tilt in degrees for [offsetX] dp: offset / 20, at most 3 either way. */
  fun tiltFor(offsetX: Float): Float          // Claude writes this one

  /** The intent the card shows while dragged: from 40 dp on, else `null`. */
  fun intentFor(offsetX: Float): Swipe?        // Claude writes this one
  ```

- [x] **Step 1 (Claude Code):** `swipeOnRelease()` as a `TODO()` stub, `tiltFor()` and
  `intentFor()` written, and their tests: `swipeOnRelease` at 0, just under and just over
  30 % both ways, exactly 30 % (`null`), and a card of width 0 (`null`, never a decision);
  `tiltFor` at 0, 40, −40, 200 (3) and −200 (−3); `intentFor` at 39, 40, −40.
- [x] **Step 2:** FAIL (`NotImplementedError`).
- [x] **Step 3: the author writes `swipeOnRelease()`'s body** (3–5 lines). Hints for a
  beginner:
  - `when { … }` with no value after `when` is a list of conditions, checked top to
    bottom; the first true one gives the result, `else` catches the rest:
    `when { n > 10 -> "big"; n < 0 -> "negative"; else -> null }`.
  - The limit is `width * SWIPE_THRESHOLD` (a `Float` times a `Float`). Left is a negative
    offset, so the left test compares with minus the limit: `offsetX < -limit`.
  - "Past" means strictly greater (`>`), so exactly at the limit is `null`. With
    `width = 0f` the limit is 0, and an offset of 0 is not past it.
- [x] **Step 4:** PASS; Claude reads it and suggests (not makes) changes.
- [x] **Step 5:** the checks; commit `feat: swipeOnRelease() (written by the author)`.

### Task 3 (app): the drag, the fly-out, the spring back

New ideas: `pointerInput` (≈ handling WPF `ManipulationDelta` / touch events on an
element, but the handler is a coroutine that waits for each event); `Animatable` (≈ a WPF
`DoubleAnimation` on a `TranslateTransform.X`, but you can also set its value by hand
while the finger moves, then animate from there); `graphicsLayer` (≈ `RenderTransform`:
moves and turns what is drawn without re-measuring the layout); `key()` (tells Compose
"this is a different card now", so its remembered state starts fresh);
`rememberCoroutineScope()` (to start an animation from a button's click).

**Files (app repo):**
- Modify: `…/ui/feed/CardStack.kt`, `…/ui/feed/JobCard.kt`, `res/values/strings.xml`

**Interfaces:**
- Consumes: `swipeOnRelease()`, `tiltFor()`, `intentFor()` (Task 2).
- In `CardStack`, for the top job:
  ```kotlin
  key(top.id) {
      val offset = remember { Animatable(0f) }   // pixels, + = right
      var leaving by remember { mutableStateOf(false) }
      // fly(swipe): leaving = true; offset.animateTo(±1.5 × width, tween(200)); onDecide(top.id, swipe)
      // drag: snapTo(offset + delta) while moving; on end swipeOnRelease() → fly or spring back to 0
  }
  ```
  The card's modifier: `graphicsLayer { translationX = offset.value; rotationZ =
  tiltFor(offset in dp) }`, then `pointerInput(top.id) { detectHorizontalDragGestures(…) }`
  (ignored while `leaving`), then the click. The buttons call the same `fly()` (ignored
  while `leaving`). `onDragCancel` springs back.
- `JobCard` gains `intent: Swipe? = null`: from `intentFor()`, it shows "Interested"
  (primary colour) or "Not for me" (tertiary) in the card's top row and colours the
  card's border, as the web does.
- TalkBack: the card gets two custom accessibility actions, "Interested" and "Not for
  me" (`semantics { customActions = … }`), so it can be decided without dragging.

- [x] **Step 1 (Claude Code):** the drag, the fly-out and the spring back, the intent
  label, the buttons through `fly()`, the accessibility actions.
- [x] **Step 2:** the checks.
- [x] **Step 3 (Android Studio, phone over USB, Tailscale on): Run ▶.** Check:
  1. Drag a card a little and let go: it springs back. While dragged it tilts, and from a
     short way on it says "Interested" or "Not for me".
  2. A tap opens the detail; a drag never does. A slow drag past a third of the width
     decides.
  3. Swipe five cards fast, one after the other, both ways, also with the buttons: each
     next card starts straight and in place; each decision shows its snackbar; no job is
     decided twice (Saved shows the Interested ones once).
  4. A vertical drag on a card: pull to refresh works from the top.
  5. Undo after a swipe: the card is back on top, in place.
  6. Decide from the detail (tap, then a button): the card is gone from the stack.
  7. Developer options → "Remove animations" (or Settings → Accessibility → Remove
     animations): swiping still decides (no fly-out to see). Turn it back.
  8. Turn the phone mid-stack: the same top card, the Cards view kept.
  (Swipes here are real decisions: Undo them, or `job-finder swipes --clear` on the Asus.)
- [x] **Step 4:** the checks; `git grep -n "ts\.net"`; commit `feat: swipe the Feed's
  cards`, push.

### Task 4: wrap up in this repo

- [x] **Step 1:** fill in the Log below.
- [x] **Step 2:** `docs/history.md` entry (newest first; no deploy in this step); in
  `docs/plan-android-app.md` mark step 9 done; add `swipeOnRelease()` to "Written by me"
  in `CLAUDE.md` (if the author wrote it).
- [x] **Step 3:** the five checks; commit `docs: Android step 9 done`, push. Offer the
  "where we are" note, then remind `/clear`.

## Not in this step

- The web card's richer front (facts, tasks, requirements, posted date) and the web's
  colours and fonts: step 10.
- Remembering Cards or List after the app closes (DataStore): step 10.
- A fling (a fast short flick decides by speed): the web decides by distance only; it
  can come later with `VelocityTracker`.
- List's sorts in the app; Compose UI tests for the gestures (step 11).
- Steps 6–8's minors (their Logs), unless one bites while trying this step.

## Log (filled in while doing the step)

- Phone check (Task 3 Step 3): 2026-10-27, over USB: passed ("looks good"); no problems
  noted for later.
- Other findings:
  - Task 1: phone check passed (2026-10-27). App commit `4bc0870`.
  - Task 2: the author asked Claude to write `swipeOnRelease()`, so it is not in "Written
    by me". 134 unit tests. App commit `98f89ec`.
  - Task 3: `pointerInput` sits before `graphicsLayer` in the card's modifier chain, so the
    finger is measured on the still card, not the moved one. App commit `adfa5ac`.
  - No separate final review in this step (the plan has none). No server change, no deploy.
