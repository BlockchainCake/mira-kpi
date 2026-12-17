"""Checks against the agreed numbers in BUILD_PLAN.md section 7 (bundled data).

Percentages are compared in percentage points to two decimals (tolerance 0.01 pp),
counts exactly. Expected values must never be edited to make a test pass.

"Lock check", "Synthetic October" and the end-to-end "Clock change" are in
tests/test_monthly_update.py.
"""

import io
import json
from pathlib import Path

import pandas as pd
import pytest

import kpi

ROOT = Path(__file__).resolve().parent.parent
SEPT = "2026-09"
PP = 0.01          # tolerance in percentage points


def pct(x):
    """Fraction -> percentage points."""
    return x * 100


@pytest.fixture(scope="session")
def cfg():
    return kpi.load_config(ROOT / "config.yaml")


@pytest.fixture(scope="session")
def data(cfg):
    return kpi.load_all(ROOT / "data", cfg)


@pytest.fixture(scope="session")
def cohort_ids(data, cfg):
    return kpi.stable_cohort(data["staff"], cfg, SEPT)["accountant_id"]


@pytest.fixture(scope="session")
def mira_all(data, cfg):
    return kpi.mira_documents(data, cfg)


# --- Cohort -----------------------------------------------------------------

def test_cohort_size(data, cfg):
    cohort = kpi.stable_cohort(data["staff"], cfg, SEPT)
    assert len(cohort) == 38
    assert cohort["office"].value_counts().to_dict() == {"LJ": 15, "ZG": 12, "BG": 11}


# --- Tilen bridge ------------------------------------------------------------

def test_t0_baseline_and_september(data, cfg):
    group = kpi.kpi_by_office(data, cfg, SEPT, include_queue=False, stopwatch="raw").loc["Group"]
    assert group["baseline_minutes"] == pytest.approx(159_720)
    assert group["baseline_docs"] == 19_337
    assert group["baseline_min_per_doc"] == pytest.approx(8.2598, abs=1e-4)
    assert group["month_minutes"] == pytest.approx(44_919.33, abs=0.01)
    assert group["month_docs"] == 7_926
    assert group["month_min_per_doc"] == pytest.approx(5.6673, abs=1e-4)


def test_t0_reduction_by_office(data, cfg):
    table = kpi.kpi_by_office(data, cfg, SEPT, include_queue=False, stopwatch="raw")
    assert pct(table.loc["Group", "reduction"]) == pytest.approx(31.39, abs=PP)
    assert pct(table.loc["LJ", "reduction"]) == pytest.approx(28.51, abs=PP)
    assert pct(table.loc["ZG", "reduction"]) == pytest.approx(39.69, abs=PP)
    assert pct(table.loc["BG", "reduction"]) == pytest.approx(26.88, abs=PP)


def test_pilot_double_count_trap(data, cfg):
    """Stacking both files counts the Zagreb pilot twice (33.4%); the default must not."""
    stacked = pd.concat([data["v3"], data["cloud"]], ignore_index=True)
    trap = kpi.group_reduction(data, cfg, SEPT, timesheets=stacked, include_queue=False, stopwatch="raw")
    assert round(pct(trap), 1) == 33.4
    default = kpi.group_reduction(data, cfg, SEPT, include_queue=False, stopwatch="raw")
    assert pct(default) == pytest.approx(31.39, abs=PP)


def test_t1_with_219(data, cfg, cohort_ids):
    t1 = kpi.group_reduction(data, cfg, SEPT, include_queue=True, stopwatch="raw")
    assert pct(t1) == pytest.approx(27.21, abs=PP)
    queue = data["timesheets"]
    queue = queue[queue["person_id"].isin(cohort_ids) & (queue["task_code"] == 219)]
    assert len(queue) == 116
    assert queue["minutes_raw"].sum() == pytest.approx(2_736.55, abs=0.01)


def test_grid_only(data, cfg):
    grid_only = kpi.group_reduction(data, cfg, SEPT, include_queue=False, stopwatch="grid")
    assert pct(grid_only) == pytest.approx(17.22, abs=PP)


