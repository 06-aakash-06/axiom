"""Source adapters for full Kerala DES exports and official national WPI."""
import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from io import StringIO
import json
import re
from urllib.parse import parse_qs, urlsplit

from src.axiom.data import QueryError
from src.axiom.datasets import MONTH_NUMBERS, NA, U
from src.axiom.economic_model import EconomicSeries, Geography, period_start

INDIA = Geography('national', ('India',))
KERALA = Geography('state_or_ut', ('India', 'Kerala'))

DENOMINATORS = {
    'kg': 'kg', 'ltr': 'litre', 'quintal': 'quintal', '100gm': '100 g',
    'dozen': 'dozen', '100 nos': '100 count', '1000 nos': '1000 count',
    '10 nos': '10 count', 'one box': 'box', '4.54 kg': '4.54 kg',
}
WPI_LEVELS = ('major_group', 'group', 'sub_group', 'sub_sub_group', 'item')


@dataclass(frozen=True)
class SourceRow:
    series: EconomicSeries
    period: str
    value: str | None
    locator: str
    fields: tuple[tuple[str, str], ...] = ()
    publication_status: str = U


def series_for(dataset, code, label, area, frequency, measure, unit, native_unit, **scope):
    return EconomicSeries(dataset, code, label, label, 'All India' if area == INDIA else area.path[-1],
                          area.level, scope.pop('population', NA), frequency, measure, unit,
                          scope.pop('base_year', NA), area, native_unit, **scope)


def number(raw):
    if not isinstance(raw, (str, int)) or isinstance(raw, bool):
        raise QueryError(f'Invalid numeric source representation {raw!r}.')
    try:
        value = Decimal(raw)
    except InvalidOperation as error:
        raise QueryError(f'Invalid numeric value {raw!r}.') from error
    if not value.is_finite() or value < 0:
        raise QueryError(f'Nonfinite or negative source value {raw!r}.')
    return str(value)


def des_rows(body, dataset):
    market = dataset == 'kerala_market'
    prefix = 'Avg Price' if market else 'Current Interval Average Price'
    date_column = 'Period Begin Date' if market else 'Month Begin Date'
    lag_columns = () if market else tuple(
        f'{p} Interval Average Price{s}' for p in ('Prev', 'Prev Yr') for s in ('', ' Unit'))
    columns = {date_column, 'Interval', 'Item', prefix, prefix + ' Unit', *lag_columns}
    if market:
        columns.update(('District', 'Centre'))
    reader = csv.DictReader(StringIO(body.decode('utf-8-sig'), newline=''), strict=True)
    if len(reader.fieldnames or ()) != len(columns) or set(reader.fieldnames or ()) != columns:
        raise QueryError('Unexpected DES CSV header.')
    for row in reader:
        line = reader.line_num
        if None in row or None in row.values():
            raise QueryError(f'Wrong number of columns at CSV line {line}.')
        label, currency = row['Item'], row[prefix + ' Unit']
        try:
            day = date.fromisoformat(row[date_column])
            if day.day != 1 or day.isoformat() != row[date_column] or row['Interval'] != 'MONTHLY':
                raise ValueError
            if not label.strip() or currency != 'Rs.':
                raise ValueError
            if market and not all(row[k].strip() for k in ('District', 'Centre')):
                raise ValueError
        except ValueError as error:
            raise QueryError(f'Invalid native scope at CSV line {line}.') from error
        area = (Geography('market_centre', (*KERALA.path, row['District'], row['Centre']))
                if market else KERALA)
        suffix = re.search(r'\(([^()]*)\)\s*$', label)
        raw_denom = suffix[1] if suffix else ''
        normalized = DENOMINATORS.get(raw_denom.strip().rstrip('.').casefold())
        basis = ('label_suffix_interpreted' if normalized else
                 'label_suffix_uninterpreted' if raw_denom.strip() else U)
        series = series_for(
            dataset, label, label, area, 'monthly', 'price',
            f'INR/{normalized}' if normalized else U, currency,
            population=U, denominator=raw_denom if raw_denom.strip() else U,
            denominator_basis=basis, aggregation='publisher monthly average',
            market_class=U if market else NA, transaction_stage=U if market else 'retail',
            transaction_quantities=U if market else NA, arrivals=U if market else NA,
            dispatches=U if market else NA, daily_quotations=U if market else NA)
        fields = [(k, row[k]) for k in lag_columns]
        if suffix:
            fields.append(('label_denominator_literal', raw_denom))
        try:
            value = number(row[prefix]) if row[prefix].strip() else None
        except QueryError as error:
            raise QueryError(f'CSV line {line}: {error}') from error
        yield SourceRow(series, day.isoformat()[:7], value, f'CSV line {line}', tuple(fields))


def wpi_catalogue(body):
    data = json.loads(body)['data']
    paths, codes = {}, {}
    for level in WPI_LEVELS:
        for row in data[level]:
            code = row[level + '_code']
            ancestor_codes = (row.get(parent + '_code') for parent in WPI_LEVELS[:WPI_LEVELS.index(level)])
            path = tuple(codes.get(parent, (parent, U)) for parent in ancestor_codes if parent)
            node = code, row['label']
            if code in codes:
                raise QueryError(f'Duplicate official WPI code {code}.')
            codes[code] = node
            path += (node,)
            key = tuple(label for _, label in path if label != U)
            paths.setdefault(key, []).append((level, path))
    return paths


def wpi_rows(body, url, catalogue):
    query = parse_qs(urlsplit(url).query)
    base, = query['base_year']
    requested_code = query.get('item_code', [None])[0]
    years = set(query['year'][0].split(','))
    months = set(query['month_code'][0].split(','))
    payload = json.loads(body, parse_float=str)
    rows = payload['data']
    metadata = payload['meta_data']
    if not payload.get('statusCode') or not rows or len(rows) > metadata['recordPerPage']:
        raise QueryError('WPI response is empty, oversized or unsuccessful.')
    for index, row in enumerate(rows, 1):
        labels = tuple(row[level] for level in WPI_LEVELS if row[level] is not None)
        matches = catalogue.get(labels, ())
        matches = [(level, path) for level, path in matches if not requested_code or path[-1][0] == requested_code]
        if len(matches) != 1 or row['base_year'] != base:
            raise QueryError(f'Unbound WPI category or base at response row {index}: {labels}.')
        level, path = matches[0]
        code, label = path[-1]
        month = MONTH_NUMBERS[row['month']]
        if str(row['year']) not in years or str(month) not in months:
            raise QueryError(f'WPI reference period escapes the request at response row {index}.')
        period = f"{row['year']:04}-{month:02}"
        period_start(period, 'monthly')
        if row['index_value'] not in (None, ''):
            value = number(row['index_value'])
        else:
            value = None
        series = series_for('wpi', code, label, INDIA, 'monthly', 'index', 'index_point', 'index_point',
                            base_year=base, category_path=path, category_level=level,
                            family=path[1][1] if len(path) > 1 else U,
                            aggregation='published national index', measurement_method='WPI index')
        yield SourceRow(series, period, value, f'JSON data row {index}')
