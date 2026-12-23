import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios';
import { z } from 'zod';
import { getAuthCredentials } from './authSession';

const API_BASE = '/api/v1';

export class ApiAuthError extends Error {
  public readonly statusCode: 401 | 403;
  public readonly detail: string;

  constructor(statusCode: 401 | 403, detail: string) {
    super(detail);
    this.name = 'ApiAuthError';
    this.statusCode = statusCode;
    this.detail = detail;
  }
}

type AuthFailureHandler = (err: ApiAuthError) => void;
const authFailureHandlers = new Set<AuthFailureHandler>();

export function subscribeAuthFailures(handler: AuthFailureHandler): () => void {
  authFailureHandlers.add(handler);
  return () => {
    authFailureHandlers.delete(handler);
  };
}

function notifyAuthFailure(err: ApiAuthError): void {
  authFailureHandlers.forEach((h) => h(err));
}

export function extractFastApiErrorMessage(err: unknown): string {
  if (err instanceof ApiAuthError) {
    return err.detail;
  }
  if (axios.isAxiosError(err)) {
    const status = err.response?.status;

    // Rate limit: provide actionable retry guidance using the Retry-After header.
    if (status === 429) {
      const retryAfter = err.response?.headers?.['retry-after'];
      if (retryAfter) {
        const seconds = parseInt(retryAfter, 10);
        if (!isNaN(seconds) && seconds > 0) {
          return `Rate limit exceeded. Please retry in ${seconds}s.`;
        }
      }
      return 'Rate limit exceeded. Please wait a moment before retrying.';
    }

    const data = err.response?.data as Record<string, unknown> | undefined;
    if (data && typeof data === 'object' && 'detail' in data) {
      const detail = data.detail;
      if (typeof detail === 'string') {
        return detail;
      }
      if (Array.isArray(detail)) {
        return detail
          .map((item) => {
            if (item && typeof item === 'object') {
              const loc = Array.isArray((item as { loc?: unknown[] }).loc)
                ? (item as { loc: unknown[] }).loc.slice(1).join('.')
                : '';
              const msg = String((item as { msg?: unknown }).msg || 'Invalid value');
              return loc ? `${loc}: ${msg}` : msg;
            }
            return String(item);
          })
          .join('; ');
      }
    }
    return err.message || 'API request failed';
  }
  if (err instanceof Error) {
    return err.message;
  }
  return String(err);
}

export const apiClient = axios.create({
  baseURL: API_BASE,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 45000,
});

/** Generate a compact UUID-v4-like identifier for request correlation. */
function generateRequestId(): string {
  // crypto.randomUUID is available in all modern browsers and Node ≥ 14.17.
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID().replace(/-/g, '');
  }
  // Fallback: hex string from Math.random (non-cryptographic, sufficient for tracing).
  return Array.from({ length: 4 }, () =>
    Math.floor(Math.random() * 0xffffffff)
      .toString(16)
      .padStart(8, '0'),
  ).join('');
}

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const creds = getAuthCredentials();
  if (creds?.apiKey) {
    config.headers.set('X-API-Key', creds.apiKey);
    if (creds.tenantId) {
      config.headers.set('X-Tenant-ID', creds.tenantId);
    } else {
      config.headers.delete('X-Tenant-ID');
    }
  } else {
    config.headers.delete('X-API-Key');
    config.headers.delete('X-Tenant-ID');
  }
  // Attach a per-request correlation ID so server logs and client-side errors
  // share a common identifier for debugging.
  if (!config.headers.get('X-Request-ID')) {
    config.headers.set('X-Request-ID', generateRequestId());
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const status = error.response?.status;
    if (status === 401 || status === 403) {
      let detail =
        status === 401
          ? 'Authentication required (HTTP 401). Please provide a valid API key.'
          : 'Authorization denied (HTTP 403). Your credential lacks permission for this action.';

      const rawData = error.response?.data;
      if (rawData instanceof Blob) {
        try {
          const text = await rawData.text();
          const parsed = JSON.parse(text) as { detail?: unknown };
          if (typeof parsed.detail === 'string' && parsed.detail) {
            detail = parsed.detail;
          }
        } catch {
          // Keep generic detail on non-JSON blob error
        }
      } else if (rawData && typeof rawData === 'object' && 'detail' in rawData) {
        const rawDetail = (rawData as { detail?: unknown }).detail;
        if (typeof rawDetail === 'string' && rawDetail) {
          detail = rawDetail;
        }
      }

      const authErr = new ApiAuthError(status, detail);
      notifyAuthFailure(authErr);
      return Promise.reject(authErr);
    }
    return Promise.reject(error);
  }
);

// Zod Schemas for Runtime Validation
export const HealthSchema = z.object({
  status: z.string(),
  timestamp_utc: z.string(),
  version: z.string(),
  scientific_engine: z.string(),
  // Extended fields added in v0.5+ — optional for backward compatibility with
  // older deployments that may not yet include them.
  db_status: z.enum(['ok', 'unavailable', 'unknown']).optional(),
  uptime_seconds: z.number().nullable().optional(),
  details: z.record(z.string(), z.unknown()).optional(),
});
export type Health = z.infer<typeof HealthSchema>;

export const DatasetVariableSchema = z.object({
  name: z.string(),
  units: z.string(),
  description: z.string(),
  standard_name: z.string(),
});

export const DatasetInfoSchema = z.object({
  dataset_id: z.string().optional(),
  dataset_name: z.string(),
  product_type: z.string(),
  version: z.string(),
  provider: z.string(),
  study_domain: z.string(),
  observation_level_note: z.string().optional(),
  temporal_range: z.record(z.string(), z.string()),
  bounding_box: z.record(z.string(), z.number()),
  spatial_resolution: z.number(),
  variables: z.array(DatasetVariableSchema),
  effective_ocean_area_km2: z.number(),
  total_grid_cells: z.number(),
  admitted_ocean_cells: z.number(),
  excluded_land_cells: z.number(),
  mask_source: z.string(),
  area_weighting_method: z.string(),
});
export type DatasetInfo = z.infer<typeof DatasetInfoSchema>;

export const CoveragePointSchema = z.object({
  date: z.string(),
  valid_ocean_area_km2: z.number(),
  coverage_percentage: z.number(),
  n_valid_cells: z.number(),
  source_file: z.string().nullable().optional(),
  sha256_checksum: z.string().nullable().optional(),
});
export type CoveragePoint = z.infer<typeof CoveragePointSchema>;

export const DatasetCoverageSchema = z.object({
  study_period_start: z.string(),
  study_period_end: z.string(),
  total_expected_days: z.number(),
  unique_available_valid_dates: z.number(),
  missing_date_count: z.number(),
  missing_dates: z.array(z.string()).default([]),
  invalid_file_count: z.number().default(0),
  invalid_files: z.array(z.string()).default([]),
  duplicate_file_count: z.number().default(0),
  duplicate_dates: z.array(z.string()).default([]),
  out_of_period_file_count: z.number().default(0),
  out_of_period_files: z.array(z.string()).default([]),
  temporal_coverage_pct: z.number(),
  mean_spatial_coverage_pct: z.number(),
  is_complete_archive: z.boolean(),
  effective_ocean_area_km2: z.number(),
  total_ocean_cells: z.number(),
  coverage_timeseries: z.array(CoveragePointSchema),
  cache_manifest_present: z.boolean().default(false),
  manifest_checksum_count: z.number().default(0),
  sample_checksums: z.record(z.string(), z.string()).default({}),
  overall_mean_coverage_pct: z.number(),
  sample_timesteps: z.number(),
});
export type DatasetCoverage = z.infer<typeof DatasetCoverageSchema>;