def test_t2_headline_by_office(data, cfg):
    """Default config = proposed measure (codes 210-219, grid, all posted documents)."""
    table = kpi.kpi_by_office(data, cfg, SEPT)
    assert pct(table.loc["Group", "reduction"]) == pytest.approx(11.79, abs=PP)
    assert pct(table.loc["LJ", "reduction"]) == pytest.approx(12.70, abs=PP)
    assert pct(table.loc["ZG", "reduction"]) == pytest.approx(21.80, abs=PP)
    assert pct(table.loc["BG", "reduction"]) == pytest.approx(0.99, abs=PP)


def test_t3_human_touch(data, cfg):
    table = kpi.kpi_by_office(data, cfg, SEPT, doc_scope="human_touch")
    assert pct(table.loc["Group", "reduction"]) == pytest.approx(2.41, abs=PP)
    assert table.loc["Group", "month_docs"] == 7_164


def test_tilen_bridge_steps(data, cfg):
    bridge = kpi.tilen_bridge(data, cfg, SEPT).set_index("step")["reduction"].map(pct)
    assert bridge.round(2).to_dict() == {"T0": 31.39, "T1": 27.21, "T2": 11.79, "T3": 2.41}


# --- Ivo bridge ----------------------------------------------------------------

def test_ivo_bridge(data, cfg):
    bridge = kpi.ivo_bridge(data, cfg, SEPT).set_index("step")
    i0 = bridge.loc["I0"]
    assert i0["baseline_min_per_doc"] == pytest.approx(158.285, abs=0.001)
    assert i0["month_min_per_doc"] == pytest.approx(177.285, abs=0.001)
    assert pct(i0["reduction"]) == pytest.approx(-12.00, abs=PP)
    assert pct(bridge.loc["I1", "reduction"]) == pytest.approx(-10.97, abs=PP)
    assert pct(bridge.loc["I2", "reduction"]) == pytest.approx(9.05, abs=PP)
    assert pct(bridge.loc["I3", "reduction"]) == pytest.approx(17.80, abs=PP)
    # I4: all recorded time, Cloud on the 15-min grid (one stopwatch, never raw vs rounded)
    i4 = bridge.loc["I4"]
    assert (i4["baseline_minutes"], i4["baseline_docs"]) == (371_895, 19_337)
    assert (i4["month_minutes"], i4["month_docs"]) == (142_935, 7_926)
    assert i4["baseline_min_per_doc"] == pytest.approx(19.2323, abs=1e-4)
    assert i4["month_min_per_doc"] == pytest.approx(18.0337, abs=1e-4)
    assert pct(i4["reduction"]) == pytest.approx(6.23, abs=PP)
    # I5: only codes 210-219 on the same grid, lands on T2
    assert pct(bridge.loc["I5", "reduction"]) == pytest.approx(11.79, abs=PP)


# --- Scenario grid ---------------------------------------------------------------

@pytest.mark.parametrize("queue_filter, expected", [
    ("all", [9.53, 11.43, 11.79]),
    ("noted", [10.42, 12.30, 12.73]),
    ("mira", [11.52, 13.37, 13.94]),
])
def test_scenario_grid(data, cfg, queue_filter, expected):
    grid = kpi.scenario_grid(data, cfg, SEPT)
    actual = [pct(v) for v in grid.loc[queue_filter]]
    assert actual == pytest.approx(expected, abs=PP)


# --- Zagreb pilot ------------------------------------------------------------------

def test_pilot_mean_gap(data, cfg, cohort_ids):
    gap, pairs = kpi.pilot_mean_gap(kpi.pilot_pairs(data, cfg), cfg, cohort_ids)
    assert pairs == 189
    assert gap == pytest.approx(8.2239, abs=1e-4)


def test_pilot_mean_gap_all_staff_differs(data, cfg):
    """Rule check from 5.4: over all staff the gap would be 8.2527."""
    gap, _ = kpi.pilot_mean_gap(kpi.pilot_pairs(data, cfg), cfg, data["staff"]["accountant_id"])
    assert gap == pytest.approx(8.2527, abs=1e-4)


def test_pilot_calibration(data, cfg):
    table = kpi.pilot_calibration(kpi.pilot_pairs(data, cfg), cfg).set_index("codes")
    all_codes, doc_codes = table.iloc[0], table.iloc[1]
    assert (all_codes["pairs"], all_codes["fit_grid_rule"]) == (373, 367)
    assert (doc_codes["pairs"], doc_codes["fit_grid_rule"]) == (203, 201)
    assert doc_codes["v3_minutes"] == pytest.approx(7_620)
    assert doc_codes["cloud_minutes"] == pytest.approx(5_944.70, abs=0.01)


