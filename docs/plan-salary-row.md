# The Expected salary row — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** the salary answer shows the net big, the gross small, a plain note and an
always-on KSH reference line, on web and Android.

**Architecture:** `KitFieldOut` gains `headline` and `reference` (default `""`);
`web/apply.worked_out()` fills them for the salary (the net leaves the note); notes get
the new copy; the web template and the Android `Answers()` draw them.

**Spec:** `docs/superpowers/specs/2026-12-15-salary-row-design.md`

## Global Constraints

- Copy copies `value` (the gross), unchanged. Old app versions ignore the new fields.
- Copy (both languages) exactly as the spec's table; reference format as the spec.
- "more" = ask > KSH average; "less" = ask < `KSH_SHARE` × average; else "based on".
- Android: `KitFieldDto`/`KitField` new fields default `""` (an older server sends none).

## Review Focus

1. A job with no list job or no code: no reference line, notes as the table's "no KSH" rows.
2. Fixed mode: headline (net) and reference still shown; note empty.
3. A typed salary that is words: no headline; reference still shown when there's a code.
4. A KSH entry without `under_30`: the reference without the brackets.
5. An older server (no `headline`): the app shows the value as before.

---

### Task 1: Server (`web/apply.py`, strings, template, CSS)

**Files:** `src/job_finder/web/apply.py`, `strings/en.toml`, `strings/hu.toml`,
`templates/apply.html`, the CSS holding `.apply-field__value`; test `tests/test_apply_web.py`.

**Interfaces — Produces:** `KitFieldOut.headline: str = ""`, `.reference: str = ""`;
`Worked.salary_net: str = ""`, `.salary_reference: str = ""`; string keys
`apply.salary_similar_more`, `apply.salary_similar_less`, `apply.salary_from_similar`
(reworded), `apply.salary_from_ksh` (reworded, no placeholders),
`apply.salary_from_range` (reworded), `apply.salary_ksh_line`, `apply.salary_ksh_line_young`.

- [ ] **Step 1: failing tests** — update the existing salary assertions (the net moves
  from `note` to `headline`); add: rendszergazda with 6 far-higher ads → note
  `t("apply.salary_similar_more", n=6)`, reference `t("apply.salary_ksh_line_young", …)`
  with 937 570 / 711 002; far-lower → `salary_similar_less`; fixed "800000" → headline
  net, reference present, note ""; no list job → no reference.
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** the template shows
  `headline` (class `apply-field__headline`, larger) above `value`
  (`apply-field__value--small` when a headline exists), then note, then reference.
- [ ] **Step 5:** the five checks → clean. Commit `feat(apply): the salary row shows the net first and KSH always`.

### Task 2: Android (`job-finder-android`)

**Files:** `data/network/ApplyDto.kt`, `model/Apply.kt`, `data/FeedRepository.kt:272`,
`ui/apply/ApplyScreen.kt` (`Answers`, `sampleKit`); tests `ApplyApiTest.kt`, the Apply
screen test.

- [ ] **Step 1: failing tests** — `aFieldWithNoHeadlineHasEmptyOnes` (older server);
  the screen shows a field's headline and reference texts.
- [ ] **Step 2:** run → FAIL. **Step 3:** implement: headline `titleMedium` above value
  (`bodySmall` when a headline exists), note, reference (`bodySmall`, onSurfaceVariant).
  `sampleKit`'s salary gets a headline and reference.
- [ ] **Step 4:** `cmd.exe /c gradlew.bat spotlessCheck lintDebug testDebugUnitTest assembleDebug`
  → BUILD SUCCESSFUL. Commit `feat(apply): the salary shows the net first and the KSH reference`.
