---
name: oceanx-latex-publishing
description: Handles LaTeX production for the OceanX paper — compilation, error resolution, formatting, and PDF generation. Provides exact commands and troubleshooting guidance.
---

# OceanX LaTeX Publishing Skill

## Trigger conditions
Use when:
- Compiling the paper for the first time
- Fixing LaTeX compilation errors
- Formatting equations, tables, or figures
- Preparing for IEEE conference submission

## LaTeX status on this host
**NO LaTeX engine installed.** Must use one of these alternatives:
1. **Overleaf** (recommended): overleaf.com — upload the content_complete/ directory
2. **Install MiKTeX**: https://miktex.org/download (Windows installer, ~200MB)
3. **Install TeX Live**: https://www.tug.org/texlive/ (full distribution, ~4GB)
4. **GitHub Actions**: add LaTeX to CI pipeline

## Document class and packages
Current paper uses:
```latex
\documentclass[12pt,a4paper]{article}
\usepackage{geometry}      % margins
\usepackage{amsmath,amssymb}  % math
\usepackage{booktabs}      % professional tables
\usepackage{graphicx}      % figures
\usepackage{hyperref}      % links
\usepackage{natbib}        % citations
\usepackage{microtype}     % typography
```

## Compilation sequence
```bash
# First run (builds aux files)
pdflatex -interaction=nonstopmode OceanX_Research_Paper.tex

# Bibliography
bibtex OceanX_Research_Paper

# Second and third run (resolves cross-references)
pdflatex -interaction=nonstopmode OceanX_Research_Paper.tex
pdflatex -interaction=nonstopmode OceanX_Research_Paper.tex
```

## Common error fixes
- `Undefined control sequence \num`: add `\usepackage{siunitx}`
- `Overfull \hbox`: use `\sloppy` or reword the paragraph
- `Citation undefined`: check BibTeX key matches references.bib
- `Label undefined`: compile twice after adding new \label
- Missing package: MiKTeX installs on demand; TeX Live needs `tlmgr install PACKAGE`

## IEEE conference formatting
When ready for IEEE submission:
1. Download IEEEtran from https://www.ieee.org/conferences/publishing/templates.html
2. Change `\documentclass[12pt,a4paper]{article}` to `\documentclass[conference]{IEEEtran}`
3. Remove custom geometry/spacing
4. Adjust column count and margins per conference requirements

## File structure
```
research_paper/content_complete/
├── OceanX_Research_Paper.tex   ← main source
├── references.bib              ← bibliography
├── figures/                    ← PNG/PDF figures
└── BUILD_INSTRUCTIONS.md       ← exact commands
```
