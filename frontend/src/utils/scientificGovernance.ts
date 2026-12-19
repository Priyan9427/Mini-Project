/**
 * Frozen scientific-governance values and capability presentation helpers.
 *
 * These values are copied from the repository's authoritative scientific
 * documentation (README.md, docs/SCIENTIFIC_VALIDATION.md). They must never be
 * recomputed, rounded, or substituted for one another in the UI.
 *
 * The capability helper reads only the backend capability matrix. The
 * documented fallback is used exclusively when the API is unavailable and is
 * labelled as such by ScientificScopeDisclosure; it is never inferred from a
 * visible configuration control.
 */

export const SCIENTIFIC_GOVERNANCE = Object.freeze({
  overallStatus: 'INCONCLUSIVE',
  calibrationStatus: 'CALIBRATION_NOT_ACCEPTED',
  scientificallyValidated: 0,
  /** SDR-010: mean of the four scores defined in docs/RSI_SPECIFICATION.md. */
  reportedRsi: 0.5995581764290283,
  /** SDR-010: withdrawn. No committed computation produces this value. */
  withdrawnRsi: 0.5959143907173985,
  reportedRsiLabel:
    'Reported provisional RSI (mean of the four specified alternatives, SDR-010)',
  withdrawnRsiLabel: 'Withdrawn value: no traceable origin (SDR-010)',
  methodA: 'Method A (independent standard errors)',
  methodB: 'Method B (common-calendar Moving Block Bootstrap)',
});

export const RSI_GOVERNANCE = Object.freeze({
  reported: SCIENTIFIC_GOVERNANCE.reportedRsi,
  withdrawn: SCIENTIFIC_GOVERNANCE.withdrawnRsi,
  reportedText: SCIENTIFIC_GOVERNANCE.reportedRsi.toFixed(16),
  withdrawnText: SCIENTIFIC_GOVERNANCE.withdrawnRsi.toFixed(16),
});

/**
 * The five information classes the UI must keep distinguishable. This is the
 * single presentation source; individual views must not restate or re-order it.
 */
export const INFORMATION_CLASSES = Object.freeze([
  {
    id: 'reference',
    label: 'Reference / illustrative',
    description:
      'Documented pilot, workflow narrative or canonical study definition. Not the selected investigation’s result.',
  },
  {
    id: 'source_catalogue',
    label: 'Public / tenant catalogue',
    description:
      'Dataset availability and metadata only. Catalogue availability is not proof that records were ingested.',
  },
  {
    id: 'investigation',
    label: 'Current investigation',
    description:
      'Persisted records belonging to the selected experiment or investigation. Not the canonical governance values.',
  },
  {
    id: 'verified_empirical',
    label: 'Verified empirical',
    description:
      'Observations traceable to ingested records and provenance. Record-level verification is not scientific validation.',
  },
  {
    id: 'synthetic_analytical',
    label: 'Synthetic / analytical',
    description:
      'Generated benchmarks, fixtures or analytical examples. They are not observational evidence.',
  },
] as const);

export type InformationClassId = (typeof INFORMATION_CLASSES)[number]['id'];

export const RSI_DISTINCTION =
  'The reported RSI is the mean of the four scores defined in the RSI specification (REP_1–REP_4). It is provisional. For these four alternatives the RSI cannot exceed about 0.60 with five years of data, because weekly and monthly averaging cannot be labelled stable. 0.5996 is therefore near the ceiling and is not evidence of moderate stability. The value 0.5959143907173985 was used earlier, but no computation produces it, so it is withdrawn (SDR-010). The reported RSI does not establish calibration acceptance or scientific validation.';

export const METHOD_PURPOSE = Object.freeze({
  methodA:
    'Method A evaluates TOST equivalence with independent standard errors, including cross-cadence comparisons without matched daily pairs.',
  methodB:
    'Method B applies a common-calendar Moving Block Bootstrap to preserve serial dependence when all seven applicability clauses pass and the representations share identical daily observations.',
  nonSuperiority:
    'Neither method is claimed more accurate or superior. Method B is reported only when its applicability contract passes; otherwise the documented Method A fallback applies.',
});