# --- Quality segments ----------------------------------------------------------------

def segment_totals(segments, **filters):
    rows = segments
    for column, condition in filters.items():
        rows = rows[condition(rows[column])]
    return rows[["reviewed", "corrected", "not_reviewed"]].sum()


def test_serbian_scans_high_confidence_cohort(data, cfg, cohort_ids):
    segments = kpi.quality_segments(kpi.mira_documents(data, cfg, people=cohort_ids))
    high_scans = dict(format=lambda c: c == "pdf_scan", confidence_band=lambda c: c == ">= 0.90")
    serbian = segment_totals(segments, issuer_country=lambda c: c == "RS", **high_scans)
    others = segment_totals(segments, issuer_country=lambda c: c != "RS", **high_scans)
    assert (serbian["corrected"], serbian["reviewed"]) == (220, 318)
    assert (others["corrected"], others["reviewed"]) == (13, 216)


def test_einvoices_counts_only(mira_all):
    segments = kpi.quality_segments(mira_all)
    einv = dict(format=lambda c: c == "einvoice_xml")
    low = segment_totals(segments, confidence_band=lambda c: c != ">= 0.90", **einv)
    high = segment_totals(segments, confidence_band=lambda c: c == ">= 0.90", **einv)
    assert (low["corrected"], low["not_reviewed"]) == (72, 164)
    assert (high["corrected"], high["not_reviewed"]) == (9, 660)
    # e-invoices never get a correction rate
    assert segments.loc[segments["format"] == "einvoice_xml", "correction_rate"].isna().all()


def test_review_lists(mira_all, cfg, cohort_ids):
    scans = kpi.review_list_serbian_scans(mira_all, cfg)
    assert len(scans) == 106
    assert scans["owner_id"].isin(cohort_ids).sum() == 98
    assert len(kpi.review_list_low_confidence_einvoices(mira_all, cfg)) == 164
    assert set(kpi.REVIEWER_COLUMNS) <= set(scans.columns)


# --- Operations view -----------------------------------------------------------------

def test_operations_cohort_rule(data, cfg):
    """Check only, not displayed: September vs August, employed throughout both months."""
    people, docs = kpi.operations_cohort(data, cfg, "2026-08", SEPT)
    assert len(people) == 39
    assert len(docs) == 8_052
    assert "BG13" not in set(people)


def test_operations_view_waits_for_october(data, cfg):
    result = kpi.operations_comparison(data, cfg, SEPT)
    assert result == {"available": False, "message": "First comparison: October 2026"}


# --- Clock change ----------------------------------------------------------------------

def test_clock_change_uses_local_date(data):
    csv = (
        "entry_id,user_email,office,client_id,task_code,started_at,duration_sec,note\n"
        "t1,ana.novak@bilancaplus.hr,Zagreb,Z050,211,2026-10-24T23:50:00+02:00,600,\n"
        "t2,ana.novak@bilancaplus.hr,Zagreb,Z050,211,2026-10-26T23:50:00+01:00,600,\n"
        "t3,ana.novak@bilancaplus.hr,Zagreb,Z050,211,2026-10-31T00:10:00+01:00,600,\n"
    )
    cloud = kpi.load_cloud(io.StringIO(csv), data["staff"])
    assert cloud["date"].tolist() == ["2026-10-24", "2026-10-26", "2026-10-31"]
    assert cloud["month"].tolist() == ["2026-10"] * 3
    assert cloud["minutes_grid"].tolist() == [15, 15, 15]


def test_unknown_email_is_an_error(data):
    csv = ("entry_id,user_email,office,client_id,task_code,started_at,duration_sec,note\n"
           "t1,new.hire@bilancaplus.hr,Zagreb,Z050,211,2026-10-05T09:00:00+02:00,600,\n")
    with pytest.raises(kpi.DataError):
        kpi.load_cloud(io.StringIO(csv), data["staff"])


# --- Volume and overtime --------------------------------------------------------------

def test_volume(data, cfg):
    work = kpi.workload(data, cfg, SEPT)
    assert pct(kpi.change_vs_baseline(work, cfg, SEPT, "documents")) == pytest.approx(22.97, abs=PP)
    assert pct(kpi.change_vs_baseline(work, cfg, SEPT, "document_hours_grid")) == pytest.approx(8.47, abs=PP)


