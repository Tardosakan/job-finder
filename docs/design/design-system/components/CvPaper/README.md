# CvPaper

The tailored CV or cover letter shown as the page it becomes: white with dark text in **both** themes, so what you check is what the employer gets.

**You provide:** `<div class="jf-paper">` (add `jf-paper--letter` for a letter) with the name as `h4`, section labels as `h5`, rows as `jf-paper__row`, dates and contacts in `jf-paper__muted`, and each tailored change wrapped in `<mark>`.

- Colours come from the `paper-*` tokens, which are the same in dark and light. Nothing else in the app uses them.
- Small type (11 px, 12 px for a letter) because it is a scaled-down page; the screen around it explains the changes at full size.
- `<mark>` highlights what was changed for this job, so it can be checked against the change list.
- Content is only the person's own facts: the paper never shows anything the CV doesn't say.
