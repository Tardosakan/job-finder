# InputChip

Values you entered, each with its own remove button, followed by a dashed chip that adds another: places, skills.

**You provide:** one `<span class="jf-inchip">` per value with a remove `<button>` whose `aria-label` is "Remove <value>", then a `<button class="jf-addchip">` with the `add` icon. Wrap them in `.jf-inchips`.

- Only the small × is a button; the chip's text isn't.
- The add chip names what it adds: "Add a place", "Add a skill".
- Values are shown as typed (Hungarian place names keep their accents).
- Not for the three facts on a card (`FactTags`, not tappable) or for picking from fixed options (`ChoiceChips`).
