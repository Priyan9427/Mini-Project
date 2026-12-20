"""Figure 1: OceanX system architecture and data flow — publication-quality."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

plt.rcParams.update({
    'font.family': 'serif',
    'font.size': 10,
    'figure.dpi': 150,
    'savefig.dpi': 300,
})

OCEAN_BLUE  = '#005891'
PROC_GREEN  = '#276221'
STAT_BRICK  = '#7b1d1d'
STOR_PURPLE = '#3d2b6b'
APP_GRAY    = '#3a3a3a'
LIGHT_BLUE  = '#e8f4fd'

fig, ax = plt.subplots(1, 1, figsize=(13, 9))
ax.set_xlim(0, 13)
ax.set_ylim(0, 9.5)
ax.axis('off')
fig.patch.set_facecolor('#f8fafc')

def box(ax, x, y, w, h, label, sublabel='', color='#005891', textcolor='white', fontsize=9):
    rect = mpatches.FancyBboxPatch(
        (x - w/2, y - h/2), w, h,
        boxstyle="round,pad=0.12",
        linewidth=1.4, edgecolor=color,
        facecolor=color, alpha=0.90, zorder=2
    )
    ax.add_patch(rect)
    yo = 0.14 if sublabel else 0
    ax.text(x, y + yo, label, ha='center', va='center',
            fontsize=fontsize, fontweight='bold', color=textcolor, zorder=3)
    if sublabel:
        ax.text(x, y - 0.21, sublabel, ha='center', va='center',
                fontsize=7, color='#dddddd', style='italic', zorder=3)

def arrow(ax, x0, y0, x1, y1, label='', color='#444444'):
    ax.annotate('', xy=(x1, y1), xytext=(x0, y0),
        arrowprops=dict(arrowstyle='->', color=color, lw=1.6),
        zorder=4)
    if label:
        mx, my = (x0+x1)/2, (y0+y1)/2
        ax.text(mx + 0.08, my + 0.10, label, fontsize=7.5,
                color='#444', ha='center', zorder=4)

def divider_label(ax, x, y, text, color):
    ax.text(x, y, text, ha='center', va='center',
            fontsize=7.5, color=color, fontweight='bold',
            bbox=dict(boxstyle='round,pad=0.2', facecolor='white',
                      edgecolor=color, alpha=0.6, linewidth=0.8))

# ── Row backgrounds ──────────────────────────────────────────────────────────
for yy, hh, cc in [
    (8.15, 0.75, '#dbeafe'),   # data
    (6.75, 0.75, '#dcfce7'),   # ingestion
    (5.25, 0.75, '#f0fdf4'),   # representation
    (3.75, 0.75, '#fef2f2'),   # statistics
    (2.35, 0.75, '#fff7ed'),   # classification
    (0.95, 0.75, '#f5f3ff'),   # persistence/app
]:
    bg = mpatches.FancyBboxPatch((0.1, yy - hh/2), 12.8, hh,
        boxstyle="round,pad=0.05", linewidth=0.4,
        edgecolor='#cccccc', facecolor=cc, alpha=0.55, zorder=0)
    ax.add_patch(bg)

# Row labels
divider_label(ax, 0.65, 8.15, 'DATA', OCEAN_BLUE)
divider_label(ax, 0.65, 6.75, 'INGEST', PROC_GREEN)
divider_label(ax, 0.65, 5.25, 'REPR.', PROC_GREEN)
divider_label(ax, 0.65, 3.75, 'STATS', STAT_BRICK)
divider_label(ax, 0.65, 2.35, 'CLASSIF.', STAT_BRICK)
divider_label(ax, 0.65, 0.95, 'PERSIST.', STOR_PURPLE)

# ── Row 1: Data Sources ───────────────────────────────────────────────────────
box(ax, 2.5,  8.15, 3.2, 0.9, 'NOAA OISST v2.1', '1826 daily NetCDF files', OCEAN_BLUE)
box(ax, 6.5,  8.15, 3.0, 0.9, 'ARGO Floats',     'Jan 2024 · 294 pairs',    OCEAN_BLUE)
box(ax, 10.5, 8.15, 2.6, 0.9, 'RAMA Moorings',   'Outside domain / <QC',    '#6b7280', '#dddddd')

# ── Row 2: Ingestion ──────────────────────────────────────────────────────────
box(ax, 2.5,  6.75, 3.2, 0.9, 'Data Ingestion',    'Validation · QC · Cache',          PROC_GREEN)
box(ax, 8.5,  6.75, 3.8, 0.9, 'In-Situ Ingestion', 'QC · Depth bins · Descriptive only', '#6b7280', '#dddddd')

# ── Row 3: Representations ────────────────────────────────────────────────────
box(ax, 2.5,  5.25, 3.4, 0.9, 'Representation Generators', '5 of 7 executable', PROC_GREEN)
box(ax, 7.0,  5.25, 2.8, 0.9, 'Preprocessing',             'Area weights · Masks', PROC_GREEN)

# ── Row 4: Statistics ─────────────────────────────────────────────────────────
box(ax, 2.5,  3.75, 3.0, 0.9, 'Harmonic Regression', 'Model A/B · OLS (QR)', STAT_BRICK)
box(ax, 6.5,  3.75, 2.8, 0.9, 'HAC + MBB',           'Newey–West · B=200',   STAT_BRICK)
box(ax, 10.5, 3.75, 2.6, 0.9, 'Paired/Indep. SE',    'Same/cross-cadence',   STAT_BRICK)

# ── Row 5: Classification ─────────────────────────────────────────────────────
box(ax, 2.5,  2.35, 3.0, 0.9, 'TOST Equivalence',  'α=0.05 · PROT=±0.010', STAT_BRICK)
box(ax, 6.5,  2.35, 2.8, 0.9, 'Stability Classifier','STABLE/INCONC./UNST.', STAT_BRICK)
box(ax, 10.5, 2.35, 2.6, 0.9, 'RSI Computation',   'Option A · Coverage-disc.', STAT_BRICK)

# ── Row 6: Persistence & Application ─────────────────────────────────────────
box(ax, 4.0,  0.95, 3.4, 0.9, 'SQLite WAL Persistence','Provenance · Replay · v7', STOR_PURPLE)
box(ax, 9.5,  0.95, 4.0, 0.9, 'FastAPI + React SPA',   'REST API · Workbench',    APP_GRAY)

# ── Vertical arrows (main pipeline) ──────────────────────────────────────────
for x0, pairs in [
    (2.5,  [(7.70, 7.20), (6.30, 5.76), (4.85, 4.26), (3.81, 2.86), (1.90, 1.46)]),
]:
    for y0, y1 in pairs:
        arrow(ax, x0, y0, x0, y1)

# ARGO flow
arrow(ax, 6.5, 7.70, 8.5, 7.20)   # ARGO → InSitu ingest
arrow(ax, 10.5, 7.70, 8.5, 7.20)  # RAMA → InSitu ingest

# Cross flows
arrow(ax, 4.1, 5.25, 5.6, 5.25)   # Repr → Preprocessing
arrow(ax, 7.0, 4.81, 7.0, 4.26)   # Preprocessing → HAC
arrow(ax, 3.5, 3.76, 5.1, 3.76)   # Regress → HAC
arrow(ax, 7.9, 3.76, 9.2, 3.76)   # HAC → Paired SE
arrow(ax, 3.5, 2.36, 5.1, 2.36)   # TOST → Classifier
arrow(ax, 7.9, 2.36, 9.2, 2.36)   # Classifier → RSI
arrow(ax, 4.0, 1.90, 4.0, 1.42)   # Classifier → Persist
arrow(ax, 6.5, 1.90, 7.5, 1.42)   # → App

# ── Legend ────────────────────────────────────────────────────────────────────
legend_elements = [
    mpatches.Patch(facecolor=OCEAN_BLUE,  label='Data Sources'),
    mpatches.Patch(facecolor=PROC_GREEN,  label='Ingestion / Processing'),
    mpatches.Patch(facecolor=STAT_BRICK,  label='Statistical Analysis'),
    mpatches.Patch(facecolor=STOR_PURPLE, label='Persistence'),
    mpatches.Patch(facecolor=APP_GRAY,    label='Application Layer'),
    mpatches.Patch(facecolor='#6b7280',   label='Descriptive-only / Out-of-scope'),
]
ax.legend(handles=legend_elements, loc='lower right', fontsize=8,
          framealpha=0.92, edgecolor='#cccccc')

ax.set_title(
    'OceanX System Architecture and End-to-End Data Flow',
    fontsize=13, fontweight='bold', color='#1a1a2e', pad=12
)
ax.text(0.5, -0.01,
    'In-situ sources (ARGO, RAMA) feed a descriptive path only — not entered into TOST or RSI pipeline.',
    transform=ax.transAxes, ha='center', fontsize=8, color='#555', style='italic')

plt.tight_layout()
plt.savefig('research_paper/content_complete/figures/fig1_architecture_flow.png',
            dpi=300, bbox_inches='tight')
print("fig1 saved")
