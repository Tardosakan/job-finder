# The web on iOS Safari — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Part 4 of the iPhone design: the end-to-end tests run in WebKit as an iPhone
too, the known iOS traps are handled and tested, Add to Home Screen looks right, and the
motion Safari allows is there.

**Architecture:** The `phone` fixture takes its browser from pytest-playwright's
`--browser`; for `webkit` it uses Playwright's "iPhone 13" device (viewport, touch, user
agent, scale). CI runs the e2e job twice (chromium, webkit). The rest is template, CSS and
`swipe.js` work. No server logic changes.

**Tech Stack:** Playwright (Chromium + WebKit), Jinja2, CSS, plain JS.

**Spec:** `docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`, Part 4.

## Already there (Part 4 so far)

`viewport-fit=cover`; `env(safe-area-inset-*)` on the top bar, the body and the decision
bars; `100dvh` on the Feed's cards; inputs at 16 px in the forms checked so far;
cross-document View Transitions (top bar and Cards | List stay, the rest crossfades); PDFs
open with `target="_blank"` and `Content-Disposition: inline` (iOS shows them in a sheet
with Done, so the standalone app is never trapped).

## Claude's calls

1. **WebKit locally needs system libraries** (`sudo uv run playwright install-deps
   webkit`, the author's one-time step in WSL). CI installs them itself
   (`--with-deps webkit`). Until the author runs it, WebKit runs only in CI.
2. **Pull to refresh** (Android has it; an iPhone Home Screen app has none): not built.
   The Feed's "Check for more" and every tab change load fresh data; a custom pull
   gesture would fight the card drag and page scroll. Revisit if a tester asks.
3. **The photo picker** accepts `image/jpeg,image/png` only: iOS then hands over a JPEG
   even for a HEIC photo (it converts when HEIC isn't accepted).

## Global Constraints

- No build step; plain JS; CSS/JS through `static_url()`; every word from the catalogues.
- Motion only under `prefers-reduced-motion: no-preference`; without View Transition
  support a page just navigates.
- The five checks before every commit; the e2e tests in both browsers before the merge.

## Review Focus

1. A drag that starts in the left 24 px of the screen (iOS's swipe-back zone) never moves
   the card; one that starts at 25 px does.
2. Every text input, textarea and select on every page is at least 16 px (else iOS zooms
   on focus and doesn't zoom back).
3. The Home Screen app's title is "Job Finder", its icon is the 180 px apple-touch-icon,
   and the status bar text stays readable in light and dark themes.
4. The card behind grows from 0.94 to 1 as the top card is dragged to the deciding line,
   and springs back with it.
5. Under reduced motion: no view-transition names, no list easing, no growing card.

---

### Task 1: WebKit as an iPhone in the e2e tests and in CI

**Files:** `tests/e2e/conftest.py` (`phone`), `.github/workflows/ci.yml` (e2e matrix),
`docs/plan-ci.md` (a line), `CLAUDE.md` ("The five checks": the WebKit command).

- [ ] **Step 1:** `phone` uses `playwright.devices["iPhone 13"]` (with the login header,
  `service_workers="block"`, `base_url`) when `browser_name == "webkit"`, else today's
  412×915 context. Tests that need Chromium-only APIs (`clipboard-read` permission in
  `test_paste_fills_the_box`) skip on WebKit with a reason.
- [ ] **Step 2:** CI's e2e job gets `strategy.matrix.browser: [chromium, webkit]`,
  installs `--with-deps ${{ matrix.browser }}` and runs `pytest tests/e2e -m e2e
  --browser ${{ matrix.browser }}`; traces uploaded per browser.
- [ ] **Step 3:** Chromium e2e still pass locally; push the branch and read the WebKit
  job's result (`gh run watch`). Fix what WebKit finds, each with its test.
- [ ] **Step 4:** Commit `test: the e2e tests run in WebKit as an iPhone, in CI`.

### Task 2: The iOS traps

**Files:** `templates/base.html`, `templates/me.html` (photo `accept`), `static/app.css`,
`static/swipe.js`, `static/icon-180.png` (new, opaque, from `icon-512.png`); tests
`tests/test_web.py`, `tests/e2e/test_phone.py`.

- [ ] **Step 1: Failing tests.** `test_home_screen_meta` (base page has
  `link[rel=apple-touch-icon][href$="icon-180.png"]`, `meta[name=apple-mobile-web-app-
  capable][content=yes]`, `meta[name=mobile-web-app-capable]`, `meta[name=apple-mobile-
  web-app-title][content="Job Finder"]`, `meta[name=apple-mobile-web-app-status-bar-
  style][content=default]`); `test_photo_picker_accepts_jpeg_png`. e2e
  `test_inputs_never_zoom` (on `/`, `/me`, `/settings`, `/filters`, `/searches`,
  `/saved/add`, `/cv`: every visible `input:not([type=file])`, `textarea`, `select` has
  computed `font-size` ≥ 16 px); `test_drag_from_the_left_edge_is_ignored` (touch drag
  from x=10 → the card's transform stays empty; from x=40 → it moves).
- [ ] **Step 2:** Run them; they fail.
- [ ] **Step 3:** Build: the meta tags and icon (Pillow-free: make it once with
  `ffmpeg`/ImageMagick if present, else scale in a short Python stdlib PNG script kept
  out of the repo); `EDGE_PX = 24` in `swipe.js` (a pointerdown with `clientX < EDGE_PX`
  is left to the browser); `min-height: 100dvh` after `100vh` in the body rule; any
  input under 16 px raised.
- [ ] **Step 4:** Tests pass (both browsers); the five checks.
- [ ] **Step 5:** Commit `feat: iOS Home Screen meta, no edge drags, no zoom on focus`.

### Task 3: Motion where Safari allows it

**Files:** `static/app.css`, `static/swipe.js`, `templates/base.html` (names on the
Saved and Me buttons); test `tests/e2e/test_phone.py`.

- [ ] **Step 1: Failing tests.** `test_card_behind_grows_while_dragging` (drag the top
  card to half the deciding line → the second card's computed transform scale is between
  0.94 and 1; release short → back to 0.94); `test_reduced_motion_keeps_cards_still`
  (with `reduced_motion="reduce"`: the second card stays at 0.94 during a drag).
- [ ] **Step 2:** Run them; they fail.
- [ ] **Step 3:** Build: `swipe.js` sets `--grow` (0–1, `min(1, |dx| / (THRESHOLD ×
  width))`) on the second card, which CSS turns into `scale(calc(0.94 + 0.06 *
  var(--grow)))` and `translateY(calc(12px * (1 - var(--grow))))`; cleared on release.
  View Transitions: `view-transition-name: saved-open` on the top bar's Saved button and
  on Saved's `main`, `me-open` likewise for Me, so the page grows out of its icon (450 ms,
  as Android's grow). List rows ease in (opacity and 8 px, 40 ms stagger for the first 8).
  All under `prefers-reduced-motion: no-preference`.
- [ ] **Step 4:** Tests pass (both browsers); the five checks.
- [ ] **Step 5:** Commit `feat: the card behind grows, pages grow from their icon`.

### Task 4: The phone check (the author)

After the deploy, on a real iPhone with the Home Screen app: the notch and home bar; a
field focus doesn't zoom; a back-swipe from the edge goes back, a card drag doesn't;
Open PDF and Done come back to the app; the photo picker with a HEIC photo; the CV PDF
upload from Files; Saved and Me grow from their icons (iOS 18.2+).
