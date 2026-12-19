"""Figure 2: Forest plot of 22 sensitivity experiments (from actual evidence data)."""
import json, pathlib, math
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

ROOT = pathlib.Path('.')
sr = json.loads((ROOT / 'docs/evidence/sensitivity_results.json').read_text())
exps = sr['experiments']
PROT = 0.010

dim_labels = {
    'temporal_resolution': 'Temporal Resolution',
    'spatial_resolution': 'Spatial Resolution',
    'temporal_window': 'Temporal Window',
    'sampling_density': 'Sampling Density',
    'missing_data': 'Missing Data',
    'observation_subset': 'Spatial Subdomain*',
    'depth_representation': 'Depth Regime',
    'interaction_spatial_temporal': 'Interaction S×T',
    'interaction_window_sampling': 'Interaction W×D',
    'interaction_spatial_subset': 'Interaction S×Sub',
}

color_map = {
    'STABLE': '#2166ac',
    'INCONCLUSIVE': '#d7191c',
    'PHYSICALLY_UNSUPPORTED': '#888888',
}

# Identify family boundaries (y positions where dividers go)
# exps is listed in order; we reverse them for plotting (bottom-up)
rev_exps = list(reversed(exps))
family_breaks = []  # y positions (between rows) where dividers go
prev_dim = None
for idx, exp in enumerate(rev_exps):
    dim = exp['dimension']
    if prev_dim is not None and dim != prev_dim:
        family_breaks.append(idx - 0.5)
    prev_dim = dim

fig, ax = plt.subplots(figsize=(11, 10))

y_ticks = []
y_labels = []

stable_ys = []
inconc_ys = []

for idx, exp in enumerate(rev_exps):
    y = idx
    status = exp['stability_status']
    delta = exp['delta_trend']
    ci_lo = exp['ci_90_lower']
    ci_hi = exp['ci_90_upper']
    dim = exp['dimension']
    eid = exp['experiment_id']
    color = color_map.get(status, '#888888')

    if status == 'PHYSICALLY_UNSUPPORTED' or not math.isfinite(delta):
        ax.scatter(0, y, marker='x', color='#888888', s=60, zorder=3)
        ax.text(0.065, y, 'DATA LIMIT.', va='center', ha='left', fontsize=7.5,
                color='#888888', style='italic')
    else:
        ax.errorbar(delta, y, xerr=[[delta - ci_lo], [ci_hi - delta]],
                    fmt='o', color=color, markersize=5, linewidth=1.2,
                    capsize=3, zorder=3)
        if status == 'STABLE':
            stable_ys.append(y)
        else:
            inconc_ys.append(y)

    label = f'{eid}: {dim_labels.get(dim, dim)}'
    y_ticks.append(y)
    y_labels.append(label)

# Draw family dividers
for yb in family_breaks:
    ax.axhline(yb, color='#aaaaaa', linewidth=0.6, linestyle=':', zorder=1)

# Annotations
if inconc_ys:
    mid_inconc = np.mean(inconc_ys[:9])  # temporal/window/sampling cluster
    ax.annotate('← POWER-LIMITED\n(SE ≫ PROT)', xy=(0.03, mid_inconc),
                xytext=(0.05, mid_inconc),
                fontsize=8, color='#d7191c', style='italic',
                va='center', ha='left')

if stable_ys:
    mid_stable = np.mean(stable_ys)
    ax.annotate('← DECISIVE\n(High TOST power)', xy=(-0.001, mid_stable),
                xytext=(0.02, mid_stable + 1.5),
                fontsize=8, color='#2166ac', style='italic',
                va='center', ha='left',
                arrowprops=dict(arrowstyle='->', color='#2166ac', lw=0.8))

ax.axvline(0, color='black', linewidth=0.8, linestyle='-', alpha=0.5)
ax.axvline(PROT,  color='steelblue', linewidth=1.0, linestyle='--', alpha=0.7)
ax.axvline(-PROT, color='steelblue', linewidth=1.0, linestyle='--', alpha=0.7)

ax.set_yticks(y_ticks)
ax.set_yticklabels(y_labels, fontsize=8)
ax.set_xlabel(r'$\Delta\hat{\beta}_k$ = Alternative trend − Baseline trend (°C/yr)', fontsize=10)
ax.set_title('Sensitivity Experiment Results — 22 Representations\n'
             r'90% CI for $\Delta\hat{\beta}_k$; vertical dashed lines at $\pm$PROT = $\pm$0.010 °C/yr',
             fontsize=11, fontweight='bold')

legend_elements = [
    mpatches.Patch(facecolor='#2166ac', label='STABLE (3) — near-100% TOST power'),
    mpatches.Patch(facecolor='#d7191c', label='INCONCLUSIVE (18) — power-limited'),
    mpatches.Patch(facecolor='#888888', label='DATA LIMIT. (1)'),
    plt.Line2D([0], [0], color='steelblue', linestyle='--', label='PROT = ±0.010 °C/yr'),
]
ax.legend(handles=legend_elements, loc='lower right', fontsize=8, framealpha=0.8)
ax.text(0.01, -0.06, '* Spatial subdomain experiments change the geographic estimand and are not same-estimand stability tests.',
        transform=ax.transAxes, fontsize=7.5, color='#555555', style='italic')

plt.tight_layout()
plt.savefig('research_paper/content_complete/figures/fig2_sensitivity_forest.png',
            dpi=180, bbox_inches='tight')
print("fig2 saved")
