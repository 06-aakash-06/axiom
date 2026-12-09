"""Native economic identity and evidence contracts for catalogue consumers."""
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json

from src.axiom.data import QueryError
from src.axiom.datasets import NA, U, Observation, Series


def stable_id(*parts):
    return sha256(json.dumps(parts, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


@dataclass(frozen=True)
class Geography:
    level: str
    path: tuple[str, ...]

    @property
    def key(self):
        return self.level, *self.path


@dataclass(frozen=True)
class EconomicSeries(Series):
    """Extends the existing typed series with its source-native statistical grain."""

    area: Geography
    native_unit: str
    denominator: str = NA
    denominator_basis: str = NA
    category_path: tuple[tuple[str, str], ...] = ()
    category_level: str = U
    family: str = U
    variety_or_brand: str = U
    native_edition: str = NA
    calendar: str = 'calendar'
    aggregation: str = U
    measurement_method: str = U
    sample_definition: str = U
    market_class: str = NA
    transaction_stage: str = NA
    aggregation_weights: str = U
    transaction_quantities: str = NA
    arrivals: str = NA
    dispatches: str = NA
    daily_quotations: str = NA
    proposed_semantic_identity: str | None = None
    derived: bool = False

    @property
    def id(self):
        return stable_id(self.dataset, self.code, self.area.key, self.population, self.frequency,
                         self.measure, self.unit, self.native_unit, self.denominator, self.base_year,
                         self.native_edition, self.calendar, self.aggregation, self.derived)


@dataclass(frozen=True)
class EconomicObservation(Observation):
    series: EconomicSeries
    capture_id: str = U
    source_version: str = U
    source_fields: tuple[tuple[str, str], ...] = ()
    transformations: tuple[str, ...] = ()

    @property
    def id(self):
        return stable_id(self.series.id, self.period, self.capture_id, self.source.digest, self.locators)


@dataclass(frozen=True)
class Coverage:
    start: str
    end: str
    observed: tuple[str, ...]
    missing: tuple[str, ...]
    source_missing: tuple[str, ...] = ()

    @property
    def expected_count(self):
        return len(self.observed) + len(self.missing)


def period_start(period, frequency, calendar='calendar'):
    try:
        if frequency == 'monthly':
            if len(period) != 7:
                raise ValueError
            return date.fromisoformat(period + '-01')
        if frequency == 'daily':
            if len(period) != 10:
                raise ValueError
            day = date.fromisoformat(period)
            if day.isoformat() == period:
                return day
        if frequency == 'annual':
            year = int(period[:4])
            if calendar == 'crop_year':
                if period != f'{year:04}-{(year + 1) % 100:02}':
                    raise ValueError
                return date(year, 7, 1)
            if period == f'{year:04}':
                return date(year, 1, 1)
    except (ValueError, TypeError) as error:
        raise QueryError(f'Invalid {frequency} period {period!r}.') from error
    raise QueryError(f'Invalid {frequency} period {period!r}.')


def calendar_periods(start, end, frequency, calendar):
    first, last = (period_start(p, frequency, calendar) for p in (start, end))
    if first > last:
        raise QueryError('Period range is reversed.')
    if frequency == 'daily':
        return tuple(date.fromordinal(i).isoformat() for i in range(first.toordinal(), last.toordinal() + 1))
    if frequency == 'monthly':
        return tuple(f'{i // 12:04}-{i % 12 + 1:02}'
                     for i in range(first.year * 12 + first.month - 1, last.year * 12 + last.month))
    return tuple(f'{y:04}-{(y + 1) % 100:02}' if calendar == 'crop_year' else f'{y:04}'
                 for y in range(first.year, last.year + 1))