export const METHOD_B_CLAUSES: readonly { id: string; label: string }[] = [
  { id: 'identical_source_provenance', label: 'Identical physical source provenance' },
  { id: 'identical_daily_observations', label: 'Identical underlying daily observations' },
  {
    id: 'deterministic_linear_temporal_aggregation',
    label: 'Deterministic linear temporal aggregation only',
  },
  { id: 'zero_independent_sensor_noise', label: 'Zero independent sensor noise' },
  { id: 'sufficient_calendar_overlap', label: 'Sufficient calendar overlap' },
  { id: 'compatible_missing_data_rules', label: 'Compatible missing-data rules' },
  { id: 'valid_bootstrap_support', label: 'Valid bootstrap support' },
];

export const SAMPLING_DEFAULTS = Object.freeze({
  protThreshold: '0.010 °C/year',
  bootstrapReplications: 200,
  minObservations: 30,
  diagnosticAlpha: 0.01,
  sieveBootstraps: 4999,
  diagnosticSeed: 42,
  rng: 'PCG64',
  samplingSeed: 42,
  replacement: false,
  independenceNote:
    'Sampling uses PCG64 with replace=False. Alternatives are deterministic subsets of the same underlying daily observations and overlap; they are not independent evidence.',
});

export const DEPTH_CAPABILITY = Object.freeze({
  executionCapability: 'PARTIALLY_IMPLEMENTED',
  disclosure:
    'Depth regime is PARTIALLY_IMPLEMENTED: genuine ARGO/RAMA ingestion, QC accounting, pressure-to-depth conversion, vertical binning and descriptive depth slices execute. Cross-depth representation-stability/TOST inference is UNSUPPORTED because surface OISST (~0.2 m) cannot establish subsurface representation robustness; OISST subsurface values are never fabricated.',
});

export const MULTISOURCE_DISCLOSURE = Object.freeze({
  crossSensorTostInference: 'UNSUPPORTED',
  short:
    'Catalogue availability is not ingestion. Descriptive inspection is not stability inference. Geographic colocation is not sensor fusion. Compatibility is not inferential eligibility or scientific validation.',
  argoFoundationSst:
    'ARGO 0–5 m temperature is not identical to OISST foundation SST. A near-surface colocation compares different measurands and is not sensor equivalence or fusion.',
  points: [
    'Public/tenant catalogue availability and dataset metadata are not proof that empirical records were ingested.',
    'Descriptive depth slicing is not depth-stability inference.',
    'Geographic colocation is not sensor fusion.',
    'ARGO 0–5 m temperature is not identical to OISST foundation SST; near-surface colocation is descriptive and does not establish sensor equivalence.',
    'NOAA OISST v2.1 bias correction incorporates in-situ observations including ARGO; ARGO–OISST agreement is NOT independent source validation.',
    'Source composition is SCHEMA_ONLY: compositions are described and validated, but no execution path materializes a composition change, and cross-sensor statistical fusion and stability inference are UNSUPPORTED.',
    'A successful API response is not scientific validation.',
    'Formal cross-sensor TOST is UNSUPPORTED; any empirical count must trace to ingested records and provenance.',
  ],
});

export const CANONICAL_DIMENSION_ORDER = [
  'spatial_resolution',
  'temporal_resolution',
  'sampling_density',
  'temporal_window',
  'spatial_subdomain',
  'depth_regime',
  'source_composition',
] as const;

export type CanonicalDimension = (typeof CANONICAL_DIMENSION_ORDER)[number];

export const DIMENSION_LABELS: Record<CanonicalDimension, string> = {
  spatial_resolution: 'Spatial resolution',
  temporal_resolution: 'Temporal resolution',
  sampling_density: 'Sampling density',
  temporal_window: 'Temporal window / season',
  spatial_subdomain: 'Spatial subdomain',
  depth_regime: 'Depth regime',
  source_composition: 'Source composition',
};

