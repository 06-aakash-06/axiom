"""Validated extraction of Kerala Agricultural Statistics 2024–25 tables C, 3 and 15."""
import re
import subprocess

from src.axiom.data import QueryError
from src.axiom.datasets import U
from src.axiom.economic_sources import KERALA, SourceRow, number, series_for
from src.axiom.economic_model import Geography, calendar_periods

YEAR = '2024-25'
MONTHS = calendar_periods('2024-07', '2025-06', 'monthly', 'calendar')
MONTH_HEADING = ('Jul-24 Aug-24 Sep-24 Oct-24 Nov-24 Dec-24 '
                 'Jan-25 Feb-25 Mar-25 Apr-25 May-25 Jun-25')
FARM_UNITS = {
    'Kg': 'kg', 'Quintal': 'quintal', 'Ton': 'tonne', '80 Nos': '80 count',
    '100 Nos': '100 count', '1 Bundle': 'bundle', '100 Madal': '100 madal',
}
VALUE = r'(?:\d+\.\d{2}|-)'
FARM_VALUES = re.compile(rf'(?<!\S)({VALUE}(?:\s+{VALUE}){{11}})\s*$')


def report_rows(body):
    text = subprocess.run(['pdftotext', '-layout', '-enc', 'UTF-8', '-', '-'], input=body,
                          capture_output=True, check=True).stdout.decode()
    pages = tuple(enumerate(text.split('\f'), 1))
    annual = [(page, section) for page, section in pages
              if re.search(r'^\s*TABLE C\s*$', section, re.M)]
    monthly = [(page, section) for page, section in pages
               if re.search(r'^\s*TABLE 15\s*$', section, re.M)
               and 'Farm Average Wholesale Prices' in section]
    if len(annual) != 1 or len(monthly) != 4:
        raise QueryError('Unexpected Table C or Table 15 page layout.')
    yield from crop_rows(*annual[0])
    for heading, crops, width in (
            ('Grand total', ('Autumn', 'Winter', 'Summer', 'Total'), 12),
            ('Oil Seeds', ('Groundnut', 'Sesamum', 'Coconut', 'Sun flower', 'Mustard'), 17)):
        chosen = [page for page, section in pages if 'TABLE-3' in section and heading in section]
        if len(chosen) != 1:
            raise QueryError(f'Expected one district table headed {heading!r}.')
        page = chosen[0]
        yield from district_rows(page, raw_pages(body, page, page)[0], heading, crops, width)
    first, last = monthly[0][0], monthly[-1][0]
    yield from farm_rows(enumerate(raw_pages(body, first, last), first))


def raw_pages(body, first, last):
    raw = subprocess.run(['pdftotext', '-raw', '-enc', 'UTF-8', '-f', str(first), '-l', str(last), '-', '-'],
                         input=body, capture_output=True, check=True).stdout.decode()
    return raw.split('\f')[:-1]


def district_rows(page, text, heading, crops, width):
    paddy = heading == 'Grand total'
    schema = ' '.join(map(str, range(30, 44) if paddy else range(1, 20)))
    lines = text.splitlines()
    tokens = ('Paddy', 'Grand total') if paddy else ('million\nnumbers)', '(numbers/')
    if (schema not in lines or '2024-25' not in text or ' '.join(crops) not in lines
            or any(token not in text for token in tokens)):
        raise QueryError(f'Unexpected Table 3 headings on PDF page {page}.')
    table = '\n'.join(lines[lines.index(schema) + 1:]).split('State Total', 1)[0]
    rows = re.findall(r'^(\d+) ([A-Za-z]+)\s+([\d.]+(?:[ \t]+[\d.]+)*)$', table, re.M)
    if [int(row[0]) for row in rows] != list(range(1, 15)) or table.split() != [
            value for index, district, cells in rows for value in (index, district, *cells.split())]:
        raise QueryError(f'District identities failed reconciliation on PDF page {page}.')
    for row, district, values in rows:
        cells = values.split()
        if len(cells) != width:
            raise QueryError(f'Incorrect number of cells on PDF page {page}, row {row}.')
        area = Geography('district', (*KERALA.path, district))
        for i, crop in enumerate(crops):
            name = f'Paddy ({crop})' if paddy else crop
            units = ('hectare', 'million nuts', 'nuts/hectare') if crop == 'Coconut' else (
                'hectare', 'tonne', 'kg/hectare')
            for j, (measure, unit) in enumerate(zip(('area', 'production', 'yield'), units, strict=True)):
                series = series_for(
                    'kerala_agriculture', f'3:{name}', name, area, 'annual', measure, unit, unit,
                    calendar='crop_year', aggregation='publisher district statistics',
                    measurement_method='Agricultural Statistics Table 3')
                fields = [('crop_year', YEAR), ('crop_heading', 'Paddy' if paddy else crop)]
                if paddy:
                    fields.append(('season', crop))
                yield SourceRow(series, YEAR, number(cells[3 * i + j]),
                                f'PDF page {page}, Table 3 row {row}, {name}, {measure}', tuple(fields))


