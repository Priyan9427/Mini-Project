# OceanX — Beginner Research Guide

This guide teaches the ideas behind the project in plain language. It does not replace the formal research method.

## 1. Why ocean data are complicated
The ocean is too large and varied to observe in one way. Different instruments observe different places, depths and times.

- A satellite can observe broad surface conditions.
- An ARGO profiling float can collect measurements at different depths as it moves through the ocean.
- A fixed marine sensor observes a more limited location.
- Historical datasets provide records collected over earlier periods.

These sources do not automatically describe exactly the same thing. Their coverage, timing, depth and measurement characteristics differ.

## 2. What is a representation?
A representation is the way we arrange observations before analysing them.

Imagine having temperature observations from a large ocean region:
- We could group them into small geographic squares.
- We could group them into larger squares.
- We could calculate daily averages or monthly averages.
- We could use a denser or sparser sample.

The underlying observations may be related, but the way we group or select them can affect the pattern we see.

## 3. What is the research problem?
A scientific relationship might look strong in one arrangement of the data but weaker or different in another. If we only inspect the first result, we may miss that sensitivity.

OceanX asks whether the finding survives a set of reasonable, controlled ways of representing the evidence.

## 4. What does “controlled” mean?
We try to change the representation being tested while keeping the core analysis and comparison rules consistent. This makes it easier to associate a result change with the representation choice being examined.

A comparison is only meaningful if the alternative configuration is scientifically defensible and still answers the same research question.

## 5. What is a baseline?
The baseline is the reference result produced by the original or designated starting configuration. Other configurations are compared with it.

The baseline is not automatically the truth. It is the reference point for the stability test.

## 6. What can happen to a finding?
Across alternative configurations, a finding may:
- Remain consistent.
- Become weaker.
- Disappear.
- Reverse direction.
- Support a different explanation.
- Be impossible to assess because the alternative is unsupported or ineligible.

These outcomes must not be collapsed into one generic “good/bad” score.

## 7. What is attribution?
Attribution asks which changed representation dimension is associated with an observed change. For example, if changing the spatial grouping is the controlled difference and the result changes, the change may be associated with spatial representation.

This is not automatically causal proof. It is an explanation tied to the controlled comparison that was performed.

## 8. What is a stability profile?
Instead of returning only one number, the proposed system organizes the outcome across the dimensions tested. It helps a researcher see where the finding was consistent and where it was sensitive.

The profile is only as broad as the tested configurations and supported dimensions.

## 9. What is replay?
Replay means retaining a traceable path through the investigation:
observations → preparation → representation → analysis → finding → comparison → stability assessment.

This makes it possible to inspect how the result was produced.

## 10. Important distinctions
- **Instability is not the same as measurement error.** The project studies how conclusions vary under representation choices.
- **Inconclusive is not stable.** It means the available evidence does not establish a stability or instability conclusion.
- **Unsupported is not inconclusive.** Unsupported means the system cannot perform that test under the current capability.
- **A failed run is not scientific evidence of instability.**
- **A data catalogue is not proof that data were ingested.**
- **A surface-temperature dataset cannot establish depth stability.**
- **A stability result is not an absolute guarantee across every possible representation.**

## 11. How to explain OceanX to a mentor
“OceanX starts with an ocean-data finding and then checks whether that finding changes when we represent the same evidence in different reasonable ways. It repeats the analysis under controlled configurations, compares the results and records which representation changes are associated with differences. This helps researchers see whether a finding is sensitive to how the evidence was prepared. The conclusion applies only to the configurations actually tested.”

## 12. What the current prototype does not establish
The project proposal describes a broad multisource workflow. The current prototype has narrower verified capabilities. In particular, do not claim empirical ARGO/RAMA/BOBOA ingestion, depth stability, complete source-composition testing or scientific validation unless separate evidence establishes them.
