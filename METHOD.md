# Mira KPI: measurement method

This document describes how the Mira KPI is calculated, in plain language. Every rule here is a
setting in `config.yaml`, and every number comes from `kpi.py`, which anyone can rerun:

```
python kpi.py --data data/ --out out/
```

Numbers marked *(bundled data)* are the September 2026 results on the files in the data room.
The method is a **proposal**: section 8 lists what Bilanca Plus and Loop still need to agree in writing.

## 1. What the KPI measures

The KPI compares **recorded accountant minutes per processed document** in a month with the same
figure for the summer baseline (June to August 2026), using the cohort, time and documents defined
below. Reduction = 1 − (month minutes per document ÷ baseline minutes per document). The group figure
pools all offices (total minutes ÷ total documents); it is never an average of office percentages.

September 2026 *(bundled data)*: 8.26 minutes per document in summer, 7.29 in September,
a reduction of **11.8%** (range 9.5% to 13.9%, see section 6). The contract target (clause 7.3) is 30%.

## 2. Who is counted

**Summer comparison (contract measure):** accountants and senior accountants employed through the
whole baseline and the measured month ("stable people"). For September this is 38 people
(Ljubljana 15, Zagreb 12, Belgrade 11). Team leads and payroll specialists are out because their work
is mixed; joiners and leavers are out because they ramp up or hand over during the period.
Because the cohort also filters the baseline, the baseline value can shift slightly from month to
month; it is always shown next to each month's result.

**Month-over-month view (operations):** people employed throughout both compared months, so new
hires are included once they have a full month. The cohort size is shown with each comparison.

The office of a person comes from the staff list; documents follow the office of their owner.

## 3. Which time counts

Minutes the cohort recorded on **task codes 210 to 218** (document processing) **and 219**
("Mira queue", created on 1 September 2026). Code 219 is where accountants log reviewing and
correcting Mira's proposals. That is document work that did not exist in summer; leaving it out
would make September look faster than it was. *(bundled data: 116 cohort entries, 2,736.55 minutes in
September.)*

Baseline time comes from the old app (Klokan v3) only. Cloud entries before 1 September 2026 are
ignored: Zagreb used both apps during the pilot, and v3 was the system of record for August.
Counting both would count the pilot weeks twice (this is how stacking the two files gives 33.4%).

Dates are the local date written in the timestamp, never converted to UTC, because the offset
changes from +02:00 to +01:00 at the end of October.

## 4. Which documents count

