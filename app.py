"""Mira KPI app for Bilanca Plus (Streamlit).

Every number on these pages comes from kpi.py. This file only lays out and formats
results; it does no calculations.

Run:  streamlit run app.py
"""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import kpi

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
CONFIG_PATH = ROOT / "config.yaml"

# Reference palette (dataviz skill): first three categorical slots, plus gray for references.
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
GRAY, TEXT_SECONDARY = "#8c8c8c", "#666666"

PAGES = ["This month", "Where Mira needs a human", "Data checks", "How it's calculated"]


# ---------------------------------------------------------------------------
# Loading (cached) and formatting
# ---------------------------------------------------------------------------

@st.cache_data(show_spinner="Computing the KPI from the raw files…")
def load_results(month):
    """Run the engine for one month on data/ and config.yaml."""
    cfg = kpi.load_config(CONFIG_PATH)
    data = kpi.load_all(DATA_DIR, cfg)
    return kpi.compute_all(data, cfg, month)


@st.cache_data
def load_month_options():
    """Months the user can pick (from kpi.available_months)."""
    cfg = kpi.load_config(CONFIG_PATH)
    return kpi.available_months(kpi.load_all(DATA_DIR, cfg), cfg)


def pct(value, decimals=1):
    """0.1179 -> '11.8%'."""
    return f"{value * 100:.{decimals}f}%"


def signed_pct(value):
    """0.2297 -> '+23.0%'."""
    return f"{value * 100:+.1f}%"


def office_name(code):
    """'LJ' -> 'Ljubljana'; 'Group' stays 'Group'."""
    return kpi.load_config(CONFIG_PATH)["offices"].get(code, code)


# ---------------------------------------------------------------------------
# Page 1 sections
# ---------------------------------------------------------------------------

def show_banner(checks):
    """Banner if any data check is not ok."""
    problems = [c for c in checks if c["status"] != "ok"]
    if not problems:
        return
    lines = "\n".join(f"- **{c['check']}:** {c['message']}" for c in problems)
    text = f"**{len(problems)} data checks need attention** (details on the Data checks page):\n{lines}"
    if any(c["status"] == "error" for c in problems):
        st.error(text)
    else:
        st.warning(text)


def target_chart(headline):
    """Horizontal bar: the reduction, its scenario range, and the target line."""
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=[headline["reduction"] * 100], y=["Agreed measure"], orientation="h",
        marker_color=BLUE, width=0.45, name="Reduction",
        hovertemplate="Reduction: %{x:.1f}%<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=[headline["range_low"] * 100, headline["range_high"] * 100], y=["Agreed measure"] * 2,
        mode="lines+markers", line=dict(color="#191919", width=2), marker=dict(size=8, symbol="line-ns-open"),
        name="Range (9 scenarios)", hovertemplate="Scenario range: %{x:.1f}%<extra></extra>",
    ))
    target = headline["target"] * 100
    fig.add_vline(x=target, line=dict(color=GRAY, dash="dash", width=2))
    fig.add_annotation(x=target, y=1.0, yref="paper", text=f"{target:.0f}% {headline['target_label']}",
                       showarrow=False, xanchor="left", yanchor="bottom", font=dict(color=TEXT_SECONDARY, size=12))
    fig.update_layout(
        height=150, margin=dict(l=10, r=10, t=30, b=10), showlegend=False,
        xaxis=dict(range=[0, max(target, headline["range_high"] * 100) + 8], ticksuffix="%",
                   gridcolor="#eeeeee"),
        yaxis=dict(showticklabels=False), plot_bgcolor="white",
    )
    return fig


def show_headline(results):
    """Headline number, range, target reference and one plain sentence."""
    h = results["headline"]
    st.subheader(f"{kpi.month_label(results['month'])}: is Mira saving time?")
    left, right = st.columns([1, 2])
    with left:
        st.metric(f"Reduction in recorded minutes per document vs summer ({h['cohort_size']} accountants)",
                  pct(h["reduction"]))
        st.caption(f"Range {pct(h['range_low'])} to {pct(h['range_high'])} across "
                   f"{h['scenarios']} scenarios (a sensitivity range, not a confidence interval).")
        st.caption(f"Summer baseline {h['baseline_min_per_doc']:.2f} min per document → "
                   f"{h['month_min_per_doc']:.2f} this month.")
    with right:
        st.markdown(f"### {h['sentence']}")
        st.plotly_chart(target_chart(h), width="stretch", config={"displayModeBar": False})
    if not h["is_contract_month"]:
        st.caption("The summer comparison is exposed to seasonality: the baseline is June to August, "
                   "and later months differ in volume and document mix.")


