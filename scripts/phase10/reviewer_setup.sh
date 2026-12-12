#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$ROOT"

PYTHON_BIN="${PYTHON_BIN:-python3.13}"
VENV_PATH="${AXIOM_REVIEWER_VENV:-.venv-reviewer}"
DATA_MANIFEST="${AXIOM_REVIEWER_DATA_MANIFEST:-}"
MANIFEST_SHA256="${AXIOM_REVIEWER_MANIFEST_SHA256:-}"
SEMANTIC_STORE=".axiom/phase10/reviewer/semantic.sqlite"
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
if [[ -z "$DATA_MANIFEST" || ! -f "$DATA_MANIFEST" || -L "$DATA_MANIFEST" ]]; then
  echo "Restore the authorized data bundle and its original owner-supplied manifest first." >&2
  echo "Set AXIOM_REVIEWER_DATA_MANIFEST to that manifest path." >&2
  exit 2
fi
if [[ ! "$MANIFEST_SHA256" =~ ^[[:xdigit:]]{64}$ ]]; then
  echo "Set AXIOM_REVIEWER_MANIFEST_SHA256 to the trusted out-of-band SHA-256 of the original manifest." >&2
  echo "A checksum generated from the restored files is not a trust anchor." >&2
  exit 2
fi
if [[ -e "$SEMANTIC_STORE" ]]; then
  echo "The isolated reviewer semantic store already exists; this helper will not replace it." >&2
  exit 2
fi

if [[ ! -x "$VENV_PATH/bin/python" ]]; then
  "$PYTHON_BIN" -m venv "$VENV_PATH"
fi
"$VENV_PATH/bin/python" -m pip install --disable-pip-version-check -r requirements.lock
"$VENV_PATH/bin/python" -m pip install --disable-pip-version-check pytest==9.2.0

"$VENV_PATH/bin/python" -m scripts.phase10.reviewer_preflight \
  --mode full --bundle-manifest "$DATA_MANIFEST" \
  --bundle-manifest-sha256 "$MANIFEST_SHA256" --semantic-store "$SEMANTIC_STORE" \
  --allow-unprojected-semantic
mkdir -p .axiom .axiom/phase10 .axiom/phase10/reviewer
chmod 700 .axiom .axiom/phase10 .axiom/phase10/reviewer
"$VENV_PATH/bin/python" -m src.axiom.semantic_cli --store "$SEMANTIC_STORE" project
"$VENV_PATH/bin/python" -m scripts.phase10.reviewer_preflight \
  --mode full --bundle-manifest "$DATA_MANIFEST" \
  --bundle-manifest-sha256 "$MANIFEST_SHA256" --semantic-store "$SEMANTIC_STORE"
"$VENV_PATH/bin/python" -m scripts.phase10.product_route_smoke
"$VENV_PATH/bin/python" -m scripts.phase10.reviewer_demo --store "$SEMANTIC_STORE"

ELAPSED_SECONDS="$((SECONDS - START_SECONDS))"
echo "Reviewer setup and captured-data read/replay completed in ${ELAPSED_SECONDS}s."
echo "Model calls: 0. Official economic-data requests: 0. Python package-index access may occur."
echo "Data restore is performed before this timer. Dependency installation is included only when packages are uncached."
