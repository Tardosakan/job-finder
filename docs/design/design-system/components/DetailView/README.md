# DetailView

The full-screen view a tap opens: the card's facts at full size, then key tasks, requirements and the reasons behind the score, with the decision bar at the bottom.

**You provide:** everything from `JobCard`, plus key tasks, requirements as label/text pairs, each score reason with its weight, the posted date and the ad link.

- Three parts in a column: top app bar (back, site name, open the ad), a scrolling body, the `DecisionBar`. Only the body scrolls.
- **The score is in the header, in flow.** It scrolls away with the header and never floats over the text below it.
- Section order: Key tasks, Requirements, Why this score. A hairline separates them; no cards inside the view.
- "Why this score" lists every reason with its weight in a right-aligned column, then the total, so the sum can be checked at a glance. Hide reasons come first.
- When the AI hasn't read the ad yet, Key tasks says "Ad not read yet: only the card's facts are shown." in `jf-note`.
- Opens as a `<dialog>` with a 200 ms slide up; back (button, gesture, or Escape) closes it.
