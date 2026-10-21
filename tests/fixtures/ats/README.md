# ATS feed fixtures

Invented job-board responses, shaped like the real ones (field names and nesting from
responses read on 2026-10-21). Every company (`Example Kft.`), title, id, URL and text is
invented; real ads never go into the repo.

Each file has five jobs: one in Budapest (on-site or hybrid), one abroad, one remote in
the US, one remote in a region that includes Hungary, and one plain remote with no region.

- `greenhouse_jobs.json`: `GET boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true`.
  `content` is entity-escaped HTML, as Greenhouse sends it. Place is text only
  (`location.name`, `offices[].location`); the plain-remote job has no office.
- `lever_postings.json`: `GET api.lever.co/v0/postings/{board}?mode=json`. `country` is an
  ISO code (`null` for the two region-only remote jobs), `workplaceType` is
  `onsite`/`hybrid`/`remote`; the Budapest job has one `lists[]` entry.
- `workable_account.json`: `GET apply.workable.com/api/v1/widget/accounts/{board}?details=true`.
  Workable has no region field, so the "remote in a region" job is `telecommuting: true`
  with locations in Poland and Hungary; the plain-remote job has no locations.
- `teamtailor_jobs.rss`: `GET {board}.teamtailor.com/jobs.rss`, with the `tt:` namespace,
  `remoteStatus` (`none`/`hybrid`/`fully`) and an entity-escaped `description`. The job
  links use a custom career domain, as some boards do.
