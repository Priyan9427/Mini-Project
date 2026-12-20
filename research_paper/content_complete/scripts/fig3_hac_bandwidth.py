"""Figure 3: HAC bandwidth sensitivity — Model A vs Model B, publication-quality."""
import json, pathlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

plt.rcParams.update({
    'font.family': 'serif',
    'font.size': 10,
    'axes.labelsize': 11,
    'axes.titlesize': 11,
    'xtick.labelsize': 9.5,
    'ytick.labelsize': 9.5,
    'legend.fontsize': 9,
    'figure.dpi': 150,
    'savefig.dpi': 300,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'axes.linewidth': 0.9,
    'grid.alpha': 0.25,
    'grid.linewidth': 0.5,
})

MODEL_A_COLOR = '#c0392b'
MODEL_B_COLOR = '#005891'
ALPHA_COLOR   = '#444444'

ROOT = pathlib.Path('.')
hac = json.loads((ROOT / 'docs/evidence/trend_robustness/results.json').read_text())

inf_a    = hac['models']['model_a']['inference']
lags     = [r['bandwidth_lags'] for r in inf_a]
pvals_a  = [r['p_value'] for r in inf_a]
hac_se_a = [r['hac_se']  for r in inf_a]

inf_b    = hac['models']['model_b']['inference']
pvals_b  = [r['p_value'] for r in inf_b]
hac_se_b = [r['hac_se']  for r in inf_b]

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.2))
fig.patch.set_facecolor('#fafafa')

# ── Panel A: p-values ─────────────────────────────────────────────────────────
width = 0.32
x = np.arange(len(lags))

bars_a = ax1.bar(x - width/2, pvals_a, width,
                 color=MODEL_A_COLOR, alpha=0.85, edgecolor='white',
                 linewidth=0.8, label='Model A (annual harmonic)')
bars_b = ax1.bar(x + width/2, pvals_b, width,
                 color=MODEL_B_COLOR, alpha=0.85, edgecolor='white',
                 linewidth=0.8, label='Model B (annual+semiannual)')

# α=0.05 line with shaded region below
ax1.axhline(0.05, color=ALPHA_COLOR, linestyle='--', linewidth=1.4,
            label=r'$\alpha = 0.05$', zorder=5)
ax1.axhspan(0, 0.05, alpha=0.06, color=MODEL_B_COLOR, zorder=0)

# Value labels on bars
for b, p in zip(bars_a, pvals_a):
    ax1.text(b.get_x() + b.get_width()/2, p + 0.003,
             f'{p:.4f}', ha='center', fontsize=7.5,
             color=MODEL_A_COLOR, fontweight='bold')
for b, p in zip(bars_b, pvals_b):
    yoff = p + 0.003
    ax1.text(b.get_x() + b.get_width()/2, yoff,
             f'{p:.5f}' if p < 0.001 else f'{p:.4f}',
             ha='center', fontsize=7.5,
             color=MODEL_B_COLOR, fontweight='bold')

# Significance annotations
ax1.annotate('Model A: p > 0.05\nat m \u2265 30',
             xy=(1.3, 0.064), fontsize=8, color=MODEL_A_COLOR, style='italic',
             ha='center')
ax1.annotate('Model B: p < 0.05\nat all bandwidths',
             xy=(2.2, 0.030), fontsize=8, color=MODEL_B_COLOR, style='italic',
             ha='center')

ax1.set_xticks(x)
ax1.set_xticklabels([f'm = {m}' for m in lags], fontsize=9.5)
ax1.set_ylabel('HAC $p$-value', fontsize=11)
ax1.set_title('(a) $p$-value vs. HAC bandwidth', fontsize=11, fontweight='bold')
ax1.legend(fontsize=9, loc='upper left', framealpha=0.92)
ax1.set_ylim(0, 0.185)
ax1.grid(True, axis='y', alpha=0.25)
ax1.set_facecolor('#fefefe')

# ── Panel B: HAC standard errors ──────────────────────────────────────────────
ax2.plot(lags, hac_se_a, 'o-',
         color=MODEL_A_COLOR, linewidth=2.2, markersize=9,
         markeredgecolor='white', markeredgewidth=1.0,
         label='Model A (trend +0.0807\u00b0C/yr)', zorder=4)
ax2.plot(lags, hac_se_b, 's--',
         color=MODEL_B_COLOR, linewidth=2.2, markersize=9,
         markeredgecolor='white', markeredgewidth=1.0,
         label='Model B (trend +0.0575\u00b0C/yr)', zorder=4)
ax2.fill_between(lags, hac_se_a, hac_se_b, alpha=0.12, color='gray',
                 label='SE gap between models')

for xv, y in zip(lags, hac_se_a):
    ax2.text(xv, y + 0.0022, f'{y:.4f}',
             ha='center', fontsize=8, color=MODEL_A_COLOR, fontweight='bold')
for xv, y in zip(lags, hac_se_b):
    ax2.text(xv, y - 0.0045, f'{y:.4f}',
             ha='center', fontsize=8, color=MODEL_B_COLOR, fontweight='bold')

ax2.set_xlabel('Bandwidth (lags)', fontsize=11)
ax2.set_ylabel(r'HAC standard error ($^\circ$C yr$^{-1}$)', fontsize=11)
ax2.set_title('(b) HAC SE vs. bandwidth', fontsize=11, fontweight='bold')
ax2.set_xticks(lags)
ax2.set_xticklabels([f'm = {m}' for m in lags], fontsize=9.5)
ax2.legend(fontsize=9, loc='upper left', framealpha=0.92)
ax2.grid(True, axis='y', alpha=0.25)
ax2.set_facecolor('#fefefe')

fig.suptitle(
    'HAC Bandwidth Sensitivity: Model A and Model B\n'
    'Model B achieves $p < 0.05$ at all tested bandwidths (up to $m = 90$ lags)',
    fontsize=12, fontweight='bold', y=1.01
)
plt.tight_layout()
plt.savefig('research_paper/content_complete/figures/fig3_hac_bandwidth.png',
            dpi=300, bbox_inches='tight')
print("fig3 saved")
