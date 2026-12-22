"""IASI column units, common-support summaries and held-out comparisons."""
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from .config import MIN_BENCHMARK_ROWS, MIN_BENCHMARK_YEARS
from pathlib import Path
import re
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from .config import AVOGADRO, MIN_SPATIAL_COVERAGE, SEED, BOOT_REPS


def column_factor(unit):
    u = str(unit).lower().replace(' ', '').replace('**', '^').replace('−', '-').replace('{', '').replace('}', '')
    if u in ['molm-2', 'molm^-2', 'mol/m2', 'mol/m^2']:
        return AVOGADRO / 1e+19
    if ('molec' in u or 'molecule' in u) and ('cm-2' in u or 'cm^-2' in u or '/cm2' in u or ('/cm^2' in u)):
        return 1e-15
    if ('molec' in u or 'molecule' in u) and ('m-2' in u or 'm^-2' in u or '/m2' in u or ('/m^2' in u)):
        return 1e-19
    raise ValueError(f'Unsupported column units {unit!r}; do not guess a conversion.')


def edges(a):
    a = np.asarray(a, float)
    if len(a) < 2 or not np.all(np.diff(a) > 0):
        raise ValueError('Need at least two strictly increasing grid centres per axis, or explicit cell bounds support.')
    return np.r_[a[0] - (a[1] - a[0]) / 2, (a[:-1] + a[1:]) / 2, a[-1] + (a[-1] - a[-2]) / 2]


def weighted_mean(g,value,weight,min_coverage=MIN_SPATIAL_COVERAGE):
    v = pd.to_numeric(g[value], errors='coerce')
    w = g[weight]
    valid = np.isfinite(v) & w.gt(0)
    cov = w[valid].sum() / w.sum() if w.sum() > 0 else 0.0
    return (float(np.average(v[valid], weights=w[valid])) if valid.any() and cov >= min_coverage else np.nan, float(cov))


def rho(x,y):
    a = pd.DataFrame({'x': x, 'y': y}).replace([np.inf, -np.inf], np.nan).dropna()
    return float(spearmanr(a.x, a.y).statistic) if len(a) >= 3 and a.x.nunique() > 1 and (a.y.nunique() > 1) else np.nan


def error_summary(g,interval=True):
    if g.empty:
        return dict(status='INSUFFICIENT', n=0)
    b = (g.observed - g.baseline) ** 2
    e = (g.observed - g.with_iasi) ** 2
    rb = float(np.sqrt(b.mean()))
    re = float(np.sqrt(e.mean()))
    # Balanced score: average each station's MSE first, giving stations equal weight.
    se = pd.DataFrame({'station': g.idstazione, 'b': b, 'e': e}).groupby('station')[['b', 'e']].mean()
    years = g.heldout_year.unique()
    sample = []
    rr = np.random.default_rng(SEED)
    if interval and len(years)>=4:
        for _ in range(BOOT_REPS):
            h = pd.concat([g[g.heldout_year.eq(y)] for y in rr.choice(years, len(years), replace=True)], ignore_index=True)
            sample.append(float(np.sqrt(((h.observed - h.baseline) ** 2).mean()) - np.sqrt(((h.observed - h.with_iasi) ** 2).mean())))
    (lo, hi) = np.quantile(sample, [0.025, 0.975]) if sample else [np.nan, np.nan]
    yy = g.assign(b=b, e=e).groupby('heldout_year')[['b', 'e']].mean()
    positive = int(yy.e.lt(yy.b).sum())
    return dict(status='POSITIVE_GAIN_ON_THIS_SAMPLE' if np.isfinite(lo) and lo>0 and positive/len(yy)>=.75 else 'NO_CONSISTENT_GAIN_ON_THIS_SAMPLE',n=len(g),stations=g.idstazione.nunique(),heldout_years=len(years),rmse_baseline=rb,rmse_with_iasi=re,rmse_gain=rb-re,gain_pct=100*(1-re/rb) if rb>0 else np.nan,gain_low=lo,gain_high=hi,improved_years=positive,
        equal_station_rmse_baseline=float(np.sqrt(se.b.mean())),equal_station_rmse_with_iasi=float(np.sqrt(se.e.mean())),improved_stations=int(se.e.lt(se.b).sum()))


def safe_json(v):
    if isinstance(v, dict):
        return {str(k): safe_json(x) for (k, x) in v.items()}
    if isinstance(v, (list, tuple, np.ndarray)):
        return [safe_json(x) for x in v]
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return float(v) if np.isfinite(v) else None
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, (pd.Timestamp, Path)):
        return str(v)
    if v is pd.NA or v is pd.NaT:
        return None
    return v


