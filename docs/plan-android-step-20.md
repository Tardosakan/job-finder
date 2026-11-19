# Android step 20: the motion pass, part A (feel on the cards and lists) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the app feels smoother in three small ways: the card behind grows as you drag the
top one, the phone ticks when a drag crosses the deciding line and when a card flies out,
and rows on the Feed's List and on Saved slide into place instead of jumping.

**Architecture:** app only, no server change. Two small pure functions in `Swiping.kt`
(`nextCardProgress()`, `crossedThreshold()`) carry the logic and get unit tests;
`CardStack.kt` uses them (graphicsLayer for the card behind, `LocalHapticFeedback` for the
ticks). The lists add `Modifier.animateItem()` to items that already have stable keys.

**Tech Stack:** Kotlin, Jetpack Compose (BOM `2026.09.00`), Robolectric (app
`job-finder-android`, branch `feat/motion` from `main` `074373d`).

**Spec:** `docs/roadmap.md` §8 item 12 (motion pass), split in the chat of 2026-11-16:
part A here; part B (shared element transitions + predictive back) gets its own plan.

## Not in this step

- Shared element transitions and predictive back (part B: both change `NavDisplay` and
  `navigation/Transitions.kt`).
- Shimmer skeletons, a baseline profile, Lottie (lowest value; left out).
- The card view's single item (`fillParentMaxSize`) gets no `animateItem()`: it never moves.

## Global Constraints

- App checks before every commit (PowerShell, in the app folder):
  `.\gradlew.bat spotlessCheck lintDebug testDebugUnitTest assembleDebug`. Test-first.
- No new dependency, no new string, no `VIBRATE` permission (Compose haptics go through
  `View.performHapticFeedback`, which needs none and follows the phone's own
  touch-feedback setting).
- `SWIPE_THRESHOLD` (0.3), the 200 ms fly-out and the spring back stay as they are.
- The card behind starts as today: scale `0.95`, moved down `size.height * 0.025f + 8.dp`.
- Haptic types: `HapticFeedbackType.GestureThresholdActivate` on crossing the line,
  `HapticFeedbackType.Confirm` on every fly-out (drag, button or TalkBack action).
- Test jobs come from `sampleJobs` (made up), never a real ad.

## Review Focus

1. **Drag past the line, back, and past again** → two ticks, not one and not one per pixel.
   Tests `crossingAgainTicksAgain` (Task 2, unit) and `swipeRightTicksOnceThenConfirms`
   (Task 2, compose).
2. **A button or TalkBack decides** → one `Confirm`, no threshold tick.
   Test `buttonFlyOutOnlyConfirms` (Task 2).
3. **The last card (nothing behind it)** is dragged and decided → no crash, decided as
   before. Test `lastCardSwipesAlone` (Task 1).
4. **The new top card after a fly-out** doesn't jump: the card behind is at full size when
   the top one leaves (progress 1 from the line on). Test `pastTheLineIsFullSize`
   (Task 1, unit); the jump itself is checked on the phone (Task 4).
5. **Marking a Saved job applied** moves it to the other group with a slide, and nothing
   crashes on duplicate keys (keys are `decisionId`, unique across groups). Checked on the
   phone (Task 4); existing `SavedScreenTest` must stay green.

---

### Task 1: the card behind grows as you drag