export const SpatialGridSampleSchema = z.object({
  lats: z.array(z.number()),
  lons: z.array(z.number()),
  ocean_mask: z.array(z.array(z.number())),
  sst_available: z.boolean().default(false),
  sample_sst: z.array(z.array(z.number().nullable())).nullable().optional(),
  sample_file: z.string().nullable().optional(),
  sample_date: z.string().nullable().optional(),
  sample_sha256: z.string().nullable().optional(),
  sst_unavailable_reason: z.string().nullable().optional(),
  lat_bounds: z.array(z.number()).optional(),
  lon_bounds: z.array(z.number()).optional(),
});
export type SpatialGridSample = z.infer<typeof SpatialGridSampleSchema>;

export const RepresentationInfoSchema = z.object({
  id: z.string(),
  name: z.string(),
  temporal_resolution: z.enum(['daily', 'weekly', 'monthly']),
  spatial_resolution: z.number(),
  description: z.string(),
  min_valid_fraction: z.number(),
  is_baseline: z.boolean(),
  status: z.enum(['SUPPORTED', 'UNSUPPORTED', 'PLANNED']),
  dimension: z.enum(['baseline', 'temporal_resolution', 'spatial_resolution', 'sampling_density']).optional(),
  sampling_density: z.number().optional(),
  sampling_strategy: z.string().nullable().optional(),
  capability_notes: z.string().nullable().optional(),
});
export type RepresentationInfo = z.infer<typeof RepresentationInfoSchema>;

export const RepresentationsListSchema = z.object({
  representations: z.array(RepresentationInfoSchema),
});
export type RepresentationsList = z.infer<typeof RepresentationsListSchema>;

export const ExperimentSummarySchema = z.object({
  experiment_id: z.string(),
  name: z.string(),
  description: z.string().nullable().optional(),
  research_question: z.string().nullable().optional(),
  status: z.string(),
  is_full_success: z.boolean(),
  is_partial_scientific_failure: z.boolean(),
  created_at_utc: z.string(),
  started_at_utc: z.string().nullable().optional(),
  completed_at_utc: z.string().nullable().optional(),
  duration_seconds: z.number().nullable().optional(),
  manifest_hash: z.string(),
  global_seed: z.number(),
  error_message: z.string().nullable().optional(),
  execution_mode: z.string().nullable().optional(),
  overall_stability: z.string().nullable().optional(),
  rsi_score: z.number().nullable().optional(),
  dominant_dimension: z.string().nullable().optional(),
  baseline_trend: z.number().nullable().optional(),
  baseline_hac_se: z.number().nullable().optional(),
  prot_threshold: z.number().nullable().optional(),
  start_date: z.string().nullable().optional(),
  end_date: z.string().nullable().optional(),
  bounding_box: z.record(z.string(), z.number()).nullable().optional(),
  n_representations: z.number().nullable().optional(),
  n_comparisons: z.number().nullable().optional(),
  latest_replay_status: z.string().nullable().optional(),
  dataset_name: z.string().nullable().optional(),
});
export type ExperimentSummary = z.infer<typeof ExperimentSummarySchema>;

export const PaginatedExperimentHistorySchema = z.object({
  items: z.array(ExperimentSummarySchema),
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
  has_more: z.boolean(),
});
export type PaginatedExperimentHistory = z.infer<typeof PaginatedExperimentHistorySchema>;

export const WorkspaceDatasetSummarySchema = z.object({
  dataset_id: z.string(),
  dataset_name: z.string(),
  product_type: z.string(),
  version: z.string(),
  study_domain: z.string(),
  spatial_resolution: z.number(),
  start_date: z.string(),
  end_date: z.string(),
  total_expected_days: z.number(),
  unique_available_valid_dates: z.number(),
  missing_date_count: z.number(),
  invalid_file_count: z.number(),
  duplicate_file_count: z.number(),
  temporal_coverage_pct: z.number(),
  mean_spatial_coverage_pct: z.number(),
  effective_ocean_area_km2: z.number(),
  admitted_ocean_cells: z.number(),
  is_complete_archive: z.boolean(),
});

export const WorkspaceExperimentCountsSchema = z.object({
  total: z.number(),
  completed: z.number(),
  failed: z.number(),
  partial_failure: z.number(),
  running: z.number(),
  cancelled: z.number(),
  controlled_investigations_total: z.number().default(0),
  latest_replay_status: z.string().nullable().optional(),
  latest_replay_id: z.string().nullable().optional(),
  latest_replay_at_utc: z.string().nullable().optional(),
});

export const WorkspaceLatestScientificSchema = z.object({
  experiment_id: z.string(),
  experiment_name: z.string(),
  created_at_utc: z.string(),
  execution_mode: z.string().nullable().optional(),
  overall_stability: z.string().nullable().optional(),
  rsi_final: z.number().nullable().optional(),
  rsi_dimension_equal: z.number().nullable().optional(),
  rsi_category: z.string().nullable().optional(),
  rsi_qualitative_provisional: z.boolean().optional(),
  rsi_formula_spec: z.string().optional(),
  baseline_trend: z.number().nullable().optional(),
  baseline_hac_se: z.number().nullable().optional(),
  baseline_p_value: z.number().nullable().optional(),
  dominant_dimension: z.string().nullable().optional(),
  temporal_weight: z.number().nullable().optional(),
  spatial_weight: z.number().nullable().optional(),
  sampling_weight: z.number().nullable().optional(),
  temporal_impact: z.number().nullable().optional(),
  spatial_impact: z.number().nullable().optional(),
  sampling_impact: z.number().nullable().optional(),
  stable_count: z.number().optional(),
  inconclusive_count: z.number(),
  unstable_count: z.number(),
  reversal_count: z.number(),
  unsupported_count: z.number().nullable().optional(),
  missing_or_ineligible_count: z.number().nullable().optional(),
  seasonal_diagnostic_statuses: z.record(z.string(), z.string()).default({}),
  unsupported_dimensions: z.array(z.string()).default([]),
});

export const WorkspaceSummarySchema = z.object({
  dataset: WorkspaceDatasetSummarySchema,
  experiments: WorkspaceExperimentCountsSchema,
  latest_scientific: WorkspaceLatestScientificSchema.nullable().optional(),
  unsupported_dimensions: z.array(z.string()).default([]),
});
export type WorkspaceSummary = z.infer<typeof WorkspaceSummarySchema>;

export const ReportPreviewSchema = z.object({
  experiment_id: z.string(),
  experiment_name: z.string(),
  execution_mode: z.string().nullable().optional(),
  generated_at_utc: z.string(),
  markdown: z.string(),
  json_report: z.record(z.string(), z.any()),
});
export type ReportPreview = z.infer<typeof ReportPreviewSchema>;

export const LifecycleEventSchema = z.object({
  event_id: z.string(),
  timestamp_utc: z.string(),
  previous_state: z.string().nullable().optional(),
  new_state: z.string(),
  event_type: z.string(),
  diagnostic_info: z.record(z.string(), z.any()),
});
export type LifecycleEvent = z.infer<typeof LifecycleEventSchema>;

export const ExperimentStatusSchema = z.object({
  experiment_id: z.string(),
  status: z.string(),
  is_terminal: z.boolean(),
  events_count: z.number(),
  completed_representations: z.number(),
  total_representations: z.number(),
  completed_comparisons: z.number(),
  total_comparisons: z.number(),
  current_stage: z.string().nullable().optional(),
  stage_label: z.string().nullable().optional(),
  created_at_utc: z.string().nullable().optional(),
  started_at_utc: z.string().nullable().optional(),
  last_updated_utc: z.string().nullable().optional(),
  completed_at_utc: z.string().nullable().optional(),
  elapsed_seconds: z.number().nullable().optional(),
  bootstrap_replications: z.number().nullable().optional(),
  cancellation_reason: z.string().nullable().optional(),
  latest_event: LifecycleEventSchema.nullable().optional(),
  error_message: z.string().nullable().optional(),
});
export type ExperimentStatus = z.infer<typeof ExperimentStatusSchema>;

