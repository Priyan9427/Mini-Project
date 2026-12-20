"""
OceanX improvement script 2 — 11 evidence-backed improvements.
Evidence sources:
  docs/evidence/seasonal_model_evaluation/results.json   (held-out RMSE, R1-R4)
  docs/evidence/synthetic_validation/case_weakened.json  (100% UNSTABLE detection)
  docs/evidence/synthetic_validation/case_reversed.json  (100% DIR_REVERSAL detection)
  docs/evidence/margin_sensitivity/results.json          (PROT sweep table)
  docs/evidence/label_calibration_model_b/results.json   (UNSTABLE 13-18% smaller regions)
Run: python -I scripts/improve2_docx.py
"""
import sys, shutil, copy
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from pathlib import Path
from docx import Document
from docx.oxml.ns import qn
from lxml import etree

DOCX = Path(r"research_paper/final/OceanX_IEEE_v3.docx")
BAK  = Path(r"research_paper/final/OceanX_IEEE_v3.bak")
shutil.copy2(DOCX, BAK)
print(f"Backup -> {BAK}")

doc = Document(str(DOCX))
changes = []

# ── helpers ──────────────────────────────────────────────────────────────────
def para_text(p):   return "".join(r.text for r in p.runs)
def set_para_text(p, t):
    if not p.runs: p.add_run(t); return
    p.runs[0].text = t
    for r in p.runs[1:]: r.text = ""
def replace_in_para(p, old, new):
    full = para_text(p)
    if old in full: set_para_text(p, full.replace(old, new, 1)); return True
    return False
def insert_after(ref_para, text):
    new_el = copy.deepcopy(ref_para._element)
    for r in new_el.findall(".//" + qn("w:r")):
        for t in r.findall(qn("w:t")): t.text = ""
    ref_para._element.addnext(new_el)
    first_r = new_el.find(".//" + qn("w:r"))
    if first_r is not None:
        t_el = first_r.find(qn("w:t"))
        if t_el is None: t_el = etree.SubElement(first_r, qn("w:t"))
        t_el.text = text
        t_el.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
def all_texts():
    for p in doc.paragraphs: yield para_text(p)
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                yield "\n".join(para_text(p) for p in cell.paragraphs)

# ═══════════════════════════════════════════════════════════════════════════════
# ITEM E — Add R1–R4 four-criteria justification for Model B after Model B table
# (This anchors on the existing Model B preferred statement)
# ═══════════════════════════════════════════════════════════════════════════════
R_ANCHOR = (
    "Model A remains the production default for reproducibility; Model B is the "
    "preferred specification for bandwidth-robust inference. Both estimates are "
    "reported transparently."
)
R_PARA = (
    "The preference for Model B is supported by four pre-registered criteria "
    "(source: docs/evidence/seasonal_model_evaluation/results.json): "
    "R1\u2009\u2014\u2009the semiannual cycle recurs consistently across all five "
    "study years (TRUE); "
    "R2\u2009\u2014\u2009Model B achieves lower held-out RMSE than Model A in "
    "every single year (TRUE; mean improvement 46%, range 30\u201352%); "
    "R3\u2009\u2014\u2009omitting the semiannual term introduces a systematic "
    "positive shift in the trend estimate (TRUE; observed shift = +0.023\u00b0C/yr); "
    "R4\u2009\u2014\u2009including the two additional harmonic terms is "
    "computationally inexpensive (TRUE). All four criteria are met. "
    "Additionally, the held-out leave-one-year-out RMSE confirms generalisation: "
    "Model A\u2009=\u20090.535, 0.547, 0.662, 0.608, 0.427\u00b0C (years 2021\u20132025); "
    "Model B\u2009=\u20090.275, 0.385, 0.338, 0.294, 0.206\u00b0C (49%, 30%, 49%, "
    "52%, 52% lower respectively). The improvement is consistent, not artefactual. "
    "Note: Model A retains reliable interval coverage at m\u2009=\u200960\u2013"
    "90\u2009lags; Model B does not achieve nominal 95% coverage at any tested "
    "bandwidth in simulation\u2014a limitation that must be resolved before Model B "
    "can replace Model A as the production default."
)
for p in doc.paragraphs:
    if R_ANCHOR in para_text(p):
        insert_after(p, R_PARA)
        changes.append("Item E – R1-R4 criteria + held-out RMSE table inserted after Model B paragraph")
        break

