"""Figure 6: TOST equivalence power curve — publication-quality."""
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.stats import norm
from matplotlib.colors import LinearSegmentedColormap

plt.rcParams.update({
    'font.family': 'serif',
    'font.size': 10,
    'axes.labelsize': 11,
    'axes.titlesize': 12,
    'xtick.labelsize': 9.5,
    'ytick.labelsize': 9.5,
    'legend.fontsize': 9,
    'figure.dpi': 150,
    'savefig.dpi': 300,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'axes.linewidth': 0.9,
})

OCEAN_BLUE   = '#005891'
STABLE_GREEN = '#0e7a42'
INC_AMBER    = '#b46400'
FAIL_RED     = '#a51c1c'

PROT  = 0.010
ALPHA = 0.05
z_alpha = norm.ppf(1 - ALPHA)

se_grid = np.logspace(-5, np.log10(0.20), 800)

def tost_power(se, prot=PROT, alpha=ALPHA):
    z = norm.ppf(1 - alpha)
    return np.maximum(0.0, norm.cdf(prot / se - z) - norm.cdf(-prot / se + z))

power = tost_power(se_grid)

fig, ax = plt.subplots(figsize=(10, 6))
fig.patch.set_facecolor('#fafafa')
ax.set_facecolor('#fefefe')

# Gradient fill under curve using multiple fill_between calls
n_seg = 200
se_seg = np.logspace(-5, np.log10(0.20), n_seg + 1)
pwr_seg = tost_power(se_seg) * 100
cmap = LinearSegmentedColormap.from_list('power_grad',
    [STABLE_GREEN, OCEAN_BLUE, INC_AMBER, FAIL_RED])
for i in range(n_seg):
    color = cmap(pwr_seg[i] / 100)
    ax.fill_between([se_seg[i], se_seg[i+1]], [0, 0],
                    [pwr_seg[i], pwr_seg[i+1]],
                    color=color, alpha=0.18, linewidth=0, zorder=0)

# Main power curve
ax.semilogx(se_grid, power * 100,
            color=OCEAN_BLUE, linewidth=2.8, zorder=4)

# Reference lines
ax.axhline(80, color='#555555', linestyle=':', linewidth=1.4,
           label='80% power target', zorder=2)
ax.axhline(50, color='#888888', linestyle=':', linewidth=1.0,
           label='50% power target', zorder=2)
ax.axhline(5,  color='#bbbbbb', linestyle=':', linewidth=0.8,
           label='5% (chance level)', zorder=2, alpha=0.7)

# SE threshold for 80% power
se_80 = PROT / (norm.ppf(0.80) + z_alpha)
ax.axvline(se_80, color='#555555', linestyle=':', linewidth=1.2, alpha=0.7, zorder=2)
ax.text(se_80 * 1.18, 83,
        f'SE < {se_80:.4f}\n= 80% power threshold',
        fontsize=8, color='#444', va='bottom')

# EXP_S01: paired spatial (high power)
SE_S01 = 5.4e-5
pwr_s01 = tost_power(SE_S01) * 100
ax.axvline(SE_S01, color=STABLE_GREEN, linestyle='--', linewidth=2.0, zorder=3,
           label=f'EXP\\_S01 (spatial paired)\nSE \u2248 {SE_S01:.1e} \u2192 power \u2248 100%')
ax.annotate(
    f'EXP\_S01\nSpatial paired\nSE = {SE_S01:.1e}\nPower \u2248 {pwr_s01:.0f}%',
    xy=(SE_S01, min(pwr_s01, 100)),
    xytext=(SE_S01 * 15, 82),
    arrowprops=dict(arrowstyle='->', color=STABLE_GREEN, lw=1.4),
    fontsize=9, color=STABLE_GREEN, ha='left',
    bbox=dict(boxstyle='round,pad=0.35', facecolor='#e8f5e9',
              edgecolor=STABLE_GREEN, alpha=0.92), zorder=5
)

# EXP_T01: cross-cadence temporal (zero power)
SE_T01 = 0.0818
pwr_t01 = tost_power(SE_T01) * 100
ax.axvline(SE_T01, color=FAIL_RED, linestyle='--', linewidth=2.0, zorder=3,
           label=f'EXP\\_T01 (temporal cross-cadence)\nSE \u2248 {SE_T01} \u2192 power \u2248 0%')
ax.annotate(
    f'EXP\_T01\nTemporal cross-cadence\nSE = {SE_T01}\nPower \u2248 {pwr_t01:.1f}%\n'
    r'(SE $\approx$ 8$\times$ PROT)',
    xy=(SE_T01, pwr_t01 + 1),
    xytext=(SE_T01 / 8, 32),
    arrowprops=dict(arrowstyle='->', color=FAIL_RED, lw=1.4),
    fontsize=9, color=FAIL_RED, ha='center',
    bbox=dict(boxstyle='round,pad=0.35', facecolor='#fff0f0',
              edgecolor=FAIL_RED, alpha=0.92), zorder=5
)

# Required record length annotation
ax.text(0.98, 0.52,
        '~37 years needed\nfor 80% power\n(temporal comparisons)',
        transform=ax.transAxes, ha='right', va='center',
        fontsize=9, color=INC_AMBER, style='italic',
        bbox=dict(boxstyle='round,pad=0.35', facecolor='#fff8e1',
                  edgecolor=INC_AMBER, alpha=0.85))

ax.set_xlabel(
    r'SE$_\Delta$ — Standard error of trend difference ($^\circ$C yr$^{-1}$)',
    fontsize=11)
ax.set_ylabel(
    'TOST Equivalence Power (%)\n[Prob. of declaring STABLE when true \u0394 = 0]',
    fontsize=10.5)
ax.set_title(
    r'TOST Equivalence Power vs. Standard Error of Difference'
    '\n'
    r'PROT = $\pm$0.010$\,^\circ$C yr$^{-1}$, $\alpha = 0.05$ (one-sided)',
    fontsize=12, fontweight='bold'
)
ax.set_ylim(-2, 107)
ax.set_xlim(5e-6, 0.20)
ax.legend(loc='center right', fontsize=9, framealpha=0.92)
ax.grid(True, which='both', alpha=0.20, linewidth=0.5)
ax.text(0.01, 0.025,
    r'Power = $\Phi$(PROT/SE $-$ $z_{0.05}$) $-$ $\Phi$($-$PROT/SE $+$ $z_{0.05}$)',
    transform=ax.transAxes, fontsize=8, color='#777', style='italic')

plt.tight_layout()
plt.savefig('research_paper/content_complete/figures/fig6_power_curve.png',
            dpi=300, bbox_inches='tight')
print("fig6 saved")
