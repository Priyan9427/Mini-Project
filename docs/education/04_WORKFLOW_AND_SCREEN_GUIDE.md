# OceanX — Workflow and Screen Guide

This guide explains the scientific journey at a beginner level. The actual 13-step workflow remains authoritative; groupings below are for understanding, not a replacement for workflow routing.

## Stage A — Understand the research

### Step 1: Project framing
**What:** Define the ocean topic, region and research context.
**Why:** A scientific analysis needs a clearly bounded question.
**Remember:** The study domain is the part of the ocean and/or period being investigated.
**Do not infer:** A selected region does not prove data coverage or ingestion.

### Step 2: Research question
**What:** State the relationship or phenomenon to investigate.
**Why:** Alternative representations must still address the same question.
**Remember:** If the question changes between runs, comparison may no longer be valid.

## Stage B — Explore the evidence

### Step 3: Dataset exploration
**What:** Inspect the available dataset information and coverage.
**Why:** You need to know what evidence exists before analysing it.
**Remember:** A catalogue entry is not proof that records have been downloaded, ingested or used.

### Multisource workspace
**What:** Inspect source/catalogue information and any available ingested evidence.
**Why:** Different observing systems measure different parts of the ocean.
**Remember:** Do not claim empirical ARGO/RAMA/BOBOA integration without verified records and provenance.

## Stage C — Prepare and run the analysis

### Step 4: Representation configuration
**What:** Choose a supported way to arrange or select the observations.
**Why:** The project tests whether a finding depends on these choices.
**Remember:** A configuration option is not necessarily an executable capability.

### Step 5: Execution
**What:** Run the analysis with the selected configuration.
**Why:** This produces a result that can be compared with alternatives.
**Remember:** Execution success is a software/run status, not scientific validation.

### Step 6: Representation review
**What:** Inspect the generated alternatives and their comparison context.
**Why:** Understand exactly what changed between the reference and alternatives.
**Remember:** Only valid, eligible alternatives can contribute scientific evidence.

## Stage D — Understand the results

### Step 7: Stability analysis
**What:** Compare findings across supported alternative representations.
**Why:** Determine whether the finding remains consistent under the tested changes.
**Remember:** `INCONCLUSIVE` is not stable; `UNSUPPORTED` is not inconclusive; failed runs are not instability evidence.

### Steps 8–9: Attribution and attribution review
**What:** Examine which representation dimension is associated with a detected change.
**Why:** A useful robustness assessment should explain where sensitivity appears.
**Remember:** Attribution identifies association within controlled tests; do not overstate it as causal proof.

### Step 12: Interpretation
**What:** Read the evidence and its limitations together.
**Why:** A result must be interpreted in the context of its tested configurations and assumptions.
**Remember:** Do not claim universal robustness from a limited configuration set.

## Stage E — Trace and present the evidence

### Steps 10–11: Multisource exploration and assessment
**What:** Examine available source information and any supported source-related assessment.
**Why:** Findings can depend on which observations are included.
**Remember:** Source composition is `PARTIALLY_IMPLEMENTED`: independence checks, feasibility assessments, and API routes operate, but no end-to-end comparison runs — archive sources are insufficient or non-independent. Sources can be colocated descriptively, but cross-sensor trend/TOST/stability inference and source-removal trend stability are `UNSUPPORTED`. Do not claim source-removal results without verified execution evidence.

### Step 13: Provenance and reporting
**What:** Inspect where the evidence came from and how the result was produced.
**Why:** Another person should be able to trace the analysis path.
**Remember:** A replay path should connect evidence, transformations, configuration, analysis and comparison.

## Supporting workspace tools
- **Experiments:** Inspect individual execution records.
- **Configure Experiment:** Set up an analysis configuration; visible settings must not be assumed executable unless capability metadata confirms it.
- **Execution Monitor:** Inspect run progress and execution status.
- **Reports/Exports:** Present or export recorded results; exported wording must preserve the same classifications and limitations.

## Five questions to ask on every screen
1. What am I looking at?
2. Why does this step exist?
3. What does this value mean?
4. Is this reference information or a result from an actual run?
5. What does this screen not prove?
