import React from 'react';
import {
  AlertTriangle,
  ArrowRight,
  GitCompare,
  Layers,
  ShieldAlert,
} from 'lucide-react';
import type {
  ControlledInvestigation,
  GenerationProtocolSummary,
  MultidimensionalStabilityProfile,
  RegisteredEvidenceConfig,
} from '../api/client';
import { StatusBadge } from './StatusBadge';
import { RsiSourceLabel } from './RsiSourceLabel';
import { HashValue, ProvenanceRow } from './InvestigationProvenance';
import {
  asNumber,
  asRecord,
  asString,
  asStringArray,
  buildAlternativeRows,
  buildDimensionChange,
  buildOutcomeCounts,
  buildScientificCounts,
  formatCompactNumber,
  formatSignedNumber,
  getConfigSpec,
  readBaselineProvenance,
  readBaselineSummary,
  type AlternativeRow,
} from '../utils/investigationPresentation';

const SectionHeading: React.FC<{
  eyebrow: string;
  title: string;
  description?: string;
  id?: string;
}> = ({ eyebrow, title, description, id }) => (
  <div>
    <div className="text-[10px] font-mono uppercase tracking-wider text-cyan-400">{eyebrow}</div>
    <h2 id={id} className="text-sm font-semibold text-white mt-0.5">
      {title}
    </h2>
    {description && <p className="text-[11px] text-slate-400 mt-1">{description}</p>}
  </div>
);

const Metric: React.FC<{
  label: string;
  value: React.ReactNode;
  note?: React.ReactNode;
  testId?: string;
}> = ({ label, value, note, testId }) => (
  <div data-testid={testId}>
    <dt className="text-[10px] font-mono uppercase tracking-wide text-slate-500">{label}</dt>
    <dd className="text-sm text-slate-200 mt-0.5">{value}</dd>
    {note && <div className="text-[10px] text-slate-500 mt-0.5">{note}</div>}
  </div>
);

const EmptyValue: React.FC<{ children?: React.ReactNode }> = ({ children }) => (
  <span className="text-slate-500">{children ?? 'Not available'}</span>
);

interface InvestigationSummaryProps {
  investigation: ControlledInvestigation;
  registeredConfigs: RegisteredEvidenceConfig[];
  stabilityProfile?: MultidimensionalStabilityProfile | null;
  generationSummary?: GenerationProtocolSummary | null;
}

