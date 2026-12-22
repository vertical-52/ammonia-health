"""Public package serialization and inclusive fortnight windows."""
import datetime

import csv, json, hashlib


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf8')


def window(d):
    return dict(period_start=d, period_end=str(datetime.date.fromisoformat(d) + datetime.timedelta(days=13)))


def write_csv(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def category(stem):
    if stem.startswith('episode'):
        return 5
    if stem.startswith(('chain', 'source_exposure')):
        return 6
    if stem.startswith(('satellite', 'iasi')):
        return 4
    if stem.startswith(('health', 'map_health')):
        return 3
    if stem.startswith('source') or 'macro' in stem:
        return 0
    if any((w in stem for w in ['rh_pct', 'temperature', 'chem', 'weather', 'ventilation', 'anomaly'])):
        return 2
    return 1


def check_inventory(folder, manifest, field, exclude=()):
    """Verify both directions, including duplicate entries and size checks."""
    folder = folder.resolve()
    with (folder / manifest).open(encoding='utf-8-sig', newline='') as stream:
        records = list(csv.DictReader(stream))
    actual = set()
    for path in folder.rglob('*'):
        parts = path.relative_to(folder).parts
        if parts[0] in exclude or any(p.startswith('._') or p == '.DS_Store' for p in parts):
            continue
        if path.is_symlink():
            raise ValueError(f'Unexpected symlink in release: {path.name}')
        if path.is_file() and path != folder / manifest:
            actual.add(path.relative_to(folder).as_posix())
    declared = {row[field] for row in records}
    if not declared or len(records) != len(declared) or declared != actual:
        raise ValueError(f'{manifest}: duplicate, missing or unlisted files {sorted(declared ^ actual)[:8]}')
    for row in records:
        path = folder / row[field]
        if path.stat().st_size != int(row['bytes']) or sha(path) != row['sha256']:
            raise ValueError(f'Integrity failure in {row[field]}')
    return records


def verify_bundle(folder, archive, publication=False):
    """Match ZIP members against verified disk files without extracting them."""
    import zipfile
    if publication:
        name, field, excluded = 'manifest.csv', 'file', ('releases',)
    else:
        name, field, excluded = 'file_manifest.csv', 'path', (archive.name,)
    records = check_inventory(folder, name, field, excluded)
    expected = {row[field]: row['sha256'] for row in records}
    expected[name] = sha(folder / name)
    prefix = '06_publication/' if publication else ''
    with zipfile.ZipFile(archive) as bundle:
        names = bundle.namelist()
        if len(names) != len(expected) or set(names) != {prefix + k for k in expected}:
            raise ValueError(f'Unexpected or duplicate ZIP members in {archive.name}')
        for key, checksum in expected.items():
            if hashlib.sha256(bundle.read(prefix + key)).hexdigest() != checksum:
                raise ValueError(f'Archive differs from release at {key}')
    return len(expected)


def verify_release(root):
    """Check all manifest hashes and static local targets in the portable release."""
    from urllib.parse import unquote, urlsplit
    from bs4 import BeautifulSoup

    pages = list((root / 'dashboard/interactive').glob('[0-9]*.html'))
    if len(pages) != 5:
        raise ValueError(f'Expected five dashboards, found {len(pages)}')
    links = 0
    records = check_inventory(root, 'manifest.csv', 'file', ('releases',))
    recorded = {row['file'] for row in records}
    for path in [*pages, root / 'dashboard/index.html', root / 'Build_Interactive_Maps.ipynb']:
        if path.relative_to(root).as_posix() not in recorded:
            raise ValueError(f'Missing manifest entry for {path.name}')
    for row in records:
        path = (root / row['file']).resolve()
        path.relative_to(root.resolve())
        if path.suffix != '.html':
            continue
        page = BeautifulSoup(path.read_text(encoding='utf-8'), 'html.parser')
        for attr in ('src', 'href'):
            for element in page.select(f'[{attr}]'):
                url = urlsplit(element[attr])
                if url.scheme or url.netloc or not url.path:
                    continue
                target = (path.parent / unquote(url.path)).resolve()
                target.relative_to(root.resolve())
                if not target.is_file():
                    raise FileNotFoundError(f'{path.name} links to {url.path}')
                links += 1
    return {'pages': len(pages), 'manifest_entries': len(records), 'local_links': links}


def canonical_dashboard(path):
    """Ignore Plotly DOM IDs and JSON object ordering, retaining arrays and markup."""
    import re
    text = path.read_text(encoding='utf-8')
    if path.name.startswith('02_'):
        match = re.search(r'<div id="([^"]+)" class="plotly-graph-div"', text)
        if match:
            text = text.replace(match.group(1), 'PLOT_DIV')
    if path.name.startswith('05_'):
        marker = '<script id="data" type="application/json">'
        start = text.index(marker) + len(marker)
        payload, end = json.JSONDecoder().raw_decode(text, start)
        text = text[:start] + json.dumps(payload, sort_keys=True) + text[end:]
    return text