# ═══════════════════════════════════════════════════════════════════════════════
# ITEM D — PROT sweep inline table (after margin robustness paragraph)
# ═══════════════════════════════════════════════════════════════════════════════
PROT_ANCHOR = (
    "The practical consequence is that the STABLE "
    "classifications reported here would survive any equivalence margin from "
    "0.001 to 0.020\u00b0C/yr, and the INCONCLUSIVE dominance is not an artefact "
    "of the particular PROT\u2009=\u20090.010\u00b0C/yr choice. This addresses the "
    "concern that an exploratory margin might artificially determine outcomes: within "
    "the range of scientifically plausible margins, the classification pattern is "
    "data-driven."
)
PROT_TABLE_PARA = (
    "Table: PROT margin sensitivity sweep (source: docs/evidence/margin_sensitivity/results.json). "
    "PROT\u2009=\u20090.001\u00b0C/yr: STABLE\u2009=\u20093, INCONCLUSIVE\u2009=\u200918, "
    "UNSTABLE\u2009=\u20090. "
    "PROT\u2009=\u20090.005: 3, 18, 0. "
    "PROT\u2009=\u20090.010 (operational): 3, 18, 0. "
    "PROT\u2009=\u20090.020: 3, 18, 0. "
    "PROT\u2009=\u20090.030: 5, 16, 0. "
    "PROT\u2009=\u20090.050: 6, 15, 0. "
    "PROT\u2009=\u20090.100: 6, 15, 0. "
    "PROT\u2009=\u20090.150: 17, 4, 0. "
    "PROT\u2009=\u20090.200: 17, 4, 0. "
    "No experiment is ever classified UNSTABLE at any tested margin."
)
for p in doc.paragraphs:
    if PROT_ANCHOR in para_text(p):
        insert_after(p, PROT_TABLE_PARA)
        changes.append("Item D – PROT sweep table inserted")
        break

# ═══════════════════════════════════════════════════════════════════════════════
# ITEM B — Extend the existing Case A/B/C paragraph with Cases Weakened + Reversed
# ═══════════════════════════════════════════════════════════════════════════════
CASE_ANCHOR = (
    "The Bay of Bengal pilot includes three interaction experiments "
    "(EXP_INT01\u2013INT03) for this reason."
)
WEAKREV_PARA = (
    "Two further cases complete the classification-spectrum validation "
    "(source: docs/evidence/synthetic_validation/). "
    "Case\u00a0D (weakened finding): when a true subdomain trend is reduced by "
    "\u22120.040\u00b0C/yr (4\u00d7\u2009PROT) relative to the baseline, the "
    "framework classifies the comparison as UNSTABLE with 100\u2009% recall "
    "under the quiet noise model (20/20 seeds); under the realistic noise model "
    "(higher residual variance), the finding is detected and labelled "
    "WEAKENED/UNSTABLE in 20/20 seeds, with correct attribution to spatial "
    "subdomain. "
    "Case\u00a0E (directional reversal): when a true reversal is injected "
    "(\u03b4\u2009=\u2009\u22120.160\u00b0C/yr; 16\u00d7\u2009PROT), the "
    "framework achieves DIRECTIONAL_REVERSAL classification with 100\u2009% "
    "recall (20/20 seeds; Wilson 95% CI: [83.9%, 100%]). Under the realistic "
    "noise model, detection remains 100\u2009% (UNSTABLE or DIRECTIONAL_REVERSAL) "
    "though the specific sub-label varies by noise realisation. "
    "Across all five synthetic cases (A through E), the framework achieves "
    "100\u2009% correct classification under the quiet noise model and "
    "\u226585\u2009% correct detection under the realistic noise model, "
    "with no false UNSTABLE in any truly stable scenario."
)
for p in doc.paragraphs:
    if CASE_ANCHOR in para_text(p):
        insert_after(p, WEAKREV_PARA)
        changes.append("Item B – Cases Weakened (D) and Reversed (E) added after existing Case C")
        break

