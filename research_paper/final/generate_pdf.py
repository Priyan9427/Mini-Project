"""Generate a PDF version of the OceanX IEEE paper using ReportLab.
This is the fallback PDF when pdflatex is unavailable.
The LaTeX source (OceanX_IEEE_Paper.tex) is the authoritative manuscript.
"""
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                 TableStyle, Image, PageBreak, HRFlowable,
                                 KeepTogether)
from reportlab.platypus.frames import Frame
from reportlab.platypus.doctemplate import PageTemplate, BaseDocTemplate
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY
import os

OUT = "OceanX_IEEE_Paper.pdf"
doc = SimpleDocTemplate(OUT, pagesize=letter,
                        leftMargin=0.75*inch, rightMargin=0.75*inch,
                        topMargin=0.75*inch, bottomMargin=0.75*inch)

styles = getSampleStyleSheet()
S = styles

title_style = ParagraphStyle('Title', parent=S['Title'], fontSize=14, spaceAfter=6,
                             alignment=TA_CENTER, fontName='Helvetica-Bold')
author_style = ParagraphStyle('Author', parent=S['Normal'], fontSize=10, spaceAfter=2,
                               alignment=TA_CENTER)
h1 = ParagraphStyle('H1', parent=S['Heading1'], fontSize=11, spaceBefore=10, spaceAfter=4,
                    fontName='Helvetica-Bold', textTransform='uppercase')
h2 = ParagraphStyle('H2', parent=S['Heading2'], fontSize=10, spaceBefore=8, spaceAfter=3,
                    fontName='Helvetica-Bold')
body = ParagraphStyle('Body', parent=S['Normal'], fontSize=9, spaceAfter=4,
                       leading=13, alignment=TA_JUSTIFY)
small = ParagraphStyle('Small', parent=S['Normal'], fontSize=8, spaceAfter=3, leading=11)
caption = ParagraphStyle('Caption', parent=S['Normal'], fontSize=8, spaceAfter=6,
                          fontName='Helvetica-Oblique', alignment=TA_CENTER)
abs_style = ParagraphStyle('Abstract', parent=S['Normal'], fontSize=9, spaceAfter=6,
                            leading=13, leftIndent=0.3*inch, rightIndent=0.3*inch,
                            alignment=TA_JUSTIFY)

story = []

# Title
story.append(Paragraph("Representation-Aware Stability Testing for Sea-Surface Temperature Trend Claims: The OceanX Framework", title_style))
story.append(Paragraph("[Author names withheld for review]", author_style))
story.append(Paragraph("[Department, Institution, City, Country]", author_style))
story.append(Spacer(1, 0.1*inch))
story.append(HRFlowable(width="100%", thickness=1, color=colors.black))

# Abstract
story.append(Spacer(1, 0.05*inch))
story.append(Paragraph("<b>Abstract</b>—Sea-surface temperature (SST) trend estimates derived from satellite remote sensing can depend sensitively on analytical representation choices—spatial resolution, temporal cadence, observation window, sampling density, and geographic domain—yet these choices are rarely examined systematically. We present OceanX, an open-source framework that makes representation sensitivity explicit by constructing multiple alternative representations of the same observational baseline, comparing each to the original under a formal two-one-sided equivalence test (TOST), and aggregating results into a provisional Representation Stability Index (RSI). Applied to five years (2021–2025) of NOAA OISST v2.1 daily data over the Bay of Bengal (5–15°N, 80–90°E), OceanX executes 22 sensitivity comparisons spanning five of seven designed representation dimensions. Three of 22 comparisons are STABLE (all spatial coarsenings); 18 are INCONCLUSIVE; none are UNSTABLE. The provisional RSI is 0.5996, near the design ceiling of 0.60. The baseline trend (+0.0807 °C/yr at 8-lag HAC) is sensitive to bandwidth choice and is not established as different from zero at longer bandwidths. The seasonal diagnostic calibration gate is <i>not accepted</i>. A synthetic benchmark of 1,400 evaluations achieves 97.3% accuracy on decided cases. These results demonstrate implementation correctness of the statistical machinery while remaining scientifically INCONCLUSIVE.", abs_style))
story.append(Spacer(1, 0.05*inch))
story.append(Paragraph("<b>Index Terms</b>—sea-surface temperature, representation sensitivity, equivalence testing, Newey–West HAC, moving-block bootstrap, multiverse analysis, oceanographic trend analysis, reproducibility", small))
story.append(HRFlowable(width="100%", thickness=0.5, color=colors.grey))
story.append(Spacer(1, 0.08*inch))

