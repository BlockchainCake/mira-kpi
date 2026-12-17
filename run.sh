#!/usr/bin/env bash
# One-command start: create .venv if needed, install requirements, run the app.
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  if command -v uv >/dev/null 2>&1; then uv venv .venv; else python3 -m venv .venv; fi
fi
if command -v uv >/dev/null 2>&1; then
  uv pip install --quiet --python .venv/bin/python -r requirements.txt
else
  .venv/bin/pip install --quiet -r requirements.txt
fi
exec .venv/bin/streamlit run app.py "$@"