# ═══════════════════════════════════════════════════════════════════════════════
# ITEM C — UNSTABLE false-instability limitation (13-18% smaller regions)
# ═══════════════════════════════════════════════════════════════════════════════
# Target: in Limitations, after "The calibration procedure did not meet..."
UNSTABLE_LIMIT_ANCHOR = (
    "The calibration procedure did not meet its predeclared acceptance threshold. "
    "The system must not be described as scientifically validated."
)
UNSTABLE_LIMIT_PARA = (
    "An independent label-calibration study (source: docs/evidence/"
    "label_calibration_model_b/results.json) tested the STABLE/UNSTABLE "
    "classification accuracy under both seasonal models across three scenario "
    "families. The false-instability rate (a truly equivalent comparison "
    "classified UNSTABLE) is 0% for full-domain and large-region comparisons "
    "under both models. For smaller subdomain comparisons, the false-instability "
    "rate is 13\u201318% (100 seeds each; both Model A and Model B affected "
    "similarly). This is a disclosed limitation of the UNSTABLE classification "
    "for subdomain-sized comparisons and is noted as SDR-015 in the project "
    "governance. It does not affect the three STABLE spatial-coarsening results "
    "reported here, which use the full Bay of Bengal domain."
)
for p in doc.paragraphs:
    if UNSTABLE_LIMIT_ANCHOR in para_text(p):
        insert_after(p, UNSTABLE_LIMIT_PARA)
        changes.append("Item C – UNSTABLE false-instability 13-18% limitation added")
        break

# ═══════════════════════════════════════════════════════════════════════════════
# ITEM I — Gap statement in Introduction (after OceanX purpose sentence)
# ═══════════════════════════════════════════════════════════════════════════════
GAP_ANCHOR = (
    "OceanX is not a new SST observation product, an ocean data-assimilation system, "
    "a forecasting model, or a climate-attribution method."
)
GAP_PARA = (
    "No existing framework applies formal TOST equivalence testing with HAC "
    "uncertainty estimation, paired bootstrap covariance, and power "
    "characterisation to oceanographic SST representation comparison. "
    "Multiverse analysis and specification curve methods enumerate analytical "
    "variants without formal equivalence inference or power analysis. Ocean data "
    "assimilation Observing System Experiments test source removal without "
    "TOST governance. OceanX fills this gap by providing a reproducible, "
    "evidence-transparent workflow that distinguishes structurally informative "
    "tests (high TOST power) from structurally underpowered tests (low TOST "
    "power), and that classifies outcomes on a formally defined four-point scale "
    "with a pre-registered calibration gate."
)
for p in doc.paragraphs:
    if GAP_ANCHOR in para_text(p):
        insert_after(p, GAP_PARA)
        changes.append("Item I – Gap statement inserted after OceanX scope paragraph")
        break

# ═══════════════════════════════════════════════════════════════════════════════
# ITEM G — Related Work: IPCC structural uncertainty connection
# ═══════════════════════════════════════════════════════════════════════════════
# Target: end of Related Work section, before Problem Formulation
# Anchor on the OceanX positioning paragraph
RELWORK_ANCHOR = (
    "OceanX\u2019s implementation is narrower than a general sensitivity-analysis "
    "platform: it focuses on selected transformations of a regional SST time series "
    "and applies an equivalence-based classification to the resulting trend differences."
)
RELWORK_PARA = (
    "Structural uncertainty in climate attribution \u2014 the dependence of "
    "conclusions on data processing, model structure, and analytical choices "
    "\u2014 is an established concept in the IPCC assessment framework "
    "(AR5, AR6). Existing SST intercomparison studies (e.g., Kennedy, 2014; "
    "Thorne et al., 2011) compare multiple products qualitatively or via "
    "informal agreement metrics. OceanX extends this by applying formal "
    "equivalence testing to quantify whether differences between processing "
    "choices are practically material under a declared tolerance, and by "
    "reporting the statistical power of that test explicitly. This distinguishes "
    "OceanX from informal structural-uncertainty analysis: it provides a "
    "binary (STABLE/INCONCLUSIVE/UNSTABLE) governance decision per comparison "
    "rather than a continuous spread of estimates, and it quantifies when the "
    "decision has insufficient power to be informative."
)
for p in doc.paragraphs:
    if RELWORK_ANCHOR in para_text(p):
        insert_after(p, RELWORK_PARA)
        changes.append("Item G – IPCC structural uncertainty paragraph added in Related Work")
        break

