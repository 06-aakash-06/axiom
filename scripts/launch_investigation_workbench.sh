#!/bin/bash
set -euo pipefail
umask 077

checkout="$(cd "$(dirname "$0")/.." && pwd -P)"
owner="${AXIOM_OWNER_ROOT:-$HOME/Documents/Axiom-Final}"
product="$owner/Product"
source_root="${AXIOM_FULL_DATA_SOURCE:-$HOME/.codex/worktrees/axiom-definitive-full-data/Intern-2}"
reviewed="${AXIOM_REVIEWED_EVIDENCE_SOURCE:-$HOME/.codex/worktrees/69e7/Intern-2/.axiom/complete-agentic-slice/live/reviewed-copy.sqlite}"
python="${AXIOM_WORKBENCH_PYTHON:-$product/.venv-reviewer/bin/python}"
runtime="${AXIOM_WORKBENCH_RUNTIME:-$owner/Recovery/Runtime/investigation-workbench}"
pin=1d398e0f1d6944a9b75baebd0a8214dfea0e44ba

if [[ "$(git -C "$checkout" branch --show-current)" != "feature/end-to-end-investigation-workbench" ]] ||
   ! git -C "$checkout" merge-base --is-ancestor "$pin" HEAD; then
  echo "Use the enhanced feature checkout based on the submitted release." >&2
  exit 2
fi
if [[ ! -x "$python" ]]; then
  echo "The reviewer Python is unavailable at $python. Run Setup-Compact-Reviewer.command in Axiom-Final." >&2
  exit 2
fi
if [[ ! -r "$source_root/data/processed/cpi.sqlite" || ! -d "$source_root/data/raw" ]]; then
  echo "Full captures unavailable at $source_root. Trying the owner's compact captures."
  source_root="$product"
fi
if [[ ! -r "$source_root/data/processed/cpi.sqlite" || ! -d "$source_root/data/raw" ]]; then
  echo "No readable CPI database and raw capture directory in either runtime source." >&2
  exit 2
fi
if [[ ! -r "$reviewed" ]]; then
  echo "Historical reviewed SQLite unavailable. Demo will use pinned exports. Fresh graph execution requires the reviewed store."
fi
ui_store="$reviewed"
if [[ ! -r "$ui_store" ]]; then
  ui_store="$owner/Recovery/Runtime/full-data-demo/semantic.sqlite"
fi
if [[ ! -r "$ui_store" ]]; then
  ui_store="$product/.axiom/compact-reviewer/semantic.sqlite"
fi
if [[ ! -r "$ui_store" ]]; then
  echo "No prepared semantic store is available for the isolated UI." >&2
  exit 2
fi

mkdir -p "$runtime"
root="$(mktemp -d "$runtime/session.XXXXXX")"
mkdir "$root/data" "$root/research"
ln -s "$source_root/data/raw" "$root/data/raw"
# APFS clones avoid copying the whole dataset. Fall back on filesystems without clone support.
if ! cp -cR "$source_root/data/processed" "$root/data/processed" 2>/dev/null; then
  mkdir -p "$root/data/processed"
  cp -R "$source_root/data/processed/." "$root/data/processed/"
fi
ln -s "$checkout/artifacts" "$root/artifacts"
ln -s "$checkout/docs" "$root/docs"
for phase in phase6a phase9a; do
  if [[ -d "$source_root/research/$phase" ]]; then
    ln -s "$source_root/research/$phase" "$root/research/$phase"
  fi
done
cd "$checkout"
"$python" - "$ui_store" "$root/semantic.sqlite" "$reviewed" "$root/reviewed.sqlite" <<'PY'
from pathlib import Path
import sys
from scripts.final_agentic_fuel import snapshot

ui_source, ui_copy, historical, historical_copy = map(Path, sys.argv[1:])
snapshot(ui_source, ui_copy)
if historical.is_file():
    snapshot(historical, historical_copy)
PY
export AXIOM_DATA_ROOT="$root"
export AXIOM_SEMANTIC_STORE="$root/semantic.sqlite"
export AXIOM_WORKBENCH_REVIEWED_STORE="$root/reviewed.sqlite"
export AXIOM_WORKBENCH_RUNTIME="$runtime"
export AXIOM_PHASE9E_RUNTIME_LEDGER="$root/runtime.jsonl"
export AXIOM_DISCOVERY_MAX_MODEL_CALLS=0
export PYTHONDONTWRITEBYTECODE=1
unset AXIOM_DISCOVERY_MODEL AXIOM_EXPLORER_MODEL AXIOM_ADJUDICATOR_MODEL

echo "Post-submission Axiom Investigation Workbench"
echo "Isolated session: $root"
echo "Run receipts: $runtime/runs"
echo "Stop with Ctrl+C in this Terminal. An active execution may be interrupted."
if [[ "${AXIOM_SKIP_BROWSER:-0}" == "1" ]]; then
  exec "$python" -m src.axiom.local_ui --port "${AXIOM_WORKBENCH_PORT:-0}"
fi
exec "$python" -m src.axiom.local_ui --port "${AXIOM_WORKBENCH_PORT:-0}" --open-workbench
