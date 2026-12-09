"""Append-only local SQLite storage for complementary source captures."""
from collections import defaultdict
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs, urlsplit

from src.axiom.data import QueryError
from src.axiom.datasets import U
from src.axiom.economic_agriculture import report_rows
from src.axiom.economic_model import EconomicSeries, Geography, stable_id
from src.axiom.economic_sources import des_rows, wpi_catalogue, wpi_rows
from src.discovery.fixtures import ROOT

STORE = ROOT / 'data/processed/economic.sqlite'

SCHEMA = """
CREATE TABLE IF NOT EXISTS capture (
    id TEXT PRIMARY KEY, dataset TEXT NOT NULL, retrieved_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS capture_dataset ON capture(dataset, retrieved_at, id);
CREATE TABLE IF NOT EXISTS artifact (
    capture_id TEXT NOT NULL REFERENCES capture(id),
    id TEXT NOT NULL, url TEXT NOT NULL, path TEXT NOT NULL, digest TEXT NOT NULL,
    retrieved_at TEXT NOT NULL, version TEXT NOT NULL, bytes INTEGER NOT NULL,
    PRIMARY KEY(capture_id, id)
);
CREATE TABLE IF NOT EXISTS series (
    id TEXT PRIMARY KEY, dataset TEXT NOT NULL, code TEXT NOT NULL, label TEXT NOT NULL,
    area TEXT NOT NULL, frequency TEXT NOT NULL, measure TEXT NOT NULL, unit TEXT NOT NULL,
    definition TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS series_catalogue ON series(dataset, code, area, id);
CREATE TABLE IF NOT EXISTS observation (
    capture_id TEXT NOT NULL, series_id TEXT NOT NULL REFERENCES series(id),
    period TEXT NOT NULL, artifact_id TEXT NOT NULL, locator TEXT NOT NULL,
    value TEXT, status TEXT NOT NULL, fields TEXT NOT NULL,
    PRIMARY KEY(capture_id, series_id, period),
    UNIQUE(capture_id, artifact_id, locator),
    FOREIGN KEY(capture_id, artifact_id) REFERENCES artifact(capture_id, id)
) WITHOUT ROWID;
"""


@dataclass(frozen=True)
class Artifact:
    dataset: str
    path: str
    url: str
    sha256: str
    retrieved_at: str
    bytes: int
    version: str = U

    @property
    def id(self):
        return stable_id(self.dataset, self.url, self.sha256, self.retrieved_at, self.version)

    def read(self, root):
        path = (root / self.path).resolve()
        if not path.is_relative_to(root.resolve()):
            raise QueryError(f'Artifact path escapes the source root: {self.path}')
        body = path.read_bytes()
        if len(body) != self.bytes or sha256(body).hexdigest() != self.sha256:
            raise QueryError(f'Source bytes or SHA-256 mismatch for {self.path}.')
        return body


def connect_store(path, *, write=False):
    path = Path(path).resolve()
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path.as_uri() + ('?mode=rwc' if write else '?mode=ro'),
                         uri=True, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db


@contextmanager
def reader(path):
    with closing(connect_store(path)) as db:
        with db:
            yield db


def decode_series(definition):
    data = json.loads(definition)
    data['area'] = Geography(data['area']['level'], tuple(data['area']['path']))
    data['category_path'] = tuple(map(tuple, data['category_path']))
    return EconomicSeries(**data)


def validate_pages(entries):
    groups = defaultdict(list)
    for artifact, body in entries:
        query = parse_qs(urlsplit(artifact.url).query)
        page = int(query.pop('page')[0])
        key = tuple(sorted((k, tuple(v)) for k, v in query.items()))
        response = json.loads(body)
        metadata = response['meta_data']
        if metadata['page'] != page:
            raise QueryError('WPI request page does not match response page.')
        groups[key].append((page, metadata['totalPages'], metadata['totalRecords'],
                            metadata['recordPerPage'], len(response['data'])))
    for pages in groups.values():
        _, count, total, limit, _ = pages[0]
        if (count <= 0 or total <= 0 or limit <= 0
                or sorted(p[0] for p in pages) != list(range(1, count + 1))
                or any(p[1:4] != (count, total, limit) or p[4] != min(limit, total - (p[0] - 1) * limit)
                       or p[4] <= 0 for p in pages)
                or sum(p[-1] for p in pages) != total):
            raise QueryError('WPI pages do not reconcile to the publisher pagination metadata.')


