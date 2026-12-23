"""Read publisher workbook item weights without inferring equality to API weights."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from urllib.parse import urlsplit

from openpyxl import load_workbook
from src.discovery.fixtures import ROOT


@dataclass(frozen=True)
class WorkbookWeight:
    code: str
    all_india_share: Decimal
    worksheet_rows: tuple[int, ...]
    worksheet_entries: tuple[tuple[int, str, str, str, str], ...]


@dataclass(frozen=True)
class WorkbookWeightSet:
    source_uri: str
    sha256: str
    retrieved_at: str | None
    geography: str
    sector: str
    weights: tuple[WorkbookWeight, ...]


def read_workbook_weights(codes, geography, sector, *, raw_root=None, level='item'):
    """Sum exact stored decimal shares over the requested geography/sector.

    These are shares in the national basket, not within-state shares. They are
    not interchangeable with the observation-page weights without an explicitly
    disclosed precision policy. Missing and duplicate workbook rows fail closed.
    """
    codes = tuple(codes)
    if level not in {'item','sub_class'}:
        raise ValueError('Unsupported workbook aggregation level.')
    if not codes or len(codes) != len(set(codes)) or len(codes) > 400:
        raise ValueError('Require 1–400 distinct native item codes.')
    if sector not in {'Rural','Urban','Combined'} or not isinstance(geography, str) or not geography:
        raise ValueError('Invalid workbook geography or sector.')
    root = Path(raw_root or ROOT / 'data/raw').resolve()
    workbook_path = (root / 'publications/weights.xlsx').resolve()
    metadata_path = (root / 'publications/weights.xlsx.http.json').resolve()
    if not workbook_path.is_relative_to(root) or not metadata_path.is_relative_to(root):
        raise ValueError('Workbook source escapes the raw root.')
    metadata = json.loads(metadata_path.read_bytes())
    url = urlsplit(metadata.get('source_url',''))
    body = workbook_path.read_bytes()
    if (url.scheme != 'https' or url.hostname != 'www.mospi.gov.in' or url.username or url.password
            or metadata.get('status') != 200 or metadata.get('sha256') != sha256(body).hexdigest()):
        raise ValueError('Workbook publisher identity or digest mismatch.')
    selected_sectors = {'1','2'} if sector == 'Combined' else ({'1'} if sector == 'Rural' else {'2'})
    selected = set(codes); totals = {code:Decimal(0) for code in codes}; locations = {code:[] for code in codes}
    entries = {code:[] for code in codes}
    identities = set()
    book = load_workbook(BytesIO(body), read_only=True, data_only=True)
    try:
        sheet = book['5.3d']
        for number, row in enumerate(sheet.iter_rows(min_row=5, values_only=True),5):
            if len(row) < 15: raise ValueError('Malformed workbook row.')
            state_code, label, sector_code, item_code = str(row[0]), row[1], str(row[2]), row[4]
            code = item_code if level == 'item' else row[5]
            if code not in selected or sector_code not in selected_sectors or (geography != 'All India' and label != geography):
                continue
            if not isinstance(item_code,str) or not item_code:
                raise ValueError('Workbook row lacks a native item identity.')
            identity = (state_code, sector_code, item_code)
            if identity in identities: raise ValueError('Duplicate workbook weight identity.')
            identities.add(identity)
            try: value = Decimal(str(row[13]))
            except (InvalidOperation, ValueError): raise ValueError('Invalid workbook weight.') from None
            if not value.is_finite() or value < 0: raise ValueError('Invalid workbook weight.')
            totals[code] += value
            locations[code].append(number)
            if not isinstance(label, str) or not label or state_code == 'None':
                raise ValueError('Workbook weight lacks a native geography identity.')
            entry = (number, state_code, label, sector_code, str(value))
            entries[code].append(entry if level == 'item' else (*entry, item_code))
    finally:
        book.close()
    if any(not locations[code] or totals[code] <= 0 for code in codes):
        raise ValueError('Workbook weight or constituent is missing.')
    source_uri = url._replace(query='', fragment='').geturl()
    return WorkbookWeightSet(source_uri, metadata['sha256'], metadata.get('retrieved_at_utc'), geography, sector,
                             tuple(WorkbookWeight(code,totals[code],tuple(locations[code]),tuple(entries[code])) for code in codes))
