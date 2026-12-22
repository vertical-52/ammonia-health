"""Study protocol. Record changes to these defaults as a separate analysis."""
import os
from datetime import timedelta, timezone


def online():
    return os.environ.get("AMMONIA_ACQUIRE") == "1"


# Geography
BOUNDARY_YEAR = 2024
START_YEAR, END_YEAR = 2018, 2024
ANALYSIS_START_YEAR, ANALYSIS_END_YEAR = START_YEAR, END_YEAR
PROVINCE_CODES = {'019': 'Cremona', '020': 'Mantova'}
EXPECTED_COUNTS = {'Cremona': 113, 'Mantova': 64}
REGION_CODE = '03'
CRS_GEOGRAPHIC = 'EPSG:4326'
CRS_AREA = 'EPSG:3035'
ATMOSPHERIC_BUFFER_KM = 50
BUFFER_SENSITIVITY_KM = (20, 50, 100)
CAMS_RESOLUTION_DEG = 0.1

# Acquisition
WEST = 6.0
EAST = 14.5
SOUTH = 43.5
NORTH = 47.0
IASI_MERGED_START = '2015-01'
IASI_MERGED_END = '2025-06'
CAMS_DATASET = 'cams-europe-air-quality-reanalyses'
CAMS_REANALYSIS_START_YEAR = 2015
CAMS_REANALYSIS_END_YEAR = 2025
CAMS_LAST_VALIDATED_YEAR = 2024
PRIMARY_INVENTORY_YEAR = 2023
ARPA_BUFFER_KM = 50
MIN_DAILY_COVERAGE = 0.75
ARPA_ACCEPTED_STATES = {'VA'}
CAMS_MODEL = 'ensemble'
CAMS_REANALYSIS_TYPE = 'validated_reanalysis'
CAMS_LEVEL = '0'

# Environment
CHEM_YEARS = [2023, 2024]
MIN_DAY_FRAC = 0.75
MIN_YEAR_FRAC = 0.75
MIN_SEASON_FRAC = 0.75
MIN_AREA_FRAC = 0.98
MIN_POP_AREA_FRAC = 0.95
MIN_VALIDATION_PAIRS = 60
ARPA_TZ = timezone(timedelta(hours=1))
ARPA_NH3_LABEL = 'interval_end'
ARPA_PM25_LABEL = 'calendar_date'
EPISODE_QUANTILE = 0.9
MIN_EPISODE_DAYS = 2
TOP_EPISODES_TO_PLOT = 6
SEED = 42
ERA_VARS = {'t2m': '2m_temperature', 'd2m': '2m_dewpoint_temperature', 'u10': '10m_u_component_of_wind', 'v10': '10m_v_component_of_wind', 'blh': 'boundary_layer_height', 'sp': 'surface_pressure', 'tp': 'total_precipitation'}
CHEM_MIN_CELL_COVERAGE = 0.999

# Health
PRIMARY_OUTCOMES = [f'{group}: {label}' for group in ['prevalence', 'hospitalisation'] for label in ['Apparato respiratorio', 'Sistema circolatorio']]
SECONDARY_OUTCOMES = ['mortality: Apparato respiratorio', 'mortality: Sistema circolatorio']
EXPOSURES = ['arpa_pm25_primary', 'cams_nh3']
EXPOSURE_STEP = 5.0
PRIMARY_WINDOW = 'three_years_before_window_start'
WINDOWS = [PRIMARY_WINDOW, 'concurrent_published_window']
MIN_N = 60
MIN_COVERAGE = 0.75
MIN_BLOCKS = 6
BLOCK_KM = 40
HAC_KM = 20
BOOTSTRAPS = 399
MORAN_PERMUTATIONS = 499

# Satellite
PRIMARY_PRODUCT = 'am'
MIN_IASI_OBSERVATIONS = 3
OBS_SENSITIVITY = [1, 3, 5, 10]
MIN_SPATIAL_COVERAGE = 0.95
MIN_ANNUAL_MONTHS = 9
BOOT_REPS = 399
AVOGADRO = 6.02214076e+23
COMMON_AREA_THRESHOLDS = [0.8, 0.9, 0.95]
COMMON_AREA_DISPLAY = 0.9
MIN_BENCHMARK_ROWS = 48
MIN_BENCHMARK_YEARS = 3
ANNUAL_MIN_MONTHS = 9
ANNUAL_MIN_PER_SEASON = 2

# Visualization
MIN_TIME_COVERAGE = 0.75
MIN_AREA_COVERAGE = 0.95
FORTNIGHT_DAYS = 14
SOURCE_YEAR = PRIMARY_INVENTORY_YEAR
LIVESTOCK_YEAR = 2020
HEALTH_YEAR = 2023
N_EPISODES = 6
EPISODE_FLANK_DAYS = 14

# Publication
