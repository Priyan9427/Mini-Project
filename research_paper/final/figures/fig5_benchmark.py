"""Figure 5: Benchmark confusion matrix and coverage."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

# From docs/evidence/benchmark_results.json -> confusion_matrix
TP = 652   # true_unstable_tp
FP = 29    # false_unstable_fp
TN = 520   # true_stable_tn
FN = 3     # false_stable_fn
INC = 196  # inconclusive
TOTAL = 1400

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 5))

# --- Left: Confusion Matrix heatmap ---
cm = np.array([[TP, FP], [FN, TN]])
labels_pred = ['Pred.\nUnstable', 'Pred.\nStable']
labels_true = ['True\nUnstable', 'True\nStable']

im = ax1.imshow(cm, cmap='Blues', vmin=0, vmax=700)
ax1.set_xticks([0, 1])
ax1.set_yticks([0, 1])
ax1.set_xticklabels(labels_pred, fontsize=10)
ax1.set_yticklabels(labels_true, fontsize=10)
ax1.set_xlabel('Predicted Label (decided subset)', fontsize=10)
ax1.set_title('(a) Confusion Matrix\n(decided cases, N=1,204)', fontsize=10, fontweight='bold')

for i in range(2):
    for j in range(2):
        v = cm[i, j]
        color = 'white' if v > 400 else 'black'
        pct = 100 * v / (TP + FP + TN + FN)
        ax1.text(j, i, f'{v}\n({pct:.1f}%)', ha='center', va='center',
                 fontsize=11, color=color, fontweight='bold')

# Metric annotations
metrics_text = (f"Accuracy = {(TP+TN)/(TP+FP+TN+FN)*100:.1f}%\n"
                f"Sensitivity = {TP/(TP+FN)*100:.1f}%\n"
                f"Specificity = {TN/(TN+FP)*100:.1f}%\n"
                f"False-stable rate = {FN/(TP+FN)*100:.2f}%")
ax1.text(1.6, 0.5, metrics_text, transform=ax1.transData,
         fontsize=8.5, va='center', ha='left',
         bbox=dict(boxstyle='round', facecolor='lightyellow', alpha=0.8))

# --- Right: Coverage and decision pie chart ---
sizes = [TP, TN, FP, FN, INC]
labels_pie = [f'TP: {TP}', f'TN: {TN}', f'FP: {FP}', f'FN: {FN}', f'Inconclusive: {INC}']
colors_pie = ['#2ecc71', '#3498db', '#e67e22', '#e74c3c', '#bdc3c7']
explode = [0.02]*5

wedges, texts, autotexts = ax2.pie(
    sizes, labels=labels_pie, colors=colors_pie, explode=explode,
    autopct='%1.1f%%', startangle=90, textprops={'fontsize': 8})
for at in autotexts:
    at.set_fontsize(8)

ax2.set_title(f'(b) Decision Coverage\nTotal N=1,400 (14 scenarios × 100 seeds, B=200)\n'
              f'Coverage = {(TOTAL-INC)/TOTAL*100:.0f}% decided',
              fontsize=10, fontweight='bold')

plt.suptitle('Synthetic Benchmark Results — OceanX TOST Classifier Performance',
             fontsize=11, fontweight='bold')
plt.tight_layout()
plt.savefig('fig5_benchmark.png', dpi=150, bbox_inches='tight', facecolor='white')
print("fig5_benchmark.png saved")
