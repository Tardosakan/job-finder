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

## 4. Material motion (app)

- Every screen: Material "shared axis X" (300 ms, a ~35 dp nudge, the old screen fades
  out in 90 ms, the new one fades in after it), in place of a full-width slide.
- Saved and Me: a container-transform-style grow, now with the emphasized decelerate
  (open) and accelerate (close) curves, the content fading in over the first 30 %,
  starting from the drawn icon (24 dp / 36 dp), not the 48 dp touch target.
- `TapGuard`: no tap reaches the Feed while Saved or Me grows or shrinks.

## Testing a CV without API cost

`uv run python local/preview_cv.py --free [decision ids]`: the worker's own prompt,
message, model and schema, sent through `claude -p` on the claude.ai subscription
(`ANTHROPIC_API_KEY` removed from its environment). Pictures in `local/preview/`.

## Log

- 2026-11-19: built. Server: 2633 tests and the four other checks clean. App: 668 unit
  tests, lint, build clean; the tap-guard test was seen failing without the guard.
- Not done (each needs a phone check): a fading List/Saved row is still tappable; a
  navigation during the grow may drop the clip for one frame.
- Phone check to do: the keyboard on each of the four screens, the grow and the slides,
  the Settings switch.