# Helper
def sec(title, num):
    story.append(Paragraph(f"{num}. {title}", h1))

def subsec(title):
    story.append(Paragraph(title, h2))

def p(text):
    story.append(Paragraph(text, body))

def sp():
    story.append(Spacer(1, 0.05*inch))

# SECTION I
sec("INTRODUCTION", "I")
p("Oceanographic trend studies routinely report a single baseline trend estimate computed from a single spatial grid, temporal aggregation, and sampling strategy. The implicit assumption is that the finding is not an artifact of these representational choices. This assumption is rarely tested.")
p("OceanX operationalizes multiverse analysis [1] and specification curve analysis [2] for satellite SST trend analysis using formal statistical machinery: Newey–West HAC inference [3], moving-block bootstrap (MBB) [4], and two one-sided tests (TOST) for equivalence [5]. The framework is applied to 1,826 daily NOAA OISST v2.1 observations [6] over the Bay of Bengal.")
p("Principal contributions: (1) a formal definition of representation-aware stability testing; (2) a complete empirical application with 22 sensitivity comparisons; (3) a 1,400-evaluation synthetic benchmark; (4) honest documentation of a failed calibration gate, bandwidth-sensitive inference, and an exploratory equivalence margin.")
sp()

sec("RELATED WORK", "II")
subsec("Representation Sensitivity")
p("Steegen et al. [1] introduced multiverse analysis; Simonsohn et al. [2] formalized specification curve analysis. OceanX applies this philosophy to satellite oceanography, treating spatial resolution, temporal cadence, and geographic domain as dimensions of an analytical representation space.")
subsec("Equivalence Testing")
p("The two one-sided tests (TOST) [5], modernized by Lakens [7], tests whether a parameter difference falls within a pre-declared equivalence margin. OceanX uses TOST to classify each comparison as STABLE, UNSTABLE, DIRECTIONAL_REVERSAL, or INCONCLUSIVE.")
subsec("HAC Inference and Bootstrap")
p("Newey and West [3] introduced the Bartlett-kernel HAC estimator; Andrews [8] and Newey and West [9] developed automatic bandwidth selection. The moving block bootstrap [4,10] resamples blocks of serially correlated observations. Politis and White [11], corrected by Patton et al. [12], provide automatic block-length selection.")
sp()

sec("PROBLEM FORMULATION", "III")
p("Let β₀ denote the annual linear trend from baseline representation R₀ (daily, 0.25°, full domain). Let βₖ denote the trend from alternative representation Rₖ. Define the trend difference: Δₖ = β̂ₖ − β̂₀.")
p("STABLE ⟺ |Δₖ| < PROT at α = 0.05 (90% CI ⊂ [−PROT, +PROT]). The RSI aggregates individual scores Sₖ ∈ [0,1]: RSI = S̄ · K_valid/K_expected.")
sp()

sec("THE OCEANX FRAMEWORK", "IV")
subsec("Architecture")
p("Fig. 1 shows the OceanX evidence flow. The framework ingests NOAA OISST v2.1 NetCDF files, applies a land-sea mask (1,517 ocean cells of 1,600 total), and computes a dynamic area-weighted regional mean. Alternative representations are constructed and compared against the baseline through the same regression and inference pipeline.")
sp()
# Insert Fig 1
if os.path.exists("figures/fig1_architecture.png"):
    story.append(Image("figures/fig1_architecture.png", width=5*inch, height=5.5*inch))
    story.append(Paragraph("Fig. 1. OceanX architecture and evidence flow. Five of seven dimensions are fully executable end-to-end.", caption))