export const InvestigationSummary: React.FC<InvestigationSummaryProps> = ({
  investigation,
  registeredConfigs,
  stabilityProfile,
  generationSummary,
}) => {
  const baseline = readBaselineSummary(investigation, registeredConfigs);
  const outcomes = buildOutcomeCounts(investigation.runs);
  const science = buildScientificCounts(stabilityProfile);
  const overall =
    stabilityProfile?.overall_finding_status ??
    investigation.overall_stability ??
    (investigation.status === 'COMPLETED' ? 'UNAVAILABLE' : 'PENDING');
  const explanation = stabilityProfile?.overall_status_explanation;
  const rejectedAtGate = generationSummary?.rejected_count ?? null;

  return (
    <section
      data-testid="workbench-investigation-summary"
      aria-labelledby="investigation-summary-heading"
      className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <SectionHeading
          id="investigation-summary-heading"
          eyebrow="Scientific overview"
          title="3. Investigation Summary"
          description="What was compared, what completed, and what the evidence supports."
        />
        <StatusBadge status={overall} />
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs space-y-1">
        <p className="text-slate-200">{investigation.research_question}</p>
        <p className="text-[11px] text-slate-400">
          Baseline <code className="text-cyan-300">{baseline.repId}</code>
          {baseline.configName ? ` (${baseline.configName})` : ''} compared against{' '}
          <strong className="text-slate-200">{outcomes.totalAlternatives}</strong>{' '}
          alternative representation{outcomes.totalAlternatives === 1 ? '' : 's'} under one
          locked analysis procedure.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <dl className="space-y-2">
            <Metric
              label="Baseline finding"
              value={
                baseline.direction ? (
                  <span className="capitalize">{baseline.direction}</span>
                ) : (
                  <EmptyValue />
                )
              }
              note={
                baseline.effect != null
                  ? `${formatSignedNumber(baseline.effect)} °C/yr · ${baseline.repId}`
                  : `${baseline.repId} · reference only`
              }
            />
          </dl>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <dl className="space-y-2">
            <Metric
              testId="summary-alternatives-tested"
              label="Alternatives tested"
              value={outcomes.totalAlternatives}
              note="Baseline reference excluded"
            />
          </dl>
          <div
            data-testid="summary-execution-counts"
            className="mt-2 grid grid-cols-2 gap-1 font-mono text-[10px]"
          >
            <span className="text-emerald-300">SUCCESS {outcomes.successful}</span>
            <span className="text-purple-300">INCONCLUSIVE {outcomes.inconclusive}</span>
            <span className="text-rose-300">FAILED {outcomes.failed}</span>
            <span className="text-orange-300">UNSUPPORTED {outcomes.unsupported}</span>
            {outcomes.other > 0 && (
              <span className="text-slate-400">OTHER {outcomes.other}</span>
            )}
          </div>
          <div className="text-[10px] text-slate-500 mt-1">Execution outcomes only.</div>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <dl className="space-y-2">
            <Metric
              label="Scientific comparisons"
              value={
                science ? (
                  `${science.valid} valid`
                ) : (
                  <EmptyValue>Pending terminal profile</EmptyValue>
                )
              }
              note={science ? `${science.tested} tested against baseline` : undefined}
            />
          </dl>
          {science && (
            <div
              data-testid="summary-scientific-counts"
              className="mt-2 grid grid-cols-2 gap-1 font-mono text-[10px]"
            >
              <span className="text-emerald-300">STABLE {science.stable}</span>
              <span className="text-purple-300">INCONCLUSIVE {science.inconclusive}</span>
              <span className="text-orange-300">UNSUPPORTED {science.unsupported}</span>
              <span className="text-rose-300">FAILED/INELIG {science.failedOrIneligible}</span>
            </div>
          )}
          {rejectedAtGate != null && rejectedAtGate > 0 && (
            <div className="text-[10px] text-slate-500 mt-1">
              Generation-gate rejects this session: {rejectedAtGate}
            </div>
          )}
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <dl className="space-y-2">
            <Metric
              label="Overall finding status"
              value={<StatusBadge status={overall} />}
              note={
                investigation.rsi_score != null ? (
                  <span title={String(investigation.rsi_score)}>
                    <RsiSourceLabel
                      value={investigation.rsi_score}
                      source="persisted_investigation"
                      precision={4}
                    />
                  </span>
                ) : (
                  'Persisted investigation RSI not available'
                )
              }
            />
          </dl>
        </div>
      </div>

      {explanation && (
        <p
          data-testid="workbench-overall-explanation"
          className="p-3 rounded border border-slate-800 bg-slate-950/70 text-xs text-slate-200"
        >
          {explanation}
        </p>
      )}

      <div className="text-[11px] text-slate-400 space-y-1 border-t border-slate-800 pt-3">
        <p>
          The baseline <code className="text-slate-300">REP_0</code> is the fixed reference
          finding. It is not an alternative and is excluded from alternative counts.
        </p>
        <p>
          Execution status describes whether a run completed. Scientific finding status
          describes what the comparison supports. Failed, rejected, or unsupported
          alternatives are not evidence of stability or instability; INCONCLUSIVE does not
          mean STABLE.
        </p>
      </div>
    </section>
  );
};

interface BaselineSummaryProps {
  investigation: ControlledInvestigation;
  registeredConfigs: RegisteredEvidenceConfig[];
  stabilityProfile?: MultidimensionalStabilityProfile | null;
}

