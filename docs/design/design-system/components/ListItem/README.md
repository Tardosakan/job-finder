# ListItem

A settings-style row on Me: icon, title, one line of state, and a chevron. A tap opens another screen.

**You provide:** `<a class="jf-item">` (or a `<button>` if it opens something in place) with a leading icon, `jf-item__title`, `jf-item__sub`, and the `chevron_right` icon. Rows go in one `<ul class="jf-items">` group.

- 72 px tall, one group with hairlines between rows, like `jf-list` for jobs.
- The second line is the item's current state ("Updated 21 Oct", "7 rules · hide 12 jobs"), not a description of the screen.
- Not for jobs: a job is a `JobRow` with its score column.
