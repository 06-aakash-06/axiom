#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$ROOT"

PYTHON_BIN="${PYTHON_BIN:-python3.13}"
VENV_PATH="${AXIOM_REVIEWER_VENV:-.venv-reviewer}"
DATA_MANIFEST="${AXIOM_REVIEWER_DATA_MANIFEST:-.axiom/reviewer-data.sha256}"
SEMANTIC_STORE=".axiom/semantic.sqlite"
START_SECONDS="$SECONDS"

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "Python 3.13.11 is required. Set PYTHON_BIN to that interpreter." >&2
  exit 2
fi
ACTUAL_VERSION="$("$PYTHON_BIN" -c 'import platform; print(platform.python_version())')"
if [[ "$ACTUAL_VERSION" != "3.13.11" ]]; then
  echo "Expected Python 3.13.11, found $ACTUAL_VERSION." >&2
  exit 2
fi
if [[ ! -f "$DATA_MANIFEST" ]]; then
  echo "Restore the authorized data bundle and its owner-supplied manifest first." >&2
  echo "Expected $DATA_MANIFEST with SHA-256 entries for data/raw/ and data/processed/." >&2
  exit 2
fi
if [[ -f "$SEMANTIC_STORE" ]]; then
  echo "An existing semantic store is present. Run this helper in a clean checkout; it will not replace the store." >&2
  exit 2
fi

if [[ ! -x "$VENV_PATH/bin/python" ]]; then
  "$PYTHON_BIN" -m venv "$VENV_PATH"
fi
"$VENV_PATH/bin/python" -m pip install --disable-pip-version-check -r requirements.lock
"$VENV_PATH/bin/python" -m pip install --disable-pip-version-check pytest==9.2.0

mkdir -p .axiom
chmod 700 .axiom
if [[ ! -f "$SEMANTIC_STORE" ]]; then
  "$VENV_PATH/bin/python" -m src.axiom.semantic_cli --store "$SEMANTIC_STORE" project
fi

"$VENV_PATH/bin/python" -m scripts.phase10.reviewer_preflight \
  --mode full --bundle-manifest "$DATA_MANIFEST" --semantic-store "$SEMANTIC_STORE"
"$VENV_PATH/bin/python" -m scripts.phase10.product_route_smoke
"$VENV_PATH/bin/python" -m scripts.phase10.reviewer_demo --store "$SEMANTIC_STORE"

ELAPSED_SECONDS="$((SECONDS - START_SECONDS))"
echo "Reviewer setup and captured-data read/replay completed in ${ELAPSED_SECONDS}s."
echo "Model calls: 0. External data requests: 0. Data restore/package download time is excluded."
