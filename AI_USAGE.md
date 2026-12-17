# How I used AI

## Setup

I used two models in four environments:

| Environment | Model | Role |
| --- | --- | --- |
| Claude chat (main) | Claude Opus 5.5 | My working session: reading the data room file by file, running checks on the raw files in a Python sandbox, planning, drafting the report and CEO recommendation, and re-running every claim the other two made before accepting it. |
| Claude project | Claude Opus 5.5 (same model, separate context) | Independent run given all files at once, then reviewer of the main chat's results. |
| ChatGPT Work | GPT-6.3 Astra (different model family) | Independent run, then reviewer. |
| Claude Code (WSL) | Claude | Built the repo from the written plan, stage by stage, with tests. |

**How I worked:** the main chat did the step-by-step work. Key results (the Tier 1 number, the Tier 2 range, the CEO recommendation, the build plan and this report) were checked in the other two environments. Only Astra is a truly independent second opinion; the Claude project uses the same model as the main chat, so it can share its blind spots, but its fresh context and different setup still caught errors. Disagreements were settled by re-running the numbers against the raw files, not by majority vote, and I passed each side's objections to the other until they agreed. The build plan was reviewed in all three and frozen before any code was written, and every agreed number became a test that Claude Code was not allowed to change. The app was built in reviewed stages: after each one, Claude Code reported its test results against the agreed values, and I reviewed every rendered page in the main chat before approving the next stage. The final public repo was then cloned and tested independently on a separate machine.

## A few key prompts

- **Independent Tier 1 run (ChatGPT):** "Reproduce the board slide's −31.4% from the raw files, following kpi_method.md exactly. Build the office split. Explain every data decision, especially where the files are ambiguous. Then list anything that makes you doubt the −31.4% figure."
- **The range (Claude project and ChatGPT):** "Bridge from both ends: from Tilen's 31.4%, apply corrections step by step; from Ivo's −12%, reproduce his number, then fix his method one step at a time. Report every intermediate number so we can compare step by step."
- **Claude Code kickoff:** "The plan is frozen: do not add features, change measurement rules, or change expected test values. If a test fails, investigate and ask me. Stop after stage 1 and show me every expected value next to what kpi.py produces."

## Where AI helped most

- **Astra** proved the rounding rule by matching individual pilot entries across the two time apps (367 of 373 fit "old = new rounded up to 15 minutes"), and found that Mira's confidence is unreliable on Serbian scans.
- **The Claude project** argued that clause 7.3 names the time tracker and document register as sources, which settled keeping payroll out of the headline range.
- **Claude Code** caught that bank lines were silently dropped from the quality figures (a pandas grouping on an empty country field), and removed a false sentence it had written in METHOD.md after checking it against the data.

## Where I overruled or corrected them

**In the main chat's work:**
- A code-219 check counted 424 late-May documents in the baseline (25.6% instead of 27.2%). Caught by the Claude project.
- The best estimate started at about 18%, leaning on payroll measures; then about 15% after the Claude project showed August pay is inflated by leave; then about 12% after Astra showed payroll measures staffing, not document work, and the Claude project added that the contract names other sources.
- The CEO draft said the old app showed "22% more" time (it was the new app showing 22% less), and put overtime figures from two different populations in one sentence. Caught by Astra.
- The CEO draft aimed the Belgrade fix at scans, which a person already reviews; the real gap is that Mira's confidence can't be trusted on them. Caught by the Claude project.
- The build plan had an e-invoice "correction rate" (9 of 669) that would have read as 1% errors when 660 were never opened, a warning threshold that would have fired every month, and our own proposals labelled as "current safeguards". Caught by the Claude project.
- The report said "both bridges land on 11.8%" as if independent, when the last step makes it true by construction. Caught by the Claude project.

**In the other runs' work (caught by re-running the data in the main chat):**
- Claude project: compared the Zagreb pilot over 18 to 31 August, but the new app has no entries on 31 August. Correcting it changed the ratio from 0.655 to 0.767 and removed a false "405 vs 486 entries" discrepancy.
- Astra: applied the month-over-month cohort rule to the wrong pair of months; for August vs September it gives 39 people, while Astra's 40 is correct for September vs October.

**In Claude Code's work (caught in the main chat's review):**
- A bridge step that mixed the two time apps (27.2%, the same trap as the original 31.4%).
- A raw September point plotted next to the rounded summer baseline.
- A workload panel mixing populations without labels.