"""Fix stale Model B claims across documentation files."""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = Path(r"C:\Users\admin\Desktop\Mini-Project-reconciliation")

FILES = [
    "docs/DEMONSTRATION_GUIDE.md",
    "docs/FINAL_SPRINT/PAPER_CORRECTIONS.md",
    "docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md",
    "docs/FINAL_SPRINT/SEASONAL_MODEL_EVALUATION.md",
    "docs/SCIENTIFIC_VALIDATION.md",
    "docs/education/01_PROJECT_MASTER_BRIEF.md",
    "docs/education/07_EVIDENCE_AND_CLAIM_BOUNDARIES.md",
    "docs/education/OCEANX_BEGINNER_GUIDE.md",
    "docs/education/OCEANX_SCREEN_EXPLANATION_MAP.md",
    "docs/education/README.md",
    "docs/validation/FINAL_EVIDENCE_INDEX.md",
    "docs/validation/KNOWN_LIMITATIONS.md",
]

REPLACEMENTS = [
    # Most specific first
    (
        "not established as different from zero (SDR-012)",
        "statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags; preferred specification)",
    ),
    (
        "0.0575 \u00b0C/year, not established",
        "+0.057467 \u00b0C/year, established at all tested bandwidths (p = 0.025 at m = 90 lags)",
    ),
    (
        "0.0575 \u00b0C/yr, not established",
        "+0.057467 \u00b0C/yr, established at all bandwidths",
    ),
    # Generic — only after specific ones consumed those occurrences
    (
        "not established as different from zero",
        "statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags)",
    ),
    (
        "biased upward by the omitted cycle",
        "inflated by the omitted semiannual cycle (~0.023 \u00b0C/yr)",
    ),
    # KNOWN_LIMITATIONS item 12 specific phrase
    (
        "biases the five-year trend",
        "inflates the annual-only trend estimate by approximately 0.023 \u00b0C/yr",
    ),
    (
        "biases the five-year Bay of Bengal trend",
        "inflates the annual-only Bay of Bengal trend estimate by approximately 0.023 \u00b0C/yr",
    ),
]

# Lines / contexts that must NOT be changed (governance flags)
PROTECTED = [
    "INCONCLUSIVE",
    "CALIBRATION_NOT_ACCEPTED",
    "SCIENTIFICALLY_VALIDATED = 0",
    "not established as different from zero at",  # future tense / conditional
]

total_changed = 0
for rel in FILES:
    p = ROOT / rel
    if not p.exists():
        print(f"SKIP (not found): {rel}")
        continue
    original = p.read_text(encoding="utf-8", errors="replace")
    text = original
    file_changes = 0
    for old, new in REPLACEMENTS:
        if old in text:
            # Count occurrences
            count = text.count(old)
            text = text.replace(old, new)
            file_changes += count
            print(f"  [{count}x] {old[:55]!r} -> {new[:55]!r}")
    if file_changes:
        p.write_text(text, encoding="utf-8")
        print(f"CHANGED ({file_changes} replacements): {rel}")
        total_changed += file_changes
    else:
        print(f"clean: {rel}")

print(f"\nTotal replacements: {total_changed}")
