"""Source inspection, retrieval and parsing for INEMAR, ATS, CAMS, IASI and ERA5."""
import pymupdf
import io
import json
from datetime import datetime, timezone
from pathlib import Path
import hashlib, os, re, shutil, tempfile, unicodedata, zipfile
import numpy as np
import pandas as pd
import xarray as xr
from .config import (
    online, WEST, EAST, SOUTH, NORTH, IASI_MERGED_START, IASI_MERGED_END,
    CAMS_DATASET, CAMS_REANALYSIS_START_YEAR, CAMS_REANALYSIS_END_YEAR,
    CAMS_LAST_VALIDATED_YEAR, CAMS_MODEL, CAMS_LEVEL,
)

ADS_RC_PATH = Path(os.getenv('ADS_RC_PATH', '~/.adsapirc')).expanduser()


def clean_text(value):
    if pd.isna(value):
        return ''
    s = unicodedata.normalize('NFKD', str(value)).encode('ascii', 'ignore').decode().casefold()
    return re.sub('[^a-z0-9]+', ' ', s).strip()


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda : f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def valid_file(path, kind=None):
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return False
    with path.open('rb') as f:
        head = f.read(512)
    if b'<html' in head.lower() or b'<!doctype html' in head.lower():
        return False
    if kind == 'pdf':
        return head.startswith(b'%PDF-')
    if kind == 'zip':
        return zipfile.is_zipfile(path)
    if kind == 'nc':
        return head.startswith((b'CDF', b'\x89HDF'))
    return True


def is_data_file(path):
    p = Path(path)
    return p.is_file() and not p.name.startswith(('.', '~$')) and '__MACOSX' not in p.parts and not p.name.endswith(('.part','.download','.tmp'))


def read_csv_checked(path, required=None):
    payload = Path(path).read_bytes()
    if payload[:4] == b'\x00\x05\x16\x07':
        raise ValueError('AppleDouble metadata, not a CSV table.')
    attempts = []
    for encoding in ['utf-8-sig','utf-16','cp1252']:
        try:
            text = payload.decode(encoding)
            if '\x00' in text[:1000]:
                raise ValueError('Binary or unsupported CSV encoding.')
            frame = pd.read_csv(io.StringIO(text), sep=None, engine='python', dtype=str, on_bad_lines='error')
            frame.columns = frame.columns.str.strip()
            if required and not set(required).issubset(frame.columns):
                attempts.append(f'{encoding}: columns do not match')
                continue
            if len(frame.columns) < 2:
                raise ValueError('Could not determine CSV separator.')
            frame.attrs.update(source_encoding=encoding, source_file=str(path))
            return frame
        except (UnicodeError,ValueError,pd.errors.ParserError,pd.errors.EmptyDataError) as exc:attempts.append(f'{encoding}: {exc}')
    raise ValueError(f"{Path(path).name}: no recognised CSV schema/encoding ({'; '.join(attempts)[:350]}).")


def sector_code(value):
    match = re.match(
        r'^(\d{1,2})\s*-',
        str(value).strip()
    )
    return int(match.group(1)) if match else None


def municipality_name_key(value):
    return clean_text(value).replace(' ', '')


def cams_family(name,attrs):
    text = clean_text(name + ' ' + str(attrs.get('long_name', '')) + ' ' + str(attrs.get('standard_name', '')))
    compact = re.sub('[^a-z0-9]', '', text)
    if any((k in compact for k in ['ammonia', 'nh3'])):
        return 'NH3'
    if any((k in compact for k in ['ammonium', 'nh4'])):
        return 'NH4_PM2.5'
    if any((k in compact for k in ['nitrate', 'no3'])):
        return 'NO3_PM2.5'
    if any((k in compact for k in ['sulphate', 'sulfate', 'so4'])):
        return 'SO4_PM2.5'
    if 'secondaryinorganic' in compact or compact.startswith('sia'):
        return 'SIA_PM2.5'
    if any((k in compact for k in ['pm25', 'pm2p5', 'particulatematter25'])):
        return 'PM2.5'
    return None


def spatial_coords(ds):
    lat = next((x for x in ['latitude', 'lat'] if x in ds.coords and ds[x].ndim == 1), None)
    lon = next((x for x in ['longitude', 'lon'] if x in ds.coords and ds[x].ndim == 1), None)
    if not lat or not lon:
        raise ValueError('Expected one-dimensional latitude and longitude coordinates.')
    return (lat, lon)


def is_within(path,roots):
    return any((Path(path).resolve().is_relative_to(Path(r).resolve()) for r in roots))


