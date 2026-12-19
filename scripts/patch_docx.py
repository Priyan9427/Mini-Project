"""
OceanX DOCX patch script – applies four revisions and scrubs stale labels.
Run from project root:  python -I scripts/patch_docx.py
"""
import sys, shutil, copy, re
from pathlib import Path
import docx
from docx import Document
from docx.oxml.ns import qn
from lxml import etree

SRC  = Path(r"research_paper/final/OceanX_IEEE.docx")
BAK  = Path(r"research_paper/final/OceanX_IEEE.docx.bak")
DEST = Path(r"research_paper/final/OceanX_IEEE.docx")

# ── helpers ───────────────────────────────────────────────────────────────────

def para_text(p):
    return "".join(r.text for r in p.runs)

def cell_text(cell):
    return "\n".join(para_text(p) for p in cell.paragraphs)

def set_para_text(p, new_text):
    """Replace all run text in paragraph; keep first-run formatting."""
    if not p.runs:
        p.add_run(new_text)
        return
    p.runs[0].text = new_text
    for r in p.runs[1:]:
        r.text = ""

def replace_in_para(p, old, new):
    full = para_text(p)
    if old in full:
        set_para_text(p, full.replace(old, new, 1))
        return True
    return False

def replace_in_cell(cell, old, new):
    for p in cell.paragraphs:
        if replace_in_para(p, old, new):
            return True
    return False

def insert_para_after(ref_para, new_text, style=None):
    """Insert a new paragraph immediately after ref_para."""
    new_p = copy.deepcopy(ref_para._element)
    # Clear all text in clone
    for r in new_p.findall('.//' + qn('w:r')):
        for t in r.findall(qn('w:t')):
            t.text = ''
    ref_para._element.addnext(new_p)
    # Set text via the Document API so we get a proper run
    new_para = ref_para._element.getnext()
    # Find the first w:r in the new element and set its text
    first_r = new_p.find('.//' + qn('w:r'))
    if first_r is not None:
        t_elem = first_r.find(qn('w:t'))
        if t_elem is None:
            t_elem = etree.SubElement(first_r, qn('w:t'))
        t_elem.text = new_text
        t_elem.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    return new_para

# ── backup ────────────────────────────────────────────────────────────────────
shutil.copy2(SRC, BAK)
print(f"Backup: {BAK}")

doc = Document(str(SRC))
changes = []

# ══════════════════════════════════════════════════════════════════════════════
# REVISION 1 – Abstract: add Model B sentence
# ══════════════════════════════════════════════════════════════════════════════
MODEL_B_SENTENCE = (
    " Under the annual-plus-semiannual specification (Model B), the trend is "
    "+0.057467 \u00b0C/year and is statistically established at all tested bandwidths "
    "(p\u2009=\u20090.02468 at 90 lags); the 0.023\u00b0C/year specification difference exceeds "
    "the exploratory PROT margin (\u00b10.010\u00b0C/year) and is itself a "
    "representation-sensitivity finding."
)
OLD_ABS_TARGET = "but its p-value is sensitive to the selected bandwidth."
NEW_ABS_TARGET = OLD_ABS_TARGET + MODEL_B_SENTENCE

for p in doc.paragraphs:
    if OLD_ABS_TARGET in para_text(p):
        if replace_in_para(p, OLD_ABS_TARGET, NEW_ABS_TARGET):
            changes.append("Rev 1 – Abstract Model B sentence inserted")
            break

# ══════════════════════════════════════════════════════════════════════════════
# REVISION 2 – Experiment table stale labels
# ══════════════════════════════════════════════════════════════════════════════
EXP_TABLE_REPLACEMENTS = {
    "90-day cadence":                        "14-day fortnightly cadence",
    "JJAS, DJF, 2022\u20132024 windows":    "2021\u20132023, 2023\u20132025, 2021\u20132024 sub-window truncations",
    "JJAS, DJF, 2022-2024 windows":         "2021\u20132023, 2023\u20132025, 2021\u20132024 sub-window truncations",
    "50%, 25%, 10% sampling":               "3-day, 5-day, 10-day interval sampling",
    "20%, 40% missing-data dropout":        "15%, 30% monsoon cloud dropout",
    "Inner, northern, eastern, coastal subdomains":
        "Jun\u2013Sep (SW monsoon), Nov\u2013Feb (NE monsoon), 80\u201384\u00b0E shelf, 85\u201390\u00b0E basin",
}

# Also fix Implementation Scope table
SCOPE_TABLE_REPLACEMENTS = {
    "Weekly, monthly, and 90-day experiments.":
        "Weekly, monthly, and 14-day fortnightly experiments.",
    "JJAS, DJF, and 2022\u20132024 examples; not arbitrary-window validation.":
        "2021\u20132023, 2023\u20132025, 2021\u20132024 sub-window truncations; not arbitrary-window validation.",
    "JJAS, DJF, and 2022-2024 examples; not arbitrary-window validation.":
        "2021\u20132023, 2023\u20132025, 2021\u20132024 sub-window truncations; not arbitrary-window validation.",
    "50%, 25%, and 10% sampling cases.":    "3-day, 5-day, and 10-day interval cases.",
    "20% and 40% dropout experiments.":    "15% and 30% monsoon dropout experiments.",
}

ALL_TABLE_REPLACEMENTS = {**EXP_TABLE_REPLACEMENTS, **SCOPE_TABLE_REPLACEMENTS}

