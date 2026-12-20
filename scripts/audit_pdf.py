"""
Page-by-page PDF audit for OceanX_IEEE.pdf using PyMuPDF.
Checks: stale labels, forbidden claims, key numbers, broken images, table count.
"""
import sys, re
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import pymupdf  # PyMuPDF >= 1.24

PDF = r"research_paper/final/OceanX_IEEE.pdf"
doc = pymupdf.open(PDF)

findings = []
def flag(sev, page, detail):
    findings.append((sev, page, detail))

print(f"PDF: {PDF}")
print(f"Pages: {len(doc)}")
print()

# ── collect all text per page ─────────────────────────────────────────────────
pages = {}
full_text = ""
for pno in range(len(doc)):
    page = doc[pno]
    t = page.get_text("text")
    pages[pno+1] = t
    full_text += t

# ═══════════════════════════════════════════════════════════════════════════════
# A. STALE LABELS
# ═══════════════════════════════════════════════════════════════════════════════
print("=" * 68)
print("A. STALE LABEL SCAN")
print("=" * 68)
STALE = {
    "90-day cadence":    r"90-day\s+cadence",
    "JJAS / DJF":        r"\bJJAS\b|\bDJF\b",
    "50/25% sample":     r"50\s*%\s*(and\s*)?25\s*%|50\s*%.*sample",
    "20/40% dropout":    r"20\s*%.*40\s*%.*dropout|40\s*%.*dropout",
    "3/(652) denom":     r"3\s*/\s*\(\s*652\s*\)",
    "Inner BoB (old)":   r"Inner\s+BoB",
    "Northern BoB (old)":r"Northern\s+BoB",
    "East BoB (old)":    r"East\s+BoB",
    "Coastal belt (old)":r"Coastal\s+belt",
}
for label, pat in STALE.items():
    hits = [(pno, m.group(), ctx) for pno, t in pages.items()
            for m in re.finditer(pat, t)
            for ctx in [t[max(0,m.start()-60):m.end()+60].replace('\n',' ')]]
    if hits:
        for pno, m, ctx in hits:
            flag("FAIL", pno, f"Stale '{label}': '{m}' | {ctx[:90]}")
        print(f"  FAIL  p{hits[0][0]}: {label} → '{hits[0][1]}'")
    else:
        print(f"  PASS  {label}")

# ═══════════════════════════════════════════════════════════════════════════════
# B. FORBIDDEN CLAIMS
# ═══════════════════════════════════════════════════════════════════════════════
print()
print("=" * 68)
print("B. FORBIDDEN CLAIM SCAN")
print("=" * 68)

FORBIDDEN = {
    "Unconditional warming":    r"warming trend.{0,40}(established|confirmed|shows?)",
    "INCONCLUSIVE=stable":      r"INCONCLUSIVE.{0,60}(stable|equivalent|no instab)",
    "RSI=moderate stability":   r"RSI.{0,40}moderate\s+stability",
    "Scientifically validated (affirmative)":
        r"(?<!not\s)(?<!must not be described as\s)scientifically validated(?!\s*=\s*0)(?! count)",
    "ARGO=independent":         r"ARGO.{0,50}independent\s+validat",
    "N_eff=6.4":                r"N_eff\s*[=≈]\s*6\.4",
    "Model A biased":           r"Model\s+A\s+is\s+biased|upward\s+bias\s+in\s+Model",
    "Coverage<95% (stale)":     r"coverage\s+below\s+95|below.{0,10}nominal\s+coverage",
}
SAFE_NEGATIONS = ["not robustly", "not establish", "must not", "does not constitute",
                  "not independent", "is not", "cannot", "not validated", "=\u20090",
                  "= 0", "not as a scientifically", "must not be described"]

for label, pat in FORBIDDEN.items():
    real_hits = []
    for pno, t in pages.items():
        for m in re.finditer(pat, t, re.IGNORECASE):
            ctx = t[max(0, m.start()-100):m.end()+100].replace('\n', ' ')
            if not any(neg.lower() in ctx.lower() for neg in SAFE_NEGATIONS):
                real_hits.append((pno, m.group(), ctx))
    if real_hits:
        for pno, m, ctx in real_hits:
            flag("FAIL", pno, f"Forbidden: {label}: '{m}' | {ctx[:100]}")
        print(f"  FAIL  p{real_hits[0][0]}: {label}")
        for pno, m, ctx in real_hits[:1]:
            print(f"        -> '{m}' in: {ctx[:80]}")
    else:
        print(f"  PASS  {label}")

# ═══════════════════════════════════════════════════════════════════════════════
# C. KEY NUMBERS
# ═══════════════════════════════════════════════════════════════════════════════
print()
print("=" * 68)
print("C. KEY NUMBERS PRESENT")
print("=" * 68)

