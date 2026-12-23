"""Bounded question interpretation, typed plans and source-replayed execution."""
from dataclasses import asdict, dataclass
from enum import StrEnum
from fractions import Fraction
from functools import lru_cache
from itertools import islice
import calendar
import os
from pathlib import Path
import re
import statistics

from src.axiom.data import QueryError
from src.axiom.datasets import U, CoverageError, compare_observations
from src.axiom.discovery_verification import _pearson_independent, _influential_sensitivity_replay
from src.axiom.economic_catalogue import DETAILS, EconomicCatalogue, SeriesFilter
from src.axiom.economic_model import EconomicSeries, calendar_periods, period_start
from src.axiom.research_evidence import SourceReplay

ALIASES = {
    'cpi': ('consumer price index', 'mospi cpi', 'mospi', 'cpi'),
    'wpi': ('wholesale price index', 'oea wpi', 'oea', 'wpi'),
    'ppac': ('ppac', 'petroleum planning and analysis cell'),
    'kerala_des': ('statewide essential prices', 'essential prices', 'des 86', 'des #86', '#86'),
    'kerala_market': ('market intelligence', 'des 85', 'des #85', '#85'),
    'kerala_agriculture': ('kerala agricultural statistics', 'agricultural statistics', 'agriculture statistics'),
}
MAX_PERIODS = 60
MAX_SERIES = 2


class Operation(StrEnum):
    FACT = 'fact'
    HISTORY = 'history'
    COMPARE = 'compare'
    CHANGE = 'change'
    INFLATION = 'inflation'
    DESCRIBE = 'describe'
    ASSOCIATION = 'association'
    SENSITIVITY = 'sensitivity'
    PUBLISHER = 'publisher'
    ACCOUNTING = 'accounting'


@dataclass(frozen=True)
class Binding:
    series: EconomicSeries
    capture: str


@dataclass(frozen=True)
class Plan:
    operation: Operation
    bindings: tuple[Binding, ...]
    periods: tuple[str, ...]
    datasets: tuple[str, ...]


class Clarification(QueryError):
    def __init__(self, message, choices=()):
        super().__init__(message)
        self.choices = choices


class Unsupported(QueryError):
    pass


def words(value):
    text = re.sub(r"(?<=\w)['’]s\b", '', value.casefold())
    return ' '.join(re.findall(r'\w+', text))


def contains(text, value):
    return bool(value) and f' {value} ' in f' {text} '


def matches(text, values):
    found = {value for value in values if contains(text, value)}
    return {value for value in found if not any(value != other and contains(other, value) for other in found)}


def label(series):
    if series.dataset == 'cpi' and series.code == 'GENERAL':
        return 'general'
    if series.dataset == 'wpi' and series.label == 'Wholesale Price Index':
        return 'all commodities'
    return words(re.sub(r'\s*\([^()]*\)\s*$', '', series.label))


MONTHS = {name.casefold(): f'{index:02}' for index in range(1, 13)
          for name in (calendar.month_name[index], calendar.month_abbr[index])}
DATE = re.compile(r'\b\d{4}-(?:\d{2})(?:-\d{2})?\b|\b(?:' + '|'.join(MONTHS) + r')\.?\s+\d{4}\b',
                  re.IGNORECASE)
CPI_EDITIONS = {'current': 'current', 'back series': 'back', 'backseries': 'back'}
MEASURES = {'index': ('index', 'index level'), 'yoy': ('inflation', 'year over year', 'yoy'),
            'price': ('price', 'prices'), 'area': ('area', 'acreage'),
            'production': ('production', 'output'), 'yield': ('yield',)}
FILLER = set(('what was were is are the a an in for of on by to at between from through and vs versus with how '
              'much did does show give list tell me report retrieve find look up get published recorded value values '
              'observations observation series time trend history change changes changed growth percent percentage recorded quote '
              'difference compare comparison across mean average minimum maximum summary descriptive statistics '
              'correlate correlation association pearson sensitivity influential exclude leave one out monthly daily '
              'annual base year level levels dataset data all crop period rate rates point points rs rupees '
              'cost costed look like where had over its then there describe calculate compute decompose decomposition accounting india nationwide national statewide '
              'government retail month if do we see track move also including and then').split())