export const SeasonalDiagnosticSchema = z
  .object({
    status: z.string(),
    is_misspecified: z.boolean().optional(),
    p_value: z.number().nullable().optional(),
    hac_p_value: z.number().nullable().optional(),
    mc_p_value_se: z.number().nullable().optional(),
    mc_p_value_ci_95: z.array(z.number()).nullable().optional(),
    bootstrap_replications: z.number().nullable().optional(),
    random_seed: z.number().nullable().optional(),
    f_stat: z.number().nullable().optional(),
    estimated_ar_order: z.number().nullable().optional(),
    ar_coefficients: z.array(z.number()).optional(),
    ar1_phi: z.number().nullable().optional(),
    spectral_radius: z.number().nullable().optional(),
    n_effective: z.number().nullable().optional(),
    n_semiannual_cycles: z.number().nullable().optional(),
    noise_floor_adjusted_amplitude: z.number().nullable().optional(),
    exploratory_amplitude_threshold: z.number().nullable().optional(),
    exploratory_amplitude_threshold_status: z.string().nullable().optional(),
    method_name: z.string().nullable().optional(),
    method_version: z.string().nullable().optional(),
    method_status: z.string().nullable().optional(),
    selected_model: z.string().nullable().optional(),
    warning: z.string().nullable().optional(),
    inconclusive_reason: z.string().nullable().optional(),
    failure_reasons: z.array(z.string()).default([]),
  })
  .passthrough();
export type SeasonalDiagnostic = z.infer<typeof SeasonalDiagnosticSchema>;

export const RepresentationDetailSchema = z.object({
  rep_id: z.string(),
  name: z.string(),
  status: z.string(),
  temporal_resolution: z.string(),
  spatial_resolution: z.number(),
  regional_trend: z.number().nullable().optional(),
  hac_se: z.number().nullable().optional(),
  p_value: z.number().nullable().optional(),
  t_stat: z.number().nullable().optional(),
  seasonal_amplitude: z.number().nullable().optional(),
  seasonal_phase_rad: z.number().nullable().optional(),
  ci_90_lower: z.number().nullable().optional(),
  ci_90_upper: z.number().nullable().optional(),
  ci_95_lower: z.number().nullable().optional(),
  ci_95_upper: z.number().nullable().optional(),
  bootstrap_trend_mean: z.number().nullable().optional(),
  bootstrap_trend_se: z.number().nullable().optional(),
  n_observations: z.number().nullable().optional(),
  rmse: z.number().nullable().optional(),
  r_squared: z.number().nullable().optional(),
  effective_ocean_area_km2: z.number().nullable().optional(),
  mean_coverage_percentage: z.number().nullable().optional(),
  valid_pixel_count: z.number().nullable().optional(),
  eligible_ocean_cells: z.number().nullable().optional(),
  spatial_coverage: z.number().nullable().optional(),
  daily_spatial_coverage: z.number().nullable().optional(),
  pixel_union_spatial_coverage: z.number().nullable().optional(),
  temporal_completeness: z.number().nullable().optional(),
  coverage_diagnostics: z.record(z.string(), z.any()).optional(),
  seasonal_diagnostic: SeasonalDiagnosticSchema.nullable().optional(),
  warnings: z.array(z.string()).default([]),
  spatial_parameter_summary: z.record(z.string(), z.any()).optional(),
  dimension_role: z.string().nullable().optional(),
  sampling_density: z.number().nullable().optional(),
  sampling_strategy: z.string().nullable().optional(),
  sampling_seed: z.number().nullable().optional(),
  provenance_hash: z.string().nullable().optional(),
  error_message: z.string().nullable().optional(),
});
export type RepresentationDetail = z.infer<typeof RepresentationDetailSchema>;

export const TOSTDetailSchema = z.object({
  delta_trend: z.number(),
  prot_threshold: z.number().default(0.010),
  se: z.number(),
  se_method: z.string(),
  df: z.number().nullable().optional(),
  alpha: z.number().default(0.05),
  t1: z.number(),
  p1: z.number(),
  t2: z.number(),
  p2: z.number(),
  tost_p_value: z.number(),
  is_equivalent: z.boolean(),
  ci_90_lower: z.number(),
  ci_90_upper: z.number(),
  ci_95_lower: z.number(),
  ci_95_upper: z.number(),
  inference_limitations: z.string().nullable().optional(),
});
export type TOSTDetail = z.infer<typeof TOSTDetailSchema>;

export const RSIResultSchema = z.object({
  rsi_final: z.number(),
  rsi_raw: z.number(),
  rsi_temporal: z.number().nullable().optional(),
  rsi_spatial: z.number().nullable().optional(),
  rsi_sampling: z.number().nullable().optional(),
  rsi_dimension_equal: z.number().nullable().optional(),
  dimension_weights_in_rsi: z.record(z.string(), z.number()).optional(),
  coverage_ratio: z.number(),
  valid_representations_count: z.number(),
  has_directional_reversal: z.boolean(),
  reversal_penalty_applied: z.boolean(),
  scores_by_rep: z.record(z.string(), z.number()).default({}),
  qualitative_category: z.string(),
  interpretation: z.string(),
});
export type RSIResult = z.infer<typeof RSIResultSchema>;

export const MultidimensionalAttributionSchema = z.object({
  temporal_impact: z.number().nullable().optional(),
  spatial_impact: z.number().nullable().optional(),
  sampling_impact: z.number().nullable().optional(),
  weight_temporal: z.number().nullable().optional(),
  weight_spatial: z.number().nullable().optional(),
  weight_sampling: z.number().nullable().optional(),
  dominant_dimension: z.string(),
  max_discrepancy_rep: z.string().nullable().optional(),
  max_discrepancy_delta: z.number().nullable().optional(),
  temporal_reps_evaluated: z.array(z.string()).default([]),
  spatial_reps_evaluated: z.array(z.string()).default([]),
  sampling_reps_evaluated: z.array(z.string()).default([]),
  single_attributions: z.record(z.string(), z.any()).default({}),
  attribution_statement: z.string(),
  limitations: z.string(),
  /** Mean |Δtrend| per canonical dimension — all 7, not just the 3 RSI sub-indices. */
  dimension_impacts: z.record(z.string(), z.number()).default({}),
  dimension_reps_evaluated: z.record(z.string(), z.array(z.string())).default({}),
  unresolved_rep_ids: z.array(z.string()).default([]),
  /** Case C interaction effects: multi-dimension alternatives that are UNSTABLE when individuals are STABLE. */
  interaction_effects: z.array(z.record(z.string(), z.unknown())).default([]),
});
export type MultidimensionalAttribution = z.infer<typeof MultidimensionalAttributionSchema>;

export const ComparisonDetailSchema = z.object({
  comparison_id: z.string(),
  baseline_id: z.string(),
  alternative_id: z.string(),
  changed_dimension: z.string(),
  fixed_dimensions: z.record(z.string(), z.any()).optional(),
  status: z.string(),
  delta_trend: z.number().nullable().optional(),
  paired_se: z.number().nullable().optional(),
  effective_se: z.number().nullable().optional(),
  se_method: z.string().nullable().optional(),
  uncertainty_method_selected: z.string().nullable().optional(),
  independent_se_diff: z.number().nullable().optional(),
  se_baseline: z.number().nullable().optional(),
  se_alternative: z.number().nullable().optional(),
  se_upper_bound: z.number().nullable().optional(),
  tost_p_value: z.number().nullable().optional(),
  stability_status: z.string().nullable().optional(),
  conclusion_category: z.string().nullable().optional(),
  is_directional_reversal: z.boolean(),
  paired_ci_90: z.tuple([z.number(), z.number()]).nullable().optional(),
  paired_ci_95: z.tuple([z.number(), z.number()]).nullable().optional(),
  spatial_mae: z.number().nullable().optional(),
  spatial_rmsd: z.number().nullable().optional(),
  pattern_correlation: z.number().nullable().optional(),
  attribution: z.record(z.string(), z.any()).nullable().optional(),
  method_b_evaluation: z.record(z.string(), z.any()).nullable().optional(),
  justification: z.string().nullable().optional(),
  tost_result: TOSTDetailSchema.nullable().optional(),
  paired_support_summary: z.record(z.string(), z.any()).optional(),
  error_message: z.string().nullable().optional(),
});
export type ComparisonDetail = z.infer<typeof ComparisonDetailSchema>;

