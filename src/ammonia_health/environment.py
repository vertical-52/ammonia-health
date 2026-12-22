"""Native-grid aggregation, solar days, meteorology and validation."""
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.metrics import r2_score, mean_squared_error, mean_absolute_error
from .config import START_YEAR, END_YEAR, MIN_AREA_FRAC
from pathlib import Path

import hashlib, json, re
import numpy as np
import pandas as pd
from scipy import stats
from .config import ARPA_TZ, MIN_DAY_FRAC, ERA_VARS, SEED


def clean_codes(s):
    return s.astype(str).str.replace('\\.0$', '', regex=True).str.zfill(6)


def truth(s):
    return s.astype(str).str.lower().isin(['true', '1', 'yes'])


def serial(v):
    if isinstance(v, (Path, pd.Timestamp, pd.Period)):
        return str(v)
    if isinstance(v, np.generic):
        return v.item()
    raise TypeError(type(v).__name__)


def write_json(path,obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.part')
    temp.write_text(json.dumps(obj, indent=2, default=serial, allow_nan=True), encoding='utf-8')
    temp.replace(path)


def signature(path):
    p = Path(path)
    s = p.stat()
    return {'path': str(p.resolve()), 'size': s.st_size, 'mtime_ns': s.st_mtime_ns}


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=serial).encode()).hexdigest()


def season_dates(df):
    df = df.copy()
    d = pd.to_datetime(df.date)
    df['year'] = d.dt.year
    df['month'] = d.dt.month
    df['season']=d.dt.month.map({12:'DJF',1:'DJF',2:'DJF',3:'MAM',4:'MAM',5:'MAM',6:'JJA',7:'JJA',8:'JJA',9:'SON',10:'SON',11:'SON'})
    df['season_year'] = d.dt.year + d.dt.month.eq(12).astype(int)
    return df


def normalise_field(ds,variable):
    da = ds[variable]
    rename = {}
    for canonical,candidates in {'time':['time','valid_time','date'],'lat':['latitude','lat'],'lon':['longitude','lon']}.items():
        found = next((x for x in candidates if x in da.dims), None)
        if found is None:
            raise ValueError(f'{variable}: missing {canonical} dimension.')
        if found != canonical:
            rename[found] = canonical
    da = da.rename(rename)
    for dim in list(da.dims):
        if dim in ['time', 'lat', 'lon']:
            continue
        if dim=='expver':
            parts = [da.sel(expver=v, drop=True) for v in sorted(da.expver.values, key=lambda v: 0 if str(v) == '1' else 1)]
            da = parts[0]
            for part in parts[1:]:
                da = da.combine_first(part)
        elif da.sizes[dim]==1: da=da.isel({dim:0},drop=True)
        elif dim in ['level','height'] and 0 in da[dim].values: da=da.sel({dim:0},drop=True)
        else: raise ValueError(f'{variable}: non-singleton unexpected dimension {dim}.')
    da = da.assign_coords(lon=(da.lon + 180) % 360 - 180).sortby('lat').sortby('lon').sortby('time')
    if da.time.to_index().has_duplicates:
        raise ValueError(f'{variable}: duplicate timestamps.')
    for dim in ['lat','lon']:
        v = np.asarray(da[dim], float)
        if len(v)<2 or not np.allclose(np.diff(v),np.median(np.diff(v)),rtol=0.005,atol=1e-5):
            raise ValueError(f'{variable}: irregular or singleton {dim} grid.')
    return da.transpose('time', 'lat', 'lon')


def coords_id(da):
    return fingerprint({'lat': np.round(da.lat.values, 6).tolist(), 'lon': np.round(da.lon.values, 6).tolist()})[:16]


def edges(v):
    v = np.asarray(v, float)
    mid = (v[1:] + v[:-1]) / 2
    return np.r_[v[0] - (v[1] - v[0]) / 2, mid, v[-1] + (v[-1] - v[-2]) / 2]