def mass_unit(units):
    key = str(units).replace('µ', 'u').replace('μ', 'u').replace('³', '3').replace(' ', '').replace('**', '^').lower()
    for variants,factor in [(['ug/m3','ugm-3','ugm^-3'],1.),(['kg/m3','kgm-3','kgm^-3'],1e9),(['g/m3','gm-3','gm^-3'],1e6)]:
        if key in variants:
            return factor
    return None


def classify_frequency(times):
    if len(times) < 2:
        return ('unknown', np.nan)
    # Timedelta arithmetic avoids dependence on datetime64 storage units.
    hours = np.asarray((times[1:] - times[:-1]) / pd.Timedelta(hours=1), dtype=float)
    step = float(np.median(hours))
    if np.isclose(step, 1, atol=0.02):
        return ('hourly', step)
    if np.isclose(step, 24, atol=0.02):
        return ('daily', step)
    periods = times.to_period('M')
    if periods.is_unique and np.all(np.diff(periods.asi8) == 1):
        return ('monthly', step)
    return ('irregular_or_coarser', step)


def ats_number(s):
    if s in ('<3', 'ND'):
        return float('nan')
    return float(s.replace(',', '.'))


def ads_client():
    import yaml, cdsapi
    key = os.environ.get('ADS_API_KEY')
    candidates = [ADS_RC_PATH]
    if os.environ.get('CDSAPI_RC'):
        candidates.append(Path(os.environ['CDSAPI_RC']).expanduser())
    candidates += [Path.home() / '.adsapirc', Path.home() / '.cdsapirc']
    if not key:
        for path in dict.fromkeys(candidates):
            if not path.exists():
                continue
            config = yaml.safe_load(path.read_text()) or {}
            if 'ads.atmosphere.copernicus.eu' not in str(config.get('url', '')):
                continue
            key = config.get('key')
            if key:
                break
    if not key:
        return None
    print('ADS configuration found')
    return cdsapi.Client(url='https://ads.atmosphere.copernicus.eu/api', key=key, quiet=True, debug=False, timeout=120)


# ESA CCI merged IASI NH3 Level-3 monthly dataset configuration

IASI_BASE = 'https://dap.ceda.ac.uk/thredds/dodsC/neodc/esacci/precursors/data/IASI_NH3_L3/v4R/MERGED'


def iasi_url(year, month):
    filename = f'ESACCI-PREC-L3C-NH3-ANNI-IASI_MERGED-{year}{month:02d}-fv4.0.1R.nc'
    return f'{IASI_BASE}/{year}/{filename}'


# Select IASI variables and create regional subset

IASI_VARIABLES = [
    "nh3_total_column_ampm",
    "nh3_total_column_am",
    "nh3_total_column_pm",
    "number_of_observations_ampm",
    "number_of_observations_am",
    "number_of_observations_pm",
    "nh3_total_column_random_uncertainty_ampm",
    "nh3_total_column_random_uncertainty_am",
    "nh3_total_column_random_uncertainty_pm",
    "nh3_total_column_systematic_uncertainty_ampm",
    "nh3_total_column_systematic_uncertainty_am",
    "nh3_total_column_systematic_uncertainty_pm",
]

def subset_iasi(ds):
    available_variables = [v for v in IASI_VARIABLES if v in ds.data_vars]

    lat_values = ds['latitude'].values
    lon_values = ds['longitude'].values

    lat_slice = slice(SOUTH, NORTH) if lat_values[0] < lat_values[-1] else slice(NORTH, SOUTH)
    lon_slice = slice(WEST, EAST) if lon_values[0] < lon_values[-1] else slice(EAST, WEST)

    return ds[available_variables].sel(
        latitude=lat_slice,
        longitude=lon_slice
    )


# CAMS configuration


CAMS_PRIMARY_VARIABLES = [
    "ammonia",
    "particulate_matter_2.5um",
    "secondary_inorganic_aerosol",
]


def cams_reanalysis_type(year):
    if year <= CAMS_LAST_VALIDATED_YEAR:
        return 'validated_reanalysis'

    return 'interim_reanalysis'


def cams_request(year, month, variables):
    return {
        "variable": variables,
        "model": [CAMS_MODEL],
        "level": [CAMS_LEVEL],
        "year": [str(year)],
        "month": [f"{month:02d}"],
        "type": [cams_reanalysis_type(year)],
        "data_format": ["netcdf"],
        "area": [NORTH, WEST, SOUTH, EAST],
    }


CAMS_CODES = dict(zip(('nh3', 'pm2p5', 'sia'), CAMS_PRIMARY_VARIABLES))


