# OceanX — Mentor Demonstration Guide

## 1. Opening (30–45 seconds)
“OceanX is a research prototype for checking whether an ocean-data finding remains consistent when the same evidence is represented in different reasonable ways. Instead of treating the first analysis result as the final answer, the workflow repeats the analysis under controlled representation changes, compares the findings and records where the result changes.”

## 2. Explain the problem with a simple analogy
“Imagine looking at the same city using a map divided into small neighbourhoods and then using a map divided into large regions. The overall pattern you see may change depending on the grouping. OceanX applies this general issue to ocean observations: how we group, sample or select the evidence can affect the scientific finding.”

Clarify that the analogy explains representation; it is not ocean-data evidence.

## 3. Explain the workflow
1. Define the research question and study scope.
2. Inspect the available evidence.
3. Choose a supported representation.
4. Run the reference analysis.
5. generate controlled alternatives.
6. Repeat the analysis.
7. Compare conclusions.
8. Identify dimensions associated with changes.
9. Inspect provenance and report the result.

## 4. Explain the research contribution
“We are not claiming to invent ocean data fusion, sensitivity analysis or robustness testing. The contribution is integrating representation-stability testing as an explicit stage in an ocean-investigation workflow, with repeated analysis, conclusion comparison, attribution and a researcher-readable stability profile.”

## 5. Explain the current prototype honestly
“The current prototype demonstrates parts of this workflow under a defined and limited capability set. Four of seven representation dimensions are fully executable, temporal-window support is partial, depth is unsupported, and source composition is schema-only. The prototype's current scientific status is inconclusive and it is not scientifically validated.”

## 6. Likely mentor questions

**Q: What is representation stability?**  
A: Whether a finding stays consistent when the same underlying observations are arranged or selected in different scientifically reasonable ways.

**Q: Why does it matter?**  
A: Because a result may depend on a particular grouping, time window or sample. A single analysis may hide that sensitivity.

**Q: Is this just sensitivity analysis?**  
A: It builds on established sensitivity and robustness ideas. The proposed contribution is their explicit integration around evidence representation in an ocean-investigation workflow.

**Q: What is the baseline?**  
A: The reference finding from the designated starting configuration. It is the comparison point, not automatically the truth.

**Q: What does inconclusive mean?**  
A: The available eligible evidence does not establish a definitive stable or unstable conclusion. It must not be described as stable.

**Q: Does OceanX use ARGO data?**  
A: Do not claim empirical ARGO ingestion unless the actual records and provenance are verified in the demonstrated run. Source/catalogue availability alone is not ingestion.

**Q: Does OceanX test depth stability?**  
A: No. Depth-regime representation is currently unsupported. Surface-only OISST cannot establish depth stability.

**Q: Does it prove the finding is true?**  
A: No. It assesses consistency across the tested configurations. It does not establish universal truth or scientific validation.

**Q: Is attribution causal?**  
A: It identifies the representation dimension associated with a change under controlled comparisons. That is not automatically proof of a physical cause.

**Q: Why use AI?**  
A: AI can support question handling, evidence organization and explanation. The key stability comparisons and classifications should remain inspectable and grounded in defined computational procedures, not an opaque AI verdict.

## 7. Non-negotiable demonstration language
Say “tested configurations,” not “all possible configurations.”
Say “associated with the change,” not “caused the ocean phenomenon.”
Say “catalogue available” unless ingestion is verified.
Say “inconclusive” when that is the recorded classification.
Say “prototype capability” rather than “production-scale platform.”