def solar_daily(times,values,minimum=MIN_DAY_FRAC,aggregation='mean'):
    # CAMS instantaneous samples assigned to fixed-solar calendar by their validity instant.
    dates = pd.DatetimeIndex(times).tz_localize('UTC').tz_convert(ARPA_TZ).tz_localize(None).normalize()
    frame = pd.DataFrame(np.asarray(values), index=dates)
    count = frame.groupby(level=0).count()
    val = frame.groupby(level=0).mean() if aggregation == 'mean' else frame.groupby(level=0).sum(min_count=1)
    val = val.where(count >= np.ceil(24 * minimum))
    return (val, count)


def weather_unit_ok(var,units):
    u = units.lower().replace(' ', '').replace('**', '^')
    allowed={'t2m':['k','kelvin'],'d2m':['k','kelvin'],'u10':['ms^-1','ms-1','m/s'],
      'v10':['ms^-1','ms-1','m/s'],'blh':['m'],'sp':['pa'],'tp':['m']}
    return u in allowed[var]


MONTHS = pd.period_range(f'{START_YEAR}-01', f'{END_YEAR}-12', freq='M')


def weather_lookup(inventory):
    lookup = {}
    for r in inventory.sort_values('path').itertuples():
        for month in str(r.full_months).split(';'):
            if month in set(map(str, MONTHS)):
                lookup.setdefault((month, r.variable), r.path)
    return lookup


def derive_weather(frame):
    f = frame.copy()
    for v in ERA_VARS:
        if v not in f:
            f[v] = np.nan
    f['temperature_c'] = f.t2m - 273.15
    dew = f.d2m - 273.15
    f['rh_pct'] = (100 * np.exp(17.625 * dew / (243.04 + dew) - 17.625 * f.temperature_c / (243.04 + f.temperature_c))).clip(0, 100)
    f['wind_speed'] = np.hypot(f.u10, f.v10)
    f['wind_from_deg'] = (270 - np.degrees(np.arctan2(f.v10, f.u10))) % 360
    f.loc[f.wind_speed < 0.5, 'wind_from_deg'] = np.nan
    f['ventilation_index'] = f.wind_speed * f.blh
    f['rain_mm'] = f.tp
    return f


def paired_metrics(obs,pred):
    o = np.asarray(obs, float)
    p = np.asarray(pred, float)
    good = np.isfinite(o) & np.isfinite(p)
    o = o[good]
    p = p[good]
    if len(o) == 0:
        return dict(n=0, bias=np.nan, mae=np.nan, rmse=np.nan, pearson=np.nan, spearman=np.nan, high_event_bias=np.nan)
    spread = np.std(o) > 0 and np.std(p) > 0
    high = o >= np.quantile(o, 0.9)
    return dict(n=len(o),bias=float(np.mean(p-o)),mae=float(np.mean(abs(p-o))),rmse=float(np.sqrt(np.mean((p-o)**2))),
        pearson=float(stats.pearsonr(o,p).statistic) if spread else np.nan,
        spearman=float(stats.spearmanr(o,p).statistic) if spread else np.nan,high_event_bias=float(np.mean(p[high]-o[high])))


def bootstrap_months(g,n=150):
    g = g[['date', 'observed_ug_m3', 'cams_matched']].dropna().copy()
    groups = [a for (_, a) in g.groupby(g.date.dt.to_period('M'))]
    if len(groups) < 6:
        return dict(bias_ci_low=np.nan, bias_ci_high=np.nan, rmse_ci_low=np.nan, rmse_ci_high=np.nan)
    rng = np.random.default_rng(SEED)
    values = []
    for _ in range(n):
        sample = pd.concat([groups[i] for i in rng.integers(0, len(groups), len(groups))], ignore_index=True)
        met = paired_metrics(sample.observed_ug_m3, sample.cams_matched)
        values.append([met['bias'], met['rmse']])
    ci = np.quantile(values, [0.025, 0.975], axis=0)
    return dict(bias_ci_low=ci[0, 0], bias_ci_high=ci[1, 0], rmse_ci_low=ci[0, 1], rmse_ci_high=ci[1, 1])


