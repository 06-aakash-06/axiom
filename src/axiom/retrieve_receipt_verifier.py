"""Independent, fail-closed verification for complete CPI retrieval plans.

Other operations intentionally receive no attestations until their full candidate
sets, calculations and operation-specific obligations can be independently replayed.
"""
from decimal import Decimal
from itertools import product
from pathlib import Path

from src.axiom.analytical_contracts import Measure, Operation, ReceiptKind, SeriesKind
from src.axiom.cpi_analytics_verify import ReceiptVerifier
from src.axiom.cpi_query_compiler import open_readonly_cpi
from src.discovery.fixtures import STORE, digest


class RetrievePlanVerifier:
    def __init__(self, db_path=None, *, receipt_verifier=None):
        self.db_path = Path(db_path or STORE)
        self.receipt_verifier = receipt_verifier or ReceiptVerifier()
        self.last_queries = []
        self.last_sources = []

    def verify(self, plan, results):
        self.last_queries = []
        self.last_sources = []
        try:
            if plan.operation == Operation.HYBRID:
                steps = plan.parameters.analytical_steps
                if not steps or len(steps) != len(results) or any(step.scope != plan.scope for step in steps):
                    return set()
                checks = [self._verify(step, [result]) for step, result in zip(steps, results)]
                return set.intersection(*checks) if checks else set()
            return self._verify(plan, results)
        except Exception:
            return set()

    def _verify(self, plan, results):
        if plan.operation != Operation.RETRIEVE or len(results) != 1:
            return set()
        scope = plan.scope
        if scope.capture != 'cpi-snapshot:' + digest(self.db_path):
            return set()
        if plan.measure not in (Measure.INDEX, Measure.PUBLISHED_YOY):
            return set()
        expected = set(product(scope.periods, scope.geographies,
                               (s.value for s in scope.sectors),
                               (c.code for c in scope.categories)))
        if not expected or len(expected) > 15000:
            return set()
        levels = {c.code: c.level for c in scope.categories}
        if len(levels) != len(scope.categories):
            return set()
        result = results[0]
        if len(result.rows) != len(expected) or len(result.receipts) != len(expected):
            return set()
        coverage = result.coverage
        if (coverage.expected != len(expected) or coverage.present != len(expected)
                or not coverage.complete or coverage.truncated or coverage.missing_keys
                or coverage.duplicate_keys or coverage.null_values):
            return set()
        expected_units = 'index_point' if plan.measure == Measure.INDEX else 'percent_yoy'
        field = 'index_centi' if plan.measure == Measure.INDEX else 'yoy_centi'
        if result.units != expected_units:
            return set()
        rows = {}
        for row in result.rows:
            if set(row) != {'period', 'geography', 'sector', 'code', 'category', 'level',
                            'value', 'imputation', 'release_status'}:
                return set()
            key = (row['period'], row['geography'], row['sector'], row['code'])
            if key in rows:
                return set()
            rows[key] = row
        receipts = {}
        ids = set()
        for receipt in result.receipts:
            if receipt.kind != ReceiptKind.OBSERVATION or receipt.id in ids:
                return set()
            ids.add(receipt.id)
            loc = receipt.locator
            key = (loc['period'], loc['geography'], loc['sector'], loc['code'])
            if key in receipts:
                return set()
            receipts[key] = receipt
        if set(rows) != expected or set(receipts) != expected:
            return set()
        sql = '''SELECT o.observation_id, o.base_year, o.series, o.period,
                    g.source_label AS geography, s.source_label AS sector,
                    c.code AS category_code, c.level AS category_level, c.label AS category_label,
                    o.index_centi, o.yoy_centi, o.weight_text, o.imputation,
                    COALESCE(r.status, 'unknown') AS release_status,
                    p.raw_path, o.source_row, p.request_url, p.sha256 AS source_sha256, p.retrieved_at
                 FROM observation o JOIN geography g ON g.geo_id=o.geography_id
                 JOIN sector s ON s.sector_id=o.sector_id
                 JOIN category c ON c.code=o.category_code JOIN source_page p ON p.page_id=o.page_id
                 LEFT JOIN release_status_evidence r ON r.series=o.series AND r.period=o.period
                 WHERE o.base_year=? AND o.series=? AND o.period=? AND g.source_label=?
                   AND s.source_label=? AND c.code=?'''
        with open_readonly_cpi(self.db_path) as db:
            for key in expected:
                params = (scope.base_year, scope.series.value, *key)
                self.last_queries.append({'template': 'V_CPI_RETRIEVE_KEY', 'sql': sql, 'parameters': list(params)})
                matches = db.execute(sql, params).fetchmany(2)
                if len(matches) != 1:
                    return set()
                native = dict(matches[0])
                receipt, row = receipts[key], rows[key]
                loc = receipt.locator
                if (native['category_level'] != levels[key[3]] or native[field] is None
                        or receipt.id != f"obs:{native['observation_id']}:observation"
                        or receipt.sha256 != native['source_sha256']
                        or receipt.source_uri != native['request_url']
                        or receipt.retrieved_at != native['retrieved_at']
                        or receipt.capture != f"base:{native['base_year']}:{native['series']}"
                        or receipt.input_receipt_ids or receipt.formula is not None):
                    return set()
                mapping = {'raw_path':'raw_path', 'source_row':'source_row', 'period':'period',
                           'geography':'geography', 'sector':'sector', 'code':'category_code',
                           'series':'series', 'base_year':'base_year', 'index_centi':'index_centi',
                           'yoy_centi':'yoy_centi', 'weight_text':'weight_text', 'imputation':'imputation'}
                if any(loc.get(a) != native[b] for a,b in mapping.items()):
                    return set()
                if (row.get('category') != native['category_label'] or row.get('level') != native['category_level']
                        or row.get('imputation') != native['imputation']
                        or row.get('release_status') != native['release_status']
                        or Decimal(str(row.get('value'))) != Decimal(native[field]) / Decimal(100)
                        or not self.receipt_verifier.verify(receipt).verified):
                    return set()
        proved = {'native_scope_bound', 'complete_relevant_coverage', 'publisher_source_replay'}
        if scope.series == SeriesKind.BACK:
            proved.add('back_series_national_general_only')
        return proved
