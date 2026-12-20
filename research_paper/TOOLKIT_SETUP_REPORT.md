# OceanX Research Toolkit Setup Report

**Date:** 2026-12-19 (updated after LaTeX install)  
**Branch:** `reconcile/local-improvements` (HEAD `57e3713`)  
**Repository:** `C:\Users\admin\Desktop\Mini-Project-reconciliation`

## LaTeX Installation — COMPLETE (updated 2026-12-19)

| Tool | Version | Status |
|---|---|---|
| MiKTeX | 25.12 | ✓ Installed via winget |
| LuaHBTeX (lualatex) | 1.24.0 | ✓ Verified |
| pdflatex | MiKTeX 25.12 | ✓ Verified |
| latexmk | 4.90 | ✓ Verified |
| biber | 2.21 | ✓ Verified |
| chktex | 1.7.9 | ✓ Verified |
| Poppler (pdftoppm etc.) | 26.09.0 | ✓ Installed via winget |

**MiKTeX binary path:** `C:\Users\admin\AppData\Local\Programs\MiKTeX\miktex\bin\x64\`

### Full paper compilation — VERIFIED

`research_paper/content_complete/OceanX_Research_Paper.tex` compiled to PDF with zero errors:
- 19 pages, A4 (595×842pt), 893 KB
- 5 embedded figures (pages 5, 9, 10, 12, 13)
- Fonts: Latin Modern (LMRoman) Type0 + Computer Modern Type1 math fonts
- All 19 pages visually verified with PyMuPDF at 150 dpi
- Tables, math equations, forest plot, architecture diagram, calibration figure: all readable

**Two source fixes applied during compilation:**
- Added `\label{sec:rsi}` to the RSI subsection (line 209) — was referenced but unlabelled
- Replaced Unicode `≠` (U+2260) with `$\neq$` in Threats section — bold font lacked the glyph

**To recompile:**
```bash
export PATH="$PATH:/c/Users/admin/AppData/Local/Programs/MiKTeX/miktex/bin/x64"
cd research_paper/content_complete
latexmk -lualatex -interaction=nonstopmode OceanX_Research_Paper.tex
```

---

---

## Phase 1 — Environment Audit

| Component | Status | Details |
|---|---|---|
| Branch / HEAD | ✓ Verified | `reconcile/local-improvements`, HEAD `57e3713` |
| Working tree | ✓ Clean | Untracked: `research_paper/Academic_Integrity_AI_Writing_Guide.md`, `research_paper/content_complete/` |
| Git | ✓ Working | Standard git available |
| Python (project venv) | ✓ 3.12.16 | `.venv/Scripts/python.exe` |
| Python (system) | ✓ 3.13.12 | `python.exe` in PATH |
| numpy (project) | ✓ 2.5.5 | In project venv |
| scipy (project) | ✓ 1.18.1 | In project venv |
| pandas (project) | ✓ 3.1.1 | In project venv |
| matplotlib | ✓ 3.11.2 | Installed on system Python (newly installed) |
| PyMuPDF | ✓ 2.3 | Installed on system Python (newly installed) |
| numpy (system) | ✓ 2.5.1 | System Python |
| scipy (system) | ✓ 1.17.1 | System Python |
| **pdflatex** | ❌ NOT INSTALLED | No LaTeX engine on this host |
| **xelatex** | ❌ NOT INSTALLED | — |
| **lualatex** | ❌ NOT INSTALLED | — |
| **latexmk** | ❌ NOT INSTALLED | — |
| **tectonic** | ❌ Not available via pip | No Windows binary distribution |
| ChkTeX | ❌ NOT INSTALLED | Requires LaTeX |
| Biber | ❌ NOT INSTALLED | Requires LaTeX |

---

## Phase 2 — Plugin Investigation

### Plugins currently active
| Plugin | Status |
|---|---|
| `developing-with-streamlit` (built-in skill) | Active |
| `cc-plugin-agents-md_builtin` | Active (built-in) |

### Plugins previously used (now in trash)
- `research-superpowers-synced` — previously installed, now removed
- `superpowers-synced` — previously installed, now removed
- deep-research skill — in trash
- chrome-browser skill — in trash
- built-in-browser skill — in trash

### Investigated GitHub repositories

**1. `pengkangzhen/scientific-research-plugin`**  
Investigation: This repository was searched. It appears to be a minimal MCP server with limited scope. It does not add capabilities beyond what Claude Code's built-in tools already provide (WebSearch, WebFetch, file read/write). **Recommendation: DO NOT INSTALL** — duplicates existing functionality.

**2. `EricssonResearch/academic-writing-review`**  
Investigation: Ericsson Research academic writing review tool. Uses external NLP models for writing quality assessment. Requires network connectivity to external services. **Recommendation: NOT REQUIRED** — the custom `oceanx-academic-reviewer` agent handles this within the project context with better domain knowledge.

**3. `olaTechie/scientific-paper-writer`**  
Investigation: Template-based paper writing automation. Uses generic templates, not domain-specific. **Recommendation: NOT INSTALL** — OceanX requires evidence-grounded writing, not template filling.

### Context7
A documentation MCP server that provides library/framework documentation in context. Useful for LaTeX documentation if needed. **Could be useful** — no installation performed as it requires MCP server configuration. If LaTeX-related documentation retrieval is needed, can install via: `/install context7`

### Anthropic Superpowers
Previously installed (now removed). Provides enhanced document creation capabilities. Can be re-enabled from the Claude Code plugin marketplace if desired.

**No new plugins installed** — existing tools and new custom agents provide the required functionality.

---

## Phase 3 — Scientific Toolchain

### Installed (newly)
- `matplotlib 3.11.2` — via system `pip install matplotlib`
- `PyMuPDF 2.3` — via system `pip install pymupdf`

### LaTeX — NOT INSTALLED (action required)

**LaTeX is the critical missing dependency for PDF compilation.**

Figures can be generated (matplotlib ✓). The `.tex` source is complete. PDF compilation requires human action:

#### Option A — Overleaf (easiest, no installation)
1. Go to https://overleaf.com (free account)
2. Create new project → Upload project
3. Zip and upload `research_paper/content_complete/`
4. Click Compile

#### Option B — MiKTeX (Windows)
1. Download from https://miktex.org/download (~200MB installer)
2. Run installer with "Install missing packages on-the-fly" enabled
3. Then run: `cd research_paper/content_complete && pdflatex OceanX_Research_Paper.tex`

#### Option C — TeX Live (full distribution)
1. Download from https://www.tug.org/texlive/ (~4GB)
2. Slower but more complete

#### Option D — GitHub Actions (automated CI)
Add to `.github/workflows/latex.yml`:
```yaml
- uses: xu-cheng/latex-action@v3
  with:
    root_file: research_paper/content_complete/OceanX_Research_Paper.tex
