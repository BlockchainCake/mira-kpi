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
REPORTED_DIR = ROOT / "reported"
CONFIG_PATH = ROOT / "config.yaml"
METHOD_PATH = ROOT / "METHOD.md"

# Reference palette (dataviz skill): first three categorical slots, plus gray for references.
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
GRAY, TEXT_SECONDARY = "#8c8c8c", "#666666"

PAGES = ["This month", "Where Mira needs a human", "Data checks", "How it's calculated"]


# ---------------------------------------------------------------------------
# Loading (cached) and formatting
# ---------------------------------------------------------------------------

UPLOAD_SLOTS = [
    ("timesheets_cloud.csv", "Klokan Cloud export (full, required)"),
    ("documents.csv", "ERP document register (full, required)"),
    ("payroll_paid_hours.csv", "Payroll paid hours (required)"),
    ("accountants.csv", "Staff list accountants.csv (optional: new hires, leavers)"),
    ("task_codes.csv", "Task codes (optional: new codes)"),
]


def fingerprint(folder):
    """Cache key: the SHA-256 of every input file, so new files mean new results."""
    return tuple(sorted(kpi.file_fingerprints(folder).items()))


@st.cache_data(show_spinner="Checking the input files…")
def check_data_folder(key):
    """Validate data/ (key = its fingerprints). Returns (errors, loaded month)."""
    check = kpi.validate_inputs(DATA_DIR, kpi.load_config(CONFIG_PATH))
    return check["errors"], check["month"]


def active_source():
    """Which input folder the pages use.

    data/ when it validates; otherwise the archived inputs of the last published month,
    clearly labelled. Never the bundled files as a silent fallback.
    """
    errors, month = check_data_folder(fingerprint(DATA_DIR))
    if not errors:
        return {"folder": DATA_DIR, "errors": [], "fallback_month": None, "loaded_month": month}
    fallback_month, inputs = kpi.last_published_inputs(REPORTED_DIR)
    return {"folder": inputs, "errors": errors, "fallback_month": fallback_month, "loaded_month": fallback_month}


@st.cache_resource(show_spinner="Loading the input files…")
def load_data(folder, key):
    """Load and normalise one input folder (key = its fingerprints)."""
    return kpi.load_all(folder, kpi.load_config(CONFIG_PATH))


@st.cache_data(show_spinner="Computing the KPI from the raw files…")
def load_results(folder, key, month):
    """All results for one month from one input folder."""
    return kpi.compute_all(load_data(folder, key), kpi.load_config(CONFIG_PATH), month)


@st.cache_data(show_spinner="Comparing with published months…")
def load_restatements(folder, key, published):
    """Figures of published months that the current files would change."""
    return kpi.restatements(load_data(folder, key), kpi.load_config(CONFIG_PATH), REPORTED_DIR)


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
    """Minutes per document by month on the agreed measure, with the summer baseline average."""
    months = [kpi.month_label(m) for m in trend["month"]]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=months, y=trend["agreed_min_per_doc"], mode="lines+markers", name="Agreed measure",
        line=dict(color=BLUE, width=2), marker=dict(size=9),
        customdata=trend["source"],
        hovertemplate="%{x}<br>%{y:.2f} min per document<br>Time source: %{customdata}<extra>Agreed measure</extra>",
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
               "rounded up to 15 minutes so both periods use the same stopwatch. Raw Cloud minutes "
               "are compared only with other Cloud months, in the month-over-month view below.")
    st.info(results["operations_sentence"])


def show_offices(results):
    """Office table: Ljubljana, Zagreb, Belgrade and group."""
    st.subheader("By office")
    offices = results["offices"]
    table = pd.DataFrame({
        "Office": [office_name(code) for code in offices.index],
        "Accountants in cohort": offices["cohort_size"].astype(int),
        "Reduction vs summer": [pct(v) for v in offices["reduction"]],
        "Min per document, summer": [f"{v:.2f}" for v in offices["baseline_min_per_doc"]],
        "Min per document, this month": [f"{v:.2f}" for v in offices["month_min_per_doc"]],
        "Documents this month": [f"{int(n):,}" for n in offices["month_docs"]],
    })
    st.dataframe(table, hide_index=True, width="stretch")
    for note in results["office_notes"]:
        st.markdown(f"**{note}**")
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


def page_this_month(results):
    """Page 1: the front page for the COO."""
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
# Page 4: How it's calculated
# ---------------------------------------------------------------------------

def signed_pp(value):
    """-0.1542 -> '-15.4 pts'; NaN (first step) -> ''."""
    if pd.isna(value):
        return ""
    return f"{value * 100:+.1f} pts"