export const EXECUTION_CAPABILITY_LABELS: Record<string, string> = {
  IMPLEMENTED_AND_EXECUTABLE: 'Fully executable',
  PARTIALLY_IMPLEMENTED: 'Partially executable',
  UNSUPPORTED: 'Unsupported',
  SCHEMA_ONLY: 'Schema only',
};

/**
 * Documented profile from the engine capability matrix. Used only as a clearly
 * labelled fallback when the canonical API cannot be reached.
 */
const DOCUMENTED_CAPABILITY_PROFILE: Record<CanonicalDimension, string> = {
  spatial_resolution: 'IMPLEMENTED_AND_EXECUTABLE',
  temporal_resolution: 'IMPLEMENTED_AND_EXECUTABLE',
  sampling_density: 'IMPLEMENTED_AND_EXECUTABLE',
  temporal_window: 'IMPLEMENTED_AND_EXECUTABLE',
  spatial_subdomain: 'IMPLEMENTED_AND_EXECUTABLE',
  depth_regime: 'PARTIALLY_IMPLEMENTED',
  source_composition: 'PARTIALLY_IMPLEMENTED',
};

export interface CapabilityDimensionView {
  id: CanonicalDimension;
  label: string;
  executionCapability: string;
  capabilityLabel: string;
}

export interface CapabilitySummary {
  source: 'canonical_api' | 'documented_profile';
  fullyExecutable: number;
  partiallyExecutable: number;
  unsupported: number;
  schemaOnly: number;
  total: number;
  dimensions: CapabilityDimensionView[];
}

function buildSummary(
  source: CapabilitySummary['source'],
  values: Record<string, string>,
): CapabilitySummary {
  const dimensions = CANONICAL_DIMENSION_ORDER.map((id) => {
    const executionCapability = values[id] ?? 'NOT_REPORTED';
    return {
      id,
      label: DIMENSION_LABELS[id],
      executionCapability,
      capabilityLabel: EXECUTION_CAPABILITY_LABELS[executionCapability] ?? 'Not reported',
    };
  });
  const count = (capability: string) =>
    dimensions.filter((dimension) => dimension.executionCapability === capability).length;
  return {
    source,
    fullyExecutable: count('IMPLEMENTED_AND_EXECUTABLE'),
    partiallyExecutable: count('PARTIALLY_IMPLEMENTED'),
    unsupported: count('UNSUPPORTED'),
    schemaOnly: count('SCHEMA_ONLY'),
    total: dimensions.length,
    dimensions,
  };
}

/**
 * Summarize the canonical capability matrix. Returns null when metadata is
 * unavailable; callers must show "capability metadata unavailable" instead of
 * inferring executable capability from configuration controls.
 */
export function summarizeCapabilities(
  canonicalDimensions?: Record<string, string> | null,
  dimensions?: Record<string, { execution_capability?: string | null }> | null,
): CapabilitySummary | null {
  const values: Record<string, string> = {};
  for (const id of CANONICAL_DIMENSION_ORDER) {
    const capability =
      dimensions?.[id]?.execution_capability ?? canonicalDimensions?.[id] ?? null;
    if (capability) values[id] = capability;
  }
  if (Object.keys(values).length === 0) return null;
  return buildSummary('canonical_api', values);
}

/** Clearly labelled documented fallback for when the capability API is down. */
export function documentedCapabilitySummary(): CapabilitySummary {
  return buildSummary('documented_profile', DOCUMENTED_CAPABILITY_PROFILE);
}

export function isReportedRsiDisplayed(value: number | null | undefined): boolean {
  return value != null && Math.abs(value - SCIENTIFIC_GOVERNANCE.reportedRsi) < 1e-15;
}

export function formatProvisionalRsi(value: number): string {
  return value.toFixed(16);
}