def test_belgrade_overtime(data, cfg):
    work = kpi.workload(data, cfg, SEPT)
    bg = work[work["office"] == "BG"].set_index("month")["overtime_h"]
    assert bg["2026-08"] == pytest.approx(82.5)
    assert bg[SEPT] == pytest.approx(152.0)
    assert round(pct(kpi.change_vs_previous(work, SEPT, "overtime_h", "BG")), 1) == 84.2
    assert round(pct(kpi.change_vs_baseline(work, cfg, SEPT, "overtime_h", "BG")), 1) == 54.1


# --- Facts stated in section 5.9 (data checks) -------------------------------------------

def test_coverage_flags(data, cfg):
    """5.9: flags 7 of 152 person-months (5 in August, 2 in September)."""
    table = kpi.coverage(data, cfg, SEPT)
    assert len(table) == 152
    flagged = table[table["flagged"]]
    assert flagged["month"].value_counts().to_dict() == {"2026-08": 5, SEPT: 2}


def test_carry_over_shares(data, cfg):
    """5.9: June 27%, July 25%, August 25%, September 22%."""
    shares = kpi.carry_over(data, cfg).set_index("month")["share"]
    assert [round(pct(shares[m])) for m in ["2026-06", "2026-07", "2026-08", SEPT]] == [27, 25, 25, 22]


# --- Reproducibility ---------------------------------------------------------------------

def test_cli_writes_results(tmp_path):
    kpi.main(["--data", str(ROOT / "data"), "--out", str(tmp_path), "--config", str(ROOT / "config.yaml")])
    results = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert pct(results["headline"]["reduction"]) == pytest.approx(11.79, abs=PP)
    assert len(results["input_fingerprints"]) == 6


# --- Page 1 helpers (stage 2) -------------------------------------------------------------

def test_available_months(data, cfg):
    assert kpi.available_months(data, cfg) == [SEPT]


def test_trend(data, cfg):
    table = kpi.trend(data, cfg, SEPT).set_index("month")
    assert list(table.index) == ["2026-06", "2026-07", "2026-08", SEPT]
    # September on the proposed measure equals T2's month value
    assert table.loc[SEPT, "proposed_min_per_doc"] == pytest.approx(57_750 / 7_926)
    # raw Cloud minutes never appear next to the v3 baseline
    assert not any("raw" in column for column in table.columns)
    assert table["source"].tolist() == ["v3", "v3", "v3", "Cloud, rounded up to 15 min"]
    assert table["baseline_min_per_doc"].iloc[0] == pytest.approx(8.2598, abs=1e-4)


def test_headline_sentence():
    assert kpi.headline_sentence(0.1179, 0.30) == (
        "Recorded time per document is about 12% lower than in summer. Below the 30% target.")
    assert kpi.headline_sentence(-0.05, 0.30).startswith("Recorded time per document is about 5% higher")
    assert kpi.headline_sentence(0.31, 0.30).endswith("At or above the 30% target.")
    # other months: no comparison with the September-only target
    assert kpi.headline_sentence(0.1172, 0.30, "2026-09") == (
        "Recorded time per document is about 12% lower than in summer. "
        "The 30% contract target applied to September 2026.")


def test_target_label(cfg):
    assert kpi.target_label(cfg, SEPT) == "September 2026 contract target (clause 7.3)"
    assert kpi.target_label(cfg, "2026-10") == "contract target, September 2026 only"


def test_workload_panel_labels_every_population(data, cfg):
    work = kpi.workload(data, cfg, SEPT)
    panel = kpi.workload_panel(work, cfg, SEPT, 38)
    assert list(panel.index) == ["LJ", "ZG", "BG", "Group"]
    for column in panel.columns:
        assert ("38 accountants" in column) or ("all staff" in column), column
    assert pct(panel.loc["Group", "Documents (38 accountants): change vs summer avg"]) == pytest.approx(22.97, abs=PP)
    assert panel.loc["BG", "Overtime hours (all staff)"] == pytest.approx(152.0)


def test_workload_sentence_names_both_populations(data, cfg):
    panel = kpi.workload_panel(kpi.workload(data, cfg, SEPT), cfg, SEPT, 38)
    sentence = kpi.workload_sentence(panel, 38)
    assert "38 accountants" in sentence and "all staff" in sentence


