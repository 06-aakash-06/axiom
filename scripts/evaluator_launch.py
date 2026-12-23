"""Launch an isolated evaluator session from explicitly supplied capture roots."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def prepare(data, research, store, runtime, reviewed=None):
    data, research, store = (Path(p).expanduser().resolve() for p in (data, research, store))
    economic = data / 'data/processed/economic.sqlite'
    cpi = data / 'data/processed/cpi.sqlite'
    for path in (economic, cpi, data / 'data/raw', research / 'research/phase9a/samples', store):
        if not path.exists():
            raise ValueError(f'Required evaluator input is missing: {path}')
    # All source references for the economic catalogue are checked before enabling it.
    with sqlite3.connect(f'{economic.as_uri()}?mode=ro', uri=True) as db:
        artifacts = list(db.execute('SELECT DISTINCT path,digest FROM artifact'))
    failures = []
    for name, expected in artifacts:
        rel = Path(name)
        if rel.is_absolute() or '..' in rel.parts:
            failures.append(f'unsafe source path: {name}')
            continue
        base = research if rel.parts[:2] == ('research', 'phase9a') else data
        path = base / rel
        if not path.is_file() or sha(path) != expected:
            failures.append(f'missing or hash mismatch: {name}')
    if failures:
        raise ValueError('Source validation failed; no unverified evaluator session started:\n' + '\n'.join(failures))
    root = Path(tempfile.mkdtemp(prefix='session-', dir=runtime))
    (root / 'data').mkdir()
    (root / 'research').mkdir()
    # Publisher replay rejects paths traversing symlinks. Keep a private copy,
    # leaving the supplied capture root untouched and read-only to the session.
    raw_source = data / 'data/raw'
    if raw_source.is_symlink() or any(p.is_symlink() for p in raw_source.rglob('*')):
        raise ValueError('The raw capture tree must not contain symlinks.')
    raw_copy = root / 'data/raw'
    shutil.copytree(raw_source, raw_copy, symlinks=False)
    for path in raw_copy.rglob('*'):
        path.chmod(0o500 if path.is_dir() else 0o400)
    raw_copy.chmod(0o500)
    shutil.copytree(data / 'data/processed', root / 'data/processed')
    (root / 'research/phase9a').symlink_to(research / 'research/phase9a', target_is_directory=True)
    if (data / 'research/phase6a').is_dir():
        (root / 'research/phase6a').symlink_to(data / 'research/phase6a', target_is_directory=True)
    for name in ('artifacts', 'docs'):
        (root / name).symlink_to(Path(__file__).resolve().parents[1] / name, target_is_directory=True)
    for source, dest in ((store, root / 'semantic.sqlite'), (Path(reviewed).expanduser().resolve() if reviewed else store, root / 'reviewed.sqlite')):
        with sqlite3.connect(f'{source.as_uri()}?mode=ro', uri=True) as src, sqlite3.connect(dest) as dst:
            src.backup(dst)
    return root, len(artifacts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', required=True, help='Directory containing data/raw and data/processed')
    parser.add_argument('--research-root', required=True, help='Directory containing research/phase9a/samples')
    parser.add_argument('--semantic-store', required=True, help='Prepared semantic SQLite store')
    parser.add_argument('--reviewed-store', help='Historical reviewed SQLite store for Transport')
    parser.add_argument('--runtime', required=True, help='Private directory for isolated sessions')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--calls', type=int, default=40, choices=range(1, 101), metavar='1..100')
    args = parser.parse_args()
    runtime = Path(args.runtime).expanduser().resolve()
    runtime.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        root, checked = prepare(args.data_root, args.research_root, args.semantic_store, runtime, args.reviewed_store)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(2, f'Evaluator prerequisites failed: {error}\n')
    os.environ.update(AXIOM_DATA_ROOT=str(root), AXIOM_SEMANTIC_STORE=str(root / 'semantic.sqlite'),
                      AXIOM_WORKBENCH_REVIEWED_STORE=str(root / 'reviewed.sqlite'),
                      AXIOM_WORKBENCH_RUNTIME=str(runtime), AXIOM_PHASE9E_RUNTIME_LEDGER=str(root / 'runtime.jsonl'),
                      AXIOM_FACTUAL_SESSION_CALLS=str(args.calls), AXIOM_FACTUAL_SESSION_TOKENS=str(args.calls * 180),
                      AXIOM_DISCOVERY_MAX_MODEL_CALLS='0', PYTHONDONTWRITEBYTECODE='1')
    for key in ('AXIOM_DISCOVERY_MODEL', 'AXIOM_EXPLORER_MODEL', 'AXIOM_ADJUDICATOR_MODEL'):
        os.environ.pop(key, None)
    print(f'Validated {checked} economic source artifacts. Session: {root}', flush=True)
    print(f'Factual model budget: {args.calls} calls; restart to create a new session.', flush=True)
    os.execv(sys.executable, [sys.executable, '-m', 'src.axiom.local_ui', '--port', str(args.port)])


if __name__ == '__main__':
    main()
