"""Mira KPI engine for Bilanca Plus.

Every number shown in the app comes from this module. All functions are plain and
deterministic: same input files + same config.yaml = same results.

Command line:
    python kpi.py --data data/ --out out/
"""

import argparse
import hashlib
import io
import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ENGINE_VERSION = "0.4.0"

INPUT_FILES = [
    "timesheets_v3.csv",
    "timesheets_cloud.csv",
    "documents.csv",
    "accountants.csv",
    "task_codes.csv",
    "payroll_paid_hours.csv",
]

TIMESHEET_COLUMNS = [
    "entry_id", "person_id", "office", "client_id", "task_code",
    "date", "month", "minutes_raw", "minutes_grid", "note", "source",
]


class DataError(Exception):
    """An input problem that must block publication (see BUILD_PLAN section 3)."""


# ---------------------------------------------------------------------------
# 1. Load and normalise
# ---------------------------------------------------------------------------

def load_config(path="config.yaml"):
    """Read config.yaml into a dict."""
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_accountants(path):
    """Staff list: one row per person with office, role and employment dates."""
    return pd.read_csv(path, dtype=str).astype({"fte": float})


def load_task_codes(path):
    """Klokan task codes with their group (DOC, SYS, ...)."""
    return pd.read_csv(path, dtype={"code": int})


def load_payroll(path):
    """Paid and contracted hours per person and month."""
    return pd.read_csv(path, dtype={"accountant_id": str, "month": str})


def load_documents(path, staff):
    """ERP document register. Month is taken from posted_at (empty = not posted).

    owner_office = office of the owner (documents follow their owner).
    auto_posted = structured e-invoice posted by Mira without anyone opening it.
    """
    docs = pd.read_csv(path, dtype=str).astype({"mira_confidence": float})
    docs["owner_office"] = docs["owner_id"].map(dict(zip(staff["accountant_id"], staff["office"])))
    docs["month"] = docs["posted_at"].str[:7]
    docs["received_month"] = docs["received_at"].str[:7]
    docs["auto_posted"] = (docs["format"] == "einvoice_xml") & (docs["processed_by"] == "mira")
    return docs


def load_v3(path, staff):
    """Klokan v3 export (';', BOM, decimal comma, dd.mm.yyyy, hours) in the common schema.

    v3 hours are already booked in quarter hours, so raw and grid minutes are the same.
    """
    raw = pd.read_csv(path, sep=";", encoding="utf-8-sig", decimal=",",
                      dtype={"entry_id": str, "accountant_id": str, "client_id": str, "note": str})
    unknown = sorted(set(raw["accountant_id"]) - set(staff["accountant_id"]))
    if unknown:
        raise DataError(f"v3 user codes not in accountants.csv: {unknown}")
    dates = pd.to_datetime(raw["date"], format="%d.%m.%Y", errors="coerce")
    if dates.isna().any():
        raise DataError(f"v3: {dates.isna().sum()} dates could not be parsed (expected dd.mm.yyyy)")
    out = pd.DataFrame({
        "entry_id": raw["entry_id"],
        "person_id": raw["accountant_id"],
        "client_id": raw["client_id"].fillna(""),
        "task_code": raw["task_code"].astype(int),
        "date": dates.dt.strftime("%Y-%m-%d"),
        "minutes_raw": raw["hours"] * 60,
        "note": raw["note"],
        "source": "v3",
    })
    out["minutes_grid"] = out["minutes_raw"]
    return finish_timesheet(out, staff)


def load_cloud(path_or_buffer, staff, grid_minutes=15):
    """Klokan Cloud export in the common schema.

    The local date is the first 10 characters of started_at, as written. It is
    never converted to UTC, because the offset changes from +02:00 to +01:00 in October.
    minutes_grid = duration rounded up to the next full grid_minutes.
    """
    raw = pd.read_csv(path_or_buffer, dtype={"entry_id": str, "user_email": str,
                                             "client_id": str, "note": str})
    email_to_id = dict(zip(staff["email"], staff["accountant_id"]))
    unknown = sorted(set(raw["user_email"]) - set(email_to_id))
    if unknown:
        raise DataError(f"Cloud emails not in accountants.csv: {unknown}")
    ok_dates = raw["started_at"].str.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?[+-]\d{2}:\d{2}$")
    if not ok_dates.all():
        raise DataError(f"Cloud: {(~ok_dates).sum()} started_at values could not be parsed")
    seconds = pd.to_numeric(raw["duration_sec"], errors="coerce")
    if seconds.isna().any():
        raise DataError(f"Cloud: {seconds.isna().sum()} durations could not be parsed")
    grid_seconds = grid_minutes * 60
    out = pd.DataFrame({
        "entry_id": raw["entry_id"],
        "person_id": raw["user_email"].map(email_to_id),
        "client_id": raw["client_id"].fillna(""),
        "task_code": raw["task_code"].astype(int),
        "date": raw["started_at"].str[:10],
        "minutes_raw": seconds / 60,
        "minutes_grid": np.ceil(seconds / grid_seconds) * grid_minutes,
        "note": raw["note"],
        "source": "cloud",
    })
    return finish_timesheet(out, staff)


def finish_timesheet(df, staff):
    """Add month and the person's office (from the staff list) and order the columns."""
    df["month"] = df["date"].str[:7]
    df["office"] = df["person_id"].map(dict(zip(staff["accountant_id"], staff["office"])))
    return df[TIMESHEET_COLUMNS]


def combine_timesheets(v3, cloud, cfg):
    """One time table: v3 + Cloud, ignoring Cloud entries before Cloud go-live.

    This stops the Zagreb pilot weeks (logged in both apps) from being counted twice.
    """
    cloud_live = cloud[cloud["date"] >= cfg["time"]["cloud_start"]]
    return pd.concat([v3, cloud_live], ignore_index=True)


def load_all(data_dir, cfg):
    """Load and normalise all six input files from one folder."""
    data_dir = Path(data_dir)
    staff = load_accountants(data_dir / "accountants.csv")
    v3 = load_v3(data_dir / "timesheets_v3.csv", staff)
    cloud = load_cloud(data_dir / "timesheets_cloud.csv", staff, cfg["time"]["grid_minutes"])
    return {
        "staff": staff,
        "task_codes": load_task_codes(data_dir / "task_codes.csv"),
        "payroll": load_payroll(data_dir / "payroll_paid_hours.csv"),
        "documents": load_documents(data_dir / "documents.csv", staff),
        "v3": v3,
        "cloud": cloud,
        "timesheets": combine_timesheets(v3, cloud, cfg),
    }


