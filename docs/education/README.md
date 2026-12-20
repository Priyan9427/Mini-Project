# OceanX Education and Study Material

This directory holds the beginner-facing, mentor-facing and study material for
the OceanX representation-stability project. It does not replace the formal
scientific documents; it explains them.

Provenance: the seven numbered guides, the compiled handbook and the five
original research documents were supplied as the OceanX Project Document Pack and
integrated here unchanged. The pack's own README said:

> The five source files are copied unchanged. The new documents synthesize those
> sources together with the current OceanX project-governance facts supplied in
> the project conversation. Proposal-level scope is deliberately distinguished
> from verified prototype capability. Any item not supported by the sources or
> current implementation evidence is marked as a limitation or requires
> verification.

Nothing in this directory is evidence for a scientific claim. The authorities are
`../SCIENTIFIC_METHODOLOGY.md`, `../RSI_SPECIFICATION.md`,
`../SCIENTIFIC_VALIDATION.md`, `../ARCHITECTURE.md` and the implemented code.

## 1. Documents

| Document | What it is | Intended audience |
|---|---|---|
| `01_PROJECT_MASTER_BRIEF.md` | Research identity, problem, proposed contribution, evidence configurations, prototype boundary and the one-minute explanation (11 sections). | Mentor, examiner, new collaborator; read first |
| `02_BEGINNER_RESEARCH_GUIDE.md` | Plain-language introduction: why ocean data are complicated, what a representation is, baselines, outcomes, attribution, replay and the distinctions that must not be collapsed (12 sections). | Student or reader new to oceanography and statistics |
| `03_TERMINOLOGY_GLOSSARY.md` | 50 terms, each with a plain-language meaning and a research meaning/caution, plus the current capability status. | Anyone reading a screen or the formal documents |
| `04_WORKFLOW_AND_SCREEN_GUIDE.md` | Conceptual walk through the scientific journey and the supporting workspace tools, with five questions to ask on every screen. It explicitly defers to the canonical 13-step workflow. | Presenter preparing to demonstrate the application |
| `05_MENTOR_DEMONSTRATION_GUIDE.md` | 30-45 second opening, analogy, workflow summary, honest prototype statement, eleven likely mentor questions and non-negotiable wording (7 sections). | Presenter; rehearse before the demonstration |
| `06_RESEARCH_STUDY_PLAN.md` | Seven learning modules, a six-week sequence and a twelve-question self-test. | Student preparing to defend the project |
| `07_EVIDENCE_AND_CLAIM_BOUNDARIES.md` | Three evidence layers (proposal, implemented capability, empirical evidence), a claim matrix of safe and unsafe wording, governance values and data-specific cautions. | Anyone writing a report, slide or answer to a mentor |
| `OceanX_Project_Documentation_and_Study_Handbook.docx` | The compiled handbook: the numbered guides assembled into one document (49 KB). | Printing, offline reading or submission |
| `OCEANX_BEGINNER_GUIDE.md` | Generated from the application's canonical glossary: 76 terms with simple and research wording, implementation status, source and boundary, plus classification meanings and maintenance rules. | Readers of the running application |
| `OCEANX_SCREEN_EXPLANATION_MAP.md` | Generated mirror of the 14 page explanations (8 scientific sections covering all 13 steps, 6 workspace tools) with the seven questions each screen answers. | Presenters and reviewers checking what each screen claims |
| `source-material/` | The five original research documents, stored unchanged. | Source checking only; not a substitute for the formal documents |

`source-material/` contains:

1. `OceanX(1).pdf`
2. `212224230237-Miniproject-ODD-26-27-AIDS-w1-report-Review1.docx`
3. `Executive Summary.docx`
4. `Prior Work_ Robustness Methods and Ocean Observing.docx`
5. `212224230237-Miniproject_ODD-26-27-w1-presentation_AIDS-Review1.pptx`

They are reference material written before the current prototype. Where they
describe intended scope, they are proposal-level, not evidence of implemented
capability.

## 2. Reading order

For a first complete pass:

1. `01_PROJECT_MASTER_BRIEF.md` - what the project is and is not.
2. `02_BEGINNER_RESEARCH_GUIDE.md` - the ideas in plain language.
3. `03_TERMINOLOGY_GLOSSARY.md` - keep open as a reference.
4. `04_WORKFLOW_AND_SCREEN_GUIDE.md` - how the journey fits together.
5. `07_EVIDENCE_AND_CLAIM_BOUNDARIES.md` - what may be said.
6. `05_MENTOR_DEMONSTRATION_GUIDE.md` - rehearse the presentation.
7. `06_RESEARCH_STUDY_PLAN.md` - close the gaps before defending it.

Role-specific routes:

- **Mentor or examiner:** 01, then 07, then 05.
- **Student learning the domain:** 02, 03, 04, 06, 07.
- **Presenter running the application:** 01, 05, then the operational
  `../validation/MENTOR_DEMONSTRATION_RUNBOOK.md`.
- **Reviewer checking a screen's wording:** `OCEANX_SCREEN_EXPLANATION_MAP.md`,
  then `OCEANX_BEGINNER_GUIDE.md` for the terms.

## 3. Governance facts to keep fixed

| Fact | Value |
|---|---|
| Overall scientific status | `INCONCLUSIVE` |
| Calibration | `CALIBRATION_NOT_ACCEPTED` |
| Scientific validation | `SCIENTIFICALLY_VALIDATED = 0` |
| Reported provisional RSI | `0.5995581764290283` (mean of the four specified scores, SDR-010) |
| Withdrawn RSI value | `0.5959143907173985` (no traceable origin, SDR-010) |
| Equivalence margin | `±0.010 °C/yr`, exploratory (SDR-011) |
| Primary trend estimate | `+0.0575 °C/yr` with the semiannual cycle; statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags; preferred specification) |
| Fully executable representation dimensions | 5 of 7 |
| Temporal window | Fully executable within limits: daily cadence only, more than one calendar month, and a span of at least 365.25 days |
| Depth regime | Partial; descriptive ingestion/QC/binning, inference unsupported |
| Source composition | Partial; independence checks, feasibility assessments, and API routes operational; no comparison executes end-to-end (sources insufficient or non-independent) |

Distinctions that must survive every explanation: `UNSUPPORTED` is not
`INCONCLUSIVE`; `INCONCLUSIVE` is not stability; a failed or ineligible run is not
evidence of instability; catalogue availability is not ingestion; surface-only
OISST cannot establish depth stability; software tests are not scientific
validation. The reported RSI is near its ceiling of about 0.60 for this design,
so it is not evidence of moderate stability.

## 4. Authority and maintenance

- The application's educational wording is generated from
  `frontend/src/education/glossary.ts` and `screenExplanations.ts`; edit those,
  not the generated guides, and regenerate.
- The five files in `source-material/` are immutable. Do not edit or reformat
  them; add a new annotated document instead.
- The numbered guides are restored study material. If one is corrected, record
  the correction and its evidence in
  `../validation/OCEANX_DOCUMENTATION_INTEGRATION.md` or a later validation
  report; do not silently change a claim.
- 18 December 2026: the RSI value, margin and trend wording in these guides was
  corrected to match SDR-010 to SDR-012 in
  `../FINAL_SPRINT/SCIENTIFIC_DECISIONS.md`, which records the evidence.
- A statement belongs in these guides only at its true evidence layer: proposal,
  implemented capability, or empirical demonstration.
