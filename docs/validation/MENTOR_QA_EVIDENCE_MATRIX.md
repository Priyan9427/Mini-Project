# Mentor Q&A Evidence Matrix

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

- **Document ID:** `DOC-MENTOR-QA-EVIDENCE-MATRIX`
- **Date:** 2026-12-10
- **Branch:** `reconcile/local-improvements`
- **Purpose:** Short, defensible answers to the questions a mentor is most likely
  to ask, each tied to code, tests, or committed evidence.

> **Update 2026-12-17.** Current capability is **5 of 7 fully executable**;
> `depth_regime` is partial (descriptive slices only) and `source_composition` is
> `SCHEMA_ONLY`, with cross-depth and cross-sensor inference `UNSUPPORTED`. Genuine ARGO/RAMA ingestion is verified
> for descriptive depth/source experiments (ARGO 8,152 QC-accepted; RAMA 2021 0;
> RAMA 2024 1,141 outside domain), but cross-depth/cross-sensor trend/TOST
> inference remains blocked. See `REPRESENTATION_DIMENSION_VALIDATION.md` and
> `docs/evidence/seven_dimension_representation_evidence/`.

---

## A. Scientific question and result

| # | Likely question | Answer | Evidence |
|---|---|---|---|
| 1 | What is the research question? | Does an oceanographic warming trend remain stable when identical satellite evidence is represented at alternative spatial and temporal scales? | Demo stage 1; `docs/SCIENTIFIC_METHODOLOGY.md` |
| 2 | What data and domain? | NOAA OISST v2.1, Bay of Bengal 5–15°N, 80–90°E, 2021-01-01 to 2025-12-31, 1,826 daily files, 1,517 ocean cells | Demo stages 2–3; cache manifest; real-NOAA tests |
| 3 | What is the baseline trend? | `+0.08073837867954 °C/yr`, HAC SE `0.025396`, R² `0.4406`. p `0.001502` holds only at the default 8-day bandwidth (`0.064` at 30 days); with a semiannual cycle the trend is `+0.0575 °C/yr` | `docs/evidence/`; independent recomputation; [README §8.1](../../README.md) |
| 4 | Is the trend stable? | Partly: spatial-grid alternatives are `STABLE` under TOST; weekly and monthly alternatives are `INCONCLUSIVE` because equivalence at this margin is not testable with five years of data; 0 reversals | `T1-TOST-BOUNDARY-MATRIX`; pilot evidence |
| 5 | What is the RSI? | `0.5996` in the 5-year pilot (Option A, provisional band). Canonical governance value `0.5959143907173985` is not reproducible from the four committed scores | `T1-RSI-OPTION-A`; `docs/SCIENTIFIC_VALIDATION.md` §2.2 |
| 6 | What dominates the sensitivity? | No conclusion. The mean observed differences are `0.001188 °C/yr` (temporal averaging) and `0.000022 °C/yr` (spatial coarsening), both below the `±0.010 °C/yr` margin | Pilot evidence; demo stage 9 |
| 7 | Is this scientifically validated? | **No.** Overall `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0` | `docs/SCIENTIFIC_VALIDATION.md`; `docs/validation/SCIENTIFIC_METHOD_AUDIT.md` |

## B. Method questions

| # | Likely question | Answer | Evidence |
|---|---|---|---|
| 8 | Why harmonic regression? | It separates a linear trend from the annual cycle; HAC handles autocorrelation; the specification is fixed before results | `docs/SCIENTIFIC_METHODOLOGY.md` §4–5; `analysis/harmonic.py`, `analysis/hac.py` |
| 9 | What is the equivalence test? | Schuirmann TOST against a pre-declared PROT of `±0.010 °C/yr` | `analysis/tost.py`; `T1-TOST-BOUNDARY-MATRIX` |
| 10 | Why are weekly/monthly alternatives inconclusive? | Equivalence at `±0.010 °C/yr` is not testable with five years of data: the cross-cadence SE is about `0.08 °C/yr` and `STABLE` needs less than about `0.006`. This is not evidence of instability or of a small effect | `T2-CROSS-CADENCE-INCONCLUSIVE`; `docs/validation/SCIENTIFIC_METHOD_AUDIT.md` §2 |
| 11 | When is a sign flip a reversal? | Only when signs are opposite **and** both estimates exceed `max(noise_floor, 1.96 × SE)`; missing/invalid SE blocks reversal | `analysis/stability.py`; `tests/analysis/test_uncertainty_aware_reversal.py` |
| 12 | What changed for spatial subdomains? | Nested subdomains are eligible only with `dimension_role="spatial_subdomain"` and are explicitly qualified as a different geographic estimand; incompatible support is rejected | `stability/normalizer.py`; `tests/analysis/test_spatial_support_and_unsupported.py` |
| 13 | Why not treat a subdomain as a replicate? | It estimates an area-weighted regional mean over restricted support — geographic sensitivity, not same-estimand stability | O3 decision brief; profile/report warnings |
| 14 | How is `UNSUPPORTED` handled? | Distinct from `INCONCLUSIVE` end to end; excluded from stability, instability, and RSI counts; error details preserved | `normalizer.py`, `comparator.py`, `profile.py`, `reporting.py`; frontend regression |
| 15 | Can you claim depth stability? | **No.** OISST is surface-only (~0.2 m); cross-depth TOST/stability inference is `UNSUPPORTED`. Genuine ARGO/RAMA ingestion, QC, pressure→depth conversion and explicit vertical bins execute descriptively only, and OISST subsurface values are never fabricated | `T1-DEPTH-UNSUPPORTED`; `REPRESENTATION_DIMENSION_VALIDATION.md`; seven-dimension evidence package |

