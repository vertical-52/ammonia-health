# Reproduction protocol

## Prepare the environment

Run from the checkout root. The environment definition pins the direct Python dependencies and requests an editable installation of the package. Transitive packages are resolved at installation time.

```bash
conda env create -f environment.yml
conda activate ammonia-health
python -m pip check
python -c "import ammonia_health; print(ammonia_health.__file__)"
python -m unittest discover -s tests -v
```

The quick suite uses synthetic inputs. Seven acceptance tests require a complete local run and corresponding reference files. Select the same Python environment in Jupyter. Run each notebook top to bottom in a fresh kernel. The scripts use separate processes and execute the Python cells in order. Optional MP4 generation requires FFmpeg on PATH.

## Prepare a local snapshot

Follow the [input inventory](data_sources.md). Include the offline catalogue responses and adjacent request receipts. Preserve the reviewed ATS decisions. For the publication stage, restore the guide PDF and the report PDF from the approved release. These editorial files are copied into the package when present.

Keep the checkout, workspaces and references separate. Check available disk space before starting. The previous full runs occupied about 7.2 GiB each, excluding input storage and peak temporary space.

## Recalculate offline

```bash
python scripts/run_pipeline.py --run-id study
AMMONIA_TEST_RUN=study python -m unittest discover -s tests -v
python scripts/compare_run.py study > outputs/runs/study/comparison.csv
```

Use a new run ID for an independent calculation. The working directory is `outputs/runs/study/`. It holds local data, metadata, logs and a separate output tree. Inspect the stage logs if execution stops. Do not use a directory missing its preparation marker.

For an interrupted run, resolve the input problem and resume in the same workspace. For example, after stages 00 and 01 have succeeded, run the following command.

```bash
python scripts/run_pipeline.py --run-id study --stages 2 3 4 5 6
```

Use `--seed` only for isolated downstream checks using existing processed products. The comparison tool rejects seeded runs. A new run is necessary after changing source snapshots or manual review decisions. The default interactive run ID is `interactive`. Set `AMMONIA_RUN` before starting Jupyter to choose another working copy.

## Acquisition

Acquisition is explicitly enabled by `--acquire` or, for notebooks, `AMMONIA_ACQUIRE=1`. Reproduction from a complete snapshot needs no new downloads. ADS and climate CDS use separate credentials. Configure `ADS_API_KEY` or `ADS_RC_PATH` for atmospheric products and `CDS_CLIMATE_API_KEY` or `CDS_CLIMATE_RC` for ERA5. Keep credentials outside the checkout. Downloading source data cannot recover manual decisions.

## Reference release

The current local reference under `outputs/00_*` through `outputs/06_*` comes from the full `validation` run. The matching processed data and provenance accompany it locally. Relocation converted workspace paths to repository-relative paths and rebuilt the affected delivery archives. The `replay`, `validation` and `clean` workspaces were removed after their logs, manifests and SHA-256 inventories were saved in `.refactor/final_checks/`. The same directory contains the historical IASI suitability table and `removed_archive_duplicates.csv`, which records the matching copy for each removed archive duplicate. Paths beginning with `../Ammonium_Emissions/` refer to the read-only original project. The historical ATS review decisions needed to interpret earlier closure manifests are retained under `.refactor/archive/github_preflight/original/data/reviewed/ats/`.

## Evaluate a run

1. Confirm the working copy was prepared without seeding. Record source versions, code checksums, environment versions and the run ID.
2. Check the native grid, 177 municipalities, spatial weight sums, source coverage, missingness and historical partitions.
3. Compare keys and rows before interpreting numeric differences. Check the eight primary estimates, confidence intervals, adjusted p-values, satellite coverage and layer hashes.
4. Review the comparison CSV even after the acceptance tests pass. Byte equality is the strongest file-level match. The numeric fallback for continuous values allows relative tolerance 1e-9 and absolute tolerance 1e-10. The comparison checks the union of files and keeps threshold crossings distinct. Investigate changed identifiers, sample sizes, categories, missingness and coverage independently of numeric tolerance.
5. Check every declared manifest item, unlisted release files, ZIP integrity and local links. Open the five dashboards in an offline browser. Exercise controls and exports and inspect console errors. Static link checks alone do not demonstrate interactivity.

A nonzero comparison exit can reflect missing files, changed metadata or substantive differences. Keep an immutable comparison baseline and document each discrepancy. Never overwrite the baseline merely to clear the comparison.