sp()

subsec("Representation Dimensions (Table I)")
dim_data = [
    ['Dimension', 'Status', 'Experiments'],
    ['Spatial resolution', 'Executable', 'EXP_S01-S03'],
    ['Temporal resolution', 'Executable', 'EXP_T01-T03'],
    ['Sampling density', 'Executable', 'EXP_D01-D03'],
    ['Temporal window', 'Executable†', 'EXP_W01-W03'],
    ['Spatial subdomain‡', 'Executable', 'EXP_SUB01-04'],
    ['Depth regime', 'Partial (UNSUPPORTED)', 'EXP_DEP01'],
    ['Source composition', 'Partial (API only)', '—'],
]
dim_table = Table(dim_data, colWidths=[1.6*inch, 1.5*inch, 1.4*inch])
dim_table.setStyle(TableStyle([
    ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#2C5F8A')),
    ('TEXTCOLOR', (0,0), (-1,0), colors.white),
    ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
    ('FONTSIZE', (0,0), (-1,-1), 8),
    ('GRID', (0,0), (-1,-1), 0.5, colors.grey),
    ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#F5F5F5')]),
    ('ALIGN', (0,0), (-1,-1), 'LEFT'),
    ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
    ('TOPPADDING', (0,0), (-1,-1), 3),
    ('BOTTOMPADDING', (0,0), (-1,-1), 3),
]))
story.append(Paragraph("TABLE I: Representation Dimension Implementation Status", caption))
story.append(dim_table)
story.append(Paragraph("†Daily cadence only. ‡Changes geographic estimand, not same-question stability.", small))
sp()

sec("STATISTICAL METHODOLOGY", "V")
subsec("Regional Aggregation")
p("T̂_region(t) = Σ_{i∈V(t)} Aᵢ·Tᵢ(t) / Σ_{i∈V(t)} Aᵢ, where V(t) is the set of valid ocean cells at time t, and Aᵢ is computed on the WGS84 authalic sphere. No gap-filling or interpolation is applied beyond the upstream NOAA OISST product.")
subsec("Harmonic Regression (Model A)")
p("y(t) = β₀ + β₁t + β₂cos(2πt) + β₃sin(2πt) + ε(t), where t is in decimal solar years. Estimated by OLS (QR decomposition). Model B adds β₄cos(4πt) + β₅sin(4πt); under Model B, trend = +0.0575 °C/yr (also not established ≠ 0).")
subsec("HAC Covariance")
p("V̂_HAC = q·(X⊤X)⁻¹Ω̂(X⊤X)⁻¹ with q = N/(N−K) and Bartlett kernel. Bandwidth for daily data: m = min(max(round(4·(N/100)^{2/9}), 7), N//4), giving m=8 at N=1826. The floor of 7 is implementation-specific (not from Newey–West 1987) and is disclosed explicitly.")
subsec("Moving Block Bootstrap")
p("Paired comparisons (same cadence, e.g., spatial coarsenings) use circular MBB [4] with Politis–White block length [11,12], B=200 replications, PCG64 seed. Cross-cadence comparisons use independent SE = √(σ²(β̂₀) + σ²(β̂ₖ)) (zero-covariance assumption; conservative for STABLE labels).")
subsec("TOST and Classification")
p("t₁ = (Δₖ + PROT)/SEₖ, t₂ = (PROT − Δₖ)/SEₖ, p_TOST = max(p₁, p₂), reject at α=0.05. Precedence: DIRECTIONAL_REVERSAL → STABLE → UNSTABLE → INCONCLUSIVE. PROT = ±0.010 °C/yr is exploratory (no derivation; labels unchanged from 0.001–0.020 °C/yr).")
subsec("RSI Score Function")
p("S_k = {1−0.4r_k if STABLE, r_k=|Δ|/PROT; 0.5·max(0.4, PROT/W₉₀) if INCONCLUSIVE; 0.2/max(r_k,1) if UNSTABLE; 0 if REVERSAL}. RSI = S̄·K_valid/K_expected. Note discontinuity at STABLE/UNSTABLE boundary (jump from ≥0.60 to ≤0.20). RSI is not a probability.")
sp()

