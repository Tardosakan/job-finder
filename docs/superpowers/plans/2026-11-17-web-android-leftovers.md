# The web catches Android's last screens: photo crop, Paste, View CV — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Part 3, step 5 of the iPhone design: what is left after comparing each Android
screen with its web page.

**Architecture:** No migration, no new endpoint. Three web-only changes: a crop dialog on
Me (`photo.js`), a Paste button and a live length check on Add a job (`added.js`), and
the Saved row's "View CV" for an approved or sent CV.

**Tech Stack:** FastAPI, Jinja2, plain JS, pytest + BeautifulSoup, Playwright (e2e).

**Spec:** `docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`, Part 3 item 5.

## The comparison (Android `ui/*` against `web/templates`)

Matching already (nothing to do): Feed (cards, list, sort chips, status line, Me's dot,
the empty block, Undo), the detail and its decision bar, Filters, Saved/Applied with the
added job's Edit/Remove, Settings, Master CV, the tailored CV's check page.

Gaps, in this plan:

1. **Photo** (`PhotoScreen.kt`, `Crop.kt`): Android lets you drag and pinch the picture
   in a round frame, then "Use photo"; 800 px, JPEG quality stepped down until ≤ 1 MB.
   The web crops the centre only, 600 px at 0.85.
2. **Add a job** (`AddJobScreen.kt`, `PasteHint.kt`): a Paste button (reads the
   clipboard only when tapped); the hint says "too long" live; Save is off while the box
   is blank or too long. The web has neither.
3. **Saved row** (`SavedRow.kt`): an approved or sent CV shows "View CV", which opens
   the CV's page (it has Open PDF). The web shows "Open PDF" straight away for approved
   and nothing for sent.

Gaps moved to Part 4 (they are iOS/motion work): the card behind growing during a drag;
pull-to-refresh, which an iPhone Home Screen app doesn't have.

Not copied: Android's notification switches (a non-goal); Saved's ⋮ menu (the web shows
Edit/Remove as buttons, same actions).

## Global Constraints

- Every word in both catalogues (`web/strings/en.toml`, `hu.toml`, same keys); no words in
  templates or scripts (`tests/test_strings.py`).
- CSS/JS through `static_url()`; POSTs JSON; the five checks before each commit.

## Review Focus

1. A picture far from square (a panorama): the frame never shows past its edge, at any zoom.
2. A tall phone photo with EXIF rotation: the crop shows it upright (`createImageBitmap`
   already does; keep using it).
3. Paste refused (permission denied, or no `navigator.clipboard.readText`): no error
   shown, the button hides when the API is missing; typing still works.
4. A paste over 30,000 characters: "too long" shows and Save stays off; under 600 non-space
   characters still saves (with the warning), as now.
5. Cancel in the crop dialog sends nothing and keeps the old photo.

---

### Task 1: The photo crop dialog

**Files:**
- Modify: `src/job_finder/web/templates/me.html` (a `<dialog class="photo-crop">` after the
  photo card), `src/job_finder/web/static/photo.js`, `src/job_finder/web/static/app.css`,
  `src/job_finder/web/strings/en.toml`, `hu.toml`
- Test: `tests/e2e/test_photo.py` (new), `tests/test_cv_web.py` (the dialog is there)

**Interfaces:** in `photo.js`, two pure functions (as Android's `Crop.kt`):
- `clampOffset(w, h, frame, scale, {x, y}) -> {x, y}`
- `cropRect(w, h, frame, scale, {x, y}) -> {x, y, side}` (picture pixels)

Strings: `photo.crop_hint` = "Drag and pinch: what is inside the circle goes on your CV."
(HU "Húzd és csípd: ami a körön belül van, az kerül a CV-re."), `photo.use` = "Use photo"
(HU "Fotó használata"), `photo.cancel` = "Cancel" (HU "Mégse").

- [ ] **Step 1: Failing tests.** `test_me_has_the_crop_dialog`: `/me` has
  `dialog.photo-crop` with a `canvas`, the hint text, buttons "Use photo" and "Cancel".
  e2e `test_pick_crop_and_use`: set a 1200×600 PNG (made in the test with Pillow into
  `tmp_path`) on `[data-photo-input]`, the dialog opens, drag the canvas 100 px right,
  click "Use photo" → page reloads with `img.me-photo`. `test_cancel_keeps_no_photo`:
  same pick, "Cancel" → dialog closed, `.me-photo--empty` still there, no POST.
- [ ] **Step 2:** Run them; they fail.
- [ ] **Step 3: Build it.** Picking a file opens the dialog with the bitmap drawn on a
  square canvas ("cover", then `scale` 1–5 and `offset`), the outside of the circle dimmed
  (black at 0.55). Pointer events: one pointer drags, two pinch (distance ratio), the
  wheel zooms on a desktop; `touch-action: none` on the canvas. "Use photo" draws
  `cropRect` to an output of `min(side, 800)` px and steps JPEG quality 0.9, 0.8 … 0.3
  until the blob is ≤ 1,000,000 bytes, then posts as today. Cancel closes it and frees the
  bitmap.
- [ ] **Step 4:** Tests pass; the five checks.
- [ ] **Step 5:** Commit `feat: drag and pinch the CV photo in a round frame (web)`.

### Task 2: Paste and the live length check on Add a job

**Files:** `templates/added.html`, `static/added.js`, `web/app.py` (pass `max_chars=
MAX_PASTE_CHARS` beside `min_chars`), both catalogues; tests `tests/test_added_web.py`,
`tests/e2e/test_added.py`.

Strings: `added.paste` = "Paste" (HU "Beillesztés"); the "too long" line reuses
`added.too_long`.

- [ ] **Step 1: Failing tests.** `test_add_page_has_paste_and_limits`: the form has
  `data-max="30000"`, a `button[data-paste]` (hidden in the HTML; JS shows it), and a
  hidden `[data-too-long]` line. e2e `test_too_long_turns_save_off`: fill 30,001 "a" →
  "That's too long" visible, Save disabled; clear → Save disabled (blank); a sample ad →
  Save enabled. e2e `test_paste_fills_the_box` (Chromium only, grant
  `clipboard-read`/`clipboard-write`, write the clipboard with `navigator.clipboard.
  writeText` in the page): click Paste → textarea has the text and the count updates.
- [ ] **Step 2:** Run them; they fail.
- [ ] **Step 3: Build it.** `update()` also checks `text.value.trim().length > max` (as the
  server and `PasteHint.kt`); Save is disabled when blank (only whitespace) or too long.
  Paste shows only when `navigator.clipboard?.readText` exists; a refused read does
  nothing. The pasted text replaces the box's contents (Android does the same).
- [ ] **Step 4:** Tests pass; the five checks.
- [ ] **Step 5:** Commit `feat: Paste and a live too-long check on Add a job (web)`.

### Task 3: "View CV" on Saved

**Files:** `templates/saved.html`, both catalogues; test `tests/test_tailored_web.py`.

Strings: `saved.view_cv` = "View CV" (HU "CV megnézése").

- [ ] **Step 1: Failing test.** In the existing all-stages test: the approved row and the
  sent row each have `a[href="/cv/tailored/{id}"]` with text "View CV"; no row links to
  `/pdf`.
- [ ] **Step 2:** Run it; it fails.
- [ ] **Step 3:** For `cv.stage in ("approved", "sent")`: the "CV ready" stage and a "View
  CV" link to the CV's page (no `/pdf` link).
- [ ] **Step 4:** Tests pass; the five checks.
- [ ] **Step 5:** Commit `feat: View CV on Saved for an approved CV, as Android`.
