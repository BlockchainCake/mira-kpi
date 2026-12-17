# 3-minute walkthrough

Start the dashboard with `./run.sh` and open the address it prints in the terminal (usually http://localhost:8501). Read top to bottom.

## 1. The answer

Tilen's 31.4% is correct arithmetic on a flawed measurement. Measured consistently, recorded time per document fell by about 12% (10–14%), below the 30% threshold. My recommendation is to make no claim for the €120,000 on the current evidence and to propose a joint plan to Bilanca (`CEO_RECOMMENDATION.md`).

## 2. Page 1, "This month"

- **Top banner:** the data checks. Notice "new task codes: 219 (Mira queue)". If this check had existed in September, the problem would have been flagged on day one.
- **Headline:** 11.8%, with the 9.5–13.9% range and the 30% line marked as the September contract target.
- **Trend chart:** June to August from the old time app, September from the new one rounded the same way, so both use one stopwatch.
- **By office:** Zagreb about 22%, Ljubljana about 13%, Belgrade about 1%.
- **Workload:** documents +23%, document hours +8.5%. This is the answer to Vesna: average time per document fell, but higher volume more than offset it, so her people worked more. Every figure is labelled with its population (38 accountants or all staff).
- **Payroll view:** Ivo's −12% next to the corrected payroll figure, so her controller's lens is in the tool.

## 3. Page 4, "How it's calculated"

The two bridges, one change per row. From Tilen: 31.4% → add the Mira queue time (27.2%) → put both periods on the same stopwatch (11.8%). From Ivo: −12% → only the 38 accountants → add bank lines → add auto-posted e-invoices → replace paid hours with recorded document time (11.8%). Below them: the nine scenarios that give the range, and the cross-checks with the reason each is outside the headline.

## 4. Page 2, "Where Mira needs a human"

- **Safeguards first, labelled "Proposed, not yet agreed".** On Serbian scans Mira says it's at least 90% sure, yet accountants correct 69% of them, against 6% elsewhere. 164 low-confidence e-invoices were auto-posted unopened.
- **Review lists:** download buttons for the 106 Serbian scans and 164 e-invoices to check against the originals.
- E-invoices show counts only: an accepted e-invoice is always auto-posted, so a correction rate would be meaningless.

## 5. Page 3, "Data checks", and the monthly update

- Each check shows ok or warning and what to do. The Zagreb pilot table shows the proof of the rounding: 367 of 373 matched entries fit "old app = new app rounded up to 15 minutes".
- **Update monthly data** (sidebar): upload the new exports; the app validates them, blocks broken files or unknown people, publishes the month, and locks it with its input files. If a later export changes a published month, a restatement warning appears.

## 6. Why trust it

Every number comes from one Python module (`kpi.py`); 69 tests pin every figure; the rules live in `config.yaml` and `METHOD.md`, so Ivo or the auditor can rerun September from the archived files and get the same 11.8%.