# Steps

The numbered stages of one application, top to bottom: done, now, still to do.

**You provide:** an `<ol class="jf-steps">` with one `<li data-state="done | now | todo">` per stage: a `jf-steps__mark` (the number, or the `check` icon when done), a `jf-steps__title` and an optional `jf-steps__sub` with the date or what to do.

- A real sequence, so numbered. Exactly one step is `now`.
- Done: filled `primary` circle with a tick. Now: `primary` ring and number. To do: `outline` ring, muted title.
- The subline of the current step says what to do next ("Ready to check"); of a done step, when ("21 Oct").
