"""Figure 1: OceanX system architecture and data flow."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyArrowPatch

fig, ax = plt.subplots(1, 1, figsize=(12, 8))
ax.set_xlim(0, 12)
ax.set_ylim(0, 9)
ax.axis('off')

# Color scheme
c_data   = '#2166ac'   # blue   - data
c_proc   = '#4dac26'   # green  - processing
c_stat   = '#d7191c'   # red    - statistical
c_out    = '#756bb1'   # purple - output/storage
c_app    = '#636363'   # grey   - application

def box(ax, x, y, w, h, label, sublabel='', color='#2166ac', fontsize=9):
    rect = mpatches.FancyBboxPatch((x-w/2, y-h/2), w, h,
        boxstyle="round,pad=0.1", linewidth=1.2,
        edgecolor='#333333', facecolor=color, alpha=0.85)
    ax.add_patch(rect)
    ax.text(x, y + (0.12 if sublabel else 0), label, ha='center', va='center',
            fontsize=fontsize, fontweight='bold', color='white', wrap=True)
    if sublabel:
        ax.text(x, y - 0.22, sublabel, ha='center', va='center',
                fontsize=7, color='#eeeeee', style='italic')

def arrow(ax, x0, y0, x1, y1, label=''):
    ax.annotate('', xy=(x1, y1), xytext=(x0, y0),
        arrowprops=dict(arrowstyle='->', color='#555555', lw=1.4))
    if label:
        mx, my = (x0+x1)/2, (y0+y1)/2
        ax.text(mx+0.05, my+0.1, label, fontsize=7, color='#444444', ha='center')

# Row 1: Data Sources
box(ax, 2.0, 8.2, 2.8, 0.9, 'NOAA OISST v2.1', '1826 daily NetCDF files', c_data)
box(ax, 6.0, 8.2, 2.8, 0.9, 'ARGO Floats', 'Jan 2024, 294 pairs', c_data)
box(ax, 10.0, 8.2, 2.8, 0.9, 'RAMA Moorings', 'Outside domain / <QC', c_data)

# Row 2: Ingestion
box(ax, 2.0, 6.8, 2.8, 0.9, 'Data Ingestion', 'Validation · QC · Cache', c_proc)
box(ax, 8.0, 6.8, 3.6, 0.9, 'In-Situ Ingestion', 'QC · Depth bins · Descriptive only', c_proc)

# Row 3: Representation generation
box(ax, 2.0, 5.3, 3.4, 0.9, 'Representation Generators', '5 of 7 executable', c_proc)
box(ax, 6.5, 5.3, 2.4, 0.9, 'Preprocessing', 'Area weights · Masks', c_proc)

# Row 4: Statistical analysis
box(ax, 2.0, 3.8, 3.0, 0.9, 'Harmonic Regression', 'Model A/B · OLS (QR)', c_stat)
box(ax, 6.5, 3.8, 2.8, 0.9, 'HAC + MBB', 'Newey-West · B=200', c_stat)
box(ax, 10.5, 3.8, 2.6, 0.9, 'Paired/Indep. SE', 'Same/cross cadence', c_stat)

# Row 5: Classification
box(ax, 2.0, 2.4, 3.0, 0.9, 'TOST Equivalence', 'α=0.05 · PROT=±0.010', c_stat)
box(ax, 6.5, 2.4, 2.8, 0.9, 'Stability Classifier', 'STABLE/INCONCL./UNSTABLE', c_stat)
box(ax, 10.5, 2.4, 2.6, 0.9, 'RSI Computation', 'Option A · Coverage-disc.', c_stat)

# Row 6: Persistence & Application
box(ax, 3.5, 1.0, 3.2, 0.9, 'SQLite WAL Persistence', 'Provenance · Replay · v7', c_out)
box(ax, 8.5, 1.0, 3.6, 0.9, 'FastAPI + React SPA', 'REST API · Workbench', c_app)

# Arrows (vertical main flow)
arrow(ax, 2.0, 7.75, 2.0, 7.25)
arrow(ax, 2.0, 6.35, 2.0, 5.75)
arrow(ax, 2.0, 4.85, 2.0, 4.25)
arrow(ax, 2.0, 3.35, 2.0, 2.85)
arrow(ax, 2.0, 1.95, 2.0, 1.45)

# Cross-row
arrow(ax, 6.5, 5.85, 6.5, 4.25)
arrow(ax, 6.5, 3.35, 6.5, 2.85)
arrow(ax, 10.5, 4.25, 10.5, 2.85)
arrow(ax, 6.5, 1.95, 6.5, 1.45)

# Horizontal
arrow(ax, 3.4, 5.3, 5.3, 5.3)
arrow(ax, 3.5, 3.8, 5.1, 3.8)
arrow(ax, 7.9, 3.8, 9.2, 3.8)
arrow(ax, 3.5, 2.4, 5.1, 2.4)
arrow(ax, 7.9, 2.4, 9.2, 2.4)

ax.set_title('Figure 1: OceanX System Architecture and Data Flow',
             fontsize=12, fontweight='bold', pad=10)

# Legend
legend_elements = [
    mpatches.Patch(facecolor=c_data, label='Data Sources'),
    mpatches.Patch(facecolor=c_proc, label='Ingestion / Processing'),
    mpatches.Patch(facecolor=c_stat, label='Statistical Analysis'),
    mpatches.Patch(facecolor=c_out,  label='Persistence'),
    mpatches.Patch(facecolor=c_app,  label='Application Layer'),
]
ax.legend(handles=legend_elements, loc='lower left', fontsize=8, framealpha=0.8)

plt.tight_layout()
plt.savefig('research_paper/content_complete/figures/fig1_architecture_flow.png',
            dpi=180, bbox_inches='tight')
print("fig1 saved")
