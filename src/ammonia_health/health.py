"""Municipal regression and residual diagnostics in the published rate units."""
import html
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from scipy.spatial.distance import cdist
from .config import MIN_N, EXPOSURE_STEP, HAC_KM, MIN_BLOCKS, MORAN_PERMUTATIONS, SEED


def spatial_covariance(fit,coords,bandwidth):
    X = fit.model.wexog
    residual = np.asarray(fit.wresid)
    bread = np.linalg.pinv(X.T @ X)
    leverage = np.sum(X @ bread * X, axis=1)
    scores = X * (residual / np.maximum(1 - leverage, 1e-06))[:, None]
    distance = cdist(coords, coords)
    r = distance / bandwidth
    kernel = np.where(r < 1, (1 - r) ** 4 * (1 + 4 * r), 0.0)
    covariance = bread @ (scores.T @ kernel @ scores) @ bread
    return covariance


def fit_design(g,exposure,kind='adjusted',weighted=False, external_available=()):
    f = g.copy()
    f['exposure_scaled'] = f[exposure + '_exposure'] / EXPOSURE_STEP
    cols = ['exposure_scaled']
    if kind != 'unadjusted':
        cols += ['province_mantova', 'log_population_density']
    if kind=='spatial_trend':
        f['east_100km'] = (f.x_km - f.x_km.mean()) / 100
        f['north_100km'] = (f.y_km - f.y_km.mean()) / 100
        cols += ['east_100km', 'north_100km']
    if kind == 'extended':
        cols += external_available
    if kind=='joint':
        other = 'cams_nh3' if exposure != 'cams_nh3' else 'arpa_pm25_primary'
        f['other_scaled'] = f[other + '_exposure'] / EXPOSURE_STEP
        cols += ['other_scaled']
    required = ['value', *cols, 'x_km', 'y_km']
    if weighted:
        required += ['ci_se_approx']
    f = f.dropna(subset=required).copy()
    if weighted:
        f = f[f.ci_se_approx.gt(0)]
    X = pd.DataFrame({'const': np.ones(len(f))}, index=f.index)
    # Province is omitted only in a single-province subset; other constant predictors are diagnosed.
    for c in cols:
        if c == 'province_mantova' and f[c].nunique() < 2:
            continue
        X[c] = pd.to_numeric(f[c], errors='raise')
    if len(f) < MIN_N:
        raise ValueError('INSUFFICIENT_N')
    if f.exposure_scaled.nunique() < 10:
        raise ValueError('LOW_EXPOSURE_VARIATION')
    if np.linalg.matrix_rank(X) < len(X.columns):
        raise ValueError('RANK_DEFICIENT_DESIGN')
    condition = np.linalg.cond(X.to_numpy() / np.maximum(np.linalg.norm(X.to_numpy(), axis=0), 1e-12))
    if condition > 100000.0:
        raise ValueError('ILL_CONDITIONED_DESIGN')
    weights = np.ones(len(f))
    if weighted:
        weights = 1 / f.ci_se_approx.to_numpy() ** 2
        weights = np.minimum(weights, np.quantile(weights, 0.95))
        weights /= np.mean(weights)
    fit = sm.WLS(f.value.astype(float), X.astype(float), weights=weights).fit()
    return (f, X, fit, condition)


def uncertainty(f,X,fit):
    j = list(X).index('exposure_scaled')
    beta = float(fit.params.iloc[j])
    out=dict(beta=beta,rate_unit=f.unit.iloc[0],step_ug_m3=EXPOSURE_STEP,n=len(f),blocks=f.spatial_block.nunique(),
        r2=float(fit.rsquared),negative_fitted=int((fit.fittedvalues<0).sum()))
    hc = fit.get_robustcov_results(cov_type='HC3')
    out.update(hc3_se=float(hc.bse[j]), hc3_ci_low=float(hc.conf_int()[j, 0]), hc3_ci_high=float(hc.conf_int()[j, 1]))
    for bw in [HAC_KM,40]:
        cov = spatial_covariance(fit, f[['x_km', 'y_km']].to_numpy(), bw)
        variance = float(cov[j, j])
        se = np.sqrt(variance) if variance >= 0 else np.nan
        out.update({f'spatial_{bw}_se':se,f'spatial_{bw}_low':beta-1.96*se,f'spatial_{bw}_high':beta+1.96*se,
                    f'spatial_{bw}_p':2*stats.norm.sf(abs(beta/se)) if se>0 else np.nan})
    out['inference_eligible'] = out['blocks'] >= MIN_BLOCKS
    return out


def moran_residual(residual,xy,permutations=MORAN_PERMUTATIONS):
    n = len(residual)
    d = cdist(xy, xy)
    np.fill_diagonal(d, np.inf)
    W = np.zeros((n, n))
    neighbors = np.argsort(d, axis=1)[:, :min(8, n - 1)]
    W[np.arange(n)[:, None], neighbors] = 1
    W = np.maximum(W, W.T)
    W /= W.sum(axis=1)[:, None]
    z = np.asarray(residual) - np.mean(residual)
    den = z @ z
    if den <= 0:
        return (np.nan, np.nan)
    observed = n / W.sum() * (z @ W @ z) / den
    rng = np.random.default_rng(SEED)
    null = []
    for _ in range(permutations):
        p = rng.permutation(z)
        null.append(n / W.sum() * (p @ W @ p) / den)
    expected = -1 / (n - 1)
    pvalue = (1 + np.sum(abs(np.array(null) - expected) >= abs(observed - expected))) / (permutations + 1)
    return (float(observed), float(pvalue))


def esc(x):
    return html.escape(str(x), quote=True)


def source_link(row):
    url = str(row.get('source_url', '')).strip()
    page = str(row.get('source_page', '')).strip()
    if url.startswith(('https://','http://')):
        if page.isdigit():
            url = url.split('#')[0] + '#page=' + page
        return '<a target="_blank" rel="noopener" href="' + esc(url) + '">Open ATS source</a>'
    return 'No usable source URL; locate the origin file manually.'
