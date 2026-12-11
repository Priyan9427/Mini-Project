import type {
  ControlledInvestigation,
  ControlledInvestigationRun,
  MultidimensionalStabilityProfile,
  RegisteredEvidenceConfig,
} from '../api/client';

type LooseRecord = Record<string, unknown>;

export const DIMENSION_LABELS: Record<string, string> = {
  spatial_resolution: 'Spatial resolution',
  temporal_resolution: 'Temporal resolution',
  sampling_density: 'Sampling density',
  temporal_window: 'Temporal window / season',
  spatial_subdomain: 'Spatial subdomain',
  depth_regime: 'Depth regime',
  source_composition: 'Source composition',
};

const DIMENSION_ALIASES: Record<string, string> = {
  spatial_scale: 'spatial_resolution',
  spatial_coarsening: 'spatial_resolution',
  grid_resolution: 'spatial_resolution',
  temporal_scale: 'temporal_resolution',
  temporal_aggregation: 'temporal_resolution',
  cadence: 'temporal_resolution',
  sampling: 'sampling_density',
  subsampling: 'sampling_density',
  window: 'temporal_window',
  seasonal_selection: 'temporal_window',
  study_period: 'temporal_window',
  subdomain: 'spatial_subdomain',
  bounding_box: 'spatial_subdomain',
  spatial_subset: 'spatial_subdomain',
  depth: 'depth_regime',
  depth_layer: 'depth_regime',
  vertical_regime: 'depth_regime',
  composition: 'source_composition',
  source: 'source_composition',
  source_dependency: 'source_composition',
  observation_subset: 'source_composition',
};

export type StatusTone =
  | 'positive'
  | 'warning'
  | 'inconclusive'
  | 'negative'
  | 'unsupported'
  | 'neutral'
  | 'baseline';

export interface BaselineSummary {
  repId: string;
  configName: string | null;
  configId: string | null;
  configVersion: number | null;
  provider: string | null;
  period: string | null;
  boundingBox: string | null;
  spatialResolution: string | null;
  temporalAggregation: string | null;
  samplingDensity: string | null;
  depth: string | null;
  direction: string | null;
  effect: number | null;
  ci95: string | null;
  sampleSize: number | null;
  cellObservations: number | null;
  executionStatus: string;
  scientificStatus: string;
}

export interface DimensionChange {
  dimension: string;
  label: string;
  before: string;
  after: string;
}

export interface AlternativeRow {
  run: ControlledInvestigationRun;
  config: RegisteredEvidenceConfig | undefined;
  name: string;
  changes: DimensionChange[];
  comparison: LooseRecord | null;
  isEvidence: boolean;
  validationOutcome: string | null;
  isExecutable: boolean | null;
  gateStatus: string;
  reason: string | null;
}

export interface OutcomeCounts {
  totalAlternatives: number;
  baselineRuns: number;
  successful: number;
  inconclusive: number;
  unsupported: number;
  failed: number;
  other: number;
}

export interface ScientificCounts {
  tested: number;
  valid: number;
  stable: number;
  inconclusive: number;
  unsupported: number;
  failedOrIneligible: number;
  reversals: number;
}

export function asRecord(value: unknown): LooseRecord | null {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? (value as LooseRecord)
    : null;
}

export function asString(value: unknown): string | null {
  return typeof value === 'string' && value.trim() !== '' ? value : null;
}

export function asNumber(value: unknown): number | null {
  if (typeof value === 'number') {
    return Number.isFinite(value) ? value : null;
  }
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

export function asStringArray(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => {
      if (typeof item === 'string') return item;
      if (typeof item === 'number') return String(item);
      return null;
    })
    .filter((item): item is string => Boolean(item));
}

export function formatCompactNumber(value: number, digits = 4): string {
  const fixed = value.toFixed(digits);
  return fixed.replace(/\.?0+$/, '');
}

export function formatSignedNumber(value: number): string {
  return `${value >= 0 ? '+' : ''}${value.toFixed(4)}`;
}

