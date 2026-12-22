# Ammonia, air quality and municipal health in northern Italy

This study examines how agricultural emissions, ambient pollution and published health indicators vary across the 177 municipalities of ATS Val Padana in Cremona and Mantova. It combines source inventories, livestock density, meteorological reanalysis, atmospheric chemistry, station measurements and satellite NH₃ columns. The environmental calendar spans 2018–2024.

**Current scope.** The analysis supports ecological comparisons. It cannot establish individual risk or causation. The local research snapshot is required for reproduction. A code checkout does not include source archives, reviewed decisions or publication assets.

## Reference findings and coverage

The reference run produced 452,589 municipality-day records. It integrated 324 CAMS species-months and verified all 588 required ERA5 variable-months. The health analysis used 4,699 eligible published estimates and evaluated eight primary associations. All eight primary estimates and their intervals matched the original reference table in the previous local validation.

Two of eight associations met the prespecified positive reporting rule. For circulatory hospitalisation, the CAMS NH₃ coefficient was 0.96 per 1,000 residents per 5 µg/m³ (spatial 95% interval 0.26 to 1.66, n = 177). For circulatory prevalence, the municipal PM₂.₅ coefficient was 19.94 per 1,000 residents per 5 µg/m³ (spatial 95% interval 8.90 to 30.99, n = 172). The other six comparisons had no consistent evidence under the primary rule.

Satellite coverage is a material constraint. The primary AM series met the regional validity criteria in 44 of 84 months. AMPM covered 68 months and is shown separately for context. A satellite column cannot be substituted for a surface concentration. See [limitations](docs/limitations.md) and [methodology](docs/methodology.md).

## Architecture

| Stage | Notebook | Main product |
| --- | --- | --- |
| 00 | [Study area](notebooks/00_study_area_and_configuration.ipynb) | ISTAT reference geography and native CAMS intersection weights |
| 01 | [Acquisition and preparation](notebooks/01_data_acquisition.ipynb) | Harmonised source tables, inventories and readiness checks |
| 02 | [Environment](notebooks/02_environmental_analysis.ipynb) | Daily exposure, meteorology, chemistry and exposure windows |
| 03 | [Health](notebooks/03_health_analysis.ipynb) | Municipal models, diagnostics, sensitivity analyses and source review |
| 04 | [Satellite](notebooks/04_satellite_validation.ipynb) | IASI screening, held-out comparisons and versioned layers |
| 05 | [Synthesis](notebooks/05_final_synthesis_and_maps.ipynb) | Evidence tables, maps and five interactive dashboards |
| 06 | [Publication](notebooks/06_publication_export.ipynb) | Portable dashboards, documentation, data dictionaries and a rebuild notebook |

The notebooks explain and orchestrate the analysis. Shared methods, parameters, workspace handling and export templates live in [src/ammonia_health](src/ammonia_health). The [runner](scripts/run_pipeline.py) executes stages in separate interpreters. The [comparison tool](scripts/compare_run.py) compares a local recalculation with reference products.

## Installation and offline execution

Use Conda from the checkout root. The reference environment uses Python 3.9.22. A Jupyter server is optional for command-line execution.

```bash
conda env create -f environment.yml
conda activate ammonia-health
python -m pip check
python -m unittest discover -s tests -v
```

Restore the [required inputs](docs/data_sources.md) under `data/raw/`, `data/reference/`, `data/reviewed/` and `metadata/`. Include the January 2018 CAMS NH₃ reference, INEMAR workbooks, provider receipts and reviewed ATS decisions. Allow at least 8 GiB per working copy plus temporary storage. Run with a fresh identifier.

```bash
python scripts/run_pipeline.py --run-id study
AMMONIA_TEST_RUN=study python -m unittest discover -s tests -v
python scripts/compare_run.py study > outputs/runs/study/comparison.csv
```

The acceptance suite and comparison need the corresponding local reference products. The default mode uses local data. See the [reproduction protocol](docs/reproducibility.md) for individual stages, acquisition options and interpretation of differences.

## Explore the results

In the completed workspace, open `outputs/05_final_synthesis/index.html` for the scientific synthesis or `outputs/06_publication/dashboard/index.html` for the portable dashboard collection. Keep the release directory structure intact. Use the tables in `outputs/03_health_analysis/tables/` for model estimates and `outputs/04_satellite_validation/tables/` for satellite diagnostics.

## Responsible distribution

Keep local inputs, source review decisions, API credentials, private logs and generated releases out of Git. Check provider terms and disclosure risk before distributing derived tables, maps or embedded dashboard data. The [data inventory](docs/data_sources.md) explains the distinction between published municipal estimates and the project’s review decisions.
