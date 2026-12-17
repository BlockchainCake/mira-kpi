# Bilanca Plus IT — change log (excerpt, Jun–Sep 2026)

| date | change | owner |
|---|---|---|
| 2026-06-03 | M365: 5 licences moved from Business Basic to Business Standard (team leads + payroll). | D. Kralj |
| 2026-06-10 | Klokan v3 → ERP export for client invoicing now runs nightly instead of weekly (Finance wants client invoices out by the 3rd). | D. Kralj |
| 2026-06-24 | Beograd: new MFP scanner on floor 2; scan-to-folder for incoming mail (ulazne fakture). | M. Stanković |
| 2026-07-01 | Password policy: 14 characters, MFA mandatory for ERP and Klokan. | D. Kralj |
| 2026-07-21 | **Klokan v3 (desktop) → Klokan Cloud** approved. Go-live for all offices 2026-09-01; v3 stays readable for exports. Cloud exports use `user_email` instead of the v3 user code, `started_at` + `duration_sec` instead of `date` + `hours`, full office names, comma-separated UTF-8 (v3 exports `;` with decimal commas). | D. Kralj |
| 2026-08-05 | VPN: Zagreb office moved to the new FortiGate; split tunnelling off. | D. Kralj |
| 2026-08-17 | Klokan Cloud pilot in Zagreb from 2026-08-18: the office uses both apps until month-end; v3 stays the system of record for August. | D. Kralj |
| 2026-08-27 | ERP: e-invoice inbox (eRačun / e-Račun / SEF) connected to Mira; auto-posting of structured e-invoices from 2026-09-01. | M. Stanković |
| 2026-08-31 | Zagreb pilot sign-off: 405 entries in v3 vs 411 in Cloud for the pilot weeks (Δ 1.5 %, tolerance 2 %); 10 entries spot-checked (same task, same client). Go-live approved. | D. Kralj |
| 2026-09-01 | Klokan Cloud live, all offices. | D. Kralj |
| 2026-09-01 | Klokan: code 219 "Mira – čakalna vrsta" created for the Mira project team (group SYS). Review after pilot. | D. Kralj |
| 2026-09-03 | Klokan v3 desktop clients uninstalled; v3 database read-only. | D. Kralj |
| 2026-09-22 | Beograd: second internet line (backup), failover tested. | M. Stanković |
