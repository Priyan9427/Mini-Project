# Regional SST Aggregation — Source Audit

**Source files:** `oceanx/oceanx_engine/analysis/regional.py`, `oceanx/oceanx_engine/representation/spherical.py`  
**Audit date:** 2026-12-19

---

## Area-weighted aggregation formula

**Code quote (regional.py docstring lines 5-8):**
```
T_region(t) = sum_i(A_valid,i(t) × T_i(t)) / sum_i(A_valid,i(t))
```

Where:
- A_valid,i(t) = physical ocean area of cell i (km²) × valid_mask_i(t)
- T_i(t) = SST at grid cell i on date t (°C)
- Denominator dynamically reflects **true observed spatial support** at each time step

This is NOT an unweighted mean. The denominator changes day by day as cloud-cover or other missing data changes the set of valid cells.

**When is it equivalent to unweighted mean?**  
Only if all grid cells have equal area AND all cells are valid on every date. Neither condition holds exactly (cell areas vary with latitude), but the Bay of Bengal (5°–15°N) has modest latitudinal extent, so area variation is small.

---

## Grid cell area calculation

**Earth model:** WGS84 Authalic Sphere, R = 6371.0072 km.  
**Method:** "Exact spherical quadrangle authalic boundary areas" (`schemas.py` line 80).  
**Source file:** `oceanx/oceanx_engine/representation/spherical.py:compute_exact_grid_cell_areas`

For 0.25° grid: cell areas vary with latitude. At 10°N: ≈ (0.25° × 111.32 km/°) × (0.25° × 111.32 km/° × cos(10°)) ≈ 752 km².

---

## Land-sea mask

**Source:** "Official NOAA landsea mask (lsmask.oisst.nc)" (`schemas.py` line 79).  
**Classification:** Binary (1 = ocean, 0 = land).  
**50% coverage policy:** A cell must have ≥50% fractional ocean coverage to be classified as ocean eligible (`masks.py` line 356: `threshold: float = 0.50`).

For the Bay of Bengal domain (5°–15°N, 80°–90°E):
- Total grid cells at 0.25°: 40 lat × 40 lon = 1600
- Admitted ocean cells: 1517 (from `schemas.py` inferred values)
- Excluded land cells: 83

(These values are from the API schema and are consistent with the paper's reported 1517/1600 figure.)

---

## Missing-value handling

**Non-imputation policy:** Missing values are NEVER substituted with zero or any imputed value.

**Code quote (regional.py docstring line 21):**
```
Non-imputation: Missing values are NEVER treated as zero.
```

The area-weighted mean denominator excludes missing cells at each time step. This means T_region(t) is the area-weighted mean of actually observed cells only — a time-varying denominator.

---

## Temporal coverage

Evidence JSON (sensitivity_results.json, archive_audit):
- expected_days: 1826
- present_count: 1826  
- missing_count: 0
- completeness_pct: 100.0

The archive is complete: all 1826 daily NetCDF files are present for 2021-01-01 through 2025-12-31.

---

## Potential biases

1. **Changing spatial coverage:** If certain cells are systematically missing during particular seasons (e.g., cloud cover during SW monsoon), the denominator changes seasonally, potentially introducing a seasonal bias in the aggregated series. The 15% and 30% dropout experiments (EXP_M01, EXP_M02) test this explicitly and both yield INCONCLUSIVE results (small Δ but wide CI).

2. **Coastal vs. open ocean cells:** Coastal cells near river mouths or upwelling zones may have systematically different SST behaviour. The subdomain experiments test this.

3. **Area weighting effect:** At 5°–15°N, cos(latitude) varies from 0.996 to 0.966 — a 3% variation. This is small but non-negligible for precise area-weighted calculations.

**Status: VERIFIED_FROM_SOURCE_ONLY** (formula confirmed in code; exact per-cell area values and temporal coverage records not independently recomputed)