def trend_chart(trend):
    """Minutes per document by month: agreed measure, same-stopwatch Cloud series, baseline average."""
    months = [kpi.month_label(m) for m in trend["month"]]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=months, y=trend["agreed_min_per_doc"], mode="lines+markers", name="Agreed measure",
        line=dict(color=BLUE, width=2), marker=dict(size=9),
        customdata=trend["source"],
        hovertemplate="%{x}<br>%{y:.2f} min per document<br>Time source: %{customdata}<extra>Agreed measure</extra>",
    ))
    fig.add_trace(go.Scatter(
        x=months, y=trend["cloud_raw_min_per_doc"], mode="lines+markers",
        name="Same stopwatch (Cloud only, raw minutes)", line=dict(color=ORANGE, width=2),
        marker=dict(size=9, symbol="diamond"),
        hovertemplate="%{x}<br>%{y:.2f} min per document<extra>Cloud only, raw</extra>",
    ))
    fig.add_trace(go.Scatter(
        x=months, y=trend["baseline_min_per_doc"], mode="lines", name="Summer baseline (Jun–Aug average)",
        line=dict(color=GRAY, width=2, dash="dash"),
        hovertemplate="Summer baseline: %{y:.2f} min per document<extra></extra>",
    ))
    fig.update_layout(
        height=340, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white", hovermode="x unified",
        yaxis=dict(title="Minutes per document", rangemode="tozero", gridcolor="#eeeeee"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
    )
    return fig


def show_trend(results):
    """Trend chart plus the operations-view status line."""
    st.subheader("Minutes per document by month")
    st.plotly_chart(trend_chart(results["trend"]), width="stretch")
    st.caption("June to August come from the old time app (v3); from September Cloud entries are "
               "rounded up to 15 minutes so both periods use the same stopwatch. The orange series is "
               "Cloud only, with no rounding, for month-over-month comparison.")
    ops = results["operations"]
    if ops["available"]:
        st.info(f"Month over month ({kpi.month_label(ops['later'])} vs {kpi.month_label(ops['earlier'])}, "
                f"Cloud only, {ops['cohort_size']} accountants employed in both months): "
                f"{ops['earlier_min_per_doc']:.2f} → {ops['later_min_per_doc']:.2f} min per document "
                f"({pct(ops['reduction'])} lower).")
    else:
        st.info(f"Month-over-month operations view: {ops['message']}.")


def show_offices(results):
    """Office table: Ljubljana, Zagreb, Belgrade and group."""
    st.subheader("By office")
    offices = results["offices"]
    table = pd.DataFrame({
        "Office": [office_name(code) for code in offices.index],
        "Accountants in cohort": offices["cohort_size"].astype(int),
        "Reduction vs summer": [pct(v) for v in offices["reduction"]],
        "Min per document, summer": offices["baseline_min_per_doc"].round(2),
        "Min per document, this month": offices["month_min_per_doc"].round(2),
        "Documents this month": offices["month_docs"].astype(int),
    })
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption("Group = pooled totals of all offices (not an average of office percentages). "
               "Documents follow the office of their owner.")


def workload_chart(panel):
    """Grouped bars: change vs summer average per office, one colour per measure (population in the name)."""
    offices = [office_name(code) for code in panel.index]
    change_columns = [c for c in panel.columns if c.endswith(": change vs summer avg")]
    fig = go.Figure()
    for column, colour in zip(change_columns, [BLUE, AQUA, ORANGE]):
        name = column.replace(": change vs summer avg", "")
        fig.add_trace(go.Bar(
            x=offices, y=panel[column] * 100, name=name, marker_color=colour,
            hovertemplate="%{x}<br>" + name + ": %{y:+.1f}% vs summer average<extra></extra>",
        ))
    fig.add_hline(y=0, line=dict(color="#191919", width=1))
    fig.update_layout(
        barmode="group", bargap=0.25, bargroupgap=0.08, height=320, plot_bgcolor="white",
        margin=dict(l=10, r=10, t=10, b=10),
        yaxis=dict(title="Change vs summer average", ticksuffix="%", gridcolor="#eeeeee"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
    )
    return fig


def show_workload(results):
    """Workload panel. Every number carries its population; the two are never combined."""
    st.subheader("Workload: documents, document hours and overtime")
    panel = results["workload_panel"]
    st.markdown(results["workload_sentence"])
    st.plotly_chart(workload_chart(panel), width="stretch")

    table = pd.DataFrame({"Office": [office_name(code) for code in panel.index]})
    for column in panel.columns:
        if column.endswith(": change vs summer avg"):
            table[column] = [signed_pct(v) for v in panel[column]]
        else:
            table[column] = [f"{v:,.1f}" if "hours" in column.lower() else f"{v:,.0f}" for v in panel[column]]
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption(results["workload_population_note"])


def show_payroll(results):
    """Ivo's lens: his original payroll number and the corrected payroll per document."""
    st.subheader("Payroll view (Ivo's lens)")
    view = results["payroll_view"]
    who = kpi.cohort_label(results["headline"]["cohort_size"])
    left, right = st.columns(2)
    for column, key, title in [(left, "original", f"Ivo's original number ({kpi.ALL_STAFF})"),
                               (right, "corrected", f"Corrected payroll per document ({who})")]:
        step = view[key]
        with column:
            st.metric(title, pct(step["reduction"]))
            st.caption(f"Paid minutes per document: {step['baseline_min_per_doc']:.1f} in summer → "
                       f"{step['month_min_per_doc']:.1f} this month.")
    st.markdown(view["why_different"])
    st.caption("Paid hours include all work, not only documents, so this view is a cross-check, "
               "not the agreed measure.")


def page_this_month(month):
    """Page 1: the front page for the COO."""
    results = load_results(month)
    show_banner(results["data_checks"])
    show_headline(results)
    st.divider()
    show_trend(results)
    st.divider()
    show_offices(results)
    st.divider()
    show_workload(results)
    st.divider()
    show_payroll(results)


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def main():
    st.set_page_config(page_title="Mira KPI · Bilanca Plus", layout="wide")
    st.sidebar.title("Mira KPI")
    page = st.sidebar.radio("Page", PAGES)
    month = st.sidebar.selectbox("Month", load_month_options(), format_func=kpi.month_label)
    st.sidebar.caption(f"Engine version {kpi.ENGINE_VERSION}. Data: bundled files in data/.")

    if page == "This month":
        page_this_month(month)
    else:
        st.header(page)
        st.info("This page is coming in a later build stage.")


main()
