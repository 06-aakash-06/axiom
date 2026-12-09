"""Reconcile stored records against source bytes and report actual Phase 9B coverage."""
import argparse
from collections import defaultdict
import csv
from dataclasses import asdict
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

from src.axiom.data import QueryError
from src.axiom.datasets import FrozenDatasets, WPI
from src.axiom.dataset_qualification import VintagePolicy
from src.axiom.economic_catalogue import EconomicCatalogue, SeriesFilter
from src.axiom.economic_model import Geography, calendar_periods
from src.axiom.economic_qualification import assess, publication_qualification
from src.axiom.economic_sources import INDIA, KERALA
from src.axiom.economic_store import STORE, reader
from src.discovery.fixtures import ROOT, STORE as CPI_STORE, digest
from src.releases import references_from_pdf

PHASE = ROOT / 'artifacts/phase9b'
MANIFESTS = ((PHASE / 'pinned-manifest.json', ROOT),
             (PHASE / 'wpi-bulk-manifest.json', ROOT / 'data/raw/phase9b/wpi-bulk'))
WPI_MONTHS = dict(zip(('January', 'February', 'March', 'April', 'May', 'June', 'July',
                       'August', 'September', 'October', 'November', 'December'), range(1, 13), strict=True))


def check(condition, message):
    if not condition:
        raise QueryError(message)


def rows_for(db, capture):
    return db.execute("""
        SELECT o.*,a.path,a.digest,a.url,s.code,s.label,s.area,s.unit,s.measure,s.frequency,s.definition
        FROM observation o
        JOIN artifact a ON a.capture_id=o.capture_id AND a.id=o.artifact_id
        JOIN series s ON s.id=o.series_id
        WHERE o.capture_id=?
    """, (capture,)).fetchall()


def summaries(rows):
    definitions = {row['series_id']: json.loads(row['definition']) for row in rows}
    areas = {tuple(json.loads(row['area'])) for row in rows}
    by_series = defaultdict(list)
    for row in rows:
        by_series[row['series_id']].append(row['period'])
    gaps = 0
    for key, native_periods in by_series.items():
        spec = definitions[key]
        expected = calendar_periods(min(native_periods), max(native_periods), spec['frequency'], spec['calendar'])
        gaps += len(expected) - len(native_periods)
    periods = {}
    for frequency in sorted({row['frequency'] for row in rows}):
        observed = sorted({row['period'] for row in rows if row['frequency'] == frequency and row['value'] is not None})
        periods[frequency] = {'first': observed[0], 'last': observed[-1], 'observed_periods': len(observed)}
    return {
        'source_slots': len(rows), 'nonmissing_values': sum(row['value'] is not None for row in rows),
        'missing_values': sum(row['value'] is None for row in rows), 'native_codes': len({r['code'] for r in rows}),
        'native_labels': len({r['label'] for r in rows}),
        'series': len(definitions), 'internal_absent_periods': gaps, 'geographies': len(areas),
        'geography_levels': sorted({a[0] for a in areas}),
        'districts_including_centre_parents': len({a[3] for a in areas if a[0] in {'district', 'market_centre'}}),
        'measurements': sorted({r['measure'] for r in rows}),
        'units': sorted({r['unit'] for r in rows}),
        'periods': periods, 'unknown_units': sum(r['unit'] == 'unknown' for r in rows),
        'unknown_dataset_status': sum(r['status'] == 'unknown' for r in rows),
    }


def reconcile_des(dataset, rows):
    market = dataset == 'kerala_market'
    period = 'Period Begin Date' if market else 'Month Begin Date'
    price = 'Avg Price' if market else 'Current Interval Average Price'
    raw_path = ROOT / rows[0]['path']
    check(digest(raw_path) == rows[0]['digest'], f'{dataset} source hash')
    stored = {r['locator']: r for r in rows}
    with raw_path.open(encoding='utf-8-sig', newline='') as file:
        for line, source in enumerate(csv.DictReader(file), 2):
            row = stored.pop(f'CSV line {line}')
            geo = (['market_centre', 'India', 'Kerala', source['District'], source['Centre']]
                   if market else ['state_or_ut', 'India', 'Kerala'])
            check((row['code'], row['period'], json.loads(row['area']), Decimal(row['value'])) ==
                  (source['Item'], source[period][:7], geo, Decimal(source[price])),
                  f'{dataset} source row {line} differs')
            check(json.loads(row['definition'])['native_unit'] == source[price + ' Unit'],
                  f'{dataset} source unit differs on row {line}')
            if not market:
                originals = {k: source[k] for k in source if k.startswith('Prev')}
                check(all(dict(json.loads(row['fields']))[k] == v for k, v in originals.items()),
                      f'{dataset} lag fields differ on row {line}')
    check(not stored, f'{dataset} reconciliation has extra stored rows')
    return len(rows)