def write_receipt(path, identity):
    receipt = path.with_name(path.name + '.request.json')
    receipt.write_text(json.dumps({
        'identity': identity, 'retrieved_utc': utc_now(),
        'sha256': digest(path), 'bytes': path.stat().st_size,
    }, indent=2), encoding='utf-8')


def accept_cams_response(path, directory, request, missing):
    """Validate a direct NetCDF or a ZIP before publishing any requested month."""
    month = request['year'][0] + '-' + request['month'][0]
    start = pd.Timestamp(month + '-01')
    expected = pd.date_range(start, periods=start.days_in_month * 24, freq='h')
    streams = []
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            for i, member in enumerate(archive.namelist()):
                if not member.endswith('.nc') or Path(member).name.startswith('.'):
                    continue
                temp = path.parent / f'field_{i}.nc'
                with archive.open(member) as src, temp.open('xb') as dest:
                    shutil.copyfileobj(src, dest)
                streams.append(temp)
    else:
        streams.append(path)
    pending = {}
    for temp in streams:
        with xr.open_dataset(temp) as ds:
            spatial_coords(ds)
            time = next((name for name in ('time', 'valid_time') if name in ds.coords), None)
            if not time or not ds[time].to_index().equals(expected):
                raise ValueError(f'Incomplete hourly CAMS response for {month}')
            codes = sorted(set(ds.data_vars).intersection(missing))
            if not codes or any(k in pending for k in codes):
                raise ValueError('Missing or ambiguous CAMS variable')
            for code in codes:
                if mass_unit(ds[code].attrs.get('units', '')) is None:
                    raise ValueError(f'Unknown CAMS units for {code}')
                if len(codes) == 1:
                    pending[code] = temp
                else:
                    pending[code] = path.parent / f'{code}.nc'
                    ds[[code]].to_netcdf(pending[code])
    if set(pending) != set(missing):
        raise ValueError(f'Incomplete CAMS response for {month}')
    for code, temp in pending.items():
        target = directory / f'cams.archive.{code}.l0.{month}.nc'
        if target.exists():
            raise FileExistsError(target)
        temp.rename(target)
        write_receipt(target, {'dataset': CAMS_DATASET, 'request': request})


def fetch_cams(root, year, month, codes=tuple(CAMS_CODES)):
    directory = root / 'data/raw/cams/reanalysis' / str(year) / f'{month:02}'
    missing = [k for k in codes if not any(directory.glob(f'cams.*.{k}.*.nc'))]
    if not missing:
        return
    if not online():
        raise FileNotFoundError(f'Missing CAMS {missing} under {directory}')
    client = ads_client()
    if client is None:
        raise RuntimeError('Configure ADS_API_KEY or ADS_RC_PATH')
    directory.mkdir(parents=True, exist_ok=True)
    request = cams_request(year, month, [CAMS_CODES[k] for k in missing])
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        path = Path(temp) / 'response'
        client.retrieve(CAMS_DATASET, request, str(path))
        accept_cams_response(path, directory, request, missing)


def ensure_grid_source(root):
    folder = root / 'data/raw/cams/reanalysis/2018/01'
    fetch_cams(root, 2018, 1, codes=('nh3',))
    sources = sorted(folder.glob('cams.*.nh3.*.nc'))
    if len(sources) != 1:
        raise ValueError(f'Expected one native NH3 grid under {folder}, got {len(sources)}')
    return sources[0]


def acquire_archives(root):
    """Explicit opt-in only. Preserve local observations and the historical coverage."""
    if not online():
        return
    for year in range(CAMS_REANALYSIS_START_YEAR, CAMS_REANALYSIS_END_YEAR + 1):
        for month in range(1, 13):
            fetch_cams(root, year, month)
    for p in pd.period_range(IASI_MERGED_START, IASI_MERGED_END, freq='M'):
        path = root / 'data/raw/iasi/merged_v4r' / str(p.year) / f'IASI_MERGED_NH3_{p:%Y%m}_PoValley.nc'
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        with xr.open_dataset(iasi_url(p.year, p.month), engine='netcdf4') as remote:
            subset = subset_iasi(remote).load()
            if not subset.data_vars:
                raise ValueError(path)
            subset.to_netcdf(path.with_suffix('.part'), encoding={
                v: {'zlib': True, 'complevel': 4} for v in subset.data_vars})
        path.with_suffix('.part').rename(path)
        write_receipt(path, {'url': iasi_url(p.year, p.month), 'area': [NORTH, WEST, SOUTH, EAST]})