def clean(v):
    if isinstance(v, dict):
        return {str(k): clean(x) for (k, x) in v.items()}
    if isinstance(v, (list, tuple, np.ndarray)):
        return [clean(x) for x in v]
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return round(float(v), 6) if np.isfinite(v) else None
    if isinstance(v, (pd.Timestamp, Path)):
        return str(v)
    if isinstance(v, np.bool_):
        return bool(v)
    return v


def temporal_compare(rng, frame, x, y):
    a = frame[['date', x, y]].dropna().copy()
    if len(a) < 12:
        return dict(n=len(a), rho=np.nan, anomaly_rho=np.nan, bootstrap_low=np.nan, bootstrap_high=np.nan, years=a.date.dt.year.nunique(), status='INSUFFICIENT_MONTHS')
    a['month'] = a.date.dt.month
    a['x_anom'] = a[x] - a.groupby('month')[x].transform('mean')
    a['y_anom'] = a[y] - a.groupby('month')[y].transform('mean')
    years = a.date.dt.year.unique()
    samples = []
    if len(years)>=4:
        for _ in range(BOOT_REPS):
            b = pd.concat([a[a.date.dt.year.eq(k)] for k in rng.choice(years, len(years), replace=True)], ignore_index=True)
            # Re-estimate monthly means within every resample.
            samples.append(rho(b[x] - b.groupby('month')[x].transform('mean'), b[y] - b.groupby('month')[y].transform('mean')))
    finite = np.asarray(samples)
    finite = finite[np.isfinite(finite)]
    (lo, hi) = np.quantile(finite, [0.025, 0.975]) if len(finite) >= BOOT_REPS * 0.8 else [np.nan, np.nan]
    return dict(n=len(a),rho=rho(a[x],a[y]),anomaly_rho=rho(a.x_anom,a.y_anom),bootstrap_low=lo,bootstrap_high=hi,years=len(years),status='DESCRIPTIVE_YEAR_BLOCKS' if len(years)>=4 else 'FEW_YEARS_NO_INTERVAL')


def heldout_benchmark(WEATHER_BENCH, d, scheme='year'):
    if len(d) < MIN_BENCHMARK_ROWS or d.date.dt.year.nunique() < MIN_BENCHMARK_YEARS:
        return (pd.DataFrame(), pd.DataFrame())
    d = d.copy().reset_index(drop=True)
    d['month_sin'] = np.sin(2 * np.pi * d.date.dt.month / 12)
    d['month_cos'] = np.cos(2 * np.pi * d.date.dt.month / 12)
    columns = ['cams_nh3', *WEATHER_BENCH, 'month_sin', 'month_cos']
    X = d[columns].copy()
    if scheme == 'year':
        X = pd.concat([X, pd.get_dummies(d.idstazione, prefix='station', dtype=float)], axis=1)
    else:
        # New-station transfer has no fitted intercept for the absent station.
        for v in ['latitude','longitude']:
            if v in d:
                X[v] = d[v]
    folds=[(None,y) for y in sorted(d.date.dt.year.unique())] if scheme=='year' else [(sid,y) for sid in sorted(d.idstazione.unique()) for y in sorted(d.date.dt.year.unique())]
    out = []
    audit = []
    for sid,year in folds:
        test = d.date.dt.year.eq(year)
        train = ~test
        if sid is not None:
            test = test & d.idstazione.eq(sid)
            train = train & d.idstazione.ne(sid)
        if not test.any():
            continue
        status = 'COMPLETE'
        if train.sum() < 36 or d.loc[train, 'date'].nunique() < 24 or (sid is not None and d.loc[train, 'idstazione'].nunique() < 2):
            status = 'INSUFFICIENT_TRAINING'
        assert not set(d.loc[train, 'date'].dt.year) & {year}
        if sid is not None:
            assert sid not in set(d.loc[train, 'idstazione'])
        audit.append(dict(scheme=scheme,station=sid,heldout_year=int(year),train_n=int(train.sum()),test_n=int(test.sum()),status=status))
        if status != 'COMPLETE':
            continue
        fitted = {}
        for name in ['baseline','with_iasi']:
            xx = X.copy()
            if name == 'with_iasi':
                xx['iasi'] = d.iasi.to_numpy()
            model = make_pipeline(SimpleImputer(strategy='median', keep_empty_features=True), StandardScaler(), Ridge(alpha=10.0))
            model.fit(xx.loc[train], d.loc[train, 'observed_ug_m3'])
            fitted[name] = model.predict(xx.loc[test])
        for j,r in enumerate(d.loc[test].itertuples()):
            out.append(dict(idstazione=r.idstazione,date=r.date,heldout_year=int(year),observed=r.observed_ug_m3,baseline=fitted['baseline'][j],with_iasi=fitted['with_iasi'][j],scheme=scheme))
    return (pd.DataFrame(out), pd.DataFrame(audit))
