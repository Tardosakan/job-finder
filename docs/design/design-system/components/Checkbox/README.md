# Checkbox

A checkbox or radio button with its label as one 48 px tall row: the whole row is the touch target.

**You provide:** a `<label class="jf-check">` around the `<input>` and its text; an optional `<small>` for a second line. Wrap rows in `.jf-checks`.

- Checkbox for several independent choices (work modes, job types); radio for one of a few (driving licence). More than five options of one choice: use `ChoiceChips`.
- Checked: filled `primary` with an `on-primary` tick. Unchecked: a 2 px `outline` border, which passes 3:1 on every surface.
- The label says the thing chosen, not an instruction ("Remote", not "Include remote jobs").
- Focus is the usual 2 px `focus` ring on the box.
