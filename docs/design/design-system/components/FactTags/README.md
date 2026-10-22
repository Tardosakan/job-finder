# FactTags

Small, flat tags for the three facts that decide "worth a look?": place, work mode and hours.

**You provide:** a `<ul class="jf-facts">` with one `<li class="jf-fact">` per fact, each with its icon: `location_on` place, `home_work` work mode, `schedule` hours.

- Tags are not buttons: no border, no press state. Filter chips (`FilterChips`) are the tappable ones.
- Several places: one tag, comma-separated (`Budapest, Győr`).
- Unknown facts get a tag in plain words ("Work mode not stated"), so every card has the same three slots.
- A remote job with no stated region uses `jf-fact--warn` and the `public` icon: it is the one fact you should check before saying yes.
