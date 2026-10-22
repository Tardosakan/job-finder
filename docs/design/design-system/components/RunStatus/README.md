# RunStatus

The state of this morning's collection run, shown above the Feed: one quiet line when all is well, a banner when you should know something.

**You provide:** the run's time and status, its new-job count, and each problem as a sentence.

- OK: one muted line, `check_circle` icon: "Today 07:00, 14 new jobs". For an older run, the date: "Tue 21 Oct 07:00".
- Still going: neutral banner. Warning: `jf-banner--warning`. Failed: `jf-banner--error` with `role="alert"`.
- A banner's first line says what happened; the second says what to do, naming the file or setting to change.
- Banners sit in the flow above the cards and push them down. They never float.
