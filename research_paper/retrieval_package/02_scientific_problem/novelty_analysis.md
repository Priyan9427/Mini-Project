# OceanX — Novelty Analysis

**Source:** Traced from paper Introduction/Related Work + source code modules

Prior work: multiverse analysis (Steegen 2016), specification curve analysis (Simonsohn 2020), TOST (Wellek 2010, Lakens 2017), HAC (Newey-West 1987), MBB (Künsch 1989, Liu-Singh 1992). OceanX does not invent any of these.

---

## Defensible novelty claim 1: Structured representation-dimension model for SST

**What exists:** Multiverse analysis and specification curves enumerate all defensible analytical variants but do not define a canonical taxonomy of representation dimensions specific to observational oceanography (spatial resolution, temporal cadence, window, sampling density, domain).

**What OceanX does differently:** Defines seven explicit representation dimensions (implemented in `oceanx/oceanx_engine/representation/dimensions.py` and `generators/`) and runs TOST-based comparisons systematically across them. Five are executable end-to-end; two (depth regime, source composition) are partially implemented.

**Code support:** `oceanx/oceanx_engine/representation/builder.py`, `generators/spatial.py`, `generators/temporal.py`, `generators/sampling.py`, `subdomain.py`, `depth.py`, `generators/composition.py`.

**Limitation:** The dimension taxonomy is design-driven, not derived from published oceanographic metadata standards.

---

## Defensible novelty claim 2: Equivalence-based SST stability classification with formal governance

**What exists:** Most sensitivity analyses use informal comparisons or test whether differences are statistically significant (non-equivalence, not equivalence). TOST is established in pharmacology but rare in environmental time-series.

**What OceanX does differently:** Applies TOST under a fixed practical margin (PROT = ±0.010 °C/yr) to classify trend differences into STABLE/INCONCLUSIVE/UNSTABLE/DIRECTIONAL_REVERSAL, with an explicit governance record (SCIENTIFICALLY_VALIDATED, CALIBRATION_NOT_ACCEPTED flags).

**Code support:** `oceanx/oceanx_engine/analysis/stability.py`, `stability/comparator.py`, `stability/profile.py`.

**Limitation:** PROT margin lacks a published derivation (documented as exploratory in SDR-011 and in the paper).

---

## Defensible novelty claim 3: Evidence-transparent, reproducible SST representation-sensitivity platform

**What exists:** Specification curve analysis and multiverse tools exist but are not SST-specific, do not store structured JSON evidence per comparison, and do not include deterministic bootstrap seeds, provenance audit, and SQLite artifact persistence.

**What OceanX does differently:** Each experiment produces a structured evidence JSON artifact stored with deterministic seeds, provenance hashes, and SQLite WAL persistence. The reproducibility evidence package (docs/evidence/reproducibility/) contains verifiable run manifests for scientific regression tests.

**Code support:** `oceanx/oceanx_engine/orchestration/provenance.py`, `persistence.py`, `evidence/registry.py`, `evidence/schemas.py`. Deterministic seeds in `benchmarks/reproducibility.py`.

**Limitation:** Reproducibility is limited to the same software version; no containerised execution environment is currently published.

---

## Claims that cannot be made as novelty

- Inventing multiverse analysis, specification curves, TOST, HAC, or block bootstrap.
- Claiming the Bay of Bengal five-year SST analysis establishes long-term climate attribution.
- Claiming the RSI is a validated confidence score.
- Claiming synthetic benchmark accuracy demonstrates real-world oceanographic validity.
