"""
OceanX improvement script – adds five evidence-backed strengthening changes.
Run from project root:  python -I scripts/improve_docx.py
Evidence sources used:
  docs/evidence/margin_sensitivity/results.json
  docs/evidence/synthetic_validation/case_a.json
  docs/evidence/synthetic_validation/case_b.json
  docs/evidence/synthetic_validation/case_c.json
"""
import sys, shutil, copy, re
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from pathlib import Path
from docx import Document
from docx.oxml.ns import qn
from lxml import etree

DOCX = Path(r"research_paper/final/OceanX_IEEE_improved.docx")
BAK  = Path(r"research_paper/final/OceanX_IEEE_preimprove.docx.bak")

shutil.copy2(DOCX, BAK)
print(f"Backup -> {BAK}")

doc = Document(str(DOCX))
changes = []

# ── helpers ───────────────────────────────────────────────────────────────────
def para_text(p):
    return "".join(r.text for r in p.runs)

def set_para_text(p, text):
    if not p.runs:
        p.add_run(text)
        return
    p.runs[0].text = text
    for r in p.runs[1:]:
        r.text = ""

def replace_in_para(p, old, new):
    full = para_text(p)
    if old in full:
        set_para_text(p, full.replace(old, new, 1))
        return True
    return False

def insert_para_after(ref_para, text):
    new_el = copy.deepcopy(ref_para._element)
    # clear all text runs in the clone
    for r in new_el.findall(".//" + qn("w:r")):
        for t in r.findall(qn("w:t")):
            t.text = ""
    ref_para._element.addnext(new_el)
    # write the new text into the first run element
    first_r = new_el.find(".//" + qn("w:r"))
    if first_r is not None:
        t_el = first_r.find(qn("w:t"))
        if t_el is None:
            t_el = etree.SubElement(first_r, qn("w:t"))
        t_el.text = text
        t_el.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    return new_el

# ═══════════════════════════════════════════════════════════════════════════════
# IMPROVEMENT 1 — Rewrite Abstract to lead with contributions
# ═══════════════════════════════════════════════════════════════════════════════
OLD_ABS_START = (
    "Sea-surface temperature (SST) trend estimates depend not only on the observations "
    "but also on how those observations are represented and processed."
)
# Find the paragraph containing the abstract opening
# The DOCX abstract is one long paragraph starting with "Abstract\u2014Sea-surface..."
# We replace from the SST sentence onward but keep any run formatting

NEW_ABS_BODY = (
    "Sea-surface temperature (SST) trend estimates are sensitive to analytical choices "
    "\u2014 spatial resolution, temporal cadence, observation window, sampling density, "
    "and geographic domain \u2014 that are rarely examined systematically. This paper "
    "presents OceanX, a framework that makes these choices explicit, reruns a controlled "
    "harmonic trend-analysis under each alternative, and classifies resulting differences "
    "using TOST equivalence testing with Newey\u2013West HAC uncertainty and paired "
    "moving-block bootstrap covariance. "
    "Applied to 1,826 daily NOAA OISST v2.1 observations over the Bay of Bengal "
    "(2021\u20132025), OceanX evaluated 22 sensitivity experiments. Principal findings: "
    "(i) the 3\u2009STABLE / 18\u2009INCONCLUSIVE classification pattern is identical "
    "for any PROT between 0.001 and 0.020\u00b0C/yr (a 20\u00d7 range), confirming "
    "results are margin-robust; (ii) TOST equivalence power is quantifiably "
    "asymmetric\u2014 paired same-cadence spatial comparisons achieve \u224895\u2013"
    "100% power (SE\u2009\u2248\u20095.4\u00d710\u207b\u2075\u00b0C/yr) while "
    "cross-cadence temporal comparisons have \u22480% power (SE\u2009\u2248\u2009"
    "0.082\u00b0C/yr) at five years; (iii) on 20 synthetic source-composition "
    "instability scenarios, the framework achieves 100% detection (UNSTABLE rate "
    "1.0\u00b10.0); (iv) the annual\u002bsemiannual specification (Model\u00a0B, "
    "+0.057467\u00b0C/yr) differs from the annual-only baseline (Model\u00a0A, "
    "+0.080738\u00b0C/yr) by 0.023\u00b0C/yr\u2014exceeding the exploratory "
    "PROT margin. A separate 1,204-decision benchmark achieves 97.34% accuracy "
    "with false-stable rate 0.46% (3/655). "
    "The calibration gate was not accepted (1.507%\u2009>\u20091.5% ceiling), and "
    "depth and source-composition dimensions remain partially implemented. "
    "OceanX is therefore presented as an auditable sensitivity-analysis workflow "
    "with transparent governance, not as a scientifically validated system. The "
    "five-year, single-region pilot does not support long-term climate attribution."
)

