"""Run the single-pass vs two-pass evaluation.

For each claim:
  single pass = the drafter's report on its own
  two pass    = the same draft, then reviewed and corrected by the auditor

Because the two-pass result reuses the exact draft scored as the single pass,
the comparison is paired: any difference comes from the audit step alone.

Raw model responses are cached in results/raw/, so an interrupted run
(for example, after hitting a free-tier daily limit) resumes where it stopped.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from llm import GeminiClient, LLMError, MockClient  # noqa: E402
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
    ap.add_argument("--model", default=None, help="Gemini model id (default from .env or gemini-3.1-flash-lite)")
    ap.add_argument("--list-models", action="store_true", help="Print Gemini models available to your key")
    ap.add_argument("--out", default=None, help="Results folder (default results/ or results-mock/)")
    args = ap.parse_args()

    load_env()
    claims = json.loads(Path(args.claims).read_text())
    if args.limit:
        claims = claims[: args.limit]

    if args.mock:
        client = MockClient({c["claim_id"]: c for c in claims})
    else:
        client = GeminiClient(model=args.model)
        if args.list_models:
            print("\n".join(client.list_models()))
            return

    out = Path(args.out) if args.out else ROOT / ("results-mock" if args.mock else "results")
    raw_dir = out / "raw" / client.model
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


if __name__ == "__main__":
    main()
