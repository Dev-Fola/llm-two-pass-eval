"""Checks that the dashboard's numbers match the published report."""
import csv
import sys
from pathlib import Path

import pytest

pd = pytest.importorskip("pandas")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "dashboard"))
sys.path.insert(0, str(ROOT / "src"))

import data  # noqa: E402
from report import summarize as report_summarize  # noqa: E402


@pytest.fixture(scope="module")
def df():
    return data.load_results()


def test_summary_matches_report(df):
    ours = data.summarize(df).set_index("mode")
    theirs = report_summarize(list(csv.DictReader(open(data.RESULTS_CSV))))
    for mode in data.MODES:
        assert ours.loc[mode, "Discrepancies found"] == pytest.approx(theirs[mode]["recall"])
        assert ours.loc[mode, "Reported items that were real"] == pytest.approx(theirs[mode]["precision"])
        assert ours.loc[mode, "Line differences correct"] == pytest.approx(theirs[mode]["amount_rate"])
        assert ours.loc[mode, "Claim total correct"] == pytest.approx(theirs[mode]["total_rate"])
        assert ours.loc[mode, "Fully correct reports"] == pytest.approx(theirs[mode]["perfect_rate"])
        assert ours.loc[mode, "Tokens per claim"] == pytest.approx(theirs[mode]["tokens_per_claim"])


def test_per_claim_outcomes_add_up(df):
    claims = data.per_claim(df)
    assert len(claims) == df["claim_id"].nunique()
    counts = claims["outcome"].value_counts()
    fixed, broken = counts.get("Fixed by the audit", 0), counts.get("Broken by the audit", 0)
    net = df[df["mode"] == "two_pass"]["perfect"].sum() - df[df["mode"] == "single_pass"]["perfect"].sum()
    assert fixed - broken == net


def test_code_total_variant_matches_published_variants(df):
    variant = data.code_total_variant(df)
    if variant is None:
        pytest.skip("raw responses not available")
    text = (ROOT / "results" / "VARIANTS.md").read_text()
    for mode, label in (("single_pass", "Single pass, total computed in code"),
                        ("two_pass", "Two pass, total computed in code")):
        n = int(variant[variant["mode"] == mode]["perfect_code_total"].sum())
        assert f"| {label} | {n}/" in text


def test_filtering_to_one_claim(df):
    one = df[df["claim_id"] == df["claim_id"].iloc[0]]
    s = data.summarize(one)
    assert list(s["Claims"]) == [1, 1]


def test_app_runs_without_errors():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    assert at.title[0].value.startswith("Does a second AI pass")
    assert len(at.metric) >= 4


def test_app_filter_by_outcome():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=60).run()
    at.sidebar.multiselect[0].set_value(["Fixed by the audit"]).run()
    assert not at.exception, at.exception
    assert at.metric[1].value == "100%"   # every claim the audit fixed is correct after two passes
    assert at.metric[0].value == "0%"


def test_app_switches_between_models():
    pytest.importorskip("streamlit")
    import shutil
    from streamlit.testing.v1 import AppTest

    fake = ROOT / "results" / "ollama-test-model"
    fake.mkdir()
    try:
        rows = list(csv.DictReader(open(data.RESULTS_CSV)))
        with open(fake / "results.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=rows[0].keys())
            w.writeheader()
            w.writerows(dict(r, model="test:model") for r in rows)
        at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=60).run()
        box = at.sidebar.selectbox[0]
        assert len(box.options) == len(data.list_runs())
        assert "test:model (local, Ollama)" in box.options
        box.set_value("test:model (local, Ollama)").run()
        assert not at.exception, at.exception
        assert "test:model" in at.caption[0].value
    finally:
        shutil.rmtree(fake)