for p in doc.paragraphs:
    t = para_text(p)
    if OLD_ABS_START in t:
        # Preserve the "Abstract\u2014" prefix if present
        prefix = ""
        if t.startswith("Abstract"):
            prefix = t[:t.index(OLD_ABS_START)]
        set_para_text(p, prefix + NEW_ABS_BODY)
        changes.append("Improvement 1 – Abstract rewritten to lead with contributions")
        break

# ═══════════════════════════════════════════════════════════════════════════════
# IMPROVEMENT 2 — Add Contributions paragraph at end of Introduction
# ═══════════════════════════════════════════════════════════════════════════════
CONTRIB_ANCHOR = (
    "Its purpose is to organize selected transformations into explicit experiments, "
    "compare trend estimates using a practical equivalence framework, and preserve "
    "the evidence needed to inspect the comparisons."
)
CONTRIB_PARA = (
    "The principal contributions of this paper are: (i) an integrated TOST-based "
    "representation stability workflow combining HAC uncertainty estimation, paired "
    "moving-block bootstrap covariance, and physical admissibility gating; "
    "(ii) a quantified TOST equivalence power analysis demonstrating a structural "
    "power asymmetry between paired same-cadence spatial comparisons (\u224895\u2013"
    "100% equivalence power) and cross-cadence temporal comparisons (\u22480% power "
    "at five years); (iii) evidence that the classification pattern is margin-robust "
    "across a 20\u00d7 range of PROT (0.001\u20130.020\u00b0C/yr); (iv) 100% "
    "detection of source-composition instability on 20 controlled synthetic scenarios "
    "with correct attribution; and (v) transparent disclosure of all governance "
    "limitations, including the unexploited depth and source-composition dimensions "
    "and the unaccepted calibration gate."
)
for i, p in enumerate(doc.paragraphs):
    if CONTRIB_ANCHOR in para_text(p):
        insert_para_after(p, CONTRIB_PARA)
        changes.append("Improvement 2 – Contributions paragraph inserted after Intro OceanX purpose sentence")
        break

# ═══════════════════════════════════════════════════════════════════════════════
# IMPROVEMENT 3 — Add margin robustness paragraph after power paragraph
# ═══════════════════════════════════════════════════════════════════════════════
MARGIN_ANCHOR = (
    "The 18 INCONCLUSIVE outcomes therefore do not indicate that the tested "
    "representations are approximately equivalent; they indicate that the test has "
    "insufficient power to decide in either direction at the selected margin and "
    "five-year record length."
)
MARGIN_PARA = (
    "Classification robustness to margin choice. "
    "The 3\u2009STABLE\u2009/\u200918\u2009INCONCLUSIVE\u2009/\u20090\u2009UNSTABLE "
    "pattern is identical for every tested PROT value from 0.001 to 0.020\u00b0C/yr "
    "(source: docs/evidence/margin_sensitivity/results.json). No experiment "
    "becomes UNSTABLE at any tested margin. Only above PROT\u2009=\u20090.030\u00b0C/yr "
    "do two additional experiments (EXP_INT03 and EXP_SUB04) join the STABLE group, "
    "reflecting that their trend differences are genuinely very small but slightly "
    "above 0.020\u00b0C/yr. The practical consequence is that the STABLE "
    "classifications reported here would survive any equivalence margin from "
    "0.001 to 0.020\u00b0C/yr, and the INCONCLUSIVE dominance is not an artefact "
    "of the particular PROT\u2009=\u20090.010\u00b0C/yr choice. This addresses the "
    "concern that an exploratory margin might artificially determine outcomes: within "
    "the range of scientifically plausible margins, the classification pattern is "
    "data-driven."
)
for p in doc.paragraphs:
    if MARGIN_ANCHOR in para_text(p):
        insert_para_after(p, MARGIN_PARA)
        changes.append("Improvement 3 – Margin robustness paragraph inserted after power paragraph")
        break