def extract(dataset, artifact, body, catalogue):
    try:
        if dataset in {'kerala_market', 'kerala_des'}:
            yield from des_rows(body, dataset)
        elif dataset == 'wpi':
            yield from wpi_rows(body, artifact.url, catalogue)
        elif dataset == 'kerala_agriculture':
            yield from report_rows(body)
    except (ValueError, KeyError, TypeError) as error:
        raise QueryError(f'{artifact.path}: {error}') from error


def ingest(path, manifest, *, root=None):
    """Verify input bytes, validate source keys and commit all datasets atomically."""
    manifest = Path(manifest)
    root = Path(root) if root else manifest.parent
    spec = json.loads(manifest.read_text())
    if spec['schema'] != 1 or not spec['captures']:
        raise QueryError('Expected a nonempty economic source manifest with schema 1.')
    grouped = defaultdict(list)
    for entry in spec['captures']:
        artifact = Artifact(**entry)
        if artifact.dataset not in {'kerala_market', 'kerala_des', 'wpi_catalogue', 'wpi', 'kerala_agriculture'}:
            raise QueryError(f'Unsupported source adapter {artifact.dataset}.')
        grouped[artifact.dataset].append((artifact, artifact.read(root)))
    if any(len(grouped[key]) > 1 for key in ('kerala_market', 'kerala_des', 'kerala_agriculture')):
        raise QueryError('Supply separate manifests for distinct DES captures.')
    catalogue_entries = grouped.pop('wpi_catalogue', [])
    if bool(catalogue_entries) != bool(grouped['wpi']) or len(catalogue_entries) > 1:
        raise QueryError('Each WPI snapshot requires one official category catalogue.')
    catalogue = None
    if catalogue_entries:
        catalogue = wpi_catalogue(catalogue_entries[0][1])
        validate_pages(grouped['wpi'])
    receipts = {}
    with closing(connect_store(path, write=True)) as db:
        db.executescript(SCHEMA)
        db.execute('BEGIN IMMEDIATE')
        with db:
            for dataset, entries in sorted(grouped.items()):
                if not entries:
                    continue
                support = catalogue_entries if dataset == 'wpi' else []
                receipts[dataset] = insert_capture(db, dataset, entries, support, catalogue, root)
    return receipts


def insert_capture(db, dataset, entries, support, catalogue, root):
    artifacts = [artifact for artifact, _ in entries + support]
    id_list = sorted(artifact.id for artifact in artifacts)
    if len(id_list) != len(set(id_list)):
        raise QueryError(f'Duplicate artifact in {dataset} capture.')
    capture_id = stable_id(dataset, *id_list)
    if db.execute('SELECT 1 FROM capture WHERE id=?', (capture_id,)).fetchone():
        return {'capture_id': capture_id, 'inserted': False}
    db.execute('INSERT INTO capture VALUES (?,?,?)',
               (capture_id, dataset, max(a.retrieved_at for a in artifacts)))
    db.executemany('INSERT INTO artifact VALUES (?,?,?,?,?,?,?,?)', (
        (capture_id, a.id, a.url, str((root / a.path).resolve().relative_to(ROOT))
         if (root / a.path).resolve().is_relative_to(ROOT) else str((root / a.path).resolve()),
         a.sha256, a.retrieved_at, a.version, a.bytes)
        for a in artifacts))
    count, missing = 0, 0
    definitions = {}
    for artifact, body in entries:
        for row in extract(dataset, artifact, body, catalogue):
            series = row.series
            series_id = series.id
            if series_id not in definitions:
                definitions[series_id] = series
                db.execute('INSERT INTO series VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING',
                           (series_id, dataset, series.code, series.label, json.dumps(series.area.key),
                            series.frequency, series.measure, series.unit, json.dumps(asdict(series))))
                definition = db.execute('SELECT definition FROM series WHERE id=?', (series_id,)).fetchone()[0]
                if decode_series(definition) != series:
                    raise QueryError(f'Series metadata conflict for {series.code}.')
            elif definitions[series_id] != series:
                raise QueryError(f'Inconsistent native metadata for {series.code}.')
            try:
                db.execute('INSERT INTO observation VALUES (?,?,?,?,?,?,?,?)',
                           (capture_id, series_id, row.period, artifact.id, row.locator, row.value,
                            row.publication_status, json.dumps(row.fields)))
            except sqlite3.IntegrityError as error:
                raise QueryError(f'Duplicate or invalid {dataset} key for {series.code!r}, '
                                 f'{series.area.path}, {row.period} at {row.locator}.') from error
            count += 1
            missing += row.value is None
    if not count:
        raise QueryError(f'No rows in {dataset} capture.')
    return {'capture_id': capture_id, 'inserted': True, 'source_rows': count,
            'missing_values': missing, 'series': len(definitions)}
