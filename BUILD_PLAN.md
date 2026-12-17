# Build plan: Mira monthly KPI tool for Bilanca Plus

**Status: frozen.** Reviewed and agreed by three independent runs (Claude main chat, Claude project, GPT-6.3 Astra). No further features before the first implementation.

## 1. Goal

Build something Bilanca Plus opens every month to see whether Mira is saving accountant time, where it struggles, and whether the number can be trusted. The KPI is shared by Bilanca and Loop, so the tool must be neutral, transparent and reproducible from Bilanca's own exports.

**Users**
- **Vesna (COO), primary:** opens it monthly. Needs three answers in plain language: is Mira saving time, where is it struggling, can I trust the number.
- **Ivo (controller) and the auditor:** must be able to rerun every number from the raw files and get the same result.
- **Dušan (Belgrade lead):** needs to know which documents Mira should not handle alone.
- **Loop:** sees the same numbers. Loop's internal decisions (the €120k fee) are not shown in the tool.

**Design principles**
1. Neutral: no selling, no fee language. Bad news (Belgrade) is shown plainly.
2. Reproducible: all numbers come from one deterministic Python module that anyone can run from the command line.
3. Transparent: every rule lives in a readable config file and a plain-language method document.
4. Honest about uncertainty: a range where there is one, not just a point.
5. Self-checking: automatic warnings when the input data looks wrong.
6. Local by default: data stays on the user's machine.

## 2. What we deliver (repo layout)

```
mira-kpi/
  kpi.py            calculation engine + command-line interface
  app.py            Streamlit app (all numbers come from kpi.py)
  config.yaml       every measurement rule in one place
  METHOD.md         the measurement method in plain language (the "spec")
  README.md         how to run it, in three commands
  requirements.txt  pandas, numpy, pyyaml, streamlit, plotly, pytest
  tests/test_kpi.py checks against the agreed numbers (section 7)
  tests/fixtures/   a small synthetic October export to test the monthly update path
  run.sh            one-command start (installs requirements, runs the app)
  data/             the 6 source files as received (fictional data)
  reported/         one locked folder per reported month (see 5.10)
```

**How it runs**
- App: `./run.sh` (one command; equivalent to `pip install -r requirements.txt` then `streamlit run app.py`)
- Numbers only: `python kpi.py --data data/ --out out/` writes `results.json` plus CSV tables
- Tests: `pytest`
- Optional: deploy to Streamlit Community Cloud for a shareable link (the data is fictional, so this is acceptable for the take-home; a real client would run it locally).

## 3. Inputs

Same files and formats as the data room, plus payroll:
- `timesheets_v3.csv` (`;`, UTF-8 BOM, decimal comma, dd.mm.yyyy, hours, v3 user code)
- `timesheets_cloud.csv` (ISO timestamps with offset, `duration_sec`, `user_email`)
- `documents.csv`, `accountants.csv`, `task_codes.csv`, `payroll_paid_hours.csv`

**Monthly update:** an **"Update monthly data"** button in the app. Vesna uploads the latest full Cloud export, documents register and payroll file, and optionally an updated `accountants.csv` and `task_codes.csv` (for new hires, leavers or new task codes); the app validates them, confirms which month was loaded, and recomputes everything. Replacing files in `data/` also works for technical users. The v3 file is fixed history.

**Validation: errors vs warnings.**
- **Errors block publication:** missing or renamed columns, unparseable dates or durations, duplicate entry IDs, people who cannot be mapped to the staff list, files from inconsistent periods. The app shows what is wrong and does not publish the month.
- **Warnings do not block:** unusual coverage, high carry-over, new task codes, grid-like entries, possible duplicates (see 5.9).
- **No silent fallback:** a failed upload never falls back to bundled data. The app keeps showing the last successfully published month, clearly labelled as such.

**Dates and time zones:** take the local date from the timestamp text as written (do not convert to UTC), because the offset changes from +02:00 to +01:00 in late October.

## 4. Measurement rules (config.yaml)

All of these are settings, not hard-coded, so the agreed method can change without code changes.