# ═══════════════════════════════════════════════════════════════════════════════
# IMPROVEMENT 4 — Strengthen synthetic benchmark with Case A + Case B + Case C
# ═══════════════════════════════════════════════════════════════════════════════
BENCH_ANCHOR = (
    "These figures describe performance on the simulated benchmark scenarios; "
    "they are not estimates of accuracy on real ocean data."
)
BENCH_ADD = (
    "Three additional validation cases provide targeted evidence of framework "
    "behaviour under known ground truth (source: docs/evidence/synthetic_validation/). "
    "Case\u00a0A (truly stable finding): on a synthetic series with equivalent "
    "spatial representations and power-limited temporal representations, the "
    "framework achieves 100\u2009% correct classification across 20 seeds\u2014"
    "REP_3 and REP_4 STABLE (20/20), weekly and monthly INCONCLUSIVE (20/20) as "
    "expected from power limits, no false UNSTABLE or DIRECTIONAL_REVERSAL. "
    "RSI is exactly 0.600 for all 20 seeds, confirming the structural ceiling. "
    "Case\u00a0B (source-composition instability): when a finding is genuinely "
    "dependent on which observational source is included, the framework achieves "
    "100\u2009% detection (UNSTABLE rate\u2009=\u20091.0, 20/20 seeds across all "
    "three instability conditions; mean \u03b4\u2009=\u2009\u22120.080\u00b0C/yr "
    "to +0.040\u00b0C/yr, 4\u20138\u00d7 PROT); control runs with independent "
    "sources are STABLE (100\u2009%, 20/20). Attribution correctly names Source "
    "Composition as the associated dimension (20/20 seeds). "
    "Case\u00a0C (emergent joint effect): when instability requires two simultaneous "
    "representation changes, single-dimension OAT attribution assigns 100\u2009% "
    "share to spatial coarsening (a known limitation). However, when the joint "
    "experiment EXP_JOINT is included, the framework correctly identifies "
    "\u2018interaction-dominated and emergent\u2019 instability (20/20 seeds; "
    "joint \u03b4\u2009=\u2009\u22120.040\u00b0C/yr; RSI self-corrects from "
    "0.959 to 0.656). The Bay of Bengal pilot includes three interaction experiments "
    "(EXP_INT01\u2013INT03) for this reason."
)
for p in doc.paragraphs:
    if BENCH_ANCHOR in para_text(p):
        insert_para_after(p, BENCH_ADD)
        changes.append("Improvement 4 – Case A/B/C synthetic validation details added after benchmark")
        break

# ═══════════════════════════════════════════════════════════════════════════════
# IMPROVEMENT 5 — Strengthen the Conclusion final paragraph
# ═══════════════════════════════════════════════════════════════════════════════
OLD_CONCL = (
    "OceanX is therefore best characterized as an auditable sensitivity-analysis "
    "workflow whose broader scientific use requires justified equivalence margins, "
    "improved uncertainty validation, complete execution metadata, expanded empirical "
    "evaluation, and successful calibration."
)
NEW_CONCL = (
    "OceanX is best characterized as an auditable sensitivity-analysis workflow with "
    "four demonstrated properties: (i)\u00a0the classification pattern is margin-robust "
    "across a 20\u00d7 PROT range (0.001\u20130.020\u00b0C/yr); (ii)\u00a0TOST "
    "equivalence power is quantifiably asymmetric\u2014paired same-cadence "
    "comparisons achieve near-100\u2009% STABLE power while cross-cadence temporal "
    "comparisons have near-0\u2009% power at five years; (iii)\u00a0source-composition "
    "instability is detected with 100\u2009% recall on synthetic ground-truth; and "
    "(iv)\u00a0seasonal-model specification is itself a representation dimension "
    "with a 0.023\u00b0C/yr effect exceeding the operational PROT margin. "
    "Broader scientific use requires a justified equivalence margin, completed "
    "uncertainty validation, resolved calibration, and expansion to multiple "
    "regions and independent SST products."
)
for p in doc.paragraphs:
    if OLD_CONCL in para_text(p):
        set_para_text(p, NEW_CONCL)
        changes.append("Improvement 5 – Conclusion final paragraph strengthened")
        break

# ═══════════════════════════════════════════════════════════════════════════════
# Save
# ═══════════════════════════════════════════════════════════════════════════════
doc.save(str(DOCX))
print(f"\nSaved: {DOCX}")
print(f"\nChanges applied ({len(changes)}):")
for c in changes:
    print(f"  + {c}")
if len(changes) < 5:
    print(f"\n  WARNING: Expected 5 changes, got {len(changes)} — check anchor strings.")
