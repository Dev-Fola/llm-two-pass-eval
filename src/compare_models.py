"""Compare every model that has been run, and write the comparison into results/SUMMARY.md.

Looks for results/results.csv (the original Gemini run), results/gemini-*/results.csv (other
models on the Gemini API, such as Gemma) and results/groq-*/results.csv (open models on Groq) and results/ollama-*/results.csv (local models),
scores each one the same way, and replaces the "Model comparison" section of SUMMARY.md.
Run it on its own after copying results in, or let run_eval.py call it after every run:

    python src/compare_models.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from report import summarize  # noqa: E402
from scoring import parse_report, score  # noqa: E402

START = "<!-- model-comparison:start -->"
END = "<!-- model-comparison:end -->"
OLLAMA_CMD = "python src/run_eval.py --provider ollama --model qwen2.5:7b"
GROQ_CMD = "python src/run_eval.py --provider groq"


def safe_name(model: str) -> str:
    return "".join(c if c.isalnum() or c in "-._" else "-" for c in model)


def where_label(folder: str) -> str:
    if folder.startswith("ollama-"):
        return "Ollama, on my machine"
    if folder.startswith("groq-"):
        return "Groq free tier"
    return "Gemini API free tier"


def find_runs(results_dir: Path) -> list[Path]:
    runs = []
    if (results_dir / "results.csv").exists():
        runs.append(results_dir)
    for pattern in ("gemini-*", "groq-*", "ollama-*"):
        runs += sorted(p for p in results_dir.glob(pattern) if p.is_dir() and (p / "results.csv").exists())
    return runs


def code_total_perfect(run_dir: Path, rows: list[dict], claims: dict) -> dict | None:
    """Fully correct rate with the claim total added up in code, per mode (as in variants.py)."""
    out = {}
    for mode, kind in (("single_pass", "draft"), ("two_pass", "audit")):
        rs = [r for r in rows if r["mode"] == mode]
        ok = 0
        for r in rs:
            f = run_dir / "raw" / safe_name(r["model"]) / f"{r['claim_id']}.{kind}.json"
            if not (f.exists() and r["claim_id"] in claims):
                return None
            report = parse_report(json.loads(f.read_text())["text"])
            if report:
                fixed = dict(report, total_difference=round(
                    sum(float(d.get("difference", 0)) for d in report["discrepancies"]), 2))
                ok += bool(score(fixed, claims[r["claim_id"]]["ground_truth"])["perfect"])
        out[mode] = ok / len(rs) if rs else 0.0
    return out


def audit_effect(rows: list[dict]) -> tuple[int, int]:
    by = {}
    for r in rows:
        by.setdefault(r["claim_id"], {})[r["mode"]] = r["perfect"] == "True"
    fixed = sum(1 for v in by.values() if not v.get("single_pass") and v.get("two_pass"))
    broken = sum(1 for v in by.values() if v.get("single_pass") and not v.get("two_pass"))
    return fixed, broken


def collect(results_dir: Path) -> list[dict]:
    claims_file = ROOT / "data" / "claims.json"
    claims = ({c["claim_id"]: c for c in json.loads(claims_file.read_text())}
              if claims_file.exists() else {})
    models = []
    for run in find_runs(results_dir):
        rows = list(csv.DictReader(open(run / "results.csv")))
        s = summarize(rows)
        if not ("single_pass" in s and "two_pass" in s):
            continue
        fixed, broken = audit_effect(rows)
        models.append({
            "model": s["single_pass"]["model"],
            "where": where_label(run.name),
            "sp": s["single_pass"], "tp": s["two_pass"],
            "code": code_total_perfect(run, rows, claims),
            "fixed": fixed, "broken": broken,
        })
    return models


def render(models: list[dict]) -> str:
    pct = lambda v: f"{v * 100:.0f}%"
    lines = [START, "", "## Model comparison", ""]
    has_local = any(m["where"].startswith("Ollama") for m in models)
    if not models:
        return "\n".join(lines + ["No results yet.", "", END])

    head = "| Metric | " + " | ".join(f"{m['model']}<br>({m['where']})" for m in models) + " |"
    lines += [head, "|---|" + "---|" * len(models)]

    def row(label, fn):
        lines.append(f"| {label} | " + " | ".join(fn(m) for m in models) + " |")

    row("Claims scored", lambda m: str(m["sp"]["claims"]))
    row("Fully correct, single pass", lambda m: pct(m["sp"]["perfect_rate"]))
    row("Fully correct, two pass", lambda m: pct(m["tp"]["perfect_rate"]))
    row("Fully correct, two pass + total added in code",
        lambda m: pct(m["code"]["two_pass"]) if m["code"] else "n/a")
    row("Claims the audit fixed / broke", lambda m: f"{m['fixed']} / {m['broken']}")
    row("Discrepancies found (two pass)", lambda m: pct(m["tp"]["recall"]))
    row("Line differences correct (two pass)", lambda m: pct(m["tp"]["amount_rate"]))
    row("Claim total correct (two pass)", lambda m: pct(m["tp"]["total_rate"]))
    row("Invented line items (single / two pass)",
        lambda m: f"{m['sp']['hallucinated']} / {m['tp']['hallucinated']}")
    row("Unparseable responses (single / two pass)",
        lambda m: f"{m['sp']['unparsed']} / {m['tp']['unparsed']}")
    row("Tokens per claim (two pass)", lambda m: f"{m['tp']['tokens_per_claim']:,.0f}")
    row("Model time per claim, two pass (s)", lambda m: f"{m['tp']['latency_per_claim']:.1f}")
    row("Cost", lambda m: "$0 (runs locally)" if m["where"].startswith("Ollama") else "$0 (free tier)")

    counts = {m["sp"]["claims"] for m in models}
    lines.append("")
    if len(counts) > 1:
        lines.append("**Note:** the models scored different numbers of claims (a run was stopped early), "
                     "so compare rates with care until every run covers all claims.")
        lines.append("")
    lines.append("Same 25 claims and the same prompts for every model, at temperature 0. "
                 "Model time depends on where each model ran and on free-tier load, so compare "
                 "accuracy across models, not speed.")
    lines.append("")
    if len(models) == 1:
        lines.append("**Second model: not run yet.** To add one for free, run "
                     f"`{GROQ_CMD}` (an open model on Groq's free tier) or `{OLLAMA_CMD}` "
                     "(a local model through Ollama; setup in the README). "
                     "This table gains a column automatically.")
    elif not has_local:
        lines.append(f"A local model can be added the same way through Ollama: `{OLLAMA_CMD}` "
                     "(setup in the README).")
    lines += ["", "Generated by `src/compare_models.py`.", "", END]
    return "\n".join(lines)


def update_summary(results_dir: Path = ROOT / "results") -> str:
    results_dir = Path(results_dir)
    section = render(collect(results_dir))
    path = results_dir / "SUMMARY.md"
    text = path.read_text() if path.exists() else ""
    if START in text and END in text:
        before, rest = text.split(START, 1)
        after = rest.split(END, 1)[1]
        text = before + section + after
    else:
        text = text.rstrip("\n") + "\n\n" + section + "\n"
    path.write_text(text)
    print(f"Updated the model comparison in {path}")
    return section


if __name__ == "__main__":
    print(update_summary(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results"))
