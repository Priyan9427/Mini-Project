"""Figure 5: Synthetic benchmark confusion matrix and metrics — publication-quality."""
import json, pathlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

plt.rcParams.update({
    'font.family': 'serif',
    'font.size': 10,
    'axes.labelsize': 11,
    'axes.titlesize': 11,
    'xtick.labelsize': 10,
    'ytick.labelsize': 9.5,
    'legend.fontsize': 9,
    'figure.dpi': 150,
    'savefig.dpi': 300,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'axes.linewidth': 0.9,
})

OCEAN_BLUE   = '#005891'
STABLE_GREEN = '#0e7a42'
INC_AMBER    = '#b46400'
FAIL_RED     = '#a51c1c'
LIGHT_BLUE   = '#dbeafe'

ROOT = pathlib.Path('.')
bm = json.loads((ROOT / 'docs/evidence/benchmark_results.json').read_text())
cm = bm['confusion_matrix']

TP = cm['true_unstable_tp']      # 652
TN = cm['true_stable_tn']        # 520
FP = cm['false_unstable_fp']     # 29
FN = cm['false_stable_fn']       # 3
inconclusive = cm['inconclusive'] # 196
total = 1400

acc              = cm['accuracy_decided']
sens             = cm['sensitivity_unstable_recall']
spec             = cm['specificity_stable_recall']
prec_unstable    = cm['precision_unstable']
false_stable_rate = cm['critical_false_stable_rate']
decided          = cm['decided_total']
coverage         = decided / total

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
fig.patch.set_facecolor('#fafafa')

# ── Panel A: Confusion Matrix ─────────────────────────────────────────────────
cm_array = np.array([[TN, FP], [FN, TP]])
row_totals = cm_array.sum(axis=1, keepdims=True)
cm_pct = cm_array / row_totals * 100

from matplotlib.colors import LinearSegmentedColormap
cmap_pass = LinearSegmentedColormap.from_list(
    'custom_blue', ['#f0f8ff', '#1a5faf'])

im = ax1.imshow(cm_array, cmap=cmap_pass, vmin=0, vmax=700, aspect='auto')

for i in range(2):
    for j in range(2):
        v = cm_array[i, j]
        pct = cm_pct[i, j]
        text_color = 'white' if v > 350 else '#1a1a1a'
        ax1.text(j, i - 0.12, str(v),
                 ha='center', va='center',
                 fontsize=22, fontweight='bold', color=text_color)
        ax1.text(j, i + 0.22, f'({pct:.1f}%)',
                 ha='center', va='center',
                 fontsize=10, color=text_color, style='italic')

pred_labels = ['Classified\nSTABLE', 'Classified\nUNSTABLE']
true_labels = ['True STABLE', 'True UNSTABLE']
ax1.set_xticks([0, 1])
ax1.set_yticks([0, 1])
ax1.set_xticklabels(pred_labels, fontsize=10, fontweight='bold')
ax1.set_yticklabels(true_labels, fontsize=10, fontweight='bold')
ax1.set_xlabel('Predicted Label', fontsize=11, labelpad=8)
ax1.set_ylabel('True Label', fontsize=11, labelpad=8)
ax1.set_title(f'(a) Confusion Matrix\n(Decided cases: N = {decided} of {total})',
              fontsize=11, fontweight='bold')

# Highlight FN cell (most critical)
from matplotlib.patches import Rectangle
ax1.add_patch(Rectangle((-0.5, 0.5), 1, 1,
                         fill=False, edgecolor=FAIL_RED, linewidth=3, zorder=5))
ax1.text(0, 1.42, f'False-stable\nrate = {false_stable_rate:.2%}',
         ha='center', va='bottom', fontsize=8.5, color=FAIL_RED, fontweight='bold')

plt.colorbar(im, ax=ax1, fraction=0.046, pad=0.04, label='Count')

# Summary stats below matrix
ax1.text(0.5, -0.18,
         f'INCONCLUSIVE: {inconclusive} ({inconclusive/total:.0%} of {total} total)',
         transform=ax1.transAxes, ha='center', fontsize=9,
         color=INC_AMBER, style='italic')

# ── Panel B: Performance Metrics ─────────────────────────────────────────────
metrics = [
    ('Coverage (decided/total)',        coverage,         OCEAN_BLUE),
    ('Accuracy (decided)',              acc,              STABLE_GREEN),
    ('Sensitivity (UNSTABLE recall)',   sens,             STABLE_GREEN),
    ('Specificity (STABLE recall)',     spec,             OCEAN_BLUE),
    ('Precision (UNSTABLE)',            prec_unstable,    OCEAN_BLUE),
    ('False-stable rate',               false_stable_rate, FAIL_RED),
]
names_m = [m[0] for m in metrics]
vals    = [m[1] for m in metrics]
colors  = [m[2] for m in metrics]

y_pos = np.arange(len(names_m))
bars = ax2.barh(y_pos, vals, color=colors, alpha=0.85,
                edgecolor='white', height=0.65, linewidth=0.8)

for i, (b, v) in enumerate(zip(bars, vals)):
    xoff = v + 0.008
    ax2.text(xoff, i, f'{v:.1%}',
             va='center', fontsize=10, fontweight='bold',
             color=colors[i])

# Reference line at 1.0
ax2.axvline(1.0, color='#bbbbbb', linestyle='--', linewidth=0.9, zorder=1)

ax2.set_yticks(y_pos)
ax2.set_yticklabels(names_m, fontsize=9.5)
ax2.set_xlim(0, 1.22)
ax2.set_xlabel('Metric Value', fontsize=11)
ax2.set_title(
    f'(b) Performance Metrics\n(Total evaluations: {total}; B = 200 MBB)',
    fontsize=11, fontweight='bold')
ax2.grid(True, axis='x', alpha=0.25, linewidth=0.5)
ax2.set_facecolor('#fefefe')

# Key callout
ax2.text(0.98, 0.02,
         '97.3% accuracy on decided cases\n100% attribution accuracy†',
         transform=ax2.transAxes, ha='right', va='bottom',
         fontsize=9, color=STABLE_GREEN, fontweight='bold',
         bbox=dict(boxstyle='round,pad=0.35', facecolor='#e8f5e9',
                   edgecolor=STABLE_GREEN, alpha=0.9))

fig.suptitle(
    'Synthetic Benchmark Evaluation: N = 1,400 Evaluations (14 scenarios \u00d7 100 seeds)\n'
    '\u2020 Attribution accuracy of 100% applies to single-factor scenarios only; '
    'joint-effect (Case C) excluded from attribution denominator.',
    fontsize=10.5, fontweight='bold', y=1.01
)
plt.tight_layout()
plt.savefig('research_paper/content_complete/figures/fig5_benchmark.png',
            dpi=300, bbox_inches='tight')
print("fig5 saved")