export const ExperimentResultsSchema = z.object({
  experiment_id: z.string(),
  summary: ExperimentSummarySchema,
  representations: z.record(z.string(), RepresentationDetailSchema),
  comparisons: z.record(z.string(), ComparisonDetailSchema),
  manifest_hash: z.string(),
  rsi: RSIResultSchema.nullable().optional(),
  multidimensional_attribution: MultidimensionalAttributionSchema.nullable().optional(),
});
export type ExperimentResults = z.infer<typeof ExperimentResultsSchema>;

export const ProvenanceSchema = z.object({
  experiment_id: z.string(),
  canonical_sha256: z.string(),
  source_provenance: z.record(z.string(), z.any()),
  transformation_provenance: z.record(z.string(), z.any()),
  analysis_provenance: z.record(z.string(), z.any()),
  software_provenance: z.record(z.string(), z.any()),
});
export type Provenance = z.infer<typeof ProvenanceSchema>;

export const ArtifactMetadataSchema = z.object({
  artifact_id: z.string(),
  experiment_id: z.string(),
  associated_id: z.string(),
  artifact_type: z.string(),
  filename: z.string(),
  content_type: z.string(),
  file_size_bytes: z.number(),
  sha256_checksum: z.string(),
  created_at_utc: z.string(),
  download_url: z.string(),
});
export type ArtifactMetadata = z.infer<typeof ArtifactMetadataSchema>;

export const ReplayVerificationSchema = z.object({
  experiment_id: z.string(),
  replay_id: z.string(),
  replay_status: z.enum(['VERIFIED', 'NUMERICAL_MISMATCH', 'FAILED']),
  manifest_hash_verified: z.boolean(),
  expected_manifest_hash: z.string(),
  computed_manifest_hash: z.string().nullable().optional(),
  numerical_parity_verified: z.boolean(),
  classification_parity_verified: z.boolean(),
  tolerance: z.number().default(1e-12),
  max_numerical_diff: z.number().nullable().optional(),
  representation_diffs: z.record(z.string(), z.any()).default({}),
  comparison_diffs: z.record(z.string(), z.any()).default({}),
  rsi_diffs: z.record(z.string(), z.any()).default({}),
  mismatches: z.array(z.string()).default([]),
  error_message: z.string().nullable().optional(),
  worker_pid: z.number().nullable().optional(),
  duration_seconds: z.number().nullable().optional(),
  replay_provenance_sha256: z.string().nullable().optional(),
  executed_at_utc: z.string(),
});
export type ReplayVerification = z.infer<typeof ReplayVerificationSchema>;

export const ReplayJobStatusSchema = z.object({
  replay_id: z.string(),
  experiment_id: z.string(),
  status: z.enum(['QUEUED', 'RUNNING', 'CANCELLING', 'VERIFIED', 'NUMERICAL_MISMATCH', 'FAILED', 'CANCELLED']),
  stage: z.string(),
  stage_label: z.string(),
  is_terminal: z.boolean(),
  worker_pid: z.number().nullable().optional(),
  started_at_utc: z.string().nullable().optional(),
  updated_at_utc: z.string().nullable().optional(),
  completed_at_utc: z.string().nullable().optional(),
  elapsed_seconds: z.number().nullable().optional(),
  cleanup_pending: z.boolean().default(false),
  recovery_pending: z.boolean().optional(),
  recovery_state: z.string().nullable().optional(),
  error_message: z.string().nullable().optional(),
  result: ReplayVerificationSchema.nullable().optional(),
});
export type ReplayJobStatus = z.infer<typeof ReplayJobStatusSchema>;

export interface ExperimentCreatePayload {
  name: string;
  description?: string;
  research_question?: string;
  start_date: string;
  end_date: string;
  lat_min: number;
  lat_max: number;
  lon_min: number;
  lon_max: number;
  analysis_spec?: {
    harmonic_period_days?: number;
    min_observations?: number;
    bootstrap_replications?: number;
    prot_threshold?: number;
    operational_phase_cutoff?: number;
    evaluate_seasonal_diagnostic?: boolean;
    seasonal_diagnostic_alpha?: number;
    seasonal_diagnostic_bootstraps?: number;
    seasonal_diagnostic_seed?: number;
    /** Harmonic regression model: 'model_a' (annual, default) or 'model_b' (annual+semiannual, SDR-012). */
    model_specification?: 'model_a' | 'model_b';
  };
  global_seed?: number;
  use_fast_synthetic?: boolean;
  temporal_resolutions?: Array<'weekly' | 'monthly'>;
  spatial_resolutions?: number[];
  spatial_subdomains?: Array<{
    lat_min: number;
    lat_max: number;
    lon_min: number;
    lon_max: number;
  }>;
  sampling_densities?: number[];
  sampling_strategy?: 'stratified_observation' | 'spatial_pixel' | 'temporal_random';
  /** Seasonal window selections. Each entry is an array of month numbers (1=Jan). E.g. [[6,7,8,9]] for JJAS. */
  seasonal_selections?: number[][];
  sampling_seed?: number;
}

export const SourceCatalogEntrySchema = z.object({
  source_system: z.string(),
  display_name: z.string(),
  provider: z.string(),
  observation_geometry: z.string(),
  availability_status: z.string(),
  primary_endpoint: z.string(),
  backup_endpoints: z.array(z.string()).default([]),
  variables: z.array(z.string()).default([]),
  depth_capability: z.string(),
  spatial_coverage_note: z.string(),
  temporal_coverage_note: z.string(),
  known_limitations: z.array(z.string()).default([]),
});
export type SourceCatalogEntry = z.infer<typeof SourceCatalogEntrySchema>;

export const VerticalLevelSummarySchema = z.object({
  bin_id: z.string(),
  label: z.string(),
  min_depth_m: z.number(),
  max_depth_m: z.number(),
  measurement_count: z.number(),
  valid_measurement_count: z.number(),
  unique_profiles_or_stations: z.number(),
  mean_value: z.number().nullable().optional(),
  min_value: z.number().nullable().optional(),
  max_value: z.number().nullable().optional(),
  std_value: z.number().nullable().optional(),
  units: z.string().nullable().optional(),
  has_missing_gap: z.boolean(),
});

export const SourceDatasetRecordSchema = z.object({
  source_dataset_id: z.string(),
  source_system: z.string(),
  dataset_label: z.string(),
  observation_geometry: z.string(),
  depth_range: z.object({
    min_depth_m: z.number().nullable().optional(),
    max_depth_m: z.number().nullable().optional(),
    depth_scope: z.string(),
    depth_derivation_method: z.string().nullable().optional(),
  }),
  qc_accounting: z.object({
    total_raw_measurements: z.number(),
    accepted_measurements: z.number(),
    rejected_qc_measurements: z.number(),
    valid_fraction: z.number(),
    adjusted_measurement_count: z.number(),
    raw_fallback_measurement_count: z.number(),
  }),
  profile_count: z.number(),
  platform_or_station_count: z.number(),
  vertical_bins: z.array(VerticalLevelSummarySchema).default([]),
  warnings: z.array(z.string()).default([]),
});
export type SourceDatasetRecord = z.infer<typeof SourceDatasetRecordSchema>;

