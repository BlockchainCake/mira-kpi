# NOTES

Key decisions, interpretations of BUILD_PLAN.md, and flags. One line each.

## Decisions
- Environment: system Python has no pip/venv, so `.venv` is created with `uv`; packages are exactly requirements.txt.
- Office of a time entry or document always comes from accountants.csv (person's office, documents follow owner), not from the export's own office column.
- Cloud local date = first 10 characters of `started_at`; never converted to UTC (clock change).
- v3 hours are already quarter hours, so v3 raw minutes = grid minutes.
- Unknown v3 user codes or Cloud emails raise `DataError` at load time (no silent drop).
- Baseline is v3 only; Cloud entries before `cloud_start` (2026-09-01) are dropped in `combine_timesheets` (prevents the 33.4% pilot double count).
- Group values are pooled totals (sum minutes / sum documents), never an average of office percentages.
- `pytest.ini` sets `pythonpath = .` so tests import kpi.py from the repo root.

- app.py does no arithmetic: comparisons ("below target", "rose/fell") and sentences built from numbers live in kpi.py (`headline_sentence`, `workload_sentence`); app.py only formats.
- Workload panel: every column header carries its population ("38 accountants" / "all staff"); no ratio mixes them; a one-line note under the panel explains why (`WORKLOAD_POPULATION_NOTE`).
- Trend chart shows the proposed measure only (stable cohort of the selected month). Raw Cloud minutes are never plotted next to the v3 baseline (that raw-vs-rounded comparison is how the slide's 31.4% overstated); they appear only in the month-over-month view against other Cloud months (`operations_comparison`, both-months cohort).
- Month selector lists the contract month plus later months that have Cloud entries (`available_months`); on bundled data only September 2026.
- Office notes: an office whose reduction is below `page1.low_reduction_note_below` (5%) gets one line under the office table (`office_notes`); on bundled data only Belgrade (0.99%).
- Coverage banner names the months of the flagged person-months ("5 in August 2026, 2 in September 2026"), so earlier-month flags don't read as this month's problems.
- Payroll view shows I0 (all staff) and I3 (38 accountants), each labelled with its population.
- Charts use the dataviz reference palette (blue / aqua / orange slots, gray for reference lines); light theme forced in `.streamlit/config.toml`; Streamlit usage statistics off (local by default).

- Monthly update (`process_upload`): files are validated in a temporary staging folder; data/ and reported/ change only when there are no errors, so a failed upload never changes what is shown.
- Loaded month = latest month in the payroll file; Cloud, documents (posted) and payroll must all cover every month up to it and nothing after it, otherwise "inconsistent periods" error.
- Files not uploaded (v3 always; accountants.csv and task_codes.csv when not supplied) are kept from data/; the confirmation says which month was loaded.
- A successful upload replaces the uploaded files in data/ (data/ is the "current" folder, as the plan allows technical users to replace files there); locked copies live in reported/YYYY-MM/inputs/.
- If data/ fails validation, the app shows the last published month from its archived inputs with a red error naming the problems; never a silent fallback to bundled data.
- A published month is never overwritten: publishing the same month again is an error.
- Restatement = any locked figure (headline, office minutes/docs/reductions, both bridges) differing from a recomputation on the current files; it is a warning (does not block), and the pages show recomputed values next to a table of published vs recomputed.
- reported/YYYY-MM/ holds inputs/, fingerprints.json, config.yaml, manifest.json (engine version, git commit, publish time) and results.json; the timestamp is kept out of results.json so reruns compare cleanly.
- reported/2026-09/ is generated with `python kpi.py --data data/ --publish` after the stage 3 engine commit, so its manifest names that commit.
- Banner now includes "New task codes": codes not in task_codes.csv, or used for the first time in the month (bundled September: 219 and 402).

- Page 4: every bridge step carries a plain "what changed and why" sentence (`TILEN_WHY`, `IVO_WHY` in kpi.py) and its change vs the previous step; T2's sentence quotes the pilot fit (367 of 373) from the data, not a typed number.
- Page 4 uses `st.table` for the bridges and cross-checks so the long sentences wrap instead of being cut off.
- Six cross-checks (5.5) built in stage 4 at the user's request, with definitions and values agreed by the user (tested at ±0.1 pp); exact definitions are in METHOD.md section 7. The one-line "why not in the headline range" reasons are my wording (5.5 lists names only); review them.
- Cross-check parameters live in config.yaml (`cross_checks:` invoice codes, bank codes, short baseline months).
- METHOD.md written in stage 4 (8 sections of BUILD_PLAN section 8); numbers in it are marked "bundled data". The page shows it in an expander plus a download, since Streamlit cannot link to a local file.
- Downloads: results.json and a zip of all CSV tables, from `export_files`, the same files the CLI writes.
- Locked months keep their own config and engine version. The lock check reruns September from reported/2026-09/inputs/ with the archived config and compares the locked figures (`locked_results`, which needs only settings that existed when the month was locked); restatements use the same function. The test no longer requires the current config.yaml to equal the archived one.

- Ivo bridge I4 (user-agreed): all recorded time, every task code, Cloud rounded up to 15 min like v3 (19.2323 -> 18.0337, 6.23%). I5 = codes 210-219 on the same grid (= T2).
- reported/2026-09/ was regenerated after the I4 correction (user decision): September had not been published to the client, so this is a build-time correction, not a restatement. Its manifest names the commit with the corrected engine.

- Page 2 quality figures are for the selected month (documents posted in it); a selector switches between all staff and the KPI cohort. Safeguard evidence uses the cohort for Serbian scans (220/318 vs 13/216) and all staff for e-invoices (72/164, 9/660), as in section 7.
- Page 2 table: one row per format and issuer, one column per confidence band; cells show counts ("234 of 340 corrected (69%)"), e-invoices counts only ("2 corrected · 94 not reviewed"), so small samples stay visible.
- Bank lines have no issuer country; they are labelled "no issuer (bank line)" so grouping does not silently drop them (4,667 Mira-handled bank lines in September keep their rates).
- Page 3 shows each built 5.9 check with status (icon + word, never colour alone), count, finding and what to do; plus flagged person-months, carry-over shares, pilot calibration and fingerprints compared with the latest locked month.

## Interpretations (each confirmed by matching a section 7 value)
- T3 human-touch: auto-posted e-invoices (`einvoice_xml` + `mira`) removed from the denominator; time unchanged.
- Ivo I0: all-staff paid hours x 60 / all incoming invoices not auto-posted (any owner); I1 cohort; I2 + bank lines; I3 + auto-posted.
- Ivo I4 = all recorded task time (every code), Cloud rounded up to 15 min like v3 (6.23%); I5 = codes 210-219 on the same grid (equals T2).
- Incomplete-export check: working days are Monday to Friday, with no holiday calendar.
- Scenario grid: pilot-gap and 7.5-min treatments subtract the offset from each baseline v3 entry (selected codes) and use raw Cloud minutes; no clipping at zero needed (smallest v3 entry is 15 min).
- Queue filters: `noted` = non-empty note; `mira` = note contains "mira", case-insensitive.
- Pilot pairs: pilot office (ZG) entries 18-28 Aug on both sides, unique (person, date, client, task) keys; "fit" = v3 minutes == Cloud rounded up to 15 min.
- Quality segments and review lists use posted documents only (matches 220/318, 72/164, 106 etc.; unposted ones would give 274/407).
- Reviewed = not auto-posted (so `mira` on scans/PDFs/bank lines counts as reviewed, uncorrected).
- Volume (+22.97% docs, +8.47% hours): September vs the baseline monthly average; document hours = codes 210-219 on the 15-min grid, stable cohort.
- Workload table mixes populations on purpose: paid/contracted/overtime are all staff (payroll view, matches Belgrade 82.5 h -> 152.0 h); documents and document hours are the KPI cohort.
- Coverage: logged = all codes, raw minutes, combined timesheets; 38 people x 4 months = 152 person-months.
- Carry-over: arrivals by `received_at` month, in-scope types only, all owners; "not booked" = not posted in the arrival month.

## Deferred / flags
- Stage 7 cut (user decision). Section 5.9 checks NOT built: grid entries in Cloud (>20% exact multiples of 15 min), overlapping sources (v3 and Cloud on the same person-day outside the pilot), carry-over warning against the rolling norm (shares are computed and shown; only the automatic warning is missing), possible duplicates (queue notes; same client/type/timestamp). Built: unmatched people (error), new task codes, coverage, low-confidence auto-posting, source fingerprints, restatement. `checks.grid_share_max` and `checks.carry_over_margin` stay in config.yaml, marked as reserved.
- Uploads write to data/ and reported/, so month locking assumes the app runs locally. On a hosted service with temporary storage (e.g. Streamlit Community Cloud), uploads and locked months would be lost on restart.
- Page 1 banner currently uses two checks (coverage: 7 person-months; low-confidence auto-posting: 164). The rest of 5.9 is added in stages 3 and 7.
- Synthetic October fixture is a deterministic generator (tests/fixtures/october.py) that builds the full upload files from the bundled data plus a shifted copy of September, instead of committing ~5 MB of CSVs. `python tests/fixtures/october.py --variant ok --out october_upload/` writes files to try the upload in the app.
- In the synthetic October, Cloud entries and documents are September shifted by 30 days, so the October vs September comparison is ~0% by construction; it tests the path, not a real result.
- Carry-over warning rule ("well above the rolling norm") is a config margin (5 pp) – to be implemented in stage 7; value is my choice, not in the plan.
- Clock change is tested twice: an in-memory snippet (test_kpi.py) and end to end in the October fixture (entries from 25 Oct at +01:00, one at 23:50+01:00 on 26 Oct, dated 26 Oct).
- The bundled Cloud file has no +01:00 timestamps (export ends 2026-10-02 but holds September only).
