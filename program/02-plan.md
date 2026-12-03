# Milestone plan

The "Expected" column is what I was aiming for when each piece of work started, not a plan written in advance; the "Actual" dates come from the commit history.

| # | Milestone | Expected | Actual | Depends on | Status |
|---|---|---|---|---|---|
| M1 | Baseline eval published (Gemini Flash-Lite, 25 claims) | Nov 30 | Nov 30 | Gemini free tier | Done |
| M2 | Dashboard live + CI on every push + Docker | Nov 30 | Nov 30 | Streamlit Cloud, GitHub Actions | Done |
| M3 | Second-model support built and tested | Nov 30 | Nov 30 (Ollama, Gemma); Dec 1 (Groq) | — | Done, re-scoped |
| M4 | Second model: full 25-claim run | Dec 1 | Dec 3 | Second-model vendor | Done, 2 days late |
| M5 | Results, comparison and write-up published | Dec 1 | Dec 3 | M4 | Done, 2 days late |
| M6 | Ship decision on the audit pass | Dec 1 | Dec 3 | M5 | Done |

## Critical path
M1 → M4 → M5 → M6. M4 was the only milestone that depended on a vendor I didn't control, which is where the slip came from.

## What changed the plan
The second model went through four candidates before one worked. Each switch is logged with its reason in the [RAID log](03-raid-log.md):

| Attempt | Candidate | Outcome |
|---|---|---|
| 1 | Gemma 4 31B (Gemini API free tier) | Free endpoint overloaded: 3 claims in a day |
| 2 | Gemini 3.5 Flash / 2.5 Flash | Overloaded / closed to new users |
| 3 | Llama 3.2 3B on my laptop (Ollama) | Too slow on 8 GB RAM: stalled at claim 5 |
| 4 | gpt-oss-120b on Groq (free tier) | Full 25-claim run in minutes |