export function formatBoundingBox(value: unknown): string | null {
  const bbox = asRecord(value);
  if (!bbox) return null;
  const latMin = asNumber(bbox.lat_min);
  const latMax = asNumber(bbox.lat_max);
  const lonMin = asNumber(bbox.lon_min);
  const lonMax = asNumber(bbox.lon_max);
  if (latMin == null || latMax == null || lonMin == null || lonMax == null) {
    return null;
  }
  return `${formatCompactNumber(latMin, 2)}–${formatCompactNumber(latMax, 2)}° lat, ${formatCompactNumber(lonMin, 2)}–${formatCompactNumber(lonMax, 2)}° lon`;
}

export function canonicalDimension(dimension: string): string | null {
  const key = dimension.trim().toLowerCase();
  if (key === 'spatial' || key === 'temporal') return null;
  return DIMENSION_LABELS[key] ? key : DIMENSION_ALIASES[key] ?? null;
}

export function dimensionLabel(dimension: string): string {
  const canonical = canonicalDimension(dimension);
  if (canonical) return DIMENSION_LABELS[canonical];
  if (dimension === 'spatial') return 'Spatial representation';
  if (dimension === 'temporal') return 'Temporal representation';
  return dimension.replace(/_/g, ' ');
}

export function findRegisteredConfig(
  configs: RegisteredEvidenceConfig[],
  configId: string | null | undefined,
  version?: number | null,
): RegisteredEvidenceConfig | undefined {
  if (!configId) return undefined;
  return (
    configs.find(
      (config) =>
        config.config_id === configId && (version == null || config.version === version),
    ) ??
    configs.find((config) => config.config_id === configId)
  );
}

export function getConfigSpec(
  config: RegisteredEvidenceConfig | undefined,
): LooseRecord | null {
  return asRecord(config?.config);
}

function spatialSummary(spec: LooseRecord | null): string | null {
  const representation = asRecord(spec?.representation);
  const spatial = asRecord(representation?.spatial);
  const parts = [
    asNumber(spatial?.grid_resolution_deg) != null
      ? `${formatCompactNumber(asNumber(spatial?.grid_resolution_deg)!, 2)}°`
      : null,
    formatBoundingBox(spatial?.bounding_box),
  ].filter((part): part is string => Boolean(part));
  return parts.length > 0 ? parts.join(' · ') : null;
}

function temporalSummary(spec: LooseRecord | null): string | null {
  const representation = asRecord(spec?.representation);
  const temporal = asRecord(representation?.temporal);
  const parts = [
    asString(temporal?.aggregation),
    asStringArray(temporal?.seasonal_selections).join(', ') || null,
  ].filter((part): part is string => Boolean(part));
  return parts.length > 0 ? parts.join(' · ') : null;
}

/**
 * Read one representation value from a backend EvidenceConfigSpec.
 *
 * This is presentation only: no scientific classification is recomputed. Missing
 * values are returned as null so callers can say "not available" instead of
 * inventing a setting that the backend did not persist.
 */
export function dimensionValue(
  spec: LooseRecord | null,
  dimension: string,
): string | null {
  if (!spec) return null;
  const representation = asRecord(spec.representation);
  const canonical = canonicalDimension(dimension);

  if (!canonical) {
    if (dimension === 'spatial') return spatialSummary(spec);
    if (dimension === 'temporal') return temporalSummary(spec);
    return null;
  }

  switch (canonical) {
    case 'spatial_resolution': {
      const spatial = asRecord(representation?.spatial);
      const value = asNumber(spatial?.grid_resolution_deg);
      return value != null ? `${formatCompactNumber(value, 2)}°` : null;
    }
    case 'temporal_resolution': {
      const temporal = asRecord(representation?.temporal);
      return asString(temporal?.aggregation);
    }
    case 'temporal_window': {
      const temporal = asRecord(representation?.temporal);
      const seasons = asStringArray(temporal?.seasonal_selections);
      if (seasons.length > 0) return seasons.join(', ');
      const windows = Array.isArray(temporal?.temporal_windows)
        ? temporal.temporal_windows
            .map((window) => asString(asRecord(window)?.label))
            .filter((label): label is string => Boolean(label))
        : [];
      return windows.length > 0 ? windows.join(', ') : 'No window restriction';
    }
    case 'sampling_density': {
      const sampling = asRecord(representation?.sampling);
      const value = asNumber(sampling?.sampling_density);
      return value != null ? `${Math.round(value * 100)}%` : null;
    }
    case 'depth_regime': {
      const depth = asRecord(representation?.depth);
      const layers = asStringArray(depth?.vertical_layers);
      if (layers.length > 0) return layers.join(', ');
      const scope = asString(depth?.depth_scope);
      if (scope) return scope;
      return depth?.surface_only === true ? 'Surface only' : null;
    }
    case 'spatial_subdomain': {
      const spatial = asRecord(representation?.spatial);
      return formatBoundingBox(spatial?.bounding_box);
    }
    case 'source_composition': {
      const composition = asRecord(spec.composition);
      const sources = Array.isArray(composition?.sources) ? composition.sources : [];
      const included = sources
        .map((source) => asRecord(source))
        .filter((source) => source?.included !== false)
        .map((source) => asString(source?.source_dataset_id))
        .filter((source): source is string => Boolean(source));
      return included.length > 0 ? included.join(', ') : null;
    }
    default:
      return null;
  }
}