def pollutant_column(frame,needle):
    key = lambda x: re.sub('[^a-z0-9]', '', str(x).lower().replace('_t_year', ''))
    return next((c for c in frame if c.endswith('_t_year') and key(c) == needle), None)


def time_features(frame):
    f = frame.copy()
    dt = pd.to_datetime(f.date)
    f['sin_doy'] = np.sin(2 * np.pi * dt.dt.day_of_year / 365.25)
    f['cos_doy'] = np.cos(2 * np.pi * dt.dt.day_of_year / 365.25)
    f['time_year'] = dt.dt.year + (dt.dt.day_of_year - 1) / 365.25
    f['weekday'] = dt.dt.day_of_week
    return f


def area_aggregate(values, ctx, reference):
    # values: time x all cells. NaN changes the denominator, then spatial coverage screens each row.
    a = np.asarray(values, dtype=float)
    valid = np.isfinite(a)
    den = np.asarray(ctx['W'] @ valid.T).T
    num = np.asarray(ctx['W'] @ np.where(valid, a, 0).T).T
    coverage = den / reference.area_km2.to_numpy()[None, :]
    result = np.divide(num, den, out=np.full_like(num, np.nan), where=den > 0)
    result[coverage < MIN_AREA_FRAC] = np.nan
    return (result, coverage)


WEATHER_FEATURES = ['temperature_c', 'rh_pct', 'wind_speed', 'blh', 'rain_mm', 'ventilation_index']


def blocked_predict(model_scores, frame, target, columns, label):
    f = time_features(frame).reset_index(drop=True)
    required = [c for c in WEATHER_FEATURES if c in columns]
    valid = f[target].notna()
    for c in required:
        valid &= f[c].notna()
    f = f[valid].reset_index(drop=True)
    if len(f)<300:
        model_scores.append(dict(model=label, status='INSUFFICIENT_COMPLETE_WEATHER', n=len(f)))
        return pd.DataFrame()
    columns = [c for c in columns if c in f and f[c].notna().any()]
    # Only calendar/location labels are encoded globally; numerical imputation is fitted inside each training fold.
    loc=pd.get_dummies(f.idstazione.astype(str),prefix='station',dtype=float) if 'idstazione' in f else pd.DataFrame(index=f.index)
    X = pd.concat([f[columns], loc], axis=1)
    dt = pd.to_datetime(f.date)
    groups = dt.dt.year if dt.dt.year.nunique() > 1 else dt.dt.to_period('M').astype(str)
    if groups.nunique()<3:
        model_scores.append(dict(model=label, status='INSUFFICIENT_TIME_BLOCKS', n=len(f)))
        return pd.DataFrame()
    predictions = np.full(len(f), np.nan)
    for held in sorted(groups.unique()):
        test = np.flatnonzero(groups.eq(held))
        train = np.flatnonzero(~groups.eq(held))
        if len(train) < 200 or len(test) < 30:
            continue
        model=make_pipeline(SimpleImputer(strategy='median'),HistGradientBoostingRegressor(max_iter=120,max_leaf_nodes=15,min_samples_leaf=30,l2_regularization=5,random_state=SEED))
        model.fit(X.iloc[train], f[target].iloc[train])
        predictions[test] = model.predict(X.iloc[test])
    good = np.isfinite(predictions)
    if not good.any():
        model_scores.append(dict(model=label, status='NO_VALID_FOLDS', n=len(f)))
        return pd.DataFrame()
    result = f.loc[good, [c for c in ['date', 'idstazione', 'idsensore', target] if c in f]].copy()
    result['predicted'] = predictions[good]
    result['residual'] = f.loc[good, target].to_numpy() - predictions[good]
    result['model'] = label
    result['held_out_block'] = groups[good].astype(str).to_numpy()
    model_scores.append(dict(model=label,status='COMPLETE',n=int(good.sum()),blocks=groups.nunique(),
        r2=r2_score(f.loc[good,target],predictions[good]),mae=mean_absolute_error(f.loc[good,target],predictions[good]),
        rmse=np.sqrt(mean_squared_error(f.loc[good,target],predictions[good]))))
    return result
