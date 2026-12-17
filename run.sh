#!/usr/bin/env bash
# One-command start: create .venv if needed, install requirements, run the app.
# Uses uv when it is installed; otherwise plain python3 -m venv + pip. Only Python 3.11+ is required.
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"   # override with e.g. PYTHON=python3.12 ./run.sh

if command -v uv >/dev/null 2>&1; then
  if [ ! -x .venv/bin/python ]; then
    uv venv --python ">=3.11" .venv
  fi
  uv pip install --quiet --python .venv/bin/python -r requirements.txt
else
  if [ ! -x .venv/bin/python ]; then
    if ! command -v "$PYTHON" >/dev/null 2>&1; then
      echo "Python 3.11 or newer is required, but '$PYTHON' was not found." >&2
      exit 1
    fi
    if ! "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
      echo "Python 3.11 or newer is required; '$PYTHON' is $("$PYTHON" --version 2>&1)." >&2
      exit 1
    fi
    rm -rf .venv   # remove a half-created environment from an earlier failed attempt
    if ! "$PYTHON" -m venv .venv; then
      rm -rf .venv
      echo "Could not create .venv. On Debian/Ubuntu install the venv module first:" >&2
      echo "  sudo apt install python3-venv" >&2
      exit 1
    fi
  fi
  # a .venv made earlier by uv has no pip; add it
  .venv/bin/python -m pip --version >/dev/null 2>&1 || .venv/bin/python -m ensurepip --upgrade >/dev/null
  .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
fi

exec .venv/bin/streamlit run app.py "$@"