export const BaselineSummary: React.FC<BaselineSummaryProps> = ({
  investigation,
  registeredConfigs,
  stabilityProfile,
}) => {
  const baseline = readBaselineSummary(investigation, registeredConfigs);
  const provenance = readBaselineProvenance(investigation);
  const configLabel = baseline.configId
    ? `${baseline.configId}${baseline.configVersion != null ? ` v${baseline.configVersion}` : ''}`
    : null;

  return (
    <section
      data-testid="workbench-baseline-summary"
      aria-labelledby="baseline-summary-heading"
      className="rounded-xl border border-cyan-900/60 bg-cyan-950/10 p-5 space-y-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <SectionHeading
          id="baseline-summary-heading"
          eyebrow="Reference finding"
          title="4. Baseline Representation &amp; Reference Finding"
          description="The fixed configuration against which every alternative is compared."
        />
        <div className="flex flex-wrap items-center gap-1.5">
          <StatusBadge status={baseline.scientificStatus} tone="baseline" />
          <StatusBadge status={baseline.executionStatus} />
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-2">
          <h3 className="text-[11px] font-mono uppercase tracking-wide text-cyan-300">
            Configuration
          </h3>
          <dl className="space-y-1.5 text-[11px]">
            <Metric label="Name" value={baseline.configName ?? <EmptyValue />} />
            <Metric label="Config ID" value={configLabel ?? <EmptyValue />} />
            <Metric label="Dataset" value={baseline.provider ?? <EmptyValue />} />
            <Metric
              label="Spatial resolution"
              value={baseline.spatialResolution ?? <EmptyValue />}
            />
            <Metric
              label="Temporal aggregation"
              value={baseline.temporalAggregation ?? <EmptyValue />}
            />
            <Metric label="Sampling density" value={baseline.samplingDensity ?? <EmptyValue />} />
            <Metric label="Depth representation" value={baseline.depth ?? <EmptyValue />} />
          </dl>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-2">
          <h3 className="text-[11px] font-mono uppercase tracking-wide text-cyan-300">
            Coverage &amp; sample
          </h3>
          <dl className="space-y-1.5 text-[11px]">
            <Metric label="Observation period" value={baseline.period ?? <EmptyValue />} />
            <Metric label="Bounding box" value={baseline.boundingBox ?? <EmptyValue />} />
            <Metric
              label="Sample size"
              value={baseline.sampleSize != null ? baseline.sampleSize.toLocaleString('en-US') : <EmptyValue />}
            />
            <Metric
              label="Cell observations"
              value={
                baseline.cellObservations != null
                  ? baseline.cellObservations.toLocaleString('en-US')
                  : <EmptyValue />
              }
            />
          </dl>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-2">
          <h3 className="text-[11px] font-mono uppercase tracking-wide text-cyan-300">
            Reference finding
          </h3>
          <dl className="space-y-1.5 text-[11px]">
            <Metric
              label="Direction"
              value={
                baseline.direction ? (
                  <span className="capitalize">{baseline.direction}</span>
                ) : (
                  <EmptyValue />
                )
              }
            />
            <Metric
              label="Effect estimate"
              value={
                baseline.effect != null ? (
                  `${formatSignedNumber(baseline.effect)} °C/yr`
                ) : (
                  <EmptyValue />
                )
              }
            />
            <Metric label="Bootstrap 95% CI" value={baseline.ci95 ?? <EmptyValue />} />
          </dl>
          <p className="text-[10px] text-slate-500">
            Analysis procedure: {investigation.analysis_lock.model_specification} ·{' '}
            {investigation.analysis_lock.uncertainty_method} ·{' '}
            {investigation.analysis_lock.comparison_method}
          </p>
        </div>
      </div>

      <details
        data-testid="baseline-provenance-details"
        className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-[11px]"
      >
        <summary className="cursor-pointer text-slate-300 font-mono text-[10px] uppercase tracking-wide">
          Source evidence, hashes &amp; recorded provenance
        </summary>
        <div className="mt-3 grid grid-cols-1 md:grid-cols-2 gap-x-5 gap-y-2">
          <div className="space-y-1.5">
            <div className="text-[10px] font-mono uppercase text-cyan-300">
              Source evidence
            </div>
            <ProvenanceRow label="Dataset IDs">
              {provenance.sourceDatasetIds.length > 0
                ? provenance.sourceDatasetIds.join(', ')
                : <EmptyValue>Not recorded</EmptyValue>}
            </ProvenanceRow>
            <ProvenanceRow label="Provider">
              {provenance.provider ?? <EmptyValue>Not recorded</EmptyValue>}
            </ProvenanceRow>
            <ProvenanceRow label="Dataset version">
              {provenance.datasetVersion ?? <EmptyValue>Not recorded</EmptyValue>}
            </ProvenanceRow>
            <ProvenanceRow label="Dataset SHA-256">
              <HashValue value={provenance.datasetSha256} />
            </ProvenanceRow>
            <ProvenanceRow label="Prepared baseline SHA-256">
              <HashValue value={provenance.preparedBaselineSha256} />
            </ProvenanceRow>
            <ProvenanceRow label="Evidence origin">
              <span
                className={
                  provenance.isSynthetic === true
                    ? 'text-amber-300'
                    : provenance.isSynthetic === false
                      ? 'text-emerald-300'
                      : 'text-slate-400'
                }
              >
                {provenance.isSynthetic === true
                  ? 'SYNTHETIC_BENCHMARK — not empirical ocean observations'
                  : provenance.isSynthetic === false
                    ? 'REAL_NOAA_OISST_EMPIRICAL'
                    : 'Not recorded'}
              </span>
            </ProvenanceRow>
            <ProvenanceRow label="Mean coverage">
              {provenance.meanCoveragePercentage != null
                ? `${formatCompactNumber(provenance.meanCoveragePercentage, 2)}%`
                : <EmptyValue>Not recorded</EmptyValue>}
            </ProvenanceRow>
            <ProvenanceRow label="Spatial coverage">
              {provenance.spatialCoverage != null
                ? formatCompactNumber(provenance.spatialCoverage, 4)
                : <EmptyValue>Not recorded</EmptyValue>}
            </ProvenanceRow>
            <ProvenanceRow label="Temporal completeness">
              {provenance.temporalCompleteness != null
                ? formatCompactNumber(provenance.temporalCompleteness, 4)
                : <EmptyValue>Not recorded</EmptyValue>}
            </ProvenanceRow>
            <ProvenanceRow label="Ocean area">
              {provenance.effectiveOceanAreaKm2 != null
                ? `${provenance.effectiveOceanAreaKm2.toFixed(0)} km²`
                : <EmptyValue>Not recorded</EmptyValue>}
            </ProvenanceRow>
          </div>

          <div className="space-y-1.5">
            <div className="text-[10px] font-mono uppercase text-cyan-300">
              Finding &amp; analysis provenance
            </div>
            <ProvenanceRow label="Finding ID">
              {provenance.findingId ?? <EmptyValue>Not recorded</EmptyValue>}
            </ProvenanceRow>
            <ProvenanceRow label="Canonical finding SHA-256">
              <HashValue value={provenance.canonicalFindingSha256} />
            </ProvenanceRow>
            <ProvenanceRow label="Config hash">
              <HashValue value={provenance.configHash} />
            </ProvenanceRow>
            <ProvenanceRow label="Representation hash">
              <HashValue value={provenance.representationHash} />
            </ProvenanceRow>
            <ProvenanceRow label="Composition hash">
              <HashValue value={provenance.compositionHash} />
            </ProvenanceRow>
            <ProvenanceRow label="Analysis lock SHA-256">
              <HashValue value={provenance.analysisLockSha256} />
            </ProvenanceRow>
            <ProvenanceRow label="Provenance references">
              {provenance.provenanceReferences.length > 0
                ? `${provenance.provenanceReferences.length} recorded`
                : <EmptyValue>None recorded</EmptyValue>}
            </ProvenanceRow>
          </div>
        </div>

        {provenance.provenanceReferences.length > 0 && (
          <div className="mt-3 border-t border-slate-800 pt-2 space-y-1">
            {provenance.provenanceReferences.map((reference) => (
              <div
                key={`baseline-provenance-${reference.label}`}
                className="grid grid-cols-[11rem_1fr] gap-2 text-[10px]"
              >
                <span className="font-mono text-slate-500 break-all">{reference.label}</span>
                <span className="font-mono text-slate-300 break-all">{reference.value}</span>
              </div>
            ))}
          </div>
        )}

        <div className="mt-3 border-t border-slate-800 pt-2">
          <div className="text-[10px] font-mono uppercase text-slate-500">
            Recorded limitations
          </div>
          {(stabilityProfile?.scope_limitations?.length ?? 0) > 0 ? (
            <ul className="list-disc list-inside text-[10px] text-amber-200/90 space-y-0.5 mt-1">
              {(stabilityProfile?.scope_limitations ?? []).map((limitation, index) => (
                <li key={`baseline-limitation-${index}`}>{limitation}</li>
              ))}
            </ul>
          ) : (
            <p className="text-[10px] text-slate-500 mt-1">
              No investigation-level limitations recorded.
            </p>
          )}
        </div>

        <p className="text-[10px] text-slate-500 mt-3 border-t border-slate-800 pt-2">
          Values are read from the persisted baseline finding. Missing metadata is shown as not
          recorded and is never inferred.
        </p>
      </details>

      <p className="text-[11px] text-slate-400 border-t border-slate-800 pt-3">
        The baseline is the reference finding, not an alternative, and is excluded from
        alternative counts. It is held fixed: alternatives are accepted or rejected against this
        configuration, and every valid comparison is computed from the persisted baseline finding
        rather than a frontend re-estimate.
      </p>
    </section>
  );
};

