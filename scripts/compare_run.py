"""Compare tabular products with the checkout, without changing either dataset."""
import argparse
import csv
import hashlib
from pathlib import Path
import sys
import re

import numpy as np

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from ammonia_health.paths import STAGES, workspace
from ammonia_health.publication import verify_release, canonical_dashboard


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024**2), b''):
            h.update(chunk)
    return h.hexdigest()


def same_column(name, left, right):
    """Treat strings, identifiers, counts, flags and missing-value masks as exact."""
    if left.equals(right):
        return True
    if left.dtype != right.dtype or not left.isna().equals(right.isna()):
        return False
    if re.search(r'(^|_)(id|idsensore|idstazione|code|identifier|count|n|year|month|day|rank|flag|status|date|index|threshold|key|period|cases|page)(_|$)', name, re.I):
        return False
    if pd.api.types.is_float_dtype(left):
        a, b = left.dropna(), right.dropna()
    elif pd.api.types.is_object_dtype(left):
        # CSV parsing keeps leading zeros, empty fields and literal "NA" distinct.
        mask = left.ne(right) & left.notna()
        a, b = left[mask], right[mask]
        token = r'[-+]?(?:0|[1-9]\d*)\.\d+(?:[Ee][-+]?\d+)?'
        if not all(isinstance(v, str) and re.fullmatch(token, v) for v in [*a, *b]):
            return False
        a, b = a.astype(float), b.astype(float)
    else:
        return False
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        return False
    # Interval bounds, significance rules and coverage decisions must not flip.
    for cut in (0., .05, .75, .8, .9, .95, .98, .999, 1.):
        if not a.lt(cut).equals(b.lt(cut)) or not a.gt(cut).equals(b.gt(cut)):
            return False
    return bool(np.allclose(a, b, atol=1e-10, rtol=1e-9))


def compare(ref, new):
    if not ref.is_file():
        return 'added', ''
    if not new.is_file():
        return 'missing', ''
    if digest(ref) == digest(new):
        return 'identical', ''
    if ref.parent.name == 'interactive' and ref.suffix == '.html':
        if canonical_dashboard(ref) == canonical_dashboard(new):
            return 'equivalent', 'DOM id or JSON key order'
    if ref.suffix not in ('.csv', '.parquet'):
        return 'different', ''
    if ref.suffix == '.csv':
        def read(path):
            with path.open(encoding='utf-8-sig', newline='') as stream:
                header = next(csv.reader(stream), [])
            if not header or len(header) != len(set(header)):
                raise ValueError(f'Empty or duplicate header in {path.name}')
            return pd.read_csv(path, dtype=str, na_filter=False, skip_blank_lines=False)
    else:
        read = pd.read_parquet
    a, b = read(ref), read(new)
    if a.shape != b.shape or not a.columns.equals(b.columns):
        return 'schema/size', f'{a.shape} vs {b.shape}'
    if not a.index.equals(b.index) or not a.columns.is_unique:
        return 'schema/size', 'index or non-unique columns'
    different = [key for key in a if not same_column(key, a[key], b[key])]
    return ('different', ' '.join(different)) if different else ('equivalent', '')


def inventory(root, folder):
    directory = root / folder
    if not directory.is_dir():
        raise FileNotFoundError(directory)
    keys = {p.relative_to(root) for p in directory.rglob('*')
            if p.is_file() and not p.name.startswith('.') and p.suffix in ('.csv', '.parquet', '.html')}
    if not keys:
        raise ValueError(f'No reference products found in {directory}')
    return keys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_id')
    parser.add_argument('--run-parent', type=Path, help='Checkout containing the independent run')
    args = parser.parse_args()
    run = workspace((args.run_parent or ROOT).resolve(), args.run_id)
    if (run / '.prepared').read_text() != 'raw':
        parser.error('A seeded run cannot establish reproducibility')
    folders = ['data/processed'] + ['outputs/' + s + '/tables' for s in STAGES[:6]]
    folders += ['outputs/' + STAGES[6] + '/data', 'outputs/' + STAGES[6] + '/dashboard/interactive']
    for root in (ROOT, run):
        print(verify_release(root / 'outputs' / STAGES[6]), file=sys.stderr)
    writer = csv.writer(sys.stdout)
    writer.writerow(['path', 'status', 'columns_or_shape'])
    failed = False
    for folder in folders:
        for key in sorted(inventory(ROOT, folder) | inventory(run, folder)):
            try:
                status, details = compare(ROOT / key, run / key)
            except (ValueError, OSError) as exc:
                status, details = 'invalid', str(exc)
            writer.writerow([key, status, details])
            failed |= status not in ('identical', 'equivalent')
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
