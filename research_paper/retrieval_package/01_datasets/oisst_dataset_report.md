# OISST Dataset Report

## Official dataset identification

| Field | Value |
|---|---|
| Full name | NOAA High-Resolution Daily OISST v2.1 AVHRR-only |
| Product type | Optimum Interpolation Sea Surface Temperature (daily gridded analysis) |
| Source institution | NOAA National Centers for Environmental Information (NCEI) |
| Grid resolution | 0.25° × 0.25° global regular grid |
| Units | Degrees Celsius (°C) |
| Variable | Foundation SST (nominal depth ~0.2 m) |
| Instrument | Advanced Very High Resolution Radiometer (AVHRR) on NOAA/MetOp polar-orbiting satellites |
| Official endpoint | https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr/ |
| DOI | REPORTED_BUT_NOT_REPRODUCED — not extracted from evidence files |
| Measurement uncertainty | 0.15–0.25 K RMS against global surface drifters (from multisource_results.json) |

**Status: VERIFIED_FROM_SOURCE_AND_EVIDENCE** — dataset identity confirmed from sensitivity_results.json metadata and multisource_results.json candidate descriptions.

---

## OceanX study configuration

| Parameter | Value | Status |
|---|---|---|
| Geographic domain | Bay of Bengal: 5°N–15°N, 80°E–90°E | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Study period | 2021-01-01 to 2025-12-31 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Number of daily observations | 1,826 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Archive completeness | 100% (0 missing days) | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Archive fingerprint | 2c5a22ea272ab173d379146c3d6b072f4f60d75bd873ef8ebb6bf85db4a3fa51 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Total archive size | 104.4528636932373 MB | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Number of grid cells (40×40 at 0.25°) | 1,600 total | REPORTED_BUT_NOT_REPRODUCED |
| Number of ocean cells | 1,517 | REPORTED_BUT_NOT_REPRODUCED |
| Land-sea mask | lsmask.oisst.nc (data/ancillary/) | VERIFIED_FROM_SOURCE_AND_EVIDENCE |

Source: `docs/evidence/sensitivity_results.json` → `metadata.archive_audit`

---

## Raw data files in repository

**1,826 daily NetCDF files ARE present** in `data/cache/`:
- Naming convention: `oisst_bob_YYYYMMDD.nc`
- First file: `oisst_bob_20210101.nc`
- Last file: `oisst_bob_20251231.nc`
- Total files: 1,826 (verified by directory listing)
- Plus `cache_manifest.json`

**The full 5-year daily archive is available locally.** No external download is required to reproduce results from this cache.

---

## OISST product characteristics (important for paper)

1. **NOAA OISST is NOT raw satellite data.** It is an analyzed (optimally interpolated) gridded product that blends satellite radiances with in-situ observations (ship, buoy, Argo drifter) to fill spatial and temporal gaps. OceanX applies additional area-weighted aggregation on top of this analysis product.

2. **ARGO observations are incorporated into OISST production.** The ARGO floats used for the descriptive comparison are therefore NOT independent of the OISST baseline. The paper correctly identifies this limitation.

3. **Foundation SST vs. bulk SST vs. skin SST:** OISST v2.1 provides foundation SST (nominally equivalent to ~0.2 m bulk temperature, free of diurnal warming). ARGO measures in-situ near-surface temperature at actual depths; there is a physical difference between these quantities.

---

## Area-weighting methodology

From the source code inventory, `oceanx/oceanx_engine/preprocessing/spatial.py` and `oceanx/oceanx_engine/representation/spherical.py` implement:
- Authalic spherical cell-area weighting
- Dynamic valid-area denominator (accounting for land masking)
- 2×2, 4×4, 8×8 coarsening for 0.5°, 1.0°, 2.0° spatial experiments

---

## External retrieval requirement

If the local cache is unavailable, files must be downloaded from:
```
https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr/
```
File format: NetCDF, regional subset (5–15°N, 80–90°E).

The ingestion module `oceanx/oceanx_engine/ingestion/oisst.py` handles download and caching.