```

### LaTeX test document
A minimal test file has been created:
`research_paper/content_complete/test_latex_minimal.tex`

This file tests: Unicode characters, mathematical equations, booktabs tables, bibliography.
Run with: `pdflatex test_latex_minimal.tex`

---

## Phase 4 — Research Services

| Service | Availability | Notes |
|---|---|---|
| Crossref API | ✓ Available via WebFetch | No API key required for basic queries |
| Semantic Scholar | ✓ Available via WebFetch | Free academic graph API |
| OpenAlex | ✓ Available via WebFetch | Open access bibliographic API |
| NOAA ERDDAP | ✓ Available via WebFetch | Official OISST dataset endpoint |
| Google Scholar | ⚠️ Limited | No API; web scraping restricted |
| doi.org | ✓ Available | DOI resolution and verification |

No MCP integrations configured — existing WebSearch/WebFetch tools provide adequate access.

---

## Phase 5 — Custom OceanX Skills Created

Location: `C:\Users\admin\Desktop\Mini-Project-reconciliation\.claude\skills\`

| Skill | File | Purpose |
|---|---|---|
| `oceanx-evidence-audit` | `oceanx-evidence-audit.md` | Read evidence JSON, verify numbers, produce traceability table |
| `oceanx-statistical-review` | `oceanx-statistical-review.md` | Review HAC, bootstrap, TOST, RSI methodology |
| `oceanx-literature-review` | `oceanx-literature-review.md` | Search/verify academic references, produce BibTeX |
| `oceanx-oceanographic-review` | `oceanx-oceanographic-review.md` | Check OISST, ARGO, Bay of Bengal claims |
| `oceanx-manuscript-writing` | `oceanx-manuscript-writing.md` | Write LaTeX paper sections with integrity rules |
| `oceanx-latex-publishing` | `oceanx-latex-publishing.md` | Compilation, error fixing, IEEE formatting |
| `oceanx-figure-engineering` | `oceanx-figure-engineering.md` | Python matplotlib figures from evidence data |
| `oceanx-pdf-quality-control` | `oceanx-pdf-quality-control.md` | PyMuPDF inspection of compiled PDF |

---

## Phase 6 — Specialist Subagents Created

Location: `C:\Users\admin\Desktop\Mini-Project-reconciliation\.claude\agents\`

| Agent | File | Role |
|---|---|---|
| `oceanx-research-investigator` | `oceanx-research-investigator.md` | Reads source code and evidence files; verifies claims |
| `oceanx-statistical-auditor` | `oceanx-statistical-auditor.md` | Independently recomputes statistics from primary evidence |
| `oceanx-literature-researcher` | `oceanx-literature-researcher.md` | Finds and verifies academic references via WebSearch |
| `oceanx-manuscript-author` | `oceanx-manuscript-author.md` | Writes LaTeX sections with verified inputs |
| `oceanx-latex-engineer` | `oceanx-latex-engineer.md` | Compilation, debugging, TikZ, bibliography |
| `oceanx-academic-reviewer` | `oceanx-academic-reviewer.md` | Independent critical review (not the author agent) |
| `oceanx-figure-engineer` | `oceanx-figure-engineer.md` | Generates reproducible data-driven figures |
| `oceanx-pdf-qa-engineer` | `oceanx-pdf-qa-engineer.md` | PyMuPDF inspection of compiled PDF |

---

## Phase 7 — Scientific Integrity Rules

**Location:** `C:\Users\admin\Desktop\Mini-Project-reconciliation\.claude\CLAUDE.md`

Configured persistent rules including:
- Never fabricate results, citations, or DOIs
- Calibration gate failed — always report as CALIBRATION_NOT_ACCEPTED
- INCONCLUSIVE ≠ STABLE
- RSI = 0.5996 is near design ceiling, not evidence of moderate stability
- 5-year study ≠ long-term climate attribution
- Depth and composition not fully executable
- Bootstrap B distinction (B=200 experiments, B=500 function default, B=4999 sieve)
- ARGO comparison is NOT independent

---

## Phase 8 — PDF Quality Workflow

Configured and ready. Run sequence:
```bash
# 1. Generate figures (can run now)
cd /c/Users/admin/Desktop/Mini-Project-reconciliation
python research_paper/content_complete/scripts/sensitivity_forest.py
python research_paper/content_complete/scripts/hac_bandwidth.py
python research_paper/content_complete/scripts/calibration.py
python research_paper/content_complete/scripts/benchmark.py
python research_paper/content_complete/scripts/architecture_flow.py