sec("EXPERIMENTAL DESIGN AND DATASET", "VI")
p("Dataset: NOAA OISST v2.1 AVHRR-only [6], 1,826 daily files (2021-01-01 to 2025-12-31), 100% complete, Bay of Bengal 5–15°N 80–90°E, 1,517 admitted ocean cells of 1,600 total (0.25° grid). PROT = ±0.010 °C/yr (exploratory), B=200, global seed=42, m=8 HAC lags.")
p("22 sensitivity experiments span: spatial resolution (3), temporal resolution (3), temporal window (3), sampling density (3), observation subsets (4), missing data (2), interactions (3), plus 1 depth (unsupported). Synthetic benchmark: 14 scenarios × 100 seeds (B=200), 1,400 evaluations, single-factor only. Calibration: B=4,999 sieve bootstrap, seed 20261125.")
sp()

sec("RESULTS", "VII")
subsec("A. Baseline Trend and HAC Bandwidth Sensitivity")
p("Baseline trend: +0.08074 °C/yr (Model A, 8-lag HAC). This result is SENSITIVE TO BANDWIDTH: at 30 lags, p=0.064; at 60 lags, p=0.121. See Table II and Fig. 2. The trend is NOT established as different from zero at wider bandwidths.")
sp()
bw_data = [
    ['Bandwidth (lags)', 'HAC SE (°C/yr)', '95% CI (°C/yr)', 'p-value'],
    ['8 (default)', '0.0254', '[0.031, 0.131]', '0.0015'],
    ['30', '0.0435', '[−0.005, 0.166]', '0.064'],
    ['60', '0.0521', '[−0.021, 0.183]', '0.121'],
    ['90', '0.0510', '[−0.019, 0.181]', '0.113'],
    ['Model B, 8 lags', '—', '—', '>0.05'],
]
bw_table = Table(bw_data, colWidths=[1.4*inch, 1.3*inch, 1.5*inch, 1.1*inch])
bw_table.setStyle(TableStyle([
    ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#2C5F8A')),
    ('TEXTCOLOR', (0,0), (-1,0), colors.white),
    ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
    ('FONTSIZE', (0,0), (-1,-1), 8),
    ('GRID', (0,0), (-1,-1), 0.5, colors.grey),
    ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#F5F5F5')]),
    ('ALIGN', (0,0), (-1,-1), 'CENTER'),
    ('TOPPADDING', (0,0), (-1,-1), 3), ('BOTTOMPADDING', (0,0), (-1,-1), 3),
]))
story.append(Paragraph("TABLE II: Baseline Trend vs. HAC Bandwidth (N=1826 daily, Model A)", caption))
story.append(bw_table)
sp()
if os.path.exists("figures/fig3_hac_bandwidth.png"):
    story.append(Image("figures/fig3_hac_bandwidth.png", width=5*inch, height=2.5*inch))
    story.append(Paragraph("Fig. 2. p-value and HAC SE sensitivity to bandwidth. At 30 lags p=0.064; the trend is not robustly established ≠ 0.", caption))
sp()

subsec("B. Sensitivity Experiments")
p("3 of 22 STABLE (all spatial coarsenings), 18 INCONCLUSIVE, 1 PHYSICALLY_UNSUPPORTED, 0 UNSTABLE. The RSI (Option A) = 0.5996 near design ceiling of 0.60. See Fig. 3 and Table III.")
sp()
if os.path.exists("figures/fig2_sensitivity_results.png"):
    story.append(Image("figures/fig2_sensitivity_results.png", width=5*inch, height=5.5*inch))
    story.append(Paragraph("Fig. 3. 22 sensitivity experiment results (Δtrend with 90% CI). PROT = ±0.010 °C/yr shown as dashed lines.", caption))
