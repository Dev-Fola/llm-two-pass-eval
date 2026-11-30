import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from generate_claims import generate, line_amount


def test_deterministic():
    assert generate(3, 1) == generate(3, 1)


def test_ground_truth_matches_estimates():
    for claim in generate(20, 42):
        c = {i["code"]: line_amount(i) for i in claim["contractor_estimate"]}
        a = {i["code"]: line_amount(i) for i in claim["adjuster_estimate"]}
        expected = {d["code"]: d["difference"] for d in claim["ground_truth"]["discrepancies"]}
        for code in set(c) | set(a):
            diff = round(c.get(code, 0) - a.get(code, 0), 2)
            if abs(diff) >= 0.005:
                assert abs(expected[code] - diff) <= 0.0051, code
            else:
                assert code not in expected
        total = round(sum(expected.values()), 2)
        assert abs(claim["ground_truth"]["total_difference"] - total) <= 0.0051