def crop_rows(page, section):
    if any(token not in section for token in (
            'AGRICULTURAL YEAR 2024-25', 'Area (ha)', '(Tones)', '(Kg/ha)',
            '* Production of rice', '** Production in million nuts',
            '# Production in bales of 170 kg', '" Nuts/Ha')):
        raise QueryError('Crop-year header or Table C unit footnotes changed.')
    # Poppler can move an overlapping copy of a marked cell onto the next line.
    # Collapse the duplicate only when its numeric text is identical and its
    # marker is a strict suffix of the original cell marker.
    wrapped = re.compile(
        r'^([ \t]*\d+[ \t]+[^\n]+[ \t]+)([*#"]+)(\d+(?:\.\d+)?)[ \t]*\n'
        r'[ \t]+([*#"]+)\3([ \t]+[*#"]*\d+(?:\.\d+)?)[ \t]*$', re.M,
    )

    def reconcile(match):
        prefix, mark, value, duplicate_mark, final = match.groups()
        if mark == duplicate_mark or not mark.endswith(duplicate_mark):
            raise QueryError('Conflicting Table C values or unit markers.')
        return prefix + mark + value + final

    section = wrapped.sub(reconcile, section)
    cell = r'([*#"]*\d+(?:\.\d+)?)'
    pattern = re.compile(
        rf'^[ \t]*(\d+)[ \t]+(\S.*?)[ \t]{{2,}}{cell}[ \t]+{cell}[ \t]+{cell}[ \t]*$', re.M,
    )
    rows = pattern.findall(section)
    if [int(row[0]) for row in rows] != list(range(1, 19)):
        raise QueryError('Table C row numbering or layout changed.')
    measures = ('area', 'production', 'yield')
    default_units = ('hectare', 'tonne', 'kg/hectare')
    for row, name, *cells in rows:
        for measure, default, token in zip(measures, default_units, cells, strict=True):
            raw = token.lstrip('*#"')
            mark = token[:-len(raw)]
            unit = {'**': 'million nuts', '#': '170 kg bale', '"': 'nuts/hectare'}.get(mark, default)
            fields = [('crop_year', YEAR)]
            if mark == '*':
                fields.append(('footnote', 'Production of rice'))
            series = series_for(
                'kerala_agriculture', f'C:{name}', name, KERALA, 'annual', measure, unit, unit,
                calendar='crop_year', aggregation='publisher Kerala total' if measure != 'yield'
                else 'publisher Kerala productivity', measurement_method='Agricultural Statistics Table C')
            yield SourceRow(series, YEAR, number(raw), f'PDF page {page}, Table C row {row}, {measure}',
                            tuple(fields))


def farm_rows(pages):
    row_number = 0
    for page, section in pages:
        lines = section.splitlines()
        header = [i for i, line in enumerate(lines) if MONTH_HEADING in ' '.join(line.split())]
        if len(header) != 1 or 'Agriculture Year 2024 - 2025' not in section:
            raise QueryError('Unexpected Table 15 crop year or month heading.')
        parts = []
        current = None
        for line in lines[header[0] + 1:]:
            if not line.strip() or line.strip() == 'No.':
                continue
            value_match = FARM_VALUES.search(line)
            label = line[:value_match.start()].strip() if value_match else line.strip()
            row_match = re.fullmatch(r'(\d+)(?:\s+(.*))?', label)
            if row_match:
                if current or int(row_match[1]) != row_number + 1:
                    raise QueryError(f'Unexpected Table 15 row at PDF page {page}.')
                current, label = row_match.groups()
            if label:
                parts.append(label)
            if not value_match:
                continue
            if not current or not parts:
                raise QueryError(f'Table 15 value row has no identity on PDF page {page}.')
            name = ' '.join(parts)
            denom = name.rsplit(' - ', 1)[-1]
            if denom not in FARM_UNITS:
                raise QueryError(f'Unrecognized Table 15 denominator {denom!r}.')
            series = series_for(
                'kerala_agriculture', f'15:{name}', name, KERALA, 'monthly', 'price',
                f'INR/{FARM_UNITS[denom]}', 'INR', denominator=denom,
                denominator_basis='table label', population=U, transaction_stage='farm wholesale',
                aggregation='publisher farm average', measurement_method='Agricultural Statistics Table 15')
            for period, token in zip(MONTHS, value_match[1].split(), strict=True):
                value = None if token == '-' else number(token)
                yield SourceRow(series, period, value, f'PDF page {page}, Table 15 row {current}, {period}',
                                (('crop_year', YEAR),))
            row_number, current, parts = int(current), None, []
        if parts or current:
            raise QueryError(f'Unresolved Table 15 row on PDF page {page}.')
    if row_number != 63:
        raise QueryError('Table 15 did not reconcile to 63 native rows.')