| Rule | Default | Notes |
|---|---|---|
| Cohort roles | accountant, senior_accountant | |
| Cohort, summer comparison (contract measure) | "stable people": employed through the whole baseline and the measured month | For September this gives the 38 people of Tilen's method. Because the cohort also filters the baseline, the baseline value (e.g. 8.26 min) can shift slightly by month; it is always shown next to each month's result |
| Cohort, month-over-month (operations view) | employed throughout both compared months | Lets new hires in. The app shows cohort size and who joined or left each month. (Rule check only, not displayed: September vs August would give 39 people and 8,052 documents; BG13 joined 17 Aug so is excluded) |
| Baseline months | 2026-06, 2026-07, 2026-08 | Contract baseline |
| Baseline time source | v3 only; ignore Cloud entries before 2026-09-01 | Zagreb pilot overlap, v3 is system of record for August |
| Document-work codes | 210 to 218 | |
| Queue code 219 | counted as document work | Setting allows excluding it to reproduce Tilen |
| Stopwatch alignment | round each Cloud entry up to 15 min when compared with the v3 baseline | Setting allows "raw" (Tilen) |
| Documents | cohort-owned incoming_invoice + bank_line, posted in the month, including auto-posted e-invoices | Setting allows human-touch only |
| Office | office of the person; documents follow their owner | |
| Threshold line | 30% | Labelled "September 2026 contract target (clause 7.3)". The contract measures September only; for later months it is shown as a historical reference unless both parties agree to extend it |

**Headline measure ("agreed measure", proposed):** recorded minutes on codes 210 to 219 per cohort-owned posted document, with Cloud entries rounded up to 15 minutes when compared with the v3 summer baseline. September result: **11.8%** (range 9.5 to 13.9% across the nine scenarios in section 5.4).

**Secondary measure, same stopwatch (operations view):** a month-over-month trend on Cloud data only (no rounding needed, both months on the same app). The first valid pair is **October vs September**: August exists in Cloud only for the Zagreb pilot, so a September vs August comparison would cross the two apps and is never shown. Until October is loaded, the view says "First comparison: October 2026". This becomes more useful each month and avoids depending on the v3 baseline.

The summer comparison stays the contract measure and is labelled as exposed to seasonality (the baseline is June to August; later months differ in volume and mix).

## 5. Calculation engine (kpi.py)

Plain functions, each returning a pandas DataFrame or dict. No randomness.

### 5.1 Load and normalise
- Parse both timesheet formats into one table: `person_id, office, client_id, task_code, date (local), minutes_raw, minutes_grid, source (v3/cloud)`.
- Map Cloud emails to person IDs through `accountants.csv`.
- Documents: parse dates; month by `posted_at`; flag `auto_posted = format == einvoice_xml and processed_by == mira`.

### 5.2 Core KPI per month and office
For each month and office (and group): cohort minutes (DOC, DOC+219; raw and grid), cohort documents (all, human-touch), minutes per document, reduction versus baseline. Group = pooled totals, never an average of office percentages.

### 5.3 September reconciliation (two bridges)
- **From Tilen:** T0 Tilen's method, T1 + code 219, T2 + 15-minute grid, T3 human-touch only (shown as a definition choice).
- **From Ivo:** I0 all staff paid hours / incoming invoices touched by a person, I1 cohort only, I2 bank lines back in, I3 auto-posted e-invoices back in, I4 to I5 replace paid time with recorded document time on one stopwatch (lands on T2).

### 5.4 Scenario grid (the range)
3 stopwatch treatments x 3 queue definitions:
- Stopwatch: subtract the Zagreb pilot mean gap per v3 entry; subtract 7.5 min per v3 entry; round Cloud up to 15 min.
- The pilot mean gap is computed in code from 5.8, not hard-coded. Pair rule: unique person + date + client + task keys on both sides, DOC codes, cohort people only (gives 8.2239 min; over all staff it would be 8.2527). The rule is written into METHOD.md.
- Queue: all 219 entries; entries with a note; entries whose note names Mira.

### 5.5 Cross-checks (shown, not in the headline range)
Pilot ratio scaling, summer document mix held fixed, June to July baseline, documents by arrival date, payroll per document (I3), payroll x document share of logged time.

### 5.6 Workload
Per office and month: paid hours, contracted hours, overtime, documents, document hours (grid). Explains "faster per document but more hours in total".

### 5.7 Quality segments (where Mira needs a human)
By format, issuer country, office and confidence band (< 0.80, 0.80 to 0.89, >= 0.90), three separate columns:
- **Reviewed:** documents a person saw (`mira+human`, plus `mira` on non-e-invoice formats).
- **Corrected:** `mira+human`. Correction rate = corrected / reviewed, computed only over reviewed documents.
- **Not reviewed:** auto-posted e-invoices (`einvoice_xml` + `mira`). Their error rate is unknown and is never shown as a correction rate.
- **E-invoices are counts only (corrected vs not reviewed), with no rate.** The data cannot mark an e-invoice that was opened and accepted (accepted ones are by definition auto-posted), so every reviewed e-invoice is corrected and a rate would be 100% by construction. The page says this in one line. Scans and bank lines keep their rates.

