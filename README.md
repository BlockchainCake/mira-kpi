# Mira KPI for Bilanca Plus

## Deliverables

- [`REPORT.md`](REPORT.md): the full report on the 31.4% letter: the answer, how sure we are, and why the numbers differ.
- [`CEO_RECOMMENDATION.md`](CEO_RECOMMENDATION.md): the one-page recommendation for Monday's decision.
- [`WALKTHROUGH.md`](WALKTHROUGH.md): a 3-minute guided tour of the dashboard.
- [`AI_USAGE.md`](AI_USAGE.md): how AI was used to produce this work, and how its output was checked.

## The tool

A small local tool that Bilanca Plus opens every month to see whether Mira saves accountant time per
document, where Mira still needs a person, and whether the number can be trusted. Every number comes
from one deterministic Python module (`kpi.py`) and every rule from `config.yaml`, so anyone can rerun
the result from the raw exports. The data in `data/` is fictional.

## Run it

```
./run.sh                                  # creates .venv, installs requirements, starts the app
python kpi.py --data data/ --out out/     # numbers only: results.json + CSV tables in out/
pytest                                    # checks against the agreed numbers
```

**The only requirement is Python 3.11 or newer.** `run.sh` uses `uv` if it happens to be installed;
otherwise it uses `python3 -m venv .venv` and `pip install -r requirements.txt` (choose another
interpreter with `PYTHON=python3.12 ./run.sh`). On Debian/Ubuntu the venv module may need
`sudo apt install python3-venv`; `run.sh` says so if it is missing. Without `run.sh`:
`pip install -r requirements.txt`, then `streamlit run app.py`.

## Load a new month

In the app sidebar, open **Update monthly data** and upload the latest full Klokan Cloud export, the
document register and the payroll file (plus `accountants.csv` or `task_codes.csv` when there are new
hires, leavers or task codes). The app validates the files:

- **Errors block publication** (missing columns, unparseable values, duplicate IDs, unknown people,
  files from different periods). Nothing changes and the app keeps showing the last published month.
- **Warnings do not block** (coverage, new task codes, low-confidence auto-posting, restatements).

A published month is locked in `reported/YYYY-MM/` with copies of the input files, their SHA-256
fingerprints, the config, the engine version and the results. Technical users can instead replace
files in `data/` and run `python kpi.py --data data/ --publish`.

To try it with test files: `python tests/fixtures/october.py --out october_upload/`, then upload
the three files from `october_upload/`.

## Limitation

Uploads and locked months are written to `data/` and `reported/` on disk, so month locking assumes the
app runs locally. On a hosted service with temporary storage, uploads would be lost on restart.

## More

- `METHOD.md`: the measurement method in plain language (also shown in the app, page 4).
- `NOTES.md`: decisions, interpretations and what was cut.
- `BUILD_PLAN.md`: the agreed build plan.