export function buildDimensionChange(
  dimension: string,
  baselineSpec: LooseRecord | null,
  alternativeSpec: LooseRecord | null,
): DimensionChange {
  return {
    dimension,
    label: dimensionLabel(dimension),
    before: dimensionValue(baselineSpec, dimension) ?? 'Not available',
    after: dimensionValue(alternativeSpec, dimension) ?? 'Not available',
  };
}

export function readBaselineSummary(
  investigation: ControlledInvestigation,
  registeredConfigs: RegisteredEvidenceConfig[],
): BaselineSummary {
  const baselineRun = investigation.runs.find((run) => run.role === 'baseline') ?? null;
  const config = findRegisteredConfig(
    registeredConfigs,
    investigation.baseline_config_id ?? baselineRun?.config_id,
    baselineRun?.config_version,
  );
  const spec = getConfigSpec(config);
  const finding = asRecord(investigation.baseline_finding);
  const evidence = asRecord(finding?.evidence_configuration);
  const dataset = asRecord(finding?.dataset_identifiers);
  const coverage = asRecord(finding?.temporal_and_spatial_coverage);
  const effectRecord = asRecord(finding?.effect_estimate);
  const uncertainty = asRecord(finding?.uncertainty_information);
  const sample = asRecord(finding?.sample_size);
  const dateRange = asRecord(dataset?.date_range);
  const evidenceTemporal = asRecord(asRecord(spec?.representation)?.temporal);
  const evidenceSpatial = asRecord(asRecord(spec?.representation)?.spatial);

  const startDate =
    asString(coverage?.start_date) ??
    asString(dateRange?.start_date) ??
    asString(evidenceTemporal?.start_date);
  const endDate =
    asString(coverage?.end_date) ??
    asString(dateRange?.end_date) ??
    asString(evidenceTemporal?.end_date);

  const boundingBox =
    formatBoundingBox(evidence?.bounding_box) ??
    formatBoundingBox(coverage?.bounding_box) ??
    formatBoundingBox(evidenceSpatial?.bounding_box);

  const effect =
    asNumber(effectRecord?.effective_trend_degC_per_yr) ??
    asNumber(effectRecord?.regional_trend_area_weighted) ??
    asNumber(effectRecord?.hac_trend_degC_per_yr) ??
    baselineRun?.effect_estimate ??
    null;

  const ciLower = asNumber(uncertainty?.bootstrap_ci_95_lower);
  const ciUpper = asNumber(uncertainty?.bootstrap_ci_95_upper);
  const ci95 =
    ciLower != null && ciUpper != null
      ? `[${formatSignedNumber(ciLower)}, ${formatSignedNumber(ciUpper)}] °C/yr`
      : null;

  const spatialResolution =
    dimensionValue(spec, 'spatial_resolution') ??
    (asNumber(evidence?.spatial_resolution_deg) != null
      ? `${formatCompactNumber(asNumber(evidence?.spatial_resolution_deg)!, 2)}°`
      : null);
  const temporalAggregation =
    dimensionValue(spec, 'temporal_resolution') ??
    asString(evidence?.temporal_aggregation);

  return {
    repId: baselineRun?.rep_id ?? 'REP_0',
    configName: config?.name ?? asString(spec?.name),
    configId: config?.config_id ?? investigation.baseline_config_id ?? baselineRun?.config_id ?? null,
    configVersion: config?.version ?? baselineRun?.config_version ?? null,
    provider: asString(dataset?.provider),
    period: startDate && endDate ? `${startDate} → ${endDate}` : startDate ?? endDate ?? null,
    boundingBox,
    spatialResolution,
    temporalAggregation,
    samplingDensity: dimensionValue(spec, 'sampling_density'),
    depth: dimensionValue(spec, 'depth_regime'),
    direction: asString(finding?.finding_direction) ?? baselineRun?.finding_direction ?? null,
    effect,
    ci95,
    sampleSize: asNumber(sample?.n_timesteps) ?? baselineRun?.sample_size ?? null,
    cellObservations: asNumber(sample?.valid_cell_observations),
    executionStatus: baselineRun?.outcome_status ?? 'NOT RECORDED',
    scientificStatus: baselineRun?.stability_status ?? 'BASELINE_REFERENCE',
  };
}

