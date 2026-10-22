# DecisionBar

The bar with **Not for me**, Undo and **Interested**, docked between the content and the navigation bar.

**You provide:** the two decision buttons and the Undo icon button. Undo is disabled until there is something to undo.

- It is part of the page layout, not floating: the card area ends where the bar begins, so no button ever covers card text. This replaces the old round buttons.
- Labels in words, with icons. Not for me on the left (the swipe-left side), Interested on the right.
- The same bar sits at the bottom of the detail view, so you can decide after reading.
- For a hidden job only Interested is offered (it moves the job to Saved).
- Add the bottom safe-area inset to the bar's padding when nothing sits below it.
