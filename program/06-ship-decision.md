# Ship decision: keep the audit pass?

**Decision: keep it, with two changes and a release gate.** Decided Dec 3, 2026.

## The question
Every claim costs two model calls: a draft and an audit. Is the audit worth roughly doubling the cost?

## Evidence
| | Gemini Flash-Lite (current model) | gpt-oss-120b |
|---|---|---|
| Fully correct, single pass | 80% | 20% |
| Fully correct, two pass | 88% | 40% |
| Two pass + total added up in code | 92% | 40% |
| Claims the audit fixed / broke | 4 / 2 | 5 / 0 |
| Invented line items (two pass) | 0 | 0 |
| Tokens per claim, single → two pass | 1,582 → 3,609 (2.3x) | 4,897 (two pass) |

A 3B model running locally got 0 of 4 pilot claims right in either mode and invented 22–25 line items, so small local models are out regardless of the audit.

## What the evidence says
1. **The audit catches the costliest errors.** On the current model, the two claims it fixed by catching skipped line items were worth $632 and $1,211 to the contractor. Omissions are the error customers feel most.
2. **It breaks arithmetic that was right.** On the current model, the audit broke 2 claims by redoing correct math badly. Computing the total in code recovered one of them (88% → 92%).
3. **It helps a weaker model more.** gpt-oss-120b doubled from 20% to 40% and nothing broke. The less reliable the drafter, the more the audit is worth.
4. **The remaining errors are line arithmetic.** gpt-oss found 99% of discrepancies but miscalculated 15% of line amounts. Adding up the total in code can't fix a wrong line.

## Decision
**Keep the audit pass.** It's the main defense against omissions, and an omission on one claim costs the customer far more than a second model call costs me.

**Changes:**
1. **Compute the claim total in code**, from the model's own line items. Proven: 88% → 92% on the current model, no extra API calls.
2. **Compute each line's difference in code too.** Next step: the model finds and classifies discrepancies; code does every calculation. To be measured with this same eval before it ships.

**Release gate for any model or prompt change:**
| Check | Bar |
|---|---|
| Fully correct, two pass | At or above the current result (92% with code totals) |
| Invented line items | 0 |
| Claims the audit breaks | No more than the current model (2) |
| Cost per claim | Reviewed against the accuracy change before switching |

## After launch
Real claims have no answer key, so production needs proxies:
- How often the audit changes the draft, and by how much
- Customer disputes of report amounts
- Cost and time per claim

## Caveats
25 synthetic claims, one run per model, and gpt-oss ran at low reasoning effort to fit the free tier. Directional evidence, strong enough to set the design, not to quote as a guaranteed accuracy rate.