export const SourceObservationPointSchema = z.object({
  observation_id: z.string(),
  platform_or_station_id: z.string(),
  cycle_number: z.number().nullable().optional(),
  timestamp_utc: z.string(),
  latitude: z.number(),
  longitude: z.number(),
  pressure_dbar: z.number().nullable().optional(),
  depth_m: z.number().nullable().optional(),
  value: z.number(),
  units: z.string(),
  qc_flag: z.string().nullable().optional(),
});

export const CompatibilityEvaluationResponseSchema = z.object({
  evaluation_id: z.string(),
  report: z.object({
    baseline_dataset_id: z.string(),
    comparison_dataset_id: z.string(),
    overall_status: z.string(),
    statistical_inference_supported: z.boolean(),
    inference_policy_status: z.string(),
    unsupported_reason: z.string().nullable().optional(),
    dimensions: z.array(
      z.object({
        dimension: z.string(),
        status: z.string(),
        summary: z.string(),
      })
    ),
    limitations: z.array(z.string()).default([]),
  }),
  colocated_diagnostic: z
    .object({
      colocated_pairs: z.number(),
      status: z.string(),
      mean_diff_insitu_minus_noaa_degC: z.number().optional(),
      rmse_degC: z.number().optional(),
      near_surface_cutoff_m: z.number().optional(),
      note: z.string().optional(),
    })
    .nullable()
    .optional(),
});

export const RegisteredEvidenceConfigSchema = z.object({
  config_id: z.string(),
  version: z.number(),
  name: z.string(),
  role: z.string(),
  parent_baseline_id: z.string().nullable().optional(),
  config_hash: z.string(),
  latest_validation_outcome: z.string(),
  is_executable: z.boolean(),
  /**
   * Full EvidenceConfigSpec. The backend list/detail endpoints already return it;
   * keeping it optional preserves compatibility with older test doubles while
   * allowing the Workbench to show original -> changed representation values.
   */
  config: z.record(z.string(), z.unknown()).nullable().optional(),
});

export type RegisteredEvidenceConfig = z.infer<typeof RegisteredEvidenceConfigSchema>;

export const RepresentationCapabilityEntrySchema = z
  .object({
    status: z.string().optional(),
    execution_capability: z.string().optional(),
    baseline: z.union([z.string(), z.number()]).nullable().optional(),
    alternatives: z.array(z.union([z.string(), z.number()])).optional(),
    presets: z.array(z.number()).optional(),
    strategies: z.array(z.string()).optional(),
    notes: z.string().optional(),
    limitations: z.string().optional(),
    path_scope: z.string().optional(),
  })
  .passthrough();

export const RepresentationCapabilitiesSchema = z.object({
  baseline: z.record(z.string(), z.unknown()).default({}),
  canonical_dimensions: z.record(z.string(), z.string()).default({}),
  dimensions: z.record(z.string(), RepresentationCapabilityEntrySchema).default({}),
  multisource_capabilities: z.record(z.string(), z.string()).default({}),
});

export type RepresentationCapabilities = z.infer<typeof RepresentationCapabilitiesSchema>;

export const ReproducibilityLineageSchema = z.object({
  baseline_config_id: z.string(),
  baseline_config_version: z.number(),
  baseline_config_hash: z.string(),
  alternative_config_id: z.string(),
  alternative_config_version: z.number(),
  alternative_config_hash: z.string(),
  dataset_id: z.string(),
  dataset_version: z.string(),
  dataset_sha256: z.string(),
  is_synthetic: z.boolean(),
  transformation_id: z.string().nullable().optional(),
  transformation_version: z.string().nullable().optional(),
  transformation_hash: z.string().nullable().optional(),
  input_data_sha256: z.string().nullable().optional(),
  output_data_sha256: z.string().nullable().optional(),
  analysis_version: z.string(),
  model_specification: z.string(),
  uncertainty_method: z.string(),
  statistical_parameters: z.record(z.string(), z.unknown()).default({}),
  global_seed: z.number(),
  derived_rep_seed: z.number(),
  derived_paired_seed: z.number().nullable().optional(),
  sampling_seed: z.number().nullable().optional(),
  lineage_sha256: z.string(),
});

export type ReproducibilityLineage = z.infer<typeof ReproducibilityLineageSchema>;

export const ControlledInvestigationRunSchema = z.object({
  run_id: z.string(),
  investigation_id: z.string(),
  rep_id: z.string(),
  role: z.enum(['baseline', 'alternative']),
  config_id: z.string(),
  config_version: z.number(),
  config_hash: z.string(),
  parent_config_id: z.string().nullable().optional(),
  changed_dimensions: z.array(z.string()).default([]),
  transformation_id: z.string().nullable().optional(),
  transformation_hash: z.string().nullable().optional(),
  outcome_status: z.string(),
  stability_status: z.string().nullable().optional(),
  finding_direction: z.string().nullable().optional(),
  effect_estimate: z.number().nullable().optional(),
  delta_trend: z.number().nullable().optional(),
  uncertainty_se: z.number().nullable().optional(),
  paired_se: z.number().nullable().optional(),
  effective_se: z.number().nullable().optional(),
  independent_se_diff: z.number().nullable().optional(),
  se_method: z.string().nullable().optional(),
  paired_ci_90: z.array(z.number()).nullable().optional(),
  paired_ci_95: z.array(z.number()).nullable().optional(),
  tost_p_value: z.number().nullable().optional(),
  sample_size: z.number().nullable().optional(),
  attempt_count: z.number(),
  duration_ms: z.number(),
  worker_id: z.string(),
  validation_outcome: z.string().nullable().optional(),
  warnings: z.array(z.string()).default([]),
  error_message: z.string().nullable().optional(),
  lineage: ReproducibilityLineageSchema.nullable().optional(),
  started_at_utc: z.string(),
  completed_at_utc: z.string().nullable().optional(),
});

export type ControlledInvestigationRun = z.infer<typeof ControlledInvestigationRunSchema>;

export const ControlledInvestigationSchema = z.object({
  investigation_id: z.string(),
  name: z.string(),
  research_question: z.string(),
  tenant_id: z.string(),
  status: z.string(),
  execution_mode: z.enum(['sequential', 'parallel']),
  baseline_config_id: z.string().nullable().optional(),
  alternative_config_ids: z.array(z.string()).default([]),
  schedule_policy: z.object({
    execution_mode: z.enum(['sequential', 'parallel']),
    max_workers: z.number(),
    max_retries: z.number(),
    max_runs: z.number(),
    max_cell_timesteps: z.number(),
    continue_on_error: z.boolean(),
  }),
  progress: z.object({
    total_runs: z.number(),
    completed_runs: z.number(),
    succeeded_runs: z.number(),
    inconclusive_runs: z.number(),
    failed_runs: z.number(),
    unsupported_runs: z.number(),
    insufficient_obs_runs: z.number(),
    invalid_config_runs: z.number(),
    cancelled_runs: z.number(),
    pending_runs: z.number(),
    total_duration_ms: z.number(),
  }),
  analysis_lock: z.object({
    analysis_method: z.string(),
    model_specification: z.string(),
    uncertainty_method: z.string(),
    comparison_method: z.string(),
    analysis_version: z.string(),
    lock_sha256: z.string(),
  }),
  baseline_finding: z.record(z.string(), z.unknown()).nullable().optional(),
  runs: z.array(ControlledInvestigationRunSchema).default([]),
  overall_stability: z.string().nullable().optional(),
  rsi_score: z.number().nullable().optional(),
  execution_metadata_comparison: z.array(z.record(z.string(), z.unknown())).default([]),
  lineage_sha256: z.string().nullable().optional(),
  latest_replay_verification: z.lazy(() => InvestigationReplayVerificationSchema).nullable().optional(),
  replay_history: z.array(z.lazy(() => InvestigationReplayVerificationSchema)).optional(),
  error_message: z.string().nullable().optional(),
  is_synthetic: z.boolean(),
  global_seed: z.number(),
  start_date: z.string().nullable().optional(),
  end_date: z.string().nullable().optional(),
  created_at_utc: z.string(),
  started_at_utc: z.string().nullable().optional(),
  completed_at_utc: z.string().nullable().optional(),
  duration_seconds: z.number().nullable().optional(),
});

