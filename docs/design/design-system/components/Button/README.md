# Button

Pill-shaped buttons in five roles; the role says what kind of decision it is, not how loud it is.

**You provide:** a `<button>` (or an `<a>` that leaves the app) with `class="jf-btn jf-btn--<role>"`, a label, and optionally a leading `jf-icon`. Icon-only buttons need an `aria-label`.

| Role | Class | Use for |
| --- | --- | --- |
| Filled | `jf-btn--filled` | **Interested**, and the one main action of a form (Save CV). One per screen. |
| Pass | `jf-btn--pass` | **Not for me**. Orange, never red: passing is a normal choice. |
| Tonal | `jf-btn--tonal` | Helpful secondary actions: Show hidden, Add a language. |
| Outlined | `jf-btn--outlined` | Leaving the app (Open on profession.hu, trailing `open_in_new` icon) and the Undo icon button. |
| Text | `jf-btn--text` | Low-stakes actions inside a section: Add another job, Remove. |
| Icon | `jf-btn--icon` | Back, Undo, Delete. Always 48 × 48. |

- Labels say what happens: "Interested", "Not for me", "Save CV". The result toast repeats the same words ("Saved as Interested").
- Keep the same names everywhere: Hidden's rescue button is also **Interested**.
- While a request runs, disable the button and change its label to the ongoing form ("Saving…").
- Never place a button over content. Buttons live in the decision bar, the top app bar or the flow of a section.
