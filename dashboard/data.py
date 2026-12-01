"""Data loading and summaries for the dashboard. Plain pandas, no Streamlit, so it can be tested."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "results"
RESULTS_CSV = RESULTS_DIR / "results.csv"
CLAIMS_JSON = ROOT / "data" / "claims.json"

MODES = {"single_pass": "Single pass", "two_pass": "Two pass"}
RAW_FILE = {"single_pass": "draft", "two_pass": "audit"}

BOOL_COLS = ["parsed", "total_correct", "perfect"]

OUTCOMES = {
    (True, True): "Correct both ways",
    (False, True): "Fixed by the audit",
    (True, False): "Broken by the audit",
    (False, False): "Wrong both ways",
}


def safe_name(model: str) -> str:
    return "".join(c if c.isalnum() or c in "-._" else "-" for c in model)


def list_runs(results_dir: Path = RESULTS_DIR) -> dict[str, Path]:
    """Every model with results: results/ (original Gemini run), results/gemini-*/, results/ollama-*/."""
    runs = {}
    dirs = [results_dir] + [d for p in ("gemini-*", "groq-*", "ollama-*")
                            for d in sorted(results_dir.glob(p)) if d.is_dir()]
    for d in dirs:
        f = d / "results.csv"
        if f.exists():
            model = pd.read_csv(f, usecols=["model"])["model"].iloc[0]
            where = ("local, Ollama" if d.name.startswith("ollama-") else
                     "Groq free tier" if d.name.startswith("groq-") else "Gemini free tier")
            runs[f"{model} ({where})"] = d
    return runs


def load_results(path: Path = RESULTS_CSV) -> pd.DataFrame:
    df = pd.read_csv(path)
    for col in BOOL_COLS:
        df[col] = df[col].astype(str).str.lower().eq("true")
    df["tokens"] = df["input_tokens"] + df["output_tokens"]
    return df


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    """Same definitions as src/report.py, so the dashboard matches SUMMARY.md."""
    rows = []
    for mode, label in MODES.items():
        rs = df[df["mode"] == mode]
        if rs.empty:
            continue
        expected, found, halluc = rs["expected"].sum(), rs["found"].sum(), rs["hallucinated"].sum()
        rows.append({
            "mode": mode,
            "Condition": label,
            "Claims": len(rs),
            "Discrepancies found": found / expected if expected else 0.0,
            "Reported items that were real": found / (found + halluc) if (found + halluc) else 0.0,
            "Line differences correct": rs["amount_correct"].sum() / expected if expected else 0.0,
            "Claim total correct": rs["total_correct"].mean(),
            "Fully correct reports": rs["perfect"].mean(),
            "Invented line items": int(halluc),
            "Tokens per claim": rs["tokens"].mean(),
            "Model time per claim (s)": rs["latency_s"].mean(),
        })
    return pd.DataFrame(rows)


def per_claim(df: pd.DataFrame) -> pd.DataFrame:
    """One row per claim with both conditions side by side and what the audit did."""
    wide = df.pivot(index="claim_id", columns="mode",
                    values=["perfect", "recall", "amount_correct", "total_correct", "tokens", "latency_s"])
    wide.columns = [f"{metric}_{mode}" for metric, mode in wide.columns]
    wide = wide.reset_index()
    wide["expected"] = df.groupby("claim_id")["expected"].first().values
    wide["outcome"] = [OUTCOMES[(bool(a), bool(b))]
                       for a, b in zip(wide["perfect_single_pass"], wide["perfect_two_pass"])]
    return wide


def code_total_variant(df: pd.DataFrame, run_dir: Path = RESULTS_DIR) -> pd.DataFrame | None:
    """Re-score cached responses with the claim total added up in code (same as src/variants.py).

    Returns one row per claim and mode with a `perfect_code_total` column, or None when the
    raw responses or claims file aren't available.
    """
    raw_dir = run_dir / "raw"
    if not (CLAIMS_JSON.exists() and raw_dir.exists()):
        return None
    sys.path.insert(0, str(ROOT / "src"))
    from scoring import parse_report, score  # noqa: E402

    claims = {c["claim_id"]: c for c in json.loads(CLAIMS_JSON.read_text())}
    out = []
    for _, r in df.iterrows():
        f = raw_dir / safe_name(r["model"]) / f"{r['claim_id']}.{RAW_FILE[r['mode']]}.json"
        claim = claims.get(r["claim_id"])
        if not (f.exists() and claim):
            return None
        report = parse_report(json.loads(f.read_text())["text"])
        ok = False
        if report:
            fixed = dict(report, total_difference=round(
                sum(float(d.get("difference", 0)) for d in report["discrepancies"]), 2))
            ok = bool(score(fixed, claim["ground_truth"])["perfect"])
        out.append({"claim_id": r["claim_id"], "mode": r["mode"], "perfect_code_total": ok})
    return pd.DataFrame(out)


def raw_report(model: str, claim_id: str, mode: str, run_dir: Path = RESULTS_DIR) -> str | None:
    f = run_dir / "raw" / safe_name(model) / f"{claim_id}.{RAW_FILE[mode]}.json"
    return json.loads(f.read_text())["text"] if f.exists() else None