def date_tokens(question):
    result = []
    for match in DATE.finditer(question):
        token = match.group().casefold().replace('.', '')
        if token[0].isalpha():
            month, year = token.split()
            token = f'{year}-{MONTHS[month]}'
        result.append(token)
    return tuple(dict.fromkeys(result))


def identify_operation(text, *, period_count):
    if re.search(r'\b(publisher|publishes|published by|source agency|who publishes)\b', text):
        return Operation.PUBLISHER
    if re.search(r'\b(sensitivity|leave one out|influential)\b', text):
        return Operation.SENSITIVITY
    if re.search(r'\b(correlate|correlation|association|pearson|move together)\b', text):
        return Operation.ASSOCIATION
    if re.search(r'\b(decompose|decomposition|accounting)\b', text):
        return Operation.ACCOUNTING
    if re.search(r'\b(inflation|year over year|yoy)\b', text):
        return Operation.INFLATION
    if re.search(r'\b(percent|percentage|growth|rose|fell|changed|increase|decrease)\b', text):
        return Operation.CHANGE
    if re.search(r'\b(mean|average|minimum|maximum|summary|descriptive statistics)\b', text):
        return Operation.DESCRIBE
    if re.search(r'\b(compare|comparison|difference|versus|vs)\b', text):
        return Operation.COMPARE
    if re.search(r'\b(time series|history|trend)\b', text) or (period_count > 1
            and re.search(r'\b(series|through|from|between)\b', text)):
        return Operation.HISTORY
    return Operation.FACT


