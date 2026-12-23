"""Validate a portable data bundle and start a local or containerized workspace."""
from hashlib import file_digest
import os
from pathlib import Path
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

from evaluator_launch import prepare
from research_data import validate


def _bootstrap_cpi_only(captures: Path, runtime: Path) -> Path:
    """Download (if configured) and validate a MoSPI Category A CPI-only bundle."""
    cpi_db = captures / 'data/processed/cpi.sqlite'
    url = os.environ.get('AXIOM_CPI_ONLY_URL', '').strip()
    expected_sha = os.environ.get('AXIOM_CPI_ONLY_SHA256', '').strip().lower()
    if not cpi_db.is_file():
        if not url or not expected_sha:
            raise SystemExit('Startup failed: CPI-only bundle missing and AXIOM_CPI_ONLY_URL/SHA256 not set.')
        captures.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=captures.parent) as tmp:
            archive = Path(tmp) / 'cpi-bundle.zip'
            print(f'Downloading CPI-only bundle from {url}...', flush=True)
            with urlopen(url, timeout=180) as resp, archive.open('wb') as out:
                shutil.copyfileobj(resp, out)
            with archive.open('rb') as f:
                actual = file_digest(f, 'sha256').hexdigest()
            if actual != expected_sha:
                raise SystemExit(f'Startup failed: CPI-only bundle SHA-256 mismatch ({actual} != {expected_sha}).')
            with ZipFile(archive) as zf:
                for member in zf.infolist():
                    rel = Path(member.filename)
                    if rel.is_absolute() or '..' in rel.parts:
                        raise SystemExit(f'Startup failed: unsafe zip member {member.filename}')
                zf.extractall(captures)
    required = [
        cpi_db,
        captures / 'data/raw/metadata/current_filters.json',
        captures / 'data/raw/publications/weights.xlsx',
    ]
    for path in required:
        if not path.is_file():
            raise SystemExit(f'Startup failed: missing CPI-only file {path}')
    raw_cpi = captures / 'data/raw/cpi'
    if not raw_cpi.is_dir():
        raise SystemExit(f'Startup failed: missing raw CPI directory {raw_cpi}')
    runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
    return captures


def main():
    cpi_only = os.environ.get('AXIOM_CPI_ONLY', '').strip().lower() in {'1', 'true', 'yes'}
    captures = Path(os.environ.get('AXIOM_BUNDLE_ROOT', 'evaluator-data')).resolve()
    runtime = Path(os.environ.get('AXIOM_RUNTIME_ROOT', '.axiom/research-platform')).resolve()
    if not shutil.which('pdftotext'):
        raise SystemExit('Startup failed: install Poppler (pdftotext is required).')
    if cpi_only:
        root = _bootstrap_cpi_only(captures, runtime)
        os.environ.update(AXIOM_DATA_ROOT=str(root), AXIOM_WORKBENCH_RUNTIME=str(runtime))
        print(f'Validated MoSPI Category A CPI-only bundle at {root}.', flush=True)
    else:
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