## C. Engineering questions

| # | Likely question | Answer | Evidence |
|---|---|---|---|
| 16 | How do you know tenants are isolated? | Transformation records are keyed by `(tenant_id, transformation_id)`; catalogue and datasets are tenant-authenticated; cross-tenant tests pass | `tests/orchestration/test_transformation_tenant_isolation.py`; `tests/api/test_phase4b_multisource.py` |
| 17 | Is the source catalogue public? | No. It requires tenant authentication (`401` unauthenticated, `200` authenticated); the banner now says so | O12 code/tests; E1 API smoke |
| 18 | Is the container configuration production-safe? | Base Compose hardcodes production/dev-off/manual migration; development requires the explicit override; production startup fails closed without API keys | `docker-compose.yml`, `docker-compose.dev.yml`, YAML tests, fail-closed check |
| 19 | Did you run Compose? | No. Docker is not installed on this host; verification is static YAML tests + code review | `KNOWN_LIMITATIONS.md` §4 |
| 20 | Was the real database modified? | No. Acceptance used a byte-identical copy migrated v3 → v7; real DB SHA-256 identical before/after | `LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md` |
| 21 | Was artifact repair run? | No. The artifact tree was read-only; `--apply` was never run on the real DB or the copy | E1 protocol §7 |
| 22 | How reproducible is it? | Tier 1 (fast) and Tier 2 (scientific) benchmarks are declared and re-run for this acceptance; replay verification targets `< 1e-12` | `docs/evidence/reproducibility/`; `REPRODUCIBILITY_PROTOCOL.md` |

## D. Honest-limitation questions

| # | Likely question | Answer | Evidence |
|---|---|---|---|
| 23 | What are the biggest weaknesses? | Single product/region/period for statistical inference; surface-only; 5/7 dimensions fully executable, depth partial (descriptive slices only), source composition schema only, and cross-depth/cross-sensor inference blocked; cross-cadence power; RSI not reproducible; no Docker runtime check | `KNOWN_LIMITATIONS.md`; `REPRESENTATION_DIMENSION_VALIDATION.md` |
| 24 | Why is the RSI still 0.5959? | It is the canonical governance value and must not be edited to match evidence; the mismatch is disclosed, not hidden | `docs/SCIENTIFIC_VALIDATION.md` §2.2; `KNOWN_LIMITATIONS.md` §1 |
| 25 | What would make this scientifically defensible? | Accepted calibration gate, independently reproduced RSI, pre-registered holdout, and mentor/peer review | `KNOWN_LIMITATIONS.md` §6 |
| 26 | What should the mentor inspect first? | `FINAL_EVIDENCE_INDEX.md` → E1 protocol → `OCEANX_MVP_VALIDATION_REPORT.md` → failing-path tests (O3/O5/O6) | `FINAL_EVIDENCE_INDEX.md` |

## E. Demonstration questions

| # | Likely question | Answer | Evidence |
|---|---|---|---|
| 27 | Can you show stability, weakening, disappearance, reversal, different explanation, inconclusive, and unsupported? | Yes — the 15-step runbook maps each classification to a live screen or a deterministic fixture/benchmark, with traceability | `MVP_DEMONSTRATION_RUNBOOK.md` |
| 28 | Are the demo numbers live or precomputed? | The pilot experiment is persisted evidence; classification fixtures are deterministic; unsupported depth is a live refusal. The runbook states which is which | Runbook §traceability |
| 29 | What is the one-sentence verdict? | Implementation is demonstrable and scientifically defensible **within the declared surface-only, single-product scope**, but the scientific hypothesis remains `INCONCLUSIVE` | `OCEANX_MVP_VALIDATION_REPORT.md` |
