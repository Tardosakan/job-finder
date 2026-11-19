# Plan: the CV goal, the automatic-CV switch, the keyboard, Material motion (2026-11-19)

Asked by the author on 2026-11-19, built straight through ("without interruption").
Server branch `feat/goal-switch-11-19`, app branch `feat/goal-switch-11-19`.

## 1. The CV goal line (server, `cv/ai.py`, `cv-tailor-v13`)

Why: the goal still pointed at the exact job applied for ("unrealistic"), and the v12 rule
was "taken too seriously": it sounded weird for a niche ad.

- The field named broadly, as people say it ("logistics", "healthcare"), not the ad's
  niche, never a tool from the ad.
- The ambition fits the person's level from the master CV: a starter grows and learns, an
  expert deepens, leads, teaches ("two doctorates applying as a brain surgeon").
- May say what they give to the employer or team and learn there, and may name the role
  or the company, *when it reads naturally* (judgment, not a ban; the red list allows
  the company's name in the goal only).
- Later (2026-11-19, `cv-tailor-v14`): the second half ("…and help users", "…in an
  international environment") was still too job-specific: dropped. The goal is the field
  and the growth only; the company's name is now out of the whole CV.
- Kept: not from the master CV's goal, never an entry-level aim, no stock phrase, never
  in stretches, a public office or hospital is never "a company".

Approaches: (1) the prompt rule (picked: natural wording, no extra cost); (2) a fixed
sentence with a blank for the field (template-like, awkward Hungarian endings).

## 2. "Make a CV automatically for saved jobs": Yes | No

The setting (`cv_after_like`) existed on the web only, worded "Make a CV after a like".
Web: clearer words and a Yes | No pair (`settings.html`, `prefs.js`). App: the same pair
in Settings → "CVs for jobs" (`CvAutoViewModel`, saved on the server like Pay).

## 3. The keyboard (app)

Edge to edge, Android no longer shrinks the window for the keyboard; only Add job made
room. `ui/Keyboard.kt` `aboveKeyboard(contentPadding)` on the CV item editor, My searches,
Filters and Add job; the CV field editor dialog's box scrolls inside after 6 lines.

### 3b. The box above the keyboard, its list above it (web and app; 2026-11-19, later)

The author: a tapped box sits on top of the keyboard, the space above shows its list (Hide
titles' words) as far as it fits; a new word shows right above the box; when they don't
fit, the oldest go out of view at the top.

- Web: `keyboard.js` (every page) moves the focused box's row (`[data-keyboard-row]`)
  just above the keyboard (the visual viewport), also while the keyboard slides up.
  Filters adds a word in place (`showAdded`: the server's page read, its chips, count and
  form swapped in), no reload, so the keyboard stays open. A removal still reloads.
- App: Compose already keeps the focused box in view as the words grow; a test guards it.

## 4. Material motion (app)

- Every screen: Material "shared axis X" (300 ms, a ~35 dp nudge, the old screen fades
  out in 90 ms, the new one fades in after it), in place of a full-width slide.
- Saved and Me: a container-transform-style grow, now with the emphasized decelerate
  (open) and accelerate (close) curves, the content fading in over the first 30 %,
  starting from the drawn icon (24 dp / 36 dp), not the 48 dp touch target.
- `TapGuard`: no tap reaches the Feed while Saved or Me grows or shrinks.

### 4b. The author's pick from the motion preview (2026-11-19, later)

Preview: the "Job Finder Motion" artifact (Google, iPhone, Spotify/Instagram, Telegram,
the author's mix). Picked: "Your mix", menu from the right.
- Saved: Google's container transform from its icon (corners evenly to square, closing
  350 ms). A job: the shared axis step, its name still flying to its place.
- Me: a side menu from the right (`navigation/SideMenu.kt`), the Feed dimmed at the left
  edge; a tap there or Back closes it. Me is no longer a screen (`MeKey` gone); its items
  close the menu and open on the Feed (`openFromMe`), so Back from them is the Feed.

## 5. Saved: two tabs and tidier rows (app; 2026-11-19, later)

Why: "scrolling to the bottom to find what you applied feels wrong". Preview: the "Job
Finder Saved Layouts" artifact (two tabs, by next step, filter chips, applied tucked
away). Picked: two tabs, as LinkedIn's "My jobs".
- `SavedTab`: To apply · n | Applied · n, To apply first; an empty tab says what goes there.
- `SavedRow`: one status label, one main button (Check CV, Mark applied once the CV is
  approved, Make CV, Try again), the rest under ⋮ (shown only when it has something).
- Web: the same two tabs, as links (`/saved`, `/saved?tab=applied`); and the same tidier rows (a `<details>` ⋮ menu; `more_vert` added, `symbols-v3.woff2`).

## Testing a CV without API cost

`uv run python local/preview_cv.py --free [decision ids]`: the worker's own prompt,
message, model and schema, sent through `claude -p` on the claude.ai subscription
(`ANTHROPIC_API_KEY` removed from its environment). Pictures in `local/preview/`.

## Log

- 2026-11-19: built. Server: 2633 tests and the four other checks clean. App: 668 unit
  tests, lint, build clean; the tap-guard test was seen failing without the guard.
- Not done (each needs a phone check): a fading List/Saved row is still tappable; a
  navigation during the grow may drop the clip for one frame.
- Later the same day: 3b. Web e2e 58 passed (Chromium; WebKit can't start on this PC: a
  missing system library, CI runs it). App test guards the Filters box.
- Phone check to do: the Filters box on the iPhone and Android, the keyboard on each of the four screens, the grow and the slides,
  the Settings switch.
