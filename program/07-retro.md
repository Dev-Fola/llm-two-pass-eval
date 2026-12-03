# Retrospective

**Program:** two-pass AI evaluation · Nov 30 – Dec 3, 2026 · **Outcome:** all goals met, 2 days late on the second-model milestones.

## What went well
- **Caching every response made vendor failures survivable.** Each run could stop and resume with nothing lost, which mattered when three second-model candidates failed in a row.
- **Spot-checking a surprising number before publishing caught a real bug (I6).** gpt-oss's low score looked off, so I traced individual failures, found the scorer's 1-cent problem, fixed it with a test and rescored everything.
- **Being open about the bug and the partial runs.** The README states what changed and what's a pilot, so the published numbers hold up to scrutiny.
- **CI from day one.** 28 tests on every push meant each change (new vendors, the scorer fix) shipped without breaking earlier results.

## What didn't
- **I assumed free tiers had capacity (A3) and tested vendors one at a time.** That turned a one-day milestone into three days.
- **I didn't check hardware against the model before planning the local run.** The 8 GB laptop was always going to struggle with the long audit prompt.
- **No written plan with target dates at the start.** I reconstructed the expected dates afterwards for this pack.
- **A slow response crashed a run (I2).** Retry logic covered errors but not timeouts.

## What I'd change next time
| Change | Why |
|---|---|
| Smoke-test every candidate vendor with a 3-claim run on day one, in parallel | Finds capacity problems before they hit the critical path |
| Check RAM and model size before committing to a local run | Avoids planning around hardware that can't do the job |
| Write the milestone plan with target dates before starting | Makes slips visible when they happen, not afterwards |
| Make "spot-check surprising results by hand" part of the definition of done | It found the most important bug in the program |
| Treat timeouts and connection drops as retryable from the start | They're the most common free-tier failure |
