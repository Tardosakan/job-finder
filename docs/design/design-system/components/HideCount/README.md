# HideCount

The line under a hide rule that says how many jobs it hides right now. It replaces the old Hidden view: a rule that hides too much stands out without a list to scroll.

**You provide:** the count as a sentence ("Hides 23 jobs", "Hides 1 job"), and `jf-hides--quiet` when the rule is switched off ("Would hide 41 jobs").

- `pass` colour while the rule is on (it is pushing jobs out of the feed); `ink-muted` when it is off.
- Always the `visibility_off` icon, 16 px, before the words.
- A rule that hides nothing right now says "Hides no jobs" in the quiet style, so every hide rule has the line.
- Counts are over the jobs left to decide. A job hidden by two rules counts for both; the total at the top of Filters counts it once.
