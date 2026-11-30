import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from scoring import parse_report, score

TRUTH = {"discrepancies": [
    {"code": "A", "type": "missing", "contractor_amount": 100.0, "adjuster_amount": 0.0, "difference": 100.0},
    {"code": "B", "type": "quantity", "contractor_amount": 50.0, "adjuster_amount": 30.0, "difference": 20.0},
], "total_difference": 120.0}


def test_perfect_report():
    s = score({"discrepancies": TRUTH["discrepancies"], "total_difference": 120.0}, TRUTH)
    assert s["perfect"] and s["recall"] == 1 and s["precision"] == 1


def test_missed_item_and_hallucination():
    rep = {"discrepancies": [TRUTH["discrepancies"][0],
                             {"code": "Z", "type": "price", "difference": 5}], "total_difference": 105}
    s = score(rep, TRUTH)
    assert s["found"] == 1 and s["hallucinated"] == 1 and not s["perfect"]
    assert s["recall"] == 0.5 and s["precision"] == 0.5


def test_arithmetic_error_detected():
    bad = dict(TRUTH["discrepancies"][1], difference=21.0)
    s = score({"discrepancies": [TRUTH["discrepancies"][0], bad], "total_difference": 121.0}, TRUTH)
    assert s["amount_correct"] == 1 and s["total_correct"] and not s["perfect"]


def test_parse_handles_code_fences_and_garbage():
    assert parse_report('```json\n{"discrepancies": [], "total_difference": 0}\n```') is not None
    assert parse_report("not json at all") is None
    assert score(None, TRUTH)["parsed"] is False
