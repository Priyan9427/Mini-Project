import type { ActiveTab } from './Navigation';

export interface DemonstrationStage {
  step: number;
  title: string;
  tab: ActiveTab;
  category: string;
  shortSummary: string;
  keyMetric: string;
}

export const DEMONSTRATION_STAGES: readonly DemonstrationStage[] = [
  {
    step: 1,
    title: 'Project Framing & Research Question',
    tab: 'dashboard',
    category: 'Framing',
    shortSummary:
      'Does an oceanographic warming trend remain stable when identical satellite evidence is represented across alternative spatial and temporal scales?',
    keyMetric: 'NOAA OISST v2.1 • Bay of Bengal Pilot',
  },
  {
    step: 2,
    title: 'Study Definition & Domain Horizon',
    tab: 'dashboard',
    category: 'Domain',
    shortSummary:
      'Bay of Bengal domain (5.0°N–15.0°N, 80.0°E–90.0°E; 1,600 grid cells: 1,517 ocean / 83 land masked) over 2021-01-01 to 2025-12-31.',
    keyMetric: '1,517 Ocean Cells • 1,826 Days (Ref)',
  },
  {
    step: 3,
    title: 'Physical Production NetCDF Archive',
    tab: 'dataset',
    category: 'Ingestion',
    shortSummary:
      'Inspect verified NetCDF daily files in data/cache/ against data/cache/cache_manifest.json SHA-256 checksums and geographic bounds.',
    keyMetric: '1,826 Cache NetCDF Files • 0 Missing',
  },
  {
    step: 4,
    title: 'Observational Finding Formulation',
    tab: 'representations',
    category: 'Baseline',
    shortSummary:
      'Baseline representation (REP_0: 0.25° daily) in the 5-year Bay of Bengal pilot yields +0.08074 °C/year (HAC SE 0.02540). p = 0.0015 holds only at the default 8-day HAC bandwidth; it is 0.0637 at 30 days. This is the annual-cycle run. The primary estimate (Model B, annual + semiannual) is +0.0575 °C/year — statistically significant across all tested HAC bandwidths (SDR-012), with similar warming direction to Model A.',
    keyMetric: 'Ref Baseline: +0.08074 °C/yr (SE 0.02540)',
  },
  {
    step: 5,
    title: 'Controlled Alternative Representations',
    tab: 'representations',
    category: 'Representations',
    shortSummary:
      'Four controlled OAT alternative representations per SDR-003: REP_1 (Weekly W-MON, N=262), REP_2 (Monthly MS, N=60), REP_3 (0.50°), REP_4 (1.00°).',
    keyMetric: '5 Representations (SDR-003)',
  },
  {
    step: 6,
    title: 'Re-estimation Matrix Across Representations',
    tab: 'representations',
    category: 'Sensitivity',
    shortSummary:
      'Reference 5-year trend estimates across all 5 representations span +0.07944 to +0.08182 °C/yr (max |Δtrend| = 0.00130 °C/yr).',
    keyMetric: 'Max |Δtrend| = 0.00130 °C/yr (Ref)',
  },
  {
    step: 7,
    title: 'TOST Stability Analysis (Equivalence)',
    tab: 'stability',
    category: 'Inference',
    shortSummary:
      'TOST against PROT = ±0.010 °C/yr: Spatial grids (paired SE) are STABLE; weekly and monthly aggregations (Method A independent SE) are INCONCLUSIVE because equivalence at this margin is not testable with five years of data. 0 reversals.',
    keyMetric: '2 STABLE • 2 INCONCLUSIVE • 0 REVERSALS',
  },
  {
    step: 8,
    title: 'Representation Sensitivity Index (Option A)',
    tab: 'attribution',
    category: 'Metric',
    shortSummary:
      'The reported provisional RSI is 0.5995581764290283, the mean of the four specified scores (SDR-010; 5Y pilot: 1.00 coverage, 0 reversals). It is close to the ceiling of about 0.60 for these alternatives and does not establish calibration acceptance. The earlier value 0.5959143907173985 is withdrawn.',
    keyMetric: 'Reported provisional RSI 0.5996',
  },
  {
    step: 9,
    title: 'Share of Observed Differences by Dimension',
    tab: 'attribution',
    category: 'Attribution',
    shortSummary:
      'Mean observed trend difference: 0.001188 °C/yr for weekly and monthly averaging, 0.000022 °C/yr for coarser grids. Both are below the ±0.010 °C/yr margin, so no percentage split is quoted.',
    keyMetric: 'Both differences below ±0.010 °C/yr (Ref)',
  },
  {
    step: 10,
    title: 'In-Situ Source Inventory (Descriptive)',
    tab: 'sources',
    category: 'Multisource',
    shortSummary:
      'ARGO floats (18 floats, 57 profiles, 8,141 in 7 bins [0,5)..[500,2000] + 11 >2000m = 8,152 accepted), BOBOA 2021 (735 rows, 1 finite value, 0 accepted), and RAMA 8s65e (1,141, 16 depths). No trend or stability result in this application uses these records.',
    keyMetric: '57 ARGO Profiles • 8,152 QC Levels',
  },
  {
    step: 11,
    title: 'Descriptive Colocation Diagnostic',
    tab: 'sources',
    category: 'Diagnostic',
    shortSummary:
      'Point-to-grid nearest cell matching shows ARGO - NOAA mean bias +0.0704 °C (294 pairs, 23 dates; descriptive only; OISST assimilates ARGO, so not independent validation). Cross-sensor TOST is strictly UNSUPPORTED.',
    keyMetric: 'ARGO - NOAA: +0.0704 °C (UNSUPPORTED TOST)',
  },
  {
    step: 12,
    title: 'In-Depth Researcher Interpretation',
    tab: 'interpretation',
    category: 'Synthesis',
    shortSummary:
      'Dynamic synthesis cards A through H bound to active experiment results, TOST intervals, attribution, multisource accounting, and replay ledger.',
    keyMetric: 'Sections A to H Synthesized',
  },
  {
    step: 13,
    title: 'Provenance Audit & Replay Verification',
    tab: 'provenance',
    category: 'Reproducibility',
    shortSummary:
      'Cryptographic provenance audit and independent replay verification (< 1e-12 numerical tolerance target); inspect live persisted ledger status.',
    keyMetric: 'Replay Ledger Audited (< 1e-12 Target)',
  },
];
