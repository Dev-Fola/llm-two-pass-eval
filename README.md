# Does a second AI pass catch the first one's mistakes?

An evaluation of the **draft-then-audit** pattern for LLM document analysis.

[![tests](https://github.com/Dev-Fola/llm-two-pass-eval/actions/workflows/tests.yml/badge.svg)](https://github.com/Dev-Fola/llm-two-pass-eval/actions/workflows/tests.yml)

**Live dashboard:** [llm-two-pass-eval-d2neboqdn7u9mjhqpwvgpg.streamlit.app](https://llm-two-pass-eval-d2neboqdn7u9mjhqpwvgpg.streamlit.app/). Filter by claim and see what the audit fixed and what it broke.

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

### Second model: does the pattern hold?

Same 25 claims, same prompts, temperature 0, all free:

| | Gemini 3.1 Flash-Lite<br>(Gemini API) | gpt-oss-120b<br>(open model, Groq) | Llama 3.2 3B<br>(open model, laptop) |
|---|---|---|---|
| Claims run | 25 | 25 | 4 (pilot) |
| Fully correct, single pass | 80% | 20% | 0% |
| Fully correct, two pass | 88% | 40% | 0% |
| ...with the total added up in code | 92% | 40% | 0% |
| Claims the audit fixed / broke | 4 / 2 | 5 / 0 | 0 / 0 |
| Discrepancies found (two pass) | 100% | 99% | 87% |
| Line differences correct (two pass) | 99% | 85% | 0% |
| Invented line items (two pass) | 0 | 0 | 25 |

- **The audit helped the weaker model more, and broke nothing.** gpt-oss-120b doubled from 20% to 40% fully correct, with 5 claims fixed and none broken. The audit's value grows as the drafter gets less reliable.
- **Finding the problems isn't the bottleneck; the arithmetic is.** gpt-oss found 99% of the planted discrepancies but miscalculated 15% of the line amounts (19 lines, off by 2 cents to $2, mostly quantity × price). Adding up the total in code didn't help here because the errors are inside the lines. The fix that follows is the same one finding 4 points to, pushed further: have code compute each line's difference from the quantities and prices too, and let the model only find and classify.
- **A laptop-sized model can't do this task.** Llama 3.2 3B, run locally through Ollama on an 8 GB machine, got every line amount wrong and invented line items that weren't there: 22 with one pass and 25 with two, across the 4 claims. This is a 4-claim pilot: the run was stopped because the audit prompt was too slow on 8 GB of RAM. Still, the pattern was the same on every claim.
- **Caveats:** gpt-oss ran with reasoning effort set to low to fit the free tier's tokens-per-minute limit, so more reasoning might close part of the arithmetic gap. One run per model; directional, not definitive. A Gemma 4 run was attempted but abandoned after 3 claims because the free endpoint was overloaded. While adding these models I found and fixed a scoring bug: money was compared as floating-point numbers, so a miss of exactly 1 cent sometimes failed the 1-cent tolerance. Amounts are now compared in whole cents. That changed one gpt-oss claim (36% to 40% two-pass) and none of the Gemini results.

Full model comparison: [`results/SUMMARY.md`](results/SUMMARY.md#model-comparison). Raw responses and per-claim scores for each model are in `results/groq-openai-gpt-oss-120b/` and `results/ollama-llama3.2-3b/`.

Full output: [`results/SUMMARY.md`](results/SUMMARY.md), [`results/VARIANTS.md`](results/VARIANTS.md), per-claim scores in [`results/results.csv`](results/results.csv), and every raw model response in `results/raw/`.

### What I found

1. **The audit pass helped, but it isn't free.** Fully correct reports rose from 80% to 88% for 2.3x the tokens and almost 3x the time. Looking claim by claim, the audit **fixed 4 claims and broke 2.**
2. **It fixed the most expensive mistakes.** In two claims the drafter skipped an entire line item, worth $632 and $1,211. The auditor caught both. Omissions are the errors that cost a contractor the most money, and they're what the second pass is best at.
3. **It broke arithmetic that was already right.** In one claim the auditor re-added correct line items and landed $20 off. In another it replaced a correct amount ($149.49) with an unrounded one ($149.4545). Asking a model to "recompute everything" invites it to redo good work badly.
4. **The best design combines both.** Let the model find and classify discrepancies, and let code do the adding. Recomputing the total in code (from the model's own line items, no extra API calls) lifted the two-pass result to **92%**.
5. **Restraint was never the problem for Gemini.** Neither pass invented a single line item across 25 claims (the 3B local model did; see above).

**Recommendation:** for documents where errors cost money, use draft → audit → deterministic math checks. Use the model for judgment and matching, and keep arithmetic in code.

The findings above are for the main model (Gemini 3.1 Flash-Lite) on 25 claims; the other two models are summarized earlier. The net gain is 3 claims, so treat these as evidence for the pattern, not a precise benchmark.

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

Requires Python 3.11+ and a free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).

```bash
pip install -r requirements.txt
cp .env.example .env              # Windows: copy .env.example .env
# open .env and paste your key after GEMINI_API_KEY=

python src/generate_claims.py     # writes data/claims.json
python src/run_eval.py --limit 3  # quick check on 3 claims
python src/run_eval.py            # full run (resumes automatically if interrupted)
```

No key? `python src/run_eval.py --mock` runs the whole pipeline offline with a fake model, so you can see how it works. The mock results say nothing about real model quality.

Other options: `--model <id>` to test a different Gemini model, `--list-models` to see what your key can use, `--provider ollama` to use a local model (next section).

Free-tier limits are low and models sometimes return "high demand" errors, so calls are spaced several seconds apart, failures retry automatically, and every response is cached in `results/raw/`. If you hit a daily limit, run the same command the next day and it picks up where it stopped.

```bash
python src/variants.py   # re-score with totals computed in code (no API calls)
python -m pytest -q       # generator, scorer, end-to-end mock run, and dashboard (needs dashboard/requirements.txt; skipped otherwise)
```

## Program artifacts

I also ran this as a program and wrote it up the way I would at work: charter, milestone plan, RAID log, two status reports (one from the week it went wrong), a ship decision and a retrospective. See [`program/`](program/).

## Second model: an open model on Groq (free)

[Groq](https://console.groq.com) hosts open-weights models on a free tier with no credit card. The default is `openai/gpt-oss-120b`, OpenAI's open-weights model; its free limits are well above what 25 claims need.

1. Sign up at console.groq.com, open **API Keys**, create a key.
2. Add a line to your `.env`: `GROQ_API_KEY=your_key`
3. Run:
   ```bash
   python src/run_eval.py --provider groq --limit 3   # quick check
   python src/run_eval.py --provider groq             # all 25 claims
   python src/run_eval.py --provider groq --list-models
   ```

Results go to `results/groq-<model>/` and the comparison updates automatically. Settings match the Gemini run (temperature 0, JSON output); for gpt-oss models the reasoning effort is set to low so each call stays inside the free tokens-per-minute limit.

## Gemma on the same free Gemini key

Gemma is Google's open-weights model family, and the Gemini API serves it on the free tier, so it uses the key you already have. In practice the free Gemma service is often overloaded (minutes per answer, frequent 503s), so Groq is the more reliable free option:

```bash
python src/run_eval.py --model gemma-4-31b-it --limit 3   # quick check
python src/run_eval.py --model gemma-4-31b-it             # all 25 claims
```

`--list-models` shows every model your key can use. Results go to `results/gemini-<model>/`, and the comparison in `results/SUMMARY.md` updates automatically. Some models reject the API's JSON mode. When that happens, the client says so and carries on without it, since the prompt already asks for JSON only.

## Second model: a local model through Ollama

[Ollama](https://ollama.com) runs open models on your own computer, so the comparison costs nothing: no API key, no per-call charges. The local model gets the same 25 claims, the same prompts, temperature 0 and JSON output. The only setting that differs is a larger context window (8,192 tokens), because Ollama's default is small enough to silently cut off the audit prompt.

**Setup (one time):**

1. **Install Ollama.**
   - Windows: download and run the installer from [ollama.com/download/windows](https://ollama.com/download/windows). Ollama then runs in the background (it has a tray icon).
   - macOS: download the app from [ollama.com/download/mac](https://ollama.com/download/mac) and open it.
   - Linux: `curl -fsSL https://ollama.com/install.sh | sh`
2. **Download a model** (about 4.7 GB for the default):
   ```bash
   ollama pull qwen2.5:7b
   ```
   It needs about 8 GB of free RAM. With less, use `llama3.2:3b` (about 2 GB). It's faster, but expect lower accuracy.
3. **Check that it works:**
   ```bash
   ollama list                       # the model should be listed
   python src/run_eval.py --provider ollama --list-models
   ```

**Run it:**

```bash
python src/run_eval.py --provider ollama --limit 3   # quick check on 3 claims
python src/run_eval.py --provider ollama             # all 25 claims, default model qwen2.5:7b
python src/run_eval.py --provider ollama --model llama3.2:3b
```

Results go to `results/ollama-<model>/` (`results.csv`, `SUMMARY.md`, `comparison.png` and every raw response). After each run, `src/compare_models.py` refreshes the **Model comparison** section of `results/SUMMARY.md` with a column per model, and the dashboard gains a model picker. You can also run `python src/compare_models.py` on its own.

**How long it takes:** on a laptop CPU, a 7B model can take a minute or more per call, so a full run (50 calls) can take an hour or two. A GPU makes it much faster. Every response is cached, so you can stop with Ctrl+C and rerun the same command to resume.

**Troubleshooting:**
- *"Can't reach Ollama"*: open the Ollama app, or run `ollama serve`. If Ollama runs on another machine or port, set `OLLAMA_HOST`, for example `OLLAMA_HOST=http://192.168.1.20:11434`.
- *"Ollama doesn't have the model"*: run the `ollama pull` command in the error message.
- *"Ollama took longer than 900s"*: the machine is too slow for that model. Try `llama3.2:3b`.

Without Ollama installed, the tests still cover this path: `tests/test_ollama.py` runs the full pipeline against a simulated Ollama server, so CI checks the Ollama code on every push.

## Dashboard

`dashboard/app.py` is a Streamlit app that reads `results/results.csv` (and the cached raw responses, if present) and shows:
- headline accuracy, token cost and model time for both conditions
- the single vs two-pass comparison chart and table
- the "total added up in code" variant
- every claim side by side, labelled by what the audit did (fixed it, broke it, or no change)
- any single claim's scores and the model's raw report

Sidebar filters narrow everything to the claims or outcomes you pick. Its numbers are computed with the same definitions as `src/report.py`, and a test checks they match `SUMMARY.md` and `VARIANTS.md`.

```bash
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```

## Run it in Docker

The image holds the code, data and cached results, with no API key inside.

```bash
docker build -t llm-two-pass-eval .
docker run --rm llm-two-pass-eval --mock                 # offline, no key, no cost
docker run --rm -e GEMINI_API_KEY=your_key \
  -v "$(pwd)/results:/app/results" llm-two-pass-eval      # real run; results land in your folder
```

Arguments after the image name go straight to `src/run_eval.py` (`--limit 3`, `--model <id>` and so on).

To use Ollama from inside the container, point it at Ollama on your machine:

```bash
docker run --rm -e OLLAMA_HOST=http://host.docker.internal:11434 \
  -v "$(pwd)/results:/app/results" llm-two-pass-eval --provider ollama
```

On Linux, also add `--add-host=host.docker.internal:host-gateway`.

## Continuous integration

`.github/workflows/tests.yml` runs on every push and pull request:
- **pytest** on Python 3.11 and 3.12: the generator, the scorer, an end-to-end mock run, the Ollama client and a full run against a simulated Ollama server, the model comparison, and the dashboard (its numbers, a headless render of the app, and switching models). No API key or Ollama needed.
- **Docker:** builds the image and runs the offline eval inside it.


```
src/generate_claims.py   synthetic claims + exact ground truth
src/prompts.py           drafter and auditor prompts
src/llm.py               Gemini, Groq and Ollama clients (rate limiting, retries), offline mock
src/scoring.py           compares a report to the ground truth
src/run_eval.py          runs both conditions with caching and resume
src/report.py            SUMMARY.md and comparison chart
src/variants.py          re-scores cached responses with totals computed in code
src/compare_models.py    model-by-model comparison section in SUMMARY.md
dashboard/app.py         Streamlit dashboard
dashboard/data.py        dashboard data loading and summaries (tested)
tests/                   pytest suite
Dockerfile               runs the eval in a container
.github/workflows/       CI: tests on every push, Docker build check
```

## Limitations

- **Synthetic data.** Real estimates are messier: scanned PDFs, inconsistent codes, notes in the margins. These results are a clean baseline, not a production guarantee.
- **Three models, one run each.** Gemini Flash-Lite and gpt-oss-120b ran all 25 claims; Llama 3.2 3B is a 4-claim pilot. Treat the cross-model results as directional.
- **The auditor sees the draft.** It can anchor on the draft's mistakes. A blind second pass followed by a comparison is a variant worth testing.
- **25 claims** is enough to see large effects, not small ones.

## Why this matters

When an AI output goes to someone who will act on it, like an insurance adjuster, a single unchecked pass is a risk. This project turns "add a review step" from a hunch into a measured trade-off: how much accuracy you gain, and what it costs.
