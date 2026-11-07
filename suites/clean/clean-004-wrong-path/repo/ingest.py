"""Ingest sample rows and print a row-count summary."""

import csv
from pathlib import Path


def load_rows():
    # BUG: the dataset lives in data/, not dat/ -> FileNotFoundError
    path = Path('dat') / 'samples.csv'
    with path.open(encoding='utf-8') as f:
        return list(csv.DictReader(f))


def main():
    rows = load_rows()
    print(f'INGEST OK {len(rows)} rows')


if __name__ == '__main__':
    main()
