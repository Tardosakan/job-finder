# The CV, one language and easy to edit (Android) — Design

The CV part of the author's phone list (`docs/roadmap.md` §8, item 9). Written 2026-10-30
from a brainstorm with mockups (the author picked layout A and edit page 1).

## Why

The author's words: "you have to scroll too long to get to specific information", and
"English and Hungarian are the same, just in a different language, so we shouldn't display
both; editing always affects both, and make it more accessible to change and modify." It
should be readable for anyone, not only for the author.

Today (app `5aa9dd4`, `ui/cv/MasterCvScreen.kt`): a tab per language, fold-out sections
(from `2026-10-28-cv-in-android-app-design.md`, goal 7), but an open section lists **every
field of every item** as label-over-value rows, so one job is ~8 rows and a section is a
long scroll. Editing is a tap on a field row (nothing says it can be tapped) that opens a
one-field dialog. The server keeps two independent CVs (`master_cvs`, one per language),
and an edit changes only the one you edit, so the two drift apart.

## Goals

1. **One language on screen, a clear switch.** An **EN | HU** switch at the top (today's
   tabs can stay as the control if they read as a switch). The app remembers the last
   language picked.
2. **Layout A, fold-out sections:** every section (Contact, Summary, Experience, Education,
   Skills, Languages, Projects, Qualifications) is one line with its count (e.g.
   "Experience (3)") until tapped. All start folded, so the whole CV fits on about one
   screen. The ⚠ mark for an unsure field stays on the section line.
3. **Short items.** In an open section each item is a short summary, not every field:
   e.g. a job is "Helpdesk – Acme Kft." over "2023 – now". Each item has a visible
   **✎ Edit** button. Each section ends with **+ Add** (for the list sections).
4. **Edit page 1, its own screen:** ✎ Edit opens the whole item as a form on a new screen
   (all its fields, tasks one per line), with **Save**, **Cancel** and **🗑 Remove**. Save
   or Cancel goes back to the CV where you were (the same section open, same scroll). Back
   behaves like Cancel. + Add opens the same form, empty.
5. **An edit changes both languages, by itself.** Save writes the item in the language you
   are looking at at once; the server then makes the same change in the other language
   without asking. Names, dates and levels are copied; free text (job title, tasks,
   achievements, summary, degree, field, descriptions) is translated by the AI in the
   worker (the exact split is under "Decided by Claude"). Remove removes the item in
   both languages at once (no AI). Add adds it in both (the new text translated).
6. **You can see it following.** While the other language is being updated, the CV shows a
   small line ("Hungarian updating…"), as the worker lines do today. A failed or refused
   (cost cap) update shows a line with **Retry**; the other language keeps its old text
   until then.

## Non-goals

- No change to the tailored CVs (`/api/tailored…`) or the check screen.
- No change to import and the first translation (upload → review → approve → the
  `cv_translate` request).
- No review step for the mirrored change (the author chose "change by itself").
- The web app's `/cv` page does not need the new layout; it must keep working (it may get
  the two-language edits for free through the same endpoints).
- Not the "sort by distance" item, not notifications.

## Anti-goals

- The two languages must not drift apart again: an edit that succeeds in one language and
  silently never reaches the other is the failure this design exists to fix.
- The mirror must not invent or drop: the same checks as the first translation
  (`translation_problems()`: same number of items, untranslated names and dates unchanged)
  apply to the mirrored item.
- No extra waiting before you see your own edit: your language is saved at once.

## Constraints

- The project rules in `CLAUDE.md`: the web app never imports `cv.ai` or `worker`; AI work
  goes through `ai_requests` rows the worker acts on; POSTs are JSON and same-site; schema
  changes are numbered migrations (a new request kind needs one, `ai_requests.kind` has a
  CHECK list); only `cv_*` calls count toward the monthly cap, and these do.
- Two repos: the server (this repo) and the app (`job-finder-android`, its own
  `CLAUDE.md`). Server first, deployed to the Asus, then the app.
- The function marked "your function" in the plan is written by the author.

## Decided by Claude (the author can override)

- **Which CVs mirror: approved to approved only.** An edit mirrors only when the CV you
  edit is approved and the other language has an approved CV; the mirror goes into that
  approved CV. Drafts are the import review, which already ends in approve → translation
  (today's flow, unchanged); an edit on a draft stays in that draft. With only one
  language approved, nothing mirrors.
- **One request per Save**, carrying the item's old and new values. Only the fields that
  changed are written into the other language (changed free text translated, changed
  names, dates and levels copied); the unchanged fields there are left alone. A Remove
  needs no request. Edits are mirrored in the order they were saved.
- **The same item edited in both languages before a mirror lands:** last write wins, per
  field. Because a mirror writes only the changed fields, it overwrites only what was
  changed in the other language; no version check.
- **What is copied, what is translated:** the same split as today's `cv_translate` and
  `translation_problems()`: the names it keeps unchanged (`Job.employer`,
  `School.school`, `Project.name`, `Project.tools`, `Qualification.name`, contact details,
  dates, skill levels) are copied; everything it translates (including skill names it
  translates, `Language.language` like "angol" → "English", and worded language levels
  like "felsőfok") is translated. The goal 5 list is a summary of this rule, not a second
  rule.
- **Today's `/field` and `/remove` mirror too**, so the web `/cv` page cannot cause drift.
  A web field edit is one request for that field; web edits are rare, so the cost is
  small.
- **Retry on failure** rather than an automatic retry loop (keeps the cap predictable).
- The item summary lines (goal 3) per section: job "title – employer" / dates; school
  "degree – school" / dates; skill "name · level"; language "language · level"; project
  "name" / dates; qualification "name · year"; summary: its first line.

## Left to the builder

- The API shape (an item-level save and add endpoint next to today's
  `/api/cv/{id}/field` and `/remove`), the request kind's name, and the prompt for
  translating one item (and its version constant).
- Which model the mirror uses (cheaper than `CV_MODEL` is fine if the checks pass).
- How the app keeps the open section and scroll position across the edit page.
- What happens if the item was removed or moved before its mirror runs (fail it with a
  clear line, or find it by position: the builder picks and tests it).
