# Android step 21: the motion pass, part B (Saved and Me grow from their icon) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** opening Saved (the heart) or Me (the round button) from the Feed grows the screen
solid out of the tapped icon until it covers the Feed; Back, and the back gesture as the
finger moves, shrinks it into the icon again. Everything else keeps today's slide.

**Architecture:** app only. No shared-element library: the new screen is drawn at full size
from the start and only its clip grows (a rounded rectangle from the icon's bounds to the
whole screen), with a shadow on that shape. The icons note where they are on screen
(`IconOrigins`); the clip's progress is a child animation of the NavDisplay transition
(`LocalNavAnimatedContentScope`), so a pop runs it backwards and the predictive back
gesture seeks it. A pure function decides, per change of screen, grow or slide.

**Tech Stack:** Kotlin, Compose (BOM `2026.09.00`), Navigation3 `1.2.0`, Robolectric (app
`job-finder-android`, branch `feat/grow-open` from `main` `1af40a1`).

**Spec:** the preview the author picked on 2026-11-16 (artifact "Opening Saved and Me",
third phone, version 4: "Grow from the icon"), and `docs/roadmap.md` §8 item 12. Its
values are in Global Constraints.

## Not in this step

- The job's title flying from the Feed or Saved into the detail (a shared element): not
  asked for; a later idea.
- Grow for any other screen (Filters, the CV screens, the detail): they keep the slide.

## Global Constraints

- App checks before every commit (PowerShell or `cmd.exe /c` from WSL, in the app folder):
  `gradlew.bat spotlessCheck lintDebug testDebugUnitTest assembleDebug`. Test-first.
- The grow, from the preview: **450 ms**, easing `CubicBezierEasing(0.2f, 0f, 0f, 1f)`
  (Material 3 emphasized); **no fade** anywhere; the Feed stays as it is underneath (no
  dim, no scale); the clip's corner radius goes from half the icon's width to **28 dp** at
  80 % of the way, then to **0** at the end; a soft shadow along the edge
  (`shadowElevation = 8.dp` on the clipped layer).
- Grow only between the Feed and Saved/Me, in both directions. Every other change of
  screen keeps `forwardSlide()` / `backSlide()` as they are.
- No new dependency, no new string.

## Review Focus

1. **A notification opens Saved while a CV screen is on top** (`[Feed, Me, MasterCv]` →
   `[Feed, Saved]`): the heart isn't on screen, so it slides. Test
   `growOnlyFromTheFeed` (Task 2).
2. **Saved → its Add form → Back to Saved → Back to the Feed**: only the last Back grows
   (shrinks). Test `backFromAddJobSlides` (Task 2).
3. **The icon was never laid out** (opened before the first frame, e.g. a notification at
   start-up): no crash, it grows from the top-right corner. Test
   `noOriginGrowsFromTheCorner` (Task 1).
4. **The back gesture let go halfway** (cancelled): Saved grows back to full and stays
   usable. Checked on the phone (Task 4); the seek comes from Navigation3, the code only
   adds a child animation.
5. **The phone turned while Saved is open**: Saved shows full (progress 1, no clip left).
   Test `doneIsTheWholeScreen` (Task 1); the turn itself on the phone (Task 4).

---

### Task 1: the grow's geometry

**Files:**
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/navigation/Grow.kt`
- Test: `app/src/test/java/io/github/tardosakan/jobfinder/navigation/GrowTest.kt`

**Interfaces:**
- Produces: `const val GROW_MS = 450`; `val GrowEasing: Easing`;
  `fun growRect(origin: Rect?, full: Rect, progress: Float): Rect`;
  `fun growCorner(originRadius: Float, cardRadius: Float, progress: Float): Float`.

- [ ] **Step 1: Write the failing tests** (`full = Rect(0f, 0f, 1000f, 2000f)`,
  `icon = Rect(900f, 100f, 980f, 180f)`)

```kotlin
@Test fun startIsTheIcon() = assertEquals(icon, growRect(icon, full, 0f))
@Test fun doneIsTheWholeScreen() = assertEquals(full, growRect(icon, full, 1f))
@Test fun halfwayIsBetween() =
    assertEquals(Rect(450f, 50f, 990f, 1090f), growRect(icon, full, 0.5f))
@Test fun noOriginGrowsFromTheCorner() =
    assertEquals(Rect(1000f, 0f, 1000f, 0f), growRect(null, full, 0f))