export type ControlledInvestigation = z.infer<typeof ControlledInvestigationSchema>;

export const InvestigationReplayVerificationSchema = z.object({
  replay_id: z.string().nullable().optional(),
  idempotency_key: z.string().nullable().optional(),
  investigation_id: z.string(),
  replay_verified: z.boolean(),
  replay_tier: z.enum(['EXACT_REPLAY', 'COMPATIBLE_REPLAY', 'FAILED_MISMATCH', 'UNAVAILABLE']).default('EXACT_REPLAY'),
  baseline_parity_verified: z.boolean(),
  run_parity_verified: z.boolean(),
  classification_parity_verified: z.boolean(),
  lineage_hash_verified: z.boolean(),
  max_abs_diff: z.number(),
  unavailability_reason: z.string().nullable().optional(),
  details: z.record(z.string(), z.unknown()).default({}),
  verified_at_utc: z.string(),
});

export type InvestigationReplayVerification = z.infer<typeof InvestigationReplayVerificationSchema>;

export const GenerationProtocolSummarySchema = z.object({
  baseline_config_id: z.string(),
  baseline_config_hash: z.string().optional(),
  generated_count: z.number(),
  accepted_count: z.number(),
  rejected_count: z.number(),
  truncated_by_budget: z.boolean().default(false),
  max_generated_budget: z.number().optional(),
  total_estimated_workload: z.record(z.string(), z.unknown()).default({}),
  accepted: z.array(z.record(z.string(), z.unknown())).default([]),
  rejected: z.array(z.record(z.string(), z.unknown())).default([]),
  relationships: z.record(z.string(), z.string()).default({}),
});

export type GenerationProtocolSummary = z.infer<typeof GenerationProtocolSummarySchema>;

export const DimensionProfileEntrySchema = z.object({
  dimension: z.string(),
  display_label: z.string(),
  rating: z.enum(['HIGH', 'MEDIUM', 'LOW', 'INCONCLUSIVE', 'UNSUPPORTED', 'UNAVAILABLE', 'NOT_ASSESSED']),
  tested_count: z.number(),
  valid_count: z.number(),
  stable_count: z.number(),
  unstable_count: z.number(),
  reversal_count: z.number(),
  inconclusive_count: z.number(),
  unsupported_count: z.number().default(0),
  failed_or_ineligible_count: z.number(),
  mean_abs_delta_effect: z.number().nullable().optional(),
  spatial_support_qualifications: z.array(z.string()).default([]),
  notes: z.string().default(''),
});

export const MultidimensionalStabilityProfileSchema = z.object({
  investigation_id: z.string().nullable().optional(),
  research_question: z.string().default(''),
  overall_finding_status: z.string(),
  overall_status_explanation: z.string().default(''),
  dimension_ratings: z.record(z.string(), z.string()).default({}),
  dimension_profiles: z.record(z.string(), DimensionProfileEntrySchema).default({}),
  interaction_detected: z.boolean(),
  tested_configurations_count: z.number(),
  valid_comparisons_count: z.number(),
  failed_or_ineligible_count: z.number(),
  inconclusive_count: z.number(),
  unsupported_count: z.number().default(0),
  reversals_count: z.number(),
  supporting_comparisons: z.array(z.record(z.string(), z.unknown())).default([]),
  effect_differences: z.array(z.record(z.string(), z.unknown())).default([]),
  attribution: z.object({
    attribution_mode: z.string(),
    primary_associated_dimensions: z.array(z.string()).default([]),
    dimension_evidence: z.record(z.string(), z.record(z.string(), z.unknown())).default({}),
    interaction_attributions: z.array(z.record(z.string(), z.unknown())).default([]),
    unattributed_rep_ids: z.array(z.string()).default([]),
    overall_statement: z.string(),
    causal_caveat: z.string(),
  }),
  rsi_result: z.record(z.string(), z.unknown()).nullable().optional(),
  warnings: z.array(z.string()).default([]),
  scope_limitations: z.array(z.string()).default([]),
  rendered_summary: z.string(),
});

export type MultidimensionalStabilityProfile = z.infer<typeof MultidimensionalStabilityProfileSchema>;

export const PlatformEvaluationSummarySchema = z.object({
  synthetic_benchmark: z.record(z.string(), z.unknown()),
  real_data_summary: z.record(z.string(), z.unknown()),
  workflow_comparison: z.array(z.record(z.string(), z.string())).default([]),
  evidence_separation_note: z.string(),
});

export type PlatformEvaluationSummary = z.infer<typeof PlatformEvaluationSummarySchema>;

export interface DatasetQueryParams {
  start_date?: string;
  end_date?: string;
  lat_min?: number;
  lat_max?: number;
  lon_min?: number;
  lon_max?: number;
}

function parseFilenameFromDisposition(headerVal: string | undefined, fallback: string): string {
  if (!headerVal) return fallback;
  const match = /filename\*?=(?:UTF-8''|")?([^";\n]+)"?/i.exec(headerVal);
  if (match && match[1]) {
    const clean = match[1].trim().replace(/[/\\]/g, '_');
    if (clean) return clean;
  }
  return fallback;
}

