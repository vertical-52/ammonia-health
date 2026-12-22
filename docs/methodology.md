# Study design and analysis

The unit of analysis is a municipality in the ATS Val Padana catchment. The study links agricultural emissions, modelled and observed air pollution, meteorology and published health indicators in Cremona and Mantova. The target geography uses 2024 ISTAT boundaries for 113 municipalities in Cremona and 64 in Mantova. Environmental observations span 2018–2024. Source inventories, published outcomes and exposure windows have their own reference periods.

## Spatial support

Stage 00 reads coordinate centres from the January 2018 CAMS NH₃ reanalysis. The reference subset contains 85 longitudes and 36 latitudes spaced by 0.1°. An offset regional grid cannot replace this reference. The geometry check precedes all spatial calculations.

Polygons are intersected in the European equal-area projection EPSG:3035. For municipality *i* and grid cell *j*, the reference weight is the intersection area divided by the area of municipality *i*. Coverage checks require positive weights and a sum close to one for every municipality. The standard atmospheric buffer is 50 km, with 20 and 100 km alternatives. Later stages calculate weights for each native grid as needed, retaining the coverage of valid cells.

For livestock density, stage 01 multiplies density by the intersected area to estimate the head count contributed by a native pixel. GLW4 in this study represents 2020. The municipal INEMAR inventory represents 2023. Neither represents daily measured emissions.

## Environmental analysis

Stage 02 preserves the distinction between monitored concentrations, modelled municipal estimates and CAMS fields. Hourly timestamps are interpreted using the conventions of each source, including fixed UTC+1 solar time for ARPA. Midnight-ending hourly NH₃ samples belong to the preceding sampling day. The daily completeness criterion is 75%. Spatial aggregation screens the fraction of valid municipal area at 98%. Inferred municipal support following boundary changes is excluded from the primary ARPA series unless confirmed.

ERA5 contributes temperature, dew point, two wind components, boundary-layer height, surface pressure and precipitation. Daily precipitation is summed. Weather diagnostics include relative humidity, wind direction, wind speed and ventilation. Chemical comparisons use common spatial support during 2023–2024. Seasonal summaries, event comparisons and weather-adjusted predictions have different sampling units and should be read separately.

## Published health indicators

Stage 03 links each published outcome to exposure windows on the harmonised geography. The primary exposure window covers the three years before the start of the published outcome window. Concurrent exposure is a sensitivity analysis. Missing and suppressed values remain missing.

Four primary outcomes combine respiratory and circulatory indicators with prevalence and hospitalisation. Each is evaluated against two exposures, municipal PM₂.₅ and CAMS NH₃. The eight primary associations form the Benjamini–Hochberg correction family. Mortality is secondary.

Regression coefficients express the difference in the published rate unit per 5 µg/m³ of exposure. Base adjustment includes province and log population density. Model diagnostics include sample size, rank and conditioning. The protocol uses HC3 intervals, spatial covariance at 20 and 40 km, 40 km spatial blocks, 399 bootstrap draws and 499 permutations for residual Moran’s I. The random seed is 42. Sensitivity analyses include alternative adjustment and weighting, influence checks and income adjustment.

The selected-source review is a separate quality check. Read [source provenance](data_sources.md) alongside the review status before interpreting the models.

## Satellite assessment and presentation

Stage 04 treats IASI as a measure of the atmospheric NH₃ column. AM is the primary product. AMPM is used for presentation. The exploratory minimum observation count is three, with checks at 1, 3, 5 and 10. Common-area analyses retain the 95% reference and report 90% and 80% sensitivity thresholds. Annual display requires at least nine valid months and at least two months per season.

Satellite comparisons use monthly or season-screened annual support. Station and year holdouts assess predictive utility. The integrated maps retain the satellite calendar separately from the 14-day environmental series. Stage 05 synthesises the evidence without replacing medical exposures. Stage 06 packages the five dashboards and their underlying data.

See [limitations](limitations.md) for interpretation and [reproduction](reproducibility.md) for the execution protocol.
