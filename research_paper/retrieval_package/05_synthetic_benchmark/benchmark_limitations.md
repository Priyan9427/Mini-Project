# Benchmark Limitations
**Status:** VERIFIED_FROM_SOURCE_AND_EVIDENCE

## 1. Synthetic data ≠ real SST

All 1400 evaluations use synthetic time series generated from parametric models (AR, MA, ARMA, t-distributions). Real Bay of Bengal SST has:
- Non-stationary variance across seasons
- Cross-cell spatial correlation not replicated in simulation
- Regime shifts and teleconnection influences (ENSO, IOD)
- Instrument-specific biases not modelled
- Complex seasonal heteroskedasticity

**Benchmark accuracy does NOT bound performance on real oceanographic data.**

## 2. Bootstrap B=200 vs production B=4999

The benchmark uses B=200 MBB replicates. The calibration holdout uses B=4999. The API production default requires separate verification. Results may differ under higher B.

## 3. Attribution is single-factor only

The benchmark's 100% attribution accuracy relies on each scenario having ONE dominant factor. In the joint-effect Case C (20 cases): attribution assigns 100% share to ONE dimension when TWO contributed simultaneously. Joint attribution is not supported.

## 4. No spatial correlation

Scenarios are temporally correlated time series with no spatial structure. The regional SST aggregation in real experiments creates spatial averaging effects not captured in the benchmark.

## 5. No nonstationarity

Scenarios use stationary (or locally stationary) processes. Real SST 2021-2025 includes multi-year warming events, IOD cycles, and ENSO effects. These may produce classification outcomes not represented in the 14 scenarios.

## 6. 1400 evaluations is not cross-validated

All 14 scenarios were designed to test specific aspects of the OceanX classifier. This is a targeted evaluation, not a held-out generalization test. The scenarios were likely designed with knowledge of the system's behaviour.

## 7. BOUNDARY scenarios show instability

EDGE_01 (Δ=0.009, just inside PROT) gives only 20/100 STABLE classifications. EDGE_02 (Δ=0.010, exactly on boundary) gives only 3/100 STABLE. The classifier is not reliable near the PROT boundary.

## Mandatory disclaimer

**Synthetic benchmark accuracy must never be presented as empirical validation of SST trend classification accuracy.** SCIENTIFICALLY_VALIDATED = 0.