sp()

# Table III: selected experiments
story.append(PageBreak())
exp_data = [
    ['ID', 'Description', 'Δ (°C/yr)', '90% CI', 'Status'],
    ['EXP_T01', 'Weekly cadence', '−0.00153', '[−0.136, 0.133]', 'INCONCLUSIVE'],
    ['EXP_T02', 'Monthly cadence', '+0.00108', '[−0.128, 0.130]', 'INCONCLUSIVE'],
    ['EXP_T03', 'Fortnightly', '−0.00370', '[−0.135, 0.128]', 'INCONCLUSIVE'],
    ['EXP_S01', '0.50° coarsen', '−0.0000342', '[−0.000122, 0.0000539]', 'STABLE'],
    ['EXP_S02', '1.00° coarsen', '+0.0000099', '[−0.000143, 0.000163]', 'STABLE'],
    ['EXP_S03', '2.00° coarsen', '−0.0000069', '[−0.000392, 0.000378]', 'STABLE'],
    ['EXP_W01', 'Early 2021–23', '−0.0441', '[−0.268, 0.179]', 'INCONCLUSIVE'],
    ['EXP_W02', 'Late 2023–25', '+0.0452', '[−0.164, 0.254]', 'INCONCLUSIVE'],
    ['EXP_W03', '4yr window', '+0.0725', '[−0.0897, 0.235]', 'INCONCLUSIVE'],
    ['EXP_D01', '3-day samp.', '+0.0000230', '[−0.135, 0.135]', 'INCONCLUSIVE'],
    ['EXP_D02', '5-day samp.', '−0.00102', '[−0.134, 0.132]', 'INCONCLUSIVE'],
    ['EXP_D03', '10-day samp.', '−0.00812', '[−0.143, 0.127]', 'INCONCLUSIVE'],
    ['EXP_M01', '15% dropout', '+0.000977', '[−0.134, 0.136]', 'INCONCLUSIVE'],
    ['EXP_M02', '30% dropout', '−0.00116', '[−0.137, 0.135]', 'INCONCLUSIVE'],
    ['EXP_SUB01', 'SW Monsoon', '−0.0400', '[−0.144, 0.0639]', 'INCONCLUSIVE'],
    ['EXP_SUB02', 'NE Monsoon', '−0.00729', '[−0.121, 0.107]', 'INCONCLUSIVE'],
    ['EXP_SUB03', 'Coastal 80–84°E', '+0.01511', '[−0.00231, 0.0325]', 'INCONCLUSIVE'],
    ['EXP_SUB04', 'Open 85–90°E', '−0.01252', '[−0.0247, −0.000354]', 'INCONCLUSIVE'],
    ['EXP_DEP01', 'Depth', '—', '—', 'PHYS_UNSUP.'],
    ['EXP_INT01', '1°×Monthly', '+0.00109', '[−0.128, 0.130]', 'INCONCLUSIVE'],
    ['EXP_INT02', '3yr×5-day', '−0.0438', '[−0.262, 0.174]', 'INCONCLUSIVE'],
    ['EXP_INT03', '1°×Open ocean', '−0.01252', '[−0.0247, −0.000354]', 'INCONCLUSIVE'],
]
exp_table = Table(exp_data, colWidths=[0.9*inch, 1.3*inch, 1*inch, 1.6*inch, 1.1*inch])
exp_table.setStyle(TableStyle([
    ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#2C5F8A')),
    ('TEXTCOLOR', (0,0), (-1,0), colors.white),
    ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
    ('FONTSIZE', (0,0), (-1,-1), 7.5),
    ('GRID', (0,0), (-1,-1), 0.5, colors.grey),
    ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#F5F5F5')]),
    ('ALIGN', (0,0), (-1,-1), 'CENTER'),
    ('TOPPADDING', (0,0), (-1,-1), 2), ('BOTTOMPADDING', (0,0), (-1,-1), 2),
    ('BACKGROUND', (0,4), (-1,6), colors.HexColor('#E8F5E9')),  # STABLE rows
]))
story.append(Paragraph("TABLE III: All 22 Sensitivity Experiment Results", caption))
story.append(exp_table)
sp()

