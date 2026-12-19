"""Figure 3: HAC bandwidth sensitivity — p-value and SE vs lag count."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

# From docs/evidence/trend_robustness/results.json
lags   = [8,    30,     60,     90]
pvals  = [0.00150, 0.0637, 0.1212, 0.1134]
hac_se = [0.02540, 0.04351, 0.05207, 0.05098]

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9, 4))

# Left: p-value vs bandwidth
ax1.bar(range(len(lags)), pvals, color=['#e74c3c','#f39c12','#3498db','#2980b9'], width=0.5)
ax1.axhline(0.05, color='green', linestyle='--', linewidth=1.5, label='p = 0.05')
ax1.set_xticks(range(len(lags)))
ax1.set_xticklabels([f'm={l}' for l in lags], fontsize=10)
ax1.set_ylabel('p-value (two-sided)', fontsize=10)
ax1.set_title('(a) p-value Sensitivity to\nHAC Bandwidth', fontsize=10, fontweight='bold')
ax1.legend(fontsize=9)
ax1.set_ylim(0, 0.18)
for i, (p, l) in enumerate(zip(pvals, lags)):
    ax1.text(i, p + 0.004, f'{p:.4f}', ha='center', fontsize=8.5)
ax1.text(0, pvals[0]+0.004, '**', ha='center', va='bottom', fontsize=9, color='#e74c3c')

# Right: HAC SE vs bandwidth
ax2.plot(lags, hac_se, 'o-', color='#2C5F8A', linewidth=2, markersize=7)
ax2.set_xlabel('Bandwidth (lags)', fontsize=10)
ax2.set_ylabel('HAC SE (°C/yr)', fontsize=10)
ax2.set_title('(b) HAC Standard Error vs\nBandwidth', fontsize=10, fontweight='bold')
ax2.grid(alpha=0.3)
for l, se in zip(lags, hac_se):
    ax2.annotate(f'{se:.4f}', (l, se), textcoords='offset points',
                 xytext=(5, 4), fontsize=8.5)
ax2.set_ylim(0, 0.07)

plt.suptitle('Baseline Trend Inference Sensitivity to HAC Bandwidth\n'
             'Trend = +0.08074 °C/yr (N=1826 daily, Bay of Bengal 2021–2025)',
             fontsize=10, fontweight='bold', y=1.02)
plt.tight_layout()
plt.savefig('fig3_hac_bandwidth.png', dpi=150, bbox_inches='tight', facecolor='white')
print("fig3_hac_bandwidth.png saved")
