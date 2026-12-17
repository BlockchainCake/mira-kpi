# Mira KPI — measurement method (draft v0.3)

*Author: Tilen Zupan, account manager · written 2026-07-08 · status: sent to client 2026-07-09, not countersigned*

## What we measure
**Average accountant minutes per processed document**, baseline vs. after go-live.
Contract clause 7.3: success fee is due if the reduction is **≥ 30 %**.

## Definitions
1. **Cohort.** Staff with role `accountant` or `senior_accountant` who are employed for the
   whole measurement window (start_date ≤ 2026-06-01 and no end_date before 2026-09-30).
   Team leads and payroll are out (mixed roles). Joiners/leavers are out (ramp-up noise).
   → 38 people.
2. **Time (numerator).** Minutes logged by the cohort in Klokan on the *document processing*
   task codes — group `DOC`, codes **210–218**. Other groups (advisory, payroll, internal…) are out.
3. **Documents (denominator).** Documents of type `incoming_invoice` and `bank_line` (Mira's
   scope; outgoing invoices are out) with **posted_at inside the period**, whose owner
   (`owner_id`) is in the cohort. Not posted = not counted.
4. **Periods.** Baseline = 2026-06-01 … 2026-08-31 (time by entry date, documents by posted date).
   After = 2026-09-01 … 2026-09-30. Mira goes live 2026-09-01.
5. **KPI** = 1 − (after minutes / after documents) ÷ (baseline minutes / baseline documents).

## Data sources
- Klokan exports (time). Client IT migrates Klokan v3 → Klokan Cloud on 1 Sept; both exports
  are fine to use, IT will validate the migration.
- Document register export from the client's ERP.

## Office split
Same formula, filtered by office of the person / document.
