---
name: oceanx-oceanographic-review
description: Reviews oceanographic context and claims in the OceanX paper. Checks that the SST dataset is correctly described, that the Bay of Bengal context is accurate, that ARGO limitations are properly disclosed, and that no overblown oceanographic claims are made.
---

# OceanX Oceanographic Review Skill

## Trigger conditions
Use when:
- Writing or reviewing Section 5 (Dataset and Study Region)
- Writing or reviewing the ARGO comparison section
- Checking oceanographic claims in Introduction or Discussion

## NOAA OISST v2.1 — required accurate description
- Full name: "NOAA High-Resolution Daily Optimum Interpolation Sea Surface Temperature (OISST) version 2.1"
- Short name: "NOAA OISST v2.1" or "DOISST v2.1"
- Product type: optimally interpolated blend of AVHRR satellite + in-situ observations
- Label "AVHRR-only" identifies the satellite input stream, NOT a satellite-only product
- In-situ observations (ships, buoys, ARGO floats) contribute to bias correction
- Physical parameter: daily-mean SST at nominal depth ~0.2m
- Grid: 0.25° global
- Key reference: Huang et al. (2021), DOI: 10.1175/JCLI-D-20-0166.1

## Study region facts (verify against source code)
- Bay of Bengal: 5.0°N–15.0°N, 80.0°E–90.0°E
- Grid: 40×40 cells at 0.25° spacing
- Total cells: 1600
- Ocean cells (after NOAA lsmask.oisst.nc): 1517
- Land cells: 83
- Effective ocean area: ~1,152,651.66 km² (from docs/SCIENTIFIC_VALIDATION.md or source)

## ARGO comparison limitations (mandatory disclosure)
1. OISST v2.1 uses ARGO floats in its bias correction — ARGO is NOT independent of OISST
2. January 2024 coverage: 30.4 days (8.3% of one annual cycle) — INSUFFICIENT for trend inference
3. Colocation is descriptive only — no TOST, no RSI, no stability label
4. 294 pairs from 23 dates — small and temporally clustered
5. ARGO surface observations (0–5m) vs. OISST bulk SST (~0.2m) — different physical depths

## Prohibited oceanographic claims
- "established warming trend in Bay of Bengal"
- "consistent with global warming patterns"
- "ARGO confirms OISST reliability"
- "SST trend of +0.08°C/yr is climate signal"

## Acceptable oceanographic framing
- "five-year pilot study period" (not "long-term record")
- "sensitivity analysis of an oceanographic trend estimate"
- "exploratory equivalence margin of ±0.010°C/yr"
- "results do not generalize beyond the study region and period"

## Output
Return a checklist of oceanographic claims with ACCURATE / NEEDS_CORRECTION / OVERSTATED status.
