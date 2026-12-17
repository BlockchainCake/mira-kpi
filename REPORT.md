# Report: the 31.4% letter

## The answer

**Don't sign "threshold met" on Monday.** We recommend making no claim for the €120,000 success fee on the current evidence. Measured consistently, recorded accountant time per document fell by **about 12%** (8.26 → 7.29 comparable minutes; 10–14% across reasonable method choices), below the 30% threshold. Belgrade shows almost no reduction (about 1%). Tilen's 31.4% is correct arithmetic on a flawed measurement. Ivo's 12% increase measures total paid time per human-touched invoice, excluding bank lines and automatically processed e-invoices. Recommendation and costs: `CEO_RECOMMENDATION.md`.

**How sure:** high confidence that the evidence cannot support the 30% claim; moderate confidence in the estimated 12% reduction in recorded time; low confidence in attributing it to Mira alone, because the time-app switch happened on the same day. The 10–14% is a spread across method choices, not a confidence interval.

**The decision doesn't depend on our stopwatch correction.** Even leaving the stopwatch difference unresolved and counting only the queue entries whose notes explicitly mention Mira, the reduction falls to 28.8%, already below the threshold; and no written agreement on the method appears in the supplied documents.

## What is going on

- **The stopwatch changed on go-live day.** The old time app recorded in 15-minute steps; the new one records seconds. In the Zagreb pilot, where both apps ran side by side, 367 of 373 matched entries fit a round-up rule. On the same work the new app showed 21.2% less time (22.0% on document work). IT approved the migration on row counts and a 10-entry spot-check; the IT change log documents no comparison of hours.
- **Time spent on Mira's proposals is invisible to the method.** Code 219 "Mira queue" was created on 1 September, outside the counted codes 210–218. 2,737 minutes were logged to it, 84% in Belgrade; most notes describe checking, correcting or manually entering documents Mira proposed; 20 are blank.
- **Mira's confidence is misleading on Serbian scans.** At confidence 0.90 or higher, accountants corrected 69% of Serbian scans versus 6% of others.
- **164 e-invoices below 0.90 confidence were auto-posted unopened.** Their error rate is unknown.
- **Vesna is right that her people worked more.** Documents rose 23% while document hours rose 8.5%: average recorded time per document fell, but higher volume more than offset the improvement. Belgrade overtime rose 84% against August and 54% against the June–August average.

## Numbers we stand behind, and how we checked them

| From Tilen's 31.4% | | From Ivo's −12% | |
| --- | --- | --- | --- |
| Tilen's method | 31.4% | Ivo: all staff paid hours / invoices touched | −12.0% |
| + Mira queue time (219) | 27.2% | 38 accountants only | −11.0% |
| + same stopwatch for both periods | **11.8%** | + bank lines | +9.1% |
| | | + auto-posted e-invoices (still paid hours) | +17.8% |

Positive = time saved per document. Kept on payroll, Ivo's bridge lands at 17.8%, which counts all paid work, not just documents; it reaches 11.8% once paid hours are replaced by recorded document time. All nine corrected measurement scenarios give 9.5–13.9%, all below 30%.

**Checks:** reproduced 31.4% exactly and unlocked Tier 1 (39.7%, Zagreb) without the key; 69 automated tests pin every agreed number; the public repo was cloned fresh and its tests passed on a separate machine. How AI was used and cross-checked: `AI_USAGE.md`.

## What I built, and for whom

A monthly KPI dashboard (Streamlit) for **Vesna**, which her controller or auditor can rerun from the raw exports with `./run.sh`. It shows the proposed measure with its range, trend and office split; Ivo's payroll view alongside; where Mira needs a human; data checks that would have flagged code 219 in September; and both bridges step by step. A monthly upload validates new exports and locks each published month, so later changes raise a restatement warning. Details: `README.md`, `METHOD.md`. It is designed around the three questions Vesna asks each month: is Mira saving time, where is it struggling, and can I trust the number. So it is neutral (no fee language, bad news like Belgrade shown plainly), shows her controller's payroll view next to ours, and warns when the data looks wrong. Streamlit keeps all logic in readable Python that her auditor can rerun.

## What I assumed

- Code 219 time counts as document work; auto-posted e-invoices count as completed documents (the human-touch-only figure, 2.4%, is shown separately).
- The round-up rule seen in the Zagreb pilot applies to all offices. Bilanca IT should confirm.
- No written acceptance of Tilen's method was found in the supplied documents.

## What I noticed that the brief didn't say

- The method (v0.3) was never countersigned, while clause 7.3 requires a method agreed in writing.
- The time tracker captures only about 30% of paid hours.
- Every e-invoice Mira handled was either corrected or auto-posted unopened; there is no "checked and accepted", so their error rate is unknown.
- September volume rose 23%, mostly bank lines and e-invoices, with no explanation in the data.

## Where Mira should stop acting on its own (Dušan)

Today Mira acts alone only when it auto-posts structured e-invoices; every other document is accepted or corrected by a person. So:
- Don't extend auto-posting beyond structured e-invoices.
- On Serbian scans, reviewers should ignore Mira's confidence and check amount, tax ID and VAT. 106 high-confidence Serbian scans were accepted unchanged and should be rechecked against the originals.
- Hold e-invoice auto-posting below 0.90 as a precaution until a sample check of the 164 already posted. We have no error evidence for them yet.

To set lasting thresholds: run those checks, then set confidence cut-offs per document type and country from the measured error rates.

## What I cut, and what I'd do next

- **Cut:** four of the planned data checks (grid-like entries in the new app, overlap outside the pilot, an automatic carry-over warning, duplicate detection); hosted deployment (month locking needs local storage); an AI analyst on top of the numbers. Known limitation: uploads are rejected if the timesheet export ends early, but gaps inside a month (for example a whole office missing) only raise coverage warnings and do not block publication.
- **Next day:** begin the QA checks above; get IT to confirm the rounding rule; agree the measurement method and future fee conditions with Bilanca in writing. Once October closes, run the first full same-app (Cloud-to-Cloud) comparison.