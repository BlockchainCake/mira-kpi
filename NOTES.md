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
- Trend chart shows the agreed measure only (stable cohort of the selected month). Raw Cloud minutes are never plotted next to the v3 baseline (that raw-vs-rounded comparison is how the slide's 31.4% overstated); they appear only in the month-over-month view against other Cloud months (`operations_comparison`, both-months cohort).
- Month selector lists the contract month plus later months that have Cloud entries (`available_months`); on bundled data only September 2026.
- Office notes: an office whose reduction is below `page1.low_reduction_note_below` (5%) gets one line under the office table (`office_notes`); on bundled data only Belgrade (0.99%).
- Coverage banner names the months of the flagged person-months ("5 in August 2026, 2 in September 2026"), so earlier-month flags don't read as this month's problems.
- Payroll view shows I0 (all staff) and I3 (38 accountants), each labelled with its population.
- Charts use the dataviz reference palette (blue / aqua / orange slots, gray for reference lines); light theme forced in `.streamlit/config.toml`; Streamlit usage statistics off (local by default).

## Interpretations (each confirmed by matching a section 7 value)
- T3 human-touch: auto-posted e-invoices (`einvoice_xml` + `mira`) removed from the denominator; time unchanged.
- Ivo I0: all-staff paid hours x 60 / all incoming invoices not auto-posted (any owner); I1 cohort; I2 + bank lines; I3 + auto-posted.
- Ivo I4 = recorded codes 210-219 raw minutes (equals T1); I5 = same with Cloud on the 15-min grid (equals T2).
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
- Page 1 banner currently uses two checks (coverage: 7 person-months; low-confidence auto-posting: 164). The rest of 5.9 is added in stages 3 and 7.
- Section 7 "Lock check" and "Synthetic October" tests are added in stage 3 (need upload and locking code).
- Carry-over warning rule ("well above the rolling norm") is a config margin (5 pp) – to be implemented in stage 7; value is my choice, not in the plan.
- Clock-change test uses an in-memory Cloud snippet in stage 1; the October fixture in stage 3 will repeat it end to end.
- The bundled Cloud file has no +01:00 timestamps (export ends 2026-10-02 but holds September only).
