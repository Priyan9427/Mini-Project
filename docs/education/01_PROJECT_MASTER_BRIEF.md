# OceanX — Project Master Brief

## Project identity
**Title:** Representation-Aware Stability Analysis of Multisource Ocean Evidence

## 1. Project problem
Ocean investigations use heterogeneous observations: profiling floats such as ARGO, satellites, marine sensors and historical datasets. These sources differ in spatial coverage, time frequency, depth, resolution and sampling density. A relationship can appear strong under one representation and weaken, disappear or reverse when the same underlying observations are aggregated, sampled or selected differently.

The project asks:

> Can an automated system determine whether a scientific finding remains stable when the same heterogeneous ocean observations are represented and analysed under multiple scientifically reasonable configurations, and identify which representation choices are associated with a change?

## 2. Proposed contribution
OceanX adds an explicit **Representation-Stability Testing** stage after an initial investigation:

1. Establish an initial finding.
2. Define controlled alternative evidence representations.
3. Re-run the relevant analysis under each valid representation.
4. Compare each result with the reference finding.
5. Detect stability, weakening, disappearance, reversal or another material change.
6. Report the share of observed differences associated with each dimension varied.
7. Produce a researcher-readable stability profile and replayable evidence trail.

The contribution is the integration and evaluation of this stage in an ocean-investigation workflow. It is not the invention of data fusion, multiscale analysis, sensitivity analysis, robustness testing, causal inference, hypothesis testing or scientific AI. The system uses no AI method: every result comes from fixed statistical procedures. Boyer et al. (2016) is a close precedent; they tested how ocean heat content trends change with mapping method, bias correction and baseline climatology.

## 3. Evidence configuration
An evidence configuration has two broad parts:

- **Representation:** how observations are grouped, aggregated, sampled or otherwise represented.
- **Composition:** which observations or data sources are included.

Illustrative dimensions proposed in the research documents include spatial scale, temporal scale/window, depth, sampling density, observation subsets and source inclusion/removal. These are proposal-level dimensions; the current prototype's executable support must be checked separately.

## 4. Controlled comparison principle
The central methodological control is to vary the evidence representation while keeping the core investigation procedure and comparison criteria fixed as far as the design permits. Otherwise, a changed result could be caused by changing the analysis method rather than by changing the representation.

Each alternative must be scientifically defensible and documented. A configuration is not valid merely because software can generate it.

## 5. Expected outputs
The proposed system aims to report:
- Whether a finding remains consistent across tested configurations.
- Where a finding weakens, disappears or reverses.
- The magnitude and direction of observed changes.
- Which representation dimension is associated with the change.
- The observations, transformations and analysis path behind the result.

A stability profile is not an absolute guarantee. It describes only the configurations actually tested.

## 6. Researcher-in-the-loop
OceanX is intended to support researcher inspection, not autonomously declare scientific truth. Researchers should be able to inspect observations, transformations, configurations, analyses, comparisons and limitations before accepting an interpretation.

## 7. Related work and positioning
The supplied documents position OceanX alongside:
- Ocean observation and data platforms.
- Ocean data assimilation and modelling.
- Data fusion and harmonization.
- Multiscale and scale-dependent analysis.
- Sensitivity and robustness analysis.
- Multiverse/specification-curve approaches.
- Observing System Experiments and source-removal work.
- Scientific AI and evidence-analysis systems.

The documents explicitly avoid claiming that these underlying methods are new. The proposed research contribution is their integration into a controlled representation-stability workflow for ocean findings.

## 8. Evaluation ideas in the proposal
The source documents propose evaluation dimensions such as conclusion stability/flip rates, instability detection and attribution accuracy, source-dependence detection, expert agreement, false-confidence reduction and reproducibility. These are proposed evaluation measures, not proof that the current prototype has achieved them.

## 9. Current prototype boundary
The current OceanX implementation has separate engineering and scientific-governance evidence. Do not assume that every capability described in the proposal is implemented or empirically demonstrated.

The current project governance must remain explicit:
- Overall scientific status: `INCONCLUSIVE`.
- Calibration: `CALIBRATION_NOT_ACCEPTED`.
- `SCIENTIFICALLY_VALIDATED = 0`.
- Reported provisional RSI: `0.5995581764290283`, the mean of the four specified scores (SDR-010). For these four alternatives the RSI cannot exceed about 0.60 with five years of data, so it is not evidence of moderate stability.
- Withdrawn value: `0.5959143907173985`. No computation produces it (SDR-010).
- The `±0.010 °C/yr` equivalence margin is exploratory; no source justifies it (SDR-011).
- Primary trend estimate: `+0.0575 °C/yr` (annual and semiannual cycles). It is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags; preferred specification).
- Five of seven representation dimensions fully executable; `depth_regime` is partial (descriptive slices only) and `source_composition` is `PARTIALLY_IMPLEMENTED` (independence checks, feasibility assessments, and API routes operational; no end-to-end comparison runs — sources are insufficient or non-independent). Cross-depth and cross-sensor statistical inference is blocked. Temporal windows have limits: daily cadence only, more than one calendar month, and a span of at least 365.25 days.
- Genuine ARGO/RAMA ingestion is verified for the seven-dimension evidence package (ARGO: 8,152 QC-accepted observations; RAMA 2021: 0; RAMA 2024: 1,141 outside the domain). Catalogue presence alone is not ingestion, and BOBOA 2021 has 735 rows, 1 finite value and 0 accepted. The application shows one cross-source result: a descriptive ARGO–OISST comparison for January 2024.
- Surface-only OISST does not establish depth stability. Descriptive ARGO/RAMA depth ingestion, QC and vertical binning execute, but depth trend/stability inference is `UNSUPPORTED`.
- ARGO 0–5m temperature is not identical to OISST foundation SST, and OISST bias correction incorporates in-situ observations including ARGO, so ARGO–OISST agreement is not independent source validation.

## 10. One-minute explanation
OceanX studies whether a scientific finding changes when the same ocean observations are examined in different reasonable ways. Instead of trusting one analysis result, it repeats the analysis under controlled changes—such as different spatial or time groupings—and compares the conclusions. It then shows where the result stayed consistent or changed, and what representation choice was associated with that change. The result is limited to the configurations actually tested; it is not proof that the finding is universally true.