@Test fun cornerStartsRound() = assertEquals(40f, growCorner(40f, 28f, 0f), 0.01f)
@Test fun cornerIsCardRoundAt80() = assertEquals(28f, growCorner(40f, 28f, 0.8f), 0.01f)
@Test fun cornerIsSquareWhenDone() = assertEquals(0f, growCorner(40f, 28f, 1f), 0.01f)
```

- [ ] **Step 2: Run them to see them fail**
  (`gradlew.bat testDebugUnitTest --tests *GrowTest`: unresolved `growRect`).
- [ ] **Step 3: Implement.** `growRect`: `lerp` each edge; a null origin is the 0-size
  rect at `full`'s top-right corner. `growCorner`: `originRadius → cardRadius` over
  progress 0..0.8, then `cardRadius → 0` over 0.8..1. `GrowEasing =
  CubicBezierEasing(0.2f, 0f, 0f, 1f)`.
- [ ] **Step 4: Run them to see them pass**, then the app checks.
- [ ] **Step 5: Commit** — `feat: the grow's geometry`

### Task 2: grow or slide

**Files:**
- Modify: `navigation/Transitions.kt`
- Test: `app/src/test/java/io/github/tardosakan/jobfinder/navigation/TransitionsTest.kt`
  (create if missing)

**Interfaces:**
- Produces: `enum class Motion { GROW, SLIDE }`;
  `fun motionFor(from: NavKey?, to: NavKey?): Motion`;
  `fun growOpen(): ContentTransform`, `fun growClose(): ContentTransform`.

**Your function:** `motionFor()`. KDoc: "How the screen changes from [from] (the top
before) to [to] (the top after): GROW between the Feed and Saved or Me, either way; SLIDE
for everything else, and when either is unknown (null)."

- [ ] **Step 1: Write the failing tests**

```kotlin
@Test fun feedToSavedGrows() = assertEquals(Motion.GROW, motionFor(FeedKey, SavedKey))
@Test fun feedToMeGrows() = assertEquals(Motion.GROW, motionFor(FeedKey, MeKey))
@Test fun backToTheFeedGrows() {
    assertEquals(Motion.GROW, motionFor(SavedKey, FeedKey))
    assertEquals(Motion.GROW, motionFor(MeKey, FeedKey))
}
@Test fun growOnlyFromTheFeed() = assertEquals(Motion.SLIDE, motionFor(MasterCvKey, SavedKey))
@Test fun backFromAddJobSlides() = assertEquals(Motion.SLIDE, motionFor(AddJobKey, SavedKey))
@Test fun theDetailSlides() = assertEquals(Motion.SLIDE, motionFor(FeedKey, JobKey(1)))
@Test fun unknownSlides() = assertEquals(Motion.SLIDE, motionFor(null, SavedKey))
```

- [ ] **Step 2: Run them to see them fail.**
- [ ] **Step 3: You write `motionFor()`; I add the two transforms.** `growOpen()`:
  `EnterTransition.None togetherWith ExitTransition.KeepUntilTransitionsFinished`.
  `growClose()`: the same, with `targetContentZIndex = -1f` so the shrinking screen stays
  above the Feed. Neither fades: the clip (Task 3) does all the moving.
- [ ] **Step 4: Run them to see them pass**, then the app checks.
- [ ] **Step 5: Commit** — `feat: grow between the Feed and Saved or Me, slide elsewhere`

### Task 3: wire it in