subsec("C. Synthetic Benchmark")
p("Table IV and Fig. 4 summarize 1,400 synthetic evaluations. 86% coverage (decided/total). 97.3% accuracy on decided cases. 100% attribution accuracy for single-factor cases (joint-effect Case C excluded from benchmark).")
bm_data = [
    ['Metric', 'Value', 'Denominator'],
    ['Total evaluations', '1,400', '14 × 100'],
    ['Decided', '1,204', '86.0%'],
    ['Accuracy (decided)', '97.3%', '1,172/1,204'],
    ['Sensitivity (TPR)', '99.5%', '652/655'],
    ['Specificity (TNR)', '94.7%', '520/549'],
    ['False-stable rate', '0.46%', '3/655'],
    ['Attribution accuracy†', '100%', '1,400/1,400'],
    ['Naive t-test detection', '0.0%', '0/14 scenarios'],
]
bm_table = Table(bm_data, colWidths=[1.8*inch, 1.2*inch, 1.5*inch])
bm_table.setStyle(TableStyle([
    ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#2C5F8A')),
    ('TEXTCOLOR', (0,0), (-1,0), colors.white),
    ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
    ('FONTSIZE', (0,0), (-1,-1), 8),
    ('GRID', (0,0), (-1,-1), 0.5, colors.grey),
    ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#F5F5F5')]),
    ('TOPPADDING', (0,0), (-1,-1), 3), ('BOTTOMPADDING', (0,0), (-1,-1), 3),
]))
story.append(Paragraph("TABLE IV: Synthetic Benchmark Performance (1,400 evaluations, B=200)", caption))
story.append(bm_table)
story.append(Paragraph("†Single-factor scenarios only. Joint-effect (Case C) is excluded; it is a known attribution failure.", small))
sp()
if os.path.exists("figures/fig5_benchmark.png"):
    story.append(Image("figures/fig5_benchmark.png", width=5*inch, height=2.8*inch))
    story.append(Paragraph("Fig. 4. Benchmark confusion matrix (decided) and decision coverage (all 1,400 evaluations).", caption))
sp()

subsec("D. Calibration Gate")
p("CALIBRATION_NOT_ACCEPTED. MA(1) θ=+0.40 gives 60/3,982 = 1.507%, Wilson 95% CI [1.17%, 1.93%], exceeding the pre-declared 1.5% upper bound. See Fig. 5.")
cal_data = [
    ['Scenario', 'n', 'Rejections', 'Rate', 'Wilson 95% CI', 'Gate'],
    ['White Noise', '3,990', '42', '1.05%', '[0.78%, 1.42%]', 'PASS'],
    ['AR(1) ρ=0.30', '~3,982', '~39', '~0.98%', '[0.73%, 1.31%]', 'PASS'],
    ['MA(1) θ=+0.40', '3,982', '60', '1.507%', '[1.17%, 1.93%]', 'FAIL'],
    ['Corridor', '', '', '[0.5%, 1.5%]', '—', 'NOT ACCEPTED'],
]
cal_table = Table(cal_data, colWidths=[1.1*inch, 0.6*inch, 0.9*inch, 0.7*inch, 1.3*inch, 0.9*inch])
cal_table.setStyle(TableStyle([
    ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#2C5F8A')),
    ('TEXTCOLOR', (0,0), (-1,0), colors.white),
    ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
    ('FONTSIZE', (0,0), (-1,-1), 7.5),
    ('GRID', (0,0), (-1,-1), 0.5, colors.grey),
    ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#F5F5F5')]),
    ('BACKGROUND', (0,3), (-1,3), colors.HexColor('#FFCCCC')),
    ('BACKGROUND', (0,4), (-1,4), colors.HexColor('#FFCCCC')),
    ('TOPPADDING', (0,0), (-1,-1), 2), ('BOTTOMPADDING', (0,0), (-1,-1), 2),
]))
story.append(Paragraph("TABLE V: Seasonal Diagnostic Calibration Results (B=4,999 sieve bootstrap)", caption))
story.append(cal_table)
sp()
if os.path.exists("figures/fig4_calibration.png"):
    story.append(Image("figures/fig4_calibration.png", width=5*inch, height=2.8*inch))
    story.append(Paragraph("Fig. 5. Calibration gate results. MA(1) θ=+0.40 exceeds the pre-declared 1.5% upper bound.", caption))