for table in doc.tables:
    for row in table.rows:
        for cell in row.cells:
            for old, new in ALL_TABLE_REPLACEMENTS.items():
                ct = cell_text(cell)
                if old in ct:
                    replace_in_cell(cell, old, new)
                    changes.append(f"Rev 2 – table cell: '{old[:40]}' → '{new[:40]}'")

# ══════════════════════════════════════════════════════════════════════════════
# REVISION 3 – Section VI.C: replace "not traceable" paragraph
# ══════════════════════════════════════════════════════════════════════════════
OLD_VI_C = (
    "Exact Model B uncertainty values are not included here because the final "
    "evidence review did not establish a sufficiently traceable set of "
    "reference-distribution details for them."
)
NEW_VI_C = (
    "Under the annual-plus-semiannual specification (Model B), the trend estimate is "
    "+0.057467\u00b0C/year with semiannual amplitude 0.6789\u00b0C and R\u00b2\u2009=\u20090.818 "
    "(source: docs/evidence/trend_robustness/results.json). The residual lag-1 "
    "autocorrelation falls from 0.993 to 0.981; the oscillating negative autocorrelation "
    "in Model A residuals at lag-60 (\u22120.274) and lag-90 (\u22120.558) \u2014 a "
    "diagnostic of the omitted 182-day periodic component \u2014 is eliminated under "
    "Model B (lag-60: +0.173; lag-90: +0.338). Unlike Model A, Model B inference is "
    "statistically established across all tested bandwidths: m\u2009=\u20098 lags "
    "(HAC SE\u2009=\u20090.01314\u00b0C/yr, p\u2009=\u20091.3\u00d710\u207b\u2075); "
    "m\u2009=\u200930 lags (SE\u2009=\u20090.02036, p\u2009=\u20090.00482); "
    "m\u2009=\u200960 lags (SE\u2009=\u20090.02354, p\u2009=\u20090.01472); "
    "m\u2009=\u200990 lags (SE\u2009=\u20090.02556, p\u2009=\u20090.02468). "
    "The 0.023\u00b0C/year difference from Model A reflects the annual-only specification "
    "absorbing part of the semiannual cycle variation into the linear trend term; it "
    "exceeds the exploratory PROT margin (\u00b10.010\u00b0C/year) and is a "
    "representation-sensitivity finding from seasonal-model specification. "
    "Model A remains the production default for reproducibility; Model B is the "
    "preferred specification for bandwidth-robust inference. Both estimates are "
    "reported transparently."
)

for p in doc.paragraphs:
    if OLD_VI_C in para_text(p):
        set_para_text(p, NEW_VI_C)
        changes.append("Rev 3 – Model B 'not traceable' paragraph replaced")
        break

# ══════════════════════════════════════════════════════════════════════════════
# REVISION 4 – Section VI.D: add TOST power paragraph
# ══════════════════════════════════════════════════════════════════════════════
POWER_ANCHOR = (
    "INCONCLUSIVE is not a failed experiment and is not evidence of equivalence. "
    "It means the available uncertainty does not establish equivalence within the "
    "selected margin and also does not establish a meaningful difference. "
    "These outcomes are retained rather than forced into a stable/unstable decision."
)
POWER_PARA = (
    "The asymmetry between spatial and temporal outcomes follows analytically from "
    "the difference in standard errors (implemented in "
    "oceanx/oceanx_engine/analysis/power.py). The TOST equivalence power when the "
    "true difference is exactly zero is Power_STABLE(\u03b4=0, SE) = "
    "\u03a6(PROT/SE \u2212 z\u03b1) \u2212 \u03a6(\u2212PROT/SE + z\u03b1), "
    "where z\u03b1 = 1.645 at \u03b1 = 0.05. For EXP_T01 (weekly, "
    "SE_\u0394 = 0.0818\u00b0C/yr from the independent bootstrap), the 90% CI "
    "half-width is 1.645 \u00d7 0.0818 = 0.135\u00b0C/yr \u2014 13.5\u00d7 the PROT "
    "tolerance \u2014 giving Power_STABLE(\u03b4=0) \u2248 0%. The test cannot declare "
    "STABLE regardless of the true underlying difference near the PROT magnitude. "
    "By contrast, for EXP_S01 (0.5\u00b0 coarsening, SE_\u0394 \u2248 "
    "5.4\u00d710\u207b\u2075\u00b0C/yr under the paired PMBB, specific to the spatially "
    "homogeneous Bay of Bengal with 100% valid-cell coverage), "
    "Power_STABLE(\u03b4=0) \u2248 100%. The 18 INCONCLUSIVE outcomes therefore do not "
    "indicate that the tested representations are approximately equivalent; they indicate "
    "that the test has insufficient power to decide in either direction at the selected "
    "margin and five-year record length."
)

for i, p in enumerate(doc.paragraphs):
    if POWER_ANCHOR in para_text(p):
        insert_para_after(p, POWER_PARA)
        changes.append("Rev 4 – TOST power paragraph inserted after INCONCLUSIVE anchor")
        break

# ══════════════════════════════════════════════════════════════════════════════
# Save
# ══════════════════════════════════════════════════════════════════════════════
doc.save(str(DEST))
print(f"\nSaved: {DEST}")
print(f"\nChanges applied ({len(changes)}):")
for c in changes:
    print(f"  \u2713 {c}")
if len(changes) < 4:
    print(f"\n  WARNING: Expected >= 4 changes, got {len(changes)}. Check anchors.")
