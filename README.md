# Agricultural ammonia, air pollution and municipal health in northern Italy

A spatial and statistical assessment of agricultural emissions,
atmospheric pollution and published health indicators in Cremona
and Mantova.

The study integrates livestock density, emission inventories,
ground-based observations, atmospheric reanalysis, meteorology
and satellite NH₃ observations within a reproducible research
pipeline.

## Study overview

| Parameter | Study scope |
| --- | --- |
| Study region | ATS Val Padana, Lombardy, Italy |
| Municipalities | 177 (113 Cremona, 64 Mantova) |
| Environmental observations | 2018–2024 |
| Primary health exposure window | Three years preceding the outcome period |
| Municipality-day records | 452,589 |
| Eligible published health estimates | 4,699 |
| Primary health associations | 8 |
| Interactive dashboards | 5 |

## Study area

The analysis uses harmonised 2024 ISTAT municipal boundaries.
Environmental datasets are integrated using spatial intersection
weights while retaining the spatial support and resolution of
the original products.

<p align="center">
  <img src="docs/figures/study_area.png" width="85%" alt="Study area">
</p>

## Agricultural emissions and livestock

Agricultural emission inventories and livestock density provide
complementary information on the geographical distribution of
potential ammonia sources.

The analysis combines the 2023 INEMAR emission inventory with
FAO GLW4 livestock density estimates for 2020, including cattle,
pigs and chickens.

<p align="center">
  <img src="docs/figures/cattle_density.png" width="48%" alt="Cattle density">
  <img src="docs/figures/agricultural_emissions.png" width="48%" alt="Agricultural ammonia emissions">
</p>

The different reference years and spatial resolutions of these
datasets are retained in the analysis. Their geographical
correspondence does not establish a direct daily contribution
to atmospheric concentrations.

## Atmospheric pollution

The environmental analysis combines CAMS atmospheric fields,
ARPA Lombardia observations and municipal PM₂.₅ estimates
with ERA5 meteorological data.

The reference analysis integrates 324 CAMS species-months
and verifies all 588 required ERA5 variable-months.

The analysis includes:

- Daily and monthly pollutant concentrations.
- Seasonal and interannual variability.
- Meteorological conditions and atmospheric chemistry.
- Relationships between pollutants.
- Selected pollution episodes.
- Municipality-level exposure estimates.

<p align="center">
  <img src="docs/figures/seasonal_pollution.png" width="90%" alt="Seasonal pollution patterns">
</p>

## Health associations

Published municipal health indicators from ATS Val Padana
are linked to preceding exposure windows.

Four primary health outcomes are evaluated against two
pollutant exposure estimates, resulting in eight primary
associations. The models account for province, population
density, spatial uncertainty and multiple testing.

Two associations met the prespecified positive reporting rule
in the reference analysis.

| Exposure | Health indicator | Coefficient | Spatial 95% interval | Municipalities |
| --- | --- | ---: | ---: | ---: |
| CAMS NH₃ | Circulatory hospitalisation | 0.96 | 0.26–1.66 | 177 |
| Municipal PM₂.₅ | Circulatory prevalence | 19.94 | 8.90–30.99 | 172 |

Coefficients represent differences in published rates per
1,000 residents associated with a 5 µg/m³ difference in
estimated exposure.

<p align="center">
  <img src="docs/figures/health_associations.png" width="90%" alt="Primary health association estimates">
</p>

The remaining six comparisons did not provide consistent
evidence under the primary reporting rule.

These results describe ecological associations between
municipalities. They do not establish individual health
risks, causal effects or attributable cases.

## Satellite assessment

IASI atmospheric NH₃ column observations provide an
additional perspective on atmospheric ammonia variability.

The satellite assessment includes product comparison,
observation coverage, seasonal variability and comparisons
with environmental datasets.

<p align="center">
  <img src="docs/figures/satellite_coverage.png" width="90%" alt="Satellite observations and coverage">
</p>

The primary AM product met the regional validity criteria
in 44 of 84 months. The combined AMPM product provided
68 valid months and is presented separately.

<p align="center">
  <img src="docs/figures/satellite_comparison.png" width="85%" alt="Satellite and environmental comparison">
</p>

Satellite NH₃ columns are not direct measurements of
surface concentrations and are not substituted for the
primary health exposure estimates.

## Integrated analysis

The final synthesis brings together agricultural sources,
atmospheric concentrations, meteorological conditions,
published health indicators and satellite observations.

<p align="center">
  <img src="docs/figures/evidence_chain.png" width="95%" alt="Integrated descriptive relationships">
</p>

The resulting maps, statistical summaries and interactive
dashboards support exploration of spatial and temporal
relationships. Descriptive links are distinguished from
adjusted statistical associations and do not establish
a causal pathway.

## Data sources

| Provider | Dataset or information |
| --- | --- |
| ISTAT | Administrative boundaries and population |
| INEMAR Lombardia | Municipal emission inventories |
| FAO GLW4 | Livestock density |
| ARPA Lombardia | Air quality observations and municipal estimates |
| Copernicus CAMS | Atmospheric composition and air quality |
| ERA5 | Meteorological reanalysis |
| ESA CCI IASI | Atmospheric NH₃ column observations |
| ATS Val Padana | Published municipal health indicators |
| Italian Ministry of Economy and Finance | Income data for sensitivity analysis |

