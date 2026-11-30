import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_mock_run_end_to_end(tmp_path):
    claims = tmp_path / "claims.json"
    subprocess.run([sys.executable, str(ROOT / "src/generate_claims.py"), "--n", "5", "--out", str(claims)], check=True)
    out = tmp_path / "out"
    subprocess.run([sys.executable, str(ROOT / "src/run_eval.py"), "--mock", "--claims", str(claims),
                    "--out", str(out)], check=True)
    rows = list(csv.DictReader(open(out / "results.csv")))
    assert len(rows) == 10
    assert (out / "SUMMARY.md").exists()