export interface BaselineProvenance {
  sourceDatasetIds: string[];
  datasetVersion: string | null;
  datasetSha256: string | null;
  preparedBaselineSha256: string | null;
  provider: string | null;
  isSynthetic: boolean | null;
  findingId: string | null;
  canonicalFindingSha256: string | null;
  configHash: string | null;
  representationHash: string | null;
  compositionHash: string | null;
  analysisLockSha256: string | null;
  provenanceReferences: Array<{ label: string; value: string }>;
  meanCoveragePercentage: number | null;
  effectiveOceanAreaKm2: number | null;
  spatialCoverage: number | null;
  temporalCompleteness: number | null;
}

function formatProvenanceValue(value: unknown): string | null {
  if (typeof value === 'string') return value.trim() !== '' ? value : null;
  if (typeof value === 'number') return Number.isFinite(value) ? String(value) : null;
  if (typeof value === 'boolean') return value ? 'true' : 'false';
  const items = asStringArray(value);
  return items.length > 0 ? items.join(', ') : null;
}

/**
 * Read the persisted baseline provenance envelope without inferring missing values.
 *
 * The baseline finding is the backend's canonical record; this helper only
 * surfaces fields that are actually present so the Workbench can show
 * "Not recorded" instead of inventing dataset lineage.
 */
export function readBaselineProvenance(
  investigation: ControlledInvestigation,
): BaselineProvenance {
  const baselineRun = investigation.runs.find((run) => run.role === 'baseline') ?? null;
  const finding = asRecord(investigation.baseline_finding);
  const dataset = asRecord(finding?.dataset_identifiers);
  const evidence = asRecord(finding?.evidence_configuration);
  const coverage = asRecord(finding?.temporal_and_spatial_coverage);
  const provenanceRefs = asRecord(finding?.provenance_references);
  const isSynthetic =
    typeof dataset?.is_synthetic === 'boolean'
      ? dataset.is_synthetic
      : typeof investigation.is_synthetic === 'boolean'
        ? investigation.is_synthetic
        : null;

  const provenanceReferences = provenanceRefs
    ? Object.entries(provenanceRefs)
        .map(([label, value]) => ({ label, value: formatProvenanceValue(value) }))
        .filter((entry): entry is { label: string; value: string } => entry.value != null)
    : [];

  return {
    sourceDatasetIds: asStringArray(dataset?.source_dataset_ids),
    datasetVersion: asString(dataset?.dataset_version),
    datasetSha256: asString(dataset?.dataset_sha256),
    preparedBaselineSha256: asString(dataset?.prepared_baseline_sha256),
    provider: asString(dataset?.provider),
    isSynthetic,
    findingId: asString(finding?.finding_id),
    canonicalFindingSha256: asString(finding?.canonical_sha256),
    configHash:
      asString(evidence?.config_hash) ?? baselineRun?.config_hash ?? null,
    representationHash: asString(evidence?.representation_hash),
    compositionHash: asString(evidence?.composition_hash),
    analysisLockSha256:
      asString(provenanceRefs?.analysis_lock_sha256) ??
      investigation.analysis_lock.lock_sha256 ??
      null,
    provenanceReferences,
    meanCoveragePercentage: asNumber(coverage?.mean_coverage_percentage),
    effectiveOceanAreaKm2: asNumber(coverage?.effective_ocean_area_km2),
    spatialCoverage: asNumber(coverage?.spatial_coverage),
    temporalCompleteness: asNumber(coverage?.temporal_completeness),
  };
}

