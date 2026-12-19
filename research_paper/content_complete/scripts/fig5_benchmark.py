"""Figure 5: Synthetic benchmark confusion matrix and metrics (from actual data)."""
import json, pathlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT = pathlib.Path('.')
bm = json.loads((ROOT / 'docs/evidence/benchmark_results.json').read_text())
cm = bm['confusion_matrix']

TP = cm['true_unstable_tp']     # 652
TN = cm['true_stable_tn']       # 520
FP = cm['false_unstable_fp']    # 29   (classified unstable but truly stable)
FN = cm['false_stable_fn']      # 3    (classified stable but truly unstable)
inconclusive = cm['inconclusive'] # 196
total = 1400

acc = cm['accuracy_decided']
sens = cm['sensitivity_unstable_recall']
spec = cm['specificity_stable_recall']
prec_unstable = cm['precision_unstable']
false_stable_rate = cm['critical_false_stable_rate']
decided = cm['decided_total']
coverage = decided / total

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.5))

# Panel A: Confusion matrix heatmap (decided cases only)
cm_array = np.array([[TN, FP], [FN, TP]])
labels_pred = ['Classified\nSTABLE', 'Classified\nUNSTABLE']
labels_true = ['True\nSTABLE', 'True\nUNSTABLE']

im = ax1.imshow(cm_array, cmap='Blues', vmin=0, vmax=700)
ax1.set_xticks([0, 1])
ax1.set_yticks([0, 1])
ax1.set_xticklabels(labels_pred, fontsize=10)
ax1.set_yticklabels(labels_true, fontsize=10)
for i in range(2):
    for j in range(2):
        v = cm_array[i, j]
        ax1.text(j, i, str(v), ha='center', va='center',
                 fontsize=16, fontweight='bold',
                 color='white' if v > 300 else '#222222')

ax1.set_title(f'(a) Confusion Matrix\n(Decided cases only: N={decided})', fontsize=10, fontweight='bold')
plt.colorbar(im, ax=ax1, fraction=0.046, pad=0.04)

# Panel B: Key metrics
metrics = {
    'Coverage\n(decided/total)': coverage,
    'Accuracy\n(decided)': acc,
    'Sensitivity\n(UNSTABLE recall)': sens,
    'Specificity\n(STABLE recall)': spec,
    'Precision\n(UNSTABLE)': prec_unstable,
    'False-stable rate\n(1 − Prec. STABLE)': false_stable_rate,
}
names = list(metrics.keys())
vals  = list(metrics.values())
colors = ['#4292c6' if v > 0.9 else ('#6baed6' if v > 0.5 else '#fca474') for v in vals]

bars = ax2.barh(range(len(names)), vals, color=colors, edgecolor='#333333', height=0.6)
for i, (b, v) in enumerate(zip(bars, vals)):
    ax2.text(v + 0.005, i, f'{v:.4f}', va='center', fontsize=10, fontweight='bold')

ax2.set_yticks(range(len(names)))
ax2.set_yticklabels(names, fontsize=9.5)
ax2.set_xlim(0, 1.15)
ax2.set_xlabel('Value', fontsize=10)
ax2.set_title(f'(b) Performance Metrics\n(Total evaluations: {total}; Inconclusive: {inconclusive})',
              fontsize=10, fontweight='bold')
ax2.axvline(1.0, color='#888888', linestyle='--', linewidth=0.8)

fig.suptitle('Figure 5: Synthetic Benchmark Evaluation (N=1400 evaluations, B=200 MBB)\n'
             'Note: 100% attribution accuracy applies to single-factor scenarios only; '
             'Case C (joint-effect) not included in attribution denominator',
             fontsize=10.5, fontweight='bold')
plt.tight_layout()
plt.savefig('research_paper/content_complete/figures/fig5_benchmark.png',
            dpi=180, bbox_inches='tight')
print("fig5 saved")