sp()

subsec("E. ARGO Colocation (Descriptive Only)")
p("294 pairs, 23 unique dates (Jan 2024), 18 platforms, mean Δ = +0.0704 °C, SD = 0.248 °C, 30.4 days coverage (8.3% annual cycle). No trend, TOST, or stability inference is performed. See Table VI.")
argo_data = [
    ['Metric', 'Value'],
    ['Pairs', '294'],
    ['Unique dates', '23 (January 2024)'],
    ['ARGO platforms', '18'],
    ['Coverage (days)', '30.4 (8.3% annual)'],
    ['Mean Δ (ARGO−OISST)', '+0.0704 °C'],
    ['SD Δ', '0.248 °C'],
    ['RMSE', '0.257 °C'],
    ['Trend inference', 'UNSUPPORTED'],
]
argo_table = Table(argo_data, colWidths=[2.2*inch, 2.0*inch])
argo_table.setStyle(TableStyle([
    ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#2C5F8A')),
    ('TEXTCOLOR', (0,0), (-1,0), colors.white),
    ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
    ('FONTSIZE', (0,0), (-1,-1), 8.5),
    ('GRID', (0,0), (-1,-1), 0.5, colors.grey),
    ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#F5F5F5')]),
    ('TOPPADDING', (0,0), (-1,-1), 3), ('BOTTOMPADDING', (0,0), (-1,-1), 3),
]))
story.append(Paragraph("TABLE VI: ARGO–OISST Descriptive Colocation (January 2024)", caption))
story.append(argo_table)
sp()

sec("DISCUSSION", "VIII")
p("Why 18 of 22 INCONCLUSIVE: cross-cadence SE ≈ 0.08 °C/yr >> PROT 0.010 °C/yr. Achieving STABLE for weekly comparisons requires ~50 years of data. INCONCLUSIVE means insufficient power, not evidence of instability.")
p("The three STABLE results (spatial coarsenings) show area-weighted Bay of Bengal means are insensitive to 0.25°→0.50°/1.00°/2.00° regridding. Physical interpretation: a 10°×10° regional average is dominated by large-scale gradients, not local cell-level variation.")
p("RSI design ceiling: with weekly/monthly always INCONCLUSIVE, maximum RSI = (0.20+0.20+1.0+1.0)/4 = 0.60. The reported 0.5996 near this ceiling does not indicate moderate stability.")
p("Failed calibration: the sieve bootstrap over-rejects under MA(1) θ=+0.40, indicating the method is slightly over-sized for this process. This is a genuine limitation.")
sp()

sec("THREATS TO VALIDITY AND LIMITATIONS", "IX")
p("SHORT RECORD: Five years is insufficient for climate trend detection. 95% CIs span ±0.05–0.10 °C/yr. Conclusions apply only to 2021–2025. SINGLE REGION/PRODUCT: Results are specific to Bay of Bengal and NOAA OISST v2.1. EXPLORATORY MARGIN: PROT has no peer-reviewed derivation. CALIBRATION NOT ACCEPTED: Seasonal diagnostic cannot be used as an acceptance gate. DEPTH/COMPOSITION: Two of seven dimensions not executable end-to-end. SYNTHETIC BENCHMARK SCOPE: Single-factor only; Case C (joint-effect) is a known attribution failure. HAC BANDWIDTH FLOOR: Floor of 7 lags is implementation-specific. SCIENTIFICALLY_VALIDATED = 0.")
sp()