NUMBERS = {
    "+0.080738 °C/yr (baseline)": r"0\.080738",
    "0.025396 HAC SE":            r"0\.025396",
    "0.599558 RSI":               r"0\.599558",
    "+0.057467 Model B":          r"0\.057467",
    "p=0.02468 at 90 lags":       r"0\.02468",
    "1.5068% calibration":        r"1\.5068",
    "3/655 false-stable":         r"3\s*/\s*655",
    "0.166129 ARGO MAE":          r"0\.166129",
    "0.0818 EXP_T01 SE":          r"0\.0818|0\.08176",
    "5.4×10⁻⁵ EXP_S01 SE":       r"5\.4",
    "14-day fortnightly":         r"14-day\s+fortnightly",
    "2021–2023 window":           r"2021.{1,5}2023",
    "15% dropout":                r"15\s*%",
    "30% dropout":                r"30\s*%",
    "13.5× PROT (power)":         r"13\.5",
    "Power_STABLE ≈ 0%":          r"Power_STABLE|STABLE.*0\s*%|0\s*%.*power",
}
for label, pat in NUMBERS.items():
    found = bool(re.search(pat, full_text))
    status = "PASS" if found else "FAIL"
    if not found:
        flag("FAIL", "?", f"Number not found: {label}")
    print(f"  {status}  {label}")

# ═══════════════════════════════════════════════════════════════════════════════
# D. FIGURE CAPTIONS
# ═══════════════════════════════════════════════════════════════════════════════
print()
print("=" * 68)
print("D. FIGURE CAPTIONS")
print("=" * 68)
fig_hits = []
for pno, t in pages.items():
    for m in re.finditer(r'Fig\.\s*\d+[.\s].*', t):
        caption = m.group()[:120].replace('\n', ' ')
        fig_hits.append((pno, caption))

if fig_hits:
    for pno, cap in fig_hits:
        stale_in = [l for l, pat in STALE.items() if re.search(pat, cap)]
        status = "FAIL" if stale_in else "PASS"
        if stale_in:
            flag("FAIL", pno, f"Caption stale {stale_in}: {cap[:90]}")
        print(f"  {status}  p{pno}: {cap[:80]}")
else:
    print("  INFO  No Fig. captions found as standalone text lines")

# ═══════════════════════════════════════════════════════════════════════════════
# E. IMAGE / FIGURE PRESENCE
# ═══════════════════════════════════════════════════════════════════════════════
print()
print("=" * 68)
print("E. EMBEDDED IMAGES PER PAGE")
print("=" * 68)
total_images = 0
for pno in range(len(doc)):
    imgs = doc[pno].get_images(full=True)
    if imgs:
        print(f"  Page {pno+1}: {len(imgs)} image(s)")
        total_images += len(imgs)
if total_images == 0:
    flag("WARN", "all", "No embedded images found — figures may be missing or as external refs")
    print("  WARN  No embedded images found across all pages")
else:
    print(f"  TOTAL: {total_images} image(s) across {len(doc)} pages")

# ═══════════════════════════════════════════════════════════════════════════════
# F. PAGE LAYOUT SPOT-CHECK
# ═══════════════════════════════════════════════════════════════════════════════
print()
print("=" * 68)
print("F. PAGE LAYOUT SPOT-CHECK")
print("=" * 68)
page0 = doc[0]
rect = page0.rect
print(f"  Page size: {rect.width:.1f} × {rect.height:.1f} pts  "
      f"({rect.width/72:.2f}\" × {rect.height/72:.2f}\")")
# A4 = 595×842 pts; Letter = 612×792 pts
if abs(rect.width - 595) < 5 and abs(rect.height - 842) < 5:
    print("  PASS  A4 format detected")
elif abs(rect.width - 612) < 5 and abs(rect.height - 792) < 5:
    print("  PASS  Letter format detected")
else:
    flag("WARN", 1, f"Non-standard page size: {rect.width:.0f}×{rect.height:.0f} pts")
    print(f"  WARN  Non-standard page size")

# ═══════════════════════════════════════════════════════════════════════════════
# G. GOVERNANCE DISCLOSURES IN PDF
# ═══════════════════════════════════════════════════════════════════════════════
print()
print("=" * 68)
print("G. GOVERNANCE DISCLOSURES IN PDF")
print("=" * 68)
gov = {
    "INCONCLUSIVE overall":    r"INCONCLUSIVE",
    "NOT ACCEPTED / CALIBRATION NOT ACCEPTED":
        r"NOT\s+ACCEPTED|CALIBRATION.{0,20}NOT.{0,20}ACCEPTED",
    "RSI design ceiling":      r"ceiling|design.{0,20}0\.60",
    "PROT exploratory":        r"exploratory",
    "not scientifically validated":
        r"not.{0,30}scientifically validated|must not be described",
}
for label, pat in gov.items():
    found = bool(re.search(pat, full_text, re.IGNORECASE))
    status = "PASS" if found else "WARN"
    if not found:
        flag("WARN", "?", f"Governance disclosure missing: {label}")
    print(f"  {status}  {label}")

# ═══════════════════════════════════════════════════════════════════════════════
# H. SUMMARY
# ═══════════════════════════════════════════════════════════════════════════════
print()
print("=" * 68)
print("H. SUMMARY")
print("=" * 68)
fails = [(s,p,d) for s,p,d in findings if s == "FAIL"]
warns = [(s,p,d) for s,p,d in findings if s == "WARN"]
print(f"  Pages      : {len(doc)}")
print(f"  FAIL count : {len(fails)}")
print(f"  WARN count : {len(warns)}")
if fails:
    print("\n  FAILURES:")
    for _,p,d in fails:
        print(f"    [p{p}] {d[:120]}")
if warns:
    print("\n  WARNINGS:")
    for _,p,d in warns:
        print(f"    [p{p}] {d[:120]}")
if not fails and not warns:
    print("\n  Document is clean. Ready for submission.")
doc.close()
