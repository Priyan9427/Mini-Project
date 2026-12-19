"""Figure 2: 22 sensitivity experiment results (Δtrend with 90% CI)."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

# Data from docs/evidence/sensitivity_results.json
# (experiment_id, name_short, delta, ci90_lower, ci90_upper, status, dimension)
experiments = [
    # Temporal resolution
    ("EXP_T01", "Weekly cadence", -0.00153, -0.136, 0.133, "INCONCLUSIVE", "Temporal Res."),
    ("EXP_T02", "Monthly cadence", 0.00108, -0.128, 0.130, "INCONCLUSIVE", "Temporal Res."),
    ("EXP_T03", "Fortnightly", -0.00370, -0.135, 0.128, "INCONCLUSIVE", "Temporal Res."),
    # Spatial resolution
    ("EXP_S01", "0.50° coarsening", -0.0000342, -0.000122, 0.0000539, "STABLE", "Spatial Res."),
    ("EXP_S02", "1.00° coarsening", 9.94e-6, -0.000143, 0.000163, "STABLE", "Spatial Res."),
    ("EXP_S03", "2.00° coarsening", -6.87e-6, -0.000392, 0.000378, "STABLE", "Spatial Res."),
    # Temporal windows
    ("EXP_W01", "Early window 2021-23", -0.04412, -0.268, 0.179, "INCONCLUSIVE", "Temporal Win."),
    ("EXP_W02", "Late window 2023-25", 0.04520, -0.164, 0.254, "INCONCLUSIVE", "Temporal Win."),
    ("EXP_W03", "4-yr window 2021-24", 0.07251, -0.0897, 0.235, "INCONCLUSIVE", "Temporal Win."),
    # Sampling density
    ("EXP_D01", "3-day sampling", 0.0000230, -0.135, 0.135, "INCONCLUSIVE", "Sampling"),
    ("EXP_D02", "5-day sampling", -0.00102, -0.134, 0.132, "INCONCLUSIVE", "Sampling"),
    ("EXP_D03", "10-day sampling", -0.00812, -0.143, 0.127, "INCONCLUSIVE", "Sampling"),
    # Missing data
    ("EXP_M01", "15% dropout", 0.000977, -0.134, 0.136, "INCONCLUSIVE", "Missing Data"),
    ("EXP_M02", "30% dropout", -0.00116, -0.137, 0.135, "INCONCLUSIVE", "Missing Data"),
    # Observation subsets
    ("EXP_SUB01", "SW Monsoon (Jun-Sep)", -0.03997, -0.144, 0.0639, "INCONCLUSIVE", "Obs. Subset"),
    ("EXP_SUB02", "NE Monsoon (Nov-Feb)", -0.00729, -0.121, 0.107, "INCONCLUSIVE", "Obs. Subset"),
    ("EXP_SUB03", "Coastal (80-84°E)", 0.01511, -0.00231, 0.0325, "INCONCLUSIVE", "Obs. Subset"),
    ("EXP_SUB04", "Open ocean (85-90°E)", -0.01252, -0.0247, -0.000354, "INCONCLUSIVE", "Obs. Subset"),
    # Interactions
    ("EXP_INT01", "1°×Monthly", 0.00109, -0.128, 0.130, "INCONCLUSIVE", "Interaction"),
    ("EXP_INT02", "3yr×5-day", -0.04377, -0.262, 0.174, "INCONCLUSIVE", "Interaction"),
    ("EXP_INT03", "1°×Open ocean", -0.01252, -0.0247, -0.000354, "INCONCLUSIVE", "Interaction"),
    # Depth
    ("EXP_DEP01", "Depth (unsupported)", 0, 0, 0, "PHYSICALLY_UNSUPPORTED", "Depth"),
]

n = len(experiments)
ids = [e[0] for e in experiments]
names = [e[1] for e in experiments]
deltas = np.array([e[2] for e in experiments])
ci_lo = np.array([e[3] for e in experiments])
ci_hi = np.array([e[4] for e in experiments])
statuses = [e[5] for e in experiments]

colors = {'STABLE': '#2ecc71', 'INCONCLUSIVE': '#7f8c8d', 'PHYSICALLY_UNSUPPORTED': '#e74c3c'}
point_colors = [colors[s] for s in statuses]

fig, ax = plt.subplots(figsize=(9, 11))
y_pos = np.arange(n)[::-1]

for i, (y, delta, lo, hi, status) in enumerate(zip(y_pos, deltas, ci_lo, ci_hi, statuses)):
    if status == 'PHYSICALLY_UNSUPPORTED':
        ax.scatter(0, y, marker='x', s=60, color=colors[status], zorder=3)
        continue
    err_lo = delta - lo
    err_hi = hi - delta
    ax.errorbar(delta, y, xerr=[[err_lo], [err_hi]],
                fmt='o', color=point_colors[i], markersize=5,
                elinewidth=1.2, capsize=3, ecolor=point_colors[i], zorder=3)

# PROT lines
ax.axvline(0.010, color='navy', linestyle='--', linewidth=1, alpha=0.7, label='PROT=±0.010°C/yr')
ax.axvline(-0.010, color='navy', linestyle='--', linewidth=1, alpha=0.7)
ax.axvline(0, color='black', linestyle='-', linewidth=0.5, alpha=0.5)

ax.set_yticks(y_pos)
ax.set_yticklabels(names, fontsize=7.5)
ax.set_xlabel('Δtrend (°C/yr) with 90% CI', fontsize=10)
ax.set_title('Sensitivity Experiment Results: 22 Representation Comparisons\nBay of Bengal OISST 2021–2025',
             fontsize=10, fontweight='bold')
ax.set_xlim(-0.45, 0.45)

# Legend
from matplotlib.lines import Line2D
legend_elements = [
    Line2D([0], [0], marker='o', color='w', markerfacecolor='#2ecc71', markersize=8, label='STABLE (n=3)'),
    Line2D([0], [0], marker='o', color='w', markerfacecolor='#7f8c8d', markersize=8, label='INCONCLUSIVE (n=18)'),
    Line2D([0], [0], marker='x', color='#e74c3c', markersize=8, label='PHYSICALLY_UNSUPPORTED (n=1)'),
    Line2D([0], [0], linestyle='--', color='navy', linewidth=1, label='PROT = ±0.010 °C/yr'),
]
ax.legend(handles=legend_elements, loc='lower right', fontsize=8)
ax.grid(axis='x', alpha=0.3)
plt.tight_layout()
plt.savefig('fig2_sensitivity_results.png', dpi=150, bbox_inches='tight', facecolor='white')
print("fig2_sensitivity_results.png saved")