INEMAR_UNIT_FACTORS = {
    'kg': 0.001,
    't': 1.0,
    'kt': 1000.0
}


INEMAR_PROVINCE_MAP = {
    'cr': 'CR',
    'cremona': 'CR',
    'mn': 'MN',
    'mantova': 'MN'
}


def province_abbreviation(value):
    return INEMAR_PROVINCE_MAP.get(clean_text(value))


def prepare_inemar_export(frame, level):

    if frame.empty:
        raise ValueError(f'Empty {level} export.')

    df = frame.copy().dropna(how='all')

    df.columns = [
        str(c).strip() for c in df.columns
    ]

    required = [
        'PROVINCIA',
        'MACROSETTORE',
        'COMBUSTIBILE'
    ]

    if level == 'municipality':
        required += ['COMUNE']
    else:
        required += ['SETTORE', 'ATTIVITA']

    missing = set(required) - set(df.columns)

    if missing:
        raise ValueError(
            f'Missing columns: {missing}'
        )

    df['province_abbr'] = (
        df['PROVINCIA'].map(province_abbreviation)
    )

    # Restrict to the two study provinces.
    df = df[
        df.province_abbr.isin(['CR', 'MN'])
    ].copy()

    if df.empty:
        raise ValueError('Study provinces not found.')

    if df[required].isna().any().any():
        raise ValueError(
            f'Missing geographic or sector keys: {level}'
        )

    if df.duplicated(required).any():
        raise ValueError(
            f'Duplicate emission partitions: {level}'
        )

    df['year'] = 2023

    df['macro_sector_code'] = (
        df['MACROSETTORE'].map(sector_code)
    )

    if not df.macro_sector_code.isin(range(1, 12)).all():
        raise ValueError(
            f'Unknown macro-sector or subtotal: {level}'
        )

    pollutant_metadata = []

    for column in frame.columns:

        match = re.fullmatch(
            r'(.+?)\((kg|t|kt)\)',
            str(column).strip()
        )

        if not match:
            continue

        (pollutant, source_unit) = match.groups()

        numeric = pd.to_numeric(
            df[column],
            errors='coerce'
        )

        invalid = df[column].notna() & numeric.isna()

        if invalid.any():
            raise ValueError(
                f'Invalid numeric values in {column}'
            )

        target_column = f'{pollutant}_t_year'

        df[target_column] = (
            numeric * INEMAR_UNIT_FACTORS[source_unit]
        )

        pollutant_metadata.append({
            'pollutant': pollutant,
            'original_column': column,
            'original_unit': source_unit + '/year',
            'standard_column': target_column,
            'standard_unit': 't/year'
        })

    if 'NH3_t_year' not in df:
        raise ValueError('NH3 column missing.')

    if df['NH3_t_year'].lt(0).any():
        raise ValueError('Negative NH3 emissions detected.')

    # Missing values remain missing.
    # No fillna(0) is applied.

    df = df.rename(columns={
        'MACROSETTORE': 'macro_sector',
        'COMBUSTIBILE': 'fuel',
        'COMUNE': 'municipality_raw',
        'SETTORE': 'sector',
        'ATTIVITA': 'activity',
        'NH3_t_year': 'nh3_t_year'
    })

    for column in ['sector', 'activity']:

        if column not in df:
            df[column] = pd.NA

    return (df, pd.DataFrame(pollutant_metadata))


ATS_GROUPS = {
    'Prevalenza per patologia': ('prevalence', 2023, 2023, 1000),
    'Ospedalizzazione per causa': ('hospitalisation', 2023, 2023, 1000),
    'Incidenza dei tumori per sede': ('cancer_incidence', 2016, 2020, 100000),
    'Mortalità per causa': ('mortality', 2019, 2023, 100000),
    'Eventi Avversi della Riproduzione': ('reproductive_outcome', 2019, 2023, 1000),
}


ATS_LABELS = {
 'prevalence': ['Tutte le cronicità','Apparato respiratorio','Sistema circolatorio','Ipertensione','Diabete','Tumori','Neuropatie'],
 'hospitalisation': ['Tutti i ricoveri','Sistema circolatorio','Apparato respiratorio','Tumori','Tumore del polmone','Tumore dello stomaco','Traumatismi e avv.'],
 'cancer_incidence': ['Tutti i tumori maligni','Mammella','Tumori ginecologici','Prostata','Colon Retto ano','Vescica','Bronchi e polmone','Stomaco','Pancreas','Emolinfopoietico'],
 'mortality': ['Tutte le cause','Sistema circolatorio','Apparato respiratorio','Tumori','Tumore di mammella','Tumore del colon','Tumore del polmone','Tumore dello stomaco','Cause non naturali'],
 'reproductive_outcome': ['Aborti spontanei','Morti <1anno','Nati morti','Nati piccoli','Nati pretermine'],
}


