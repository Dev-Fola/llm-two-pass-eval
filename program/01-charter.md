# Program charter: two-pass AI evaluation

**Owner:** Folarin Olawoye · **Dates:** Nov 30 – Dec 3, 2026 · **Status:** Closed

## Problem
My insurance-claims analysis product makes two model calls per claim: one drafts the discrepancy report, a second audits it before the customer sees it. The audit roughly doubles cost and latency per claim. It had never been measured, so I couldn't say whether it was worth keeping, or whether the answer depended on the model.

## Goal
A decision-grade answer to two questions:
1. Does the audit pass improve accuracy enough to justify its cost?
2. Does the answer hold on more than one model?

## Scope
**In:** a synthetic test set with known answers (25 claims, 139 planted discrepancies); automatic scoring; single-pass vs two-pass runs on a primary model and at least one other; a public dashboard; CI; a written recommendation.

**Out:** real customer claims (privacy); prompt tuning (would confound the comparison); paid models.

## Success criteria
| Criterion | Target |
|---|---|
| Test set | 25 claims, every answer known exactly |
| Primary model | Full run, both conditions |
| Second model | Full 25-claim run on a different model family |
| Reproducibility | Anyone can re-run from the repo; raw responses committed |
| Quality gate | Tests run on every push (CI) |
| Decision | Written keep/drop call on the audit pass, with conditions |

## Constraints
- **$0 budget.** Free tiers and local compute only.
- **Hardware:** one laptop with 8 GB RAM.
- **Same conditions for every model:** same prompts, temperature 0, JSON output.

## Dependencies
| Dependency | Needed for |
|---|---|
| Google Gemini API (free tier) | Primary model; Gemma as a candidate second model |
| Groq (free tier) | Fallback for the second model |
| Ollama | Local model option |
| Streamlit Community Cloud | Public dashboard |
| GitHub Actions | CI |

## Roles
- **Program owner, decision maker:** me
- **Build support:** AI coding assistant (Claude), directed by me; I own the design, review and decisions
