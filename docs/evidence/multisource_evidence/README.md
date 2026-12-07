# Real multisource evidence — ARGO surface vs NOAA OISST (descriptive)

This directory contains the reproducible evidence for the only cross-source
comparison the available observations can support. It is **not** a stability or
equivalence result.

## What was executed

| Item | Value |
|---|---|
| Experiment | `exp_multisource_argo_oisst_descriptive_202401` |
| Kind | Cross-source descriptive agreement (Experiment D) |
| Comparison | Real ARGO 0–5 m temperature (Jan 2024) vs real NOAA OISST v2.1 daily SST |
| Domain | Bay of Bengal, 5–15°N, 80–90°E (ratified) |
| Matching | Same UTC day, nearest 0.25° cell centre, ≤ 25 km, no interpolation |
| QC inclusion | `ACCEPTED_DOCUMENTED` only (UNESCO/IOC Reference Table 2) |
| Pairs | 294 (57 platform-day clusters, 18 platforms, 23 days) |

## What was deliberately **not** done

* No TOST, no RSI, no `STABLE`/`UNSTABLE` classification, no attribution.
* No combination of satellite bulk SST with ARGO/RAMA in a single analysis array.
* No modification of the NOAA OISST v2.1 baseline, its period, domain, models,
  thresholds, or existing results.

The reason is quantified in the evidence file: ARGO support is **30.4 days**,
which is **8.3 %** of the 365.25-day annual cycle required to identify the
Model A harmonic. The trend coefficient is not identifiable, so the ratified
trend/TOST/RSI chain must not be applied.

## Reproduce

```powershell
.\.venv\Scripts\python.exe -m oceanx.oceanx_engine.multisource.experiment
```

The command is read-only with respect to `data/`. It reads the archived NetCDF
files and OISST cache, and writes only this directory. The scientific payload is
byte-stable across runs; `deterministic_payload_sha256` in the JSON covers every
field except wall-clock timestamps.

Current hash (independent of machine time):

```
c70948b5dedba71aee49ab377597e56807d52c9d1b10b372aa440a5027e09fb3
```

## Source status

| Dataset | Status | Note |
|---|---|---|
| `argo_b404b0150aa7` (0–5 m) | Real observation, 294 accepted | 578 raw rows: 294 accepted, 4 documented QC rejections, 280 outside the depth window (now counted) |
| `rama_492a38ce44cd` (2024) | Real observation, 1,141 accepted | 3 days only, station at 8°S — outside the Bay of Bengal |
| `rama_d8316ed2aa34` (2021) | **QC_UNAVAILABLE** | Product exposes no QC variable; 1 finite value, 734 genuine gaps; nothing admitted |
| NOAA OISST v2.1 | Real observation, baseline | Unchanged; 1,826 days, 40×40 grid |

RAMA and the annual-cycle-short sources are reported as `UNSUPPORTED` for the
trend estimand, not silently dropped.
