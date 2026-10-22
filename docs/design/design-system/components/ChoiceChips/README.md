# ChoiceChips

Tappable chips for picking one answer out of a few, as in the questions after a CV is read.

**You provide:** buttons with `aria-pressed`, in a group with `role="radiogroup"` and an `aria-label`. One may be pressed, or none until the person answers.

- Use them for 2 to 6 short answers ("Yes", "No, I left", "Studying"). For longer lists use a select field (`TextField`).
- The pressed chip gets `primary-container` and a leading check.
- Answers are sentence case and say what is chosen, not "Option 1".
- Not for filtering the feed: List has no filters.