def reconcile_wpi(rows):
    pages = {}
    for row in rows:
        if row['path'] not in pages:
            path = ROOT / row['path']
            check(digest(path) == row['digest'], f'WPI source hash on {path.name}')
            pages[row['path']] = json.loads(path.read_bytes())['data']
        index = int(row['locator'].split()[-1]) - 1
        src = pages[row['path']][index]
        label = next(src[k] for k in ('item', 'sub_sub_group', 'sub_group', 'group', 'major_group') if src[k])
        check((row['label'], row['period'], row['value']) ==
              (label, f"{src['year']}-{WPI_MONTHS[src['month']]:02}", src['index_value']),
              f"WPI source reconciliation failed on {row['locator']}")
    check(sum(map(len, pages.values())) == len(rows), 'WPI extra or missing source rows')
    return len(rows)


def price_examples(data, dataset, codes, *, area=None):
    results = []
    for code in codes:
        options = data.series(SeriesFilter(dataset, code=code, area=area), limit=1)
        check(bool(options.series), f'No native series for {code}')
        series = options.series[0]
        coverage = data.coverage(series)
        row = data.retrieve(series, coverage.observed[-1])
        results.append(example(row))
    return results


def example(row):
    check(row.value is not None, 'Only observed values may appear in examples')
    return {
        'dataset': row.series.dataset, 'code': row.series.code, 'label': row.series.label,
        'geography': row.series.area.key, 'measure': row.series.measure, 'period': row.period,
        'value': str(Decimal(row.value.numerator) / Decimal(row.value.denominator)),
        'unit': row.series.unit, 'capture': row.capture_id,
        'source_sha256': row.source.digest, 'locator': row.locators[0],
        'status': row.publication_status,
    }


def agriculture(data):
    cases = [
        ('C:Coconut', KERALA, 'production', '2024-25', '5149.25', 'million nuts', 'Table C row 3'),
        ('C:Cotton', KERALA, 'production', '2024-25', '32', '170 kg bale', 'Table C row 9'),
        ('3:Coconut', Geography('district', ('India', 'Kerala', 'Kannur')),
         'yield', '2024-25', '6191', 'nuts/hectare', 'Table 3 row 13'),
        ('3:Paddy (Total)', Geography('district', ('India', 'Kerala', 'Palakkad')),
         'production', '2024-25', '215243.573', 'tonne', 'Table 3 row 9'),
        ('15:Paddy Local - Nadan - Quintal', KERALA,
         'price', '2024-12', '2605.00', 'INR/quintal', 'Table 15 row 1'),
        ('15:Rubber - Garbled - Quintal', KERALA, 'price', '2025-06', '19600.00',
         'INR/quintal', 'Table 15 row 24'),
    ]
    results = []
    for code, area, measure, period, value, unit, locator in cases:
        series = data.resolve(SeriesFilter('kerala_agriculture', code=code, area=area, measure=measure))
        row = data.retrieve(series, period)
        check((row.value, series.unit) == (Fraction(value), unit) and locator in row.locators[0],
              f'Agricultural statistics PDF check failed for {code}')
        results.append(example(row))
    return results


def references(data):
    published = references_from_pdf()
    cases = [
        ('2026-10', 'All India', 'GENERAL', 'CPI (General)', '110.05', '6.09'),
        ('2026-09', 'All India', 'GENERAL', 'CPI (General)', '109.49', '5.54'),
        ('2026-10', 'All India', '01', 'Food and beverages', '112.78', '8.51'),
        ('2026-10', 'Tamil Nadu', 'GENERAL', 'CPI (General)', '111.01', '7.29'),
    ]
    results = []
    for period, area, code, label, index, yoy in cases:
        zone = INDIA if area == 'All India' else Geography('state_or_ut', ('India', area))
        check(published[period, area, label] == (Decimal(index), Decimal(yoy)),
              f'Assignment reference PDF check failed for {area} {label} {period}')
        for measure, value in (('index', index), ('yoy', yoy)):
            series = data.resolve(SeriesFilter('cpi', code=code, area=zone, population='Combined',
                                              measure=measure, native_edition='Current'))
            captured = data.retrieve(series, period)
            as_issued = data.retrieve(series, period, publication_edition='latest:2026-11-12')
            check(as_issued.value == captured.value == Fraction(value) and as_issued.vintage == '2026-11-12',
                  'CPI capture/pinned-vintage disagreement')
            results.append(example(as_issued) | {'publication_vintage': as_issued.vintage})
    return results


