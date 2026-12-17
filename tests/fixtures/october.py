"""Synthetic October 2026 export, built deterministically from the bundled September data.

A real monthly upload is the *full* Cloud export, the full document register and the full
payroll file. To keep the fixture small, this module builds those files from data/ plus a
synthetic October:

- Cloud: every September entry repeated 30 days later (1 Sep -> 1 Oct, ...), with a +01:00
  offset from 25 October (clock change), plus one entry at 23:50+01:00 on 26 October.
- Documents: every document posted in September repeated 30 days later (new doc_ids).
- Payroll: September hours repeated for October.

Variants (BUILD_PLAN section 7, "Synthetic October"):
    ok              publishes October
    edit_september  also changes one September Cloud entry -> restatement warning
    missing_column  Cloud export without duration_sec -> rejected
    new_hire        October entries by a new hire's email -> rejected unless the updated
                    accountants.csv (with_staff=True) is uploaded with it

Command line, to try the upload in the app:
    python tests/fixtures/october.py --variant ok --out october_upload/
"""

import argparse
import io
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent.parent
SHIFT = pd.Timedelta(days=30)
CLOCK_CHANGE = "2026-10-25"
MIDNIGHT_ENTRY = {
    "entry_id": "ko_midnight", "user_email": "ana.novak@bilancaplus.hr", "office": "Zagreb",
    "client_id": "Z050", "task_code": 211, "started_at": "2026-10-26T23:50:00+01:00",
    "duration_sec": 1200, "note": "late posting",
}
NEW_HIRE = {
    "accountant_id": "ZG15", "name": "Luka Horvat", "email": "luka.horvat@bilancaplus.hr",
    "office": "ZG", "role": "accountant", "fte": "1.0", "start_date": "2026-10-01", "end_date": "",
}


def october_cloud(cloud):
    """September Cloud entries shifted to October, written with the local offset of the new date."""
    september = cloud[cloud["started_at"].str[:7] == "2026-09"].copy()
    local = pd.to_datetime(september["started_at"].str[:19]) + SHIFT
    offset = (local.dt.strftime("%Y-%m-%d") >= CLOCK_CHANGE).map({True: "+01:00", False: "+02:00"})
    september["started_at"] = local.dt.strftime("%Y-%m-%dT%H:%M:%S") + offset
    september["entry_id"] = "ko_" + september["entry_id"].str[3:]
    return pd.concat([september, pd.DataFrame([MIDNIGHT_ENTRY])], ignore_index=True)


def october_documents(docs):
    """Documents posted in September, repeated 30 days later with new IDs."""
    september = docs[docs["posted_at"].str[:7] == "2026-09"].copy()
    for column in ["received_at", "posted_at"]:
        september[column] = (pd.to_datetime(september[column]) + SHIFT).dt.strftime("%Y-%m-%d %H:%M")
    september["doc_id"] = "DO" + september["doc_id"].str[1:]
    return september


def build_october(out_dir, variant="ok", with_staff=False, data_dir=ROOT / "data"):
    """Write the upload files for one variant into out_dir and return {file name: bytes}."""
    data_dir, out_dir = Path(data_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cloud = pd.read_csv(data_dir / "timesheets_cloud.csv", dtype=str)
    docs = pd.read_csv(data_dir / "documents.csv", dtype=str)
    payroll = pd.read_csv(data_dir / "payroll_paid_hours.csv", dtype=str)

    new_cloud = pd.concat([cloud, october_cloud(cloud)], ignore_index=True)
    if variant == "edit_september":
        # a back-dated edit: one September document entry of a cohort accountant becomes one hour longer
        target = new_cloud.index[(new_cloud["started_at"].str[:7] == "2026-09")
                                 & (new_cloud["user_email"] == "ana.novak@bilancaplus.hr")
                                 & (new_cloud["task_code"] == "211")][0]
        new_cloud.loc[target, "duration_sec"] = str(int(new_cloud.loc[target, "duration_sec"]) + 3600)
    if variant == "missing_column":
        new_cloud = new_cloud.drop(columns=["duration_sec"])
    if variant == "new_hire":
        hire = dict(MIDNIGHT_ENTRY, entry_id="ko_newhire", user_email=NEW_HIRE["email"],
                    started_at="2026-10-05T09:00:00+02:00")
        new_cloud = pd.concat([new_cloud, pd.DataFrame([hire]).astype(str)], ignore_index=True)

    files = {
        "timesheets_cloud.csv": new_cloud,
        "documents.csv": pd.concat([docs, october_documents(docs)], ignore_index=True),
        "payroll_paid_hours.csv": pd.concat(
            [payroll, payroll[payroll["month"] == "2026-09"].assign(month="2026-10")], ignore_index=True),
    }
    if with_staff:
        staff = pd.read_csv(data_dir / "accountants.csv", dtype=str)
        files["accountants.csv"] = pd.concat([staff, pd.DataFrame([NEW_HIRE])], ignore_index=True)

    uploads = {}
    for name, table in files.items():
        buffer = io.StringIO()
        table.to_csv(buffer, index=False)
        uploads[name] = buffer.getvalue().encode("utf-8")
        (out_dir / name).write_bytes(uploads[name])
    return uploads


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--variant", default="ok", choices=["ok", "edit_september", "missing_column", "new_hire"])
    parser.add_argument("--with-staff", action="store_true", help="also write accountants.csv with the new hire")
    parser.add_argument("--out", default="october_upload")
    args = parser.parse_args()
    build_october(args.out, args.variant, args.with_staff)
    print(f"Wrote {args.variant} October upload files to {args.out}/")
