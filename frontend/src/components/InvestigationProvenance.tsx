import React from 'react';
import {
  ArrowRight,
  Database,
  GitCompare,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react';
import type {
  ControlledInvestigation,
  ControlledInvestigationRun,
  InvestigationReplayVerification,
  MultidimensionalStabilityProfile,
  RegisteredEvidenceConfig,
} from '../api/client';
import { StatusBadge } from './StatusBadge';
import {
  asNumber,
  asRecord,
  asString,
  buildDimensionChange,
  findComparisonForRun,
  findRegisteredConfig,
  formatBoundingBox,
  formatCompactNumber,
  formatSignedNumber,
  getConfigSpec,
  readBaselineProvenance,
  readRunReplayDetail,
} from '../utils/investigationPresentation';

const Missing: React.FC<{ children?: React.ReactNode }> = ({ children }) => (
  <span className="text-slate-500">{children ?? 'Not recorded'}</span>
);

export const HashValue: React.FC<{ value: string | null | undefined }> = ({ value }) =>
  value ? (
    <code
      className="block break-all text-[10px] leading-4 text-slate-300"
      title={value}
    >
      {value}
    </code>
  ) : (
    <Missing>Not recorded</Missing>
  );

export const ProvenanceRow: React.FC<{ label: string; children: React.ReactNode }> = ({
  label,
  children,
}) => (
  <div className="grid grid-cols-[7.5rem_1fr] gap-2 text-[11px]">
    <span className="font-mono text-[10px] uppercase tracking-wide text-slate-500">
      {label}
    </span>
    <span className="min-w-0 break-words text-slate-200">{children}</span>
  </div>
);

const Card: React.FC<{
  title: string;
  testId: string;
  children: React.ReactNode;
}> = ({ title, testId, children }) => (
  <div
    data-testid={testId}
    className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-2"
  >
    <h3 className="text-[10px] font-mono uppercase tracking-wider text-cyan-300">
      {title}
    </h3>
    <div className="space-y-1.5">{children}</div>
  </div>
);

const formatPeriod = (investigation: ControlledInvestigation): string | null => {
  const finding = asRecord(investigation.baseline_finding);
  const coverage = asRecord(finding?.temporal_and_spatial_coverage);
  const dataset = asRecord(finding?.dataset_identifiers);
  const dateRange = asRecord(dataset?.date_range);
  const start =
    asString(coverage?.start_date) ?? asString(dateRange?.start_date);
  const end = asString(coverage?.end_date) ?? asString(dateRange?.end_date);
  return start && end ? `${start} → ${end}` : start ?? end ?? null;
};

const formatCoverageBoundingBox = (
  investigation: ControlledInvestigation,
): string | null => {
  const finding = asRecord(investigation.baseline_finding);
  const coverage = asRecord(finding?.temporal_and_spatial_coverage);
  const evidence = asRecord(finding?.evidence_configuration);
  return (
    formatBoundingBox(coverage?.bounding_box) ??
    formatBoundingBox(evidence?.bounding_box) ??
    null
  );
};

const formatOrigins = (isSynthetic: boolean | null): string => {
  if (isSynthetic === true) return 'SYNTHETIC_BENCHMARK — not empirical ocean observations';
  if (isSynthetic === false) return 'REAL_NOAA_OISST_EMPIRICAL';
  return 'Evidence origin not recorded';
};

export interface InvestigationLineagePanelProps {
  investigation: ControlledInvestigation;
  stabilityProfile?: MultidimensionalStabilityProfile | null;
  replayHistory?: InvestigationReplayVerification[];
}

export const InvestigationLineagePanel: React.FC<InvestigationLineagePanelProps> = ({
  investigation,
  stabilityProfile,
  replayHistory = [],
}) => {
  const provenance = readBaselineProvenance(investigation);
  const finding = asRecord(investigation.baseline_finding);
  const effect = asRecord(finding?.effect_estimate);
  const alternatives = investigation.runs.filter((run) => run.role === 'alternative');
  const baselineRun = investigation.runs.find((run) => run.role === 'baseline') ?? null;
  const replay =
    investigation.latest_replay_verification ?? replayHistory[0] ?? null;
  const changedDimensions = Array.from(
    new Set(alternatives.flatMap((run) => run.changed_dimensions)),
  );
  const transformationIds = alternatives
    .map((run) => run.transformation_id)
    .filter((id): id is string => Boolean(id));
  const transformationHashes = alternatives
    .map((run) => run.transformation_hash)
    .filter((hash): hash is string => Boolean(hash));
  const sampleSizes = investigation.runs
    .map((run) => run.sample_size)
    .filter((size): size is number => size != null);
  const sampleRange =
    sampleSizes.length > 0
      ? `${Math.min(...sampleSizes).toLocaleString('en-US')}–${Math.max(
          ...sampleSizes,
        ).toLocaleString('en-US')}`
      : null;
  const comparisons = stabilityProfile?.supporting_comparisons ?? [];
  const stableComparisons = comparisons.filter(
    (comparison) => asString(comparison.conclusion_category) === 'STABLE',
  ).length;
  const baselineDirection = asString(finding?.finding_direction);
  const baselineEffect = asNumber(effect?.effective_trend_degC_per_yr);
  const period = formatPeriod(investigation);
  const boundingBox = formatCoverageBoundingBox(investigation);
  const overallStatus =
    stabilityProfile?.overall_finding_status ??
    investigation.overall_stability ??
    'UNAVAILABLE';

  return (
    <section
      data-testid="workbench-investigation-lineage"
      aria-labelledby="investigation-lineage-heading"
      className="rounded-xl border border-slate-800 bg-slate-900/50 p-5"
    >
      <details open>
        <summary className="cursor-pointer list-none">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <div className="text-[10px] font-mono uppercase tracking-wider text-cyan-400">
                Provenance trace
              </div>
              <h2
                id="investigation-lineage-heading"
                className="text-sm font-semibold text-white mt-0.5"
              >
                Investigation Lineage
              </h2>
            </div>
            <StatusBadge status={overallStatus} />
          </div>
          <p className="text-[11px] text-slate-400 mt-1">
            Original evidence <ArrowRight className="inline w-3 h-3" aria-hidden="true" />{' '}
            Transformation <ArrowRight className="inline w-3 h-3" aria-hidden="true" />{' '}
            Representation <ArrowRight className="inline w-3 h-3" aria-hidden="true" />{' '}
            Analysis <ArrowRight className="inline w-3 h-3" aria-hidden="true" /> Finding{' '}
            <ArrowRight className="inline w-3 h-3" aria-hidden="true" /> Comparison{' '}
            <ArrowRight className="inline w-3 h-3" aria-hidden="true" /> Stability
            classification
          </p>
        </summary>

        <div className="mt-3 space-y-3">
          <p className="text-[11px] text-slate-400">
            Each stage is read from the persisted investigation record. Missing metadata is
            shown as not recorded; no lineage value is inferred.
          </p>

          <ol className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-2">
            <li
              data-testid="lineage-stage-evidence"
              className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1.5"
            >
              <div className="text-[10px] font-mono uppercase tracking-wide text-slate-500">
                Step 1
              </div>
              <div className="text-xs font-semibold text-white flex items-center gap-1.5">
                <Database className="w-3.5 h-3.5 text-cyan-400" aria-hidden="true" />
                Original evidence
              </div>
              <ProvenanceRow label="Dataset">
                {provenance.sourceDatasetIds.length > 0 ? (
                  provenance.sourceDatasetIds.join(', ')
                ) : (
                  <Missing />
                )}
              </ProvenanceRow>
              <ProvenanceRow label="Version">{provenance.datasetVersion ?? <Missing />}</ProvenanceRow>
              <ProvenanceRow label="Period">{period ?? <Missing />}</ProvenanceRow>
              <ProvenanceRow label="Origin">
                <span
                  className={
                    provenance.isSynthetic === true
                      ? 'text-amber-300'
                      : provenance.isSynthetic === false
                        ? 'text-emerald-300'
                        : 'text-slate-400'
                  }
                >
                  {formatOrigins(provenance.isSynthetic)}
                </span>
              </ProvenanceRow>
              <ProvenanceRow label="Dataset SHA-256">
                <HashValue value={provenance.datasetSha256} />
              </ProvenanceRow>
            </li>

            <li
              data-testid="lineage-stage-transformation"
              className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1.5"
            >
              <div className="text-[10px] font-mono uppercase tracking-wide text-slate-500">
                Step 2
              </div>
              <div className="text-xs font-semibold text-white">Transformation</div>
              <ProvenanceRow label="Alternatives">
                {alternatives.length > 0 ? alternatives.length : <Missing>None recorded</Missing>}
              </ProvenanceRow>
              <ProvenanceRow label="Transformation IDs">
                {transformationIds.length > 0 ? (
                  transformationIds.slice(0, 3).join(', ') +
                  (transformationIds.length > 3 ? ` +${transformationIds.length - 3} more` : '')
                ) : (
                  <Missing>No transformation identifier recorded</Missing>
                )}
              </ProvenanceRow>
              <ProvenanceRow label="Hashes">
                {transformationHashes.length > 0
                  ? `${transformationHashes.length} recorded`
                  : 'Not recorded'}
              </ProvenanceRow>
              <ProvenanceRow label="Changed dimensions">
                {changedDimensions.length > 0
                  ? changedDimensions.join(', ')
                  : 'No changed dimensions recorded'}
              </ProvenanceRow>
            </li>

            <li
              data-testid="lineage-stage-representation"
              className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1.5"
            >
              <div className="text-[10px] font-mono uppercase tracking-wide text-slate-500">
                Step 3
              </div>
              <div className="text-xs font-semibold text-white">Representation</div>
              <ProvenanceRow label="Baseline config">
                {baselineRun
                  ? `${baselineRun.config_id} v${baselineRun.config_version}`
                  : investigation.baseline_config_id ?? <Missing />}
              </ProvenanceRow>
              <ProvenanceRow label="Baseline hash">
                <HashValue value={baselineRun?.config_hash ?? provenance.configHash} />
              </ProvenanceRow>
              <ProvenanceRow label="Alternatives">
                {alternatives.length} configuration{alternatives.length === 1 ? '' : 's'}
              </ProvenanceRow>
              <ProvenanceRow label="Bounding box">{boundingBox ?? <Missing />}</ProvenanceRow>
            </li>

            <li
              data-testid="lineage-stage-analysis"
              className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1.5"
            >
              <div className="text-[10px] font-mono uppercase tracking-wide text-slate-500">
                Step 4
              </div>
              <div className="text-xs font-semibold text-white">Analysis</div>
              <ProvenanceRow label="Method">
                {investigation.analysis_lock.analysis_method} ·{' '}
                {investigation.analysis_lock.analysis_version}
              </ProvenanceRow>
              <ProvenanceRow label="Model / uncertainty">
                {investigation.analysis_lock.model_specification} ·{' '}
                {investigation.analysis_lock.uncertainty_method}
              </ProvenanceRow>
              <ProvenanceRow label="Comparison">
                {investigation.analysis_lock.comparison_method}
              </ProvenanceRow>
              <ProvenanceRow label="Runs">
                {investigation.progress.completed_runs} / {investigation.progress.total_runs}{' '}
                completed
              </ProvenanceRow>
              <ProvenanceRow label="Sample range">{sampleRange ?? <Missing />}</ProvenanceRow>
              <ProvenanceRow label="Lock SHA-256">
                <HashValue value={investigation.analysis_lock.lock_sha256} />
              </ProvenanceRow>
            </li>

            <li
              data-testid="lineage-stage-finding"
              className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1.5"
            >
              <div className="text-[10px] font-mono uppercase tracking-wide text-slate-500">
                Step 5
              </div>
              <div className="text-xs font-semibold text-white">Finding</div>
              <ProvenanceRow label="Baseline direction">
                {baselineDirection ? (
                  <span className="capitalize">{baselineDirection}</span>
                ) : (
                  <Missing />
                )}
              </ProvenanceRow>
              <ProvenanceRow label="Effect">
                {baselineEffect != null
                  ? `${formatSignedNumber(baselineEffect)} °C/yr`
                  : <Missing />}
              </ProvenanceRow>
              <ProvenanceRow label="Finding ID">{provenance.findingId ?? <Missing />}</ProvenanceRow>
              <ProvenanceRow label="Canonical SHA-256">
                <HashValue value={provenance.canonicalFindingSha256} />
              </ProvenanceRow>
            </li>

            <li
              data-testid="lineage-stage-comparison"
              className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1.5"
            >
              <div className="text-[10px] font-mono uppercase tracking-wide text-slate-500">
                Step 6
              </div>
              <div className="text-xs font-semibold text-white flex items-center gap-1.5">
                <GitCompare className="w-3.5 h-3.5 text-slate-400" aria-hidden="true" />
                Comparison
              </div>
              {stabilityProfile ? (
                <>
                  <ProvenanceRow label="Valid / tested">
                    {stabilityProfile.valid_comparisons_count} /{' '}
                    {stabilityProfile.tested_configurations_count}
                  </ProvenanceRow>
                  <ProvenanceRow label="STABLE">{stableComparisons}</ProvenanceRow>
                  <ProvenanceRow label="INCONCLUSIVE">{stabilityProfile.inconclusive_count}</ProvenanceRow>
                  <ProvenanceRow label="UNSUPPORTED">{stabilityProfile.unsupported_count}</ProvenanceRow>
                  <ProvenanceRow label="Failed / ineligible">
                    {stabilityProfile.failed_or_ineligible_count}
                  </ProvenanceRow>
                </>
              ) : (
                <p className="text-[11px] text-slate-500">
                  Terminal stability profile unavailable; comparison counts cannot be shown.
                </p>
              )}
            </li>

            <li
              data-testid="lineage-stage-stability"
              className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1.5 sm:col-span-2 xl:col-span-2"
            >
              <div className="text-[10px] font-mono uppercase tracking-wide text-slate-500">
                Step 7
              </div>
              <div className="text-xs font-semibold text-white">
                Stability classification
              </div>
              <ProvenanceRow label="Overall">
                <StatusBadge status={overallStatus} />
              </ProvenanceRow>
              <p className="text-[11px] text-slate-300">
                {stabilityProfile?.overall_status_explanation ||
                  'No classification explanation was recorded.'}
              </p>
              <p className="text-[10px] text-slate-500">
                Classification is derived from persisted comparisons, not from run outcome
                alone. INCONCLUSIVE is not STABLE.
              </p>
            </li>

            <li
              data-testid="lineage-stage-replay"
              className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1.5 sm:col-span-2 xl:col-span-2"
            >
              <div className="text-[10px] font-mono uppercase tracking-wide text-slate-500">
                Reproducibility
              </div>
              <div className="text-xs font-semibold text-white flex items-center gap-1.5">
                <RefreshCw className="w-3.5 h-3.5 text-emerald-400" aria-hidden="true" />
                Replay verification
              </div>
              {replay ? (
                <>
                  <ProvenanceRow label="Replay tier">
                    <StatusBadge status={replay.replay_tier} />
                  </ProvenanceRow>
                  <ProvenanceRow label="Replay ID">{replay.replay_id ?? <Missing>Not recorded</Missing>}</ProvenanceRow>
                  <ProvenanceRow label="Verified at">{replay.verified_at_utc}</ProvenanceRow>
                  <ProvenanceRow label="Max abs diff">{String(replay.max_abs_diff)}</ProvenanceRow>
                  <p className="text-[10px] text-slate-500">
                    Replay verifies persisted numerical and lineage parity. It does not create
                    a new investigation and does not establish scientific validity.
                  </p>
                </>
              ) : (
                <>
                  <p className="text-[11px] text-amber-200/90">
                    No replay verification recorded. Exact reproducibility has not been
                    established.
                  </p>
                  <p className="text-[10px] text-slate-500">
                    A successful report or export endpoint is not evidence of reproducibility.
                  </p>
                </>
              )}
            </li>
          </ol>
        </div>
      </details>
    </section>
  );
};

export interface EvidenceInspectorProps {
  investigation: ControlledInvestigation;
  run: ControlledInvestigationRun;
  registeredConfigs: RegisteredEvidenceConfig[];
  stabilityProfile?: MultidimensionalStabilityProfile | null;
  replayHistory?: InvestigationReplayVerification[];
  onClose: () => void;
}

export const EvidenceInspector: React.FC<EvidenceInspectorProps> = ({
  investigation,
  run,
  registeredConfigs,
  stabilityProfile,
  replayHistory = [],
  onClose,
}) => {
  const baselineRun =
    investigation.runs.find((candidate) => candidate.role === 'baseline') ?? null;
  const baselineConfig = findRegisteredConfig(
    registeredConfigs,
    investigation.baseline_config_id ?? baselineRun?.config_id,
    baselineRun?.config_version,
  );
  const alternativeConfig = findRegisteredConfig(
    registeredConfigs,
    run.config_id,
    run.config_version,
  );
  const baselineSpec = getConfigSpec(baselineConfig);
  const runSpec = run.role === 'baseline' ? baselineSpec : getConfigSpec(alternativeConfig);
  const changes = run.changed_dimensions.map((dimension) =>
    buildDimensionChange(dimension, baselineSpec, runSpec),
  );
  const comparisons = stabilityProfile?.supporting_comparisons ?? [];
  const comparison =
    run.role === 'alternative' ? findComparisonForRun(run, comparisons) : null;
  const replay =
    investigation.latest_replay_verification ?? replayHistory[0] ?? null;
  const replayDetail = readRunReplayDetail(replay, run.config_id);
  const provenance = readBaselineProvenance(investigation);
  const finding = asRecord(investigation.baseline_finding);
  const coverage = asRecord(finding?.temporal_and_spatial_coverage);
  const lineage = run.lineage;
  const isSynthetic =
    lineage?.is_synthetic ??
    (provenance.isSynthetic != null ? provenance.isSynthetic : null);
  const datasetId =
    lineage?.dataset_id ?? provenance.sourceDatasetIds[0] ?? null;
  const datasetVersion = lineage?.dataset_version ?? provenance.datasetVersion;
  const datasetSha256 = lineage?.dataset_sha256 ?? provenance.datasetSha256;
  const period =
    asString(coverage?.start_date) && asString(coverage?.end_date)
      ? `${asString(coverage?.start_date)} → ${asString(coverage?.end_date)}`
      : formatPeriod(investigation);
  const boundingBox =
    formatBoundingBox(coverage?.bounding_box) ??
    formatCoverageBoundingBox(investigation);
  const limitations = stabilityProfile?.scope_limitations ?? [];
  const comparisonSummary = asString(comparison?.summary);
  const eligibility = asString(comparison?.eligibility);
  const conclusionCategory = asString(comparison?.conclusion_category);
  const ineligibilityReason = asString(comparison?.ineligibility_reason);
  const pairedCi95 = Array.isArray(comparison?.paired_ci_95)
    ? comparison.paired_ci_95
        .map((value) => asNumber(value))
        .filter((value): value is number => value != null)
    : [];
  const formatPair = (values: number[] | null | undefined): string | null =>
    values && values.length === 2
      ? `[${formatSignedNumber(values[0])}, ${formatSignedNumber(values[1])}]`
      : null;

  return (
    <section
      data-testid="evidence-inspector-panel"
      aria-labelledby="evidence-inspector-heading"
      className="rounded-xl border border-cyan-800/60 bg-slate-900/70 p-4 space-y-3 text-xs font-mono"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="text-[10px] uppercase tracking-wider text-cyan-400">
            Evidence Inspector
          </div>
          <h2 id="evidence-inspector-heading" className="text-sm font-semibold text-white mt-0.5">
            {run.rep_id} · {run.run_id}
          </h2>
          <p className="text-[10px] text-slate-400 mt-1">
            Source evidence → Transformation → Representation → Analysis → Finding →
            Comparison → Replay
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="text-slate-400 hover:text-white"
        >
          Close
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
        <Card title="1. Source evidence" testId="inspector-source-evidence">
          <ProvenanceRow label="Dataset">{datasetId ?? <Missing />}</ProvenanceRow>
          <ProvenanceRow label="Version">{datasetVersion ?? <Missing />}</ProvenanceRow>
          <ProvenanceRow label="Dataset SHA-256">
            <HashValue value={datasetSha256} />
          </ProvenanceRow>
          <ProvenanceRow label="Observation period">{period ?? <Missing />}</ProvenanceRow>
          <ProvenanceRow label="Spatial coverage">{boundingBox ?? <Missing />}</ProvenanceRow>
          <ProvenanceRow label="Coverage %">
            {asNumber(coverage?.mean_coverage_percentage) != null
              ? `${formatCompactNumber(asNumber(coverage?.mean_coverage_percentage)!, 2)}%`
              : <Missing />}
          </ProvenanceRow>
          <ProvenanceRow label="Evidence origin">
            <span
              className={
                isSynthetic === true
                  ? 'text-amber-300'
                  : isSynthetic === false
                    ? 'text-emerald-300'
                    : 'text-slate-400'
              }
            >
              {formatOrigins(isSynthetic)}
            </span>
          </ProvenanceRow>
          <ProvenanceRow label="Provider">{provenance.provider ?? <Missing />}</ProvenanceRow>
          <div className="pt-1 border-t border-slate-800">
            <div className="text-[10px] uppercase text-slate-500">Recorded limitations</div>
            {limitations.length > 0 ? (
              <ul className="list-disc list-inside text-[10px] text-amber-200/90 space-y-0.5 mt-1">
                {limitations.slice(0, 3).map((limitation, index) => (
                  <li key={`inspector-limitation-${index}`}>{limitation}</li>
                ))}
              </ul>
            ) : (
              <p className="text-[10px] text-slate-500 mt-1">
                No investigation-level limitations recorded.
              </p>
            )}
          </div>
        </Card>

        <Card title="2. Representation & transformation" testId="inspector-representation">
          <ProvenanceRow label="Baseline">
            {baselineConfig
              ? `${baselineConfig.config_id} v${baselineConfig.version}`
              : investigation.baseline_config_id ?? <Missing />}
          </ProvenanceRow>
          <ProvenanceRow label="Baseline hash">
            <HashValue value={baselineConfig?.config_hash ?? provenance.configHash} />
          </ProvenanceRow>
          <ProvenanceRow label="Alternative">
            {run.config_id} v{run.config_version}
          </ProvenanceRow>
          <ProvenanceRow label="Alternative hash">
            <HashValue value={run.config_hash} />
          </ProvenanceRow>
          <ProvenanceRow label="Parent config">{run.parent_config_id ?? <Missing>None</Missing>}</ProvenanceRow>
          <ProvenanceRow label="Transformation">
            {run.transformation_id ?? <Missing>Baseline native / not recorded</Missing>}
          </ProvenanceRow>
          <ProvenanceRow label="Transformation version">
            {lineage?.transformation_version ?? <Missing />}
          </ProvenanceRow>
          <ProvenanceRow label="Transformation hash">
            <HashValue value={run.transformation_hash ?? lineage?.transformation_hash} />
          </ProvenanceRow>
          <div className="pt-1 border-t border-slate-800">
            <div className="text-[10px] uppercase text-slate-500">
              Changed dimensions (original → transformed)
            </div>
            {changes.length > 0 ? (
              <div className="space-y-0.5 mt-1">
                {changes.map((change) => (
                  <div key={`${run.run_id}-${change.dimension}`} className="text-[10px]">
                    <span className="text-slate-500">{change.label}: </span>
                    <span className="text-slate-400">{change.before}</span>
                    <ArrowRight className="inline w-2.5 h-2.5 mx-1 text-slate-600" aria-hidden="true" />
                    <span className="text-cyan-300">{change.after}</span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-[10px] text-slate-500 mt-1">
                No changed representation dimensions recorded for this run.
              </p>
            )}
          </div>
        </Card>

        <Card title="3. Analysis & execution" testId="inspector-analysis">
          <ProvenanceRow label="Investigation">{investigation.investigation_id}</ProvenanceRow>
          <ProvenanceRow label="Run ID">{run.run_id}</ProvenanceRow>
          <ProvenanceRow label="Execution">
            <StatusBadge status={run.outcome_status} />
          </ProvenanceRow>
          <ProvenanceRow label="Validation">{run.validation_outcome ?? <Missing />}</ProvenanceRow>
          <ProvenanceRow label="Worker">
            {run.worker_id} · attempt{run.attempt_count === 1 ? '' : 's'} {run.attempt_count}
          </ProvenanceRow>
          <ProvenanceRow label="Duration">{`${run.duration_ms.toFixed(1)} ms`}</ProvenanceRow>
          <ProvenanceRow label="Sample size">
            {run.sample_size != null ? run.sample_size.toLocaleString('en-US') : <Missing />}
          </ProvenanceRow>
          <ProvenanceRow label="Analysis version">
            {lineage?.analysis_version ?? investigation.analysis_lock.analysis_version}
          </ProvenanceRow>
          <ProvenanceRow label="Model / uncertainty">
            {lineage?.model_specification ?? investigation.analysis_lock.model_specification} ·{' '}
            {lineage?.uncertainty_method ?? investigation.analysis_lock.uncertainty_method}
          </ProvenanceRow>
          <ProvenanceRow label="Lock SHA-256">
            <HashValue value={investigation.analysis_lock.lock_sha256} />
          </ProvenanceRow>
          <ProvenanceRow label="Seeds">
            global={String(lineage?.global_seed ?? investigation.global_seed)} · rep=
            {lineage?.derived_rep_seed != null ? String(lineage.derived_rep_seed) : 'Not recorded'}{' '}
            · paired=
            {lineage?.derived_paired_seed != null
              ? String(lineage.derived_paired_seed)
              : 'Not recorded'}{' '}
            · sampling=
            {lineage?.sampling_seed != null ? String(lineage.sampling_seed) : 'Not recorded'}
          </ProvenanceRow>
          <ProvenanceRow label="Lineage SHA-256">
            <HashValue value={lineage?.lineage_sha256} />
          </ProvenanceRow>
        </Card>

        <Card title="4. Finding" testId="inspector-finding">
          <ProvenanceRow label="Direction">
            {run.finding_direction ? (
              <span className="capitalize">{run.finding_direction}</span>
            ) : (
              <Missing />
            )}
          </ProvenanceRow>
          <ProvenanceRow label="Effect">
            {run.effect_estimate != null
              ? `${formatSignedNumber(run.effect_estimate)} °C/yr`
              : <Missing />}
          </ProvenanceRow>
          <ProvenanceRow label="Delta vs baseline">
            {run.delta_trend != null
              ? `${formatSignedNumber(run.delta_trend)} °C/yr`
              : <Missing />}
          </ProvenanceRow>
          <ProvenanceRow label="Uncertainty SE">
            {run.uncertainty_se != null ? run.uncertainty_se.toFixed(6) : <Missing />}
          </ProvenanceRow>
          <ProvenanceRow label="Effective / paired SE">
            {run.effective_se != null ? run.effective_se.toFixed(6) : <Missing />} /{' '}
            {run.paired_se != null ? run.paired_se.toFixed(6) : <Missing />}
          </ProvenanceRow>
          <ProvenanceRow label="Independent SE diff">
            {run.independent_se_diff != null ? run.independent_se_diff.toFixed(6) : <Missing />}
          </ProvenanceRow>
          <ProvenanceRow label="SE method">{run.se_method ?? <Missing />}</ProvenanceRow>
          <ProvenanceRow label="Paired CI 90%">
            {formatPair(run.paired_ci_90) ?? <Missing />}
          </ProvenanceRow>
          <ProvenanceRow label="Paired CI 95%">
            {formatPair(run.paired_ci_95) ?? <Missing />}
          </ProvenanceRow>
          <ProvenanceRow label="TOST p-value">
            {run.tost_p_value != null ? run.tost_p_value.toFixed(6) : <Missing />}
          </ProvenanceRow>
          <ProvenanceRow label="Scientific status">
            <StatusBadge status={run.stability_status ?? 'NOT RECORDED'} />
          </ProvenanceRow>
          <p className="text-[10px] text-slate-500 border-t border-slate-800 pt-1">
            Execution outcome is not the scientific finding status.
          </p>
        </Card>

        <Card title="5. Comparison" testId="inspector-comparison">
          {run.role === 'baseline' ? (
            <p className="text-[11px] text-slate-300">
              This is the baseline reference finding. It is excluded from comparison counts
              and is not a stability verdict.
            </p>
          ) : comparison ? (
            <>
              <ProvenanceRow label="Comparison ID">
                {asString(comparison.comparison_id) ?? <Missing />}
              </ProvenanceRow>
              <ProvenanceRow label="Conclusion">
                <StatusBadge status={conclusionCategory ?? 'NOT RECORDED'} />
              </ProvenanceRow>
              <ProvenanceRow label="Eligibility">{eligibility ?? <Missing />}</ProvenanceRow>
              <ProvenanceRow label="Counted as evidence">
                {comparison.is_valid_comparison === true ? 'Yes' : 'No'}
              </ProvenanceRow>
              {comparisonSummary && (
                <p className="text-[11px] text-slate-300">{comparisonSummary}</p>
              )}
              {pairedCi95.length === 2 && (
                <ProvenanceRow label="Paired CI 95%">
                  [{formatSignedNumber(pairedCi95[0])}, {formatSignedNumber(pairedCi95[1])}]
                </ProvenanceRow>
              )}
              <ProvenanceRow label="Spatial support">
                {asString(comparison.spatial_support_relationship) ?? <Missing />}
              </ProvenanceRow>
              <ProvenanceRow label="Ineligibility reason">
                {ineligibilityReason ?? <Missing>None recorded</Missing>}
              </ProvenanceRow>
              <ProvenanceRow label="Run error">{run.error_message ?? <Missing>None</Missing>}</ProvenanceRow>
            </>
          ) : (
            <div className="space-y-1 text-[11px]">
              <p className="text-amber-200/90">
                No persisted comparison record. This run is not counted as stability evidence.
              </p>
              <ProvenanceRow label="Reason">
                {run.error_message ?? <Missing>No reason recorded</Missing>}
              </ProvenanceRow>
            </div>
          )}
        </Card>

        <Card title="6. Reproducibility & replay" testId="inspector-replay">
          <ProvenanceRow label="Original investigation">{investigation.investigation_id}</ProvenanceRow>
          {replay ? (
            <>
              <ProvenanceRow label="Replay tier">
                <StatusBadge status={replay.replay_tier} />
              </ProvenanceRow>
              <ProvenanceRow label="Replay ID">{replay.replay_id ?? <Missing />}</ProvenanceRow>
              <ProvenanceRow label="Replay verified">
                {replay.replay_verified ? 'Yes' : 'No'}
              </ProvenanceRow>
              <ProvenanceRow label="Verified at">{replay.verified_at_utc}</ProvenanceRow>
              <ProvenanceRow label="Max abs diff">{String(replay.max_abs_diff)}</ProvenanceRow>
              {replayDetail ? (
                <div className="pt-1 border-t border-slate-800 space-y-0.5 text-[10px]">
                  <div className="uppercase text-slate-500">This run&apos;s replay detail</div>
                  <div>Outcome match: {String(replayDetail.outcome_match)}</div>
                  <div>Stability match: {String(replayDetail.stability_match)}</div>
                  <div>Lineage hash match: {String(replayDetail.lineage_hash_match)}</div>
                  <div>Effect diff: {String(replayDetail.effect_diff)}</div>
                  <div>Delta trend diff: {String(replayDetail.delta_trend_diff)}</div>
                </div>
              ) : (
                <p className="text-[10px] text-slate-500">
                  No per-run replay detail was recorded for this configuration.
                </p>
              )}
              <p
                data-testid="inspector-replay-note"
                className="text-[10px] text-slate-400 border-t border-slate-800 pt-1"
              >
                {replay.replay_tier === 'EXACT_REPLAY' && replay.replay_verified
                  ? 'Exact replay: the persisted outputs and lineage hashes matched on re-execution. This verifies the original investigation; it is not a newly executed investigation.'
                  : replay.replay_tier === 'COMPATIBLE_REPLAY'
                    ? 'Compatible replay: parity was within the compatibility tolerance, not bit-exact. Do not describe this as an exact replication.'
                    : 'Replay did not verify the persisted investigation. Do not present this result as reproducible.'}
              </p>
            </>
          ) : (
            <>
              <p className="text-[11px] text-amber-200/90">
                No replay verification recorded. Exact reproducibility has not been established.
              </p>
              <p className="text-[10px] text-slate-500">
                A successful analysis endpoint is not evidence that the investigation can be
                reproduced.
              </p>
            </>
          )}
        </Card>
      </div>

      {run.error_message && (
        <div className="text-rose-300 flex items-center space-x-1.5">
          <span className="font-mono text-[10px] uppercase">Run error:</span>
          <span>{run.error_message}</span>
        </div>
      )}

      {run.warnings.length > 0 && (
        <div className="text-amber-200/90 text-[10px]">
          <span className="font-mono uppercase">Warnings: </span>
          {run.warnings.join('; ')}
        </div>
      )}
    </section>
  );
};

export interface ReplayVerificationDetailsProps {
  replay: InvestigationReplayVerification;
}

export const ReplayVerificationDetails: React.FC<ReplayVerificationDetailsProps> = ({
  replay,
}) => {
  const runs = asRecord(asRecord(replay.details)?.runs);
  const runEntries = runs ? Object.entries(runs) : [];
  const exact =
    replay.replay_tier === 'EXACT_REPLAY' && replay.replay_verified;
  const compatible = replay.replay_tier === 'COMPATIBLE_REPLAY';
  const unavailable =
    replay.replay_tier === 'UNAVAILABLE' || !replay.replay_verified;

  return (
    <div className="space-y-2 text-[11px] font-mono">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
        <ProvenanceRow label="Replay ID">{replay.replay_id ?? <Missing />}</ProvenanceRow>
        <ProvenanceRow label="Investigation">{replay.investigation_id}</ProvenanceRow>
        <ProvenanceRow label="Tier">
          <StatusBadge status={replay.replay_tier} />
        </ProvenanceRow>
        <ProvenanceRow label="Verified">
          {replay.replay_verified ? 'Yes' : 'No'}
        </ProvenanceRow>
        <ProvenanceRow label="Baseline parity">{String(replay.baseline_parity_verified)}</ProvenanceRow>
        <ProvenanceRow label="Run parity">{String(replay.run_parity_verified)}</ProvenanceRow>
        <ProvenanceRow label="Classification parity">
          {String(replay.classification_parity_verified)}
        </ProvenanceRow>
        <ProvenanceRow label="Lineage hash parity">{String(replay.lineage_hash_verified)}</ProvenanceRow>
        <ProvenanceRow label="Max abs diff">{String(replay.max_abs_diff)}</ProvenanceRow>
        <ProvenanceRow label="Verified at">{replay.verified_at_utc}</ProvenanceRow>
        {replay.idempotency_key && (
          <ProvenanceRow label="Idempotency key">{replay.idempotency_key}</ProvenanceRow>
        )}
      </div>

      <p
        data-testid="replay-exactness-note"
        className={
          exact
            ? 'text-emerald-200/90'
            : compatible
              ? 'text-amber-200/90'
              : 'text-rose-200/90'
        }
      >
        {exact
          ? 'Exact replay: persisted numerical outputs and lineage hashes matched on re-execution. This verifies the original investigation; it is not a newly executed investigation.'
          : compatible
            ? 'Compatible replay: parity was within the compatibility tolerance, not bit-exact. This is not an exact replication.'
            : 'Replay did not verify the persisted investigation. Do not present it as reproducible.'}
      </p>

      {replay.unavailability_reason && (
        <p className="text-amber-200/90">
          Unavailability reason: {replay.unavailability_reason}
        </p>
      )}

      {runEntries.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[10px]">
            <thead className="text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-1 px-1">Config</th>
                <th className="py-1 px-1">Effect diff</th>
                <th className="py-1 px-1">Delta diff</th>
                <th className="py-1 px-1">Outcome</th>
                <th className="py-1 px-1">Stability</th>
                <th className="py-1 px-1">Lineage</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-slate-300">
              {runEntries.map(([configId, rawDetail]) => {
                const detail = asRecord(rawDetail) ?? {};
                return (
                  <tr key={configId}>
                    <td className="py-1 px-1 break-all">{configId}</td>
                    <td className="py-1 px-1">{String(detail.effect_diff)}</td>
                    <td className="py-1 px-1">{String(detail.delta_trend_diff)}</td>
                    <td className="py-1 px-1">{String(detail.outcome_match)}</td>
                    <td className="py-1 px-1">{String(detail.stability_match)}</td>
                    <td className="py-1 px-1">{String(detail.lineage_hash_match)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="text-[10px] text-slate-500">
          No per-run replay details were recorded.
        </p>
      )}

      {!unavailable && (
        <p className="text-[10px] text-slate-500 flex items-start gap-1.5">
          <ShieldCheck className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" aria-hidden="true" />
          <span>
            Replay verification is a reproducibility check, not a scientific validation or a
            new experiment. It does not change the persisted finding, classification, or
            calibration status.
          </span>
        </p>
      )}
    </div>
  );
};
