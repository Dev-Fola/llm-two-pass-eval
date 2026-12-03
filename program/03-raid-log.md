# RAID log

Risks, assumptions, issues and decisions, logged as they came up. Dates are 2026.

## Risks
| ID | Risk | Likelihood / impact | Mitigation | Outcome |
|---|---|---|---|---|
| R1 | Free-tier vendors throttle or go down mid-run | High / High | Cache every response so runs resume; retry with back-off; keep more than one candidate vendor | **Happened** (I1, I3). Caching and the vendor fallback (D2) contained it |
| R2 | Results don't generalize beyond one model | Medium / High | Second model from a different family (M4) | Tested: pattern held, with a twist (see ship decision) |
| R3 | 8 GB laptop can't run a useful local model | High / Medium | Size the model to the RAM; don't make the local run critical-path | **Happened** (I4). Local run cut to a labelled pilot (D4) |
| R4 | Scoring bugs make results wrong | Medium / High | Unit tests on the scorer; spot-check surprising results by hand | **Happened** (I6). Caught by the spot-check before publishing |
| R5 | Model versions get retired, so results can't be reproduced | Medium / Medium | Commit every raw response and the exact model IDs | Open. One candidate model was already closed to new users (I3) |
| R6 | gpt-oss ran at low reasoning effort to fit the free tokens-per-minute limit, which may understate it | Medium / Medium | State it as a caveat next to the result | Open. Logged as a caveat in the README |

## Assumptions
| ID | Assumption | Status |
|---|---|---|
| A1 | Synthetic claims with planted discrepancies exercise the same failure modes as real claims | Unverified. Real claims are out of scope for privacy |
| A2 | One run per model is enough for a directional answer | Accepted, stated as a caveat |
| A3 | Free tiers have enough capacity for 50 calls per model | Wrong for Google's free Gemma and Flash on Nov 30 – Dec 1; right for Groq |

## Issues
| ID | Date | Issue | Resolution | Closed |
|---|---|---|---|---|
| I1 | Nov 30 | Gemma 4 31B free endpoint overloaded: repeated 503 errors, 2–4 minutes per answer | Kept the 3 finished claims; moved to other candidates (D2) | Dec 1 |
| I2 | Nov 30 | A slow response (no answer within 180 s) crashed the run instead of retrying | Timeouts and dropped connections now back off and retry like a 503; timeout raised to 300 s; test added | Nov 30 |
| I3 | Dec 1 | Gemini 3.5 Flash overloaded; Gemini 2.5 Flash returned "no longer available to new users" | Switched vendor (D2) | Dec 1 |
| I4 | Dec 1 | Llama 3.2 3B on the laptop took 5–8 min per claim and stalled on claim 5's audit prompt (over 15 min) | Stopped the run; kept 4 claims as a pilot (D4) | Dec 3 |
| I5 | Dec 3 | Groq account sign-in failed with both GitHub and Google | Resolved the same morning; key created | Dec 3 |
| I6 | Dec 3 | Scorer compared money as floating-point numbers, so a miss of exactly 1 cent sometimes failed the 1-cent tolerance | Compare in whole cents; test added; all results rescored. Gemini unchanged; one gpt-oss claim changed (two-pass 36% → 40%) | Dec 3 |

## Decisions
| ID | Date | Decision | Why |
|---|---|---|---|
| D1 | Nov 30 | $0 budget: free tiers and local compute only | The point is evidence anyone can reproduce for free |
| D2 | Dec 1 | Second model moves from Google's free tier to gpt-oss-120b on Groq | Google's free endpoints were overloaded or closed (I1, I3); Groq's free limits cover the 50 calls with room to spare |
| D3 | Dec 1 | Local model is Llama 3.2 3B, not Qwen 2.5 7B | 8 GB RAM; the 7B model needs more headroom |
| D4 | Dec 3 | Local run published as a 4-claim pilot, clearly labelled | A full run would take days on this laptop; 4 claims already showed a consistent pattern |
| D5 | Dec 3 | Gemma's 3-claim partial run left out of the comparison | Too small to say anything; it would add noise, not evidence |
| D6 | Dec 3 | Publish the scorer bug (I6) in the README instead of fixing it quietly | Readers need to know the numbers were checked and what changed |
