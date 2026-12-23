"""Read-only economic catalogue shared by deterministic services and future agents."""
from dataclasses import asdict, dataclass
from functools import cached_property
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

from src.axiom.data import QueryError
from src.axiom.datasets import (
    CATALOGUE, CITIES, NA, U, CoverageError, Dataset, FrozenDatasets, Request, Source
)
from src.axiom.economic_model import (
    Coverage, EconomicObservation, EconomicSeries, Geography, calendar_periods, period_start,
)
from src.axiom.economic_sources import INDIA, series_for
from src.axiom.economic_store import STORE, decode_series, reader
from src.discovery.fixtures import ROOT, STORE as CPI_STORE, digest


@dataclass(frozen=True)
class DatasetInfo(Dataset):
    source_url: str
    documentation: tuple[str, ...]
    grain: str
    available: bool


@dataclass(frozen=True)
class CaptureInfo:
    id: str
    retrieved_at: str
    artifacts: int


@dataclass(frozen=True)
class SeriesFilter:
    dataset: str
    code: str | None = None
    label_contains: str | None = None
    area: Geography | None = None
    measure: str | None = None
    unit: str | None = None
    frequency: str | None = None
    population: str | None = None
    native_edition: str | None = None
    base_year: str | None = None


@dataclass(frozen=True)
class CataloguePage:
    series: tuple[EconomicSeries, ...]
    next_offset: int | None


@dataclass(frozen=True)
class Intersection:
    exact_geography: bool
    periods: tuple[str, ...]


DES = 'Department of Economics and Statistics, Government of Kerala'
NEW_DATASETS = {
    'kerala_market': Dataset('kerala_market', DES, 'monthly market intelligence average price',
                             ('Unknown transaction stage, market class, sample weights and activity fields',)),
    'kerala_agriculture': Dataset('kerala_agriculture', DES, 'crop statistics and farm wholesale prices',
                                  ('2024–25 publication Tables C, 3 (selected panels) and 15', 'Missing table cells remain missing')),
}
DETAILS = {
    'cpi': ('https://www.mospi.gov.in/consumer-price-index',
            ('https://esankhyiki.mospi.gov.in/',), 'monthly by category, geography, population, native edition and measure'),
    'wpi': ('https://api.mospi.gov.in/api/wpi/getWpiRecords',
            ('https://eaindustry.nic.in/', 'https://api.mospi.gov.in/api/wpi/getWpiData?base_year=2022-23'),
            'national monthly index by native category and base'),
    'ppac': ('https://ppac.gov.in/prices/retail-selling-price-rsp-of-petrol-diesel-and-domestic-lpg',
             ('https://ppac.gov.in/',), 'city daily fuel price, with supported complete-calendar means'),
    'kerala_des': ('https://ecostat.kerala.gov.in/dataset/86',
                   ('https://ecostat.kerala.gov.in/dataset-download/86',), 'published statewide monthly item average'),
    'kerala_market': ('https://ecostat.kerala.gov.in/dataset/85',
                      ('https://ecostat.kerala.gov.in/dataset-download/85',), 'monthly item by district and centre'),
    'kerala_agriculture': ('https://ecostat.kerala.gov.in/publication-detail/agricultural-statistics-2024-25',
                           (), 'crop-year state and district area, output and yield; monthly state farm price'),
}


