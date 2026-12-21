"""Validate a portable data bundle and start a local or containerized workspace."""
import os
from pathlib import Path
import shutil
import sqlite3
import sys

from evaluator_launch import prepare
from research_data import validate


def main():
    captures = Path(os.environ.get('AXIOM_BUNDLE_ROOT', 'evaluator-data')).resolve()
    runtime = Path(os.environ.get('AXIOM_RUNTIME_ROOT', '.axiom/research-platform')).resolve()
    if not shutil.which('pdftotext'):
        raise SystemExit('Startup failed: install Poppler (pdftotext is required).')
    try:
        count = validate(captures)
        runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
        root, economic_count = prepare(captures, captures, captures / 'stores/reviewed.sqlite', runtime)
    except (OSError, ValueError, sqlite3.Error) as error:
        raise SystemExit(f'Startup failed: {error}') from error
    print(f'Validated {count} bundle files and {economic_count} economic source artifacts.', flush=True)
    os.environ.update(AXIOM_DATA_ROOT=str(root), AXIOM_SEMANTIC_STORE=str(root / 'semantic.sqlite'),
                      AXIOM_WORKBENCH_REVIEWED_STORE=str(root / 'reviewed.sqlite'),
                      AXIOM_WORKBENCH_RUNTIME=str(runtime), AXIOM_PHASE9E_RUNTIME_LEDGER=str(root / 'runtime.jsonl'))
    port = os.environ.get('AXIOM_PORT', '8765')
    bind = '0.0.0.0' if 'AXIOM_PUBLISHED_PORT' in os.environ else '127.0.0.1'
    os.execv(sys.executable, [sys.executable, '-m', 'src.axiom.local_ui', '--bind', bind,
                             '--port', port, '--published-port', os.environ.get('AXIOM_PUBLISHED_PORT', port)])


if __name__ == '__main__':
    main()
