# OceanX — Evidence, Capability and Claim Boundaries

This document prevents proposal statements, software capabilities and empirical findings from being confused.

## 1. Three evidence layers

### A. Proposal-level research scope
The original proposal describes an intended framework covering spatial scale, temporal scale/window, depth, sampling density, observation subsets and source composition, with repeated analysis, conclusion comparison, attribution and stability reporting.

This describes the intended research direction. It is not proof every feature is implemented.

### B. Implemented prototype capability
Current project governance records:
- Five of seven representation dimensions fully executable.
- Temporal window: fully executable within limits (daily cadence only, more than one calendar month, and a span of at least 365.25 days).
- Depth regime: partial (descriptive ingestion/QC/binning executes; cross-depth inference unsupported).
- Source composition: partially implemented (independence checks, feasibility assessments, and API routes operational; no end-to-end comparison runs — sources insufficient or non-independent).

Use backend capability metadata and the current code as the authority for exact executable behavior.

### C. Empirical evidence
A capability is empirically demonstrated only when genuine input data, provenance, execution records and resulting outputs support the claim.

Do not infer ingestion from a catalogue, a schema, a user-interface control or a successful synthetic test.

## 2. Claim matrix

| Claim | Safe wording | Do not say |
|---|---|---|
| Research contribution | Domain-specific integration of known methods into an ocean investigation workflow; Boyer et al. (2016) is a close precedent | Invented robustness or sensitivity analysis; "first" or "novel" |
| Multisource | Designed for heterogeneous ocean evidence; the application shows one cross-source result, a descriptive ARGO–OISST comparison for January 2024. A separate 2021–2025 research script found no resolved source or sampling effect; with night profiles only, both effects exclude zero with opposite signs | ARGO/RAMA/BOBOA empirically integrated without evidence |
| Depth | Descriptive depth ingestion/QC/binning executes; cross-depth stability inference is unsupported. A separate script tested depth sensitivity at one RAMA mooring outside the study box; nothing was resolved | Depth stability demonstrated |
| Temporal window | Fully executable within limits: daily cadence only, more than one calendar month, and a span of at least 365.25 days | Fully supported temporal stability without tested configurations |
| Source composition | Schema only: described and validated, but no path in the application runs a composition change | Source-removal testing or cross-sensor TOST completed empirically |
| Stability | Consistency across the tested eligible configurations | Universally robust or proven true |
| Attribution | Share of observed differences by dimension; no percentages below the `0.010 °C/yr` margin (exploratory, SDR-011) | "Driven by", "caused by", "explains", or a proven physical cause |
| Inconclusive | Evidence does not establish stable or unstable | Stable, no change, or failed |
| Unsupported | System cannot execute that test | Inconclusive scientific result |
| Software tests | Software behavior and integration passed specified tests | Scientific validation passed |
| RSI | Report exact RSI variant and source | Treat all RSI values as interchangeable |

## 3. Governance values
- Overall status: `INCONCLUSIVE`.
- Calibration: `CALIBRATION_NOT_ACCEPTED`.
- `SCIENTIFICALLY_VALIDATED = 0`.
- Reported provisional RSI: `0.5995581764290283`, the mean of the four specified scores (SDR-010). It is near the ceiling of about 0.60 for this design and is not evidence of moderate stability.
- Withdrawn value: `0.5959143907173985`. No computation produces it (SDR-010).
- Equivalence margin `±0.010 °C/yr`: exploratory, with no source that justifies it (SDR-011).
- Primary trend estimate: `+0.0575 °C/yr` with the semiannual cycle. The annual-only `+0.0807 °C/yr` is biased upward. The trend is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags); do not quote p values as evidence of warming (SDR-012).

Never alter these values in educational material to make the project sound stronger.

## 4. Data-specific cautions
- Surface-only OISST does not establish depth stability.
- ARGO 0–5m temperature is not identical to OISST foundation SST.
- Catalogue availability is not data ingestion.
- Geographic colocation is not sensor fusion.
- A schema field is not an executable scientific method.
- Failed/ineligible runs are excluded from scientific evidence.
- Baseline reference runs are excluded from alternative counts.

## 5. Reporting checklist
Before presenting any claim, ask:
1. Is this in the proposal, implemented in code, or demonstrated with empirical evidence?
2. What source supports the claim?
3. Is the configuration eligible?
4. Is the result reference information or a live result?
5. Does the wording preserve uncertainty and limitations?
