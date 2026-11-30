"""Streamlit dashboard for the single-pass vs two-pass evaluation.

Run locally:  streamlit run dashboard/app.py
"""
from __future__ import annotations

from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from data import (MODES, OUTCOMES, code_total_variant, list_runs, load_results, per_claim,
                  raw_report, summarize)

st.set_page_config(page_title="Two-pass LLM eval", layout="wide")

RATE_COLS = ["Discrepancies found", "Reported items that were real", "Line differences correct",
             "Claim total correct", "Fully correct reports"]
COLORS = alt.Scale(domain=list(MODES.values()), range=["#9aa5b1", "#2f6fdb"])


@st.cache_data
def load(run_dir: str):
    run = Path(run_dir)
    df = load_results(run / "results.csv")
    variant = code_total_variant(df, run)
    if variant is not None:
        df = df.merge(variant, on=["claim_id", "mode"], how="left")
    return df


runs = list_runs()
with st.sidebar:
    st.header("Model")
    run_label = st.selectbox("Results to show", list(runs), label_visibility="collapsed")
    if len(runs) == 1:
        st.caption("A local model run through Ollama will appear here once it's been run. "
                   "The comparison across models is in results/SUMMARY.md.")
run_dir = runs[run_label]
df = load(str(run_dir))
model = df["model"].iloc[0]
claims_all = per_claim(df)

st.title("Does a second AI pass catch the first one's mistakes?")
st.caption(f"Model `{model}` ({run_label.split('(')[-1].rstrip(')')}) · {df['claim_id'].nunique()} synthetic insurance claims with planted "
           "discrepancies · the two-pass condition audits the same draft, so differences come "
           "from the audit step alone. All data is fictional.")

# ---- Filters ---------------------------------------------------------------
with st.sidebar:
    st.header("Filters")
    outcome_pick = st.multiselect("What the audit did", list(OUTCOMES.values()),
                                  default=list(OUTCOMES.values()))
    pool = claims_all[claims_all["outcome"].isin(outcome_pick)]["claim_id"].tolist()
    claim_pick = st.multiselect("Claims", pool, default=pool,
                                help="Clear this box and pick claims to compare just those.")
    st.caption("Every chart and table below uses only the selected claims.")

if not claim_pick:
    st.info("No claims selected. Pick at least one claim in the sidebar.")
    st.stop()

sel = df[df["claim_id"].isin(claim_pick)]
summary = summarize(sel)
sp, tp = (summary.set_index("mode").loc[m] for m in MODES)

# ---- Headline --------------------------------------------------------------
c1, c2, c3, c4 = st.columns(4)
c1.metric("Fully correct, single pass", f"{sp['Fully correct reports']:.0%}")
c2.metric("Fully correct, two pass", f"{tp['Fully correct reports']:.0%}",
          f"{(tp['Fully correct reports'] - sp['Fully correct reports']) * 100:+.0f} pts")
c3.metric("Tokens per claim", f"{tp['Tokens per claim']:,.0f}",
          f"{tp['Tokens per claim'] / sp['Tokens per claim']:.1f}x single pass", delta_color="off")
c4.metric("Model time per claim", f"{tp['Model time per claim (s)']:.1f} s",
          f"{tp['Model time per claim (s)'] / sp['Model time per claim (s)']:.1f}x single pass",
          delta_color="off")

# ---- Comparison chart ------------------------------------------------------
st.subheader("Single pass vs two pass")
long = summary.melt(id_vars="Condition", value_vars=RATE_COLS, var_name="Metric", value_name="Rate")
chart = (alt.Chart(long).mark_bar().encode(
    y=alt.Y("Metric:N", sort=RATE_COLS, title=None, axis=alt.Axis(labelLimit=260)),
    yOffset=alt.YOffset("Condition:N", sort=list(MODES.values())),
    x=alt.X("Rate:Q", axis=alt.Axis(format="%"), scale=alt.Scale(domain=[0, 1]), title=None),
    color=alt.Color("Condition:N", scale=COLORS, legend=alt.Legend(orient="top", title=None)),
    tooltip=["Condition", "Metric", alt.Tooltip("Rate:Q", format=".1%")],
).properties(height=320))
st.altair_chart(chart, use_container_width=True)