Review lists: unchanged high-confidence Serbian scans; e-invoices auto-posted below 0.90.

### 5.8 Zagreb pilot calibration
Match v3 and Cloud entries for 18 to 28 Aug by person, date, client, task (unique keys only). Report pairs, how many fit "v3 = Cloud rounded up to 15 min", and minutes on each side.

### 5.9 Data checks

Each check is either an **error** (blocks publication, see section 3) or a **warning** (shown, does not block).
| Check | Warning when |
|---|---|
| New task code | a code in the timesheets is not in task_codes.csv, or a new code appears in the month |
| Unmatched people (**error**) | an email or user code is not in accountants.csv; blocks publication until an updated staff list is uploaded |
| Grid entries in Cloud | share of Cloud entries that are exact multiples of 15 min rises above 20% |
| Overlapping sources | the same person and day appear in both v3 and Cloud outside the known Zagreb pilot window (18 to 28 Aug 2026, shown as "known pilot") |
| Coverage | a cohort person has no time entries in a month, or logged hours fall below 20% of paid hours (flags 7 of 152 person-months on the bundled data: 5 in August, 2 in September). The app reports the flag without guessing a cause |
| Carry-over | the share of a month's arrivals not booked in that month is well above the usual level (about 25%; June 27%, July 25%, August 25%, September 22%). Compared with the rolling norm, not a fixed threshold |
| Possible duplicates | queue notes mention duplicates (main signal); same client, type and timestamp appearing twice (weak signal, since documents.csv has no amount field) |
| Low-confidence auto-posting | any auto-posted e-invoice below 0.90 confidence |
| Source fingerprints | SHA-256 of each input file shown, so an auditor can confirm the same files were used |
| Restatement | a new export changes the result of a month already reported (see 5.10) |

### 5.10 Locking reported months
Once a month is published, store a folder `reported/YYYY-MM/` containing:
- copies of the original input files used,
- their SHA-256 fingerprints,
- the config.yaml in force,
- the engine version (kpi.py version string or git commit),
- the published results (`results.json`).

On every later run, recompute closed months from the new files; if a new export changes a closed month (for example back-dated or edited Cloud entries), show a restatement warning with old and new values. Because the original files are archived, the auditor can rerun September later from exactly the same inputs and get 11.8%. Kept deliberately simple: one folder per month, no version-history system.

## 6. The app (app.py), four pages