def panel(data):
    scope = 'kerala_market'
    windows = ('2023-01', '2026-11')
    panels = {}
    for label in ('Coconut Oil (Nadan) (Quintal)', 'Coconut Without Husk (W O H) (Quintal)'):
        series = data.series(SeriesFilter(scope, code=label), limit=200)
        check(series.next_offset is None, 'Panel requires pagination')
        panels[label] = {
            item.area: item for item in series.series
            if not data.coverage(item, start=windows[0], end=windows[1]).missing
        }
    left, right = panels.values()
    shared = sorted(left.keys() & right.keys(), key=lambda g: g.key)
    overlaps = {}
    for area in shared:
        match = data.intersection(left[area], right[area])
        check(match.exact_geography and len(match.periods) == 47, 'Unexpected same-centre temporal overlap')
        overlaps[area] = match
    check((len(left), len(right), len(shared)) == (19, 13, 7), 'Phase 9A panel counts changed')
    return {'complete_centres': {label: len(group) for label, group in panels.items()},
            'shared_centre_paths': [g.path for g in shared],
            'shared_periods_per_centre': min(len(match.periods) for match in overlaps.values()),
            'period_range': windows, 'level_compatibility': sorted({
                assess(left[area], right[area], match).status for area, match in overlaps.items()})}


