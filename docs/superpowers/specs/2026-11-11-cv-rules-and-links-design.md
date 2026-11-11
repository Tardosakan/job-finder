# CV rules, not examples; a "Portfolio & links" section — design

2026-11-11. Branch `cv-polish`. Follows `2026-11-09-cv-layout-design.md` and the to-do in
`docs/plan-cv-layout.md` (Log, "For the author's master CV").

## Why

The tailored CVs read the same for every job. The tailoring prompt (`cv/ai.py`,
`TAILOR_PROMPT`) gives sample sentences and fixed shapes, and the AI copies them: the
"Célom" line came out word for word the same on all 8 saved jobs, then line 1 the same
on six made-up ads from six industries. The author: "I want to make rules that allow
the AI to assemble a CV, so nothing concrete in it, just rules."

Second, the author wants a place for things that are not a licence, a certificate or a
school: a portfolio, projects, a gallery, "anything really that can be relevant".

## Goals

1. **Only the Összefoglaló (summary) and the skills change per job.** Jobs, schools,
   languages and the rest stay as the master CV has them (picked and ordered, as now).
2. **The summary and skills rules are rules only:** what a good line does, what it must
   never do. No sample sentences, no fill-in shapes ("<background> háttérrel …"), so
   nothing can be copied.
3. **The goal is about growth** (the author chose this, 2026-11-11): the person wants to
   grow and take on more over time, in this ad's industry or field. Not a job title, not
   the job applied for, not entry level, not about the company.
4. **A new section, "Portfólió és linkek" / "Portfolio & links":** items with a name, a
   link and an optional short line; the AI picks the ones that fit the ad, or none.
5. **A project may have a link.**

## Non-goals

- No change to how jobs, schools, languages and qualifications are chosen.
- No new rules for the bullets beyond removing copyable examples where they sit in the
  summary/skills rules.
- The Android editor for the new section is not in this work: it is its own step later
  (the author's rule: web first, then Android; `docs/plan-android-app.md` Non-goals).

## Anti-goals (a failure even if it works)

- The AI writes or changes a link (a wrong or invented URL on a CV sent to a company).
- Anything assumes the user has a GitHub or works in IT: the app stays field-neutral
  (CLAUDE.md Rules). GitHub is the author's own; a designer's gallery, a writer's blog
  or no links at all must work the same.
- A summary that is rule-compliant but still reads like a template across ads.
- The old master CV rows or saved tailored CVs no longer load.

## Already done on this branch (keep)

- **Tanulmányok:** a school with a start and no end prints "– jelenleg" / "– present"
  (`render.py`, the author chose a rule over a "current" switch).
- **Nyelvek:** two columns, the language in bold, its level in grey, lined up with the
  date column (`template.typ`, the author's variant D, levels grey like the skills').
- **Prompt `cv-tailor-v8`:** the growth goal, the ad's industry, no "pályakezdő", the
  goal is never a stretch, line 1 without the direction, the voice rule no longer
  contradicts the summary's shape. Tests in `tests/test_tailor_ai.py`.
  This work rewrites the same part again; the version stays v8 until deploy (it was
  never deployed).

## The summary and skills rules (decided parts)

- Written as rules: purpose, must, must-not. The few examples that stay are only
  *forbidden* forms (what not to write), never a model of what to write.
- Kept as they are: under 35 words; no languages, licence, contact, school names, years
  of experience, tools list, "jelentkezem", unproven traits; strengths are concrete work
  the master CV states; one fact in one place; Hungarian words; no brackets.
- New rule against sameness: the summary is built from this ad: which side of the
  person's background it leads with, which strengths, which industry, are this ad's
  choice; two ads of different industries must not share a sentence.
- Skills: same rules as now (technical first, at most two personal skills shown by a
  bullet, merge only same things), without the sample names that are not forbidden
  forms.

## The new section (decided parts)

- **Data:** a new list in the master CV, `links`: each item has `name` (e.g. "GitHub",
  "Fotógaléria"), `url`, `description` (optional). In the master CV body, not in
  `Contact`: the AI never sees contact details, and it must see these to pick them.
  `Contact.links` stays and stays in the header (LinkedIn and the like).
- **The AI picks by index only** (`TailorAnswer.links: list[int]`, like
  `qualifications`). It never writes a URL, a name or a description: code copies them.
  The AI may pick none.
- **Project link:** `Project.url`, optional; shown with the project. Code copies it.
- **The CV:** a row "PORTFÓLIÓ ÉS LINKEK" / "PORTFOLIO & LINKS" near the end; each item:
  the name in bold, the link clickable (Typst `link`), the description in grey. Left out
  when empty, like every section. Added to `style.SECTIONS` and the default section set.
- **Translation:** the description is translated by the existing mirror/translate path
  (the name and URL are copied unchanged).
- **Checks:** the contact check (`cv.problem.contact`) must not trip on a portfolio URL;
  a picked index out of range is a problem like any other pick.
- **Import:** the import prompt may fill `links` from an old CV (a portfolio line), as
  it fills projects.
- **Editing:** the web Master CV page gets the section (add, edit, delete), like
  projects. Android later.
- **Old data:** a stored master CV without `links` (and a project without `url`) loads
  with them empty, as `load_contact()` does for contact. A saved tailored CV without
  `links` loads with none. No DB migration (the CV is JSON in one column).

## Left to the builder

- The exact rule wording (to be read and approved by the author with a preview).
- Where the section sits: after projects (Claude's call; the preview shows it, the
  author can move it).
- How the web editor's form looks, as long as it matches the other sections.

## Risks to check in the plan

- **The Android app reads `/api/cv`.** If its JSON decoder does not ignore unknown keys,
  a new `links` field breaks the phone's Master CV screen. Check the app's
  `Json { ignoreUnknownKeys = … }` before deploy.
- The import schema is strict (no defaults, no nulls): the new fields need to fit
  `_without_nulls` and the "grammar too large" limit.
- Prompt changes: preview with `local/preview_cv.py` on the saved jobs and on the
  made-up ads from other industries before deploy.

## Claude's calls (for the author to check)

- The section's name: "Portfólió és linkek" / "Portfolio & links".
- The skills get the rules-only rewrite too (the author said "maybe"): low risk, the
  skills already differ per ad.
- The new section's description is the author's text, translated, never reworded by
  the tailoring AI.
- In code the list is `portfolio` (not `links`: `Contact.links` already exists and the
  two would mix up in paths and labels). Its `name` is translated like other wording
  ("Fotógaléria" is a word); only the URL is copied unchanged.

## The author's answers

- **The summary keeps its three labelled lines** (2026-11-11, after seeing a free-shape
  preview: free prose "seems just a repeat of the job section"): line 1 who the person
  is by background, "Erősségeim:" / "Key strengths:", "Célom:" / "Goal:". The labels
  are the structure; what is inside each line is rules only, with no sample sentence
  or fill-in shape, worded for this job and its industry so no two ads read the same.
  The length limit (under 35 words) stays.
- From the free-shape preview, three rules: the ad's industry wins over the master
  CV's areas of interest; the ad's words may rename the person's work only when it is
  the same work (not "rendelések" for "bérleti tranzakciók"); line 1 leads with the side
  of the background this ad asks for most.