Incoming invoices and bank lines (Mira's scope) **owned by the cohort and posted in the month**,
including e-invoices that Mira posted automatically without anyone opening them. They are processed
documents, and excluding them would credit Mira only for the work it did not take over.

The **human-touch** version (auto-posted e-invoices left out) is shown separately as a definition
choice: 2.4% for September *(bundled data)*. It is not a correction of the proposed measure.

## 5. Making the old and new time apps comparable

The old app (v3) stored time in quarter hours; the new app (Cloud) stores seconds. A summer entry of
15 minutes may have been a few minutes of real work, so comparing raw Cloud minutes with v3 minutes
overstates the saving.

**Evidence: the Zagreb pilot (18 to 28 August 2026),** when Zagreb logged the same work in both apps.
Entries are matched by person, date, client and task code, keeping only keys that appear once on each
side. *(bundled data:)* 373 matched pairs, of which 367 fit the rule "v3 = Cloud rounded up to the next
15 minutes"; on document codes, 203 pairs, 201 fit, 7,620 v3 minutes vs 5,944.70 Cloud minutes.

**Rule used for the headline:** each Cloud entry is rounded up to 15 minutes before it is compared with
the v3 baseline.

**Pilot mean gap** (used in the scenario grid): the average of (v3 minutes − Cloud minutes) over pairs
on document codes 210 to 218, cohort people only. *(bundled data:)* 8.2239 minutes over 189 pairs
(over all staff it would be 8.2527). It is computed by the code, not typed in.

## 6. How the range is built, and what it is not

The range comes from **nine scenarios**: three ways of making the two apps comparable × three ways of
defining queue time.

| | Subtract pilot mean gap per v3 entry | Subtract 7.5 min per v3 entry | Round Cloud up to 15 min |
|---|---|---|---|
| All 219 entries | 9.53% | 11.43% | **11.79%** (headline) |
| 219 entries with a note | 10.42% | 12.30% | 12.73% |
| 219 entries whose note names Mira | 11.52% | 13.37% | 13.94% |

*(bundled data)*. The range is the lowest to highest value: **9.5% to 13.9%**. It shows how much the
result depends on reasonable method choices. It is **not a confidence interval**: it says nothing
about random error, and no scenario is "more likely" than another.

## 7. Cross-checks (shown, not in the headline range)

Each cross-check uses the 38-person cohort and cohort-owned posted incoming invoices and bank lines
unless stated. *(bundled data values.)*

1. **Pilot ratio scaling: 5.0%.** Ratio = Cloud minutes ÷ v3 minutes on codes 210 to 218, all Zagreb
   staff, 18 to 28 August, all entries (not matched pairs): 5,945 ÷ 7,755 = 0.767. Scaled baseline =
   8.2598 × 0.767 = 6.33 minutes per document, compared with raw September Cloud minutes on codes
   210 to 219: 47,655.88 ÷ 7,926 = 6.01.
   *Not in the range:* one office, nine working days and one average ratio; the matched pilot entries
   support the entry-level rounding rule better than an average.
2. **Summer document mix held fixed: 10.24%.** September grid minutes on codes 210 to 219 are split
   into invoice work (210, 211), bank work (213, 214) and common work (the other codes). September
   invoice rate = invoice minutes ÷ September incoming invoices; bank rate = bank minutes ÷ September
   bank lines; common = common minutes ÷ all September documents. Mix-adjusted September = summer
   invoice share × invoice rate + summer bank share × bank rate + common = 7.41 minutes per document,
   against the 8.26 baseline.
   *Not in the range:* it answers a different question (what if September had summer's mix?) and
   removes a real change in workload.
3. **June-July baseline only: 9.56%.** The proposed measure with August left out of the baseline.
   *Not in the range:* the contract baseline is June to August.
4. **Documents by arrival date: 14.48%.** The proposed measure, but documents are counted in the month
   they arrived, including ones not yet posted (19,711 in summer, 8,334 in September).
   *Not in the range:* the contract and the method count processed (posted) documents.
5. **Payroll per document: 17.80%.** Cohort paid hours ÷ all cohort documents (Ivo bridge, step I3).
   *Not in the range:* paid hours include all work, not only document work.
6. **Payroll × document share of logged time: 22.67%.** Per period, document share = cohort grid
   minutes on codes 210 to 219 ÷ all cohort grid minutes logged (42.95% in summer, 40.40% in
   September). Allocated minutes = cohort paid minutes × share, divided by cohort documents.
   *Not in the range:* still built on paid hours, and assumes unlogged time splits like logged time.

## 8. What the KPI cannot tell you, and open decisions

**What it cannot tell you**
- **Mira's effect versus the app switch.** Mira went live on the same day as the new time app
  (1 September). The KPI measures the change in recorded time per document, not what caused it. A
  causal estimate would need a comparison group or a staged rollout.
- **Volume and mix.** September had about 23% more cohort documents than the summer average. More
  documents per hour can come from Mira, from batching, or from a different mix of work. The summer
  comparison is exposed to seasonality in later months.
- **Unlogged time.** The KPI only sees time people recorded. Document work that was not logged, or
  was logged on another code, is invisible to this measure. The coverage check flags people whose
  logged hours are far below their paid hours.

**Open decisions for Bilanca Plus and Loop to agree in writing**
1. The headline measure: codes 210 to 219, Cloud rounded up to 15 minutes, all posted documents
   (including auto-posted e-invoices).
2. The cohort rules (stable people for the summer comparison; employed in both months for the
   month-over-month view).
3. Whether the 30% target applies only to September 2026 (as clause 7.3 says) or is extended to later
   months; until agreed, it is shown as a historical reference after September.
4. How the range is reported alongside the headline.
5. The safeguards proposed on the "Where Mira needs a human" page (on Serbian scans, ignore Mira's confidence and check amount, tax ID and VAT; no
   auto-posting of e-invoices below 0.90 confidence). They are proposals, not yet agreed.