table = summary.drop(columns="mode").set_index("Condition").T
fmt = {c: "{:.0%}" for c in RATE_COLS}
fmt.update({"Tokens per claim": "{:,.0f}", "Model time per claim (s)": "{:.1f}",
            "Claims": "{:.0f}", "Invented line items": "{:.0f}"})
st.dataframe(pd.DataFrame({c: [fmt[m].format(v) for m, v in table[c].items()] for c in table.columns},
                          index=table.index), use_container_width=True)

if "perfect_code_total" in sel.columns and sel["perfect_code_total"].notna().all():
    st.subheader("Variant: total added up in code")
    st.caption("Same cached responses, re-scored with the claim total computed in Python from the "
               "model's own line items. No extra API calls.")
    v = sel.groupby("mode")[["perfect", "perfect_code_total"]].mean()
    vc = st.columns(4)
    vc[0].metric("Single pass", f"{v.loc['single_pass', 'perfect']:.0%}")
    vc[1].metric("Single pass + code total", f"{v.loc['single_pass', 'perfect_code_total']:.0%}")
    vc[2].metric("Two pass", f"{v.loc['two_pass', 'perfect']:.0%}")
    vc[3].metric("Two pass + code total", f"{v.loc['two_pass', 'perfect_code_total']:.0%}")

# ---- Per claim -------------------------------------------------------------
st.subheader("Claim by claim")
claims = claims_all[claims_all["claim_id"].isin(claim_pick)]
counts = claims["outcome"].value_counts()
st.caption(" · ".join(f"**{o}:** {counts.get(o, 0)}" for o in OUTCOMES.values()))

show = pd.DataFrame({
    "Claim": claims["claim_id"],
    "What the audit did": claims["outcome"],
    "Planted discrepancies": claims["expected"].astype(int),
    "Fully correct, single": claims["perfect_single_pass"].astype(bool),
    "Fully correct, two pass": claims["perfect_two_pass"].astype(bool),
    "Found, single": claims["recall_single_pass"].astype(float),
    "Found, two pass": claims["recall_two_pass"].astype(float),
    "Total right, single": claims["total_correct_single_pass"].astype(bool),
    "Total right, two pass": claims["total_correct_two_pass"].astype(bool),
    "Tokens, two pass": claims["tokens_two_pass"].astype(int),
})
st.dataframe(show, hide_index=True, use_container_width=True, column_config={
    "Found, single": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
    "Found, two pass": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
})

# ---- One claim in detail ---------------------------------------------------
st.subheader("Look at one claim")
pick = st.selectbox("Claim", claim_pick)
one = sel[sel["claim_id"] == pick].set_index("mode")
cols = st.columns(2)
for col, (mode, label) in zip(cols, MODES.items()):
    r = one.loc[mode]
    with col:
        st.markdown(f"**{label}** · {'fully correct' if r['perfect'] else 'not fully correct'}")
        st.write(f"Found {r['found']} of {r['expected']} discrepancies, "
                 f"{r['amount_correct']} line differences correct, "
                 f"claim total {'correct' if r['total_correct'] else 'wrong'}, "
                 f"{r['hallucinated']} invented items, {r['tokens']:,} tokens.")
        text = raw_report(model, pick, mode, run_dir)
        if text:
            with st.expander("Model's raw report"):
                st.code(text, language="json")

st.divider()
st.caption("Directional results: 25 claims on one model. Source and method: "
           "[github.com/Dev-Fola/llm-two-pass-eval](https://github.com/Dev-Fola/llm-two-pass-eval)")
