# ViewSwitch

A two-way switch in the Feed's top bar between **Cards** (one job at a time, swipe to decide) and **List** (every job, scroll and tap).

**You provide:** the two buttons with `aria-pressed`, and the count line under the title.

- Cards and List are separate screens, never mixed. Cards shows exactly one card with the next one peeking behind it; nothing scrolls. List scrolls, and no row reacts to a swipe.
- Remember the last choice on the phone (`localStorage`); default to Cards.
- The count under "Feed" is how many jobs are left to decide; it goes down with each decision.