class EconomicCatalogue:
    def __init__(self, path=STORE):
        self.path = Path(path)
        self.frozen = FrozenDatasets()

    def datasets(self) -> tuple[DatasetInfo, ...]:
        ready = {'cpi': CPI_STORE.is_file(), 'ppac': (ROOT / 'data/raw/publications/retail_sample.pdf').is_file()}
        if self.path.is_file():
            with reader(self.path) as db:
                ready.update((row[0], True) for row in db.execute('SELECT DISTINCT dataset FROM capture'))
        specs = CATALOGUE | NEW_DATASETS
        return tuple(DatasetInfo(**asdict(item), source_url=DETAILS[key][0], documentation=DETAILS[key][1],
                                 grain=DETAILS[key][2], available=ready.get(key, False))
                     for key, item in sorted(specs.items()))

    @cached_property
    def cpi_capture(self):
        return 'cpi-snapshot:' + digest(CPI_STORE)

    def captures(self, dataset: str) -> tuple[CaptureInfo, ...]:
        if dataset not in DETAILS:
            raise QueryError(f'Unknown dataset {dataset!r}.')
        if dataset == 'cpi':
            if not CPI_STORE.is_file():
                return ()
            with reader(CPI_STORE) as db:
                row = db.execute('SELECT max(retrieved_at), count(*) FROM source_page').fetchone()
            return (CaptureInfo(self.cpi_capture, *row),)
        if dataset == 'ppac':
            if not next(d.available for d in self.datasets() if d.id == dataset):
                return ()
            _, source, _ = self.frozen.ppac
            return (CaptureInfo('ppac:' + source.digest, source.retrieved_at, 1),)
        if not self.path.is_file():
            return ()
        with reader(self.path) as db:
            return tuple(CaptureInfo(*row) for row in db.execute("""
                SELECT c.id,c.retrieved_at,count(a.id) FROM capture c JOIN artifact a ON a.capture_id=c.id
                WHERE c.dataset=? GROUP BY c.id ORDER BY c.retrieved_at,c.id
            """, (dataset,)))

    def capture_artifacts(self, dataset: str, capture: str | None = None) -> tuple[dict, ...]:
        """Browse the raw page and metadata entries for a stored complementary capture."""
        capture = self._capture(dataset, capture)
        if dataset in {'cpi', 'ppac'}:
            raise QueryError('Use observation provenance on the existing CPI or PPAC authority.')
        with reader(self.path) as db:
            return tuple(dict(row) for row in db.execute("""
                SELECT id,url,digest,retrieved_at,version,bytes FROM artifact
                WHERE capture_id=? ORDER BY url,id
            """, (capture,)))

    def _capture(self, dataset, capture):
        listed = self.captures(dataset)
        if capture is None and len(listed) == 1:
            return listed[0].id
        if capture is None and len(listed) > 1:
            raise QueryError('Select an explicit capture when multiple captures exist.')
        if capture is None or capture not in {item.id for item in listed}:
            raise CoverageError('The requested capture is unavailable for this dataset.')
        return capture

    def series(self, scope: SeriesFilter, *, limit=50, offset=0, capture=None) -> CataloguePage:
        """Page through actual native series. All filters except text search match exactly."""
        if not isinstance(scope, SeriesFilter) or scope.dataset not in DETAILS:
            raise QueryError('A known dataset and typed series filter are required.')
        if type(limit) is not int or not 1 <= limit <= 200 or type(offset) is not int or offset < 0:
            raise QueryError('Use a catalogue limit from 1 to 200 and a nonnegative offset.')
        if capture is not None:
            self._capture(scope.dataset, capture)
        if scope.dataset == 'cpi':
            rows = self._cpi_series(scope, limit + 1, offset)
        elif scope.dataset == 'ppac':
            rows = self._ppac_series(scope)[offset:offset + limit + 1]
        else:
            rows = self._stored_series(scope, limit + 1, offset, capture)
        return CataloguePage(tuple(rows[:limit]), offset + limit if len(rows) > limit else None)

    def resolve(self, scope: SeriesFilter, *, capture=None) -> EconomicSeries:
        """Bind an exact series selector, withholding ambiguous or missing scopes."""
        page = self.series(scope, limit=2, capture=capture)
        if not page.series:
            raise CoverageError('No series matches the supplied native scope.')
        if len(page.series) != 1:
            raise QueryError('The scope matches multiple native series. Supply more dimensions.')
        return page.series[0]

    def summarize(self, scope: SeriesFilter, *, limit=20, offset=0, capture=None) -> dict:
        """Return compact discovery metadata. Observation values are omitted."""
        page = self.series(scope, limit=limit, offset=offset, capture=capture)
        return {
            'series': tuple(dict(id=s.id, code=s.code, label=s.label, area=s.area.key,
                                 frequency=s.frequency, measure=s.measure, unit=s.unit,
                                 population=s.population, base=s.base_year, native_edition=s.native_edition,
                                 unknown=tuple(k for k, v in vars(s).items() if v == U))
                            for s in page.series),
            'next_offset': page.next_offset,
        }

    def _stored_series(self, scope, limit, offset, capture):
        if not self.path.is_file():
            return []
        sql = ['dataset=?']
        params = [scope.dataset]
        filters = (
            ('code=?', scope.code), ('instr(lower(label),lower(?))>0', scope.label_contains),
            ('area=?', json.dumps(scope.area.key) if scope.area is not None else None),
            ('measure=?', scope.measure), ('frequency=?', scope.frequency), ('unit=?', scope.unit),
            ("json_extract(definition,'$.population')=?", scope.population),
            ("json_extract(definition,'$.native_edition')=?", scope.native_edition),
            ("json_extract(definition,'$.base_year')=?", scope.base_year),
        )
        for clause, value in filters:
            if value is not None:
                sql.append(clause)
                params.append(value)
        if capture:
            sql.append('EXISTS (SELECT 1 FROM observation WHERE capture_id=? AND series_id=series.id)')
            params.append(capture)
        with reader(self.path) as db:
            return [decode_series(row[0]) for row in db.execute(
                'SELECT definition FROM series WHERE ' + ' AND '.join(sql) +
                ' ORDER BY code,area,id LIMIT ? OFFSET ?', (*params, limit, offset))]

    @staticmethod
    def _cpi_series(scope, limit, offset, *, search=None):
        if not CPI_STORE.is_file():
            return []
        sql = ['g.source_label IS NOT NULL', 's.source_label IS NOT NULL', 'o.base_year=2024']
        params = []
        if scope.area is not None:
            if scope.area == INDIA:
                sql.append("o.geography_id=(SELECT geo_id FROM geography WHERE source_label='All India')")
            elif (scope.area.level == 'state_or_ut' and len(scope.area.path) == 2
                  and scope.area.path[0] == 'India' and scope.area.path[1] != 'All India'):
                sql.append('o.geography_id=(SELECT geo_id FROM geography WHERE source_label=?)')
                params.append(scope.area.path[1])
            else:
                return []
        filters = (
            ('o.category_code=?', scope.code), ('instr(lower(c.label),lower(?))>0', scope.label_contains),
            ('s.source_label=?', scope.population), ('o.series=?', scope.native_edition),
            ('o.base_year=?', scope.base_year), ('m.measure=?', scope.measure), ('m.unit=?', scope.unit),
        )
        if scope.frequency not in (None, 'monthly'):
            return []
        for clause, value in filters:
            if value is not None:
                sql.append(clause)
                params.append(value)
        with reader(CPI_STORE) as db:
            if search is not None:
                codes = [code for code, label in db.execute('SELECT code,label FROM category')
                         if search in label.casefold() or search == code]
                if not codes:
                    return []
                sql.append('o.category_code IN (' + ','.join('?' for _ in codes) + ')')
                params.extend(codes)
            found = db.execute("""
                WITH measures(measure,unit) AS (VALUES ('index','index_point'),('yoy','percent_yoy'))
                SELECT c.code,c.label,c.level,g.source_label,s.source_label,o.base_year,o.series,m.measure,m.unit
                FROM observation o JOIN category c ON c.code=o.category_code
                JOIN geography g ON g.geo_id=o.geography_id JOIN sector s ON s.sector_id=o.sector_id
                CROSS JOIN measures m
                WHERE ((m.measure='index' AND o.index_centi IS NOT NULL)
                    OR (m.measure='yoy' AND o.yoy_centi IS NOT NULL)) AND """ + ' AND '.join(sql) + """
                GROUP BY c.code,o.geography_id,o.sector_id,o.base_year,o.series,m.measure
                ORDER BY c.code,g.source_label,s.source_label,o.base_year,o.series,m.measure LIMIT ? OFFSET ?
            """, (*params, limit, offset)).fetchall()
            categories = {row[0]: (row[1], row[2]) for row in db.execute('SELECT code,label,parent_code FROM category')}
        result = []
        for code, label, level, geo, pop, base, edition, measure, unit in found:
            path = []
            ancestor = code
            while ancestor is not None:
                name, parent = categories[ancestor]
                path.append((ancestor, name))
                ancestor = parent
            area = INDIA if geo == 'All India' else Geography('state_or_ut', ('India', geo))
            result.append(series_for('cpi', code, label, area, 'monthly', measure, unit, unit,
                                     population=pop, base_year=str(base), native_edition=edition,
                                     category_path=tuple(reversed(path)), category_level=level,
                                     aggregation='publisher CPI statistic', measurement_method='consumer price index'))
        return result

    def _ppac_series(self, scope):
        if not next(d.available for d in self.datasets() if d.id == 'ppac'):
            return []
        result = []
        filters = {k: getattr(scope, k) for k in (
            'code', 'area', 'measure', 'unit', 'frequency', 'population', 'native_edition', 'base_year')
                   if getattr(scope, k) is not None}
        for code in ('diesel', 'petrol'):
            for city in sorted(CITIES):
                for frequency in ('daily', 'monthly'):
                    series = series_for(
                        'ppac', code, code.title(), Geography('city', ('India', city)), frequency,
                        'price', 'INR/litre', 'INR', denominator='litre', denominator_basis='published table',
                        aggregation='arithmetic mean of all calendar days' if frequency == 'monthly'
                        else 'published city reference price',
                        measurement_method='retail selling price', transaction_stage='retail',
                        derived=frequency == 'monthly', aggregation_weights=NA)
                    if (all(getattr(series, k) == v for k, v in filters.items())
                            and (scope.label_contains is None or scope.label_contains.casefold() in series.label.casefold())):
                        result.append(series)
        return result

    def _validate(self, series):
        if not isinstance(series, EconomicSeries):
            raise QueryError('Select a native EconomicSeries from the catalogue.')
        scope = SeriesFilter(series.dataset, code=series.code, area=series.area, measure=series.measure,
                             unit=series.unit, frequency=series.frequency, population=series.population,
                             native_edition=series.native_edition, base_year=series.base_year)
        if series not in self.series(scope, limit=200).series:
            raise QueryError('The supplied native series dimensions do not match the catalogue.')

    def retrieve(self, series: EconomicSeries, period: str, *, capture=None,
                 publication_edition=None) -> EconomicObservation:
        self._validate(series)
        period_start(period, series.frequency, series.calendar)
        capture = self._capture(series.dataset, capture)
        return self._retrieve(series, period, capture, publication_edition)

    def _retrieve(self, series, period, capture, publication_edition=None):
        if series.dataset == 'cpi':
            if publication_edition is not None and series.native_edition != 'Current':
                raise CoverageError('Archived publication editions require a Current CPI series.')
            request = Request('cpi', series.code, series.geography, period, series.unit, population=series.population)
            row = self.frozen.cpi(request, series, native_edition=series.native_edition,
                                  publication_edition=publication_edition)
            return EconomicObservation(**vars(row), capture_id=capture,
                                       transformations=('source replay', 'scaled integers to exact values'))
        if publication_edition is not None:
            raise CoverageError('The dataset does not expose a selectable publication edition.')
        if series.dataset == 'ppac':
            request = Request('ppac', series.code, series.geography, period, series.unit, series.frequency)
            row = self.frozen.fuel(request, series)
            return EconomicObservation(**vars(row), capture_id=capture, transformations=(row.method,))
        with reader(self.path) as db:
            row = db.execute("""
                SELECT o.*,a.path,a.url,a.digest,a.retrieved_at,a.version
                FROM observation o JOIN artifact a ON a.capture_id=o.capture_id AND a.id=o.artifact_id
                WHERE o.capture_id=? AND o.series_id=? AND o.period=?
            """, (capture, series.id, period)).fetchone()
        if row is None or row['value'] is None:
            raise CoverageError(f'{period} has no available observation for {series.code!r}.')
        source = Source(row['url'], row['path'], row['digest'], row['retrieved_at'])
        return EconomicObservation(series, period, Fraction(row['value']), source, (row['locator'],),
                                   series.aggregation, 1, 1, row['status'], U, U,
                                   capture_id=capture, source_version=row['version'],
                                   source_fields=tuple(map(tuple, json.loads(row['fields']))),
                                   transformations=('source field extraction', 'published decimal to exact fraction'))

    def _periods(self, series, capture, *, include_missing=False):
        if series.dataset == 'cpi':
            measure = {'index': 'index_centi', 'yoy': 'yoy_centi'}[series.measure]
            with reader(CPI_STORE) as db:
                return tuple(row[0] for row in db.execute(f"""
                    SELECT period FROM observation
                    WHERE series=? AND base_year=? AND category_code=?
                    AND geography_id=(SELECT geo_id FROM geography WHERE source_label=?)
                    AND sector_id=(SELECT sector_id FROM sector WHERE source_label=?)
                    AND (? OR {measure} IS NOT NULL) ORDER BY period
                """, (series.native_edition, series.base_year, series.code, series.geography,
                      series.population, include_missing)))
        if series.dataset == 'ppac':
            rows, _, _ = self.frozen.ppac
            days = tuple(sorted(rows))
            if series.frequency == 'daily':
                return days
            return tuple(m for m in sorted({day[:7] for day in days}) if self._complete_month(m, rows))
        with reader(self.path) as db:
            return tuple(row[0] for row in db.execute("""
                SELECT period FROM observation WHERE capture_id=? AND series_id=? AND (? OR value IS NOT NULL)
                ORDER BY period
            """, (capture, series.id, include_missing)))

    @staticmethod
    def _complete_month(month, rows):
        import calendar
        end = calendar.monthrange(*map(int, month.split('-')))[1]
        return all(f'{month}-{d:02}' in rows for d in range(1, end + 1))

    def coverage(self, series: EconomicSeries, *, start=None, end=None, capture=None) -> Coverage:
        self._validate(series)
        capture = self._capture(series.dataset, capture)
        return self._coverage(series, start, end, capture)

    def _coverage(self, series, start, end, capture):
        available = self._periods(series, capture)
        bounds = self._periods(series, capture, include_missing=True)
        if (start is None or end is None) and not bounds:
            raise CoverageError('No observed bounds; supply an expected date interval.')
        start = bounds[0] if start is None else start
        end = bounds[-1] if end is None else end
        expected = calendar_periods(start, end, series.frequency, series.calendar)
        present = set(available)
        missing = tuple(p for p in expected if p not in present)
        raw_slots = set(bounds)
        return Coverage(start, end, tuple(p for p in expected if p in present), missing,
                        tuple(p for p in missing if p in raw_slots))

    def history(self, series: EconomicSeries, *, start=None, end=None, capture=None,
                limit=120) -> tuple[EconomicObservation, ...]:
        if type(limit) is not int or not 1 <= limit <= 400:
            raise QueryError('Use a history limit between 1 and 400 observations.')
        self._validate(series)
        capture = self._capture(series.dataset, capture)
        coverage = self._coverage(series, start, end, capture)
        if len(coverage.observed) > limit:
            raise QueryError('History exceeds the requested limit; supply narrower date bounds.')
        return tuple(self._retrieve(series, p, capture) for p in coverage.observed)

    def intersection(self, left: EconomicSeries, right: EconomicSeries, *, left_capture=None,
                     right_capture=None) -> Intersection:
        self._validate(left)
        self._validate(right)
        lc, rc = self._capture(left.dataset, left_capture), self._capture(right.dataset, right_capture)
        periods = ()
        if (left.frequency, left.calendar) == (right.frequency, right.calendar):
            periods = tuple(sorted(set(self._periods(left, lc)) & set(self._periods(right, rc))))
        return Intersection(left.area == right.area, periods)

    def validate_artifact(self, observation: EconomicObservation) -> bool:
        """Recheck captured bytes. CPI and PPAC point retrieval already verifies source bindings."""
        if not isinstance(observation, EconomicObservation):
            raise QueryError('An economic observation is required.')
        path = ROOT / observation.source.path
        if observation.series.dataset == 'cpi':
            from src.axiom.data import checked_bytes
            checked_bytes(dict(path=observation.source.path, sha256=observation.source.digest))
            return True
        return sha256(path.read_bytes()).hexdigest() == observation.source.digest


class CachedMonthlyHistory:
    """Share each pinned monthly series read during one bounded survey batch."""

    def __init__(self, catalogue):
        self.catalogue = catalogue
        self._histories = {}
        self.loads = 0

    def __getattr__(self, name):
        return getattr(self.catalogue, name)

    def history(self, series, *, start=None, end=None, capture=None, limit=120):
        if series.frequency != "monthly":
            return self.catalogue.history(
                series, start=start, end=end, capture=capture, limit=limit,
            )
        key = (series.dataset, series.id, capture)
        if key not in self._histories:
            self._histories[key] = self.catalogue.history(
                series, capture=capture, limit=400,
            )
            self.loads += 1
        rows = tuple(row for row in self._histories[key]
                     if (start is None or row.period >= start)
                     and (end is None or row.period <= end))
        if len(rows) > limit:
            raise QueryError("History exceeds the requested limit; supply narrower date bounds.")
        return rows
