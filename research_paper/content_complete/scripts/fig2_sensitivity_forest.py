"""Figure 2: Forest plot of 22 sensitivity experiments — publication-quality."""
import json, pathlib, math
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

plt.rcParams.update({
    'font.family': 'serif',
    'font.size': 10,
    'axes.labelsize': 11,
    'axes.titlesize': 12,
    'xtick.labelsize': 9,
    'ytick.labelsize': 9,
    'legend.fontsize': 9,
    'figure.dpi': 150,
    'savefig.dpi': 300,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'axes.linewidth': 0.8,
    'grid.alpha': 0.3,
    'grid.linewidth': 0.5,
})

OCEAN_BLUE  = '#005891'
STABLE_GREEN = '#0e7a42'
INC_AMBER   = '#b46400'
FAIL_RED    = '#a51c1c'
LIGHT_GRAY  = '#cccccc'

ROOT = pathlib.Path('.')
sr = json.loads((ROOT / 'docs/evidence/sensitivity_results.json').read_text())
exps = sr['experiments']
PROT = 0.010

dim_labels = {
    'temporal_resolution':        'Temporal Resolution',
    'spatial_resolution':         'Spatial Resolution',
    'temporal_window':            'Temporal Window',
    'sampling_density':           'Sampling Density',
    'missing_data':               'Missing Data',
    'observation_subset':         'Spatial Subdomain\u2020',
    'depth_representation':       'Depth Regime',
    'interaction_spatial_temporal':'Interaction S\u00d7T',
    'interaction_window_sampling': 'Interaction W\u00d7D',
    'interaction_spatial_subset':  'Interaction S\u00d7Sub',
}

dim_order = [
    'spatial_resolution',
    'temporal_resolution',
    'temporal_window',
    'sampling_density',
    'missing_data',
    'observation_subset',
    'depth_representation',
    'interaction_spatial_temporal',
    'interaction_window_sampling',
    'interaction_spatial_subset',
]

# sort experiments by dimension order then experiment_id
def dim_sort_key(exp):
    dim = exp['dimension']
    return (dim_order.index(dim) if dim in dim_order else 99, exp['experiment_id'])

sorted_exps = sorted(exps, key=dim_sort_key)
rev_exps = list(reversed(sorted_exps))

# background shading groups
dim_groups = []
prev_dim = None
grp_start = 0
for idx, exp in enumerate(rev_exps):
    d = exp['dimension']
    if d != prev_dim:
        if prev_dim is not None:
            dim_groups.append((grp_start, idx - 1, prev_dim))
        grp_start = idx
        prev_dim = d
dim_groups.append((grp_start, len(rev_exps) - 1, prev_dim))

BG_COLORS = ['#f0f8ff', '#fafff0', '#f0f8ff', '#fafff0', '#f0f8ff',
             '#fafff0', '#f0f8ff', '#fafff0', '#f0f8ff', '#fafff0']

fig, ax = plt.subplots(figsize=(12, 10))

# Draw dimension background bands
for gi, (y_lo, y_hi, dim) in enumerate(dim_groups):
    color = BG_COLORS[gi % len(BG_COLORS)]
    ax.axhspan(y_lo - 0.45, y_hi + 0.45, color=color, alpha=0.55, zorder=0)

# PROT shaded region
ax.axvspan(-PROT, PROT, alpha=0.08, color=OCEAN_BLUE, zorder=0)

y_ticks = []
y_labels = []

