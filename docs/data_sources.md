# Data sources and provenance

The repository contains analysis code. Reproduction requires separately provisioned source files, cached responses and reviewed decisions. Preserve original names, reference years, units, adjacent download receipts and checksums. Consult provider terms for each product before sharing it.

| Source | Local input | Role |
| --- | --- | --- |
| [ISTAT administrative boundaries](https://www.istat.it/notizia/confini-delle-unita-amministrative-a-fini-statistici-al-1-gennaio-2018-2/) | `data/reference/` | 2024 municipal geography and historical crosswalks |
| [ISTAT population](https://demo.istat.it/) | `data/raw/population/` | Population snapshots on 1 January and population density |
| [INEMAR Lombardia](https://www.arpalombardia.it/temi-ambientali/aria/inventario/inventario-delle-emissioni/) | `data/raw/inemar/` | Municipal and provincial 2023 inventory exports |
| [FAO GLW4](https://data.fao.org/catalog/dataset/9d1e149b-d63f-4213-978b-317a8eb42d02) | `data/reference/glw4_2020/` | Modelled livestock density in 2020 |
| [ARPA Lombardia](https://www.dati.lombardia.it/Ambiente/Dati-sensori-aria/nicp-bhqi) | `data/raw/arpa/` | Station observations, registry and municipal PM₂.₅ estimates |
| [Copernicus Atmosphere Monitoring Service](https://ads.atmosphere.copernicus.eu/datasets/cams-europe-air-quality-reanalyses) | `data/raw/cams/reanalysis/`, `data/raw/cams/regional/` | Ensemble surface fields and additional modelled chemistry fields |
| [ERA5](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels) | `data/raw/era5/` | Hourly meteorology. Preserve the hourly, phase1 and phase3 archive partitions |
| [ESA CCI IASI MERGED v4R](https://catalogue.ceda.ac.uk/uuid/463862326d574951bea52527f9df397d/) | `data/raw/iasi/merged_v4r/` | NH₃ column products, observation counts and uncertainty fields |
| [ATS Val Padana](https://report.ats-valpadana.it/PdS.html) | `data/raw/ats/` | Provincial health profile PDFs with published municipal estimates |
| Italian Ministry of Economy and Finance | `data/raw/mef/` | Income data for sensitivity analysis |
| Source responses | `metadata/01_essential_data/` | Cached HTML, Socrata metadata, ARPA catalogues, CAMS constraints and source descriptors |

## Inputs requiring special handling

Supply the INEMAR workbooks `1_comb-ms-comune.xlsx` and `2_comb-att-provincia.xlsx` separately. The January 2018 NH₃ file under `data/raw/cams/reanalysis/2018/01/` provides the native grid for stage 00. Retain the validated regional files separately. The source archive includes IASI subsets from January 2015 through June 2025.

The twelve local GLW4 rasters have 102 columns and 42 rows in EPSG:4326. Their pixel spacing is 5 arc-minutes on both axes. It is an angular spacing whose physical width varies with latitude. Within each of six species, the 1km and 10km files have matching SHA-256 digests. Stage 01 uses cattle, pigs and chickens at native resolution. The separate article table is a contextual reference.

## ATS extraction and AI-assisted review

Stage 01 extracts published, aggregate health estimates from two provincial ATS profiles. The reference analysis contains 4,699 eligible estimates drawn from the 177-municipality study area. The review file records decisions about selected published values. It is distinct from the original reports and the full extracted dataset.

The reference run reported 50 valid confirmations out of 50 selected estimates. The input is `data/reviewed/ats/ats_manual_verification.csv`. Preserve the source references, decision records and validation evidence. Stage 03 records the review input under the role `review_decisions` in `metadata/03_health_analysis/03_closure_manifest.json`. A successful checksum verifies the bytes supplied to the run. It cannot establish who reviewed an estimate.

The 50 records were selected from the primary model diagnostics using the five largest Cook’s distances in each fit and all rows with Cook’s distance above 4/n, then deduplicated by outcome ID. The sample contains 42 Cremona records and eight Mantova records. Selection was based on model influence, so it is unsuitable for estimating an extraction error rate.

Every record identifies the reviewer as `ChatGPT (AI-assisted PDF source review)` and carries the recorded review date 8 December 2026. The notes report checks against rendered pages of the original PDFs. They document the municipality, indicator, period, units, published estimate, case count where available and confidence limits. The notes also carry the SHA-256 digest of the cited PDF. The project audit matched all 50 recorded digests to the two local source PDFs. The records contain no independent human sign-off.

Stage 03 checks identifiers, fingerprints, review evidence fields and dates before counting confirmed decisions. The 50 confirmations therefore describe this selected, AI-assisted source review. It covers four indicators and leaves the remaining extracted estimates outside the selected review.

## Distribution boundary

Keep raw archives, credential files, private review materials, working copies and unredacted manifests outside version control. Review provider permissions, small-area disclosure risk and attribution separately for maps, derived tables, PDF guides and interactive exports. An HTML file may carry the entire underlying dataset. Inspect its embedded payloads before distribution.

## Release contents

The Git release consists of source code, notebook source, environment files,
synthetic tests, documentation and application templates without generated
payloads. For a separate research release, consider aggregate result tables and
static figures after checking source terms, attribution and disclosure risk.
Publish code to rebuild dashboards. Release populated dashboards or the PDF
package separately only after reviewing their embedded tables and third-party
assets. Keep the ATS extraction and review evidence, detailed municipal slices,
and local provenance records in the controlled reproducibility snapshot.
