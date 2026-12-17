"""Stage 3: monthly update, validation, month locking (BUILD_PLAN 3, 5.10 and section 7:
"Lock check", "Synthetic October", "Clock change").

Every test works on a copy of data/ and reported/ in a temporary folder, so the
bundled files are never changed.
"""

import json
import shutil
from pathlib import Path

import pytest

import kpi
from tests.fixtures.october import build_october

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config.yaml"
SEPT, OCT = "2026-09", "2026-10"


@pytest.fixture(scope="module")
def cfg():
    return kpi.load_config(CONFIG)


@pytest.fixture
def workspace(tmp_path):
    """A copy of data/ and reported/ that a test may change."""
    shutil.copytree(ROOT / "data", tmp_path / "data")
    shutil.copytree(ROOT / "reported", tmp_path / "reported")
    return tmp_path


def folder_fingerprints(folder):
    """SHA-256 of every file below a folder, to prove it did not change."""
    return {str(p.relative_to(folder)): kpi.hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(folder).rglob("*")) if p.is_file()}


def upload(workspace, cfg, variant="ok", with_staff=False):
    files = build_october(workspace / "upload", variant, with_staff, data_dir=workspace / "data")
    return kpi.process_upload(files, workspace / "data", workspace / "reported", cfg, CONFIG)


# --- Lock check -------------------------------------------------------------------------

def test_lock_check_september_ships_complete(cfg):
    folder = ROOT / "reported" / SEPT
    for name in ["config.yaml", "fingerprints.json", "manifest.json", "results.json"]:
        assert (folder / name).exists(), name
    # the archived inputs are exactly the data room files, and the fingerprints say so
    fingerprints = json.loads((folder / "fingerprints.json").read_text())
    assert fingerprints == kpi.file_fingerprints(ROOT / "data")
    assert fingerprints == kpi.file_fingerprints(folder / "inputs")
    # the config and engine in force when the month was published (they may evolve later)
    assert kpi.load_config(folder / "config.yaml")["baseline_months"] == ["2026-06", "2026-07", "2026-08"]
    manifest = json.loads((folder / "manifest.json").read_text())
    assert manifest["month"] == SEPT and manifest["engine_version"] and manifest["git_commit"]
    results = json.loads((folder / "results.json").read_text())
    assert round(results["headline"]["reduction"] * 100, 2) == 11.79


def test_lock_check_auditor_rerun_from_archive():
    """Archived inputs + archived config reproduce every locked figure of September."""
    folder = ROOT / "reported" / SEPT
    archived_cfg = kpi.load_config(folder / "config.yaml")
    rerun = kpi.locked_results(kpi.load_all(folder / "inputs", archived_cfg), archived_cfg, SEPT)
    published = json.loads((folder / "results.json").read_text())
    assert kpi.locked_figures(rerun) == pytest.approx(kpi.locked_figures(published), abs=1e-12)


def test_lock_check_rerun_reproduces_without_restatement(cfg):
    data = kpi.load_all(ROOT / "reported" / SEPT / "inputs", cfg)
    assert kpi.restatements(data, cfg, ROOT / "reported") == []
    data = kpi.load_all(ROOT / "data", cfg)
    assert kpi.restatements(data, cfg, ROOT / "reported") == []


# --- Synthetic October ------------------------------------------------------------------

def test_october_publishes_and_leaves_september_unchanged(workspace, cfg):
    september_before = folder_fingerprints(workspace / "reported" / SEPT)
    outcome = upload(workspace, cfg, "ok")
    assert outcome["errors"] == []
    assert outcome["published"] and outcome["month"] == OCT
    assert outcome["restatements"] == []
    assert kpi.published_months(workspace / "reported") == [SEPT, OCT]
    assert folder_fingerprints(workspace / "reported" / SEPT) == september_before

    data = kpi.load_all(workspace / "data", cfg)
    # first October vs September operations comparison
    ops = kpi.operations_comparison(data, cfg, OCT)
    assert ops["available"] and (ops["earlier"], ops["later"]) == (SEPT, OCT)
    # September recomputed from the new files is still 11.79%
    assert round(kpi.group_reduction(data, cfg, SEPT) * 100, 2) == 11.79
    october = json.loads((workspace / "reported" / OCT / "results.json").read_text())
    assert october["month"] == OCT


def test_edit_to_september_triggers_restatement(workspace, cfg):
    september_before = folder_fingerprints(workspace / "reported" / SEPT)
    outcome = upload(workspace, cfg, "edit_september")
    assert outcome["published"]                      # a restatement is a warning, not an error
    changed = {c["figure"]: c for c in outcome["restatements"]}
    assert {c["month"] for c in outcome["restatements"]} == {SEPT}
    headline = changed["Headline reduction"]
    assert round(headline["published"] * 100, 2) == 11.79
    assert headline["recomputed"] < headline["published"]   # one extra hour in September
    assert folder_fingerprints(workspace / "reported" / SEPT) == september_before
    # the warning stays visible on later runs
    data = kpi.load_all(workspace / "data", cfg)
    assert kpi.restatements(data, cfg, workspace / "reported")


def test_missing_column_is_rejected_and_nothing_published(workspace, cfg):
    data_before = folder_fingerprints(workspace / "data")
    outcome = upload(workspace, cfg, "missing_column")
    assert not outcome["published"]
    assert any("duration_sec" in e for e in outcome["errors"])
    assert kpi.published_months(workspace / "reported") == [SEPT]
    assert folder_fingerprints(workspace / "data") == data_before     # no silent change