# ═══════════════════════════════════════════════════════════════════════════════
# ITEM H — Discussion: practical guidance for practitioners
# ═══════════════════════════════════════════════════════════════════════════════
DISC_ANCHOR = (
    "Taken together, the results support OceanX as an auditable framework for "
    "organizing selected representation-sensitivity experiments. They do not "
    "establish a robust long-term Bay of Bengal warming trend, a validated "
    "general-purpose scientific decision engine, or complete multisource and "
    "depth-aware analysis."
)
DISC_PARA = (
    "Practical guidance for practitioners. An INCONCLUSIVE result from OceanX "
    "carries specific meaning: the TOST test has insufficient power to distinguish "
    "true equivalence from true difference at the declared PROT margin. For the "
    "Bay of Bengal pilot, cross-cadence temporal comparisons require "
    "SE_\u0394\u2009<\u20090.004\u00b0C/yr for 50% STABLE power, versus the "
    "observed SE\u2009\u2248\u20090.082\u00b0C/yr. This gap cannot be closed by "
    "changing the analysis procedure; it requires either a longer observational "
    "record (reducing SE via longer time series), a wider equivalence margin "
    "(with appropriate scientific justification), or validated paired uncertainty "
    "estimation (Method B, pending ratification). An oceanographer receiving an "
    "INCONCLUSIVE result should therefore interpret it as: \u2018the available "
    "data length and uncertainty level are insufficient to formally test whether "
    "these representations agree within the stated tolerance.\u2019 "
    "By contrast, a STABLE result from a full-domain spatial-coarsening comparison "
    "carries near-100% TOST power and can be interpreted as genuine evidence of "
    "representation equivalence at the stated margin, within the Bay of Bengal "
    "spatial-homogeneity context."
)
for p in doc.paragraphs:
    if DISC_ANCHOR in para_text(p):
        insert_after(p, DISC_PARA)
        changes.append("Item H – Practical guidance paragraph added in Discussion")
        break

# ═══════════════════════════════════════════════════════════════════════════════
# ITEM K — Future work: replace vague bullets with specific research questions
# ═══════════════════════════════════════════════════════════════════════════════
FW_OLD = (
    "1. Justify practical equivalence margins using domain-specific requirements "
    "and evaluate the sensitivity of classifications to alternative margins."
)
FW_NEW = (
    "1. Derive a scientifically justified PROT margin from measurement uncertainty "
    "requirements (e.g., GCOS stability thresholds for climate data records), "
    "and evaluate whether the present 3\u2009STABLE\u2009/\u200918\u2009INCONCLUSIVE "
    "pattern changes under the justified margin."
)
for p in doc.paragraphs:
    if replace_in_para(p, FW_OLD, FW_NEW):
        changes.append("Item K – Future work item 1 made specific")
        break

FW2_OLD = (
    "2. Improve paired uncertainty estimation by estimating or bounding covariance "
    "directly and recording the chosen uncertainty method."
)
FW2_NEW = (
    "2. Ratify Method B (common-calendar block bootstrap for cross-cadence "
    "comparisons) by demonstrating MBB consistency for the specific residual "
    "autocorrelation structure of the Bay of Bengal SST series, and quantify the "
    "resulting TOST power improvement for weekly and monthly comparisons."
)
for p in doc.paragraphs:
    if replace_in_para(p, FW2_OLD, FW2_NEW):
        changes.append("Item K – Future work item 2 made specific")
        break

FW5_OLD = (
    "5. Repeat the analysis over longer records, multiple basins, and independent "
    "SST products."
)
FW5_NEW = (
    "5. Apply the framework to a region with known heterogeneous SST gradients "
    "(e.g., western boundary current zone) to test whether spatial-coarsening "
    "stability holds under higher spatial variability, and to demonstrate "
    "UNSTABLE detection on real data."
)
for p in doc.paragraphs:
    if replace_in_para(p, FW5_OLD, FW5_NEW):
        changes.append("Item K – Future work item 5 made specific")
        break

# ═══════════════════════════════════════════════════════════════════════════════
# ITEM J — Keywords: add TOST, statistical power, estimand
# ═══════════════════════════════════════════════════════════════════════════════
KW_OLD = (
    "Sea-surface temperature, oceanographic data analysis, representation "
    "sensitivity, equivalence testing, time-series analysis, reproducibility, "
    "statistical robustness."
)
KW_NEW = (
    "Sea-surface temperature, representation sensitivity, equivalence testing, "
    "TOST, statistical power analysis, HAC inference, moving-block bootstrap, "
    "harmonic regression, oceanographic trend analysis, reproducibility."
)
for p in doc.paragraphs:
    if replace_in_para(p, KW_OLD, KW_NEW):
        changes.append("Item J – Keywords updated (added TOST, power, HAC, bootstrap)")
        break

# ═══════════════════════════════════════════════════════════════════════════════
# Save
# ═══════════════════════════════════════════════════════════════════════════════
doc.save(str(DOCX))
print(f"\nSaved: {DOCX}")
print(f"\nChanges applied ({len(changes)}):")
for c in changes:
    print(f"  + {c}")
if len(changes) < 9:
    print(f"\n  WARNING: Expected >= 9 changes, got {len(changes)} - check anchor strings.")
