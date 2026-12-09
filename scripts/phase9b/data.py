"""Offline Phase 9B ingestion and bounded catalogue queries."""
import argparse
from dataclasses import asdict, is_dataclass
from fractions import Fraction
import json
from pathlib import Path
from time import monotonic

from src.axiom.economic_catalogue import EconomicCatalogue, SeriesFilter, Geography
from src.axiom.economic_store import STORE, ingest


def encode(value):
    if isinstance(value, Fraction):
        return {'numerator': value.numerator, 'denominator': value.denominator}
    if is_dataclass(value):
        return asdict(value)
    raise TypeError(type(value).__name__)


def scope_args(parser):
    parser.add_argument('dataset')
    parser.add_argument('--code')
    parser.add_argument('--search')
    parser.add_argument('--area', nargs='+', metavar=('LEVEL', 'NAME'))
    parser.add_argument('--unit')
    parser.add_argument('--frequency')
    parser.add_argument('--measure')
    parser.add_argument('--population')
    parser.add_argument('--base')
    parser.add_argument('--native-edition')
    parser.add_argument('--capture')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=STORE)
    command = parser.add_subparsers(dest='command', required=True)
    load = command.add_parser('ingest')
    load.add_argument('manifest', type=Path)
    load.add_argument('--root', type=Path)
    command.add_parser('datasets')
    command.add_parser('captures').add_argument('dataset')
    browse = command.add_parser('series')
    scope_args(browse)
    browse.add_argument('--limit', type=int, default=20)
    browse.add_argument('--offset', type=int, default=0)
    point = command.add_parser('observe')
    scope_args(point)
    point.add_argument('--period', required=True)
    point.add_argument('--publication-edition')
    for name in ('coverage', 'history'):
        sub = command.add_parser(name)
        scope_args(sub)
        sub.add_argument('--start')
        sub.add_argument('--end')
        if name == 'history':
            sub.add_argument('--limit', type=int, default=120)
    args = parser.parse_args()
    data = EconomicCatalogue(args.db)
    try:
        if args.command == 'ingest':
            start = monotonic()
            result = {'datasets': ingest(args.db, args.manifest, root=args.root),
                      'seconds': round(monotonic() - start, 3)}
        elif args.command == 'datasets':
            result = data.datasets()
        elif args.command == 'captures':
            result = data.captures(args.dataset)
        else:
            area = Geography(args.area[0], tuple(args.area[1:])) if args.area else None
            scope = SeriesFilter(args.dataset, code=args.code, area=area, label_contains=args.search,
                                 unit=args.unit, frequency=args.frequency, measure=args.measure,
                                 population=args.population, base_year=args.base, native_edition=args.native_edition)
            if args.command == 'series':
                result = data.summarize(scope, limit=args.limit, offset=args.offset, capture=args.capture)
            else:
                series = data.resolve(scope, capture=args.capture)
                if args.command == 'observe':
                    result = data.retrieve(series, args.period, capture=args.capture,
                                           publication_edition=args.publication_edition)
                else:
                    options = dict(start=args.start, end=args.end, capture=args.capture)
                    result = (data.history(series, limit=args.limit, **options) if args.command == 'history'
                              else data.coverage(series, **options))
    except (OSError, ValueError) as error:
        parser.exit(1, f'{error}\n')
    print(json.dumps(result, default=encode, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