/**
 * Locate the per-config replay detail emitted by the backend replay engine.
 * Replay details are keyed by alternative configuration id.
 */
export function readRunReplayDetail(
  replay: { details?: Record<string, unknown> } | null | undefined,
  configId: string | null | undefined,
): LooseRecord | null {
  if (!configId) return null;
  const runs = asRecord(asRecord(replay?.details)?.runs);
  return asRecord(runs?.[configId]);
}

export function findComparisonForRun(
  run: ControlledInvestigationRun,
  comparisons: LooseRecord[],
): LooseRecord | null {
  return (
    comparisons.find((comparison) => asString(comparison.rep_id) === run.rep_id) ??
    comparisons.find(
      (comparison) => asString(comparison.alternative_config_id) === run.config_id,
    ) ??
    null
  );
}

export function buildAlternativeRows(
  investigation: ControlledInvestigation,
  registeredConfigs: RegisteredEvidenceConfig[],
  comparisons: LooseRecord[],
): AlternativeRow[] {
  const baselineRun = investigation.runs.find((run) => run.role === 'baseline') ?? null;
  const baselineConfig = findRegisteredConfig(
    registeredConfigs,
    investigation.baseline_config_id ?? baselineRun?.config_id,
    baselineRun?.config_version,
  );
  const baselineSpec = getConfigSpec(baselineConfig);

  return investigation.runs
    .filter((run) => run.role === 'alternative')
    .map((run) => {
      const config = findRegisteredConfig(registeredConfigs, run.config_id, run.config_version);
      const spec = getConfigSpec(config);
      const comparison = findComparisonForRun(run, comparisons);
      const validationOutcome =
        run.validation_outcome ?? config?.latest_validation_outcome ?? null;
      const isExecutable = config?.is_executable ?? null;
      let gateStatus = validationOutcome ?? 'NOT RECORDED';
      if (run.outcome_status === 'INVALID_CONFIGURATION') gateStatus = 'REJECTED';
      if (run.outcome_status === 'UNSUPPORTED_ANALYSIS') gateStatus = 'UNSUPPORTED';
      if (isExecutable === false && gateStatus === 'NOT RECORDED') gateStatus = 'NOT EXECUTABLE';

      return {
        run,
        config,
        name: config?.name ?? run.rep_id,
        changes: run.changed_dimensions.map((dimension) =>
          buildDimensionChange(dimension, baselineSpec, spec),
        ),
        comparison,
        isEvidence: comparison?.is_valid_comparison === true,
        validationOutcome,
        isExecutable,
        gateStatus,
        reason:
          run.error_message ??
          asString(comparison?.ineligibility_reason) ??
          null,
      };
    });
}

export function buildOutcomeCounts(runs: ControlledInvestigationRun[]): OutcomeCounts {
  const alternatives = runs.filter((run) => run.role === 'alternative');
  const counts: OutcomeCounts = {
    totalAlternatives: alternatives.length,
    baselineRuns: runs.filter((run) => run.role === 'baseline').length,
    successful: 0,
    inconclusive: 0,
    unsupported: 0,
    failed: 0,
    other: 0,
  };
  const failedStatuses = new Set([
    'INVALID_CONFIGURATION',
    'INSUFFICIENT_OBSERVATIONS',
    'DATA_INGESTION_FAILURE',
    'ANALYSIS_FAILURE',
  ]);

  alternatives.forEach((run) => {
    if (run.outcome_status === 'SUCCESS') counts.successful += 1;
    else if (run.outcome_status === 'STATISTICAL_INCONCLUSIVE') counts.inconclusive += 1;
    else if (run.outcome_status === 'UNSUPPORTED_ANALYSIS') counts.unsupported += 1;
    else if (failedStatuses.has(run.outcome_status)) counts.failed += 1;
    else counts.other += 1;
  });

  return counts;
}

