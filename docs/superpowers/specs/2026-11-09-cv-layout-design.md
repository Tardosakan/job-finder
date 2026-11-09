# CV layout B, title in the CV's language, birth date and licence

Date: 2026-11-09. Status: design, waiting for approval. Comes after Android step 15.

## Why

The tailored CV PDFs work, but the author finds a classic Hungarian CV (section names in a
left column, dates in their own column, thin lines, no clutter) clearer. They want that
calm layout while keeping what today's CV does well: the photo, today's font, one accent
colour. Two smaller things showed up while comparing:

- The line under the name copies the ad's title as written, so a Hungarian CV for an ad
  titled "Application Support Specialist" mixes two languages. The author wants one
  language per CV.
- Hungarian CVs usually show the birth date and the driving licence. The app stores
  neither (the licence can only sit among certificates).

## Goals

1. **Layout B** for every CV the app draws (`cv/template.typ`), as chosen in the mockup
   (`.superpowers/brainstorm/…/layout.html`, option B):
   - Header: photo left (as today); name, the title line and the contact line right; a thin
     line under the header.
   - Each section is a row: the section name small, upper case, letter-spaced, in the
     accent colour, in a narrow left column; the content in the right column; a thin light
     line between rows.
   - Jobs and schools: dates in their own small column, then the title or school in bold,
     the place right-aligned; the employer on the next line in grey; bullets below.
   - Skills side by side with space between them, not one long bold paragraph. A skill's
     level stays in grey after it.
   - Today's font; the accent colour only on section names and the title line; the rest
     black and grey.
2. **One language per CV.** The title line under the name is written in the CV's
   language, in short, from the ad's title (e.g. "Alkalmazástámogatási specialista" on a
   Hungarian CV for "Application Support Specialist").
3. **Birth date and driving licence** as two new contact fields:
   - Shown on one small grey line under the contact line, in the CV's language:
     "Született: 2002. október 28. · Jogosítvány: B" /
     "Born: 28 October 2002 · Driving licence: B". An empty field is left out; both empty,
     no line.
   - On **both** Hungarian and English CVs (the author's choice, after hearing that
     UK/US/international CVs often leave the birth date out).
   - Edited in the **phone app's CV screen** (the author's choice), like the other contact
     fields. The web CV page shows and edits them too, through the same contact item.
   - The CV import reads them when the old CV has them.

## Non-goals

- No layout switch: B is the only layout.
- No nationality, no full personal-data section (option 2 in the mockup was turned down).
- No change to which sections exist, their order, or the 2-page limit.

## Anti-goals (would be a failure even if it works)

- A CV that mixes Hungarian and English anywhere visible.
- The licence shown twice (on the new line and among certificates).
- A layout that programs reading CVs can't follow: text must still flow top to bottom in
  reading order (the left column is a label per row, not a separate text column).

## Constraints

- Contact is stored as JSON in `master_cvs.contact` (`0009_master_cv.sql`): new optional
  fields with empty defaults need no migration; old rows must still load.
- CV work runs only in `job-finder worker`; `web` never imports `cv.ai`, `cv.pdf`,
  `cv.render`.
- Changing the tailoring or import prompt bumps its prompt version, like `extract/ai.py`.
- Step 15's mirror (an edit on one language's CV copies to the other) must carry the two
  new fields; a birth date needs no translation, a licence category neither.
- The Android app is its own repo (`job-finder-android`); its CV screen change is part of
  this work.

## Decided by the author

Layout B; the date/licence line (option 1); birth date on both languages; editing in the
phone app's CV screen; the title in the CV's language.

## Calls I made (the author can overrule)

- The birth date is stored as a full date (`YYYY-MM-DD`) and written out per language by
  the template; the licence is free text (usually the category letters, e.g. "B").
- The title line: the tailoring AI writes it (it already writes everything else in the
  CV's language); `short_title()` of the ad's title stays as the fallback when the AI
  gives none. Its length cap (`MAX_LENGTH`, 60) applies to the AI's line too.
- On import, a driving licence goes to the new field, not to certificates. Existing CVs
  keep a licence already listed under certificates until the author moves it; a check
  could flag it.
- B applies to the tailored CV PDFs and to any other PDF drawn from the same template.
- CVs already made keep their old PDF; only new ones (and ones made again) get B.

## Left to the builder (the plan)

- How the Typst template lays out the rows (grid widths, spacing) within the 2-page limit.
- Where the AI's title goes in the tailoring answer and how `build_tailored` checks it.
- The date validation and how the phone app's CV screen offers the two fields.
- Which functions are the author's ("your function").
