#!/bin/bash
# Run only on loopback with separately provisioned private captures and credentials.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
: "${AXIOM_DATA_ROOT:?Set AXIOM_DATA_ROOT to the authorized complete capture root}"
python="${AXIOM_PYTHON:-python3}"
port="${AXIOM_PORT:-8765}"
for path in data/processed/cpi.sqlite data/raw/metadata/current_filters.json data/raw/publications/weights.xlsx; do
  if [[ ! -f "$AXIOM_DATA_ROOT/$path" ]]; then
    echo "Required CPI capture missing: $path" >&2
    exit 2
  fi
done
if [[ -L "$AXIOM_DATA_ROOT/data/raw" ]]; then
  echo 'The raw capture root must not be a symlink; source replay requires the authorized actual path.' >&2
  exit 2
fi
exec "$python" -m src.axiom.local_ui --sandbox --bind 127.0.0.1 --port "$port"
