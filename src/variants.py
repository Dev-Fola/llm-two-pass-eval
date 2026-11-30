"""Extra analysis: what if the code, not the model, adds up the total?

Re-scores the cached responses (no new API calls) with total_difference
recomputed in Python as the sum of the model's own line differences.
This isolates errors in the model's final addition from errors in finding
and pricing line items.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from scoring import parse_report, score  # noqa: E402


def main(model: str = "gemini-3.1-flash-lite") -> None:
    claims = json.loads((ROOT / "data" / "claims.json").read_text())
    raw = ROOT / "results" / "raw" / model
    counts = {k: 0 for k in ("single", "two", "single_code", "two_code")}
    n = 0
    for c in claims:
        files = {m: raw / f"{c['claim_id']}.{m}.json" for m in ("draft", "audit")}
        if not all(f.exists() for f in files.values()):
            continue
        n += 1
        for m, key in (("draft", "single"), ("audit", "two")):
            report = parse_report(json.loads(files[m].read_text())["text"])
            counts[key] += score(report, c["ground_truth"])["perfect"]
            if report:
                fixed = dict(report, total_difference=round(
                    sum(float(d.get("difference", 0)) for d in report["discrepancies"]), 2))
                counts[key + "_code"] += score(fixed, c["ground_truth"])["perfect"]
    pct = lambda k: f"{counts[k]}/{n} ({counts[k] / n:.0%})"
    md = ["# Variant: total computed in code", "",
          "| Condition | Fully correct claims |", "|---|---|",
          f"| Single pass | {pct('single')} |",
          f"| Single pass, total computed in code | {pct('single_code')} |",
          f"| Two pass | {pct('two')} |",
          f"| Two pass, total computed in code | {pct('two_code')} |", "",
          "Re-scored from cached responses by `src/variants.py`; no extra API calls."]
    (ROOT / "results" / "VARIANTS.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main(*sys.argv[1:])