**Files:**
- Modify: `navigation/Grow.kt` (the modifiers), `navigation/AppNav.kt`,
  `ui/feed/FeedScreen.kt` (the two icons), `navigation/Keys.kt` (`openFilters()` KDoc
  still names the Feed's Filters icon: it is gone since step 20)

**Interfaces:**
- Consumes: Task 1's `growRect`, `growCorner`, `GROW_MS`, `GrowEasing`; Task 2's
  `motionFor`, `growOpen`, `growClose`.
- Produces: `class IconOrigins` (a `mutableStateMapOf<NavKey, Rect>` plus
  `var motion by mutableStateOf(Motion.SLIDE)`); `val LocalIconOrigins =
  staticCompositionLocalOf<IconOrigins?> { null }`;
  `fun Modifier.originOf(key: NavKey): Modifier`;
  `@Composable fun Modifier.growsFrom(key: NavKey): Modifier`.

- [ ] **Step 1: Write the failing test** (`FeedScreenTest`):
  `iconsNoteWhereTheyAre`: provide an `IconOrigins` through `LocalIconOrigins`, show the
  Feed, assert `origins[SavedKey]` and `origins[MeKey]` are non-null and not empty.
- [ ] **Step 2: Run it to see it fail.**
- [ ] **Step 3: Implement.**
  - `originOf(key)`: `onGloballyPositioned { origins[key] = it.boundsInRoot() }`, a no-op
    when `LocalIconOrigins` is null (screen tests, previews). On the Saved `IconButton`
    and on `MeButton`'s `modifier`.
  - `growsFrom(key)`: reads `LocalNavAnimatedContentScope.current.transition`;
    `progress = transition.animateFloat({ tween(GROW_MS, easing = GrowEasing) }) { if
    (it == EnterExitState.Visible) 1f else 0f }`. When `origins.motion == GROW` and
    progress < 1: `graphicsLayer { clip = true; shadowElevation = 8.dp.toPx(); shape =
    RoundedCornerShape-like shape of growRect(...) offset by the layer's own
    positionInRoot, radius growCorner(origin.width / 2, 28.dp.toPx(), progress) }`.
    Otherwise nothing. Being a child animation of the NavDisplay transition is what
    makes the pop run it backwards and the back gesture seek it.
  - `AppNav`: one `remember { IconOrigins() }` provided around `NavDisplay`. Each of the
    three specs reads `from = initialState`'s and `to = targetState`'s top key (the
    Scene's last entry; give the Feed, Saved and Me entries the key itself as their
    content key — check the parameter name in Navigation3 1.2.0's `entry<T>()`), sets
    `origins.motion = motionFor(from, to)`, and returns `growOpen()` / `growClose()` on
    GROW, else today's `forwardSlide()` / `backSlide()`. The Saved and Me entries wrap
    their route in `Box(Modifier.fillMaxSize().growsFrom(SavedKey / MeKey))`.
- [ ] **Step 4: Run it to see it pass**, then the app checks (all existing navigation and
  screen tests stay green).
- [ ] **Step 5: Commit** — `feat: Saved and Me grow from their icon`

### Task 4: on the phone, then merge

- [ ] **Step 1:** Android Studio ▶ on the phone.
- [ ] **Step 2: Check:** the heart opens Saved growing from it, the round button opens
  Me, no fade, rounded edge with a shadow; Back shrinks into the icon; the back gesture
  shrinks it with the finger, and letting go early grows it back (Review Focus 4); turn
  the phone with Saved open (Review Focus 5); the detail, Filters and the CV screens still
  slide; a Saved notification tapped from a CV screen slides (Review Focus 1).
- [ ] **Step 3:** merge `feat/grow-open` into `main` (`--no-ff`), push.
- [ ] **Step 4: Docs (this repo):** roadmap §8 item 12 (part B done), the top of
  `docs/history.md`, the Log below.

## Log

- Built 2026-11-16, merged as app `4e8720e`; 599 tests, all app checks clean.
- `motionFor()` was planned as the author's function; the author asked Claude to write it.
- Rulings: `ExitTransition.KeepUntilTransitionsFinished` is internal, so `holdFor()` stands
  in; the top key travels in entry metadata (`TOP_KEY`), not the content key (Navigation3
  saves state under the content key, so it must be saveable).
- Final review (fresh reviewer): 0 Critical, 0 Important; Review Focus 1–5 hold.
- Deferred minors: taps outside the growing shape reach the Feed during the grow
  (`clip = true` also clips hit testing); a navigation during the grow drops the clip for
  one frame; `holdFor()` does nothing (the grow alone keeps the Feed) and its KDoc says
  otherwise; `growClose()`'s `targetContentZIndex` is ignored; the grow starts from the
  48 dp touch target, not the icon itself.
- Changed after the phone checks (the author): 450 ms with the emphasized curve rushed and
  the Feed blinked → 600 ms, even pace → an accelerating curve → a stronger one
  (`CubicBezierEasing(0.3f, 0.1f, 0.9f, 0.2f)`, same gentle start) → 450 ms. A stutter on
  the first open after start-up: debug-build first-time work, left for a baseline profile.
- 2026-11-19: deferred minors handled by `docs/plan-minors-11-19.md` (see its Log).