class ResearchEngine:
    def __init__(self, catalogue=None):
        self.catalogue = catalogue or EconomicCatalogue()

    @lru_cache(maxsize=12)
    def bindings(self, dataset):
        captures = self.catalogue.captures(dataset)
        if not captures:
            raise CoverageError(f'No capture is available for {dataset}.')
        scope = SeriesFilter(dataset)
        if dataset == 'cpi':
            return tuple(Binding(series, captures[0].id)
                         for series in self.catalogue._cpi_series(scope, 250_001, 0))
        result = []
        for capture in captures:
            offset = 0
            while offset is not None:
                page = self.catalogue.series(scope, limit=200, offset=offset, capture=capture.id)
                result.extend(Binding(series, capture.id) for series in page.series)
                offset = page.next_offset
        return tuple(result)

    def search_bindings(self, dataset, search, limit):
        if dataset == 'cpi':
            captures = self.catalogue.captures(dataset)
            if not captures:
                raise CoverageError(f'No capture is available for {dataset}.')
            return [Binding(series, captures[0].id) for series in self.catalogue._cpi_series(
                SeriesFilter(dataset), limit, 0, search=search)]
        return list(islice((binding for binding in self.bindings(dataset)
                            if search in binding.series.label.casefold()
                            or search == binding.series.code), limit))

    @lru_cache(maxsize=12)
    def vocabulary(self, dataset):
        return {name: frozenset(getter(binding.series) for binding in self.bindings(dataset)) for name, getter in {
            'labels': label, 'places': lambda s: words(s.geography),
            'units': lambda s: words(s.unit), 'bases': lambda s: words(s.base_year),
        }.items()}

    def interpret(self, question):
        text = words(question)
        causal = r'\b(cause|caused|causal|causality|forecast|predict|prediction|elasticity|because|impact|effect|why)\b'
        if re.search(causal, text):
            raise Unsupported('The captured observational series cannot identify causal effects or support forecasts.')
        datasets = tuple(key for key, aliases in ALIASES.items() if any(
            contains(text, words(alias)) for alias in aliases if not alias.startswith('#')
        ) or any(re.search(r'#\s*' + alias[1:] + r'\b', question)
                 for alias in aliases if alias.startswith('#')))
        if not datasets:
            raise Clarification('Name the dataset, then specify the commodity, geography and period.')
        periods = date_tokens(question)
        operation = identify_operation(text, period_count=len(periods))
        if operation == Operation.PUBLISHER:
            return Plan(operation, (), (), datasets)
        if operation not in {Operation.ASSOCIATION, Operation.SENSITIVITY} and len(datasets) > 1:
            raise Clarification('Choose one dataset for level retrieval or comparison.')
        if operation in {Operation.ASSOCIATION, Operation.SENSITIVITY}:
            if not re.search(r'\b(change|changes|growth)\b', text):
                raise Clarification('Specify monthly percentage changes if that is the intended association.')
            if re.search(r'\b(lag|lagged|lagging|spearman|levels|rolling)\b', text):
                raise Unsupported('The general association tool computes same-month Pearson correlation of percent changes.')
        if not periods:
            raise Clarification('Specify a month, day or crop year within the captured scope.')
        scope_text = words(DATE.sub(' ', question))
        scope_text = re.sub(r'\bdes\s+(?:85|86)\b|\b(?:85|86)\b', ' ', scope_text)
        scope_text = ' '.join(scope_text.split())
        # A year such as 2024 is only a base selector when named as such.
        base = re.search(r'\bbase(?:\s+year)?\s+(\d{4}(?:-\d{2})?)\b', question, re.I)
        if base:
            periods = tuple(period for period in periods if period != base[1])
        recognized = set(FILLER)
        recognized.update(('des', '85', '86', 'combined', 'rural', 'urban', 'full', 'capture'))
        recognized.update(word for alias in CPI_EDITIONS for word in alias.split())
        recognized.update(word for synonyms in MEASURES.values() for synonym in synonyms
                          for word in synonym.split())
        for aliases in ALIASES.values():
            recognized.update(word for alias in aliases for word in words(alias).split())
        selected = []
        for dataset in datasets:
            bindings, lexicon = self.resolve_text(dataset, scope_text, operation, periods, base)
            selected.extend(bindings)
            recognized.update(lexicon)
        residual = set(scope_text.split()) - recognized
        if base:
            residual -= set(words(base[1]).split())
        if residual:
            raise Clarification('Confirm the unrecognized part of the question: ' + ', '.join(sorted(residual)))
        return self.plan(operation, tuple(selected), periods)

    def resolve_text(self, dataset, text, operation, periods, base):
        vocabulary = self.vocabulary(dataset)
        names = matches(text, vocabulary['labels'])
        places = matches(text, vocabulary['places'])
        if dataset == 'kerala_agriculture' and len(places) > 1:
            places.discard('kerala')  # The publisher name includes the encompassing state.
        units = matches(text, vocabulary['units'] - {'unknown', 'not applicable', 'index point'})
        if not names:
            raise Clarification(f'Name a native commodity or category in {dataset}.')
        if len(names) > MAX_SERIES or len(places) > MAX_SERIES or (len(names) > 1 and len(places) > 1):
            raise Clarification('Use at most two operands, changing either commodity or geography.')
        if dataset in {'cpi', 'ppac', 'kerala_market', 'kerala_agriculture'} and not places:
            raise Clarification(f'Specify the native geography for {dataset}.')
        measures = {measure for measure, aliases in MEASURES.items() if any(contains(text, a) for a in aliases)}
        if dataset == 'cpi':
            measures = {'yoy' if operation in {Operation.INFLATION, Operation.ACCOUNTING} else 'index'}
        elif operation == Operation.INFLATION:
            if dataset != 'wpi':
                raise Unsupported('Inflation applies to a price index. Use percentage change for price levels.')
            measures = {'index'}
        populations = {p for p in ('combined', 'rural', 'urban') if contains(text, p)}
        editions = {native for edition, native in CPI_EDITIONS.items() if contains(text, edition)}
        candidates = [binding for binding in self.bindings(dataset) if label(binding.series) in names]
        candidates = [binding for binding in candidates if (
            (not places or words(binding.series.geography) in places)
            and (not units or words(binding.series.unit) in units)
            and (not measures or binding.series.measure in measures)
            and (not base or binding.series.base_year == base[1])
            and (dataset != 'cpi' or not populations or words(binding.series.population) in populations)
            and (dataset != 'cpi' or not editions or words(binding.series.native_edition).replace(' ', '') in editions)
            and (not contains(text, 'daily') or binding.series.frequency == 'daily')
            and (not contains(text, 'monthly') or binding.series.frequency == 'monthly')
        )]
        if dataset == 'wpi' and contains(text, 'full capture'):
            captures = self.catalogue.captures(dataset)
            largest = max(item.artifacts for item in captures)
            selected_captures = {item.id for item in captures if item.artifacts == largest}
            candidates = [b for b in candidates if b.capture in selected_captures]
        compatible_periods = []
        for binding in candidates:
            try:
                for period in periods:
                    period_start(period, binding.series.frequency, binding.series.calendar)
            except QueryError:
                continue
            compatible_periods.append(binding)
        # Bind each explicitly named operand. Never narrow scope by choosing an available result.
        selected = []
        for name in sorted(names, key=text.index):
            for place in sorted(places or {''}, key=text.index):
                choices = [b for b in compatible_periods if label(b.series) == name
                           and (not place or words(b.series.geography) == place)]
                if len(choices) != 1:
                    raise Clarification(f'Choose the native scope for {name} {place}.',
                                        tuple(self.descriptor(b) for b in (choices or candidates)[:24]))
                selected.append(choices[0])
        return selected, {word for entry in names | places | units for word in entry.split()}

    @staticmethod
    def descriptor(binding):
        series = binding.series
        return {'series_id': series.id, 'capture': binding.capture, **asdict(series)}

    def structured(self, payload):
        if not isinstance(payload, dict) or set(payload) != {'operation', 'operands', 'periods'}:
            raise QueryError('Supply operation, operands and periods.')
        if (not isinstance(payload['operands'], list) or not 1 <= len(payload['operands']) <= MAX_SERIES
                or not isinstance(payload['periods'], list)
                or not all(isinstance(p, str) for p in payload['periods'])):
            raise QueryError('Supply one or two catalogue operands and valid periods.')
        bindings = []
        for operand in payload['operands']:
            if not isinstance(operand, dict) or set(operand) != {'dataset', 'series_id', 'capture'}:
                raise QueryError('Select a catalogue series and capture.')
            if not all(isinstance(value, str) for value in operand.values()) or operand['dataset'] not in DETAILS:
                raise QueryError('Invalid catalogue operand.')
            choices = [b for b in self.bindings(operand['dataset'])
                       if (b.series.id, b.capture) == (operand['series_id'], operand['capture'])]
            if len(choices) != 1:
                raise QueryError('The selected series and capture could not be resolved.')
            bindings.extend(choices)
        return self.plan(Operation(payload['operation']), tuple(bindings), tuple(payload['periods']))

    @staticmethod
    def plan(operation, bindings, periods):
        if operation == Operation.PUBLISHER or not bindings or not 1 <= len(periods) <= 2:
            raise Clarification('Supply one endpoint or two ordered period endpoints.')
        if len(bindings) > MAX_SERIES or len(set(bindings)) != len(bindings):
            raise Clarification('Choose one or two distinct native series.')
        count = len(bindings)
        concurrent = {Operation.ASSOCIATION, Operation.SENSITIVITY}
        if operation in concurrent and (count != 2 or len(periods) != 2):
            raise Clarification('Association requires two native monthly series and a period window.')
        if operation in {Operation.CHANGE, Operation.HISTORY, Operation.DESCRIBE} and len(periods) != 2:
            raise Clarification('Specify start and end periods for this operation.')
        if operation in {Operation.FACT, Operation.INFLATION} and (count != 1 or len(periods) != 1):
            raise Clarification('Choose one series and one period for a point lookup.')
        if operation == Operation.COMPARE and (count + len(periods) != 3):
            raise Clarification('Compare two periods in one series, or two series at one period.')
        if operation == Operation.COMPARE and any(binding.series.unit == U for binding in bindings):
            raise Unsupported('Level comparison requires known native units.')
        if operation == Operation.COMPARE and count == 2:
            a, b = (binding.series for binding in bindings)
            dimensions = ('dataset', 'measure', 'unit', 'frequency', 'calendar', 'population',
                          'base_year', 'native_edition', 'aggregation', 'measurement_method', 'transaction_stage')
            if (a.unit == U or any(getattr(a, key) != getattr(b, key) for key in dimensions)
                    or a.area.level != b.area.level
                    or (a.area != b.area and a.code != b.code) or bindings[0].capture != bindings[1].capture):
                raise Unsupported('Level comparison requires compatible native scopes, units, statistical measures and captures.')
        if operation in concurrent:
            a, b = (binding.series for binding in bindings)
            if (a.frequency != 'monthly' or b.frequency != 'monthly' or a.calendar != b.calendar
                    or a.area != b.area or any(s.measure not in {'index', 'price'} or s.unit == U for s in (a, b))):
                raise Unsupported('Association uses monthly percent changes in positive price or index levels in the same geography.')
        if operation == Operation.ACCOUNTING:
            if (count != 1 or len(periods) != 2 or bindings[0].series.dataset != 'cpi'
                    or bindings[0].series.native_edition != 'Current' or bindings[0].series.measure != 'yoy'):
                raise Clarification('Accounting requires one Current CPI year-over-year series and two ordered months.')
        if operation == Operation.INFLATION:
            series = bindings[0].series
            if (series.dataset, series.measure) not in {('cpi', 'yoy'), ('wpi', 'index')}:
                raise Unsupported('Choose published CPI inflation or a WPI index for year-over-year inflation.')
        for binding in bindings:
            series = binding.series
            bounds = [period_start(p, series.frequency, series.calendar) for p in periods]
            if len(bounds) == 2:
                if bounds[0] >= bounds[1]:
                    raise QueryError('Use ordered, distinct period endpoints.')
                distance = (bounds[1] - bounds[0]).days
                max_distance = {'daily': MAX_PERIODS - 1, 'monthly': MAX_PERIODS * 31,
                                'annual': MAX_PERIODS * 366}[series.frequency]
                if distance > max_distance:
                    raise QueryError(f'The investigation exceeds the {MAX_PERIODS}-period budget.')
                if len(calendar_periods(*periods, series.frequency, series.calendar)) > MAX_PERIODS:
                    raise QueryError(f'The investigation exceeds the {MAX_PERIODS}-period budget.')
        return Plan(operation, bindings, periods, tuple(dict.fromkeys(b.series.dataset for b in bindings)))

    def execute(self, plan, emit, *, state=None):
        emit('Plan validated', {'operation': plan.operation, 'periods': plan.periods,
                                'operands': [self.descriptor(b) for b in plan.bindings],
                                'obligations': ['native scope', 'publisher source replay', 'complete operands',
                                                'calculation replay']})
        if plan.operation == Operation.PUBLISHER:
            from src.axiom.semantic_store import STORE, get_claim, graph_version, projection_terms
            store = Path(os.environ.get('AXIOM_SEMANTIC_STORE', STORE))
            graph = graph_version(path=store) if store.is_file() else None
            terms = projection_terms(graph['projection_id'], path=store) if graph else ()
            selected = {term['id'] for term in terms if term['dataset'] in plan.datasets}
            edges = []
            for claim_id, status in graph['edges_json'] if graph else ():
                if status != 'published':
                    continue
                claim = get_claim(claim_id, path=store)
                if claim and ({claim['subject_id'], claim['object_id']} & selected):
                    edges.append({key: claim[key] for key in ('id', 'subject_id', 'object_id', 'predicate',
                                                              'evidence_ids') if key in claim})
            rows = [asdict(info) for info in self.catalogue.datasets() if info.id in plan.datasets]
            emit('Catalogue and reviewed graph consulted', {
                'version': graph['id'] if graph else None, 'projection': graph['projection_id'] if graph else None,
                'reviewed_edges': edges[:24],
                'terms': [{'id': term['id'], 'dataset': term['dataset'], 'label': term['label']}
                          for term in terms if term['dataset'] in plan.datasets][:24],
            })
            return {'status': 'answered', 'answer': ' '.join(f"{r['id']}: {r['publisher']}." for r in rows),
                    'datasets': rows, 'graph_version': graph['id'] if graph else None}
        if plan.operation == Operation.ACCOUNTING:
            from src.axiom.datasets import Request
            from src.axiom.investigation_agent import encode, run_verified_decomposition
            from src.axiom.investigation_contracts import InvestigationRequest, Objective, Purpose
            series = plan.bindings[0].series
            target = Request('cpi', series.code, series.geography, plan.periods[1], series.unit,
                             series.frequency, series.population)
            request = InvestigationRequest(target, plan.periods[0], Objective.MOVEMENT, Purpose.NATIVE)
            emit('Running CPI decomposition', {'tool': 'run_verified_decomposition', 'request': asdict(request)})
            raw = run_verified_decomposition(request)
            import json
            report = json.loads(json.dumps(raw, default=encode))
            if raw['status'] != 'complete':
                return {'status': 'partial', 'answer': 'CPI decomposition did not meet its verification obligations.',
                        'unresolved': [raw['termination']], 'accounting': report}
            calculation = next(event for event in report['trace']
                               if event.get('verification') == 'calculation_replayed')
            finding = report['findings']['mathematical'][0]
            total, current, prior = (float(Fraction(finding[key])) for key in
                                     ('derived_rate_change', 'current_index_effect', 'prior_year_index_effect'))
            answer = (f'{series.label} CPI inflation changed by {total:+.4f} percentage points on the '
                      f'index-implied measure. Under the numerator-first convention, the current index term '
                      f'was {current:+.4f} points and the prior-year index term was {prior:+.4f} points. '
                      'These terms are arithmetic contributions.')
            return {'status': 'answered', 'answer': answer, 'calculation': calculation, 'accounting': report}
        return self.retrieve_and_analyze(plan, emit, state)

    def retrieve_and_analyze(self, plan, emit, state=None):
        replay = SourceReplay(self.catalogue)
        receipts, missing, operands = [], [], []
        if state is not None:
            state.update(observations=receipts, unresolved=missing)
        for binding in plan.bindings:
            series = binding.series
            periods = plan.periods
            if plan.operation in {Operation.HISTORY, Operation.DESCRIBE, Operation.ASSOCIATION, Operation.SENSITIVITY}:
                periods = calendar_periods(*periods, series.frequency, series.calendar)
            if plan.operation == Operation.INFLATION and series.dataset == 'wpi':
                period = periods[0]
                periods = (f'{int(period[:4])-1:04}{period[4:]}', period)
            emit('Retrieving observations', {'tool': 'EconomicCatalogue.retrieve', 'series': series.id,
                                             'capture': binding.capture, 'periods': periods})
            rows = []
            for period in periods:
                try:
                    row = self.catalogue._retrieve(series, period, binding.capture)
                except CoverageError as error:
                    missing.append({'series': series.id, 'period': period, 'reason': str(error)})
                    continue
                emit('Replaying publisher source', {'tool': 'SourceReplay.verify', 'period': period,
                                                    'observation': row.id})
                verdict = replay.verify(row)
                rows.append(row)
                receipts.append({'id': row.id, **asdict(row), 'value': str(row.value),
                                 'numeric': float(row.value), 'verification': verdict})
            operands.append(rows)
        result = {'observations': receipts, 'unresolved': missing}
        if missing:
            return result | {'status': 'partial' if receipts else 'unsupported',
                             'answer': 'Some requested observations are unavailable. Derived results require complete operands.'}
        if plan.operation in {Operation.FACT, Operation.HISTORY} or sum(map(len, operands)) == 1:
            findings = [f"{row.series.label}, {row.series.geography}, {row.period}: "
                        f"{float(row.value):,.6g} {row.series.unit}" for rows in operands for row in rows]
            return result | {'status': 'answered', 'answer': '; '.join(findings) if len(findings) <= 4
                             else f'{len(findings)} verified observations. See the table for individual values.'}
        emit('Calculating and checking results', {'tool': plan.operation, 'observations': [r['id'] for r in receipts]})
        derived = analyze(plan.operation, operands)
        return result | {'status': 'answered', 'answer': derived['answer'], 'calculation': derived}


