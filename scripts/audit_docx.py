"""
Full audit of OceanX_IEEE.docx — tables, paragraphs, forbidden claims, SDR, PROT.
Outputs a structured report to stdout (UTF-8).
"""
import sys, re
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from pathlib import Path
from docx import Document

DOCX = Path(r"research_paper/final/OceanX_IEEE.docx")
doc = Document(str(DOCX))

PASS = "PASS"
FAIL = "FAIL"
WARN = "WARN"

findings = []   # (severity, category, detail)

def flag(sev, cat, detail):
    findings.append((sev, cat, detail))

# ─── helpers ──────────────────────────────────────────────────────────────────

def para_text(p):
    return "".join(r.text for r in p.runs)

def all_para_texts():
    for p in doc.paragraphs:
        yield para_text(p)

def all_cell_texts():
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                yield "\n".join(para_text(p) for p in cell.paragraphs)

def all_texts():
    yield from all_para_texts()
    yield from all_cell_texts()

def any_match(pattern, texts=None):
    """Return first matching (text, match) pair or None."""
    if texts is None:
        texts = all_texts()
    for txt in texts:
        m = re.search(pattern, txt)
        if m:
            return txt, m
    return None

def collect_matches(pattern, texts=None):
    if texts is None:
        texts = list(all_texts())
    hits = []
    for txt in texts:
        for m in re.finditer(pattern, txt):
            hits.append((txt[:120].replace('\n', ' '), m.group()))
    return hits

# ═══════════════════════════════════════════════════════════════════════════════
# A. STALE LABELS
# ═══════════════════════════════════════════════════════════════════════════════
print("=" * 70)
print("A. STALE LABEL SCAN (tables + paragraphs)")
print("=" * 70)

STALE_PATTERNS = {
    "90-day cadence":         r"90-day\s+cadence",
    "JJAS/DJF season":        r"\bJJAS\b|\bDJF\b(?!\s+season\s+has)",
    "50/25% sample":          r"50\s*%\s*,\s*25\s*%|25\s*%\s*(and|,)\s*10\s*%\s*sampling",
    "20/40% dropout":         r"20\s*%\s*(and|,)\s*40\s*%\s*dropout|40\s*%\s*missing",
    "3/(652) denom":          r"3\s*/\s*\(\s*652\s*\)",
}
for label, pat in STALE_PATTERNS.items():
    hits = collect_matches(pat)
    if hits:
        for ctx, m in hits:
            flag(FAIL, "stale-label", f"{label}: found '{m}' in: {ctx[:80]}")
        print(f"  FAIL  {label}: {len(hits)} occurrence(s)")
    else:
        print(f"  PASS  {label}: not found")

# ═══════════════════════════════════════════════════════════════════════════════
# B. TABLE CELL AUDIT — every table in document
# ═══════════════════════════════════════════════════════════════════════════════
print()
print("=" * 70)
print("B. TABLE-BY-TABLE CELL AUDIT")
print("=" * 70)

for ti, table in enumerate(doc.tables):
    print(f"\n  Table {ti+1} ({len(table.rows)} rows × {len(table.columns)} cols)")
    for ri, row in enumerate(table.rows):
        row_texts = ["\n".join(para_text(p) for p in cell.paragraphs).strip()
                     for cell in row.cells]
        # Check for stale content in every cell
        row_flat = " | ".join(row_texts)
        stale_hits = []
        for label, pat in STALE_PATTERNS.items():
            if re.search(pat, row_flat):
                stale_hits.append(label)
        if stale_hits:
            flag(FAIL, "table-stale", f"Table {ti+1} row {ri+1}: {stale_hits} in: {row_flat[:100]}")
            print(f"    FAIL row {ri+1:2d}: STALE {stale_hits} | {row_flat[:90]}")
        else:
            # Only print non-empty rows at a summary level
            if any(t.strip() for t in row_texts):
                pass  # silent pass for clean rows

# ═══════════════════════════════════════════════════════════════════════════════
# C. FORBIDDEN CLAIM SCAN
# ═══════════════════════════════════════════════════════════════════════════════
print()
print("=" * 70)
print("C. FORBIDDEN CLAIM SCAN")
print("=" * 70)

