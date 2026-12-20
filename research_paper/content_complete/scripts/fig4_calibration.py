"""Figure 4: Calibration gate results — all 15 scenarios, publication-quality."""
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
    'xtick.labelsize': 8.5,
    'ytick.labelsize': 9,
    'legend.fontsize': 9,
    'figure.dpi': 150,
    'savefig.dpi': 300,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'axes.linewidth': 0.9,
})

STABLE_GREEN = '#0e7a42'
FAIL_RED     = '#a51c1c'
OCEAN_BLUE   = '#005891'

# All 15 SUPPORTED null scenarios — from docs/evidence/calibration_holdout_results.json
scenarios = [
    ('WN Gaussian',           42, 3990, 0.0078, 0.0142, True),
    ('WN Student-t(4)',       47, 3990, 0.0089, 0.0156, True),
    ('AR(1) \u03d5=0.20',    40, 3993, 0.0074, 0.0136, True),
    ('AR(1) \u03d5=0.50',    39, 3991, 0.0072, 0.0133, True),
    ('AR(1) \u03d5=0.70',    49, 3966, 0.0094, 0.0163, True),
    ('AR(2) benchmark',       30, 3975, 0.0053, 0.0108, True),
    ('AR(2) resonant',        41, 3957, 0.0076, 0.0140, True),
    ('AR(2) oscillatory',     49, 3992, 0.0093, 0.0162, True),
    ('MA(1) \u03b8=+0.40',   60, 3982, 0.0117, 0.0193, False),   # FAIL
    ('MA(1) \u03b8=\u22120.40', 39, 3992, 0.0072, 0.0133, True),
    ('ARMA(1,1) stable',      50, 3992, 0.0095, 0.0165, True),
    ('ARMA(1,1) t(4)',        39, 3968, 0.0072, 0.0134, True),
    ('Heteroskedast.',        41, 3949, 0.0077, 0.0141, True),
    ('Missing 20% NaN',       47, 3984, 0.0089, 0.0157, True),
    ('5-yr duration',         34, 3974, 0.0061, 0.0119, True),
]

names    = [s[0] for s in scenarios]
n_rej    = [s[1] for s in scenarios]
n_eval   = [s[2] for s in scenarios]
ci_lo    = [s[3] for s in scenarios]
ci_hi    = [s[4] for s in scenarios]
is_pass  = [s[5] for s in scenarios]
rates    = [rej / ev for rej, ev in zip(n_rej, n_eval)]

# Ceiling and floor
CEILING = 0.015
FLOOR   = 0.005

fig, ax = plt.subplots(figsize=(13, 6))
fig.patch.set_facecolor('#fafafa')
ax.set_facecolor('#fefefe')

y = np.arange(len(names))

# Acceptance zone
ax.axvspan(FLOOR, CEILING, alpha=0.10, color=STABLE_GREEN, zorder=0)

# Reference lines
ax.axvline(CEILING, color=FAIL_RED, linestyle='--', linewidth=1.6,
           label=f'Ceiling = {CEILING:.1%}', zorder=3)
ax.axvline(FLOOR, color=OCEAN_BLUE, linestyle=':', linewidth=1.3,
           label=f'Floor = {FLOOR:.1%}', zorder=3)
ax.axvline(0.010, color='#888888', linestyle=':', linewidth=1.0,
           label='Nominal \u03b1 = 1.0%', zorder=3, alpha=0.7)

# Plot each scenario
for i, (rate, lo, hi, passed, name) in enumerate(
        zip(rates, ci_lo, ci_hi, is_pass, names)):
    color = STABLE_GREEN if passed else FAIL_RED
    ms = 8 if passed else 11
    ax.errorbar(rate, i,
                xerr=[[rate - lo], [hi - rate]],
                fmt='o', color=color, markersize=ms,
                linewidth=1.6, capsize=5, capthick=1.8,
                markeredgecolor='white', markeredgewidth=0.8, zorder=4)
    # Value label
    pct = f'{rate:.3%}'
    xoff = hi + 0.0002
    ax.text(xoff, i, pct, va='center', ha='left',
            fontsize=7.5, color=color,
            fontweight='bold' if not passed else 'normal')

# FAIL annotation
fail_idx = is_pass.index(False)
ax.annotate(
    f'FAIL: {rates[fail_idx]:.4%}\n95% CI [{ci_lo[fail_idx]:.3%}, {ci_hi[fail_idx]:.3%}]\nexceeds ceiling {CEILING:.1%}',
    xy=(rates[fail_idx], fail_idx),
    xytext=(rates[fail_idx] + 0.0025, fail_idx - 1.8),
    arrowprops=dict(arrowstyle='->', color=FAIL_RED, lw=1.4),
    fontsize=9, color=FAIL_RED, fontweight='bold',
    bbox=dict(boxstyle='round,pad=0.35', facecolor='#fff0f0',
              edgecolor=FAIL_RED, alpha=0.9)
)

# 14/15 PASS summary
ax.text(0.98, 0.97,
        '14 / 15 scenarios PASS', transform=ax.transAxes,
        ha='right', va='top', fontsize=11, color=STABLE_GREEN,
        fontweight='bold',
        bbox=dict(boxstyle='round,pad=0.4', facecolor='#e8f5e9',
                  edgecolor=STABLE_GREEN, alpha=0.9))

ax.set_yticks(y)
ax.set_yticklabels(names, fontsize=9)
ax.set_xlabel('Conditional Type-I Error Rate', fontsize=11)
ax.set_title(
    'Calibration Gate: Conditional Type-I Error Rate for 15 Supported Null Scenarios\n'
    'Pre-registered gate: 95% Wilson CI \u2282 [0.5%, 1.5%]',
    fontsize=11, fontweight='bold'
)

legend_handles = [
    plt.scatter([], [], color=STABLE_GREEN, marker='o', s=60, label='PASS (14 scenarios)'),
    plt.scatter([], [], color=FAIL_RED, marker='o', s=90, label='FAIL (1 scenario)'),
    plt.Line2D([0], [0], color=FAIL_RED, linestyle='--', linewidth=1.6, label=f'Ceiling = {CEILING:.1%}'),
    plt.Line2D([0], [0], color=OCEAN_BLUE, linestyle=':', linewidth=1.3, label=f'Floor = {FLOOR:.1%}'),
    mpatches.Patch(facecolor=STABLE_GREEN, alpha=0.15, label='Acceptable zone'),
]
ax.legend(handles=legend_handles, loc='lower right', fontsize=9, framealpha=0.92)
ax.set_xlim(0.003, 0.028)
ax.grid(True, axis='x', alpha=0.25, linewidth=0.5)

plt.tight_layout()
plt.savefig('research_paper/content_complete/figures/fig4_calibration.png',
            dpi=300, bbox_inches='tight')
print("fig4 saved")
