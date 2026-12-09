"""Independent fixtures for native scope, versioning, coverage and source checks."""
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from src.axiom.data import QueryError
from src.axiom.dataset_qualification import VintagePolicy, VintageStatus
from src.axiom.datasets import NA, U, CoverageError
from src.axiom.economic_catalogue import EconomicCatalogue, SeriesFilter
from src.axiom.economic_model import Geography, calendar_periods, period_start
from src.axiom.economic_qualification import Compatibility, assess, publication_qualification
from src.axiom.economic_sources import KERALA, INDIA, des_rows, wpi_catalogue, wpi_rows
from src.axiom.economic_store import ingest, reader


HEADER = 'Period Begin Date,Interval,District,Centre,Item,Avg Price,Avg Price Unit\n'
MARKET = HEADER + (
    '2025-01-01,MONTHLY,A,Central,"Oil, Local (Quintal)",2030.25,Rs.\n'
    '2025-02-01,MONTHLY,A,Central,"Oil, Local (Quintal)",,Rs.\n'
    '2025-03-01,MONTHLY,A,Central,"Oil, Local (Quintal)",2100,Rs.\n'
    '2025-01-01,MONTHLY,B,Central,"Oil, Local (Quintal)",900,Rs.\n'
    '2025-01-01,MONTHLY,A,Central,Coconut (1000 Nos),4500,Rs.\n'
    '2025-01-01,MONTHLY,A,Central,Herb (),123,Rs.\n'
)
STATE = (
    'Month Begin Date,Interval,Item,Current Interval Average Price,Current Interval Average Price Unit,'
    'Prev Interval Average Price,Prev Interval Average Price Unit,Prev Yr Interval Average Price,'
    'Prev Yr Interval Average Price Unit\n'
    '2025-01-01,MONTHLY,Oil Local (Ltr. ),37.10,Rs.,36,Rs.,,Rs.\n'
)
A = Geography('market_centre', ('India', 'Kerala', 'A', 'Central'))
B = Geography('market_centre', ('India', 'Kerala', 'B', 'Central'))
OIL = 'Oil, Local (Quintal)'
MARKET_SCOPE = SeriesFilter('kerala_market', code=OIL, area=A)


def json_bytes(obj):
    return json.dumps(obj).encode()


class EconomicFoundationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'economic.sqlite'
        self.data = EconomicCatalogue(self.path)
        self.spec = self.manifest('test', [
            ('kerala_des', 'state.csv', STATE.encode(), 'https://example.test/dataset-download/86'),
            ('kerala_market', 'market.csv', MARKET.encode(), 'https://example.test/dataset-download/85'),
        ])

    def manifest(self, name, files):
        root = self.root / name
        root.mkdir()
        captures = []
        for dataset, file, body, url in files:
            (root / file).write_bytes(body)
            captures.append(dict(dataset=dataset, path=file, url=url, sha256=sha256(body).hexdigest(),
                                 retrieved_at='2025-04-01T00:00:00+00:00', bytes=len(body)))
        path = root / 'manifest.json'
        path.write_bytes(json_bytes(dict(schema=1, captures=captures)))
        return path

    def test_reconciliation_and_source_identity(self):
        counts = ingest(self.path, self.spec)
        self.assertEqual(counts['kerala_market']['source_rows'], 6)
        self.assertEqual(counts['kerala_market']['missing_values'], 1)
        series = self.data.resolve(MARKET_SCOPE)
        self.assertEqual((series.area.path, series.code, series.native_unit, series.denominator),
                         (('India', 'Kerala', 'A', 'Central'), OIL, 'Rs.', 'Quintal'))
        row = self.data.retrieve(series, '2025-01')
        self.assertEqual(row.value, Fraction(8121, 4))
        self.assertEqual(row.locators, ('CSV line 2',))
        self.assertEqual(row.source.digest, sha256(MARKET.encode()).hexdigest())
        self.assertTrue(self.data.validate_artifact(row))
        self.assertEqual(row.series.market_class, U)
        self.assertEqual((row.series.transaction_quantities, row.series.arrivals,
                          row.series.dispatches, row.series.daily_quotations), (U, U, U, U))
        self.assertEqual(row.publication_status, U)
        self.assertEqual(row.series.base_year, NA)
        self.assertEqual(row.series.transaction_stage, U)
        herb = self.data.retrieve(self.data.resolve(SeriesFilter('kerala_market', code='Herb ()')), '2025-01')
        self.assertEqual((herb.series.denominator, herb.series.unit), (U, U))
        self.assertEqual(herb.source_fields, (('label_denominator_literal', ''),))

    def test_state_lag_fields_do_not_add_observations(self):
        ingest(self.path, self.spec)
        series = self.data.resolve(SeriesFilter('kerala_des', area=KERALA, code='Oil Local (Ltr. )'))
        row = self.data.retrieve(series, '2025-01')
        self.assertEqual((row.value, series.unit, series.denominator), (Fraction('37.10'), 'INR/litre', 'Ltr. '))
        self.assertEqual(dict(row.source_fields)['Prev Yr Interval Average Price'], '')
        self.assertEqual(self.data.coverage(series).observed, ('2025-01',))

    def test_refresh_keeps_pinned_capture_and_idempotent_rerun(self):
        first = ingest(self.path, self.spec)['kerala_market']['capture_id']
        series = self.data.resolve(MARKET_SCOPE)
        original = self.data.retrieve(series, '2025-01')
        self.assertFalse(ingest(self.path, self.spec)['kerala_market']['inserted'])
        manifest = self.manifest('refresh', [('kerala_market', 'market.csv', MARKET.replace(
            '2030.25', '4220.30').encode(), 'https://example.test/dataset-download/85')])
        second = ingest(self.path, manifest)['kerala_market']['capture_id']
        with self.assertRaisesRegex(QueryError, 'explicit capture'):
            self.data.retrieve(series, '2025-01')
        revised = self.data.retrieve(series, '2025-01', capture=second)
        self.assertEqual(revised.series.id, original.series.id)
        self.assertNotEqual(revised.id, original.id)
        self.assertEqual(self.data.retrieve(series, '2025-01', capture=first), original)
        self.assertEqual(revised.value, Fraction('4220.30'))

    def test_duplicate_rolls_back_all_datasets(self):
        duplicate = MARKET + MARKET.splitlines(keepends=True)[1]
        manifest = self.manifest('bad', [
            ('kerala_des', 'state.csv', STATE.encode(), 'https://example.test/86'),
            ('kerala_market', 'duplicate.csv', duplicate.encode(), 'https://example.test/85'),
        ])
        with self.assertRaisesRegex(QueryError, 'Duplicate or invalid .*CSV line 8'):
            ingest(self.path, manifest)
        with reader(self.path) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM capture').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT count(*) FROM observation').fetchone()[0], 0)

    def test_checksum_and_malformed_rows(self):
        (self.spec.parent / 'market.csv').write_text(MARKET.replace('2030.25', '3030.25'))
        with self.assertRaisesRegex(QueryError, 'SHA-256'):
            ingest(self.path, self.spec)
        for old, new in (('Central,', ','), ('MONTHLY', 'WEEKLY'), ('2025-01-01', '2025-13-01'),
                         ('2025-01-01', '2025-01-02'), ('2030.25', 'NaN'), ('Rs.', 'USD'),
                         ('2030.25', '-22'), ('District', 'District Name')):
            with self.subTest(value=new), self.assertRaises(QueryError):
                list(des_rows(MARKET.replace(old, new, 1).encode(), 'kerala_market'))

    def test_geography_alias_unit_and_frequency_rejection(self):
        ingest(self.path, self.spec)
        for filter in (replace(MARKET_SCOPE, area=Geography('district', A.path[:-1])),
                       replace(MARKET_SCOPE, area=Geography('market_centre', ('India', 'Kerala', 'Central'))),
                       replace(MARKET_SCOPE, area=INDIA), replace(MARKET_SCOPE, code='oil'),
                       replace(MARKET_SCOPE, unit='INR/kg'), replace(MARKET_SCOPE, frequency='annual')):
            with self.subTest(filter=filter), self.assertRaises(CoverageError):
                self.data.resolve(filter)
        with self.assertRaisesRegex(QueryError, 'multiple native'):
            self.data.resolve(SeriesFilter('kerala_market', code=OIL))
        series = self.data.resolve(MARKET_SCOPE)
        with self.assertRaises(QueryError):
            self.data.retrieve(replace(series, unit='INR/kg'), '2025-01')
        with self.assertRaises(QueryError):
            self.data.retrieve(series, '2025-01-01')
        with self.assertRaises(CoverageError):
            self.data.retrieve(series, '2025-01', publication_edition='final')
        with self.assertRaises(CoverageError):
            self.data.retrieve(series, '2025-01', capture='unavailable-vintage')

    def test_missing_periods_are_never_zero_filled(self):
        ingest(self.path, self.spec)
        series = self.data.resolve(MARKET_SCOPE)
        coverage = self.data.coverage(series, start='2024-12', end='2025-04')
        self.assertEqual(coverage.observed, ('2025-01', '2025-03'))
        self.assertEqual(coverage.missing, ('2024-12', '2025-02', '2025-04'))
        self.assertEqual(coverage.expected_count, 5)
        self.assertEqual(coverage.source_missing, ('2025-02',))
        with self.assertRaises(CoverageError):
            self.data.retrieve(series, '2025-02')
        with self.assertRaisesRegex(QueryError, 'narrower'):
            self.data.history(series, limit=1)
        self.assertEqual([r.period for r in self.data.history(series)], ['2025-01', '2025-03'])

    def test_matching_keeps_geography_distinct_from_temporal_overlap(self):
        ingest(self.path, self.spec)
        left = self.data.resolve(MARKET_SCOPE)
        right = self.data.resolve(replace(MARKET_SCOPE, area=B))
        overlap = self.data.intersection(left, right)
        self.assertFalse(overlap.exact_geography)
        self.assertEqual(overlap.periods, ('2025-01',))
        self.assertEqual(assess(left, right, overlap).status, Compatibility.CONTEXT)
        right = self.data.resolve(SeriesFilter('kerala_market', code='Coconut (1000 Nos)', area=A))
        overlap = self.data.intersection(left, right)
        self.assertTrue(overlap.exact_geography)
        self.assertFalse(assess(left, right, overlap).direct_level_comparison)
        self.assertIn('unit', assess(left, right, overlap).differences)
        self.assertEqual(assess(left, right, overlap, min_periods=2).status, Compatibility.INSUFFICIENT)
        self.assertEqual(assess(left, replace(left, frequency='annual'), replace(overlap, periods=())).status,
                         Compatibility.INCOMPATIBLE)
        self.assertEqual(assess(left, replace(left, code='Other Oil'), overlap).status, Compatibility.DISTINCT)
        self.assertEqual(assess(left, left, overlap).status, Compatibility.SAME_SERIES)
        self.assertEqual(assess(left, replace(left, dataset='other'), overlap).status, Compatibility.UNKNOWN)
        row = self.data.retrieve(left, '2025-01')
        result, _ = publication_qualification([row], policy=VintagePolicy(require_final=True))
        self.assertEqual(result, VintageStatus.UNVERIFIED)

    def test_bounded_catalogue(self):
        ingest(self.path, self.spec)
        scope = SeriesFilter('kerala_market')
        first = self.data.summarize(scope, limit=2)
        second = self.data.summarize(scope, limit=2, offset=first['next_offset'])
        self.assertEqual(first['next_offset'], 2)
        self.assertIsNone(second['next_offset'])
        self.assertEqual(len({row['id'] for row in (*first['series'], *second['series'])}), 4)
        self.assertNotIn('value', first['series'][0])
        with self.assertRaises(QueryError):
            self.data.series(scope, limit=1000)
        with self.assertRaises(QueryError):
            self.data.series(scope, offset=-1)

    def test_period_validation_and_leap_day(self):
        self.assertEqual(calendar_periods('2024-02-28', '2024-03-01', 'daily', 'calendar'),
                         ('2024-02-28', '2024-02-29', '2024-03-01'))
        self.assertEqual(calendar_periods('2023-24', '2024-25', 'annual', 'crop_year'), ('2023-24', '2024-25'))
        for period, frequency, calendar in (('2024-26', 'annual', 'crop_year'), ('2024-W01-1', 'daily', 'calendar'),
                                            ('0000-01', 'monthly', 'calendar'), ('2025-02-29', 'daily', 'calendar')):
            with self.subTest(period=period), self.assertRaises(QueryError):
                period_start(period, frequency, calendar)

    def test_wpi_reconciles_page_totals_and_native_hierarchy(self):
        filters = {'data': {'major_group': [{'major_group_code': 'A', 'label': 'Food'}],
                            'group': [{'group_code': 'B', 'major_group_code': 'A', 'label': 'Grains'}],
                            'sub_group': [], 'sub_sub_group': [],
                            'item': [{'item_code': 'C', 'group_code': 'B', 'major_group_code': 'A', 'label': 'Rice'}]}}
        records = {'statusCode': True, 'meta_data': {'page': 1, 'totalRecords': 1, 'totalPages': 1,
                                                    'recordPerPage': 200},
                   'data': [{'base_year': '2022-23', 'year': 2025, 'month': 'March', 'major_group': 'Food',
                             'group': 'Grains', 'sub_group': None, 'sub_sub_group': None, 'item': 'Rice',
                             'index_value': '119.45'}]}
        url = 'https://example.test/WPI?base_year=2022-23&year=2025&month_code=3&page=1'
        entries = [('wpi_catalogue', 'filters.json', json_bytes(filters), 'https://example.test/filters')]
        manifest = self.manifest('wpi', entries + [('wpi', 'page.json', json_bytes(records), url)])
        ingest(self.path, manifest)
        series = self.data.resolve(SeriesFilter('wpi', code='C', area=INDIA))
        row = self.data.retrieve(series, '2025-03')
        self.assertEqual(series.category_path, (('A', 'Food'), ('B', 'Grains'), ('C', 'Rice')))
        self.assertEqual(row.value, Fraction('119.45'))
        with self.assertRaises(CoverageError):
            self.data.resolve(SeriesFilter('wpi', code='C', area=KERALA))
        with self.assertRaisesRegex(QueryError, 'escapes'):
            list(wpi_rows(json_bytes(records), url.replace('month_code=3', 'month_code=2'),
                          wpi_catalogue(json_bytes(filters))))
        records['meta_data']['totalPages'] = 2
        bad = self.manifest('wpi-bad', entries + [('wpi', 'page.json', json_bytes(records), url)])
        with self.assertRaisesRegex(QueryError, 'publisher pagination'):
            ingest(self.path, bad)


if __name__ == '__main__':
    unittest.main()
