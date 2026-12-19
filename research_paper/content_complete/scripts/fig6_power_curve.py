"""Figure 6: TOST equivalence power vs standard error of difference."""
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.stats import norm

PROT = 0.010  # frozen pilot margin, °C/yr
ALPHA = 0.05
z_alpha = norm.ppf(1 - ALPHA)  # 1.6449

# SE grid: 1e-5 to 0.15 (log scale covers both EXP_S01 and EXP_T01)
se_grid = np.logspace(-5, np.log10(0.15), 500)

def tost_power(se, prot=PROT, alpha=ALPHA):
    """Equivalence power when true delta=0."""
    z = norm.ppf(1 - alpha)
    upper = norm.cdf(prot / se - z)
    lower = norm.cdf(-prot / se + z)
    return np.maximum(0.0, upper - lower)

power = tost_power(se_grid)

fig, ax = plt.subplots(figsize=(9, 5.5))

ax.semilogx(se_grid, power * 100, color='#1a6faf', linewidth=2.5)
ax.fill_between(se_grid, power * 100, alpha=0.12, color='#1a6faf')

# Reference lines
ax.axhline(80, color='#444', linestyle=':', linewidth=1.2, label='80% power target')
ax.axhline(50, color='#888', linestyle=':', linewidth=1.2, label='50% power target')

# EXP_S01 paired spatial
SE_S01 = 5.4e-5   # from sensitivity_results.json experiments[3].se_delta
ax.axvline(SE_S01, color='#2166ac', linestyle='--', linewidth=1.8,
           label=f'EXP_S01 paired spatial\nSE≈{SE_S01:.1e} → power≈100%')
pwr_s01 = tost_power(SE_S01) * 100
ax.annotate(f'EXP_S01\nSE={SE_S01:.1e}\npower≈{pwr_s01:.0f}%',
            xy=(SE_S01, pwr_s01), xytext=(SE_S01 * 8, 85),
            arrowprops=dict(arrowstyle='->', color='#2166ac', lw=1.2),
            fontsize=8.5, color='#2166ac', ha='left',
            bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor='#2166ac', alpha=0.8))

# EXP_T01 cross-cadence
SE_T01 = 0.0818   # from sensitivity_results.json experiments[0].se_delta
ax.axvline(SE_T01, color='#d7191c', linestyle='--', linewidth=1.8,
           label=f'EXP_T01 cross-cadence\nSE≈{SE_T01} → power≈0%')
pwr_t01 = tost_power(SE_T01) * 100
ax.annotate(f'EXP_T01\nSE={SE_T01}\npower≈{pwr_t01:.1f}%',
            xy=(SE_T01, pwr_t01 + 2), xytext=(SE_T01 / 4, 25),
            arrowprops=dict(arrowstyle='->', color='#d7191c', lw=1.2),
            fontsize=8.5, color='#d7191c', ha='right',
            bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor='#d7191c', alpha=0.8))

# SE threshold for 50% power
se_50 = PROT / (norm.ppf(0.75) + z_alpha)
ax.axvline(se_50, color='#555', linestyle=':', linewidth=1.0, alpha=0.6)
ax.text(se_50 * 1.15, 52, f'SE<{se_50:.4f}\nfor 50% power',
        fontsize=7.5, color='#555', va='bottom')

ax.set_xlabel('SE$_\\Delta$ — Standard error of trend difference (°C/yr)', fontsize=11)
ax.set_ylabel('TOST Equivalence Power (%)\n[Prob. of declaring STABLE when true Δ = 0]', fontsize=10)
ax.set_title('TOST Equivalence Power vs. Standard Error of Difference\n'
             r'PROT = ±0.010 °C/yr, $\alpha$ = 0.05 (one-sided)',
             fontsize=11, fontweight='bold')
ax.set_ylim(-2, 103)
ax.set_xlim(5e-6, 0.15)
ax.legend(loc='center right', fontsize=8.5, framealpha=0.9)
ax.grid(True, which='both', alpha=0.25)
ax.text(0.02, 0.04,
        'Power formula: Φ(PROT/SE − z₀.₀₅) − Φ(−PROT/SE + z₀.₀₅)  '
        '[oceanx/oceanx_engine/analysis/power.py]',
        transform=ax.transAxes, fontsize=7, color='#777', style='italic')

plt.tight_layout()
plt.savefig('research_paper/content_complete/figures/fig6_power_curve.png',
            dpi=180, bbox_inches='tight')
print("fig6 saved")
