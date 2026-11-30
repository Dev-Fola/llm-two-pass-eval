# Does a second AI pass catch the first one's mistakes?

An evaluation of the **draft-then-audit** pattern for LLM document analysis.

In a product I built for insurance claims, one model call drafts an analysis and a second call audits it before anything reaches a customer. The audit doubles the cost per claim. This project measures whether it's worth it, on a task where the correct answer is known exactly.

## Results

Model: `gemini-3.1-flash-lite` (free tier) · 25 claims · 139 planted discrepancies

![Single pass vs two pass](results/comparison.png)

| Metric | Single pass | Two pass |
|---|---|---|
| Discrepancies found | 99% | 100% |
| Reported items that were real | 100% | 100% |
| Line differences computed correctly | 96% | 99% |
| Claim total correct (within $1) | 92% | 96% |
| **Claims with a fully correct report** | **80%** (20/25) | **88%** (22/25) |
| **...with the total added up in code** | 80% (20/25) | **92%** (23/25) |
| Invented line items | 0 | 0 |
| Tokens per claim | 1,582 | 3,609 (2.3x) |
| Model time per claim | 6.7 s | 18.5 s |

Full output: [`results/SUMMARY.md`](results/SUMMARY.md), [`results/VARIANTS.md`](results/VARIANTS.md), per-claim scores in [`results/results.csv`](results/results.csv), and every raw model response in `results/raw/`.

### What I found

1. **The audit pass helped, but it isn't free.** Fully correct reports rose from 80% to 88% for 2.3x the tokens and almost 3x the time. Looking claim by claim, the audit **fixed 4 claims and broke 2.**
2. **It fixed the most expensive mistakes.** In two claims the drafter skipped an entire line item, worth $632 and $1,211. The auditor caught both. Omissions are the errors that cost a contractor the most money, and they're what the second pass is best at.
3. **It broke arithmetic that was already right.** In one claim the auditor re-added correct line items and landed $20 off. In another it replaced a correct amount ($149.49) with an unrounded one ($149.4545). Asking a model to "recompute everything" invites it to redo good work badly.
4. **The best design combines both.** Let the model find and classify discrepancies, and let code do the adding. Recomputing the total in code (from the model's own line items, no extra API calls) lifted the two-pass result to **92%**.
5. **Restraint was never the problem.** Neither pass invented a single line item across 25 claims.

**Recommendation:** for documents where errors cost money, use draft → audit → deterministic math checks. Use the model for judgment and matching, and keep arithmetic in code.

These are directional results from 25 claims on one model. The net gain is 3 claims, so treat it as evidence for the pattern, not a precise benchmark.

## The task

Each test case is a pair of estimates for the same property-damage job: one from a contractor, one from an insurance adjuster. The model must find every line item where the two disagree, classify why (missing item, lower quantity, lower price, or both), compute each dollar difference, and total them.

This is a good stress test for LLMs because it combines:
- **Matching:** the adjuster's list is shuffled, so items must be paired by code.
- **Arithmetic:** 14–22 line items per claim, each needing quantity × unit price to the cent.
- **Restraint:** most items match and must *not* be reported.

## Method

1. **Synthetic data with planted errors.** `src/generate_claims.py` builds 25 claims (seeded, reproducible). It starts from the contractor's estimate and plants 2–9 differences per claim in the adjuster's copy: removed items, cut quantities, cut prices, and sometimes an item only the adjuster included. Because every difference is planted, the ground truth is exact. All data is fictional.
2. **Two conditions, paired.**
   - *Single pass:* the drafter's report.
   - *Two pass:* that **same draft** reviewed and corrected by an auditor prompt.

   Reusing the draft means any difference between the conditions comes from the audit step alone.
3. **Automatic scoring** (`src/scoring.py`), per claim:

   | Metric | Meaning |
   |---|---|
   | Recall | Share of real discrepancies the model found |
   | Precision | Share of reported items that were real |
   | Line accuracy | Share of differences computed to within $0.01 |
   | Total accuracy | Claim total within $1.00 |
   | Fully correct | Every item found, nothing invented, every number right |
   | Invented items | Line items reported that don't exist or don't differ |

4. **Cost.** Token counts and model time are recorded per call, so the accuracy gain can be weighed against the extra cost.

Temperature is 0 and the response format is JSON for both passes.

## Run it yourself (free)

Requires Python 3.10+ and a free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).

```bash
pip install -r requirements.txt
cp .env.example .env              # Windows: copy .env.example .env
# open .env and paste your key after GEMINI_API_KEY=

python src/generate_claims.py     # writes data/claims.json
python src/run_eval.py --limit 3  # quick check on 3 claims
python src/run_eval.py            # full run (resumes automatically if interrupted)
```

No key? `python src/run_eval.py --mock` runs the whole pipeline offline with a fake model, so you can see how it works. The mock results say nothing about real model quality.

Other options: `--model <id>` to test a different Gemini model, `--list-models` to see what your key can use.

Free-tier limits are low and models sometimes return "high demand" errors, so calls are spaced several seconds apart, failures retry automatically, and every response is cached in `results/raw/`. If you hit a daily limit, run the same command the next day and it picks up where it stopped.

```bash
python src/variants.py   # re-score with totals computed in code (no API calls)
python -m pytest -q       # tests for the generator, the scorer, and an end-to-end mock run
```

## Project layout

```
src/generate_claims.py   synthetic claims + exact ground truth
src/prompts.py           drafter and auditor prompts
src/llm.py               Gemini REST client (rate limiting, retries) + offline mock
src/scoring.py           compares a report to the ground truth
src/run_eval.py          runs both conditions with caching and resume
src/report.py            SUMMARY.md and comparison chart
src/variants.py          re-scores cached responses with totals computed in code
tests/                   pytest suite
```

## Limitations

- **Synthetic data.** Real estimates are messier: scanned PDFs, inconsistent codes, notes in the margins. These results are a clean baseline, not a production guarantee.
- **One model family per run.** Run with `--model` against other models before generalizing.
- **The auditor sees the draft.** It can anchor on the draft's mistakes. A blind second pass followed by a comparison is a variant worth testing.
- **25 claims** is enough to see large effects, not small ones.

## Why this matters

When an AI output goes to someone who will act on it, like an insurance adjuster, a single unchecked pass is a risk. This project turns "add a review step" from a hunch into a measured trade-off: how much accuracy you gain, and what it costs.
