"""Build, install or validate the private Axiom v1 snapshot bundle."""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
import shutil
import sqlite3
from stat import S_ISLNK
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

VERSION = 'axiom-research-data-v1'
MANIFEST = 'manifest.json'
REQUIRED = {'data/processed/cpi.sqlite', 'data/processed/economic.sqlite', 'stores/reviewed.sqlite',
            'data/raw/publications/retail_sample.pdf', 'data/raw/publications/weights.xlsx',
            'data/raw/publications/weights.xlsx.http.json', 'data/raw/metadata/current_filters.json',
            'data/raw/metadata/current_filters.json.http.json',
            'data/raw/publications/pandemic_2020.pdf', 'data/raw/publications/pandemic_2020.pdf.http.json',
            'data/raw/publications/ppac_october.pdf', 'data/raw/publications/ppac_october.pdf.http.json'}
MAX_BYTES = 2_000_000_000


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def relative(name):
    path = Path(name)
    if (path.is_absolute() or path.as_posix() != name or not path.parts or '..' in path.parts
            or '\\' in name or ':' in name or name == MANIFEST):
        raise ValueError(f'Invalid bundle member: {name}')
    return path


def manifest(raw):
    document = json.loads(raw)
    if not isinstance(document, dict) or document.get('version') != VERSION:
        raise ValueError(f'Expected data bundle {VERSION}.')
    files = document.get('files')
    if not isinstance(files, dict) or not REQUIRED <= files.keys() or len(files) > 5000:
        raise ValueError('Data manifest is incomplete.')
    size = 0
    for name, entry in files.items():
        relative(name)
        if (not isinstance(entry, dict) or type(entry.get('bytes')) is not int or entry['bytes'] <= 0
                or not isinstance(entry.get('sha256'), str) or len(entry['sha256']) != 64):
            raise ValueError(f'Invalid checksum entry: {name}')
        size += entry['bytes']
    if size > MAX_BYTES:
        raise ValueError('Data bundle exceeds the installation budget.')
    return files


def validate(root):
    files = manifest((root / MANIFEST).read_bytes())
    actual = set()
    for path in root.rglob('*'):
        if path.is_symlink():
            raise ValueError('Snapshot must not contain symlinks.')
        if path.is_file():
            actual.add(path.relative_to(root).as_posix())
    if actual != set(files) | {MANIFEST}:
        raise ValueError('Snapshot contains missing or unmanifested files.')
    for name, entry in files.items():
        path = root / relative(name)
        if (not path.resolve().is_relative_to(root.resolve()) or path.is_symlink() or not path.is_file()
                or path.stat().st_size != entry['bytes'] or digest(path) != entry['sha256']):
            raise ValueError(f'Missing or invalid snapshot member: {name}')
    return len(files)


def install(archive, target, expected_digest):
    if digest(archive) != expected_digest.lower():
        raise ValueError('Archive SHA-256 does not match the separately delivered checksum.')
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise ValueError('Choose a fresh installation directory.')
    with ZipFile(archive) as bundle, TemporaryDirectory(dir=target.parent) as temporary:
        members = bundle.infolist()
        names = {item.filename for item in members}
        meta = bundle.getinfo(MANIFEST)
        if meta.file_size > 2_000_000 or len(names) != len(members):
            raise ValueError('Invalid archive manifest or duplicate entries.')
        files = manifest(bundle.read(meta))
        if names != set(files) | {MANIFEST}:
            raise ValueError('Archive and manifest file lists differ.')
        stage = Path(temporary) / 'data'
        stage.mkdir()
        for item in members:
            name = item.filename
            if S_ISLNK(item.external_attr >> 16) or name != MANIFEST and item.file_size != files[name]['bytes']:
                raise ValueError(f'Invalid member type or size: {name}')
            dest = stage / (relative(name) if name != MANIFEST else MANIFEST)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(item) as source, dest.open('xb') as output:
                shutil.copyfileobj(source, output)
        count = validate(stage)
        stage.rename(target)
    return count


def source_members(root):
    paths = set(REQUIRED)
    with sqlite3.connect((root / 'data/processed/economic.sqlite').as_uri() + '?mode=ro', uri=True) as db:
        paths.update(row[0] for row in db.execute('SELECT DISTINCT path FROM artifact'))
    with sqlite3.connect((root / 'data/processed/cpi.sqlite').as_uri() + '?mode=ro', uri=True) as db:
        paths.update('data/raw/' + row[0] for row in db.execute('SELECT raw_path FROM source_page'))
        for table in ('release_observation', 'release_status_evidence'):
            paths.update('data/raw/publications/' + row[0] for row in
                         db.execute(f'SELECT DISTINCT document FROM {table} WHERE document IS NOT NULL'))
    publications = ['retail_sample.pdf', 'rbi_pass_through.html', 'launch.pdf', 'methodology.pdf']
    paths.update('data/raw/publications/' + name for name in publications)
    paths.update(name + '.http.json' for name in tuple(paths) if
                 name.startswith('data/raw/publications/') and (root / (name + '.http.json')).is_file())
    for pattern in ('research/phase6a/samples/mospi_wpi_*_2025_26.json',
                    'research/phase6a/metadata/mospi_wpi_*_2025_26.json',
                    'research/phase6a/derived/tn_fuel_crude_transport.json', 'data/processed/division_contributions.csv',
                    'data/raw/coverage.json', 'data/raw/evidence.json', 'data/raw/release_archive.json'):
        paths.update(path.relative_to(root).as_posix() for path in root.glob(pattern))
    for directory in ('research/phase6a/samples', 'research/phase6a/metadata'):
        paths.update(path.relative_to(root).as_posix() for path in (root / directory).glob('*kerala*')
                     if path.is_file())
    for name in sorted(paths):
        path = root / relative(name)
        if not path.resolve().is_relative_to(root) or not path.is_file():
            raise ValueError(f'Capture is missing or outside the supplied root: {name}')
        yield name, path


def build(root, target):
    paths = list(source_members(root))
    with ZipFile(target, 'x', compression=ZIP_DEFLATED, compresslevel=4) as bundle:
        entries = {}
        for name, path in paths:
            entries[name] = {'bytes': path.stat().st_size, 'sha256': digest(path)}
            bundle.write(path, name)
        bundle.writestr(MANIFEST, json.dumps({'version': VERSION, 'files': entries}, sort_keys=True, indent=2))
    return len(entries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    create = sub.add_parser('build')
    create.add_argument('source', type=Path)
    create.add_argument('archive', type=Path)
    create.add_argument('--private', required=True, action='store_true',
                        help='Acknowledge that the generated archive requires private handling.')
    unpack = sub.add_parser('install')
    unpack.add_argument('archive', type=Path)
    unpack.add_argument('target', type=Path)
    unpack.add_argument('--sha256', required=True)
    check = sub.add_parser('validate')
    check.add_argument('root', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'build':
            count = build(args.source.resolve(), args.archive)
            print(f'{digest(args.archive)}  {args.archive.name}')
        elif args.command == 'install':
            count = install(args.archive, args.target, args.sha256)
        else:
            count = validate(args.root)
        print(f'{VERSION}: {count} files {args.command} complete.', flush=True)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(2, f'Snapshot validation failed: {error}\n')


if __name__ == '__main__':
    main()