export function buildScientificCounts(
  profile: MultidimensionalStabilityProfile | null | undefined,
): ScientificCounts | null {
  if (!profile) return null;
  return {
    tested: profile.tested_configurations_count,
    valid: profile.valid_comparisons_count,
    stable: profile.supporting_comparisons.filter(
      (comparison) => asString(comparison.conclusion_category) === 'STABLE',
    ).length,
    inconclusive: profile.inconclusive_count,
    unsupported: profile.unsupported_count,
    failedOrIneligible: profile.failed_or_ineligible_count,
    reversals: profile.reversals_count,
  };
}

export function statusTone(status: string | null | undefined): StatusTone {
  if (!status) return 'neutral';
  const normalized = status.toUpperCase();
  if (
    normalized === 'BASELINE_REFERENCE' ||
    normalized === 'BASELINE'
  ) {
    return 'baseline';
  }
  if (
    normalized === 'STABLE' ||
    normalized === 'HIGH' ||
    normalized === 'SUCCESS' ||
    normalized === 'VALID' ||
    normalized === 'ELIGIBLE' ||
    normalized === 'EXACT_REPLAY' ||
    normalized === 'IMPLEMENTED_AND_EXECUTABLE' ||
    normalized === 'PASSED' ||
    normalized === 'YES'
  ) {
    return 'positive';
  }
  if (
    normalized === 'INCONCLUSIVE' ||
    normalized === 'STATISTICAL_INCONCLUSIVE'
  ) {
    return 'inconclusive';
  }
  if (
    normalized === 'UNSUPPORTED' ||
    normalized === 'UNSUPPORTED_ANALYSIS' ||
    normalized === 'SCHEMA_ONLY'
  ) {
    return 'unsupported';
  }
  if (
    normalized === 'FAILED' ||
    normalized === 'FAILURE' ||
    normalized === 'REJECTED' ||
    normalized === 'INVALID' ||
    normalized === 'INVALID_CONFIGURATION' ||
    normalized === 'DATA_INGESTION_FAILURE' ||
    normalized === 'ANALYSIS_FAILURE' ||
    normalized === 'INSUFFICIENT_OBSERVATIONS' ||
    normalized === 'UNAVAILABLE' ||
    normalized === 'NOT_EXECUTABLE' ||
    normalized === 'FAILED_MISMATCH'
  ) {
    return 'negative';
  }
  if (
    normalized === 'WARNING' ||
    normalized === 'PARTIAL' ||
    normalized === 'PARTIALLY_IMPLEMENTED' ||
    normalized === 'MEDIUM' ||
    normalized === 'WEAKENED' ||
    normalized === 'DIFFERENTLY_EXPLAINED' ||
    normalized === 'MISSING_OR_INELIGIBLE' ||
    normalized === 'COMPATIBLE_REPLAY'
  ) {
    return 'warning';
  }
  if (
    normalized === 'LOW' ||
    normalized === 'DISAPPEARED' ||
    normalized === 'DIRECTIONAL_REVERSAL' ||
    normalized === 'UNSTABLE'
  ) {
    return 'negative';
  }
  return 'neutral';
}

export function statusLabel(status: string | null | undefined): string {
  if (!status) return 'NOT RECORDED';
  const normalized = status.toUpperCase();
  const overrides: Record<string, string> = {
    BASELINE_REFERENCE: 'BASELINE REFERENCE',
    MISSING_OR_INELIGIBLE: 'MISSING / INELIGIBLE',
    STATISTICAL_INCONCLUSIVE: 'STATISTICAL INCONCLUSIVE',
    UNSUPPORTED_ANALYSIS: 'UNSUPPORTED ANALYSIS',
    INVALID_CONFIGURATION: 'INVALID CONFIGURATION',
    IMPLEMENTED_AND_EXECUTABLE: 'EXECUTABLE',
    PARTIALLY_IMPLEMENTED: 'PARTIALLY SUPPORTED',
    SCHEMA_ONLY: 'SCHEMA ONLY',
    NOT_EXECUTABLE: 'NOT EXECUTABLE',
  };
  return overrides[normalized] ?? normalized.replace(/_/g, ' ');
}
