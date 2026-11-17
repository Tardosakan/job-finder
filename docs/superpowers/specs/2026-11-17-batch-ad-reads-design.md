# Ad reads through the Batches API (design)

**Date:** 2026-11-17. **Size:** a small change. **Status:** approved ("do it", 2026-11-17).

## Why

The nightly run reads up to 150 new ads with Claude Haiku, one call at a time. The
Message Batches API runs the same requests at **half price**. Nobody waits on these
reads: the run starts at 07:00 and the jobs are looked at later. Saving now: about
$0.90 a month (100 ads a day); it grows with more sources and halves the cost of a
full re-read after a prompt change (`job-finder enrich --limit 200`).

## Goals, non-goals

- Goal: `job-finder collect` and `job-finder enrich` read pending ads in one batch.
- Goal: the same facts, the same `extractions` rows, the same retry rules as today.
- Goal: the cost report and the morning Discord message show the batch price.
- Non-goal: jobs added from the phone (`worker`, `job_read`) stay one live call: a
  person is waiting for them.
- Non-goal: prompt caching, trimming the ad text (separate ideas, later).
- Anti-goal: a run that hangs for hours, or an ad that is read twice and paid twice.

## Approaches

1. **Wait in the run (picked).** The run sends one batch, checks it every so often,
   and waits at most 30 minutes. Most batches end within minutes.
2. Two timers: 07:00 sends, a second timer collects every 15 minutes. No long wait,
   but a new unit, and the batch id must be stored (a migration). Rejected: more
   moving parts for $0.90 a month.
3. Skip it. Rejected by the user ("do it").

## Design

- `ClaudeExtractor` splits into **request** (the call's parameters for one ad) and
  **answer** (a response message → facts and usage, or `ExtractionInvalid`).
  `extract()` keeps working as before by using both; the worker is unchanged.
- A new `extract_batch()` in `extract/ai.py` sends the pending ads as one batch
  (`custom_id` = the posting id), waits, and returns one outcome per ad:
  facts, invalid (with the reason), or not read (API error, expired, cancelled).
- **Waiting:** check the batch's status, sleep, check again, until it has ended or
  30 minutes have passed. How long to sleep between checks is the user's function,
  `poll_delay()`.
- **Timeout:** cancel the batch, wait up to 2 more minutes for it to end, then take
  the results that did finish. Ads without a result stay pending and go into the next
  run's batch. No schema change.
- **Invalid answers:** today an invalid answer is retried once at once. In the batch,
  the first try is the batch; the retry is one live call (rare), so
  `EXTRACT_ATTEMPTS` keeps its meaning.
- **API errors** creating or checking the batch: the same `ExtractorUnavailable`
  rules as now (a fatal one stops the reads; the run's problems report it).
- **Cost:** each batch answer is logged in `ai_calls` with purpose `extract_batch`
  and its real tokens. Cost code counts that purpose at half price and in the "ads"
  group.
- `job-finder enrich --live` reads one at a time as today (for a quick check while
  developing).

## Left to the builder

- Where exactly the polling clock and sleep are injected for tests (no real waiting
  in tests).
- Log lines and the run report wording.