def bridge_table(bridge):
    """A bridge as a readable step table: what changed and why, next to its numbers."""
    return pd.DataFrame({
        "Step": bridge["step"],
        "What changed and why": bridge["why"],
        "Summer min per doc": [f"{v:.2f}" for v in bridge["baseline_min_per_doc"]],
        "September min per doc": [f"{v:.2f}" for v in bridge["month_min_per_doc"]],
        "Reduction": [pct(v) for v in bridge["reduction"]],
        "Change vs previous step": [signed_pp(v) for v in bridge["change_vs_previous"]],
    })


def show_bridge(title, intro, bridge):
    """One bridge with a heading, a short intro and the step table."""
    st.subheader(title)
    st.markdown(intro)
    st.table(bridge_table(bridge).set_index("Step"))   # st.table wraps long text; nothing is cut off


def show_scenario_grid(results):
    """The 3 x 3 scenario grid behind the headline range."""
    st.subheader("The range: nine scenarios")
    grid = results["scenario_grid"]
    labels = {"all": "All queue (219) entries", "noted": "219 entries with a note",
              "mira": "219 entries whose note names Mira"}
    table = pd.DataFrame({"Queue time counted": [labels.get(i, i) for i in grid.index]})
    for column in grid.columns:
        table[column] = [pct(v, 2) for v in grid[column]]
    st.dataframe(table, hide_index=True, width="stretch")
    h, gap = results["headline"], results["pilot_mean_gap"]
    st.caption(f"Range {pct(h['range_low'])} to {pct(h['range_high'])}: how much the result depends on "
               f"reasonable method choices. It is a sensitivity range, not a confidence interval. "
               f"The headline is the first row, last column (all 219 entries, Cloud rounded up). The pilot mean gap in the first "
               f"column is {gap['minutes']:.2f} minutes per entry, from {gap['pairs']} matched Zagreb "
               f"pilot entries.")


def show_cross_checks(results):
    """The six cross-checks with the reason each is not in the headline range."""
    st.subheader("Cross-checks")
    checks = results["cross_checks"]
    table = pd.DataFrame({
        "Cross-check": checks["cross_check"],
        "What it does": checks["what_it_does"],
        "Reduction": [pct(v, 2) for v in checks["reduction"]],
        "Why it is not in the headline range": checks["why_not_in_range"],
    })
    st.table(table.set_index("Cross-check"))
    st.caption("Shown for transparency. Cross-checks are not part of the headline range; "
               "exact definitions are in METHOD.md, section 7.")


def show_settings():
    """Every rule from config.yaml with its meaning."""
    st.subheader("Current settings (config.yaml)")
    table = kpi.config_table(kpi.load_config(CONFIG_PATH))
    st.dataframe(table.rename(columns={"setting": "Setting", "value": "Value", "meaning": "Meaning"}),
                 hide_index=True, width="stretch")


def show_method_and_downloads(results, folder):
    """METHOD.md (readable and downloadable) and all results as JSON and CSV."""
    st.subheader("Method and downloads")
    method = METHOD_PATH.read_text(encoding="utf-8")
    with st.expander("Read the measurement method (METHOD.md)"):
        st.markdown(method)
    files = kpi.export_files(results, kpi.file_fingerprints(folder))
    left, middle, right = st.columns(3)
    left.download_button("Download METHOD.md", method, file_name="METHOD.md", mime="text/markdown")
    middle.download_button("Download results (JSON)", files["results.json"],
                           file_name=f"mira_kpi_{results['month']}.json", mime="application/json")
    right.download_button("Download all tables (CSV, zip)", kpi.csv_zip(files),
                          file_name=f"mira_kpi_{results['month']}_tables.zip", mime="application/zip")


def page_how_calculated(results, folder):
    """Page 4: both September bridges, the range, cross-checks, settings, method, downloads."""
    st.header(f"How it's calculated: {kpi.month_label(results['month'])}")
    st.markdown("The agreed measure is **recorded minutes on document codes 210 to 219 per posted "
                "document**, for the accountants employed throughout, with each new-app (Cloud) entry "
                "rounded up to 15 minutes so it is measured like the old app (v3). The two tables below "
                "start from the two numbers already in circulation and change **one thing per row**, "
                "so every step can be checked.")
    show_bridge("From the board slide's 31.4% (Tilen's method)",
                "Read top to bottom. T2 is the agreed measure; T3 is a definition choice shown for "
                "comparison, not a correction.",
                results["tilen_bridge"])
    show_bridge("From Ivo's payroll number (-12.0%)",
                "Read top to bottom. I0 to I3 use paid hours; I4 and I5 use recorded time on the same "
                "15-minute stopwatch. "
                "I5 lands on the same value as T2.",
                results["ivo_bridge"])
    st.divider()
    show_scenario_grid(results)
    st.divider()
    show_cross_checks(results)
    st.divider()
    show_settings()
    st.divider()
    show_method_and_downloads(results, folder)


