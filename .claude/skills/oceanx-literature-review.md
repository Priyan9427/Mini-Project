---
name: oceanx-literature-review
description: Searches for and verifies academic literature relevant to OceanX. Uses web search to find actual papers, verify DOIs, and extract accurate bibliographic information. Produces verified BibTeX entries.
---

# OceanX Literature Review Skill

## Trigger conditions
Use when:
- Adding new references to the paper
- Verifying an existing citation's accuracy
- Searching for related work on a specific topic
- Producing the final references.bib file

## Search strategy

### Priority 1 — Required citations
1. NOAA OISST v2.1 (Huang et al., 2021)
2. NOAA OISST v2.0 (Reynolds et al., 2007)
3. Newey-West HAC (Newey & West, 1987)
4. HAC bandwidth selection (Andrews, 1991)
5. Moving block bootstrap (Künsch, 1989)
6. Politis-White block length (Patton, Politis & White, 2009)
7. Multiverse analysis (Steegen et al., 2016)
8. Specification curve (Simonsohn et al., 2020)
9. TOST equivalence testing (Lakens, 2017)

### Priority 2 — Contextual references
- Bay of Bengal SST variability and trends
- Indian Ocean warming literature
- ARGO float program (Riser et al., 2016 or Roemmich et al., 2009)
- GCOS SST stability requirements

## Verification workflow
For each paper:
1. WebSearch for title + first author + year
2. Find DOI from Crossref (crossref.org/works?query=...)
3. Verify DOI resolves to the correct paper (doi.org/DOI)
4. Extract exact title, journal, volume, pages, year
5. Write BibTeX entry

## BibTeX format
```bibtex
@article{key,
  author    = {Last, F. and Last2, F2.},
  title     = {Exact Title From Paper},
  journal   = {Journal of ...},
  year      = {YEAR},
  volume    = {NN},
  number    = {N},
  pages     = {NNN--NNN},
  doi       = {10.XXXX/XXXXX},
}
```

## Rules
- Never invent a DOI
- If DOI cannot be verified, add `% VERIFY DOI` comment
- If paper cannot be found, return `% CITATION NOT VERIFIED: [description]`
- Do not cite papers that do not support the stated claim

## Output
Verified .bib entries + a list of unverifiable citations needing manual checking.
