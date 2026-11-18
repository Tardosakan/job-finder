# Changelog

What changed between releases, newest first ([Keep a Changelog](https://keepachangelog.com/)
style). The version follows [Semantic Versioning](https://semver.org/) for the JSON API the
Android app uses ([`docs/api/openapi.json`](docs/api/openapi.json)): a major version when an
existing route or field changes or goes away, a minor one when something is added, a patch
for fixes. A release is a git tag `vX.Y.Z` on `main` once it is deployed on the server. The
long story, with deploy records and rollback targets: [`docs/history.md`](docs/history.md).

## [Unreleased]

## [1.0.0] — 2026-11-18

The first tagged release: everything below has been in daily use on the home server.

### Added

- `docs/api/openapi.json`: the JSON API described as OpenAPI 3.1, made from the routes
  and pydantic models themselves (a test fails when it falls behind).
- CI runs `pip-audit` every Monday too, not only on a push.
- This changelog and version tags.

### In this release (built 2026-10-17 to 2026-11-18)

- **Collecting:** source adapters switched in `sources.toml`: job-alert emails over IMAP,
  ATS boards (Greenhouse, Lever, Workable, Teamtailor), profession.hu searches spread over
  a night run; a place filter, cross-source duplicates, a health check that alerts on
  Discord.
- **Reading:** Claude Haiku turns each ad into checked facts (pydantic schema, one retry),
  in batches with prompt caching (about $0.00023 per ad); a monthly cost cap and a daily
  limit per account.
- **Ranking:** per-account preferences and a Filters form, job types from a shared job
  list, an ad-age penalty, pay per hour/week/month/year, sort by distance.
- **Apps:** the PWA (Hungarian and English, iPhone-ready) and the native Android app over
  the JSON API: swipe feed, list, Saved and Applied, add a job by hand, notifications.
- **CV:** a PDF CV read into a reviewed master CV (Hungarian and English, photo), and a
  CV tailored to one ad in one tap, through a separate worker; never an invented fact.
- **Operations:** hardened systemd units, nightly online backups and a monthly tested
  restore drill, JSON logs, security headers, CI with end-to-end (Chromium and WebKit)
  and performance tests, Dependabot and `pip-audit`.

[Unreleased]: https://github.com/Tardosakan/job-finder/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/Tardosakan/job-finder/releases/tag/v1.0.0
