# Toggle

The Material 3 switch that turns one rule on or off, at the end of a `jf-rule` row. Called Toggle because `jf-switch` is the Cards | List view switch.

**You provide:** `<input class="jf-toggle" type="checkbox" role="switch">` with an `aria-label` that repeats the rule's text, inside `<div class="jf-rule">` after the rule's words.

- For a setting that takes effect as a whole when saved (Filters' Save). Not for choosing between two views: that is `ViewSwitch`.
- On: `primary` track, `on-primary` handle. Off: `surface-high` track with an `outline` border and a small handle.
- Rows are at least 56 px tall with a hairline between them; the rule's text wraps, the toggle stays at the end.
- Don't show a disabled toggle for something that can't be changed here: say where it is changed instead (a read-only screen lists off rules in their own group).