**Files:**
- Modify: `app/src/main/java/io/github/tardosakan/jobfinder/ui/feed/Swiping.kt`
- Modify: `app/src/main/java/io/github/tardosakan/jobfinder/ui/feed/CardStack.kt` (the
  `next` card's `graphicsLayer`)
- Test: `app/src/test/java/io/github/tardosakan/jobfinder/ui/feed/SwipingTest.kt`,
  `CardStackTest.kt`

**Interfaces:**
- Produces: `const val NEXT_CARD_SCALE = 0.95f`;
  `fun nextCardProgress(offsetX: Float, width: Float): Float` (0..1).

- [ ] **Step 1: Write the failing tests** (in `SwipingTest`, `width = 1000f`)

```kotlin
@Test fun inPlaceIsNoProgress() = assertEquals(0f, nextCardProgress(0f, width), 0.001f)
@Test fun halfwayToTheLine() {
    assertEquals(0.5f, nextCardProgress(150f, width), 0.001f)
    assertEquals(0.5f, nextCardProgress(-150f, width), 0.001f)
}
@Test fun pastTheLineIsFullSize() = assertEquals(1f, nextCardProgress(600f, width), 0.001f)
@Test fun noWidthYetIsNoProgress() = assertEquals(0f, nextCardProgress(100f, 0f), 0.001f)
```

And in `CardStackTest`: `lastCardSwipesAlone`: `CardStack(sampleJobs.take(1), …)`, swipe
right on the title, assert `onDecide` got `(top.id, Swipe.LIKE)`.

- [ ] **Step 2: Run them to see them fail**

Run: `.\gradlew.bat testDebugUnitTest --tests "*.SwipingTest" --tests "*.CardStackTest"`
Expected: FAIL, `nextCardProgress` unresolved.

- [ ] **Step 3: Implement**

`nextCardProgress`: `|offsetX| / (width * SWIPE_THRESHOLD)`, kept in 0..1; a width of 0
(not measured yet) gives 0. In `CardStack`, the `next` card's `graphicsLayer` reads
`p = nextCardProgress(offset.value, width)` and uses `lerp(NEXT_CARD_SCALE, 1f, p)` for
both scales and `lerp(today's translationY, 0f, p)` for `translationY`
(`androidx.compose.ui.util.lerp`). Reading `offset.value` inside `graphicsLayer { }` keeps
it a redraw only, as the top card already does.

- [ ] **Step 4: Run them to see them pass**, then the app checks.

- [ ] **Step 5: Commit** — `feat: the card behind grows as you drag`

### Task 2: ticks at the line and on the fly-out

**Files:**
- Modify: `Swiping.kt`, `CardStack.kt` (`onHorizontalDrag`, `fly()`)
- Test: `SwipingTest.kt`, `CardStackTest.kt`

**Interfaces:**
- Consumes: `swipeOnRelease(offsetX, width)` (exists).
- Produces: `fun crossedThreshold(before: Float, after: Float, width: Float): Boolean`.

**Your function:** `crossedThreshold()`. I prepare the signature, the KDoc and the tests;
you write the body (a beginner's walk-through comes with it when we get here).
KDoc: "True when a drag from [before] to [after] (pixels, + = right) on a card [width]
pixels wide has just gone past the line: [after] is past it on one side and [before] was
not past it on that same side. Exactly at the line is not past it."

- [ ] **Step 1: Write the failing tests** (`SwipingTest`, threshold 300 px)

```kotlin
@Test fun crossingRightTicks() = assertTrue(crossedThreshold(290f, 310f, width))
@Test fun crossingLeftTicks() = assertTrue(crossedThreshold(-290f, -310f, width))
@Test fun stayingPastDoesNotTick() = assertFalse(crossedThreshold(310f, 400f, width))
@Test fun comingBackDoesNotTick() = assertFalse(crossedThreshold(310f, 290f, width))
@Test fun reachingTheLineIsNotPast() = assertFalse(crossedThreshold(290f, 300f, width))
@Test fun jumpingSidesTicks() = assertTrue(crossedThreshold(-400f, 400f, width))
@Test fun crossingAgainTicksAgain() {
    assertTrue(crossedThreshold(290f, 310f, width))   // out
    assertFalse(crossedThreshold(310f, 290f, width))  // back
    assertTrue(crossedThreshold(290f, 310f, width))   // out again
}
```

`CardStackTest`: a `RecordingHaptics : HapticFeedback` that adds each type to a list,
given through `CompositionLocalProvider(LocalHapticFeedback provides haptics)` inside
`setScreen`.
- `swipeRightTicksOnceThenConfirms`: swipe right →
  `listOf(GestureThresholdActivate, Confirm)`.
- `buttonFlyOutOnlyConfirms`: click "Interested" → `listOf(Confirm)`.
- `aShortDragDoesNotTick`: the short drag of `aShortDragDecidesNothing` → empty list.

- [ ] **Step 2: Run them to see them fail** (same command as Task 1).

- [ ] **Step 3: You write `crossedThreshold()`; I wire it in.** In `onHorizontalDrag`:
  `before = offset.value`, `after = before + amount`; tick when
  `crossedThreshold(before, after, width)`, then `snapTo(after)`. In `fly()`, after the
  `leaving` guard: `haptics.performHapticFeedback(Confirm)`
  (`val haptics = LocalHapticFeedback.current`, read beside `density`).

- [ ] **Step 4: Run them to see them pass**, then the app checks.

- [ ] **Step 5: Commit** — `feat: a tick at the swipe line and on the fly-out`

### Task 3: rows slide into place

**Files:**
- Modify: `ui/feed/FeedScreen.kt` (`FeedView.LIST` items), `ui/saved/SavedScreen.kt`
  (group headings and rows)

- [ ] **Step 1: Add `Modifier.animateItem()`** to each keyed item's root. A Feed row and a
  Saved row are a row plus a `HorizontalDivider`: wrap each pair in a `Column(Modifier
  .animateItem())` so they move together. The Saved `GroupHeading` gets it too (it takes a
  `modifier` parameter if it has none). Items without a key (status, message, empty,
  spacer, sort chips) stay as they are: `animateItem()` needs a key to follow an item.

- [ ] **Step 2: Run the app checks.** No new test: the slide is visual and Robolectric
  doesn't show it; `FeedScreenTest` and `SavedScreenTest` must stay green (the rows keep
  their texts and clicks).

- [ ] **Step 3: Commit** — `feat: list rows slide into place`

### Task 4: on the phone, then merge

- [ ] **Step 1:** install the debug build on the phone (Android Studio ▶).
- [ ] **Step 2: Check:** the card behind grows while dragging, with no jump when the top
  card leaves (Review Focus 4); one tick at the line, a second only after coming back and
  crossing again; a tick on each fly-out, buttons too; with the phone's touch feedback
  off, no ticks; List: a decided row's neighbours slide up; Saved: Mark applied slides the
  job to its new group (Review Focus 5).
- [ ] **Step 3:** merge `feat/motion` into `main` (`--no-ff`), push.
- [ ] **Step 4: Docs (this repo):** `docs/roadmap.md` §8 item 12: mark part A done with the
  app commit; a line at the top of `docs/history.md`; the Log below.

## Log

- Built 2026-11-16, merged as app `1af40a1`; 582 tests, all app checks clean.
- `crossedThreshold()` was planned as the author's function; the author asked Claude to
  write it.
- Final review (fresh reviewer): one Important, fixed in `a9168d8` (a drag step read
  `offset.value` before the queued snap ran: lost movement, a double tick). Its guard test
  `movesInOneFrameAllCountAndTickOnce` passed before the fix too (Robolectric applies each
  move before the next), so the fix restores the old code's proven ordering.
- Deferred minors: a fading-out List/Saved row stays tappable for its fade; after Undo the
  old top card drops from full size to 0.95 in one frame.
- Added after the phone check (the author): the Filters icon left the Feed bar
  (`67b00d2`, test `barHasNoFilters`); Filters lives on Me.
- 2026-11-19: deferred minors handled by `docs/plan-minors-11-19.md` (see its Log).
