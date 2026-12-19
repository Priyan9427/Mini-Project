"""Figure 3: HAC bandwidth sensitivity — Model A and Model B comparison."""
import json, pathlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT = pathlib.Path('.')
hac = json.loads((ROOT / 'docs/evidence/trend_robustness/results.json').read_text())

# Model A
inf_a = hac['models']['model_a']['inference']
lags   = [r['bandwidth_lags'] for r in inf_a]
pvals_a  = [r['p_value'] for r in inf_a]
hac_se_a = [r['hac_se']  for r in inf_a]

# Model B (from same file)
inf_b = hac['models']['model_b']['inference']
pvals_b  = [r['p_value'] for r in inf_b]
hac_se_b = [r['hac_se']  for r in inf_b]

x = np.arange(len(lags))
width = 0.35

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))

# Panel A: p-value vs bandwidth — both models
bars_a = ax1.bar(x - width/2, pvals_a, width, color='#d7191c', alpha=0.85,
                 edgecolor='#333', label='Model A (annual)')
bars_b = ax1.bar(x + width/2, pvals_b, width, color='#2166ac', alpha=0.85,
                 edgecolor='#333', label='Model B (annual+semiannual)')
ax1.axhline(0.05, color='#333333', linestyle='--', linewidth=1.2, label='α = 0.05')
ax1.set_xticks(x)
ax1.set_xticklabels([f'm={m}' for m in lags], fontsize=10)
ax1.set_ylabel('HAC p-value', fontsize=10)
ax1.set_title('(a) p-value vs. HAC bandwidth\nModel A vs. Model B', fontsize=10)
for b, p in zip(bars_a, pvals_a):
    ax1.text(b.get_x()+b.get_width()/2, p+0.003, f'{p:.4f}',
             ha='center', fontsize=7.5, color='#d7191c', fontweight='bold')
for b, p in zip(bars_b, pvals_b):
    ax1.text(b.get_x()+b.get_width()/2, p+0.003, f'{p:.4f}',
             ha='center', fontsize=7.5, color='#2166ac', fontweight='bold')
ax1.legend(fontsize=8.5, loc='upper left')
ax1.set_ylim(0, 0.20)
ax1.text(0.5, 0.055, 'All Model B p < 0.05 →', ha='center', va='bottom',
         fontsize=8, color='#2166ac', transform=ax1.get_xaxis_transform(), style='italic')

# Panel B: HAC SE vs bandwidth — both models
ax2.plot(lags, hac_se_a, 'o-', color='#d7191c', linewidth=2, markersize=8,
         label='Model A (annual)')
ax2.plot(lags, hac_se_b, 's--', color='#2166ac', linewidth=2, markersize=8,
         label='Model B (annual+semiannual)')
for x_val, y in zip(lags, hac_se_a):
    ax2.text(x_val, y+0.0015, f'{y:.4f}', ha='center', fontsize=8, color='#d7191c')
for x_val, y in zip(lags, hac_se_b):
    ax2.text(x_val, y-0.004, f'{y:.4f}', ha='center', fontsize=8, color='#2166ac')
ax2.set_xlabel('Bandwidth (lags)', fontsize=10)
ax2.set_ylabel('HAC standard error (°C/yr)', fontsize=10)
ax2.set_title('(b) HAC SE vs. bandwidth\nModel A: trend +0.0807°C/yr  |  Model B: +0.0575°C/yr', fontsize=10)
ax2.set_xticks(lags)
ax2.legend(fontsize=8.5)

fig.suptitle('HAC Bandwidth Sensitivity — Model A and Model B\n'
             'Model B inference is statistically significant (p < 0.05) at all tested bandwidths',
             fontsize=11, fontweight='bold')
plt.tight_layout()
plt.savefig('research_paper/content_complete/figures/fig3_hac_bandwidth.png',
            dpi=180, bbox_inches='tight')
print("fig3 saved")
