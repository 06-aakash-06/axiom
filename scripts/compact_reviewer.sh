#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
started="$SECONDS"
python_bin="${PYTHON_BIN:-python3.13}"
venv="${AXIOM_REVIEWER_VENV:-.venv-reviewer}"
command -v pdftotext >/dev/null
if [[ ! -x "$venv/bin/python" ]]; then
  "$python_bin" -m venv "$venv"
fi
"$venv/bin/python" -m pip install --disable-pip-version-check -q -r requirements.lock
"$venv/bin/python" -m scripts.compact_reviewer "$@"
"$venv/bin/python" -m scripts.recorded_fuel_replay
echo "Compact setup completed in $((SECONDS - started))s including dependency installation and source reacquisition."
printf 'Start Axiom with AXIOM_SEMANTIC_STORE=.axiom/compact-reviewer/semantic.sqlite %q -m src.axiom.local_ui --port 8765\n' "$venv/bin/python"
