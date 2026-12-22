"""Run each notebook in a fresh interpreter, without editing notebook JSON."""
import argparse
from datetime import datetime
import hashlib
import importlib.metadata
import json
import logging
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from ammonia_health.paths import STAGES, prepare, project_root, workspace

GEO = 'data/processed/geography/ats_municipalities.gpkg'
ENV = 'data/processed/environmental_integration/municipality_day.parquet'
HEALTH = 'outputs/03_health_analysis/tables/health_model_results.csv'
SAT = 'outputs/04_satellite_validation/integration_for_04/layer_contract.json'
ATLAS = 'outputs/05_final_synthesis/interactive/01_evidence_atlas.html'
ESSENTIAL = 'data/processed/essential_data/ats_health_indicators.parquet'
REQUIRED = [
    [],
    [GEO, 'metadata/study_area_config.json', 'data/raw/inemar/1_comb-ms-comune.xlsx',
     'data/raw/inemar/2_comb-att-provincia.xlsx'],
    [GEO, ESSENTIAL, 'metadata/01_essential_data/cams_local_netcdf_inventory.csv'],
    [ENV, ESSENTIAL, 'data/reviewed/ats/ats_manual_verification.csv'],
    [GEO, ENV, ESSENTIAL],
    [ENV, HEALTH, SAT],
    [ATLAS],
]
EXPECTED = [GEO, ESSENTIAL, ENV, HEALTH, SAT, ATLAS, 'outputs/06_publication/manifest.csv']


def check(run, files):
    missing = [key for key in files if not (run / key).is_file() or not (run / key).stat().st_size]
    if missing:
        raise FileNotFoundError(', '.join(missing))


def offline(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo'):
        raise PermissionError('Network disabled for local replay')


def execute(stage):
    run = project_root()
    if os.environ.get('AMMONIA_ACQUIRE') != '1':
        sys.addaudithook(offline)
    check(run, REQUIRED[stage])
    path, = (ROOT / 'notebooks').glob(f'{stage:02}_*.ipynb')
    namespace = {'__name__': '__main__'}
    for idx, cell in enumerate(json.loads(path.read_bytes())['cells']):
        if cell['cell_type'] == 'code':
            code = ''.join(cell['source'])
            logging.info('Cell %d %s', idx, code.splitlines()[0][:80] if code else '')
            exec(compile(code, f'{path.name} cell {idx}', 'exec'), namespace)
    check(run, [EXPECTED[stage]])
    if stage == 6:
        from ammonia_health.publication import verify_release
        logging.info('Publication checks %s', verify_release(namespace['target']))


def record_invocation(run, args):
    """Record the code and software in use, without environment variables or keys."""
    files = [Path(__file__), ROOT / "environment.yml", ROOT / "pyproject.toml"]
    files.extend((ROOT / "notebooks").glob("[0-9]*.ipynb"))
    files.extend(p for p in (ROOT / "src/ammonia_health").rglob("*")
                 if p.is_file() and not p.name.startswith(".") and p.suffix != ".pyc")
    versions = {}
    packages = ("numpy pandas scipy scikit-learn statsmodels geopandas shapely pyproj "
                "rasterio xarray netCDF4 h5netcdf pyarrow matplotlib plotly PyMuPDF "
                "ipython openpyxl folium pyogrio cdsapi")
    for name in packages.split():
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    record = dict(time=datetime.now().astimezone().isoformat(), python=sys.version,
                  stages=sorted(set(args.stages)), acquisition=args.acquire,
                  versions=versions, mode=(run / ".prepared").read_text(),
                  sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in files})
    with (run / "invocations.jsonl").open("a", encoding="utf-8") as file:
        print(json.dumps(record, sort_keys=True), file=file)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', default=datetime.now().strftime('%Y%m%dT%H%M%S'))
    parser.add_argument('--stages', nargs='+', type=int, choices=range(7), default=list(range(7)))
    parser.add_argument('--acquire', action='store_true', help='Allow downloads into this run')
    parser.add_argument('--seed', action='store_true', help='Copy reference inputs for downstream checks')
    parser.add_argument('--worker', type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not __debug__:
        parser.error('Disable Python optimization to keep scientific assertions active')
    if args.worker is not None:
        execute(args.worker)
        return
    try:
        run = workspace(ROOT, args.run_id)
    except ValueError as exc:
        parser.error(str(exc))
    first = min(args.stages)
    if args.seed and first == 0:
        parser.error('Use --seed only for an isolated downstream run')
    if run.exists() and any(p.is_symlink() for p in (run / 'data', run / 'metadata', run / 'outputs')):
        parser.error('A run must use independent local directories')
    if not run.exists():
        if first and not args.seed:
            parser.error('Downstream stages need a prepared --run-id or --seed')
        prepare(ROOT, args.run_id, seed_before=first if args.seed else None)
    elif args.seed or not (run / '.prepared').is_file():
        parser.error('Choose a new run ID or resume an existing prepared run without --seed')
    env = dict(os.environ, AMMONIA_RUN=args.run_id, AMMONIA_REPO=str(ROOT),
               AMMONIA_ACQUIRE=str(int(args.acquire)), MPLBACKEND='Agg',
               MPLCONFIGDIR=str(run / '.mpl'), OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
               VECLIB_MAXIMUM_THREADS='1', MKL_NUM_THREADS='1', PYTHONHASHSEED='0')
    logging.info('Run %s (%s)', run, (run / '.prepared').read_text())
    record_invocation(run, args)
    for stage in sorted(set(args.stages)):
        log = run / (STAGES[stage] + '.log')
        logging.info('Starting %s. Log %s', STAGES[stage], log)
        with log.open('a') as stream:
            result = subprocess.run([sys.executable, '-u', str(Path(__file__).resolve()),
                                     '--worker', str(stage)], env=env, cwd=ROOT,
                                    stdout=stream, stderr=subprocess.STDOUT)
        if result.returncode:
            logging.error('Stage %02d failed. See %s', stage, log)
            sys.exit(1)
        logging.info('Completed %s', STAGES[stage])


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    main()
