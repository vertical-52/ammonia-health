"""Map templates, display precision and figure catalogues."""
from datetime import datetime

from pathlib import Path
import numpy as np
import pandas as pd


def template(name):
    return (Path(__file__).parent / 'templates' / name).read_text(encoding='utf-8')


def clean_json(value):
    if isinstance(value, dict):
        return {str(k): clean_json(v) for (k, v) in value.items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        return [clean_json(v) for v in value]
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()[:10]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return round(float(value), 5) if np.isfinite(value) else None
    if isinstance(value, np.bool_):
        return bool(value)
    if value is pd.NA or value is pd.NaT:
        return None
    return value


def figure_group(name):
    if name.startswith(('chain_', 'satellite_')):
        return '1 · Linked chain and descriptive comparisons'
    if name.startswith(('source_', 'map_health', 'health_')):
        return '2 · Sources, livestock and health'
    if name.startswith('annual_') or name.startswith('coverage_'):
        return '3 · Annual pollution, weather and coverage'
    if name.startswith('episode'):
        return '4 · Selected episodes'
    if name.startswith(('fortnight_maps', 'fortnight_contact', 'contact')):
        return '6 · Complete 14-day map contact sheets'
    return '5 · Time patterns, chemistry and two-week summaries'


def title_for(stem):
    return stem.replace('_', ' ').replace('cams', 'CAMS').replace('arpa', 'ARPA').replace('nh3', 'NH₃').replace('pm25', 'PM₂.₅')