def audit(path):
    data = EconomicCatalogue(path)
    legacy = FrozenDatasets()
    with reader(CPI_STORE) as db:
        integrity_cpi = db.execute('PRAGMA integrity_check').fetchone()[0]
        counts_cpi = [dict(row) for row in db.execute("""
            SELECT series AS native_edition,base_year,count(*) AS rows,min(period) AS first,max(period) AS last,
                   count(DISTINCT geography_id) AS geographies,count(DISTINCT sector_id) AS populations,
                   count(DISTINCT category_code) AS categories,
                   sum(index_centi IS NULL) AS missing_index,sum(yoy_centi IS NULL) AS missing_yoy
            FROM observation GROUP BY series,base_year ORDER BY series
        """)]
        cpi_editions = db.execute('SELECT count(*) FROM release_observation').fetchone()[0]
        cpi_series = db.execute("""
            SELECT count(*),sum(with_yoy) FROM (
                SELECT max(yoy_centi IS NOT NULL) AS with_yoy FROM observation
                GROUP BY series,base_year,geography_id,sector_id,category_code
            )
        """).fetchone()
    with reader(path) as db:
        integrity_econ = db.execute('PRAGMA integrity_check').fetchone()[0]
        foreign_key_issues = db.execute('PRAGMA foreign_key_check').fetchall()
        counts, reconciled, wpi = {}, {}, {}
        for dataset in ('kerala_market', 'kerala_des', 'kerala_agriculture', 'wpi'):
            for capture in data.captures(dataset):
                rows = rows_for(db, capture.id)
                key = dataset if dataset != 'wpi' else f'wpi_{capture.artifacts}_artifacts'
                counts[key] = summaries(rows) | asdict(capture)
                if dataset in ('kerala_market', 'kerala_des'):
                    reconciled[key] = reconcile_des(dataset, rows)
                elif dataset == 'wpi':
                    reconciled[key] = reconcile_wpi(rows)
                    wpi[key] = {(r['code'], r['period']): r['value'] for r in rows}
        wpi_bulk, wpi_targeted = wpi['wpi_127_artifacts'], wpi['wpi_9_artifacts']
        missing = sorted(wpi_targeted.keys() - wpi_bulk.keys())
        changed = sorted(key for key in wpi_targeted.keys() & wpi_bulk.keys()
                         if Fraction(wpi_targeted[key]) != Fraction(wpi_bulk[key]))
        check(not missing and not changed, 'WPI bulk and independent targeted requests disagree')
    check(integrity_cpi == integrity_econ == 'ok' and not foreign_key_issues, 'SQLite integrity failed')
    reported = references(data)
    agri = agriculture(data)
    centres = panel(data)
    ppac_days, source, vintage = legacy.ppac
    ppac = data.resolve(SeriesFilter('ppac', code='petrol', area=Geography('city', ('India', 'Chennai')),
                                    frequency='daily'))
    ppac_row = data.retrieve(ppac, '2026-10-01')
    check(ppac_row.value == Fraction('107.77') and data.validate_artifact(ppac_row), 'PPAC pinned check')
    examples = price_examples(data, 'kerala_market', [
        'Coconut Oil (Nadan) (Quintal)', 'Coconut Without Husk (W O H) (Quintal)',
        'Potato (Ooty) (Quintal)', 'Rubber RSS 4 (Quintal)',
    ]) + price_examples(data, 'kerala_des', [
        'Tomato (Kg.)', 'Brinjal (Kg.)', 'Potato (Kg.)', 'Rice(red)open market  Matta (Kg.)',
        'Milk  (Milma) (Ltr.)', 'Coconut oil(Loose) (Kg)', 'Coconut oil( KLF Nirmal) (Ltr.)',
    ]) + agri + [example(ppac_row)]
    wpi_capture = counts['wpi_127_artifacts']['id']
    wpi_oil = data.resolve(SeriesFilter('wpi', code='1301040010', area=INDIA), capture=wpi_capture)
    for code in ('1301040010', '1101010102', '1101020102', '1101030001', '1204010001'):
        descriptor = data.resolve(SeriesFilter('wpi', code=code, area=INDIA), capture=wpi_capture)
        row = data.retrieve(descriptor, '2026-10', capture=wpi_capture)
        examples.append(example(row))
    market = data.series(SeriesFilter('kerala_market', code='Coconut Oil (Nadan) (Quintal)'), limit=1).series[0]
    state = data.resolve(SeriesFilter('kerala_des', code='Coconut oil(Loose) (Kg)'))
    annual = data.resolve(SeriesFilter('kerala_agriculture', code='C:Coconut', measure='production'))
    comp = []
    for left, right, kwargs in ((market, state, {}), (annual, market, {}),
                                (wpi_oil, state, {'left_capture': wpi_capture})):
        overlap = data.intersection(left, right, **kwargs)
        result = asdict(assess(left, right, overlap))
        comp.append(dict(left=left.code, right=right.code, **result))
    vintage_result, _ = publication_qualification((row,), policy=VintagePolicy(require_final=True))
    return {
        'before': {'cpi_observation_rows': sum(r['rows'] for r in counts_cpi),
                   'wpi_supported_values': sum(len(legacy.wpi(code)[0]) for code in WPI),
                   'des86_supported_values': len(legacy.kerala[0]),
                   'ppac_source_table_dates': len(ppac_days), 'ppac_published_city_fuel_values': 8 * len(ppac_days)},
        'cpi': {'snapshot_sha256': digest(CPI_STORE), 'native_editions': counts_cpi,
                'archived_as_issued_rows': cpi_editions, 'index_series': cpi_series[0],
                'published_yoy_series': cpi_series[1]},
        'ppac': {'source_sha256': source.digest, 'posted_table': vintage,
                 'first': min(ppac_days), 'last': max(ppac_days)},
        'complementary_store': counts,
        'storage': {'cpi_sqlite_bytes': CPI_STORE.stat().st_size, 'economic_sqlite_bytes': path.stat().st_size},
        'integrity': {'cpi': integrity_cpi, 'complementary': integrity_econ, 'foreign_key_issues': len(foreign_key_issues)},
        'reconciliation': {'all_rows_checked': reconciled, 'targeted_wpi_bulk_values_matched': len(wpi_targeted),
                           'independent_pdf_cells_checked': len(agri), 'pinned_cpi_reference_pairs': 4},
        'assignment_references': reported, 'coconut_panel': centres, 'retrieval_examples': examples,
        'compatibility_examples': comp, 'wpi_require_final': vintage_result,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=STORE)
    args = parser.parse_args()
    result = audit(args.db)
    # Check every manifest artifact, including category metadata, even if no
    # observation points to it.
    for manifest, folder in MANIFESTS:
        for entry in json.loads(manifest.read_bytes())['captures']:
            path = folder / entry['path']
            check(path.stat().st_size == entry['bytes'] and
                  sha256(path.read_bytes()).hexdigest() == entry['sha256'], 'Manifest artifact mismatch')
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
