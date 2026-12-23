"""Independent plan-level replay for bounded CPI analytical results.

Only operations explicitly implemented here can be attested. Unsupported and
incomplete cases fail closed; executor receipt labels are never evidence.
"""
from decimal import Decimal
import operator
import hashlib
import json
import gzip
import math
from itertools import product
from urllib.parse import urlsplit

from src.axiom.analytical_contracts import Operation, Measure, ReceiptKind, SeriesKind
from src.axiom.cpi_query_compiler import open_readonly_cpi, quarter_months, shift_period
from src.axiom.retrieve_receipt_verifier import RetrievePlanVerifier
from src.axiom.cpi_geographies import STATES_2026, SOURCE_URI as STATE_SOURCE_URI
from src.discovery.fixtures import ROOT, digest


class QuantitativePlanVerifier(RetrievePlanVerifier):
    def verify(self, plan, results):
        self.last_queries = []
        self.last_sources = []
        try:
            if plan.operation == Operation.HYBRID:
                steps = plan.parameters.analytical_steps
                if len(steps) != len(results) or not steps:
                    return set()
                parent = plan.scope
                for step in steps:
                    child = step.scope
                    if (child.capture != parent.capture or child.dataset != parent.dataset
                            or child.base_year != parent.base_year or child.series != parent.series
                            or not set(child.geographies) <= set(parent.geographies)
                            or not set(child.sectors) <= set(parent.sectors)
                            or not set(child.categories) <= set(parent.categories)
                            or not set(child.periods) <= set(parent.periods)):
                        return set()
                checks = [self._verify_one(step, result) for step, result in zip(steps, results)]
                # Every step must be independently established before any
                # operation-specific composite obligation is attested.
                from src.axiom.analytical_contracts import derive_obligations
                excluded = {'scoped_dated_external_citations', 'causal_restraint'}
                if any(not (set(derive_obligations(s.operation, s.scope, s.parameters, s.external_requests))
                                - excluded) <= proven for s, proven in zip(steps, checks)):
                    return set()
                return set().union(*checks)
            return self._verify_one(plan, results[0]) if len(results) == 1 else set()
        except Exception:
            return set()

    def _verify_one(self, plan, result):
        if plan.operation == Operation.RETRIEVE:
            return super()._verify(plan, [result])
        if plan.operation not in {Operation.RANK, Operation.THRESHOLD, Operation.COMPARE, Operation.QUARTERLY_YOY,
                                  Operation.HIERARCHY_COUNT, Operation.WEIGHTED_BASKET,
                                  Operation.IMPUTATION_AUDIT}:
            return set()
        if plan.scope.capture != 'cpi-snapshot:' + digest(self.db_path):
            return set()
        if any(c.id == 'geography.states_2026' for c in plan.conventions):
            if (set(plan.scope.geographies) != STATES_2026 or
                    any(not period.startswith('2026-') for period in plan.scope.periods)):
                return set()
            self.last_sources.append({'kind':'government_geography_classification',
                                      'source_uri':STATE_SOURCE_URI,'effective_year':2026,
                                      'scope':'28 states, union territories excluded'})
        if plan.operation == Operation.HIERARCHY_COUNT:
            return self._hierarchy(plan, result)
        if plan.operation == Operation.WEIGHTED_BASKET:
            return self._basket(plan, result)
        if plan.operation == Operation.QUARTERLY_YOY:
            months = set()
            for q in plan.parameters.quarters:
                ms = quarter_months(q)
                months.update(ms)
                if plan.parameters.method == 'ratio_of_quarter_mean_indices':
                    months.update(shift_period(m, -12) for m in ms)
        elif plan.operation == Operation.IMPUTATION_AUDIT:
            months = set(plan.scope.periods)
            if plan.parameters.include_prior:
                prior = {shift_period(m, -12) for m in months}
                if months & prior:
                    return set()
                months |= prior
        else:
            months = set(plan.scope.periods)
        levels = {c.code:c.level for c in plan.scope.categories}
        if plan.operation == Operation.THRESHOLD and plan.parameters.reference is None and any(
                c.level != 'item' for c in plan.scope.categories):
            nodes = self._catalogue()
            if nodes is None: return set()
            if any(c.code not in nodes or nodes[c.code]['level'] != c.level for c in plan.scope.categories):
                return set()
            descendants = self._descendants(nodes, [c.code for c in plan.scope.categories], 'item')
            if descendants is None: return set()
            levels = {code:'item' for code in descendants}
        keys = set(product(months, plan.scope.geographies,
                           (s.value for s in plan.scope.sectors),
                           levels))
        if plan.operation == Operation.THRESHOLD and plan.parameters.reference is not None:
            ref = plan.parameters.reference
            if (not isinstance(ref, dict) or set(ref) != {'period','geography','sector','category_code'}
                    or ref['geography'] != 'All India' or ref['period'] not in months
                    or ref['sector'] not in {s.value for s in plan.scope.sectors}
                    or ref['category_code'] not in levels):
                return set()
            keys.add((ref['period'],ref['geography'],ref['sector'],ref['category_code']))
        if not keys or len(keys) > 15000:
            return set()
        field = 'index_centi' if plan.measure == Measure.INDEX else 'yoy_centi'
        if plan.operation == Operation.QUARTERLY_YOY:
            field = 'index_centi' if plan.parameters.method == 'ratio_of_quarter_mean_indices' else 'yoy_centi'
        audit = plan.operation == Operation.IMPUTATION_AUDIT
        native, obs, calc = self._operands(plan, result, keys, field, levels=levels,
                                          allow_null_value=audit, allow_missing=audit)
        if native is None:
            return set()
        op = plan.operation
        if op == Operation.RANK:
            ok = self._rank(plan, result, native, obs, calc, field)
            extra = {'full_universe_checked', 'centi_unit_exact_comparison'}
        elif op == Operation.THRESHOLD:
            ok = self._threshold(plan, result, native, obs, calc, field)
            extra = {'full_universe_checked', 'centi_unit_exact_comparison'}
        elif op == Operation.COMPARE:
            ok = self._compare(plan, result, native, obs, calc, field)
            extra = {'independent_arithmetic_replay'}
        elif op == Operation.QUARTERLY_YOY:
            ok = self._quarter(plan, result, native, obs, calc, field)
            extra = {'six_matched_months_if_ratio', 'independent_arithmetic_replay'}
        else:
            ok = self._imputation(plan, result, native, calc)
            extra = {'audit_imputation_flags_y_n_null_absent'}
        if not ok:
            return set()
        proved = {'native_scope_bound', 'complete_relevant_coverage', 'publisher_source_replay'} | extra
        if plan.scope.series == SeriesKind.BACK:
            proved.add('back_series_national_general_only')
        return proved

    def _catalogue(self):
        """Reconcile the complete native hierarchy with the captured publisher filters."""
        root = (ROOT / 'data/raw').resolve()
        path = (root / 'metadata/current_filters.json').resolve()
        sidecar = (root / 'metadata/current_filters.json.http.json').resolve()
        if not path.is_relative_to(root) or not sidecar.is_relative_to(root): return None
        meta = json.loads(sidecar.read_bytes()); body = path.read_bytes()
        source_url = urlsplit(meta.get('source_url',''))
        if (meta.get('status') != 200 or source_url.scheme != 'https' or source_url.hostname != 'api.mospi.gov.in'
                or source_url.username or source_url.password
                or meta.get('parameters',{}).get('base_year') != 2024
                or meta.get('parameters',{}).get('series_code') != 'Current'
                or hashlib.sha256(body).hexdigest() != meta.get('sha256')): return None
        content = json.loads(body)
        if content.get('statusCode') is not True: return None
        data = content['data'][0]
        levels = [('division','division'),('group','group'),('Class','class'),
                  ('sub_class','sub_class'),('item','item')]
        lookup = {}
        for source, level in levels:
            rows = data[source]
            lookup[level] = {r[level+'_code']:r[level+'_name'] for r in rows}
            if len(lookup[level]) != len(rows): return None
        sql = 'SELECT code, level, label, parent_code, division, "group", "class", sub_class, item FROM category ORDER BY code'
        self.last_queries.append({'template':'V_CPI_CATALOGUE', 'sql':sql, 'parameters':[]})
        with open_readonly_cpi(self.db_path) as db:
            native = [dict(r) for r in db.execute(sql)]
        nodes = {r['code']:r for r in native}
        if len(nodes) != len(native): return None
        norm = lambda value: ' '.join(str(value or '').casefold().split())
        general = nodes.get('GENERAL')
        if not general or general['level'] != 'general': return None
        for index,(source, level) in enumerate(levels):
            dimensions = [name for _,name in levels[:index+1]]
            published = set()
            for item in data[source]:
                if level == 'division' and norm(item['division_name']) == norm(general['label']): continue
                try: signature = tuple(norm(lookup[n][item[n+'_code']]) for n in dimensions)
                except KeyError: return None
                if signature in published: return None
                published.add(signature)
            records = [r for r in native if r['level'] == level]
            seen = set()
            for row in records:
                signature = tuple(norm(row[n]) for n in dimensions)
                if signature in seen or norm(row['label']) != signature[-1]: return None
                seen.add(signature)
                parent = nodes.get(row['parent_code'])
                if index == 0:
                    if row['parent_code'] != 'GENERAL': return None
                elif not parent or parent['level'] != levels[index-1][1] or tuple(
                        norm(parent[n]) for n in dimensions[:-1]) != signature[:-1]: return None
            if seen != published: return None
        if len(native) != 1 + sum(len(data[source]) - (1 if level == 'division' else 0)
                                   for source,level in levels): return None
        self.last_sources.append({'kind':'publisher_catalogue', 'source_uri':source_url.geturl().split('?')[0],
                                  'sha256':meta['sha256'], 'retrieved_at':meta.get('retrieved_at_utc')})
        return nodes

    def _verify_absent_partitions(self, plan, missing, levels):
        """Prove absence only against complete, unfiltered publisher partitions."""
        if plan.scope.series != SeriesKind.CURRENT or self._catalogue() is None:
            return False
        root = (ROOT / 'data/raw').resolve()
        filter_path = (root / 'metadata/current_filters.json').resolve()
        if not filter_path.is_relative_to(root): return False
        filters = json.loads(filter_path.read_bytes())['data'][0]
        hierarchy = [('division','division'),('group','group'),('Class','class'),
                     ('sub_class','sub_class'),('item','item')]
        groups = {}
        for key in missing:
            level = levels[key[3]]
            partition = 'division' if level in {'general','division'} else level
            if partition not in {name for _,name in hierarchy}: return False
            groups.setdefault((key[0],partition),set()).add(key)
        for (period, partition), absent_keys in groups.items():
            year, month = map(int,period.split('-'))
            directory = (root / 'cpi/current' / period / partition).resolve()
            if not directory.is_relative_to(root) or not directory.is_dir(): return False
            pages = sorted(directory.glob('*.json.gz'))
            if not pages or len(pages) > 100: return False
            names = [f'{i:04d}.json.gz' for i in range(1,len(pages)+1)]
            if [p.name for p in pages] != names: return False
            level_index = next(i for i,(_,name) in enumerate(hierarchy) if name == partition)
            dimensions = hierarchy[:level_index+1]
            expected_codes = {name+'_code':{str(row[name+'_code']) for row in filters[source]}
                              for source,name in dimensions}
            total, page_size = None, None
            seen_count = 0
            for index, page in enumerate(pages,1):
                resolved = page.resolve()
                sidecar = page.with_name(page.name+'.http.json').resolve()
                if not resolved.is_relative_to(root) or not sidecar.is_relative_to(root): return False
                meta = json.loads(sidecar.read_bytes())
                source = urlsplit(meta.get('source_url',''))
                params = meta.get('parameters',{})
                expected_names = {'base_year','series','year','month_code','viz_req','page'} | set(expected_codes)
                if (meta.get('status') != 200 or source.scheme != 'https' or source.hostname != 'api.mospi.gov.in'
                        or source.username or source.password or source.path != '/api/cpi/getCPIData'
                        or set(params) != expected_names or params.get('base_year') != 2024
                        or params.get('series') != 'Current' or int(params.get('year',0)) != year
                        or int(params.get('month_code',0)) != month or params.get('viz_req') != 'true'
                        or int(params.get('page',0)) != index): return False
                for name, expected in expected_codes.items():
                    supplied = str(params[name]).split(',')
                    if len(supplied) != len(set(supplied)) or set(supplied) != expected: return False
                compressed = resolved.read_bytes()
                if len(compressed) > 20_000_000: return False
                body = gzip.decompress(compressed)
                if len(body) > 50_000_000 or hashlib.sha256(body).hexdigest() != meta.get('sha256'): return False
                payload = json.loads(body); stats = payload['meta_data']; records = payload['data']
                if payload.get('statusCode') is not True or stats.get('page') != index: return False
                if total is None:
                    total, page_size = stats.get('totalRecords'), stats.get('recordPerPage')
                    if (type(total) is not int or total < 0 or type(page_size) is not int or page_size <= 0
                            or page_size > 5000 or stats.get('totalPages') != max(1,math.ceil(total/page_size))
                            or stats['totalPages'] != len(pages)): return False
                if (stats.get('totalRecords') != total or stats.get('recordPerPage') != page_size
                        or stats.get('totalPages') != len(pages)
                        or len(records) != max(0,min(page_size,total-(index-1)*page_size))): return False
                for row in records:
                    if (row.get('series') != 'Current' or int(row.get('base_year',0)) != 2024
                            or int(row.get('year',0)) != year or int(row.get('month_code',0)) != month):
                        return False
                    level = next((name for name in ('item','sub_class','class','group') if row.get(name) is not None),
                                 'general' if row.get('division') == 'CPI (General)' else 'division')
                    if level != partition and not (partition == 'division' and level == 'general'): return False
                    key = (period,row.get('state'),row.get('sector'),row.get('code') or 'GENERAL')
                    if key in absent_keys: return False
                seen_count += len(records)
                self.last_sources.append({'kind':'publisher_absence_partition',
                    'source_uri':source._replace(query='',fragment='').geturl(), 'sha256':meta['sha256'],
                    'retrieved_at':meta.get('retrieved_at_utc'), 'period':period,'level':partition,'page':index})
            if seen_count != total: return False
        return True

    @staticmethod
    def _descendants(nodes, roots, level):
        children = {}
        for code,row in nodes.items(): children.setdefault(row['parent_code'],[]).append(code)
        result = set()
        for root in roots:
            if root not in nodes: return None
            todo = [(root,0,frozenset())]
            while todo:
                code, depth, seen = todo.pop()
                if code in seen or depth > 10: return None
                if nodes[code]['level'] == level: result.add(code)
                todo.extend((c,depth+1,seen | {code}) for c in children.get(code,()))
                if len(result) > 400: return None
        return result

    def _hierarchy(self, plan, result):
        if plan.scope.series != SeriesKind.CURRENT or result.units != 'count': return set()
        nodes = self._catalogue()
        if nodes is None: return set()
        params = plan.parameters
        if any(c.code not in nodes or nodes[c.code]['level'] != c.level for c in plan.scope.categories):
            return set()
        coverage = result.coverage
        if (coverage.expected != len(params.root_codes) or coverage.present != len(params.root_codes)
                or not coverage.complete or coverage.missing_keys or coverage.duplicate_keys
                or coverage.null_values or coverage.truncated): return set()
        rows=[]
        for root in params.root_codes:
            codes = self._descendants(nodes,[root],params.descendant_level)
            if codes is None or not codes: return set()
            rows.append({'root_code':root,'root_label':nodes[root]['label'],
                         'descendant_level':params.descendant_level,'distinct_count':len(codes),
                         'descendant_codes':sorted(codes)})
        if not self._same(result.rows, rows) or len(result.receipts) != 1: return set()
        receipt = result.receipts[0]
        if (receipt.kind != ReceiptKind.CALCULATION or receipt.id != f'meta:hierarchy:{params.descendant_level}'
                or receipt.capture != plan.scope.capture or receipt.input_receipt_ids
                or receipt.source_uri is not None or receipt.sha256 is not None): return set()
        return {'native_scope_bound','complete_relevant_coverage','publisher_source_replay','distinct_native_code_count'}

    def _basket(self, plan, result):
        from src.axiom.cpi_workbook_weights import read_workbook_weights
        params, scope = plan.parameters, plan.scope
        basis = params.weight_basis
        subclass_basis = basis == 'published_workbook_scoped_subclass_share_2024'
        if (basis not in {'published_workbook_all_india_share_2024','published_workbook_scoped_subclass_share_2024'} or scope.series != SeriesKind.CURRENT
                or len(scope.geographies) != 1 or len(scope.sectors) != 1): return set()
        nodes = self._catalogue()
        if nodes is None or any(c.code not in nodes or nodes[c.code]['level'] != c.level for c in scope.categories):
            return set()
        if subclass_basis:
            if (not params.include_codes or params.exclude_codes or any(
                    code not in nodes or nodes[code]['level'] != 'sub_class' for code in params.include_codes)):
                return set()
            included = set(params.include_codes)
        elif params.include_codes:
            included = self._descendants(nodes, params.include_codes, 'item')
        else:
            included = {code for code, node in nodes.items() if node['level'] == 'item'}
        excluded = self._descendants(nodes, params.exclude_codes, 'item') if params.exclude_codes else set()
        if included is None or excluded is None: return set()
        leaves = sorted(included - excluded)
        if not leaves or len(leaves) > 400: return set()
        periods = set(scope.periods)
        if params.output == 'yoy': periods |= {shift_period(p, -12) for p in scope.periods}
        if not periods or len(periods) > 36: return set()
        geo, sec = scope.geographies[0], scope.sectors[0].value
        keys = set(product(periods, (geo,), (sec,), leaves))
        weight_receipts = {}
        native, obs, calc = self._operands(plan, result, keys, 'index_centi',
                                           levels={code:'sub_class' if subclass_basis else 'item' for code in leaves},
                                           weight_receipts=weight_receipts)
        if native is None or set(weight_receipts) != set(leaves): return set()
        source = read_workbook_weights(leaves, geo, sec, level='sub_class' if subclass_basis else 'item')
        workbook = {w.code:w for w in source.weights}
        if subclass_basis:
            for code,item in workbook.items():
                native_items = self._descendants(nodes, (code,), 'item')
                if native_items is None or not {entry[5] for entry in item.worksheet_entries} <= native_items:
                    return set()
        sectors = {'1','2'} if sec == 'Combined' else ({'1'} if sec == 'Rural' else {'2'})
        sql = ('SELECT worksheet_row, workbook_state_code, geography_label, workbook_sector_code, '
               'all_india_share, item_code FROM published_item_weight WHERE '
               + ('subclass_code' if subclass_basis else 'item_code') + '=? ORDER BY worksheet_row')
        with open_readonly_cpi(self.db_path) as db:
            for code in leaves:
                self.last_queries.append({'template':'V_CPI_WORKBOOK_ROWS','sql':sql,'parameters':[code]})
                rows = db.execute(sql,(code,)).fetchall()
                selected = [r for r in rows if str(r['workbook_sector_code']) in sectors
                            and (geo == 'All India' or r['geography_label'] == geo)]
                item, rec = workbook[code], weight_receipts[code]
                if len(selected) != len(item.worksheet_entries): return set()
                for row, entry in zip(selected,item.worksheet_entries):
                    if ((row['worksheet_row'],str(row['workbook_state_code']),row['geography_label'],
                         str(row['workbook_sector_code'])) != entry[:4]
                            or Decimal(str(row['all_india_share'])) != Decimal(entry[4])
                            or (subclass_basis and row['item_code'] != entry[5])): return set()
                loc = {'locator_version':'workbook-1','worksheet':'5.3d',
                       'worksheet_rows':list(item.worksheet_rows),
                       'worksheet_entries':[list(entry) for entry in item.worksheet_entries],
                       'code':code,'geography':geo,'sector':sec,'basis':basis,
                       'weight_text':str(item.all_india_share)}
                if (rec.id != f'weight:workbook:{geo}:{sec}:{code}' or rec.locator != loc
                        or rec.capture != scope.capture or rec.sha256 != source.sha256
                        or rec.source_uri != source.source_uri or rec.retrieved_at != source.retrieved_at
                        or rec.input_receipt_ids or rec.formula is not None): return set()
        weights = {code:workbook[code].all_india_share for code in leaves}
        denominator = sum(weights.values(),Decimal(0))
        if denominator <= 0: return set()
        units = 'percent_yoy' if params.output == 'yoy' else 'index_point'
        if result.units != units: return set()
        expected_rows, expected_calc = [], {}
        for period in scope.periods:
            prior = shift_period(period,-12) if params.output == 'yoy' else None
            def index(month):
                return sum((weights[c] * (Decimal(native[(month,geo,sec,c)]['index_centi']) / 100)
                            for c in leaves),Decimal(0)) / denominator
            current_index = index(period)
            prior_index = index(prior) if prior else None
            if prior_index is not None and prior_index <= 0: return set()
            value = (current_index / prior_index - 1) * 100 if prior else current_index
            expected_rows.append({'period':period,'prior_period':prior,'geography':geo,'sector':sec,
                'included_codes':leaves,'excluded_codes':list(params.exclude_codes),'resolved_leaf_count':len(leaves),
                'weight_basis':basis,'weight_sum':denominator,'basket_index':current_index,
                'prior_basket_index':prior_index,'value':value,'units':units})
            expected_calc[f'calc:weighted_basket:{period}'] = [r.id for r in obs.values()] + [r.id for r in weight_receipts.values()]
        if not self._same(result.rows,expected_rows) or not self._calc_ok(calc,expected_calc): return set()
        differences = []
        unavailable = 0
        for key, row in native.items():
            try:
                observed = Decimal(str(row['weight_text']))
                if not observed.is_finite(): raise ValueError('non-finite')
                differences.append(abs(observed - weights[key[3]]))
            except Exception:
                unavailable += 1
        self.last_sources.append({'kind':'publisher_weight_workbook','source_uri':source.source_uri,
                                  'sha256':source.sha256,'retrieved_at':source.retrieved_at,'basis':basis,
                                  'observation_weights_used_in_calculation':False,
                                  'observation_comparison':{'compared':len(differences),'unavailable':unavailable,
                                    'nonzero_differences':sum(d != 0 for d in differences),
                                    'max_absolute_difference':str(max(differences)) if differences else None}})
        return {'native_scope_bound','complete_relevant_coverage','publisher_source_replay',
                'matched_period_weights','independent_arithmetic_replay'}

    def _operands(self, plan, result, keys, field, *, levels, allow_null_value=False,
                  allow_missing=False, weight_receipts=None):
        fail = (None, None, None)
        coverage = result.coverage
        if (coverage.expected != len(keys) or coverage.truncated or coverage.duplicate_keys
                or (not allow_missing and (coverage.present != len(keys) or not coverage.complete or coverage.missing_keys))
                or (coverage.null_values and not allow_null_value)):
            return fail
        obs, calc, ids = {}, {}, set()
        for rec in result.receipts:
            if rec.id in ids:
                return fail
            ids.add(rec.id)
            if rec.kind == ReceiptKind.OBSERVATION:
                l = rec.locator
                key = (l['period'], l['geography'], l['sector'], l['code'])
                if key in obs:
                    return fail
                obs[key] = rec
            elif rec.kind == ReceiptKind.CALCULATION:
                if rec.capture != plan.scope.capture or rec.source_uri is not None or rec.sha256 is not None:
                    return fail
                calc[rec.id] = rec
            elif rec.kind == ReceiptKind.WEIGHT and weight_receipts is not None:
                code = rec.locator.get('code')
                if code in weight_receipts: return fail
                weight_receipts[code] = rec
            else:
                return fail
        missing = keys - set(obs)
        if (set(obs) - keys or (missing and not allow_missing)
                or coverage.present != len(obs)
                or set(coverage.missing_keys) != {'|'.join(key) for key in missing}
                or len(coverage.missing_keys) != len(missing)
                or (allow_missing and coverage.complete != (not missing))):
            return fail
        sql = '''SELECT o.observation_id, o.base_year, o.series, o.period,
                 g.source_label AS geography, s.source_label AS sector,
                 c.code AS category_code, c.level AS category_level, c.label AS category_label,
                 o.index_centi, o.yoy_centi, o.weight_text, o.imputation,
                 COALESCE(r.status, 'unknown') AS release_status,
                 p.raw_path, o.source_row, p.request_url, p.sha256 AS source_sha256, p.retrieved_at
                 FROM observation o JOIN geography g ON g.geo_id=o.geography_id
                 JOIN sector s ON s.sector_id=o.sector_id JOIN category c ON c.code=o.category_code
                 JOIN source_page p ON p.page_id=o.page_id
                 LEFT JOIN release_status_evidence r ON r.series=o.series AND r.period=o.period
                 WHERE o.base_year=? AND o.series=? AND o.period=? AND g.source_label=?
                   AND s.source_label=? AND c.code=?'''
        native = {}
        with open_readonly_cpi(self.db_path) as db:
            for key in sorted(keys):
                params = (plan.scope.base_year, plan.scope.series.value, *key)
                self.last_queries.append({'template':'V_CPI_OPERAND', 'sql':sql, 'parameters':list(params)})
                found = db.execute(sql, params).fetchmany(2)
                if key in missing:
                    if found: return fail
                    native[key] = None
                    continue
                if len(found) != 1:
                    return fail
                row = dict(found[0]); rec = obs[key]; loc = rec.locator
                mapping = {'raw_path':'raw_path', 'source_row':'source_row', 'period':'period',
                    'geography':'geography', 'sector':'sector', 'code':'category_code', 'series':'series',
                    'base_year':'base_year', 'index_centi':'index_centi', 'yoy_centi':'yoy_centi',
                    'weight_text':'weight_text', 'imputation':'imputation'}
                if (row['category_level'] != levels[key[3]] or (not allow_null_value and row[field] is None)
                        or rec.id != f"obs:{row['observation_id']}:observation"
                        or rec.sha256 != row['source_sha256'] or rec.source_uri != row['request_url']
                        or rec.retrieved_at != row['retrieved_at']
                        or rec.capture != f"base:{row['base_year']}:{row['series']}"
                        or rec.input_receipt_ids or rec.formula is not None
                        or any(loc.get(a) != row[b] for a,b in mapping.items())
                        or not self.receipt_verifier.verify(rec).verified):
                    return fail
                native[key] = row
        if missing and not self._verify_absent_partitions(plan, missing, levels):
            return fail
        return native, obs, calc

    @staticmethod
    def _same(actual, expected):
        numeric = {'value', 'cutoff_value', 'left_value', 'right_value', 'difference',
                   'weight_sum', 'basket_index', 'prior_basket_index'}
        if len(actual) != len(expected): return False
        def norm(row):
            return {k: (Decimal(str(v)) if k in numeric and v is not None else
                        list(v) if isinstance(v, tuple) else v) for k,v in row.items()}
        return all(norm(a) == norm(b) for a,b in zip(actual, expected))

    @staticmethod
    def _calc_ok(calc, expected):
        if set(calc) != set(expected): return False
        return all(len(r.input_receipt_ids) == len(set(r.input_receipt_ids))
                   and set(r.input_receipt_ids) == set(expected[k]) for k,r in calc.items())

    def _rank(self, plan, result, native, obs, calc, field):
        units = 'index_point' if plan.measure == Measure.INDEX else 'percent_yoy'
        if result.units != units: return False
        desc = plan.parameters.direction == 'desc'
        ordered = sorted(native.items(), key=lambda item: (
            -item[1][field] if desc else item[1][field], item[0][1], item[0][0], item[0][2], item[0][3]))
        rows, prior, rank = [], None, 0
        for i, (key, r) in enumerate(ordered, 1):
            if prior is None or r[field] != prior: rank, prior = i, r[field]
            if rank <= plan.parameters.n:
                rows.append({'rank':rank,'period':key[0],'geography':key[1],'sector':key[2], 'code':key[3],
                             'category':r['category_label'], 'value':Decimal(r[field])/100,
                             'imputation':r['imputation'], 'release_status':r['release_status']})
        calc_id = f'calc:rank:{plan.parameters.direction}:{plan.parameters.n}'
        return self._same(result.rows, rows) and self._calc_ok(calc, {calc_id:[r.id for r in obs.values()]})

    def _threshold(self, plan, result, native, obs, calc, field):
        if result.units != ('index_point' if plan.measure == Measure.INDEX else 'percent_yoy'): return False
        ref = plan.parameters.reference
        reference_key = ((ref['period'],ref['geography'],ref['sector'],ref['category_code']) if ref else None)
        if ref:
            cutoff = Decimal(native[reference_key][field])
        else:
            threshold = Decimal(plan.parameters.value_decimal)
            parts = threshold.as_tuple()
            cutoff = Decimal((parts.sign,parts.digits,parts.exponent+2))
        predicate = {'gt':operator.gt, 'lt':operator.lt, 'gte':operator.ge, 'lte':operator.le}[plan.parameters.operator]
        rows=[]
        for key,r in sorted(native.items()):
            if key == reference_key or not predicate(Decimal(r[field]), cutoff): continue
            rows.append({'period':key[0], 'geography':key[1], 'sector':key[2], 'code':key[3],
                'category':r['category_label'], 'level':r['category_level'], 'value':Decimal(r[field])/100,
                'cutoff_value':cutoff/100 if ref else Decimal(plan.parameters.value_decimal),
                'imputation':r['imputation'], 'release_status':r['release_status']})
        direction = -1 if plan.parameters.operator in ('gt','gte') else 1
        rows.sort(key=lambda r: (r['period'], direction * r['value'], r['geography'], r['sector'], r['code']))
        return self._same(result.rows, rows) and self._calc_ok(calc, {
            f'calc:threshold:{plan.parameters.operator}':[r.id for r in obs.values()]})

    def _compare(self, plan, result, native, obs, calc, field):
        units = 'index_point' if plan.measure == Measure.INDEX else 'percentage_point'
        if result.units != units: return False
        dim, left, right = plan.parameters.dimension, plan.parameters.left, plan.parameters.right
        scopes = {'geography':plan.scope.geographies, 'sector':tuple(s.value for s in plan.scope.sectors),
                  'category':tuple(c.code for c in plan.scope.categories)}
        if set(scopes[dim]) != {left,right}: return False
        if dim == 'sector': slices = product(plan.scope.periods, plan.scope.geographies, (c.code for c in plan.scope.categories))
        elif dim == 'geography': slices = product(plan.scope.periods, (s.value for s in plan.scope.sectors), (c.code for c in plan.scope.categories))
        else: slices = product(plan.scope.periods, plan.scope.geographies, (s.value for s in plan.scope.sectors))
        rows, expected_calc = [], {}
        for sl in slices:
            if dim == 'sector': lk, rk = (sl[0],sl[1],left,sl[2]), (sl[0],sl[1],right,sl[2])
            elif dim == 'geography': lk, rk = (sl[0],left,sl[1],sl[2]), (sl[0],right,sl[1],sl[2])
            else: lk, rk = (sl[0],sl[1],sl[2],left), (sl[0],sl[1],sl[2],right)
            lv, rv = Decimal(native[lk][field])/100, Decimal(native[rk][field])/100
            rows.append({'slice':sl,'dimension':dim,'left':left,'right':right,'left_value':lv,
                         'right_value':rv,'difference':lv-rv,'units':units})
            expected_calc['calc:compare:'+'|'.join(sl)] = [obs[lk].id, obs[rk].id]
        return self._same(result.rows, rows) and self._calc_ok(calc, expected_calc)

    def _quarter(self, plan, result, native, obs, calc, field):
        if result.units != 'percent_yoy': return False
        rows, expected_calc = [], {}
        ratio = plan.parameters.method == 'ratio_of_quarter_mean_indices'
        for g,s,c,q in product(plan.scope.geographies, plan.scope.sectors, plan.scope.categories, plan.parameters.quarters):
            current = quarter_months(q)
            prior = tuple(shift_period(m,-12) for m in current) if ratio else ()
            keys = [(m,g,s.value,c.code) for m in (*current,*prior)]
            vals = [Decimal(native[k][field])/100 for k in keys]
            if ratio:
                denominator = sum(vals[3:]) / 3
                if denominator <= 0: return False
                value = (sum(vals[:3]) / 3 / denominator - 1) * 100
            else: value = sum(vals) / 3
            rows.append({'quarter':q,'method':plan.parameters.method,'geography':g,'sector':s.value,
                         'code':c.code,'value':value,'units':'percent_yoy'})
            expected_calc[f'calc:quarterly:{q}:{g}:{s.value}:{c.code}'] = [obs[k].id for k in keys]
        rows.sort(key=lambda row: (row['quarter'], row['geography'], row['sector'], row['code']))
        return self._same(result.rows, rows) and self._calc_ok(calc, expected_calc)

    def _imputation(self, plan, result, native, calc):
        if result.units != 'count' or calc: return False
        def collect(periods):
            counts = {'Y':0,'N':0,'NULL':0,'absent':0}; details=[]
            for p,g,s,c in product(periods, plan.scope.geographies, plan.scope.sectors, plan.scope.categories):
                key=(p,g,s.value,c.code); item=native[key]
                flag='absent' if item is None else item['imputation']
                if flag not in ('Y','N',None,'absent'): return None
                counts['NULL' if flag is None else flag] += 1
                details.append({'key':'|'.join(key),'flag':flag})
            return counts,details
        current=collect(plan.scope.periods)
        if current is None: return False
        row={'current':current[0], 'current_rows':current[1],
             'null_interpretation':'NULL is an unreported flag and does not establish that imputation was absent.'}
        total_null=current[0]['NULL']
        if plan.parameters.include_prior:
            prior=collect(tuple(shift_period(m,-12) for m in plan.scope.periods))
            if prior is None: return False
            row.update(prior=prior[0], prior_rows=prior[1]); total_null+=prior[0]['NULL']
        groups = []
        quarters = sorted({f'{m[:4]}-Q{(int(m[5:7])-1)//3+1}' for m in plan.scope.periods})
        for quarter,g,s,c in product(quarters, sorted(plan.scope.geographies),
                                      sorted(plan.scope.sectors,key=lambda s:s.value),
                                      sorted(plan.scope.categories,key=lambda c:c.code)):
            months = [m for m in plan.scope.periods if f'{m[:4]}-Q{(int(m[5:7])-1)//3+1}' == quarter]
            group = {'quarter':quarter,'geography':g,'sector':s.value,'code':c.code}
            for label,periods in [('current',months), *([('prior',[shift_period(m,-12) for m in months])]
                                                         if plan.parameters.include_prior else [])]:
                counts={'Y':0,'N':0,'NULL':0,'absent':0}
                for m in periods:
                    item=native[(m,g,s.value,c.code)]
                    flag='absent' if item is None else item['imputation']
                    counts['NULL' if flag is None else flag]+=1
                group[label]=counts
            groups.append(group)
        row['grouped']=groups
        return result.coverage.null_values == total_null and self._same(result.rows,[row])
