# FilterChips

Tappable chips at the top of List that switch between the jobs to decide and the jobs your filters hid.

**You provide:** buttons with `aria-pressed`, a label and a count. One is always pressed.

- "To decide" is the default. "Hidden" replaces the old Hidden tab: each hidden row says why (see `JobRow`).
- The count is the number of jobs behind the chip, in tabular figures.
- The pressed chip trades its leading icon for a check, as Material 3 does.
