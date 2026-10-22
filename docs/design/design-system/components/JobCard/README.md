# JobCard

The swipe card: one job at a time, with just enough to decide "worth a look?", and the next card peeking behind.

**You provide:** score and sign, posted age, title, company, the three facts (`FactTags`), and the salary (`Salary`). Wrap it in `.jf-stack` with one `.jf-card--behind` sibling when another job follows.

Layout, top to bottom, all in flow: head row (score left, posted age right) · title and company · fact tags · a hairline, then salary and "Details".

- **Nothing overlaps the text.** The score is in the head row, not a corner badge. While dragging, the posted age gives way to the intent ("Interested" or "Not for me") in the same slot, and the card's border takes the matching color.
- Drag: the card follows the finger with a slight tilt (2–3°) and gets `shadow-drag`. Past 30% of the card's width, release decides; otherwise it springs back in 200 ms.
- Tap anywhere opens the detail view (`DetailView`). "Details" is a hint, not a separate target.
- With reduced motion, no tilt or fly-out: the card fades and the next one appears.
- The card fills the space between the top bar and the decision bar; the footer is pinned to its bottom by `margin-top: auto`. Long titles wrap; they are never cut off.