interface AlternativeComparisonPanelProps {
  investigation: ControlledInvestigation;
  registeredConfigs: RegisteredEvidenceConfig[];
  stabilityProfile?: MultidimensionalStabilityProfile | null;
}

const AlternativeCard: React.FC<{ row: AlternativeRow }> = ({ row }) => {
  const comparisonCategory = asString(row.comparison?.conclusion_category);
  const scientificStatus = row.run.stability_status ?? comparisonCategory ?? 'NOT RECORDED';
  const eligibility = asString(row.comparison?.eligibility);
  const spatialSupport = asString(row.comparison?.spatial_support_relationship);
  const summary = asString(row.comparison?.summary);
  const tostEquivalent =
    typeof row.comparison?.tost_equivalent === 'boolean'
      ? (row.comparison.tost_equivalent as boolean)
      : null;
  const pairedCi = Array.isArray(row.comparison?.paired_ci_95)
    ? row.comparison.paired_ci_95
        .map((value) => asNumber(value))
        .filter((value): value is number => value != null)
    : [];
  const isFailedExecution = [
    'INVALID_CONFIGURATION',
    'INSUFFICIENT_OBSERVATIONS',
    'DATA_INGESTION_FAILURE',
    'ANALYSIS_FAILURE',
  ].includes(row.run.outcome_status);
  const isInconclusive =
    row.run.outcome_status === 'STATISTICAL_INCONCLUSIVE' ||
    scientificStatus === 'INCONCLUSIVE';
  const isUnsupported =
    row.run.outcome_status === 'UNSUPPORTED_ANALYSIS' || comparisonCategory === 'UNSUPPORTED';

  return (
    <article
      data-testid={`workbench-alternative-${row.run.rep_id}`}
      className="rounded-lg border border-slate-800 bg-slate-950/50 p-3 space-y-3"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="text-[10px] font-mono text-slate-500">
            {row.run.rep_id} · {row.run.config_id} v{row.run.config_version}
          </div>
          <h3 className="text-sm font-semibold text-white">{row.name}</h3>
        </div>
        <StatusBadge status={comparisonCategory ?? row.run.outcome_status} />
      </div>

      <div className="space-y-1.5">
        <div className="text-[10px] font-mono uppercase tracking-wide text-slate-500">
          Changed representation
        </div>
        {row.changes.length > 0 ? (
          <div className="space-y-1">
            {row.changes.map((change) => (
              <div
                key={`${row.run.rep_id}-${change.dimension}`}
                className="flex flex-wrap items-center gap-1.5 font-mono text-[11px]"
              >
                <span className="rounded bg-slate-800/80 px-1.5 py-0.5 text-slate-300">
                  {change.label}
                </span>
                <span className="text-slate-400">{change.before}</span>
                <ArrowRight className="w-3 h-3 text-slate-600" aria-hidden="true" />
                <span className="text-cyan-300">{change.after}</span>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-[11px] text-slate-500">
            No changed representation dimensions were recorded for this run.
          </p>
        )}
      </div>

      <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-3 gap-y-2 text-[11px] border-t border-slate-800 pt-2">
        <Metric
          label="Execution"
          value={<StatusBadge status={row.run.outcome_status} />}
          note={row.run.error_message ? 'See reason below' : undefined}
        />
        <Metric
          label="Scientific finding"
          value={<StatusBadge status={scientificStatus} />}
          note={comparisonCategory ? `Comparison: ${comparisonCategory}` : 'No comparison category'}
        />
        <Metric
          label="Configuration gate"
          value={<StatusBadge status={row.gateStatus} />}
          note={
            row.validationOutcome
              ? `Validation: ${row.validationOutcome}`
              : row.isExecutable == null
                ? 'Registered config not loaded'
                : `Executable: ${row.isExecutable ? 'yes' : 'no'}`
          }
        />
        <Metric
          label="Effect vs baseline"
          value={
            row.run.effect_estimate != null ? (
              `${formatSignedNumber(row.run.effect_estimate)} °C/yr`
            ) : (
              <EmptyValue />
            )
          }
          note={
            row.run.delta_trend != null
              ? `Delta: ${formatSignedNumber(row.run.delta_trend)} °C/yr`
              : undefined
          }
        />
      </dl>

      {row.comparison && (
        <div className="rounded border border-slate-800 bg-slate-900/50 p-2 space-y-1 text-[11px]">
          <div className="flex flex-wrap items-center gap-1.5">
            <GitCompare className="w-3.5 h-3.5 text-slate-500" aria-hidden="true" />
            <span className="font-mono text-slate-400">Comparison</span>
            {eligibility && <StatusBadge status={eligibility} />}
            {spatialSupport && (
              <span className="font-mono text-[10px] text-slate-500">{spatialSupport}</span>
            )}
          </div>
          {summary && <p className="text-slate-200">{summary}</p>}
          <div className="flex flex-wrap gap-x-3 gap-y-1 font-mono text-[10px] text-slate-400">
            {tostEquivalent != null && (
              <span>TOST equivalent: {tostEquivalent ? 'yes' : 'no'}</span>
            )}
            {pairedCi.length === 2 && (
              <span>
                Paired 95% CI: [{formatSignedNumber(pairedCi[0])},{' '}
                {formatSignedNumber(pairedCi[1])}]
              </span>
            )}
            {row.comparison.sample_size_alternative != null && (
              <span>Sample n: {String(row.comparison.sample_size_alternative)}</span>
            )}
          </div>
        </div>
      )}

      {row.reason && (
        <div role="note" className="rounded border border-rose-900/60 bg-rose-950/20 p-2 text-[11px] text-rose-200">
          <span className="font-mono text-[10px] uppercase">Reason: </span>
          {row.reason}
        </div>
      )}

      {!row.isEvidence && (
        <p className="text-[10px] text-amber-300/90">
          {row.comparison == null
            ? 'No persisted comparison record. This run is not counted as stability evidence.'
            : `Not counted as evidence${eligibility ? ` (${eligibility})` : ''}.`}
        </p>
      )}
      {isInconclusive && (
        <p className="text-[10px] text-purple-300/90">
          Inconclusive results are not evidence of stability.
        </p>
      )}
      {isUnsupported && (
        <p className="text-[10px] text-orange-300/90">
          Unsupported configurations are not evidence of stability or instability.
        </p>
      )}
      {isFailedExecution && (
        <p className="text-[10px] text-rose-300/90">
          Failed execution is not a scientific conclusion.
        </p>
      )}
    </article>
  );
};

export const AlternativeComparisonPanel: React.FC<AlternativeComparisonPanelProps> = ({
  investigation,
  registeredConfigs,
  stabilityProfile,
}) => {
  const comparisons = stabilityProfile?.supporting_comparisons ?? [];
  const rows = buildAlternativeRows(investigation, registeredConfigs, comparisons);
  const outcomes = buildOutcomeCounts(investigation.runs);

  return (
    <section
      data-testid="workbench-alternative-comparisons"
      aria-labelledby="alternative-comparisons-heading"
      className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <SectionHeading
          id="alternative-comparisons-heading"
          eyebrow="Controlled representation changes"
          title={`5. Alternative Representations (${rows.length})`}
          description="Each alternative changes one or more representation dimensions while the analysis procedure remains locked."
        />
        <div className="flex flex-wrap gap-1 font-mono text-[10px]">
          <span className="rounded border border-emerald-700/60 bg-emerald-950/30 px-1.5 py-0.5 text-emerald-300">
            SUCCESS {outcomes.successful}
          </span>
          <span className="rounded border border-purple-700/60 bg-purple-950/30 px-1.5 py-0.5 text-purple-300">
            INCONCLUSIVE {outcomes.inconclusive}
          </span>
          <span className="rounded border border-rose-700/60 bg-rose-950/30 px-1.5 py-0.5 text-rose-300">
            FAILED {outcomes.failed}
          </span>
          <span className="rounded border border-orange-700/60 bg-orange-950/30 px-1.5 py-0.5 text-orange-300">
            UNSUPPORTED {outcomes.unsupported}
          </span>
        </div>
      </div>

      {rows.length === 0 ? (
        <div
          data-testid="workbench-alternatives-empty"
          className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 text-xs text-slate-400"
        >
          No alternative runs have been recorded for this investigation yet.
        </div>
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
          {rows.map((row) => (
            <AlternativeCard key={row.run.run_id} row={row} />
          ))}
        </div>
      )}

      <div className="text-[11px] text-slate-400 border-t border-slate-800 pt-3 space-y-1">
        <p className="flex items-start gap-1.5">
          <ShieldAlert className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
          <span>
            Failed, rejected, unsupported, or ineligible alternatives are not evidence of
            stability or instability. Statistical inconclusiveness is not stability.
          </span>
        </p>
        <p className="flex items-start gap-1.5">
          <Layers className="w-3.5 h-3.5 text-slate-500 shrink-0 mt-0.5" aria-hidden="true" />
          <span>
            Values are read from the registered configuration and the persisted comparison
            record. Missing metadata is shown as unavailable rather than inferred.
          </span>
        </p>
      </div>
    </section>
  );
};

interface GenerationSummaryPanelProps {
  summary: GenerationProtocolSummary;
  baselineConfig?: RegisteredEvidenceConfig;
}

const GenerationEntry: React.FC<{
  entry: Record<string, unknown>;
  baselineSpec: Record<string, unknown> | null;
  rejected: boolean;
}> = ({ entry, baselineSpec, rejected }) => {
  const config = asRecord(entry.config);
  const configName =
    asString(config?.name) ?? asString(config?.config_id) ?? 'Generated candidate';
  const changedDimensions = asStringArray(entry.changed_dimensions);
  const changes = changedDimensions.map((dimension) =>
    buildDimensionChange(dimension, baselineSpec, config),
  );
  const validation = asRecord(entry.validation);
  const outcome = asString(validation?.overall_outcome);
  const primaryReason = asString(validation?.primary_reason);
  const rejectionReasons = asStringArray(entry.rejection_reasons);
  const reason =
    primaryReason ??
    (rejectionReasons.length > 0 ? rejectionReasons.join('; ') : null);
  const workload = asRecord(entry.estimated_workload);
  const runtime = asNumber(workload?.estimated_runtime_seconds);

  return (
    <div className="rounded border border-slate-800 bg-slate-950/60 p-2 space-y-1.5 text-[11px]">
      <div className="flex flex-wrap items-center justify-between gap-1.5">
        <span className="font-mono text-slate-200">{configName}</span>
        {outcome && <StatusBadge status={outcome} />}
      </div>
      {changes.length > 0 && (
        <div className="space-y-0.5">
          {changes.map((change) => (
            <div key={`${configName}-${change.dimension}`} className="flex flex-wrap items-center gap-1 font-mono text-[10px]">
              <span className="text-slate-500">{change.label}:</span>
              <span className="text-slate-400">{change.before}</span>
              <ArrowRight className="w-2.5 h-2.5 text-slate-600" aria-hidden="true" />
              <span className="text-cyan-300">{change.after}</span>
            </div>
          ))}
        </div>
      )}
      {rejected && reason && (
        <div role="note" className="text-rose-200/90">
          <span className="font-mono text-[10px] uppercase">Reason: </span>
          {reason}
        </div>
      )}
      {!rejected && runtime != null && (
        <div className="text-[10px] text-slate-500">
          Estimated runtime: {runtime.toFixed(1)} s
        </div>
      )}
    </div>
  );
};

export const GenerationSummaryPanel: React.FC<GenerationSummaryPanelProps> = ({
  summary,
  baselineConfig,
}) => {
  const baselineSpec = getConfigSpec(baselineConfig);

  return (
    <div data-testid="generation-summary" className="space-y-3">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
        <div
          data-testid="generation-summary-accepted"
          className="p-3 rounded border border-emerald-800/60 bg-emerald-950/20 space-y-2"
        >
          <div className="text-emerald-300 font-semibold">
            Accepted configurations ({summary.accepted_count})
          </div>
          {summary.accepted.length === 0 ? (
            <p className="text-slate-500">None</p>
          ) : (
            summary.accepted.map((entry, index) => (
              <GenerationEntry
                key={`accepted-${index}`}
                entry={entry}
                baselineSpec={baselineSpec}
                rejected={false}
              />
            ))
          )}
        </div>
        <div
          data-testid="generation-summary-rejected"
          className="p-3 rounded border border-rose-800/60 bg-rose-950/20 space-y-2"
        >
          <div className="text-rose-300 font-semibold">
            Rejected / unsupported configurations ({summary.rejected_count})
          </div>
          {summary.rejected.length === 0 ? (
            <p className="text-slate-500">None</p>
          ) : (
            summary.rejected.map((entry, index) => (
              <GenerationEntry
                key={`rejected-${index}`}
                entry={entry}
                baselineSpec={baselineSpec}
                rejected={true}
              />
            ))
          )}
        </div>
      </div>
      {summary.truncated_by_budget && (
        <p className="text-[11px] text-amber-300/90">
          Generation stopped at the configured budget of {summary.max_generated_budget}{' '}
          configurations.
        </p>
      )}
      <p className="text-[11px] text-slate-400 flex items-start gap-1.5">
        <AlertTriangle className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
        <span>
          Rejected candidates are validation-gate outcomes. They are not failed analyses and
          are not stability evidence.
        </span>
      </p>
    </div>
  );
};
