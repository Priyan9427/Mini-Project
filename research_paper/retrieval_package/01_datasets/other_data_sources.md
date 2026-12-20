# Other Data Sources

Classification of all data sources investigated.

---

## ARGO profiling floats
**Classification: Actually used (descriptive comparison only, January 2024)**
- 294 matched pairs, January 2024, 18 platforms, 23 unique dates
- Used for descriptive co-location against OISST — NOT for TOST, RSI, or stability classification
- See argo_dataset_report.md for full details

## RAMA moored buoys
**Classification: Present in repository but yielded zero accepted observations**
- Two RAMA files cached (rama_hourly_2024-01-01_2024-01-03_all_sites.nc, boboa_2021-01-01_2021-04-04.nc)
- Station 1 (8°S/80.5°E): outside Bay of Bengal domain
- Station 2 (BOBOA): QC variable unavailable; all measurements rejected
- Ingestion code exists (oceanx/oceanx_engine/ingestion/rama.py)
- Mentioned in architecture diagram as "Outside domain / outside QC"

## MODIS-Aqua / Sentinel-3 ocean colour
**Classification: Evaluated but excluded**
- Described in multisource_results.json as "EVALUATED ENVIRONMENTAL COVARIATE (Excluded from thermodynamic temperature trend analysis)"
- Different physical quantity (chlorophyll-a, radiance) — not temperature
- No OceanX ingestion code for this source

## ECMWF ERA5 reanalysis SST
**Classification: Evaluated but not used**
- Described in multisource_results.json candidate list
- Not incorporated into any experiment
- No ingestion code confirmed

## Depth-regime data
**Classification: Schema-only / feasibility API only**
- `oceanx/oceanx_engine/representation/depth.py` and `generators/depth.py` exist
- `oceanx/oceanx_engine/analysis/depth_comparison.py` exists
- No end-to-end comparison runs in the evidence
- `docs/evidence/depth_sensitivity_rama_8s67e/results.json` exists (52.7 KB) but represents RAMA-based depth comparison, not an operational end-to-end OISST depth experiment
- Implementation status: PARTIALLY_IMPLEMENTED (infrastructure exists; no operational result)

## Source composition
**Classification: Feasibility API only**
- `oceanx/oceanx_engine/representation/generators/composition.py` exists
- `oceanx/oceanx_engine/multisource/composition_pipeline.py` exists
- Three source-composition experiments (A, B, C) are listed as UNSUPPORTED in the ARGO evidence file
- No end-to-end comparison ever executed
- Implementation status: PARTIALLY_IMPLEMENTED (pipeline scaffolding; no operational result)

## Historical SST archives (pre-2021)
**Classification: Not available / not used**
- No evidence of historical archives outside 2021–2025 study period

## Summary table

| Source | In experiment? | In RSI? | Implementation status |
|---|---|---|---|
| NOAA OISST v2.1 | Yes (baseline + all 22 experiments) | Yes | Fully executable |
| ARGO floats | Descriptive co-location only | No | Executable (descriptive mode only) |
| RAMA moorings | Ingested, 0 accepted observations | No | Partially executable |
| MODIS/Sentinel ocean colour | No | No | Not implemented |
| ERA5 reanalysis | No | No | Not implemented |
| Depth-regime data | No (depth_sensitivity exists) | No | Partially implemented |
| Source composition | No | No | Partially implemented (schema/pipeline) |