for idx, exp in enumerate(rev_exps):
    y = idx
    status = exp['stability_status']
    delta = exp.get('delta_trend', float('nan'))
    ci_lo = exp.get('ci_90_lower', float('nan'))
    ci_hi = exp.get('ci_90_upper', float('nan'))
    dim = exp['dimension']
    eid = exp['experiment_id']

    if status == 'PHYSICALLY_UNSUPPORTED' or not math.isfinite(delta):
        ax.scatter(0, y, marker='x', color=LIGHT_GRAY, s=80, linewidths=2, zorder=3)
        ax.text(0.062, y, 'DATA LIMIT.', va='center', ha='left',
                fontsize=8, color='#888888', style='italic')
        marker_color = LIGHT_GRAY
        ci_color = LIGHT_GRAY
        lw = 0.0
    elif status == 'STABLE':
        marker_color = STABLE_GREEN
        ci_color = STABLE_GREEN
        lw = 2.2
        ax.errorbar(delta, y,
                    xerr=[[delta - ci_lo], [ci_hi - delta]],
                    fmt='o', color=STABLE_GREEN, markersize=8,
                    linewidth=lw, capsize=4, capthick=2, zorder=3,
                    markeredgecolor='white', markeredgewidth=0.8)
        # Highlight STABLE rows
        ax.axhspan(y - 0.4, y + 0.4, color='#c8f5d8', alpha=0.6, zorder=1)
        ax.text(PROT * 1.3, y, '** STABLE **', va='center', ha='left',
                fontsize=8, color=STABLE_GREEN, fontweight='bold')
    else:
        marker_color = INC_AMBER
        ci_color = '#c8a000'
        lw = 1.4
        ax.errorbar(delta, y,
                    xerr=[[delta - ci_lo], [ci_hi - delta]],
                    fmt='o', color=INC_AMBER, markersize=5,
                    linewidth=lw, capsize=3, capthick=1.2, zorder=3,
                    markeredgecolor='white', markeredgewidth=0.6)

    label = f'{eid}  {dim_labels.get(dim, dim)}'
    y_ticks.append(y)
    y_labels.append(label)

# Dimension group labels (right margin)
for gi, (y_lo, y_hi, dim) in enumerate(dim_groups):
    mid_y = (y_lo + y_hi) / 2
    ax.text(0.195, (mid_y + 0.5) / (len(rev_exps) + 0.5),
            dim_labels.get(dim, dim).replace('\u2020', ''),
            transform=ax.transAxes,
            fontsize=7.5, color='#444', ha='left', va='center',
            style='italic')

ax.axvline(0,     color='#333333', linewidth=0.9, linestyle='-',  alpha=0.6, zorder=2)
ax.axvline(PROT,  color=OCEAN_BLUE, linewidth=1.4, linestyle='--', alpha=0.9, zorder=2)
ax.axvline(-PROT, color=OCEAN_BLUE, linewidth=1.4, linestyle='--', alpha=0.9, zorder=2)

ax.set_yticks(y_ticks)
ax.set_yticklabels(y_labels, fontsize=8.5)
ax.set_xlabel(r'$\Delta\hat{\beta}_k$ = Alternative trend $-$ Baseline trend ($^\circ$C yr$^{-1}$)',
              fontsize=11)
ax.set_title(
    'Sensitivity Experiment Results: 22 Representation Comparisons\n'
    r'90% CI for $\Delta\hat{\beta}_k$; shaded corridor = $\pm$PROT = $\pm$0.010$\,^\circ$C yr$^{-1}$',
    fontsize=12, fontweight='bold', pad=10
)

legend_elements = [
    mpatches.Patch(facecolor=STABLE_GREEN, label='STABLE (3) — near-100% TOST power'),
    mpatches.Patch(facecolor=INC_AMBER,    label='INCONCLUSIVE (18) — insufficient power'),
    mpatches.Patch(facecolor=LIGHT_GRAY,   label='PHYS. UNSUPPORTED (1)'),
    plt.Line2D([0], [0], color=OCEAN_BLUE, linestyle='--', linewidth=1.6,
               label=r'PROT = $\pm$0.010$\,^\circ$C yr$^{-1}$'),
]
ax.legend(handles=legend_elements, loc='lower right', fontsize=9, framealpha=0.92)
ax.text(0.0, -0.045,
    '\u2020 Spatial subdomain experiments change the geographic estimand and are not same-estimand stability tests.',
    transform=ax.transAxes, fontsize=8, color='#555555', style='italic')

ax.grid(True, axis='x', alpha=0.3, linewidth=0.5)
ax.set_xlim(-0.32, 0.32)

plt.tight_layout()
plt.savefig('research_paper/content_complete/figures/fig2_sensitivity_forest.png',
            dpi=300, bbox_inches='tight')
print("fig2 saved")
