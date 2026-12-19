"""Figure 1: OceanX Architecture and Evidence Flow diagram."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

fig, ax = plt.subplots(figsize=(8, 10))
ax.set_xlim(0, 10)
ax.set_ylim(0, 14)
ax.axis('off')

def box(ax, x, y, w, h, text, color='#D6E8F7', fontsize=8.5, bold=False):
    rect = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.1",
                          facecolor=color, edgecolor='#2C5F8A', linewidth=1.2)
    ax.add_patch(rect)
    weight = 'bold' if bold else 'normal'
    ax.text(x + w/2, y + h/2, text, ha='center', va='center',
            fontsize=fontsize, fontweight=weight, wrap=True,
            multialignment='center')

def arrow(ax, x1, y1, x2, y2):
    ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle='->', color='#2C5F8A', lw=1.5))

# Title
ax.text(5, 13.5, 'OceanX Framework: Evidence Flow', ha='center', va='center',
        fontsize=11, fontweight='bold')

# Layer 1: Data
box(ax, 1, 12, 8, 0.8, 'NOAA OISST v2.1 — 1,826 daily files, Bay of Bengal 5–15°N 80–90°E (2021–2025)',
    color='#E8F4E8', fontsize=8, bold=True)

arrow(ax, 5, 12, 5, 11.4)

# Layer 2: Ingestion
box(ax, 1.5, 10.5, 7, 0.8, 'Ingestion & QC\nLand-sea mask (1,517 ocean cells) — no gap-filling')

arrow(ax, 5, 10.5, 5, 9.9)

# Layer 3: Representation generators
box(ax, 0.5, 8.6, 9, 1.2,
    'Representation Generators\nSpatial coarsening | Temporal aggregation | Sampling | Windows | Subdomains\n(5 of 7 dimensions executable)',
    color='#FFF3CD', bold=True)

arrow(ax, 5, 8.6, 5, 8.0)

# Layer 4: Regional aggregation
box(ax, 1.5, 7.1, 7, 0.8,
    'Regional Area-Weighted Aggregation\nT̂(t) = Σ Aᵢ·Tᵢ(t) / Σ Aᵢ   [dynamic valid-ocean denominator]')

arrow(ax, 5, 7.1, 5, 6.5)

# Layer 5: Regression
box(ax, 1.5, 5.6, 7, 0.8,
    'Annual Harmonic OLS Regression\ny(t) = β₀ + β₁t + β₂cos(2πt) + β₃sin(2πt)')

arrow(ax, 5, 5.6, 5, 5.0)

# Layer 6: Inference
box(ax, 1.5, 4.1, 7, 0.8,
    'HAC + MBB Inference\nNewey-West (m=8 lags @ N=1826) | Politis-White block length | B=200 replications')

arrow(ax, 5, 4.1, 5, 3.5)

# Layer 7: TOST
box(ax, 1.5, 2.6, 7, 0.8,
    'TOST Equivalence Test  (PROT = ±0.010 °C/yr, exploratory)\nSTABLE | INCONCLUSIVE | UNSTABLE | DIRECTIONAL_REVERSAL',
    color='#FFF3CD')

arrow(ax, 5, 2.6, 5, 2.0)

# Layer 8: RSI
box(ax, 1.5, 1.1, 7, 0.8,
    'RSI Option A = 0.5996 (provisional)\nCoverage-discounted mean of 4 representation scores',
    color='#F0E8FF', bold=True)

# Governance badge
box(ax, 7.5, 0.1, 2.3, 0.8,
    'Governance:\nINCONCLUSIVE\nCALIB_NOT_ACCEPTED',
    color='#FFCCCC', fontsize=7)

plt.tight_layout()
plt.savefig('fig1_architecture.png', dpi=150, bbox_inches='tight',
            facecolor='white')
print("fig1_architecture.png saved")