export async function downloadAuthenticatedBlob(url: string, fallbackFilename: string): Promise<string> {
  const res = await apiClient.get(url, {
    responseType: 'blob',
    timeout: 60000,
  });
  const contentType = String(res.headers?.['content-type'] || 'application/octet-stream');
  const disposition = res.headers?.['content-disposition'] as string | undefined;
  const filename = parseFilenameFromDisposition(disposition, fallbackFilename);

  const blob =
    res.data instanceof Blob
      ? res.data
      : new Blob([typeof res.data === 'string' ? res.data : JSON.stringify(res.data, null, 2)], { type: contentType });

  const objectUrl = URL.createObjectURL(blob);
  try {
    const anchor = document.createElement('a');
    anchor.href = objectUrl;
    anchor.download = filename;
    anchor.style.display = 'none';
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
  return filename;
}

// API Client Functions

/**
 * Build an experiment-scoped API path with the identifier percent-encoded.
 *
 * Experiment IDs normally originate from the server (`exp_...`), but the SPA
 * also accepts an `exp` deep-link parameter that is fully user-controlled.
 * Without encoding, a value containing `../` or `?` is normalized by the
 * browser into a different route, so the client would silently query (or POST
 * to) the wrong endpoint. Every other identifier in this module is already
 * encoded; experiments must match.
 */
export function experimentPath(id: string, suffix: string = ''): string {
  let encoded = encodeURIComponent(id);
  // `encodeURIComponent` leaves `.` unescaped, so a bare `.` or `..` segment
  // would still be collapsed by URL normalization before the request leaves
  // the browser. Escape the dots for exactly those two cases.
  if (encoded === '.' || encoded === '..') {
    encoded = encoded.replace(/\./g, '%2E');
  }
  return `/experiments/${encoded}${suffix}`;
}

export const CancelExperimentResponseSchema = z.object({
  status: z.string(),
  message: z.string(),
});
export type CancelExperimentResponse = z.infer<typeof CancelExperimentResponseSchema>;

export const ControlledInvestigationReportSchema = z.object({
  investigation_id: z.string(),
  evidence_origin: z.string(),
  is_synthetic: z.boolean(),
  report: z.record(z.string(), z.unknown()),
  markdown: z.string(),
});
export type ControlledInvestigationReport = z.infer<typeof ControlledInvestigationReportSchema>;

export const api = {
  getHealth: async (): Promise<Health> => {
    const res = await apiClient.get('/health');
    return HealthSchema.parse(res.data);
  },

  getDatasetInfo: async (domain?: Pick<DatasetQueryParams, 'lat_min' | 'lat_max' | 'lon_min' | 'lon_max'>): Promise<DatasetInfo> => {
    const res = await apiClient.get('/dataset/info', { params: domain });
    return DatasetInfoSchema.parse(res.data);
  },

  getDatasetCoverage: async (params?: DatasetQueryParams): Promise<DatasetCoverage> => {
    const res = await apiClient.get('/dataset/coverage', { params });
    return DatasetCoverageSchema.parse(res.data);
  },

  getSpatialGridSample: async (
    domain?: Pick<DatasetQueryParams, 'lat_min' | 'lat_max' | 'lon_min' | 'lon_max'>
  ): Promise<SpatialGridSample> => {
    const res = await apiClient.get('/dataset/grid-sample', { params: domain });
    return SpatialGridSampleSchema.parse(res.data);
  },

  getRepresentations: async (): Promise<RepresentationsList> => {
    const res = await apiClient.get('/representations');
    return RepresentationsListSchema.parse(res.data);
  },

  getRepresentation: async (id: string): Promise<RepresentationInfo> => {
    const res = await apiClient.get(`/representations/${id}`);
    return RepresentationInfoSchema.parse(res.data);
  },

  listExperiments: async (limit: number = 50): Promise<ExperimentSummary[]> => {
    const res = await apiClient.get('/experiments', { params: { limit } });
    return z.array(ExperimentSummarySchema).parse(res.data);
  },

  getWorkspaceSummary: async (): Promise<WorkspaceSummary> => {
    const res = await apiClient.get('/experiments/workspace-summary');
    return WorkspaceSummarySchema.parse(res.data);
  },

  getExperimentHistory: async (params?: {
    limit?: number;
    offset?: number;
    search?: string;
    status?: 'CREATED' | 'QUEUED' | 'VALIDATING' | 'RUNNING' | 'CANCELLING' | 'COMPLETED' | 'PARTIAL_FAILURE' | 'FAILED' | 'CANCELLED';
    stability?: string;
    dataset_mode?: 'empirical' | 'synthetic' | 'ALL';
    date_from?: string;
    date_to?: string;
    sort_by?: 'created_at_utc' | 'name' | 'status' | 'duration_seconds';
    sort_dir?: 'asc' | 'desc';
  }): Promise<PaginatedExperimentHistory> => {
    const res = await apiClient.get('/experiments/history', { params });
    return PaginatedExperimentHistorySchema.parse(res.data);
  },

  getExperimentReportPreview: async (id: string): Promise<ReportPreview> => {
    const res = await apiClient.get(experimentPath(id, '/report'));
    return ReportPreviewSchema.parse(res.data);
  },

  getExperiment: async (id: string): Promise<ExperimentSummary> => {
    const res = await apiClient.get(experimentPath(id));
    return ExperimentSummarySchema.parse(res.data);
  },

  createExperiment: async (
    payload: ExperimentCreatePayload
  ): Promise<{ experiment_id: string; manifest_hash: string; status: string }> => {
    const res = await apiClient.post('/experiments', payload);
    return z
      .object({
        experiment_id: z.string(),
        manifest_hash: z.string(),
        status: z.string(),
      })
      .parse(res.data);
  },

  cancelExperiment: async (id: string): Promise<CancelExperimentResponse> => {
    const res = await apiClient.post(experimentPath(id, '/cancel'));
    return CancelExperimentResponseSchema.parse(res.data);
  },

  getExperimentStatus: async (id: string): Promise<ExperimentStatus> => {
    const res = await apiClient.get(experimentPath(id, '/status'));
    return ExperimentStatusSchema.parse(res.data);
  },

  getExperimentEvents: async (id: string): Promise<LifecycleEvent[]> => {
    const res = await apiClient.get(experimentPath(id, '/events'));
    return z.array(LifecycleEventSchema).parse(res.data);
  },

  getExperimentResults: async (id: string): Promise<ExperimentResults> => {
    const res = await apiClient.get(experimentPath(id, '/results'));
    return ExperimentResultsSchema.parse(res.data);
  },

  getProvenance: async (id: string): Promise<Provenance> => {
    const res = await apiClient.get(experimentPath(id, '/provenance'));
    return ProvenanceSchema.parse(res.data);
  },

  listArtifacts: async (id: string): Promise<ArtifactMetadata[]> => {
    const res = await apiClient.get(experimentPath(id, '/artifacts'));
    return z.array(ArtifactMetadataSchema).parse(res.data);
  },

  downloadArtifact: async (experimentId: string, artifactId: string, fallbackFilename: string): Promise<string> => {
    return downloadAuthenticatedBlob(
      experimentPath(experimentId, `/artifacts/${encodeURIComponent(artifactId)}/download`),
      fallbackFilename
    );
  },

  downloadExport: async (id: string, format: 'json' | 'csv' | 'markdown' = 'json'): Promise<string> => {
    const ext = format === 'markdown' ? 'md' : format;
    const safeId = id.replace(/[^a-zA-Z0-9_-]/g, '').slice(0, 64) || 'export';
    return downloadAuthenticatedBlob(experimentPath(id, `/export?format=${format}`), `oceanx_experiment_${safeId}.${ext}`);
  },

  replayExperiment: async (id: string): Promise<ReplayVerification> => {
    const res = await apiClient.post(experimentPath(id, '/replay'), undefined, { timeout: 120000 });
    return ReplayVerificationSchema.parse(res.data);
  },

  startReplayJob: async (id: string): Promise<ReplayJobStatus> => {
    const res = await apiClient.post(experimentPath(id, '/replay/jobs'));
    return ReplayJobStatusSchema.parse(res.data);
  },

  getReplayJobStatus: async (id: string, replayId: string): Promise<ReplayJobStatus> => {
    const res = await apiClient.get(experimentPath(id, `/replay/jobs/${encodeURIComponent(replayId)}`));
    return ReplayJobStatusSchema.parse(res.data);
  },

  cancelReplayJob: async (id: string, replayId: string): Promise<ReplayJobStatus> => {
    const res = await apiClient.post(experimentPath(id, `/replay/jobs/${encodeURIComponent(replayId)}/cancel`));
    return ReplayJobStatusSchema.parse(res.data);
  },

  listReplayJobs: async (id: string): Promise<ReplayJobStatus[]> => {
    const res = await apiClient.get(experimentPath(id, '/replays'));
    return z.array(ReplayJobStatusSchema).parse(res.data);
  },

  getSourceCatalog: async (): Promise<{ sources: SourceCatalogEntry[] }> => {
    const res = await apiClient.get('/sources/catalog');
    return z.object({ sources: z.array(SourceCatalogEntrySchema) }).parse(res.data);
  },

  listSourceDatasets: async (): Promise<{ datasets: SourceDatasetRecord[] }> => {
    const res = await apiClient.get('/sources/datasets');
    return z.object({ datasets: z.array(SourceDatasetRecordSchema) }).parse(res.data);
  },

  getSourceObservations: async (
    id: string,
    params?: { min_depth_m?: number; max_depth_m?: number; limit?: number }
  ) => {
    const res = await apiClient.get(`/sources/datasets/${encodeURIComponent(id)}/observations`, { params });
    return z
      .object({
        source_dataset_id: z.string(),
        total_matching: z.number(),
        returned_count: z.number(),
        observations: z.array(SourceObservationPointSchema),
      })
      .parse(res.data);
  },

  ingestArgo: async (payload: {
    mode?: 'ifremer' | 'local';
    start_date: string;
    end_date: string;
    lat_min: number;
    lat_max: number;
    lon_min: number;
    lon_max: number;
    depth_min_m?: number;
    depth_max_m?: number;
    dataset_label?: string;
  }): Promise<SourceDatasetRecord> => {
    const res = await apiClient.post('/sources/ingest/argo', payload, { timeout: 60000 });
    return SourceDatasetRecordSchema.parse(res.data);
  },

  ingestRama: async (payload: {
    feed: 'pmel_boboa' | 'pmel_rama_hourly' | 'local';
    start_date: string;
    end_date: string;
    lat_min: number;
    lat_max: number;
    lon_min: number;
    lon_max: number;
    dataset_label?: string;
  }): Promise<SourceDatasetRecord> => {
    const res = await apiClient.post('/sources/ingest/rama', payload, { timeout: 60000 });
    return SourceDatasetRecordSchema.parse(res.data);
  },

  evaluateSourceCompatibility: async (payload: {
    baseline_dataset_id: string;
    comparison_dataset_id: string;
    near_surface_max_depth_m?: number;
  }) => {
    const res = await apiClient.post('/sources/compatibility/evaluate', payload);
    return CompatibilityEvaluationResponseSchema.parse(res.data);
  },

  /** Get current source composition archive status and feasibility summary. */
  getSourceCompositionStatus: async (): Promise<Record<string, unknown>> => {
    const res = await apiClient.get('/sources/composition/status');
    return res.data as Record<string, unknown>;
  },

  /** Assess feasibility of a source composition experiment for a given set of sources. */
  assessSourceComposition: async (payload: {
    sources: Array<{
      source_system: string;
      source_dataset_id: string;
      span_days?: number;
      n_observations?: number;
      domain_name?: string;
      is_in_domain?: boolean;
    }>;
    require_independence?: boolean;
  }): Promise<Record<string, unknown>> => {
    const res = await apiClient.post('/sources/composition/assess', payload);
    return res.data as Record<string, unknown>;
  },

  /** Get depth comparison feasibility for available in-situ sources. */
  getDepthComparisonFeasibility: async (params?: {
    source_id?: string;
    depth_bin_a?: string;
    depth_bin_b?: string;
  }): Promise<Record<string, unknown>> => {
    const res = await apiClient.get('/sources/depth/feasibility', { params });
    return res.data as Record<string, unknown>;
  },

  listEvidenceConfigurations: async (params?: {
    parent_baseline_id?: string;
    role?: string;
    outcome?: string;
    limit?: number;
  }): Promise<RegisteredEvidenceConfig[]> => {
    const res = await apiClient.get('/evidence/configurations', { params });
    return z.array(RegisteredEvidenceConfigSchema).parse(res.data);
  },

  getRepresentationCapabilities: async (): Promise<RepresentationCapabilities> => {
    const res = await apiClient.get('/representations/capabilities');
    return RepresentationCapabilitiesSchema.parse(res.data);
  },

  startControlledInvestigation: async (payload: {
    name: string;
    baseline_config_id: string;
    alternative_config_ids: string[];
    execution_mode?: 'sequential' | 'parallel';
    max_workers?: number;
    max_retries?: number;
    global_seed?: number;
    use_fast_synthetic?: boolean;
    run_sync?: boolean;
  }): Promise<ControlledInvestigation> => {
    const res = await apiClient.post('/investigations', payload, { timeout: 120000 });
    return ControlledInvestigationSchema.parse(res.data);
  },

  listControlledInvestigations: async (limit: number = 50): Promise<ControlledInvestigation[]> => {
    const res = await apiClient.get('/investigations', { params: { limit } });
    return z.array(ControlledInvestigationSchema).parse(res.data);
  },

  getControlledInvestigation: async (id: string): Promise<ControlledInvestigation> => {
    const res = await apiClient.get(`/investigations/${encodeURIComponent(id)}`);
    return ControlledInvestigationSchema.parse(res.data);
  },

  cancelControlledInvestigation: async (id: string): Promise<ControlledInvestigation> => {
    const res = await apiClient.post(`/investigations/${encodeURIComponent(id)}/cancel`);
    return ControlledInvestigationSchema.parse(res.data);
  },

  resumeControlledInvestigation: async (id: string): Promise<ControlledInvestigation> => {
    const res = await apiClient.post(`/investigations/${encodeURIComponent(id)}/resume`, undefined, {
      timeout: 120000,
    });
    return ControlledInvestigationSchema.parse(res.data);
  },

  replayControlledInvestigation: async (id: string): Promise<InvestigationReplayVerification> => {
    const res = await apiClient.post(`/investigations/${encodeURIComponent(id)}/replay`, undefined, {
      timeout: 120000,
    });
    return InvestigationReplayVerificationSchema.parse(res.data);
  },

  listControlledInvestigationReplays: async (id: string): Promise<InvestigationReplayVerification[]> => {
    const res = await apiClient.get(`/investigations/${encodeURIComponent(id)}/replays`);
    return z.array(InvestigationReplayVerificationSchema).parse(res.data);
  },

  defineBaselineInvestigation: async (payload: {
    name: string;
    research_question: string;
    start_date: string;
    end_date: string;
    lat_min?: number;
    lat_max?: number;
    lon_min?: number;
    lon_max?: number;
    config_id?: string;
    is_synthetic?: boolean;
  }): Promise<RegisteredEvidenceConfig> => {
    const res = await apiClient.post('/evidence/investigations/baseline', payload);
    return RegisteredEvidenceConfigSchema.parse(res.data);
  },

  generateRepresentations: async (payload: {
    baseline_config_id?: string;
    protocol: {
      spatial_resolutions?: number[];
      temporal_resolutions?: string[];
      /**
       * One inner list per seasonal alternative (e.g. [['JJAS'], ['DJF']]).
       * Mirrors GenerationProtocolRequest.seasonal_selections: List[List[int|str]].
       */
      seasonal_selections?: Array<Array<string | number>>;
      sampling_densities?: number[];
      depth_bins?: string[];
      sampling_strategy?: string;
      sampling_seed?: number;
      include_2d_combinations?: boolean;
      max_generated?: number;
    };
    is_synthetic?: boolean;
    register_accepted?: boolean;
  }): Promise<GenerationProtocolSummary> => {
    const res = await apiClient.post('/representations/generate', payload);
    return GenerationProtocolSummarySchema.parse(res.data);
  },

  getControlledInvestigationStabilityProfile: async (id: string): Promise<MultidimensionalStabilityProfile> => {
    const res = await apiClient.get(`/investigations/${encodeURIComponent(id)}/stability-profile`);
    return MultidimensionalStabilityProfileSchema.parse(res.data);
  },

  getControlledInvestigationReport: async (id: string): Promise<ControlledInvestigationReport> => {
    const res = await apiClient.get(`/investigations/${encodeURIComponent(id)}/report`);
    return ControlledInvestigationReportSchema.parse(res.data);
  },

  exportControlledInvestigation: async (id: string, format: 'json' | 'csv' | 'markdown' = 'json'): Promise<string> => {
    const ext = format === 'markdown' ? 'md' : format;
    const safeId = id.replace(/[^a-zA-Z0-9_-]/g, '').slice(0, 64) || 'export';
    return downloadAuthenticatedBlob(
      `/investigations/${encodeURIComponent(id)}/export?format=${format}`,
      `oceanx_investigation_${safeId}.${ext}`
    );
  },

  getPlatformEvaluationSummary: async (): Promise<PlatformEvaluationSummary> => {
    const res = await apiClient.get('/investigations/evaluation/summary');
    return PlatformEvaluationSummarySchema.parse(res.data);
  },

  getPowerSummary: async (): Promise<{
    experiments: Array<{
      experiment_id: string;
      se_delta: number | null;
      power_stable_at_zero: number | null;
      power_label: string;
      uncertainty_method: string;
    }>;
  }> => {
    const res = await apiClient.get('/experiments/power-summary');
    return res.data;
  },

  getCalibrationStatus: async (): Promise<{
    gate_id: string;
    status: string;
    is_accepted: boolean;
    corridor_min: number;
    corridor_max: number;
    critical_scenario: string;
    critical_rate: number;
    critical_rejections: number;
    critical_total: number;
    rationale: string;
  }> => {
    const res = await apiClient.get('/calibration-status');
    return res.data;
  },
};
