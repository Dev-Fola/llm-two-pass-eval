"""Score a model's discrepancy report against the planted ground truth."""
from __future__ import annotations

import json
import re

AMOUNT_TOLERANCE = 0.01   # $0.01 per line
TOTAL_TOLERANCE = 1.00    # $1.00 on the total


def parse_report(text: str) -> dict | None:
    """Extract the JSON report from model text. Returns None if unparseable."""
    if not text:
        return None
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1:
        return None
    try:
        data = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("discrepancies"), list):
        return None
    return data


def within(a: float, b: float, tolerance: float) -> bool:
    """Compare money in whole cents. Plain float subtraction can't represent most cent values
    exactly (167.25 - 167.24 is 0.01000000000002), so a 1-cent miss would sometimes fail a
    1-cent tolerance and sometimes pass it."""
    return round(abs(a - b) * 100) <= round(tolerance * 100)


def _num(x) -> float | None:
    try:
        return float(str(x).replace("$", "").replace(",", ""))
    except (TypeError, ValueError):
        return None


def score(report: dict | None, truth: dict) -> dict:
    expected = {d["code"]: d for d in truth["discrepancies"]}
    if report is None:
        return {"parsed": False, "expected": len(expected), "found": 0, "hallucinated": 0,
                "amount_correct": 0, "type_correct": 0, "recall": 0.0, "precision": 0.0,
                "total_correct": False, "perfect": False}

    predicted = {}
    for d in report.get("discrepancies", []):
        if isinstance(d, dict) and d.get("code"):
            predicted[str(d["code"]).strip().upper()] = d

    found = [c for c in predicted if c in expected]
    hallucinated = [c for c in predicted if c not in expected]
    amount_correct = 0
    type_correct = 0
    for c in found:
        p, t = predicted[c], expected[c]
        diff = _num(p.get("difference"))
        if diff is not None and within(diff, t["difference"], AMOUNT_TOLERANCE):
            amount_correct += 1
        if str(p.get("type", "")).strip().lower() == t["type"]:
            type_correct += 1

    total = _num(report.get("total_difference"))
    total_correct = total is not None and within(total, truth["total_difference"], TOTAL_TOLERANCE)
    recall = len(found) / len(expected) if expected else 1.0
    precision = len(found) / len(predicted) if predicted else (1.0 if not expected else 0.0)
    perfect = (len(found) == len(expected) and not hallucinated
               and amount_correct == len(expected) and total_correct)
    return {"parsed": True, "expected": len(expected), "found": len(found),
            "hallucinated": len(hallucinated), "amount_correct": amount_correct,
            "type_correct": type_correct, "recall": round(recall, 4),
            "precision": round(precision, 4), "total_correct": total_correct, "perfect": perfect}
