# Progress

A thin 4 px bar: either something is running with no known end (reading a CV, writing a letter), or which step of a form you are on.

**You provide:** `<div class="jf-progress" role="progressbar" aria-label="…">` for running work. For steps, `jf-progress--steps` with one `<span>` per step, `data-on="true"` up to the current one, `aria-valuenow`/`aria-valuemax`, and `--steps` if there aren't five.

- Always with words nearby saying what is happening ("Reading your CV…") and, for steps, "Step 2 of 5".
- With reduced motion the running bar stands still; the words carry the meaning.
- Not for the morning run: that is `RunStatus`.
