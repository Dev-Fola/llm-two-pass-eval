"""Run the single-pass vs two-pass evaluation.

For each claim:
  single pass = the drafter's report on its own
  two pass    = the same draft, then reviewed and corrected by the auditor

Because the two-pass result reuses the exact draft scored as the single pass,
the comparison is paired: any difference comes from the audit step alone.

Raw model responses are cached in results/raw/, so an interrupted run
(for example, after hitting a free-tier daily limit) resumes where it stopped.

Providers: Gemini free tier (default), a local model through Ollama
(--provider ollama), an open model on Groq's free tier (--provider groq),
or the offline mock (--mock). Each local model's results
go to their own folder, results/ollama-<model>/, and the model comparison in
results/SUMMARY.md is refreshed after every run.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from compare_models import safe_name  # noqa: E402
from llm import GEMINI_DEFAULT_MODEL, GeminiClient, GroqClient, LLMError, MockClient, OllamaClient  # noqa: E402
from prompts import audit_prompt, draft_prompt  # noqa: E402
from scoring import parse_report, score  # noqa: E402


def load_env() -> None:
    env = ROOT / ".env"
    if env.exists():
        import os
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def default_out(provider: str, model: str, mock: bool = False) -> Path:
    """Where a run's results go. The original Gemini run stays in results/; every other model
    gets its own folder so runs never overwrite each other."""
    if mock:
        return ROOT / "results-mock"
    if provider in ("ollama", "groq"):
        return ROOT / "results" / f"{provider}-{safe_name(model)}"
    if model != GEMINI_DEFAULT_MODEL:
        return ROOT / "results" / f"gemini-{safe_name(model)}"
    return ROOT / "results"


def cached_call(client, prompt: str, cache_file: Path) -> dict:
    if cache_file.exists():
        return json.loads(cache_file.read_text())
    result = client.generate(prompt)
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(result, indent=2))
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--claims", default=str(ROOT / "data" / "claims.json"))
    ap.add_argument("--limit", type=int, default=None, help="Only run the first N claims")
    ap.add_argument("--mock", action="store_true", help="Use the offline mock model (no API key, no cost)")
    ap.add_argument("--provider", choices=["gemini", "groq", "ollama"], default="gemini",
                    help="gemini (free tier, GEMINI_API_KEY), groq (free tier, GROQ_API_KEY) or ollama (local, no key)")
    ap.add_argument("--model", default=None,
                    help="Model id (defaults: Gemini gemini-3.1-flash-lite, Groq openai/gpt-oss-120b, Ollama qwen2.5:7b)")
    ap.add_argument("--num-ctx", type=int, default=8192, help="Ollama context window in tokens")
    ap.add_argument("--list-models", action="store_true", help="Print the models this provider can use")
    ap.add_argument("--out", default=None, help="Results folder (default results/ or results-mock/)")
    args = ap.parse_args()

    load_env()
    claims = json.loads(Path(args.claims).read_text())
    if args.limit:
        claims = claims[: args.limit]

    if args.mock:
        client = MockClient({c["claim_id"]: c for c in claims})
    else:
        try:
            if args.provider == "ollama":
                client = OllamaClient(model=args.model, num_ctx=args.num_ctx)
            elif args.provider == "groq":
                client = GroqClient(model=args.model)
            else:
                client = GeminiClient(model=args.model)
            if args.list_models:
                print("\n".join(client.list_models()))
                return
        except LLMError as e:
            sys.exit(str(e))

    out = Path(args.out) if args.out else default_out(args.provider, client.model, args.mock)
    raw_dir = out / "raw" / safe_name(client.model)
    rows = []
    for n, claim in enumerate(claims, 1):
        cid = claim["claim_id"]
        try:
            draft = cached_call(client, draft_prompt(claim), raw_dir / f"{cid}.draft.json")
            audit = cached_call(client, audit_prompt(claim, draft["text"]), raw_dir / f"{cid}.audit.json")
        except LLMError as e:
            print(f"\nStopped at {cid}: {e}\nRe-run the same command later to resume from the cache.")
            break
        truth = claim["ground_truth"]
        for mode, report_text, calls in (("single_pass", draft["text"], [draft]),
                                         ("two_pass", audit["text"], [draft, audit])):
            s = score(parse_report(report_text), truth)
            rows.append({"claim_id": cid, "mode": mode, "model": client.model, **s,
                         "input_tokens": sum(c["input_tokens"] for c in calls),
                         "output_tokens": sum(c["output_tokens"] for c in calls),
                         "latency_s": round(sum(c["latency_s"] for c in calls), 2)})
        print(f"[{n}/{len(claims)}] {cid} done", flush=True)

    if not rows:
        print("No results to write.")
        return
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"\nWrote {len(rows)} rows to {out / 'results.csv'}")

    from report import build_report
    build_report(out)
    if not args.mock and not args.out:
        from compare_models import update_summary
        update_summary(ROOT / "results")


if __name__ == "__main__":
    main()
