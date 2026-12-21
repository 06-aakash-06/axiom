#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
PYTHON=${AXIOM_EVALUATOR_PYTHON:-.venv-evaluator/bin/python}
DATA=${AXIOM_EVALUATOR_DATA:-evaluator-data}
if [ ! -x "$PYTHON" ]; then
  echo 'Evaluator Python environment is missing. Run: python3.13 -m venv .venv-evaluator && .venv-evaluator/bin/pip install -r requirements.lock' >&2
  exit 2
fi
exec "$PYTHON" -m scripts.evaluator_launch \
  --data-root "$DATA" --research-root "$DATA" \
  --semantic-store "$DATA/stores/reviewed.sqlite" --reviewed-store "$DATA/stores/reviewed.sqlite" \
  --runtime "$DATA/runtime" --port "${AXIOM_EVALUATOR_PORT:-8765}" --calls "${AXIOM_EVALUATOR_CALLS:-40}"
