---
name: oceanx-manuscript-writing
description: Writes sections of the OceanX research paper. Requires verified evidence audit as input. Applies strict scientific integrity rules. Produces LaTeX source for specific sections.
---

# OceanX Manuscript Writing Skill

## Trigger conditions
Use when writing or rewriting any section of the paper after the evidence audit is complete.

## Pre-writing requirements (must have before starting)
- [ ] Evidence audit completed (EVIDENCE_TRACEABILITY.md exists and is current)
- [ ] Key numerical values verified from JSON files
- [ ] Citations verified in references.bib
- [ ] Figure scripts run successfully

## Section writing guidelines

### Abstract
- 200–250 words maximum
- Include: problem, method, dataset, 4 key results (3 STABLE, 18 INCONCLUSIVE, RSI=0.5996, calibration FAILED)
- End with honest limitation (5-year window, bandwidth-sensitive, INCONCLUSIVE overall)
- NO unsupported claims about novelty

### Introduction
- State the representation-sensitivity problem clearly
- Cite multiverse/specification-curve literature as prior work
- State OceanX's specific contribution (operational framework, honest uncertainty reporting)
- Do NOT claim "first ever" without citation support

### Methodology (HAC section)
- Write exact bandwidth formula with LaTeX equation
- Note explicitly: "floor of 7 lags is an OceanX implementation detail not from Newey \& West (1987)"
- State that p=0.0015 applies ONLY at the 8-lag default
- Include Table showing p-values at all tested bandwidths

### Results
- Use "\num{3}" for numbers in text (or spell out "three of 22")
- State explicitly: "three comparisons were STABLE (spatial resolution at 0.5° and 1.0°, and one geographic subdomain comparison — the last changes the estimand)"
- Do NOT omit the subdomain estimand caveat

### Limitations section
- Must include: 5-year window, single region, exploratory margin, failed calibration, partial dimensions, synthetic benchmark caveat, independent SE assumption

## Prohibited phrases
- "our method achieves X% accuracy" without stating: synthetic, single-factor, decided cases only
- "the warming trend is established" or similar
- "stable" referring to the overall system (overall = INCONCLUSIVE)
- "RSI of 0.60 indicates moderate stability"

## Output
LaTeX source for the specified section, ready to integrate into OceanX_Research_Paper.tex.
