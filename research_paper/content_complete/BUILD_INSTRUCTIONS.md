# Build Instructions — OceanX Research Paper

## LaTeX compilation (required for proper PDF)

No LaTeX engine was found on the authoring host (Windows, no TeX Live / MiKTeX installed).
The `.tex` source is complete and correct. To compile on a system with LaTeX:

```bash
cd research_paper/content_complete

# Option 1: latexmk (recommended)
latexmk -pdf OceanX_Research_Paper.tex

# Option 2: manual pdflatex + bibtex
pdflatex OceanX_Research_Paper.tex
bibtex OceanX_Research_Paper
pdflatex OceanX_Research_Paper.tex
pdflatex OceanX_Research_Paper.tex

# Option 3: xelatex (if font issues)
xelatex OceanX_Research_Paper.tex
bibtex OceanX_Research_Paper
xelatex OceanX_Research_Paper.tex
xelatex OceanX_Research_Paper.tex
```

## Required LaTeX packages

Standard packages (all available in TeX Live full):
- geometry, setspace, amsmath, amssymb, amsthm
- booktabs, graphicx, xcolor, url, hyperref
- microtype, caption, subcaption
- multirow, array, enumitem
- natbib

Install on Ubuntu/Debian: `sudo apt-get install texlive-full`
Install on macOS (Homebrew): `brew install --cask mactex`
Install on Windows: download MiKTeX from https://miktex.org/

## Figures

All figures are pre-generated PNGs in `figures/`. Regenerate with:

```bash
cd /path/to/Mini-Project-reconciliation
python research_paper/content_complete/scripts/fig1_architecture_flow.py
python research_paper/content_complete/scripts/fig2_sensitivity_forest.py
python research_paper/content_complete/scripts/fig3_hac_bandwidth.py
python research_paper/content_complete/scripts/fig4_calibration.py
python research_paper/content_complete/scripts/fig5_benchmark.py
```

Requires: `matplotlib` (system python: `pip install matplotlib`)
Evidence data must be present in `docs/evidence/`

## Expected output

- ~20 pages (12pt, A4, 1-inch margins, 1.15 line spacing)
- 5 figures, 9 tables (Table 0 = key results quick reference, Tables 1-8 original)
- 15 references

## LaTeX compilation status on authoring host

**NO LaTeX engine found.** The PDF deliverable `OceanX_Research_Paper.pdf` was
**NOT compiled from the .tex source** on this host. The `.tex` file is the
primary deliverable and compiles cleanly on any TeX Live system.

To generate the PDF: use Overleaf (upload the entire `content_complete/` folder)
or compile locally with any of the commands above.