FORBIDDEN = {
    "Unconditional warming (no hedge)": (
        r"warming\s+trend\s+(of|is|shows?|confirm|establish|demonstrat)",
        # Allowed: "not robustly established", "sensitive to bandwidth"
        # Forbidden: unhedged "warming trend of +0.08 is established" etc.
    ),
    "INCONCLUSIVE = stable/no instability": (
        r"INCONCLUSIVE\b.{0,80}(stable|equivalent|no\s+instab|absence\s+of\s+instab)",
    ),
    "RSI = moderate stability": (
        r"RSI\b.{0,80}(moderate|strong|high)\s+stability",
    ),
    "Scientifically validated (affirmative)": (
        r"scientifically\s+validated(?!\s*=\s*0|\s+count)(?!\s+climate|\s+ocean)",
    ),
    "ARGO = independent validation (affirmative)": (
        r"ARGO.{0,60}independent\s+validat",
    ),
    "N_eff = 6.4": (
        r"N_eff\s*[=≈]\s*6\.4|effective\s+sample\s+size\s*(of\s+)?(approximately\s+)?6",
    ),
    "Model A biased (direct claim)": (
        r"Model\s+A\s+is\s+biased|upward\s+bias\s+in.{0,30}Model\s+A",
    ),
    "Coverage < 95% (stale claim)": (
        r"coverage\s+below\s+95|below.{0,10}nominal\s+coverage",
    ),
    "Minimum record length in years": (
        r"minimum\s+(of\s+)?\d{3,}\s+years\s+(of\s+)?record",
    ),
    "Depth stability tested (affirmative)": (
        r"depth\s+(stability|sensitivity)\s+(was\s+)?tested",
    ),
    "Multisource comparison performed (affirmative)": (
        r"multisource\s+comparison\s+(was\s+)?performed",
    ),
}

all_txt_list = list(all_texts())
for claim, patterns in FORBIDDEN.items():
    if isinstance(patterns, tuple):
        pat = patterns[0]
    else:
        pat = patterns
    hits = collect_matches(pat, all_txt_list)
    # Filter out safe negations
    safe_negations = ["not robustly", "not establish", "does not constitute",
                      "not independent", "is not", "must not", "cannot",
                      "not validated", "=0", "= 0", "SCIENTIFICALLY_VALIDATED = 0"]
    real_hits = []
    for ctx, m in hits:
        ctx_lower = ctx.lower()
        is_negated = any(neg.lower() in ctx_lower for neg in safe_negations)
        if not is_negated:
            real_hits.append((ctx, m))

    if real_hits:
        for ctx, m in real_hits:
            flag(FAIL, "forbidden-claim", f"{claim}: '{m}' in: {ctx[:100]}")
        print(f"  FAIL  {claim}: {len(real_hits)} hit(s)")
        for ctx, m in real_hits[:2]:
            print(f"        -> '{m}' in: {ctx[:90]}")
    else:
        print(f"  PASS  {claim}")

# ═══════════════════════════════════════════════════════════════════════════════
# D. SDR-012 AND PROT FRAMING
# ═══════════════════════════════════════════════════════════════════════════════
print()
print("=" * 70)
print("D. SDR-012 AND PROT FRAMING")
print("=" * 70)

# SDR-012 should not appear as a bibliography/citation key
sdr_hits = collect_matches(r"SDR-012|SDR012")
if sdr_hits:
    for ctx, m in sdr_hits:
        # Check if it looks like a bibliography item or citation
        is_biblio = any(kw in ctx.lower() for kw in ["[sdr", "cite{sdr", "doi:", "journal", "volume", "pages"])
        if is_biblio:
            flag(FAIL, "sdr-citation", f"SDR-012 appears as bibliography entry: {ctx[:100]}")
            print(f"  FAIL  SDR-012 appears as bibliography/citation: {ctx[:90]}")
        else:
            print(f"  PASS  SDR-012 present as internal note (not bibliography): {ctx[:70]}")
else:
    print(f"  PASS  SDR-012: not referenced (no citation risk)")

# PROT must be described as exploratory
prot_ok = any(
    re.search(r"PROT.{0,80}exploratory|exploratory.{0,80}PROT|\u00b10\.010.{0,80}exploratory", txt)
    for txt in all_txt_list
)
if prot_ok:
    print(f"  PASS  PROT ±0.010 °C/yr framed as exploratory")
else:
    flag(WARN, "prot-framing", "Cannot confirm PROT described as exploratory")
    print(f"  WARN  PROT exploratory framing not confirmed — check manually")

# ═══════════════════════════════════════════════════════════════════════════════
# E. GOVERNANCE DISCLOSURES
# ═══════════════════════════════════════════════════════════════════════════════
print()
print("=" * 70)
print("E. GOVERNANCE DISCLOSURES")
print("=" * 70)