### Page 1: This month (front page, for Vesna)
- Month selector.
- Headline: reduction on the agreed measure, range below it, 30% reference line, one plain-language sentence ("Recorded time per document is about 12% lower than in summer. Below the 30% target.").
- Trend chart: minutes per document by month on the agreed measure, plus the same-stopwatch trend from September onwards.
- Office table: Ljubljana, Zagreb, Belgrade, group (reduction, documents, minutes per document).
- Workload panel: documents vs document hours vs overtime by office, with one sentence explaining the gap.
- Payroll view (Ivo's lens): Ivo's original number and the corrected payroll-per-document number, with one line on why they differ.
- Banner if any data check fails.

### Page 2: Where Mira needs a human
- Correction-rate table by format x issuer x confidence band.
- Safeguards labelled **"Proposed, not yet agreed"**: always check Serbian scans; no auto-posting of e-invoices below 0.90.
- Auto-posted e-invoices shown in their own "not reviewed" column, never as a correction rate.
- Download buttons for the review lists (106 Serbian scans, 164 e-invoices), with empty columns for reviewer findings.

### Page 3: Data checks
- Each check from 5.9 with status (ok / warning), the count, and what to do.
- Zagreb pilot calibration table.
- Source file fingerprints.

### Page 4: How it's calculated
- Both September bridges as step tables, readable by someone who never opened the data.
- Scenario grid and cross-checks.
- The current config.yaml settings shown as a table.
- Link to METHOD.md; download all results (JSON and CSV).

**Update monthly data:** button in the sidebar, as described in section 3 (validation, errors vs warnings, confirmation of the loaded month, no silent fallback).

**Build order** (anything cut comes from the end): 1. kpi.py and tests; 2. Page 1; 3. Update monthly data with validation and month locking; 4. Page 4; 5. Page 2; 6. Page 3; 7. Secondary cross-checks (5.5) and extra data checks.

## 7. Tests (agreed numbers the code must reproduce on the bundled data)

| Item | Expected |
|---|---|
| Cohort size | 38 (LJ 15, ZG 12, BG 11) |
| T0 baseline | 159,720 min / 19,337 docs = 8.2598 |
| T0 September | 44,919.33 min / 7,926 docs = 5.6673 |
| T0 reduction | 31.39% (LJ 28.51, ZG 39.69, BG 26.88) |
| Pilot double-count trap (must not happen) | stacking both files gives 33.4%; default must give 31.39% |
| T1 + 219 | 27.21% (cohort 219: 116 entries, 2,736.55 min) |
| Grid only | 17.22% |
| T2 grid + 219 (headline) | 11.79% (LJ 12.70, ZG 21.80, BG 0.99) |
| T3 human-touch | 2.41% (7,164 docs) |
| Ivo I0 / I1 / I2 / I3 | -12.00% (158.285 to 177.285 min) / -10.97% / 9.05% / 17.80% |
| Scenario grid, all 219 | 9.53 / 11.43 / 11.79 (tolerance ±0.01) |
| Scenario grid, noted 219 | 10.42 / 12.30 / 12.73 (±0.01) |
| Scenario grid, Mira-named 219 | 11.52 / 13.37 / 13.94 (±0.01) |
| Pilot mean gap (cohort DOC pairs) | 8.2239 min (189 pairs) |
| Pilot calibration | 373 pairs, 367 fit; DOC 203 pairs, 201 fit; DOC 7,620 v3 vs 5,944.70 Cloud min |
| Serbian scans >= 0.90 (cohort) | 220 / 318 corrected; other issuers 13 / 216 |
| E-invoices < 0.90 (all staff) | 72 corrected, 164 not reviewed (auto-posted) |
| E-invoices >= 0.90 (all staff) | 9 corrected, 660 not reviewed (auto-posted) |
| Review list: Serbian scans >= 0.90 accepted unchanged, posted | 106 all staff (98 cohort) |
| Lock check | `reported/2026-09/` ships with the data room files, fingerprints, config and results; rerunning on the bundled data reproduces it with no restatement warning |
| Operations cohort rule (check only, not displayed) | September vs August: 39 people, 8,052 documents (employed throughout both months) |
| Operations view | no September vs August comparison is shown; the view reads "First comparison: October 2026" until October is loaded |
| Synthetic October | uploading the fixture publishes October and the first October vs September operations comparison, leaves September unchanged; a fixture that edits a September entry triggers a restatement warning; a fixture with a missing column is rejected with an error and nothing is published; a fixture with a new hire's email fails until an updated accountants.csv is uploaded with it |
| Clock change | the October fixture includes entries after 25 Oct 2026 with a +01:00 offset, one near midnight (e.g. 23:50+01:00); each is dated by the local date in the timestamp text |
| Volume | cohort documents +22.97%, document hours (grid) +8.47% |
| Belgrade overtime (all staff) | 82.5 h Aug to 152.0 h Sep (+84.2%); +54.1% vs June to August average |

## 8. METHOD.md (contents)

1. What the KPI measures, in one paragraph.
2. Who is counted (cohort rule) and why.
3. Which time counts (codes 210 to 219) and why 219 is included.
4. Which documents count and why auto-posted e-invoices are included (human-touch shown separately).
5. How the old and new time apps are made comparable, and the pilot evidence.
6. How the range is built, and what it is not (not a confidence interval).
7. What the KPI cannot tell you (Mira vs app switch, volume and mix, unlogged time).
8. Open decisions for Bilanca and Loop to agree in writing.

## 9. Out of scope (cut, to be listed in the report)
- AI analyst chat on top of the numbers (possible later; numbers must stay deterministic).
- Login, user accounts, database, automatic data feeds from Klokan or the ERP.
- PDF export of the monthly page.
- Causal estimate of Mira's effect (needs a comparison group or staged rollout).

## 10. Decisions
1. Headline measure: DOC + 219, grid-aligned, all posted documents. **Agreed (Claude project).**
2. Future months: summer comparison as the contract measure (labelled seasonal) plus the Cloud-only trend as the operations view. **Agreed.**
3. Cohort: "stable people" for the summer comparison; "employed throughout both months" for month-over-month; cohort size and joiners/leavers shown. **Agreed.**
4. Streamlit, because the logic stays in readable Python. **Agreed.**
5. Monthly upload is a core feature, built third, because Vesna cannot be expected to replace files in a repository. **Agreed (Astra).**