def analyze(operation, operands):
    if operation in {Operation.ASSOCIATION, Operation.SENSITIVITY}:
        left, right = operands
        if len(left) < 7 or any(row.value <= 0 for row in left + right):
            raise Unsupported('Association requires at least six paired changes from positive, complete monthly levels.')
        changes = [tuple(current.value / previous.value - 1 for previous, current in zip(rows, rows[1:]))
                   for rows in operands]
        correlation = statistics.correlation(*changes) if all(len(set(x)) > 1 for x in changes) else None
        if correlation is None:
            raise Unsupported('Pearson correlation is undefined for constant changes.')
        if abs(correlation - _pearson_independent(*changes)) > 1e-10:
            raise QueryError('Independent Pearson replay disagreed.')
        pairs = tuple((x.period, y.period, a, b) for x, y, a, b in zip(left[1:], right[1:], *changes))
        result = {'pearson': correlation, 'pairs': [(p, q, str(a), str(b)) for p, q, a, b in pairs],
                  'verification': 'independent_pearson_replay',
                  'answer': f'Pearson r = {correlation:.4f} across {len(pairs)} paired monthly percentage changes. '
                            'This measures association. The source populations and measurement methods can differ.'}
        if operation == Operation.SENSITIVITY:
            sensitivity = _influential_sensitivity_replay(pairs, 5)
            result['sensitivity'] = sensitivity
            reduced = sensitivity.get('pearson')
            detail = f'r = {reduced:.4f}' if reduced is not None else 'correlation becomes undefined'
            result['answer'] += f" Excluding {sensitivity['excluded_month']}, {detail}."
        return result
    if operation == Operation.DESCRIBE:
        values = [{key: str(value) for key, value in {
            'mean': statistics.mean(row.value for row in rows),
            'minimum': min(row.value for row in rows), 'maximum': max(row.value for row in rows),
        }.items()} | {'series': rows[0].series.id, 'unit': rows[0].series.unit, 'count': len(rows)}
                  for rows in operands]
        return {'statistics': values, 'answer': ' '.join(
            f"{rows[0].series.label} ({rows[0].series.geography}): mean {float(Fraction(value['mean'])):.6g}, "
            f"range {float(Fraction(value['minimum'])):.6g}–{float(Fraction(value['maximum'])):.6g} "
            f"{value['unit']} for {value['count']} observations." for rows, value in zip(operands, values))}
    same_series = len(operands) == 1
    pairs = [(operands[0][0], operands[1][0])] if operation == Operation.COMPARE and not same_series else operands
    findings = []
    for baseline, reference in pairs:
        if operation in {Operation.CHANGE, Operation.INFLATION}:
            if baseline.value <= 0 or reference.series.measure == 'yoy' or reference.series.unit == U:
                raise Unsupported('Percentage change requires known units and a positive baseline in a level series.')
            value = 100 * (reference.value - baseline.value) / baseline.value
            if compare_observations(reference, baseline, 'percent_change').value != value:
                raise QueryError('Independent percentage calculation disagreed.')
            unit = 'percent'
        else:
            value, unit = reference.value - baseline.value, reference.series.unit
            if reference.series.measure == 'yoy':
                unit = 'percentage_point'
            if same_series and compare_observations(reference, baseline, 'difference').value != value:
                raise QueryError('Independent difference calculation disagreed.')
        findings.append({'baseline': baseline.id, 'reference': reference.id, 'value': str(value), 'unit': unit,
                         'description': f'{reference.series.label} ({reference.series.geography}, {reference.period}) '
                         f'minus or relative to {baseline.series.label} ({baseline.series.geography}, {baseline.period})'
                         })
    return {'comparisons': findings, 'answer': ' '.join(
        f"{f['description']}: {float(Fraction(f['value'])):.6g} {f['unit']}." for f in findings)}
