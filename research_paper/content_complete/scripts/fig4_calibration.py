"""Figure 4: Calibration gate result for MA(1) theta=+0.40 scenario."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

# Verified values from docs/evidence/calibration_holdout_results.json
# MA(1) theta=+0.40: n_evaluated=3982, n_p_rejected=60, rate=0.0151, Wilson CI=[0.0117,0.0193]
n_eval = 3982
n_reject = 60
rate = n_reject / n_eval   # 0.015068... ≈ 0.0151 as stored
ci_lo, ci_hi = 0.0117, 0.0193
ceiling = 0.015
acceptance_range = (0.005, 0.015)

fig, ax = plt.subplots(figsize=(8, 5))

# Plot the rate as a point with Wilson CI error bar
ax.errorbar(1, rate, yerr=[[rate - ci_lo], [ci_hi - rate]],
            fmt='o', color='#d7191c', markersize=10, linewidth=2.0,
            capsize=8, capthick=2, zorder=5, label=f'MA(1) θ=+0.40\nRate = {rate:.4f}\n95% CI: [{ci_lo:.4f}, {ci_hi:.4f}]')

# Acceptance zone
ax.axhspan(acceptance_range[0], acceptance_range[1], alpha=0.15, color='green',
           label=f'Pre-declared acceptable range\n[{acceptance_range[0]:.3f}, {acceptance_range[1]:.3f}]')
ax.axhline(ceiling, color='darkgreen', linestyle='--', linewidth=1.5,
           label=f'Acceptance ceiling = {ceiling:.3f}')
ax.axhline(0.01, color='steelblue', linestyle=':', linewidth=1.2,
           label=f'Nominal α = 0.010')

ax.set_xlim(0.5, 1.5)
ax.set_ylim(0, 0.025)
ax.set_xticks([1])
ax.set_xticklabels(['MA(1) θ=+0.40\nn=3982'], fontsize=11)
ax.set_ylabel('Conditional Type-I Error Rate', fontsize=11)
ax.set_title('Figure 4: Calibration Gate — Seasonal Diagnostic Sieve Bootstrap\n'
             f'CALIBRATION_NOT_ACCEPTED: Rate {rate:.4f} (95% CI [{ci_lo:.4f}, {ci_hi:.4f}]) exceeds ceiling {ceiling:.3f}',
             fontsize=11, fontweight='bold')

ax.legend(loc='upper right', fontsize=9, framealpha=0.9)

# Annotation
ax.annotate(f'Rate = {rate:.4f}\nexceeds ceiling {ceiling:.3f}',
            xy=(1, rate), xytext=(1.15, rate + 0.003),
            arrowprops=dict(arrowstyle='->', color='#d7191c'),
            fontsize=9, color='#d7191c')

plt.tight_layout()
plt.savefig('research_paper/content_complete/figures/fig4_calibration.png',
            dpi=180, bbox_inches='tight')
print("fig4 saved")