# ---------------------------------------------------------------------------
# Monthly update, data status and restatements
# ---------------------------------------------------------------------------

def upload_panel():
    """Sidebar: upload the latest exports, validate them, publish the month (kpi.process_upload)."""
    with st.sidebar.expander("Update monthly data"):
        st.caption("Upload the latest full exports. The v3 file is fixed history and is kept as it is; "
                   "optional files not uploaded are kept from the last update.")
        files = {name: st.file_uploader(label, type="csv", key=f"upload_{name}") for name, label in UPLOAD_SLOTS}
        if st.button("Validate and publish", type="primary"):
            uploads = {name: f.getvalue() for name, f in files.items() if f is not None}
            with st.spinner("Validating and publishing…"):
                outcome = kpi.process_upload(uploads, DATA_DIR, REPORTED_DIR,
                                             kpi.load_config(CONFIG_PATH), CONFIG_PATH)
            st.session_state["upload_outcome"] = outcome
            if outcome["published"]:
                st.cache_data.clear()
                st.cache_resource.clear()
            st.rerun()


def show_upload_outcome():
    """Result of the last upload: what was loaded and published, or why nothing was."""
    outcome = st.session_state.get("upload_outcome")
    if not outcome:
        return
    if outcome["published"]:
        st.success(f"**{kpi.month_label(outcome['month'])} loaded and published** to "
                   f"reported/{outcome['month']}/. All pages now use the new files.")
        for warning in outcome["warnings"]:
            st.warning(f"**{warning['check']}:** {warning['message']}")
    else:
        lines = "\n".join(f"- {e}" for e in outcome["errors"])
        st.error(f"**Upload rejected. Nothing was published** and the data in use is unchanged.\n{lines}")


def show_source_status(source):
    """Error banner when data/ has errors and the last published month is shown instead."""
    if not source["errors"]:
        return
    lines = "\n".join(f"- {e}" for e in source["errors"])
    if source["fallback_month"] is None:
        st.error(f"**The input files have errors and no month has been published yet.**\n{lines}")
        st.stop()
    st.error(f"**The current input files have errors.**\n{lines}\n\n"
             f"Showing the last published month, **{kpi.month_label(source['fallback_month'])}**, "
             f"from its archived files in reported/{source['fallback_month']}/.")


def show_restatements(changes):
    """Warning when the current files change a month that was already published."""
    if not changes:
        return
    months = sorted({c["month"] for c in changes})
    table = pd.DataFrame({
        "Month": [kpi.month_label(c["month"]) for c in changes],
        "Figure": [c["figure"] for c in changes],
        "Published": [f"{c['published']:.4f}" for c in changes],
        "Recomputed now": [f"{c['recomputed']:.4f}" for c in changes],
    })
    st.warning(f"**Restatement:** the current files change {', '.join(kpi.month_label(m) for m in months)}, "
               f"which was already published. The published figures stay locked in reported/; "
               f"the pages show the recomputed values. Reductions are shown as fractions (0.1179 = 11.79%).")
    st.dataframe(table, hide_index=True, width="stretch")


def month_option_label(month, published):
    """'October 2026 (published)' or 'October 2026 (not yet published)'."""
    status = "published" if month in published else "not yet published"
    return f"{kpi.month_label(month)} ({status})"


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def main():
    st.set_page_config(page_title="Mira KPI · Bilanca Plus", layout="wide")
    st.sidebar.title("Mira KPI")
    page = st.sidebar.radio("Page", PAGES)

    source = active_source()
    key = fingerprint(source["folder"])
    published = tuple(kpi.published_months(REPORTED_DIR))
    months = kpi.available_months(load_data(source["folder"], key), kpi.load_config(CONFIG_PATH))
    month = st.sidebar.selectbox("Month", list(reversed(months)),
                                 format_func=lambda m: month_option_label(m, published))
    upload_panel()
    where = "data/" if source["fallback_month"] is None else f"reported/{source['fallback_month']}/inputs/"
    st.sidebar.caption(f"Engine version {kpi.ENGINE_VERSION}. Input files: {where} "
                       f"(loaded up to {kpi.month_label(source['loaded_month'])}).")

    show_upload_outcome()
    show_source_status(source)
    show_restatements(load_restatements(source["folder"], key, published))
    results = load_results(source["folder"], key, month)
    if page == "This month":
        page_this_month(results)
    elif page == "How it's calculated":
        page_how_calculated(results, source["folder"])
    else:
        st.header(page)
        st.info("This page is coming in a later build stage.")


main()