def test_new_hire_fails_until_staff_list_uploaded(workspace, cfg):
    outcome = upload(workspace, cfg, "new_hire")
    assert not outcome["published"]
    assert any("luka.horvat@bilancaplus.hr" in e for e in outcome["errors"])
    assert kpi.published_months(workspace / "reported") == [SEPT]

    outcome = upload(workspace, cfg, "new_hire", with_staff=True)
    assert outcome["errors"] == []
    assert outcome["published"] and outcome["month"] == OCT
    staff = kpi.load_accountants(workspace / "data" / "accountants.csv")
    assert "ZG15" in set(staff["accountant_id"])


def test_same_month_cannot_be_published_twice(workspace, cfg):
    """Uploading the same October files a second time is refused; October stays as first published."""
    files = build_october(workspace / "upload", "ok", data_dir=workspace / "data")
    first = kpi.process_upload(files, workspace / "data", workspace / "reported", cfg, CONFIG)
    assert first["published"]
    october_before = folder_fingerprints(workspace / "reported" / OCT)
    again = kpi.process_upload(files, workspace / "data", workspace / "reported", cfg, CONFIG)
    assert not again["published"]
    assert any("already published" in e for e in again["errors"])
    assert folder_fingerprints(workspace / "reported" / OCT) == october_before


# --- Clock change -------------------------------------------------------------------------

def test_october_fixture_clock_change(workspace, cfg):
    files = build_october(workspace / "upload", "ok", data_dir=workspace / "data")
    text = files["timesheets_cloud.csv"].decode()
    assert "2026-10-26T23:50:00+01:00" in text
    staff = kpi.load_accountants(workspace / "data" / "accountants.csv")
    cloud = kpi.load_cloud(workspace / "upload" / "timesheets_cloud.csv", staff)
    after_change = cloud[cloud["entry_id"].str.startswith("ko_") & (cloud["date"] >= "2026-10-25")]
    assert len(after_change) > 0
    raw = kpi.pd.read_csv(workspace / "upload" / "timesheets_cloud.csv", dtype=str).set_index("entry_id")
    assert raw.loc[after_change["entry_id"], "started_at"].str.endswith("+01:00").all()
    # the near-midnight entry keeps its local date (in UTC it would be 27 October)
    midnight = cloud.set_index("entry_id").loc["ko_midnight"]
    assert (midnight["date"], midnight["month"]) == ("2026-10-26", OCT)


# --- Other blocking errors ------------------------------------------------------------------

def test_inconsistent_periods_are_rejected(workspace, cfg):
    files = build_october(workspace / "upload", "ok", data_dir=workspace / "data")
    files["documents.csv"] = (workspace / "data" / "documents.csv").read_bytes()   # September register
    outcome = kpi.process_upload(files, workspace / "data", workspace / "reported", cfg, CONFIG)
    assert not outcome["published"]
    assert any("documents.csv" in e and "2026-10" in e for e in outcome["errors"])


def test_duplicate_entry_ids_are_rejected(workspace, cfg):
    files = build_october(workspace / "upload", "ok", data_dir=workspace / "data")
    lines = files["timesheets_cloud.csv"].decode().splitlines()
    files["timesheets_cloud.csv"] = ("\n".join(lines + [lines[1]]) + "\n").encode()
    outcome = kpi.process_upload(files, workspace / "data", workspace / "reported", cfg, CONFIG)
    assert not outcome["published"]
    assert any("duplicate entry_id" in e for e in outcome["errors"])


def test_missing_required_upload_is_rejected(workspace, cfg):
    files = build_october(workspace / "upload", "ok", data_dir=workspace / "data")
    del files["payroll_paid_hours.csv"]
    outcome = kpi.process_upload(files, workspace / "data", workspace / "reported", cfg, CONFIG)
    assert not outcome["published"]
    assert any("payroll_paid_hours.csv" in e for e in outcome["errors"])


# --- Review fixes: incomplete exports and payroll duplicates ------------------------------

def truncate_cloud(files, last_day):
    """Drop October Cloud entries dated after last_day (August and September stay)."""
    import io
    import pandas as pd
    cloud = pd.read_csv(io.BytesIO(files["timesheets_cloud.csv"]), dtype=str, keep_default_na=False)
    day = cloud["started_at"].str[:10]
    keep = (day < "2026-10-01") | (day <= last_day)
    files["timesheets_cloud.csv"] = cloud[keep].to_csv(index=False).encode()
    return files


def test_bundled_data_is_complete(cfg):
    data = kpi.load_all(ROOT / "data", cfg)
    assert kpi.check_completeness(data, cfg) == []


@pytest.mark.parametrize("last_day", ["2026-10-21", "2026-10-01"])
def test_truncated_october_timesheet_is_rejected(workspace, cfg, last_day):
    before = folder_fingerprints(workspace)
    files = truncate_cloud(build_october(workspace / "upload", "ok", data_dir=workspace / "data"), last_day)
    outcome = kpi.process_upload(files, workspace / "data", workspace / "reported", cfg, CONFIG)
    assert not outcome["published"]
    assert any(last_day in e and "2026-10-30" in e for e in outcome["errors"]), outcome["errors"]
    after = folder_fingerprints(workspace)
    assert {k: v for k, v in after.items() if not k.startswith("upload")} == \
           {k: v for k, v in before.items() if not k.startswith("upload")}


def test_duplicate_payroll_rows_are_rejected(workspace, cfg):
    files = build_october(workspace / "upload", "ok", data_dir=workspace / "data")
    lines = files["payroll_paid_hours.csv"].decode().splitlines()
    files["payroll_paid_hours.csv"] = ("\n".join(lines + [lines[-1]]) + "\n").encode()
    outcome = kpi.process_upload(files, workspace / "data", workspace / "reported", cfg, CONFIG)
    assert not outcome["published"]
    assert any("payroll_paid_hours.csv" in e and "duplicate" in e for e in outcome["errors"]), outcome["errors"]