def extract_ats_pdf(path, province, source_url):
    (rows, errors) = ([], [])
    with pymupdf.open(path) as doc:
        start = 6 if province == 'Cremona' else 4
        for i in range(start,len(doc),4):
            name_match = re.search('Il profilo di salute dei residenti nel Comune di\\s+([^\\n]+)', doc[i].get_text(sort=True))
            if not name_match:
                errors.append((province, i + 1, 'municipality heading missing'))
                continue
            name = name_match.group(1).strip()
            group = None
            for j in (i+2,i+3):
                for line in doc[j].get_text(sort=True).splitlines():
                    line = ' '.join(line.split())
                    heading = next((h for h in ATS_GROUPS if line.startswith(h)), None)
                    if heading:
                        (group, y0, y1, scale) = ATS_GROUPS[heading]
                        continue
                    if group is None:
                        continue
                    label = next((s for s in sorted(ATS_LABELS[group], key=len, reverse=True) if line.startswith(s + ' ') or line == s), None)
                    # PDF wraps labels for the last four mortality rows; handled separately below.
                    if group == 'mortality' and label in ['Tumore del colon','Tumore del polmone','Tumore dello stomaco','Cause non naturali']:
                        label = {'Tumore del colon':'Tumore del colon retto','Tumore del polmone':'Tumore dello stomaco','Tumore dello stomaco':'Cause non naturali'}.get(label,label)
                        # Use actual printed row order rather than misleading wrapped text lines.
                    if group == 'mortality' and line.startswith('retto '):
                        label = 'Tumore del polmone'
                    if group == 'mortality' and line.startswith('Tumore dello '):
                        label = 'Cause non naturali'
                    layout_review = group == 'mortality' and label in ['Tumore del colon retto','Tumore del polmone','Tumore dello stomaco','Cause non naturali']
                    if not label:
                        continue
                    tokens = re.findall('(?<!\\S)(?:<3|ND|\\d+(?:[.,]\\d+)?|[.,]\\d+)(?!\\S)', line)
                    width = 4 if group == 'reproductive_outcome' else 5
                    if len(tokens)!=3*width:
                        if tokens:
                            errors.append((province, j + 1, line))
                        continue
                    for k,level in enumerate(['municipality','district','ats']):
                        vals = tokens[k * width:(k + 1) * width]
                        nums = [ats_number(v) for v in vals]
                        (count, crude) = nums[:2]
                        value = nums[2] if width == 5 else crude
                        (lo, hi) = nums[-2:]
                        unit=f'per {scale} residents' if group!='reproductive_outcome' else ('per 1000 women aged 15–49' if label=='Aborti spontanei' else 'per 1000 births')
                        rows.append(dict(municipality=name,province=province,geography_level=level,indicator=group+': '+label,indicator_group=group,indicator_label=label,period_start=f'{y0}-01-01',period_end=f'{y1}-12-31',cases=count,case_count_raw=vals[0],crude_rate=crude,value=value,ci_lower=lo,ci_upper=hi,unit=unit,sex='not separately reported',standardisation='EU13 age-standardised' if width==5 else 'not age-standardised',source_url=source_url,source_page=j+1,value_source='ATS PDF table',origin_file=path.name,suppressed=vals[0]=='<3',layout_review=layout_review,source_row_text=line))
    return (pd.DataFrame(rows), errors)


def climate_client(CDS_CLIMATE_RC):
    import cdsapi, yaml
    if CDS_CLIMATE_RC.exists():
        cfg = yaml.safe_load(CDS_CLIMATE_RC.read_text())
        if 'cds.climate.copernicus.eu' not in cfg.get('url', ''):
            raise ValueError('Specify a climate CDS configuration, separate from ADS')
        return cdsapi.Client(url=cfg.get('url', 'https://cds.climate.copernicus.eu/api'), key=cfg['key'], quiet=True, debug=False)
    # Deliberately do not use the ADS key from the default .cdsapirc.
    key = os.environ.get('CDS_CLIMATE_API_KEY')
    if key:
        return cdsapi.Client(url='https://cds.climate.copernicus.eu/api', key=key, quiet=True, debug=False)
    raise RuntimeError('No climate CDS configuration. Set CDS_CLIMATE_RC or CDS_CLIMATE_API_KEY (not the ADS key).')