sec("CONCLUSION", "X")
p("OceanX demonstrates that representation sensitivity analysis can be systematically applied to satellite SST trend claims. Applied to five years of Bay of Bengal OISST data, spatial coarsenings are STABLE; temporal, window, and sampling comparisons are INCONCLUSIVE due to limited statistical power. The RSI of 0.5996 is near its design ceiling and must not be interpreted as scientific confidence. The trend is not established as different from zero at wider HAC bandwidths. Future work: extend to ≥15 years, validate with multi-year in-situ data, and address the seasonal diagnostic calibration limitation.")
sp()

# References
story.append(HRFlowable(width="100%", thickness=0.5, color=colors.grey))
story.append(Paragraph("REFERENCES", h1))
refs = [
    "[1] S. Steegen et al., \"Increasing Transparency Through a Multiverse Analysis,\" Perspectives on Psychological Science, 2016.",
    "[2] U. Simonsohn et al., \"Specification Curve Analysis,\" Nature Human Behaviour, 2020.",
    "[3] W. K. Newey and K. D. West, \"A Simple, Positive Semi-Definite, Heteroskedasticity and Autocorrelation Consistent Covariance Matrix,\" Econometrica, 1987.",
    "[4] H. R. Kunsch, \"The Jackknife and the Bootstrap for General Stationary Observations,\" Annals of Statistics, 1989.",
    "[5] W. J. Westlake, \"Bioequivalence Testing,\" Biometrics, 1981.",
    "[6] B. Huang et al., \"Improvements of the Daily Optimum Sea Surface Temperature (DOISST) Version 2.1,\" J. Climate, 2021. DOI: 10.1175/JCLI-D-20-0166.1",
    "[7] D. Lakens, \"Equivalence Tests: A Practical Primer for t Tests, Correlations, and Meta-Analyses,\" Social Psychological and Personality Science, 2017.",
    "[8] D. W. K. Andrews, \"Heteroskedasticity and Autocorrelation Consistent Covariance Matrix Estimation,\" Econometrica, 1991.",
    "[9] W. K. Newey and K. D. West, \"Automatic Lag Selection in Covariance Matrix Estimation,\" Review of Economic Studies, 1994.",
    "[10] R. Y. Liu and K. Singh, \"Moving Blocks Jackknife and Bootstrap Capture Weak Dependence,\" Exploring the Limits of Bootstrap, Wiley, 1992.",
    "[11] D. N. Politis and H. White, \"Automatic Block-Length Selection for the Dependent Bootstrap,\" Econometric Reviews, 2004.",
    "[12] A. Patton et al., \"Correction to Automatic Block-Length Selection,\" Econometric Reviews, 2009.",
    "[13] R. W. Reynolds et al., \"Daily High-Resolution-Blended Analyses for Sea Surface Temperature,\" J. Climate, 2007. DOI: 10.1175/2007JCLI1824.1",
    "[14] M. K. Roxy et al., \"The Curious Case of Indian Ocean Warming,\" J. Climate, 2014.",
    "[15] S. C. Riser et al., \"Fifteen Years of Ocean Observations with the Global Argo Array,\" Nature Climate Change, 2016.",
    "[16] B. D. Santer et al., \"Consistency of Modelled and Observed Temperature Trends in the Tropical Troposphere,\" Int. J. Climatology, 2008.",
    "[17] V. Stodden et al., \"Enhancing Reproducibility for Computational Methods,\" Science, 2016.",
]
for r in refs:
    story.append(Paragraph(r, small))

doc.build(story)
print(f"PDF generated: {OUT}")
import os
size = os.path.getsize(OUT)
print(f"File size: {size:,} bytes")
