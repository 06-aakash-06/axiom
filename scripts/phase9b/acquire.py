"""Capture official economic sources independently of the offline pinned build."""
import argparse
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic
from urllib.request import urlopen
from urllib.parse import urlencode

from src.discovery.fixtures import ROOT

WPI_API = 'https://api.mospi.gov.in/api/wpi/'
DES_API = 'https://ecostat.kerala.gov.in/dataset-download/'


def capture(directory, name, url, dataset):
    with urlopen(url, timeout=45) as response:
        body = response.read(16_000_001)
    if not body or len(body) > 16_000_000:
        raise ValueError(f'Invalid response size for {name}')
    path = directory / name
    with path.open('xb') as output:
        output.write(body)
    return body, dict(dataset=dataset, path=name, url=url,
                      retrieved_at=datetime.now(UTC).isoformat(),
                      sha256=sha256(body).hexdigest(), bytes=len(body))


def acquire(directory, datasets, base, years):
    start = monotonic()
    directory.mkdir(parents=True, exist_ok=False)
    captures = []
    for dataset in datasets:
        if dataset != 'wpi':
            number = {'kerala_market': 85, 'kerala_des': 86}[dataset]
            _, entry = capture(directory, f'des-{number}.csv', f'{DES_API}{number}', dataset)
            captures.append(entry)
            continue
        _, entry = capture(directory, 'wpi-catalogue.json',
                           WPI_API + 'getWpiData?' + urlencode({'base_year': base}), 'wpi_catalogue')
        captures.append(entry)
        params = dict(base_year=base, year=years, month_code=','.join(map(str, range(1, 13))), limit=200)
        _, entry = capture(directory, 'wpi-1.json', WPI_API + 'getWpiRecords?' +
                           urlencode(params | {'page': 1}), dataset)
        captures.append(entry)
        # Each request is paginated by the publisher, and the offline importer
        # checks the reported total, exact page set and native key uniqueness.
        total = json.loads((directory / entry['path']).read_bytes())['meta_data']['totalPages']
        for page in range(2, total + 1):
            _, entry = capture(directory, f'wpi-{page}.json', WPI_API + 'getWpiRecords?' +
                               urlencode(params | {'page': page}), dataset)
            captures.append(entry)
    manifest = directory / 'manifest.json'
    manifest.write_text(json.dumps({
        'schema': 1, 'captures': captures
    }, indent=2) + '\n')
    print(f'{manifest} ({len(captures)} artifacts, {monotonic() - start:.3f} seconds)')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='New directory for a distinct capture')
    parser.add_argument('--dataset', action='append', required=True,
                        choices=['kerala_market', 'kerala_des', 'wpi'])
    parser.add_argument('--base', default='2022-23')
    parser.add_argument('--years', default='2025,2026')
    args = parser.parse_args()
    acquire(args.directory.resolve(), list(dict.fromkeys(args.dataset)), args.base, args.years)


if __name__ == '__main__':
    main()