def test_payroll_view(data, cfg):
    view = kpi.payroll_view(kpi.ivo_bridge(data, cfg, SEPT))
    assert pct(view["original"]["reduction"]) == pytest.approx(-12.00, abs=PP)
    assert pct(view["corrected"]["reduction"]) == pytest.approx(17.80, abs=PP)


def test_data_checks_for_banner(data, cfg):
    checks = {c["check"]: c for c in kpi.data_checks(data, cfg, SEPT)}
    assert checks["Coverage"]["count"] == 7
    assert "(5 in August 2026, 2 in September 2026)" in checks["Coverage"]["message"]
    assert checks["Low-confidence auto-posting"]["count"] == 164
    assert all(c["status"] == "warning" for c in checks.values())


def test_office_notes(data, cfg):
    notes = kpi.office_notes(kpi.kpi_by_office(data, cfg, SEPT), cfg)
    assert notes == ["Belgrade shows almost no reduction. See 'Where Mira needs a human'."]


# --- Stage 4: cross-checks (agreed values, tolerance 0.1 pp) ----------------------------------

XC = 0.1   # tolerance for cross-checks, percentage points


def test_cross_check_pilot_ratio(data, cfg):
    result = kpi.cross_check_pilot_ratio(data, cfg, SEPT)
    assert result["pilot_cloud_minutes"] == pytest.approx(5_945, abs=1)
    assert result["pilot_v3_minutes"] == pytest.approx(7_755)
    assert result["ratio"] == pytest.approx(0.767, abs=0.001)
    assert result["baseline_min_per_doc"] == pytest.approx(6.33, abs=0.01)
    assert result["month_min_per_doc"] == pytest.approx(6.0126, abs=1e-4)
    assert pct(result["reduction"]) == pytest.approx(5.0, abs=XC)


def test_cross_check_summer_mix(data, cfg):
    result = kpi.cross_check_summer_mix(data, cfg, SEPT)
    summer, sept = result["split"]["baseline"]["minutes"], result["split"]["month"]["minutes"]
    assert (summer["invoice"], summer["bank"], summer["common"]) == (112_365, 22_140, 25_215)
    assert (sept["invoice"], sept["bank"], sept["common"]) == (33_750, 8_580, 15_420)
    assert result["month_min_per_doc"] == pytest.approx(7.4141, abs=1e-4)
    assert result["baseline_min_per_doc"] == pytest.approx(8.2598, abs=1e-4)
    assert pct(result["reduction"]) == pytest.approx(10.24, abs=XC)


def test_cross_check_short_baseline(data, cfg):
    assert pct(kpi.cross_check_short_baseline(data, cfg, SEPT)["reduction"]) == pytest.approx(9.56, abs=XC)


def test_cross_check_arrival_date(data, cfg):
    result = kpi.cross_check_arrival_date(data, cfg, SEPT)
    assert (result["baseline_docs"], result["month_docs"]) == (19_711, 8_334)
    assert pct(result["reduction"]) == pytest.approx(14.48, abs=XC)


def test_cross_check_payroll_per_doc(data, cfg):
    assert pct(kpi.cross_check_payroll_per_doc(data, cfg, SEPT)["reduction"]) == pytest.approx(17.80, abs=XC)


def test_cross_check_payroll_share(data, cfg):
    result = kpi.cross_check_payroll_share(data, cfg, SEPT)
    assert pct(result["baseline_document_share"]) == pytest.approx(42.95, abs=0.01)   # 159,720 / 371,895
    assert pct(result["month_document_share"]) == pytest.approx(40.40, abs=0.01)      # 57,750 / 142,935
    assert pct(result["reduction"]) == pytest.approx(22.67, abs=XC)


def test_cross_check_table(data, cfg):
    table = kpi.cross_checks(data, cfg, SEPT)
    assert len(table) == 6
    assert table["why_not_in_range"].str.len().gt(0).all()
    assert table["what_it_does"].str.len().gt(0).all()


# --- Stage 4: Page 4 helpers ------------------------------------------------------------------