def file_fingerprints(data_dir):
    """SHA-256 of each input file, so an auditor can confirm the same files were used."""
    result = {}
    for name in INPUT_FILES:
        path = Path(data_dir) / name
        if path.exists():
            result[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


# ---------------------------------------------------------------------------
# 2. Cohorts
# ---------------------------------------------------------------------------

def month_start(month):
    """'2026-09' -> '2026-09-01'."""
    return f"{month}-01"


def month_end(month):
    """'2026-09' -> '2026-09-30'."""
    return pd.Period(month, freq="M").end_time.strftime("%Y-%m-%d")


def employed_cohort(staff, cfg, first_day, last_day):
    """Cohort-role staff employed on every day from first_day to last_day."""
    in_role = staff["role"].isin(cfg["cohort"]["roles"])
    started = staff["start_date"] <= first_day
    not_left = staff["end_date"].isna() | (staff["end_date"] >= last_day)
    return staff[in_role & started & not_left]


def stable_cohort(staff, cfg, month):
    """Summer comparison cohort: employed through the whole baseline and the measured month."""
    return employed_cohort(staff, cfg, month_start(cfg["baseline_months"][0]), month_end(month))


def both_months_cohort(staff, cfg, earlier_month, later_month):
    """Month-over-month cohort: employed throughout both compared months."""
    return employed_cohort(staff, cfg, month_start(earlier_month), month_end(later_month))


# ---------------------------------------------------------------------------
# 3. Core selection helpers
# ---------------------------------------------------------------------------

def filter_queue_entries(queue, queue_filter):
    """Queue (219) definitions: all entries, entries with a note, or entries whose note names Mira."""
    if queue_filter == "all":
        return queue
    notes = queue["note"].fillna("").str.strip()
    if queue_filter == "noted":
        return queue[notes != ""]
    if queue_filter == "mira":
        return queue[notes.str.contains("mira", case=False)]
    raise ValueError(f"Unknown queue filter: {queue_filter}")


def select_time(timesheets, people, months, cfg, include_queue, queue_filter="all"):
    """Time entries of these people in these months on document codes (and 219 if included)."""
    rows = timesheets[timesheets["person_id"].isin(people) & timesheets["month"].isin(months)]
    selected = [rows[rows["task_code"].isin(cfg["time"]["doc_codes"])]]
    if include_queue:
        queue = rows[rows["task_code"] == cfg["time"]["queue_code"]]
        selected.append(filter_queue_entries(queue, queue_filter))
    return pd.concat(selected, ignore_index=True)


def select_documents(docs, people, months, cfg, scope):
    """Posted documents of the configured types, owned by these people, posted in these months."""
    rows = docs[docs["owner_id"].isin(people)
                & docs["month"].isin(months)
                & docs["doc_type"].isin(cfg["documents"]["types"])]
    if scope == "human_touch":
        rows = rows[~rows["auto_posted"]]
    elif scope != "all":
        raise ValueError(f"Unknown document scope: {scope}")
    return rows


def per_office(values_by_office, cfg):
    """Reindex an office Series to the configured office order and add the pooled group total."""
    values = values_by_office.reindex(list(cfg["offices"]), fill_value=0)
    values["Group"] = values.sum()
    return values


def reduction(baseline_per_doc, month_per_doc):
    """KPI = 1 - (month minutes per doc / baseline minutes per doc)."""
    return 1 - month_per_doc / baseline_per_doc


# ---------------------------------------------------------------------------
# 4. Core KPI per office
# ---------------------------------------------------------------------------

def measure_options(cfg, **overrides):
    """The measurement options from config.yaml, with any overrides applied (used by bridges)."""
    options = {
        "include_queue": cfg["time"]["include_queue"],
        "stopwatch": cfg["time"]["stopwatch"],
        "doc_scope": cfg["documents"]["scope"],
        "queue_filter": "all",
        "baseline_entry_offset": 0.0,
    }
    for key, value in overrides.items():
        if key not in options:
            raise ValueError(f"Unknown option: {key}")
        options[key] = value
    return options


def kpi_by_office(data, cfg, month, timesheets=None, **overrides):
    """Minutes per document in baseline vs month, and the reduction, per office and group.

    Group is pooled totals, never an average of office percentages.
    baseline_entry_offset (minutes) is subtracted from every baseline entry (scenario grid).
    """
    options = measure_options(cfg, **overrides)
    if timesheets is None:
        timesheets = data["timesheets"]
    cohort = stable_cohort(data["staff"], cfg, month)
    people = cohort["accountant_id"]
    minutes_col = "minutes_grid" if options["stopwatch"] == "grid" else "minutes_raw"

    periods = {"baseline": cfg["baseline_months"], "month": [month]}
    table = pd.DataFrame(index=pd.Index(list(cfg["offices"]) + ["Group"], name="office"))
    table["cohort_size"] = per_office(cohort.groupby("office").size(), cfg)
    for name, months in periods.items():
        time = select_time(timesheets, people, months, cfg,
                           options["include_queue"], options["queue_filter"])
        minutes = time[minutes_col]
        if name == "baseline":
            minutes = minutes - options["baseline_entry_offset"]
        docs = select_documents(data["documents"], people, months, cfg, options["doc_scope"])
        table[f"{name}_minutes"] = per_office(minutes.groupby(time["office"]).sum(), cfg)
        table[f"{name}_docs"] = per_office(docs.groupby("owner_office").size(), cfg)
        table[f"{name}_min_per_doc"] = table[f"{name}_minutes"] / table[f"{name}_docs"]
    table["reduction"] = reduction(table["baseline_min_per_doc"], table["month_min_per_doc"])
    return table



def group_reduction(data, cfg, month, **overrides):
    """Group (pooled) reduction for one set of options. Shortcut used by bridges and scenarios."""
    return kpi_by_office(data, cfg, month, **overrides).loc["Group", "reduction"]


# ---------------------------------------------------------------------------
# 5. September reconciliation: two bridges
# ---------------------------------------------------------------------------

TILEN_STEPS = [
    ("T0", "Tilen's method: codes 210-218, raw minutes, all posted documents",
     dict(include_queue=False, stopwatch="raw", doc_scope="all")),
    ("T1", "+ code 219 (Mira queue)",
     dict(include_queue=True, stopwatch="raw", doc_scope="all")),
    ("T2", "+ Cloud rounded up to 15 min (same stopwatch as v3) = proposed measure",
     dict(include_queue=True, stopwatch="grid", doc_scope="all")),
    ("T3", "Definition choice: human-touch documents only (auto-posted e-invoices out)",
     dict(include_queue=True, stopwatch="grid", doc_scope="human_touch")),
]


def bridge_row(step, description, table):
    """One bridge step as a dict, taken from the Group row of a kpi_by_office table."""
    group = table.loc["Group"]
    return {
        "step": step,
        "description": description,
        "baseline_minutes": group["baseline_minutes"],
        "baseline_docs": group["baseline_docs"],
        "baseline_min_per_doc": group["baseline_min_per_doc"],
        "month_minutes": group["month_minutes"],
        "month_docs": group["month_docs"],
        "month_min_per_doc": group["month_min_per_doc"],
        "reduction": group["reduction"],
    }


TILEN_WHY = {
    "T0": "The draft board-slide method: only codes 210-218, Cloud minutes as logged, all posted "
          "documents. This is the number on the board slide.",
    "T1": "Adds code 219, the Mira queue created on 1 September. Checking Mira's proposals is document "
          "work; leaving it out makes {month} look faster than it was.",
    "T2": "Rounds each Cloud entry up to 15 minutes, as v3 entries were. In the Zagreb pilot, {fit} of "
          "{pairs} matched entries fit 'v3 = Cloud rounded up to 15 min', so raw Cloud minutes are not "
          "comparable with the summer baseline. This is the proposed measure.",
    "T3": "A definition choice, not a correction: counts only documents a person handled, so auto-posted "
          "e-invoices drop out of {month}. Shown so both parties see its effect; the proposed measure "
          "keeps all posted documents.",
}

IVO_WHY = {
    "I0": "Ivo's original view: paid hours of all staff divided by incoming invoices a person touched. "
          "{month} looks worse mainly because the {auto:,} e-invoices Mira auto-posted drop out of the "
          "touched-invoice count, so fewer invoices ({month_docs:,} vs a summer average of "
          "{avg_docs:,.0f}) share the same hours; paid hours rose only {paid_change:.1%}.",
    "I1": "Keeps only the cohort accountants. Team leads, payroll specialists, joiners and leavers do "
          "not process these documents in the same way.",
    "I2": "Adds bank lines. They are in Mira's scope and a large share of the accountants' document work.",
    "I3": "Adds auto-posted e-invoices. They are processed documents even though no one opened them. "
          "This is payroll per document.",
    "I4": "Replaces paid hours with all time the accountants recorded (every task code), with each Cloud "
          "entry rounded up to 15 minutes like v3, so both periods use the same stopwatch.",
    "I5": "Keeps only document codes 210-219, on the same 15-minute grid. Both bridges land on the "
          "same proposed measure (T2).",
}


def add_step_changes(bridge, why):
    """Add the plain-language reason for each step and its change vs the previous step."""
    bridge = bridge.copy()
    bridge["why"] = bridge["step"].map(why)
    bridge["change_vs_previous"] = bridge["reduction"].diff()
    return bridge


def pilot_fit_text(data, cfg):
    """Numbers quoted in the T2 sentence: matched pairs that fit the grid rule, all codes."""
    calibration = pilot_calibration(pilot_pairs(data, cfg), cfg).iloc[0]
    return {"fit": int(calibration["fit_grid_rule"]), "pairs": int(calibration["pairs"])}


def tilen_bridge(data, cfg, month):
    """From Tilen's 31.4% to the proposed measure, one rule change at a time."""
    rows = []
    for step, description, options in TILEN_STEPS:
        table = kpi_by_office(data, cfg, month, **options)
        rows.append(bridge_row(step, description, table))
    numbers = dict(pilot_fit_text(data, cfg), month=month_label(month))
    why = {step: text.format(**numbers) for step, text in TILEN_WHY.items()}
    return add_step_changes(pd.DataFrame(rows), why)


def payroll_per_doc(data, cfg, month, people, doc_types, include_auto_posted):
    """Paid minutes per document (Ivo's lens), baseline vs month.

    people=None means all staff: all paid hours and all documents regardless of owner.
    """
    payroll = data["payroll"]
    docs = data["documents"]
    docs = docs[docs["doc_type"].isin(doc_types)]
    if people is not None:
        payroll = payroll[payroll["accountant_id"].isin(people)]
        docs = docs[docs["owner_id"].isin(people)]
    if not include_auto_posted:
        docs = docs[~docs["auto_posted"]]
    row = {}
    for name, months in {"baseline": cfg["baseline_months"], "month": [month]}.items():
        row[f"{name}_minutes"] = payroll.loc[payroll["month"].isin(months), "paid_h"].sum() * 60
        row[f"{name}_docs"] = int(docs["month"].isin(months).sum())
        row[f"{name}_min_per_doc"] = row[f"{name}_minutes"] / row[f"{name}_docs"]
    row["reduction"] = reduction(row["baseline_min_per_doc"], row["month_min_per_doc"])
    return row


def ivo_bridge(data, cfg, month):
    """From Ivo's payroll number (-12%) to the proposed measure, one change at a time.

    I0-I3 use paid hours; I4-I5 replace paid time with recorded document time (lands on T2).
    """
    cohort = stable_cohort(data["staff"], cfg, month)["accountant_id"]
    invoices = ["incoming_invoice"]
    in_scope = cfg["documents"]["types"]
    steps = [
        ("I0", "Ivo: all staff paid hours / incoming invoices touched by a person",
         payroll_per_doc(data, cfg, month, None, invoices, False)),
        ("I1", "Cohort only (paid hours and documents)",
         payroll_per_doc(data, cfg, month, cohort, invoices, False)),
        ("I2", "+ bank lines back in",
         payroll_per_doc(data, cfg, month, cohort, in_scope, False)),
        ("I3", "+ auto-posted e-invoices back in (= payroll per document)",
         payroll_per_doc(data, cfg, month, cohort, in_scope, True)),
    ]
    rows = [{"step": s, "description": d, **values} for s, d, values in steps]
    rows.append({"step": "I4", "description": "All recorded time (every task code), Cloud rounded up to 15 min",
                 **recorded_time_per_doc(data, cfg, month, cohort)})
    proposed = kpi_by_office(data, cfg, month, include_queue=True, stopwatch="grid", doc_scope="all")
    rows.append(bridge_row("I5", "Only codes 210-219, same grid (= T2, proposed measure)", proposed))
    i0 = rows[0]
    invoices_in_month = data["documents"][(data["documents"]["doc_type"] == "incoming_invoice")
                                          & (data["documents"]["month"] == month)]
    months = len(cfg["baseline_months"])
    why = dict(IVO_WHY, I0=IVO_WHY["I0"].format(
        month=month_label(month),
        auto=int(invoices_in_month["auto_posted"].sum()),
        month_docs=i0["month_docs"],
        avg_docs=i0["baseline_docs"] / months,
        paid_change=i0["month_minutes"] / (i0["baseline_minutes"] / months) - 1))
    return add_step_changes(pd.DataFrame(rows), why)


def recorded_time_per_doc(data, cfg, month, people):
    """All recorded minutes (every task code, Cloud on the 15-min grid) per in-scope document."""
    ts = data["timesheets"]
    row = {}
    for name, months in {"baseline": cfg["baseline_months"], "month": [month]}.items():
        row[f"{name}_minutes"] = ts[ts["person_id"].isin(people) & ts["month"].isin(months)]["minutes_grid"].sum()
        row[f"{name}_docs"] = len(select_documents(data["documents"], people, months, cfg, scope="all"))
        row[f"{name}_min_per_doc"] = row[f"{name}_minutes"] / row[f"{name}_docs"]
    row["reduction"] = reduction(row["baseline_min_per_doc"], row["month_min_per_doc"])
    return row


# ---------------------------------------------------------------------------
# 6. Zagreb pilot calibration and the scenario grid (the range)
# ---------------------------------------------------------------------------

PAIR_KEYS = ["person_id", "date", "client_id", "task_code"]


def unique_keys_only(entries):
    """Keep only entries whose (person, date, client, task) key appears once."""
    return entries[~entries.duplicated(PAIR_KEYS, keep=False)]


def pilot_pairs(data, cfg):
    """Match v3 and Cloud entries of the pilot office in the pilot window (unique keys only).

    fits = v3 minutes equal the Cloud minutes rounded up to the grid.
    """
    pilot = cfg["pilot"]
    sides = []
    for entries in (data["v3"], data["cloud"]):
        in_window = entries[(entries["office"] == pilot["office"])
                            & (entries["date"] >= pilot["start"])
                            & (entries["date"] <= pilot["end"])]
        sides.append(unique_keys_only(in_window))
    v3, cloud = sides
    pairs = v3[PAIR_KEYS + ["minutes_raw"]].merge(
        cloud[PAIR_KEYS + ["minutes_raw", "minutes_grid"]], on=PAIR_KEYS, suffixes=("_v3", "_cloud"))
    pairs = pairs.rename(columns={"minutes_raw_v3": "v3_minutes",
                                  "minutes_raw_cloud": "cloud_minutes",
                                  "minutes_grid": "cloud_minutes_grid"})
    pairs["fits"] = pairs["v3_minutes"] == pairs["cloud_minutes_grid"]
    pairs["gap"] = pairs["v3_minutes"] - pairs["cloud_minutes"]
    return pairs


def pilot_calibration(pairs, cfg):
    """Summary of the pilot pairs: all codes and document codes only."""
    doc_pairs = pairs[pairs["task_code"].isin(cfg["time"]["doc_codes"])]
    rows = []
    for label, subset in [("All codes", pairs), ("Document codes 210-218", doc_pairs)]:
        rows.append({
            "codes": label,
            "pairs": len(subset),
            "fit_grid_rule": int(subset["fits"].sum()),
            "v3_minutes": subset["v3_minutes"].sum(),
            "cloud_minutes": subset["cloud_minutes"].sum(),
        })
    return pd.DataFrame(rows)


def pilot_mean_gap(pairs, cfg, people):
    """Mean minutes (v3 - Cloud) per pair: document codes, given people only.

    Returns (gap, number of pairs).
    """
    subset = pairs[pairs["task_code"].isin(cfg["time"]["doc_codes"]) & pairs["person_id"].isin(people)]
    return subset["gap"].mean(), len(subset)


def scenario_grid(data, cfg, month):
    """Reduction under 3 stopwatch treatments x 3 queue definitions (the headline range).

    This is a sensitivity range, not a confidence interval.
    """
    cohort = stable_cohort(data["staff"], cfg, month)["accountant_id"]
    gap, _ = pilot_mean_gap(pilot_pairs(data, cfg), cfg, cohort)
    treatments = {
        "Subtract pilot mean gap per v3 entry": dict(stopwatch="raw", baseline_entry_offset=gap),
        "Subtract 7.5 min per v3 entry": dict(stopwatch="raw",
                                              baseline_entry_offset=cfg["scenarios"]["fixed_offset_minutes"]),
        "Round Cloud up to 15 min": dict(stopwatch="grid", baseline_entry_offset=0.0),
    }
    grid = pd.DataFrame(index=cfg["scenarios"]["queue_filters"], columns=list(treatments), dtype=float)
    for queue_filter in grid.index:
        for name, options in treatments.items():
            grid.loc[queue_filter, name] = group_reduction(
                data, cfg, month, include_queue=True, queue_filter=queue_filter, **options)
    grid.index.name = "queue_219"
    return grid


# ---------------------------------------------------------------------------
# 6b. Cross-checks (shown, not in the headline range; BUILD_PLAN 5.5)
# ---------------------------------------------------------------------------

def cross_check_pilot_ratio(data, cfg, month):
    """Scale the v3 baseline by the pilot's Cloud/v3 ratio; compare with raw Cloud codes 210-219.

    Ratio = Cloud minutes / v3 minutes on codes 210-218, all staff of the pilot office in the
    pilot window, all entries (not matched pairs).
    """
    pilot = cfg["pilot"]
    totals = []
    for entries in (data["cloud"], data["v3"]):
        window = entries[(entries["office"] == pilot["office"])
                         & (entries["date"] >= pilot["start"]) & (entries["date"] <= pilot["end"])
                         & entries["task_code"].isin(cfg["time"]["doc_codes"])]
        totals.append(window["minutes_raw"].sum())
    cloud_minutes, v3_minutes = totals
    ratio = cloud_minutes / v3_minutes
    t0 = kpi_by_office(data, cfg, month, include_queue=False, stopwatch="raw").loc["Group"]
    raw = kpi_by_office(data, cfg, month, include_queue=True, stopwatch="raw").loc["Group"]
    baseline = t0["baseline_min_per_doc"] * ratio
    return {"baseline_min_per_doc": baseline, "month_min_per_doc": raw["month_min_per_doc"],
            "reduction": reduction(baseline, raw["month_min_per_doc"]),
            "pilot_cloud_minutes": cloud_minutes, "pilot_v3_minutes": v3_minutes, "ratio": ratio}


def minutes_by_work_type(time, cfg):
    """Grid minutes split into invoice work, bank work and common work (other codes 210-219)."""
    invoice = time.loc[time["task_code"].isin(cfg["cross_checks"]["invoice_codes"]), "minutes_grid"].sum()
    bank = time.loc[time["task_code"].isin(cfg["cross_checks"]["bank_codes"]), "minutes_grid"].sum()
    return {"invoice": invoice, "bank": bank, "common": time["minutes_grid"].sum() - invoice - bank}


def cross_check_summer_mix(data, cfg, month):
    """September minutes per document if September had summer's invoice/bank-line mix (grid, 210-219).

    Mix-adjusted = summer invoice share x Sept invoice rate + summer bank share x Sept bank rate
    + Sept common minutes per document.
    """
    people = stable_cohort(data["staff"], cfg, month)["accountant_id"]
    split = {}
    for name, months in {"baseline": cfg["baseline_months"], "month": [month]}.items():
        time = select_time(data["timesheets"], people, months, cfg, include_queue=True)
        docs = select_documents(data["documents"], people, months, cfg, scope="all")
        split[name] = {
            "minutes": minutes_by_work_type(time, cfg),
            "invoices": int((docs["doc_type"] == "incoming_invoice").sum()),
            "bank_lines": int((docs["doc_type"] == "bank_line").sum()),
            "documents": len(docs),
        }
    summer, sept = split["baseline"], split["month"]
    adjusted = (summer["invoices"] / summer["documents"] * sept["minutes"]["invoice"] / sept["invoices"]
                + summer["bank_lines"] / summer["documents"] * sept["minutes"]["bank"] / sept["bank_lines"]
                + sept["minutes"]["common"] / sept["documents"])
    baseline = kpi_by_office(data, cfg, month).loc["Group", "baseline_min_per_doc"]
    return {"baseline_min_per_doc": baseline, "month_min_per_doc": adjusted,
            "reduction": reduction(baseline, adjusted), "split": split}


def cross_check_short_baseline(data, cfg, month):
    """The proposed measure with a June-July baseline only."""
    short_cfg = dict(cfg, baseline_months=cfg["cross_checks"]["short_baseline_months"])
    group = kpi_by_office(data, short_cfg, month).loc["Group"]
    return {"baseline_min_per_doc": group["baseline_min_per_doc"],
            "month_min_per_doc": group["month_min_per_doc"], "reduction": group["reduction"]}


def cross_check_arrival_date(data, cfg, month):
    """The proposed measure with documents counted by arrival month, including not-yet-posted ones."""
    people = stable_cohort(data["staff"], cfg, month)["accountant_id"]
    docs = data["documents"]
    docs = docs[docs["owner_id"].isin(people) & docs["doc_type"].isin(cfg["documents"]["types"])]
    group = kpi_by_office(data, cfg, month).loc["Group"]
    baseline_docs = int(docs["received_month"].isin(cfg["baseline_months"]).sum())
    month_docs = int((docs["received_month"] == month).sum())
    baseline = group["baseline_minutes"] / baseline_docs
    month_value = group["month_minutes"] / month_docs
    return {"baseline_min_per_doc": baseline, "month_min_per_doc": month_value,
            "reduction": reduction(baseline, month_value),
            "baseline_docs": baseline_docs, "month_docs": month_docs}


def cross_check_payroll_per_doc(data, cfg, month):
    """Cohort paid minutes per cohort document (= Ivo bridge step I3)."""
    people = stable_cohort(data["staff"], cfg, month)["accountant_id"]
    return payroll_per_doc(data, cfg, month, people, cfg["documents"]["types"], True)


def cross_check_payroll_share(data, cfg, month):
    """Paid minutes x share of logged time on codes 210-219, per cohort document (grid minutes)."""
    people = stable_cohort(data["staff"], cfg, month)["accountant_id"]
    ts, payroll = data["timesheets"], data["payroll"]
    result = {}
    for name, months in {"baseline": cfg["baseline_months"], "month": [month]}.items():
        logged = ts[ts["person_id"].isin(people) & ts["month"].isin(months)]["minutes_grid"].sum()
        document_minutes = select_time(ts, people, months, cfg, include_queue=True)["minutes_grid"].sum()
        paid = payroll[payroll["accountant_id"].isin(people) & payroll["month"].isin(months)]["paid_h"].sum() * 60
        docs = len(select_documents(data["documents"], people, months, cfg, scope="all"))
        result[f"{name}_document_share"] = document_minutes / logged
        result[f"{name}_min_per_doc"] = paid * document_minutes / logged / docs
    result["reduction"] = reduction(result["baseline_min_per_doc"], result["month_min_per_doc"])
    return result


CROSS_CHECKS = [
    ("Pilot ratio scaling", cross_check_pilot_ratio,
     "Scales the summer baseline by the Zagreb pilot's ratio of Cloud to v3 minutes (all entries, "
     "codes 210-218) and compares it with raw {month} Cloud minutes on codes 210-219.",
     "One office, nine working days and one average ratio; the matched pilot entries support the "
     "entry-level rule (Cloud rounded up to 15 minutes) better than an average."),
    ("Summer document mix held fixed", cross_check_summer_mix,
     "Re-weights {month}'s minutes per invoice and per bank line to summer's mix of invoices and "
     "bank lines.",
     "Answers a different question (what if {month} had summer's mix?) and removes a real change "
     "in workload."),
    ("June-July baseline only", cross_check_short_baseline,
     "The proposed measure with August left out of the baseline.",
     "The contract baseline is June to August (clause 7.3); dropping a month is a sensitivity test, "
     "not the contract measure."),
    ("Documents by arrival date", cross_check_arrival_date,
     "The proposed measure, but documents counted in the month they arrived, including ones not yet "
     "posted.",
     "The contract and the method count processed (posted) documents; arrival counting includes work "
     "not yet done."),
    ("Payroll per document", cross_check_payroll_per_doc,
     "Cohort paid hours divided by all cohort documents (Ivo bridge step I3).",
     "Paid hours include all work, not only document work."),
    ("Payroll x document share of logged time", cross_check_payroll_share,
     "Cohort paid minutes multiplied by the share of logged time spent on codes 210-219, divided by "
     "cohort documents.",
     "Still built on paid hours, and assumes unlogged time splits like logged time."),
]


def cross_checks(data, cfg, month):
    """All six cross-checks as one table, each with the reason it is not in the headline range."""
    rows = []
    for name, function, what, why_not in CROSS_CHECKS:
        values = function(data, cfg, month)
        label = month_label(month)
        rows.append({"cross_check": name, "what_it_does": what.format(month=label),
                     "baseline_min_per_doc": values["baseline_min_per_doc"],
                     "month_min_per_doc": values["month_min_per_doc"],
                     "reduction": values["reduction"], "why_not_in_range": why_not.format(month=label)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 7. Workload, volume and overtime
# ---------------------------------------------------------------------------

def workload(data, cfg, month):
    """Per office and month (baseline months + month).

    Paid, contracted and overtime hours are all staff (payroll view).
    Documents and document hours (codes 210-219, grid) are the stable cohort of the KPI.
    """
    months = cfg["baseline_months"] + [month]
    people = stable_cohort(data["staff"], cfg, month)["accountant_id"]
    payroll = data["payroll"].copy()
    payroll["office"] = payroll["accountant_id"].map(dict(zip(data["staff"]["accountant_id"],
                                                              data["staff"]["office"])))
    payroll["overtime_h"] = payroll["paid_h"] - payroll["contracted_h"]
    time = select_time(data["timesheets"], people, months, cfg, include_queue=True)
    docs = select_documents(data["documents"], people, months, cfg, scope="all")

    rows = []
    for m in months:
        for office in list(cfg["offices"]) + ["Group"]:
            pay = payroll[(payroll["month"] == m) & in_office(payroll["office"], office)]
            t = time[(time["month"] == m) & in_office(time["office"], office)]
            d = docs[(docs["month"] == m) & in_office(docs["owner_office"], office)]
            rows.append({
                "month": m, "office": office,
                "paid_h": pay["paid_h"].sum(),
                "contracted_h": pay["contracted_h"].sum(),
                "overtime_h": pay["overtime_h"].sum(),
                "documents": len(d),
                "document_hours_grid": t["minutes_grid"].sum() / 60,
            })
    return pd.DataFrame(rows)


def in_office(offices, office):
    """Boolean mask for one office; 'Group' selects every office."""
    if office == "Group":
        return offices.notna()
    return offices == office


def change_vs_baseline(work, cfg, month, column, office="Group"):
    """Change of a workload column in the month vs the baseline monthly average."""
    rows = work[work["office"] == office].set_index("month")[column]
    return rows[month] / rows[cfg["baseline_months"]].mean() - 1


def change_vs_previous(work, month, column, office="Group"):
    """Change of a workload column in the month vs the month before."""
    rows = work[work["office"] == office].set_index("month")[column]
    return rows[month] / rows[previous_month(month)] - 1


# ---------------------------------------------------------------------------
# 8. Quality segments: where Mira needs a human
# ---------------------------------------------------------------------------

def confidence_band(confidence, cfg):
    """Mira confidence -> '< 0.80', '0.80 to 0.89' or '>= 0.90' (limits from config)."""
    low, high = cfg["quality"]["confidence_bands"]
    return pd.cut(confidence, bins=[-np.inf, low, high, np.inf], right=False,
                  labels=[f"< {low:.2f}", f"{low:.2f} to {high - 0.01:.2f}", f">= {high:.2f}"])


NO_ISSUER = "no issuer (bank line)"


def mira_documents(data, cfg, people=None, month=None):
    """Posted documents Mira worked on, with reviewed / corrected / not-reviewed flags.

    reviewed = a person saw it (mira+human, or mira on a non-e-invoice format).
    not_reviewed = auto-posted e-invoice: its error rate is unknown.
    people=None means all staff; month=None means every posted month.
    """
    docs = data["documents"]
    docs = docs[docs["processed_by"].isin(["mira", "mira+human"]) & docs["posted_at"].notna()].copy()
    if month is not None:
        docs = docs[docs["month"] == month]
    if people is not None:
        docs = docs[docs["owner_id"].isin(people)]
    docs["corrected"] = docs["processed_by"] == "mira+human"
    docs["not_reviewed"] = docs["auto_posted"]
    docs["reviewed"] = ~docs["not_reviewed"]
    docs["confidence_band"] = confidence_band(docs["mira_confidence"], cfg).astype(str)
    # bank lines have no issuer country; without a label, grouping would silently drop them
    docs["issuer_country"] = docs["issuer_country"].fillna(NO_ISSUER)
    return docs


def quality_segments(mira_docs, by=("format", "issuer_country", "confidence_band")):
    """Counts of reviewed, corrected and not-reviewed documents per segment.

    correction_rate = corrected / reviewed, over reviewed documents only. E-invoices get no
    rate: every e-invoice Mira proposed was either corrected by a person or auto-posted without
    being opened; there is no 'opened and accepted' category, so the rate would be 100% by construction.
    """
    table = mira_docs.groupby(list(by), observed=True).agg(
        reviewed=("reviewed", "sum"),
        corrected=("corrected", "sum"),
        not_reviewed=("not_reviewed", "sum"),
    ).reset_index()
    table["correction_rate"] = table["corrected"] / table["reviewed"].replace(0, np.nan)
    if "format" in table:
        table.loc[table["format"] == "einvoice_xml", "correction_rate"] = np.nan
    return table


REVIEWER_COLUMNS = ["reviewer_finding", "reviewed_by", "reviewed_on"]
REVIEW_LIST_COLUMNS = ["doc_id", "client_id", "office", "owner_id", "doc_type", "format",
                       "issuer_country", "received_at", "processed_by", "mira_confidence", "posted_at"]


def with_reviewer_columns(docs):
    """Review list layout: the document columns plus empty columns for reviewer findings."""
    out = docs[REVIEW_LIST_COLUMNS].copy()
    for col in REVIEWER_COLUMNS:
        out[col] = ""
    return out.sort_values("doc_id").reset_index(drop=True)


def review_list_serbian_scans(mira_docs, cfg):
    """Serbian scans with high confidence that were accepted unchanged and posted."""
    threshold = cfg["quality"]["auto_post_threshold"]
    rows = mira_docs[(mira_docs["format"] == "pdf_scan") & (mira_docs["issuer_country"] == "RS")
                     & (mira_docs["mira_confidence"] >= threshold) & (mira_docs["processed_by"] == "mira")]
    return with_reviewer_columns(rows)


def review_list_low_confidence_einvoices(mira_docs, cfg):
    """E-invoices auto-posted below the confidence threshold."""
    threshold = cfg["quality"]["auto_post_threshold"]
    rows = mira_docs[mira_docs["not_reviewed"] & (mira_docs["mira_confidence"] < threshold)]
    return with_reviewer_columns(rows)


# ---------------------------------------------------------------------------
# 9. Data checks needed by the core numbers
# ---------------------------------------------------------------------------

def coverage(data, cfg, month):
    """Logged vs paid hours per stable-cohort person and month (first baseline month to month).

    flagged = no time entries, or logged hours below the configured share of paid hours.
    """
    months = months_between(cfg["baseline_months"][0], month)
    people = stable_cohort(data["staff"], cfg, month)["accountant_id"]
    ts = data["timesheets"]
    logged = ts[ts["person_id"].isin(people)].groupby(["person_id", "month"])["minutes_raw"].sum() / 60
    paid = data["payroll"].set_index(["accountant_id", "month"])["paid_h"]
    names = dict(zip(data["staff"]["accountant_id"], data["staff"]["name"]))
    rows = []
    for m in months:
        for person in people:
            logged_h = logged.get((person, m), 0.0)
            paid_h = paid.get((person, m), np.nan)
            rows.append({"person_id": person, "name": names[person], "month": m,
                         "logged_h": logged_h, "paid_h": paid_h,
                         "flagged": bool(logged_h == 0 or logged_h < cfg["checks"]["coverage_min_share"] * paid_h)})
    return pd.DataFrame(rows)


def carry_over(data, cfg):
    """Per arrival month: share of in-scope documents not posted in the month they arrived."""
    docs = data["documents"]
    docs = docs[docs["doc_type"].isin(cfg["documents"]["types"])
                & (docs["received_month"] >= cfg["baseline_months"][0])]
    docs = docs.assign(carried_over=docs["month"] != docs["received_month"])
    table = docs.groupby("received_month").agg(arrivals=("doc_id", "size"),
                                                carried_over=("carried_over", "sum"))
    table["share"] = table["carried_over"] / table["arrivals"]
    return table.reset_index().rename(columns={"received_month": "month"})


# ---------------------------------------------------------------------------
# 10. Operations view: month over month on Cloud data only
# ---------------------------------------------------------------------------

def previous_month(month):
    """'2026-10' -> '2026-09'."""
    return (pd.Period(month, freq="M") - 1).strftime("%Y-%m")


def month_label(month):
    """'2026-10' -> 'October 2026'."""
    return pd.Period(month, freq="M").strftime("%B %Y")


def operations_cohort(data, cfg, earlier, later):
    """People employed throughout both months and their in-scope documents in the later month."""
    people = both_months_cohort(data["staff"], cfg, earlier, later)["accountant_id"]
    docs = select_documents(data["documents"], people, [later], cfg, scope="all")
    return people, docs


def operations_comparison(data, cfg, month):
    """Cloud-only minutes per document, month vs the month before (same stopwatch, raw).

    Never crosses the two time apps: the earlier month must be fully on Cloud.
    """
    earlier = previous_month(month)
    first_cloud_month = cfg["time"]["cloud_start"][:7]
    cloud_months = set(data["cloud"]["month"])
    if earlier < first_cloud_month or month not in cloud_months:
        first_later = (pd.Period(first_cloud_month, freq="M") + 1).strftime("%Y-%m")
        return {"available": False, "message": f"First comparison: {month_label(first_later)}"}

    people = both_months_cohort(data["staff"], cfg, earlier, month)["accountant_id"]
    cloud = data["cloud"][data["cloud"]["date"] >= cfg["time"]["cloud_start"]]
    result = {"available": True, "earlier": earlier, "later": month, "cohort_size": len(people)}
    for name, m in {"earlier": earlier, "later": month}.items():
        time = select_time(cloud, people, [m], cfg, include_queue=cfg["time"]["include_queue"])
        docs = select_documents(data["documents"], people, [m], cfg, cfg["documents"]["scope"])
        result[f"{name}_minutes"] = time["minutes_raw"].sum()
        result[f"{name}_docs"] = len(docs)
        result[f"{name}_min_per_doc"] = result[f"{name}_minutes"] / len(docs)
    result["reduction"] = reduction(result["earlier_min_per_doc"], result["later_min_per_doc"])
    return result


# ---------------------------------------------------------------------------
# 11. Page 1 helpers: trend, plain-language sentences, workload panel, checks
# ---------------------------------------------------------------------------

def available_months(data, cfg):
    """Months that can be reported: the contract month and every later month with Cloud entries."""
    later = sorted(m for m in set(data["cloud"]["month"]) if m > cfg["contract_month"])
    return [cfg["contract_month"]] + later


def trend(data, cfg, month):
    """Minutes per document by month on the proposed measure, for the Page 1 trend chart.

    v3 in baseline months, Cloud rounded up to 15 min afterwards; stable cohort of the selected month.
    Raw Cloud minutes are deliberately not included: next to the v3 baseline they invite the
    raw-vs-rounded comparison that overstated the slide. They belong only in the operations view.
    """
    options = measure_options(cfg)
    people = stable_cohort(data["staff"], cfg, month)["accountant_id"]
    minutes_col = "minutes_grid" if options["stopwatch"] == "grid" else "minutes_raw"
    first_cloud_month = cfg["time"]["cloud_start"][:7]
    months = cfg["baseline_months"] + [m for m in available_months(data, cfg) if m <= month]
    baseline = kpi_by_office(data, cfg, month).loc["Group", "baseline_min_per_doc"]

    rows = []
    for m in months:
        time = select_time(data["timesheets"], people, [m], cfg, options["include_queue"])
        docs = len(select_documents(data["documents"], people, [m], cfg, options["doc_scope"]))
        on_cloud = m >= first_cloud_month
        rows.append({
            "month": m,
            "source": "Cloud, rounded up to 15 min" if on_cloud else "v3",
            "documents": docs,
            "proposed_min_per_doc": time[minutes_col].sum() / docs,
            "baseline_min_per_doc": baseline,
        })
    return pd.DataFrame(rows)


def target_label(cfg, month):
    """Label of the 30% line: the contract target in the contract month, a reference afterwards."""
    if month == cfg["contract_month"]:
        return cfg["target"]["label"]
    return f"contract target, {month_label(cfg['contract_month'])} only"


def headline_sentence(reduction_value, target, contract_month=None):
    """One plain-language sentence on the headline, e.g. 'about 12% lower ... Below the 30% target.'

    The target is compared only in the contract month. For any other month pass contract_month
    ('2026-09'): the sentence then says the target applied to that month, without comparing.
    """
    whole = round(abs(reduction_value) * 100)
    direction = "lower" if reduction_value >= 0 else "higher"
    first = f"Recorded time per document is about {whole}% {direction} than in summer."
    if contract_month is not None:
        second = f"The {target:.0%} contract target applied to {month_label(contract_month)}."
    elif reduction_value >= target:
        second = f"At or above the {target:.0%} target."
    else:
        second = f"Below the {target:.0%} target."
    return f"{first} {second}"


def cohort_label(cohort_size):
    """Population label for cohort figures, e.g. '38 accountants'."""
    return f"{cohort_size} accountants"


ALL_STAFF = "all staff"

WORKLOAD_POPULATION_NOTE = (
    "Overtime comes from payroll and covers all staff, including team leads and payroll "
    "specialists; documents and document hours cover only the accountants in the KPI cohort, "
    "so the two are never divided into each other."
)


def workload_panel(work, cfg, month, cohort_size):
    """Per office: the month's documents, document hours and overtime, and change vs summer average.

    Every column name carries its population. No ratio mixes the two populations.
    """
    who = cohort_label(cohort_size)
    columns = {
        "documents": f"Documents ({who})",
        "document_hours_grid": f"Document hours ({who})",
        "overtime_h": f"Overtime hours ({ALL_STAFF})",
    }
    rows = []
    for office in list(cfg["offices"]) + ["Group"]:
        this_month = work[(work["office"] == office) & (work["month"] == month)].iloc[0]
        row = {"office": office}
        for column, label in columns.items():
            row[label] = this_month[column]
            row[f"{label}: change vs summer avg"] = change_vs_baseline(work, cfg, month, column, office)
        rows.append(row)
    return pd.DataFrame(rows).set_index("office")


def describe_change(change):
    """+0.23 -> 'rose 23%', -0.05 -> 'fell 5%'."""
    return f"{'rose' if change >= 0 else 'fell'} {abs(change):.0%}"


def workload_sentence(panel, cohort_size):
    """Explains 'time per document fell but higher volume more than offset it', naming the population in every clause."""
    who = cohort_label(cohort_size)
    group = panel.loc["Group"]
    docs = group[f"Documents ({who}): change vs summer avg"]
    hours = group[f"Document hours ({who}): change vs summer avg"]
    overtime = group[f"Overtime hours ({ALL_STAFF}): change vs summer avg"]
    text = (f"For the {who}, documents {describe_change(docs)} and document hours "
            f"{describe_change(hours)} vs the summer average")
    if docs > hours > 0:
        text += ": average recorded time per document fell, but higher volume more than offset the improvement."
    else:
        text += "."
    text += f" Separately, overtime for {ALL_STAFF} (payroll) {describe_change(overtime)} vs the summer average."
    return text


PAYROLL_DIFFERENCE_LINE = (
    "Ivo's number divides all staff's paid hours by only the incoming invoices a person touched; "
    "the corrected number divides the cohort's paid hours by all documents they own, "
    "including bank lines and auto-posted e-invoices."
)


def payroll_view(ivo):
    """Ivo's original payroll number (I0) next to the corrected payroll per document (I3)."""
    steps = ivo.set_index("step")
    columns = ["description", "baseline_min_per_doc", "month_min_per_doc", "reduction"]
    return {
        "original": steps.loc["I0", columns].to_dict(),
        "corrected": steps.loc["I3", columns].to_dict(),
        "why_different": PAYROLL_DIFFERENCE_LINE,
    }


def count_by_month(months):
    """['2026-08', '2026-08', '2026-09'] -> '2 in August 2026, 1 in September 2026'."""
    counts = months.value_counts().sort_index()
    return ", ".join(f"{n} in {month_label(m)}" for m, n in counts.items())


def office_notes(offices, cfg):
    """One sentence for each office whose reduction is below the configured level (Group excluded)."""
    notes = []
    for code, name in cfg["offices"].items():
        value = offices.loc[code, "reduction"]
        if value >= cfg["page1"]["low_reduction_note_below"]:
            continue
        if value >= 0:
            what = "shows almost no reduction"
        else:
            what = "shows more time per document than in summer"
        notes.append(f"{name} {what}. See 'Where Mira needs a human'.")
    return notes


def new_task_codes(data, month):
    """(codes not in task_codes.csv, codes used for the first time in the month), on all timesheets."""
    ts = data["timesheets"]
    used = set(ts["task_code"])
    unknown = sorted(used - set(data["task_codes"]["code"]))
    before = set(ts.loc[ts["month"] < month, "task_code"])
    first_used = sorted(set(ts.loc[ts["month"] == month, "task_code"]) - before)
    return unknown, first_used


def code_names(codes, data):
    """[219, 402] -> '219 (Mira queue), 402 (Training)', names from task_codes.csv."""
    names = dict(zip(data["task_codes"]["code"], data["task_codes"]["name_en"]))
    return ", ".join(f"{code} ({names.get(code, 'not in task_codes.csv')})" for code in codes)


def operations_sentence(ops):
    """Plain sentence for the month-over-month operations view."""
    if not ops["available"]:
        return f"Month-over-month operations view: {ops['message']}."
    direction = "lower" if ops["reduction"] >= 0 else "higher"
    return (f"Month over month ({month_label(ops['later'])} vs {month_label(ops['earlier'])}, Cloud only, "
            f"{ops['cohort_size']} accountants employed in both months): "
            f"{ops['earlier_min_per_doc']:.2f} → {ops['later_min_per_doc']:.2f} min per document, "
            f"{abs(ops['reduction']):.1%} {direction}.")


def data_checks(data, cfg, month):
    """Data checks for the banner and Page 3: list of {check, status, count, message, what_to_do}.

    Only the 5.9 checks that were built; the cut ones are listed in CUT_CHECKS.
    """
    checks = []
    flagged = coverage(data, cfg, month)
    flagged = flagged[flagged["flagged"]]
    checks.append({
        "check": "Coverage",
        "status": "warning" if len(flagged) else "ok",
        "count": len(flagged),
        "message": (f"{len(flagged)} cohort person-months ({count_by_month(flagged['month'])}) have no "
                    f"time entries or logged hours below {cfg['checks']['coverage_min_share']:.0%} of paid hours."),
        "what_to_do": "Ask the office lead whether time was logged elsewhere or not at all. The KPI only "
                      "sees recorded time; no cause is guessed here.",
    })
    unknown, first_used = new_task_codes(data, month)
    checks.append({
        "check": "New task codes",
        "status": "warning" if unknown or first_used else "ok",
        "count": len(unknown) + len(first_used),
        "message": (f"Codes not in task_codes.csv: {code_names(unknown, data) or 'none'}. "
                    f"Codes used for the first time in {month_label(month)}: "
                    f"{code_names(first_used, data) or 'none'}."),
        "what_to_do": "Confirm with IT what each new code is for and whether it is document work; if so, "
                      "agree in writing before adding it to time.doc_codes in config.yaml.",
    })
    low = review_list_low_confidence_einvoices(mira_documents(data, cfg, month=month), cfg)
    checks.append({
        "check": "Low-confidence auto-posting",
        "status": "warning" if len(low) else "ok",
        "count": len(low),
        "message": (f"{len(low)} e-invoices were auto-posted below "
                    f"{cfg['quality']['auto_post_threshold']:.2f} confidence."),
        "what_to_do": "Have a reviewer check the list on 'Where Mira needs a human' (download button).",
    })
    return checks


CUT_CHECKS = [
    ("Grid entries in Cloud", "the share of Cloud entries that are exact multiples of 15 minutes rises above 20%"),
    ("Overlapping sources", "the same person and day appear in both v3 and Cloud outside the known Zagreb pilot"),
    ("Carry-over warning", "the share of a month's arrivals not posted in that month is well above the rolling "
                           "norm (the shares are computed and shown; only the automatic warning is cut)"),
    ("Possible duplicates", "queue notes mention duplicates, or the same client, type and timestamp appear "
                            "twice"),
]


def data_check_table(checks, restatement_list, fingerprints):
    """All built checks as one table for Page 3: the checks above, plus unmatched people,
    restatement and source fingerprints (BUILD_PLAN 5.9)."""
    rows = [dict(c) for c in checks]
    rows.insert(0, {
        "check": "Unmatched people", "status": "ok", "count": 0,
        "message": "Every Cloud email and v3 user code matches accountants.csv.",
        "what_to_do": "Nothing. An unmatched person is an error: the month cannot be published until an "
                      "updated accountants.csv is uploaded.",
    })
    months = sorted({c["month"] for c in restatement_list})
    rows.append({
        "check": "Restatement", "status": "warning" if months else "ok", "count": len(months),
        "message": (f"The current files change {len(restatement_list)} locked figures of "
                    f"{', '.join(month_label(m) for m in months)}." if months
                    else "The current files reproduce every published month."),
        "what_to_do": ("Compare old and new values (table at the top of the page) and agree with Loop "
                       "whether the published month is restated." if months else "Nothing."),
    })
    rows.append({
        "check": "Source fingerprints", "status": "info", "count": len(fingerprints),
        "message": "SHA-256 of each input file is listed below.",
        "what_to_do": "An auditor compares them with reported/YYYY-MM/fingerprints.json.",
    })
    return pd.DataFrame(rows)


def fingerprint_table(fingerprints, reported_dir):
    """SHA-256 of each input file in use, and whether it equals the copy locked with the latest published month."""
    month, inputs = last_published_inputs(reported_dir)
    locked = json.loads((Path(reported_dir) / month / "fingerprints.json").read_text()) if month else {}
    rows = []
    for name, digest in fingerprints.items():
        if name not in locked:
            same = "not locked"
        else:
            same = "same" if locked[name] == digest else "different"
        rows.append({"file": name, "sha256": digest, f"vs locked {month or '-'}": same})
    return pd.DataFrame(rows)


def safeguards(data, cfg, month):
    """The two proposed safeguards with the evidence behind them (counts, no e-invoice rate)."""
    threshold = cfg["quality"]["auto_post_threshold"]
    cohort = stable_cohort(data["staff"], cfg, month)["accountant_id"]
    scans = mira_documents(data, cfg, people=cohort, month=month)
    scans = scans[(scans["format"] == "pdf_scan") & (scans["mira_confidence"] >= threshold) & scans["reviewed"]]
    serbian = scans[scans["issuer_country"] == "RS"]
    others = scans[scans["issuer_country"] != "RS"]
    einvoices = mira_documents(data, cfg, month=month)
    einvoices = einvoices[einvoices["format"] == "einvoice_xml"]
    low = einvoices[einvoices["mira_confidence"] < threshold]
    high = einvoices[einvoices["mira_confidence"] >= threshold]
    return [
        {"safeguard": "On Serbian scans, ignore Mira's confidence and check amount, tax ID and VAT",
         "evidence": (f"Scans with Mira confidence {threshold:.2f} or higher, {len(cohort)} accountants: "
                      f"{int(serbian['corrected'].sum())} of {len(serbian)} Serbian scans were corrected "
                      f"({serbian['corrected'].mean():.0%}), against {int(others['corrected'].sum())} of "
                      f"{len(others)} scans from other countries ({others['corrected'].mean():.0%}). "
                      f"High confidence does not mean correct for Serbian scans."),
         "serbian_corrected": int(serbian["corrected"].sum()), "serbian_reviewed": len(serbian),
         "other_corrected": int(others["corrected"].sum()), "other_reviewed": len(others)},
        {"safeguard": f"No auto-posting of e-invoices below {threshold:.2f} confidence",
         "evidence": (f"E-invoices below {threshold:.2f}, all staff: {int(low['corrected'].sum())} were "
                      f"corrected by a person and {int(low['not_reviewed'].sum())} were posted without "
                      f"anyone opening them. At {threshold:.2f} or higher: {int(high['corrected'].sum())} "
                      f"corrected, {int(high['not_reviewed'].sum())} posted unopened. Counts only: every "
                      f"e-invoice Mira proposed was either corrected by a person or auto-posted without "
                      f"being opened; there is no 'opened and accepted' category, so a correction rate "
                      f"would be 100% by construction."),
         "low_corrected": int(low["corrected"].sum()), "low_not_reviewed": int(low["not_reviewed"].sum()),
         "high_corrected": int(high["corrected"].sum()), "high_not_reviewed": int(high["not_reviewed"].sum())},
    ]


CONFIG_MEANINGS = {
    "offices": "Offices in display order, with their names.",
    "cohort.roles": "Roles counted in the cohort (team leads and payroll staff are out).",
    "baseline_months": "The summer baseline months (contract clause 7.3).",
    "contract_month": "The month the contract measures; the 30% line is the target only for this month.",
    "time.cloud_start": "Cloud go-live. Cloud entries before this date are ignored (v3 is the record for August).",
    "time.doc_codes": "Task codes counted as document work.",
    "time.queue_code": "Code 219, the Mira queue.",
    "time.include_queue": "Count code 219 as document work (false reproduces Tilen's method).",
    "time.stopwatch": "grid = round each Cloud entry up to 15 minutes, like v3; raw = minutes as logged.",
    "time.grid_minutes": "Size of the rounding step for Cloud entries.",
    "documents.types": "Document types counted (Mira's scope).",
    "documents.scope": "all = every posted document, incl. auto-posted e-invoices; human_touch = without them.",
    "pilot.office": "Office of the Klokan Cloud pilot.",
    "pilot.start": "First day of the pilot (both apps in use).",
    "pilot.end": "Last day of the pilot used for calibration.",
    "scenarios.fixed_offset_minutes": "Minutes subtracted per v3 entry in the fixed-offset scenario.",
    "scenarios.queue_filters": "The three definitions of queue time in the scenario grid.",
    "cross_checks.invoice_codes": "Codes treated as invoice work in the summer-mix cross-check.",
    "cross_checks.bank_codes": "Codes treated as bank work in the summer-mix cross-check.",
    "cross_checks.short_baseline_months": "Baseline months in the June-July cross-check.",
    "page1.low_reduction_note_below": "Offices with a reduction below this get a note on Page 1.",
    "target.value": "The contract target reduction.",
    "target.label": "Label of the target line.",
    "quality.confidence_bands": "Limits of Mira's confidence bands.",
    "quality.auto_post_threshold": "Confidence below which an auto-posted e-invoice is flagged.",
    "checks.grid_share_max": "Reserved for the grid-entries check (not built in this version).",
    "checks.coverage_min_share": "Warn if a person's logged hours are below this share of paid hours.",
    "checks.timesheet_end_max_working_days": "Reject an upload whose Cloud export ends more than this many "
                                             "working days before the month's last working day.",
    "checks.carry_over_margin": "Reserved for the carry-over warning (not built in this version).",
}


def config_table(cfg, prefix=""):
    """Every setting in config.yaml as rows: setting, value, meaning."""
    rows = []
    for key, value in cfg.items():
        name = f"{prefix}{key}"
        if isinstance(value, dict) and name != "offices":
            rows += config_table(value, prefix=f"{name}.").to_dict("records")
            continue
        shown = ", ".join(f"{k} = {v}" for k, v in value.items()) if isinstance(value, dict) else value
        if isinstance(shown, list):
            shown = ", ".join(str(v) for v in shown)
        rows.append({"setting": name, "value": str(shown), "meaning": CONFIG_MEANINGS.get(name, "")})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 12. Monthly update: validation, publishing (month locking), restatements
# ---------------------------------------------------------------------------

REQUIRED_COLUMNS = {
    "timesheets_v3.csv": ["entry_id", "accountant_id", "office", "client_id", "task_code", "date", "hours", "note"],
    "timesheets_cloud.csv": ["entry_id", "user_email", "office", "client_id", "task_code", "started_at",
                             "duration_sec", "note"],
    "documents.csv": ["doc_id", "client_id", "office", "owner_id", "doc_type", "format", "issuer_country",
                      "received_at", "processed_by", "mira_confidence", "posted_at"],
    "accountants.csv": ["accountant_id", "name", "email", "office", "role", "fte", "start_date", "end_date"],
    "task_codes.csv": ["code", "group", "name_local", "name_en", "valid_from", "valid_to", "owner"],
    "payroll_paid_hours.csv": ["accountant_id", "month", "contracted_h", "paid_h"],
}

UPLOAD_REQUIRED = ["timesheets_cloud.csv", "documents.csv", "payroll_paid_hours.csv"]
UPLOAD_OPTIONAL = ["accountants.csv", "task_codes.csv"]


def read_header(path):
    """Column names of a CSV file (v3 uses ';' and a BOM)."""
    if path.name == "timesheets_v3.csv":
        return list(pd.read_csv(path, sep=";", encoding="utf-8-sig", nrows=0).columns)
    return list(pd.read_csv(path, encoding="utf-8-sig", nrows=0).columns)


def check_columns(data_dir):
    """Errors for missing files and missing or renamed columns."""
    errors = []
    for name, columns in REQUIRED_COLUMNS.items():
        path = Path(data_dir) / name
        if not path.exists():
            errors.append(f"{name}: file is missing.")
            continue
        missing = [c for c in columns if c not in read_header(path)]
        if missing:
            errors.append(f"{name}: missing or renamed columns: {', '.join(missing)}.")
    return errors


def check_content(data):
    """Errors that block publication: duplicate IDs, unknown people, unparseable values."""
    errors = []
    for name, table, column in [("timesheets_v3.csv", data["v3"], "entry_id"),
                                ("timesheets_cloud.csv", data["cloud"], "entry_id"),
                                ("documents.csv", data["documents"], "doc_id")]:
        duplicates = sorted(table.loc[table[column].duplicated(), column].unique())
        if duplicates:
            errors.append(f"{name}: duplicate {column}: {', '.join(duplicates[:10])}.")
    payroll_keys = data["payroll"][["accountant_id", "month"]]
    repeated = payroll_keys[payroll_keys.duplicated()].drop_duplicates()
    if len(repeated):
        listed = ", ".join(f"{p} {m}" for p, m in repeated.head(10).itertuples(index=False))
        errors.append(f"payroll_paid_hours.csv: duplicate rows for (accountant_id, month): {listed}.")
    staff = set(data["staff"]["accountant_id"])
    for name, ids in [("documents.csv (owner_id)", data["documents"]["owner_id"]),
                      ("payroll_paid_hours.csv", data["payroll"]["accountant_id"])]:
        unknown = sorted(set(ids) - staff)
        if unknown:
            errors.append(f"{name}: people not in accountants.csv: {', '.join(unknown)}.")
    docs = data["documents"]
    bad_dates = (~docs["received_at"].str.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$", na=False)).sum()
    bad_dates += (~docs["posted_at"].dropna().str.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")).sum()
    if bad_dates:
        errors.append(f"documents.csv: {bad_dates} dates could not be parsed (expected YYYY-MM-DD HH:MM).")
    payroll = data["payroll"]
    hours = payroll[["contracted_h", "paid_h"]].apply(pd.to_numeric, errors="coerce")
    if not payroll["month"].str.match(r"^\d{4}-\d{2}$").all() or hours.isna().any().any():
        errors.append("payroll_paid_hours.csv: months must be YYYY-MM and hours must be numbers.")
    return errors


def months_between(first, last):
    """['2026-06', ..., '2026-09'] from first to last, inclusive."""
    return [p.strftime("%Y-%m") for p in pd.period_range(first, last, freq="M")]


def loaded_month(data):
    """The month an upload delivers: the latest month in the payroll file."""
    return data["payroll"]["month"].max()


def check_periods(data, cfg):
    """Errors when the files do not all cover the same period, up to the loaded month."""
    month = loaded_month(data)
    errors = []
    if month < cfg["contract_month"]:
        errors.append(f"Payroll ends in {month}, before the first reported month {cfg['contract_month']}.")
        return errors
    expected = {
        "payroll_paid_hours.csv": (set(data["payroll"]["month"]),
                                   months_between(cfg["baseline_months"][0], month)),
        "documents.csv (posted_at)": (set(data["documents"]["month"].dropna()),
                                      months_between(cfg["baseline_months"][0], month)),
        "timesheets_cloud.csv": (set(data["cloud"]["month"]),
                                 months_between(cfg["time"]["cloud_start"][:7], month)),
    }
    for name, (present, needed) in expected.items():
        missing = [m for m in needed if m not in present]
        later = sorted(m for m in present if m > month)
        if missing:
            errors.append(f"{name}: no data for {', '.join(missing)} (the files end in {month}).")
        if later:
            errors.append(f"{name}: has data after {month} ({', '.join(later)}), "
                          f"but payroll ends in {month}. Files are from inconsistent periods.")
    return errors


def check_completeness(data, cfg):
    """Errors when the Cloud export for the loaded month stops before the month does.

    Working days are Monday to Friday (no holiday calendar). The export is incomplete if its last
    entry is more than checks.timesheet_end_max_working_days working days before the month's last
    working day, or before the last document posted in that month.
    """
    month = loaded_month(data)
    max_days = cfg["checks"].get("timesheet_end_max_working_days", 2)
    cloud_days = data["cloud"].loc[data["cloud"]["month"] == month, "date"]
    if cloud_days.empty:
        return []                       # check_periods already reports a missing month
    last_entry = cloud_days.max()
    month_end = (pd.Period(month, freq="M").end_time).strftime("%Y-%m-%d")
    last_working_day = str(np.busday_offset(month_end, 0, roll="backward"))
    posted = data["documents"].loc[data["documents"]["month"] == month, "posted_at"]
    last_posted = posted.str[:10].max() if not posted.empty else None
    errors = []
    short_by = int(np.busday_count(last_entry, last_working_day))
    if short_by > max_days:
        errors.append(f"timesheets_cloud.csv ends on {last_entry}, {short_by} working days before the last "
                      f"working day of {month_label(month)} ({last_working_day}). The export looks "
                      f"incomplete; export the full month and upload again.")
    if last_posted is not None and last_entry < last_posted:
        errors.append(f"timesheets_cloud.csv ends on {last_entry}, before the last document posted in "
                      f"{month_label(month)} ({last_posted}). The export looks incomplete; export the "
                      f"full month and upload again.")
    return errors


def validate_inputs(data_dir, cfg):
    """Validate one folder of input files.

    Returns {"errors": [...], "warnings": [...], "month": loaded month or None, "data": loaded data or None}.
    Errors block publication; warnings do not.
    """
    result = {"errors": check_columns(data_dir), "warnings": [], "month": None, "data": None}
    if result["errors"]:
        return result
    try:
        data = load_all(data_dir, cfg)
    except (DataError, ValueError) as problem:
        result["errors"].append(str(problem))
        return result
    result["errors"] += check_content(data) + check_periods(data, cfg)
    if not result["errors"]:
        result["errors"] += check_completeness(data, cfg)
    if result["errors"]:
        return result
    result["month"] = loaded_month(data)
    result["data"] = data
    result["warnings"] = [c for c in data_checks(data, cfg, result["month"]) if c["status"] != "ok"]
    return result


def published_months(reported_dir):
    """Months already published (one folder per month in reported/)."""
    reported_dir = Path(reported_dir)
    if not reported_dir.exists():
        return []
    return sorted(p.name for p in reported_dir.iterdir() if (p / "results.json").exists())


def last_published_inputs(reported_dir):
    """(month, inputs folder) of the latest published month, or (None, None) if nothing is published."""
    months = published_months(reported_dir)
    if not months:
        return None, None
    return months[-1], Path(reported_dir) / months[-1] / "inputs"


def git_commit():
    """Current git commit of the engine, or None outside a git checkout."""
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent,
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def publish_month(data_dir, cfg, config_path, reported_dir, month):
    """Lock a month: copy inputs, fingerprints, config, engine version and results to reported/YYYY-MM/."""
    folder = Path(reported_dir) / month
    if folder.exists():
        raise DataError(f"{month} is already published in {folder}; a published month is never overwritten.")
    data = load_all(data_dir, cfg)
    results = compute_all(data, cfg, month)
    (folder / "inputs").mkdir(parents=True)
    for name in INPUT_FILES:
        shutil.copy2(Path(data_dir) / name, folder / "inputs" / name)
    shutil.copy2(config_path, folder / "config.yaml")
    fingerprints = file_fingerprints(folder / "inputs")
    (folder / "fingerprints.json").write_text(json.dumps(fingerprints, indent=2), encoding="utf-8")
    manifest = {"month": month, "engine_version": ENGINE_VERSION, "git_commit": git_commit(),
                "published_at": pd.Timestamp.now().isoformat(timespec="seconds")}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    payload = dict(results, input_fingerprints=fingerprints)
    (folder / "results.json").write_text(json.dumps(to_jsonable(payload), indent=2, ensure_ascii=False),
                                         encoding="utf-8")
    return results


LOCKED_HEADLINE = ["reduction", "range_low", "range_high", "baseline_min_per_doc", "month_min_per_doc",
                   "cohort_size"]
LOCKED_OFFICE = ["reduction", "baseline_minutes", "baseline_docs", "month_minutes", "month_docs"]


def locked_figures(results_json):
    """The figures compared for restatements, as a flat dict {name: value}, from JSON-form results."""
    figures = {f"Headline {k}": results_json["headline"][k] for k in LOCKED_HEADLINE}
    for row in results_json["offices"]:
        for k in LOCKED_OFFICE:
            figures[f"{row['office']} {k}"] = row[k]
    for bridge in ["tilen_bridge", "ivo_bridge"]:
        for row in results_json[bridge]:
            figures[f"Bridge {row['step']} reduction"] = row["reduction"]
    return figures


def locked_results(data, cfg, month):
    """Only the results that locked_figures compares (headline, offices, both bridges), JSON form.

    Kept separate from compute_all so a locked month can be rerun with the config archived with it,
    even after later stages add settings that only other results need.
    """
    offices = kpi_by_office(data, cfg, month)
    grid = scenario_grid(data, cfg, month)
    headline = {
        "reduction": offices.loc["Group", "reduction"],
        "range_low": grid.min().min(),
        "range_high": grid.max().max(),
        "baseline_min_per_doc": offices.loc["Group", "baseline_min_per_doc"],
        "month_min_per_doc": offices.loc["Group", "month_min_per_doc"],
        "cohort_size": len(stable_cohort(data["staff"], cfg, month)),
    }
    return to_jsonable({"headline": headline, "offices": offices,
                        "tilen_bridge": tilen_bridge(data, cfg, month),
                        "ivo_bridge": ivo_bridge(data, cfg, month)})


def restatements(data, cfg, reported_dir, tolerance=1e-9):
    """Compare every published month with a recomputation from the current files.

    Returns a list of {month, figure, published, recomputed} for every figure that changed.
    """
    changes = []
    for month in published_months(reported_dir):
        published = json.loads((Path(reported_dir) / month / "results.json").read_text(encoding="utf-8"))
        old, new = locked_figures(published), locked_figures(locked_results(data, cfg, month))
        for figure in old:
            if abs((old[figure] or 0) - (new.get(figure) or 0)) > tolerance:
                changes.append({"month": month, "figure": figure,
                                "published": old[figure], "recomputed": new.get(figure)})
    return changes


def process_upload(uploads, data_dir, reported_dir, cfg, config_path):
    """The "Update monthly data" flow.

    uploads: {file name: bytes}. Required: Cloud export, documents register, payroll; optional:
    accountants.csv, task_codes.csv. Files not uploaded (v3, and the optional ones) are kept from
    data_dir. The files are validated in a staging folder; data_dir and reported/ are only changed
    when there are no errors. Returns {published, month, errors, warnings, restatements}.
    """
    outcome = {"published": False, "month": None, "errors": [], "warnings": [], "restatements": []}
    unknown = sorted(set(uploads) - set(UPLOAD_REQUIRED + UPLOAD_OPTIONAL))
    missing = [name for name in UPLOAD_REQUIRED if name not in uploads]
    if unknown:
        outcome["errors"].append(f"Unexpected file names: {', '.join(unknown)}.")
    if missing:
        outcome["errors"].append(f"Required files not uploaded: {', '.join(missing)}.")
    if outcome["errors"]:
        return outcome

    with tempfile.TemporaryDirectory() as staging:
        staging = Path(staging)
        for name in INPUT_FILES:
            if name in uploads:
                (staging / name).write_bytes(uploads[name])
            else:
                shutil.copy2(Path(data_dir) / name, staging / name)
        check = validate_inputs(staging, cfg)
        outcome["errors"], outcome["warnings"], outcome["month"] = check["errors"], check["warnings"], check["month"]
        if not outcome["errors"] and check["month"] in published_months(reported_dir):
            outcome["errors"].append(f"{month_label(check['month'])} is already published. "
                                     f"Upload the next month's export.")
        if outcome["errors"]:
            return outcome
        outcome["restatements"] = restatements(check["data"], cfg, reported_dir)
        for name in uploads:
            shutil.copy2(staging / name, Path(data_dir) / name)
    publish_month(data_dir, cfg, config_path, reported_dir, outcome["month"])
    outcome["published"] = True
    return outcome


# ---------------------------------------------------------------------------
# 13. Everything together + command line
# ---------------------------------------------------------------------------

def compute_all(data, cfg, month=None):
    """All results for one month as a dict of DataFrames and values."""
    month = month or cfg["contract_month"]
    cohort = stable_cohort(data["staff"], cfg, month)
    pairs = pilot_pairs(data, cfg)
    gap, gap_pairs = pilot_mean_gap(pairs, cfg, cohort["accountant_id"])
    offices = kpi_by_office(data, cfg, month)
    grid = scenario_grid(data, cfg, month)
    work = workload(data, cfg, month)
    mira_docs = mira_documents(data, cfg, month=month)
    mira_docs_cohort = mira_documents(data, cfg, people=cohort["accountant_id"], month=month)
    ivo = ivo_bridge(data, cfg, month)
    panel = workload_panel(work, cfg, month, len(cohort))
    reduction_value = offices.loc["Group", "reduction"]
    return {
        "month": month,
        "engine_version": ENGINE_VERSION,
        "headline": {
            "reduction": reduction_value,
            "range_low": grid.min().min(),
            "range_high": grid.max().max(),
            "baseline_min_per_doc": offices.loc["Group", "baseline_min_per_doc"],
            "month_min_per_doc": offices.loc["Group", "month_min_per_doc"],
            "target": cfg["target"]["value"],
            "target_label": target_label(cfg, month),
            "is_contract_month": month == cfg["contract_month"],
            "cohort_size": len(cohort),
            "scenarios": int(grid.size),
            "sentence": headline_sentence(reduction_value, cfg["target"]["value"],
                                          None if month == cfg["contract_month"] else cfg["contract_month"]),
        },
        "available_months": available_months(data, cfg),
        "trend": trend(data, cfg, month),
        "offices": offices,
        "office_notes": office_notes(offices, cfg),
        "tilen_bridge": tilen_bridge(data, cfg, month),
        "ivo_bridge": ivo,
        "payroll_view": payroll_view(ivo),
        "scenario_grid": grid,
        "cross_checks": cross_checks(data, cfg, month),
        "pilot_calibration": pilot_calibration(pairs, cfg),
        "pilot_mean_gap": {"minutes": gap, "pairs": gap_pairs},
        "workload": work,
        "workload_panel": panel,
        "workload_sentence": workload_sentence(panel, len(cohort)),
        "workload_population_note": WORKLOAD_POPULATION_NOTE,
        "volume": {
            "documents_change": change_vs_baseline(work, cfg, month, "documents"),
            "document_hours_change": change_vs_baseline(work, cfg, month, "document_hours_grid"),
        },
        "quality_segments": quality_segments(mira_docs, by=("format", "issuer_country", "owner_office", "confidence_band")),
        "quality_all_staff": quality_segments(mira_docs),
        "quality_cohort": quality_segments(mira_docs_cohort),
        "quality_by_office": quality_segments(mira_docs, by=("owner_office", "format")),
        "safeguards": safeguards(data, cfg, month),
        "review_serbian_scans": review_list_serbian_scans(mira_docs, cfg),
        "review_serbian_scans_cohort_owned": int(review_list_serbian_scans(mira_docs, cfg)["owner_id"]
                                                 .isin(cohort["accountant_id"]).sum()),
        "review_low_confidence_einvoices": review_list_low_confidence_einvoices(mira_docs, cfg),
        "coverage": coverage(data, cfg, month),
        "carry_over": carry_over(data, cfg),
        "operations": operations_comparison(data, cfg, month),
        "operations_sentence": operations_sentence(operations_comparison(data, cfg, month)),
        "data_checks": data_checks(data, cfg, month),
    }


def to_jsonable(value):
    """Convert DataFrames and numpy values to plain JSON types (NaN -> null)."""
    if isinstance(value, pd.DataFrame):
        frame = value.reset_index() if value.index.name or not isinstance(value.index, pd.RangeIndex) else value
        frame = frame.astype(object).where(frame.notna(), None)
        return [to_jsonable(row) for row in frame.to_dict(orient="records")]
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return None if np.isnan(value) else float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    return value


def export_files(results, fingerprints):
    """All results as files: {'results.json': bytes, '<table>.csv': bytes, ...}."""
    payload = dict(results, input_fingerprints=fingerprints)
    files = {"results.json": json.dumps(to_jsonable(payload), indent=2, ensure_ascii=False).encode("utf-8")}
    for name, value in results.items():
        if isinstance(value, pd.DataFrame):
            keep_index = not isinstance(value.index, pd.RangeIndex)
            files[f"{name}.csv"] = value.to_csv(index=keep_index).encode("utf-8")
    return files


def csv_zip(files):
    """The CSV files of export_files packed into one zip (bytes)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            if name.endswith(".csv"):
                archive.writestr(name, content)
    return buffer.getvalue()


def write_outputs(results, fingerprints, out_dir):
    """Write results.json plus one CSV per table into out_dir."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, content in export_files(results, fingerprints).items():
        (out_dir / name).write_bytes(content)


def main(argv=None):
    """Command line: python kpi.py --data data/ --out out/ [--month YYYY-MM] [--publish]."""
    parser = argparse.ArgumentParser(description="Compute the Mira KPI from the raw exports.")
    parser.add_argument("--data", default="data", help="folder with the six input files")
    parser.add_argument("--out", default="out", help="folder for results.json and CSV tables")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--month", default=None, help="month to report, YYYY-MM (default: latest loaded month)")
    parser.add_argument("--publish", action="store_true", help="lock the loaded month in reported/YYYY-MM/")
    parser.add_argument("--reported", default="reported", help="folder with one locked folder per month")
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
    check = validate_inputs(args.data, cfg)
    if check["errors"]:
        raise SystemExit("Errors, nothing computed:\n- " + "\n- ".join(check["errors"]))
    data = check["data"]
    month = args.month or check["month"]
    results = compute_all(data, cfg, month)
    write_outputs(results, file_fingerprints(args.data), args.out)
    h = results["headline"]
    print(f"{month_label(month)}: reduction {h['reduction']:.2%} "
          f"(range {h['range_low']:.2%} to {h['range_high']:.2%}), cohort {h['cohort_size']}. "
          f"Results written to {Path(args.out)}")
    for warning in check["warnings"]:
        print(f"Warning – {warning['check']}: {warning['message']}")
    for change in restatements(data, cfg, args.reported):
        print(f"Restatement – {change['month']} {change['figure']}: "
              f"published {change['published']}, now {change['recomputed']}")
    if args.publish:
        publish_month(args.data, cfg, args.config, args.reported, check["month"])
        print(f"Published {month_label(check['month'])} to {Path(args.reported) / check['month']}")


if __name__ == "__main__":
    main()