Detailed source descriptions, provider links, reference
periods and local input requirements are available in
[Data sources and provenance](docs/data_sources.md).

---

## Research pipeline

The project consists of seven sequential stages.
Jupyter notebooks describe and orchestrate the analysis,
while reusable methods are implemented in Python modules.

| Stage | Notebook | Main product |
| --- | --- | --- |
| 00 | [Study area](notebooks/00_study_area_and_configuration.ipynb) | Reference geography and spatial intersection weights |
| 01 | [Data acquisition](notebooks/01_data_acquisition.ipynb) | Harmonised source datasets and readiness checks |
| 02 | [Environmental analysis](notebooks/02_environmental_analysis.ipynb) | Pollution, meteorology, chemistry and exposure windows |
| 03 | [Health analysis](notebooks/03_health_analysis.ipynb) | Statistical models, diagnostics and sensitivity analyses |
| 04 | [Satellite assessment](notebooks/04_satellite_validation.ipynb) | IASI screening, comparisons and satellite layers |
| 05 | [Final synthesis](notebooks/05_final_synthesis_and_maps.ipynb) | Integrated evidence, maps and interactive dashboards |
| 06 | [Publication export](notebooks/06_publication_export.ipynb) | Portable dashboards, documentation and data dictionaries |

## Repository structure

```text
ammonia-health/
├── notebooks/              # Sequential research notebooks
├── src/
│   └── ammonia_health/     # Shared methods and configuration
├── scripts/                # Pipeline execution and comparison
├── tests/                  # Automated tests
├── docs/                   # Research documentation
│   └── figures/            # Selected research illustrations
├── environment.yml         # Conda environment
├── pyproject.toml          # Python package configuration
├── AGENTS.md               # Development instructions
└── README.md
```

The complete local research workspace additionally contains:

```text
data/
├── raw/                    # Original source datasets
├── reference/              # Reference geography and datasets
├── reviewed/               # Reviewed source decisions
├── interim/                # Intermediate products
└── processed/              # Analysis-ready datasets

metadata/                   # Source provenance and manifests
outputs/                    # Research results and working runs
```

Local datasets, detailed provenance records and generated
publication packages are not included in the Git repository.

## Installation

The reference environment uses Python 3.9.22.

From the repository root:

```bash
conda env create -f environment.yml
conda activate ammonia-health
python -m pip check
```

A Jupyter server is optional for command-line execution.

## Reproducing the analysis

A code checkout alone is not sufficient to reproduce the
reference results. The corresponding local research snapshot
is required.

Restore the required inputs under `data/raw/`,
`data/reference/`, `data/reviewed/` and `metadata/`
according to the [data inventory](docs/data_sources.md).

Allow at least 8 GiB per working copy plus temporary storage.

### Full offline execution

```bash
python scripts/run_pipeline.py --run-id study
```

The pipeline uses local inputs by default and executes
stages in separate interpreters.

Results are written to an isolated workspace under:

```text
outputs/runs/study/
```

### Individual stages

For example, the synthesis stage can be executed using
existing processed reference products:

```bash
python scripts/run_pipeline.py --run-id synthesis --seed --stages 5
```

Available execution options:

```bash
python scripts/run_pipeline.py --help
```

See the [reproduction protocol](docs/reproducibility.md)
for acquisition options, workspace handling and stage
dependencies.

## Testing and validation

The automated test suite covers pipeline components,
comparison utilities and reference reproduction checks.

```bash
python -m pytest tests/ -v
```

Reference reproduction tests require a completed offline
study run without seeding.

```bash
AMMONIA_TEST_RUN=study python -m pytest tests/ -v
```

A recalculated study can be compared with the local
reference products:

```bash
python scripts/compare_run.py study > outputs/runs/study/comparison.csv
```

All eight primary health association estimates and their
intervals matched the original reference table in the
previous local validation.

Computational reproduction does not establish the
scientific validity or causal interpretation of the results.

## Exploring the results

The completed local workspace contains statistical tables,
maps, figures and five interactive dashboards.

| Output | Location |
| --- | --- |
| Health model estimates | `outputs/03_health_analysis/tables/` |
| Satellite diagnostics | `outputs/04_satellite_validation/tables/` |
| Scientific synthesis | `outputs/05_final_synthesis/index.html` |
| Portable dashboard collection | `outputs/06_publication/dashboard/index.html` |

Paths are relative to the completed workspace.
The release directory structure must remain intact
when opening the portable dashboards.

## Documentation

| Document | Contents |
| --- | --- |
| [Methodology](docs/methodology.md) | Spatial integration, environmental analysis, statistical models and satellite assessment |
| [Data sources](docs/data_sources.md) | Providers, input requirements, provenance and source review |
| [Reproducibility](docs/reproducibility.md) | Execution protocol, workspaces and validation |
| [Limitations](docs/limitations.md) | Data completeness, methodological constraints and interpretation |

## Limitations and responsible distribution

The study is based on aggregate municipal indicators and
environmental estimates with different spatial and temporal
supports. Residual confounding, exposure uncertainty and
limitations of the published health indicators remain.

Selected AI-assisted source checks are documented separately
from independent human verification.

Local source archives, review decisions, API credentials,
private logs and generated releases remain outside version
control. Redistribution of derived figures, tables and
dashboard payloads requires consideration of provider terms,
attribution and disclosure risk.

See [Limitations](docs/limitations.md) and
[Data sources and provenance](docs/data_sources.md)
for further details.