def test_bridges_explain_every_step(data, cfg):
    tilen = kpi.tilen_bridge(data, cfg, SEPT).set_index("step")
    ivo = kpi.ivo_bridge(data, cfg, SEPT).set_index("step")
    assert tilen["why"].str.len().gt(20).all() and ivo["why"].str.len().gt(20).all()
    assert "367 of 373" in tilen.loc["T2", "why"]          # quoted from the pilot, not typed in
    assert pct(tilen.loc["T2", "change_vs_previous"]) == pytest.approx(11.79 - 27.21, abs=0.02)
    assert pd.isna(tilen.loc["T0", "change_vs_previous"])


def test_config_table_explains_every_setting(cfg):
    table = kpi.config_table(cfg)
    assert table["meaning"].str.len().gt(0).all()
    assert "time.stopwatch" in set(table["setting"])


def test_export_files(data, cfg):
    results = kpi.compute_all(data, cfg, SEPT)
    files = kpi.export_files(results, kpi.file_fingerprints(ROOT / "data"))
    assert "results.json" in files and "cross_checks.csv" in files and "tilen_bridge.csv" in files
    names = kpi.zipfile.ZipFile(io.BytesIO(kpi.csv_zip(files))).namelist()
    assert set(names) == {n for n in files if n.endswith(".csv")}


# --- Stages 5 and 6: Page 2 (where Mira needs a human) and Page 3 (data checks) ---------------

def test_safeguard_evidence(data, cfg):
    scans, einvoices = kpi.safeguards(data, cfg, SEPT)
    assert (scans["serbian_corrected"], scans["serbian_reviewed"]) == (220, 318)
    assert (scans["other_corrected"], scans["other_reviewed"]) == (13, 216)
    assert (einvoices["low_corrected"], einvoices["low_not_reviewed"]) == (72, 164)
    assert (einvoices["high_corrected"], einvoices["high_not_reviewed"]) == (9, 660)
    assert "rate would be 100% by construction" in einvoices["evidence"]


def test_quality_keeps_bank_lines_and_month(data, cfg):
    segments = kpi.quality_segments(kpi.mira_documents(data, cfg, month=SEPT))
    bank = segments[segments["format"] == "bank_xml"]
    assert bank["reviewed"].sum() == 4_667          # bank lines have no issuer; must not be dropped
    assert bank["correction_rate"].notna().all()    # bank lines keep their rates
    assert len(kpi.mira_documents(data, cfg, month="2026-08")) == 0   # Mira went live in September


def test_data_check_table(data, cfg):
    fingerprints = kpi.file_fingerprints(ROOT / "data")
    table = kpi.data_check_table(kpi.data_checks(data, cfg, SEPT), [], fingerprints).set_index("check")
    assert list(table.index) == ["Unmatched people", "Coverage", "New task codes",
                                 "Low-confidence auto-posting", "Restatement", "Source fingerprints"]
    assert table["what_to_do"].str.len().gt(0).all()
    assert table.loc["Restatement", "status"] == "ok"
    changed = [{"month": SEPT, "figure": "Headline reduction", "published": 0.1179, "recomputed": 0.117}]
    table = kpi.data_check_table(kpi.data_checks(data, cfg, SEPT), changed, fingerprints).set_index("check")
    assert table.loc["Restatement", "status"] == "warning"
    assert len(kpi.CUT_CHECKS) == 4


def test_fingerprint_table_matches_lock():
    table = kpi.fingerprint_table(kpi.file_fingerprints(ROOT / "data"), ROOT / "reported")
    assert len(table) == 6
    assert (table["vs locked 2026-09"] == "same").all()


# --- Review fixes (Pages 2-4) --------------------------------------------------------------

def test_review_fix_wording(data, cfg):
    i0 = kpi.ivo_bridge(data, cfg, SEPT).set_index("step").loc["I0", "why"]
    assert "824 e-invoices Mira auto-posted" in i0 and "2,720 vs a summer average of 2,973" in i0
    assert "paid hours rose only 2.5%" in i0
    checks = {c["check"]: c["message"] for c in kpi.data_checks(data, cfg, SEPT)}
    assert "219 (Mira queue), 402 (Training)" in checks["New task codes"]
    table = kpi.cross_checks(data, cfg, SEPT).set_index("cross_check")
    assert "nine working days" in table.loc["Pilot ratio scaling", "why_not_in_range"]


def test_coverage_has_names(data, cfg):
    flagged = kpi.coverage(data, cfg, SEPT).query("flagged")
    assert ("LJ01", "Alenka Kavčič") in set(zip(flagged["person_id"], flagged["name"]))
