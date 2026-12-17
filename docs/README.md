# Data room — Bilanca Plus × Mira

All files are exports we received from the client or wrote ourselves. Nothing has been cleaned.

| file | what | notes |
|---|---|---|
| `slide_kpi.md` | the board slide (draft) | numbers by our account manager |
| `kpi_method.md` | how the KPI is calculated | our draft, sent to client in July |
| `contract_clause_7_3.md` | the success-fee clause | excerpt |
| `timesheets_v3.csv` | Klokan v3 (desktop) export, Jun–Aug 2026 | `;`-separated, UTF-8 with BOM, decimal comma, `date` = dd.mm.yyyy, `hours` = decimal hours, `accountant_id` = v3 user code |
| `timesheets_cloud.csv` | Klokan Cloud export, everything in Cloud as of 2026-10-02 | `started_at` ISO 8601 with offset, `duration_sec`, `user_email` |
| `it_changelog.md` | client IT change log (excerpt) | |
| `task_codes.csv` | Klokan task codes | `group` is how Klokan groups codes in reports |
| `documents.csv` | ERP document register, 25 May – 30 Sep 2026 | one row per document; `posted_at` empty = not posted (yet) |
| `accountants.csv` | staff list, all three offices | |

`processed_by`: `human` = processed by an accountant; `mira` = Mira's proposal accepted as is
(structured e-invoices with `mira` were posted by Mira without anyone opening them); `mira+human` =
Mira's proposal changed by an accountant. `mira_confidence` = Mira's own confidence in its proposal
(only when Mira was involved).
