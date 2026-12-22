"""ISTAT identifiers, native CAMS geometry and intersection weights."""

import numpy as np
import pandas as pd
import xarray as xr
from .config import BOUNDARY_YEAR, CAMS_RESOLUTION_DEG, WEST, SOUTH


def find_istat_shapes(base):
    candidates = sorted(base.rglob(f'Com0101{BOUNDARY_YEAR}_WGS84.shp')) if base.exists() else []
    if not candidates and base.exists():
        candidates = sorted((path for path in base.rglob('*.shp') if path.name.lower().startswith(f'com0101{BOUNDARY_YEAR}')))
    return candidates


def column_from_candidates(frame, names, label):
    mapping = {column.upper(): column for column in frame.columns}
    for name in names:
        if name.upper() in mapping:
            return mapping[name.upper()]
    raise KeyError(f"Column '{label}' not found. Available: {list(frame.columns)}")


def normalized_code(value, width):
    if pd.isna(value) or str(value).strip() == "":
        return None
    value_string = str(value).strip()
    try:
        return str(int(float(value_string))).zfill(width)
    except (ValueError, OverflowError):
        return value_string.zfill(width)


def select_cams_coordinate(ds, names):
    for name in names:
        if name in ds.coords and ds[name].ndim == 1:
            return np.sort(np.unique(np.asarray(ds[name].values, dtype=float)))
    raise KeyError(f'Keine passende CAMS-Koordinate unter {names} gefunden.')


def centers_to_edges(values):
    values = np.sort(np.unique(np.asarray(values, dtype=float)))
    if len(values) < 2:
        raise ValueError('At least two grid centres are required.')
    middle = (values[:-1] + values[1:]) / 2
    return np.concatenate([[values[0] - (middle[0] - values[0])], middle, [values[-1] + (values[-1] - middle[-1])]])


def cams_grid(root):
    """Use native reanalysis centres, never the offset regional grid."""
    from .acquisition import ensure_grid_source
    source = ensure_grid_source(root)
    with xr.open_dataset(source) as dataset:
        lon = select_cams_coordinate(dataset, ['longitude', 'lon'])
        lat = select_cams_coordinate(dataset, ['latitude', 'lat'])
    for axis, start, count in [(lon, WEST, 85), (lat, SOUTH, 36)]:
        if len(axis) != count or not np.allclose(axis, start + np.arange(count)*CAMS_RESOLUTION_DEG, rtol=0, atol=1e-5):
            raise ValueError(f'Unexpected CAMS grid in {source}')
    return (source, lon, lat)


def municipality_weights(municipalities, cams_grid, grid_status):
    """Intersect equal-area polygons and require complete municipal coverage."""
    import geopandas as gpd

    intersections = gpd.overlay(municipalities[['istat_code', 'municipality', 'province', 'area_km2', 'geometry']], cams_grid[['cell_id', 'geometry']], how='intersection', keep_geom_type=True)
    intersections['intersection_km2'] = intersections.geometry.area / 1000000
    intersections = intersections.loc[intersections['intersection_km2'] > 1e-09].copy()
    intersections['area_weight'] = intersections['intersection_km2'] / intersections['area_km2']

    mapping = intersections.drop(columns='geometry').copy()
    mapping['grid_status'] = grid_status
    coverage = mapping.groupby('istat_code').agg(n_cams_cells=('cell_id', 'nunique'), weight_sum=('area_weight', 'sum'), max_cell_share=('area_weight', 'max'), intersection_sum_km2=('intersection_km2', 'sum')).reset_index()
    coverage['covered_percent'] = coverage['weight_sum'] * 100

    assert len(coverage) == len(municipalities), 'Not all municipalities are covered by CAMS cells.'
    assert np.allclose(coverage['weight_sum'], 1.0, atol=0.001), 'CAMS cells do not fully cover the municipalities. Check the grid bounds and projection.'
    assert mapping['area_weight'].gt(0).all(), 'Non-positive intersection-area weights.'

    return (mapping, coverage)