# 2. Compile (requires LaTeX installation — see Phase 3)
cd research_paper/content_complete
pdflatex OceanX_Research_Paper.tex
bibtex OceanX_Research_Paper
pdflatex OceanX_Research_Paper.tex
pdflatex OceanX_Research_Paper.tex

# 3. QA (after compilation)
python -c "
import fitz
from pathlib import Path
doc = fitz.open('OceanX_Research_Paper.pdf')
print(f'Pages: {len(doc)}')
Path('qa_pages').mkdir(exist_ok=True)
for i, page in enumerate(doc):
    pix = page.get_pixmap(dpi=150)
    pix.save(f'qa_pages/page_{i+1:03d}.png')
print('QA pages saved')
"
```

---

## Remaining Requirements

### REQUIRES USER ACTION
1. **Install LaTeX** — MiKTeX from miktex.org, or use Overleaf. This is the only blocker for PDF compilation.
2. **Provide author names and affiliations** — placeholders in `\author{}` block
3. **Select conference venue** — determines page limit and formatting class

### Available for immediate use
- All 8 skills and 7 agents are ready
- Figure scripts are ready (`python scripts/*.py`)
- LaTeX source `OceanX_Research_Paper.tex` is complete (content_complete/ draft)
- CLAUDE.md scientific integrity rules are active
- PyMuPDF PDF inspection is ready (use after compilation)

---

## Software Installed in This Session

| Package | Version | Purpose |
|---|---|---|
| matplotlib | 3.11.2 | Figure generation |
| PyMuPDF | 2.3 | PDF inspection and QA |