gov_checks = {
    "INCONCLUSIVE overall status": r"INCONCLUSIVE",
    "CALIBRATION_NOT_ACCEPTED":    r"CALIBRATION.{0,10}NOT.{0,10}ACCEPTED|NOT ACCEPTED",
    "SCIENTIFICALLY_VALIDATED = 0": r"SCIENTIFICALLY_VALIDATED\s*=\s*0|scientifically validated.{0,30}not",
    "RSI design ceiling ~0.60":    r"ceiling|design.{0,20}ceiling|0\.60\b",
    "temporal scores <= 0.20":     r"0\.20.{0,30}(weekly|monthly|INCONCLUSIVE\s+cap)|score.{0,10}0\.20",
}
for label, pat in gov_checks.items():
    if any(re.search(pat, txt, re.IGNORECASE) for txt in all_txt_list):
        print(f"  PASS  {label}")
    else:
        flag(WARN, "governance", f"Cannot confirm: {label}")
        print(f"  WARN  {label}: not found — verify manually")

# ═══════════════════════════════════════════════════════════════════════════════
# F. KEY NUMBERS SPOT-CHECK
# ═══════════════════════════════════════════════════════════════════════════════
print()
print("=" * 70)
print("F. KEY NUMBERS SPOT-CHECK")
print("=" * 70)

NUMBER_CHECKS = {
    "Baseline trend +0.080738":     r"0\.080738",
    "HAC SE 0.025396":              r"0\.025396",
    "RSI 0.599558":                 r"0\.599558",
    "Model B trend +0.057467":      r"0\.057467",
    "Model B p(90)=0.02468":        r"0\.02468",
    "Calibration 1.5068%":          r"1\.5068",
    "False-stable 3/655":           r"3\s*/\s*655",
    "ARGO MAE 0.166129":            r"0\.166129",
    "EXP_T01 SE 0.0818":            r"0\.0818|0\.08176",
    "EXP_S01 SE 5.4e-5":            r"5\.4\s*[×x\*]\s*10|5\.4e-5|5\.4\u00d710",
    "14-day fortnightly present":   r"14-day\s+fortnightly",
    "2021-2023 window present":     r"2021.{0,3}2023",
    "15% dropout present":          r"15\s*%\s*(monsoon|dropout|cloud)",
    "30% dropout present":          r"30\s*%\s*(monsoon|dropout|cloud)",
}

for label, pat in NUMBER_CHECKS.items():
    found = any(re.search(pat, txt) for txt in all_txt_list)
    status = PASS if found else FAIL
    if not found:
        flag(FAIL, "number-check", f"{label}: not found")
    print(f"  {status}  {label}")

# ═══════════════════════════════════════════════════════════════════════════════
# G. FIGURE CAPTION SCAN
# ═══════════════════════════════════════════════════════════════════════════════
print()
print("=" * 70)
print("G. FIGURE CAPTION SCAN (paragraphs containing 'Fig.')")
print("=" * 70)

caption_paras = [pt for pt in all_para_texts() if re.search(r'\bFig\.?\s*\d', pt, re.IGNORECASE)]
if not caption_paras:
    print("  INFO  No 'Fig. N' paragraphs found (captions may be inline text)")
for cp in caption_paras:
    stale_in_cap = []
    for label, pat in STALE_PATTERNS.items():
        if re.search(pat, cp):
            stale_in_cap.append(label)
    if stale_in_cap:
        flag(FAIL, "caption-stale", f"Caption stale: {stale_in_cap} in: {cp[:100]}")
        print(f"  FAIL  STALE {stale_in_cap}: {cp[:90]}")
    else:
        print(f"  PASS  {cp[:90]}")

# ═══════════════════════════════════════════════════════════════════════════════
# H. SUMMARY
# ═══════════════════════════════════════════════════════════════════════════════
print()
print("=" * 70)
print("H. SUMMARY")
print("=" * 70)
failures = [(s,c,d) for s,c,d in findings if s == FAIL]
warnings = [(s,c,d) for s,c,d in findings if s == WARN]
print(f"  FAIL count : {len(failures)}")
print(f"  WARN count : {len(warnings)}")
if failures:
    print()
    print("  FAILURES:")
    for _,cat,detail in failures:
        print(f"    [{cat}] {detail[:120]}")
if warnings:
    print()
    print("  WARNINGS:")
    for _,cat,detail in warnings:
        print(f"    [{cat}] {detail[:120]}")
if not failures and not warnings:
    print()
    print("  All checks passed. Document is ready for submission checklist.")
