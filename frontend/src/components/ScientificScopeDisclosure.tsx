import React from 'react';
import { AlertTriangle, FlaskConical, Layers, ShieldCheck } from 'lucide-react';
import type { RepresentationCapabilities } from '../api/client';
import {
  DEPTH_CAPABILITY,
  INFORMATION_CLASSES,
  MULTISOURCE_DISCLOSURE,
  RSI_DISTINCTION,
  RSI_GOVERNANCE,
  SCIENTIFIC_GOVERNANCE,
  documentedCapabilitySummary,
  summarizeCapabilities,
  type CapabilitySummary,
} from '../utils/scientificGovernance';

export type ScientificScopeContext =
  | 'dashboard'
  | 'workflow'
  | 'configure'
  | 'multisource'
  | 'representations'
  | 'stability'
  | 'attribution'
  | 'interpretation'
  | 'provenance'
  | 'reports'
  | 'history'
  | 'workbench';

interface ScientificScopeDisclosureProps {
  capabilities?: RepresentationCapabilities | null;
  capabilitiesLoading?: boolean;
  capabilitiesError?: unknown;
  context: ScientificScopeContext;
  variant?: 'compact' | 'full';
  className?: string;
}

const CONTEXT_NOTES: Record<ScientificScopeContext, string> = {
  dashboard:
    'Reference-guide values describe the documented 5Y pilot. A live result is shown only when a completed experiment or selected investigation supplies it; absence is reported as unavailable, never filled from reference data.',
  workflow:
    'The workflow narrative is a reference guide. It is not a live result for whichever experiment is currently selected.',
  configure:
    'Visible configuration controls do not establish execution capability. Method A is the authoritative default; Method B is permitted only when all seven applicability clauses pass.',
  multisource:
    'Catalogue availability, descriptive inspection, colocation and compatibility are distinct from ingestion, inferential eligibility and scientific validation.',
  representations:
    'Five standard OAT representations, eight configured defaults and actually executed alternatives are different counts. Executed and completed records are derived from the selected experiment.',
  stability:
    'INCONCLUSIVE is not stability. UNSUPPORTED and MISSING_OR_INELIGIBLE are excluded from stability and instability evidence. Execution status is not a scientific finding.',
  attribution:
    'Attribution is descriptive one-factor-at-a-time sensitivity, not a causal claim or a validated decomposition.',
  interpretation:
    'Reference-guide and live-investigation values are labelled separately. RSI remains provisional. Calibration is CALIBRATION_ACCEPTED (unconditional false-alarm rate 1.500% ≤ 1.5% ceiling).',
  provenance:
    'Replay verification establishes reproducibility of persisted records. It is not scientific acceptance or empirical validation.',
  reports:
    'Exports preserve reference/live distinctions and RSI source labels. A report does not upgrade provisional findings into validated science.',
  history:
    'Persisted experiment history is a lifecycle record. Execution status, stability classification and persisted RSI are distinct from the canonical governance values and do not imply scientific validation.',
  workbench:
    'Controlled-investigation values are investigation-specific persisted results. They are not the canonical governance RSI and do not establish scientific validation.',
};

const CAPABILITY_CHIP_CLASS: Record<string, string> = {
  IMPLEMENTED_AND_EXECUTABLE: 'border-emerald-700/60 bg-emerald-950/40 text-emerald-300',
  PARTIALLY_IMPLEMENTED: 'border-amber-700/60 bg-amber-950/40 text-amber-200',
  UNSUPPORTED: 'border-orange-700/60 bg-orange-950/40 text-orange-300',
  SCHEMA_ONLY: 'border-slate-600/60 bg-slate-800/60 text-slate-300',
  NOT_REPORTED: 'border-slate-700/60 bg-slate-900/60 text-slate-400',
};

function CapabilityBadge({
  summary,
  loading = false,
}: {
  summary: CapabilitySummary;
  loading?: boolean;
}) {
  const isCanonical = summary.source === 'canonical_api';
  const label = loading
    ? 'Capability metadata loading…'
    : isCanonical
      ? 'Canonical API metadata'
      : 'Documented profile — API unavailable';
  const tone = loading
    ? 'border-slate-600/70 bg-slate-800/60 text-slate-300'
    : isCanonical
      ? 'border-emerald-700/60 bg-emerald-950/40 text-emerald-300'
      : 'border-amber-700/60 bg-amber-950/40 text-amber-200';
  return (
    <span
      data-testid="scientific-scope-capability-source"
      className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[10px] font-mono font-bold uppercase ${tone}`}
    >
      {label}
    </span>
  );
}

export const ScientificScopeDisclosure: React.FC<ScientificScopeDisclosureProps> = ({
  capabilities,
  capabilitiesLoading = false,
  capabilitiesError,
  context,
  variant = 'full',
  className = '',
}) => {
  const canonicalSummary = summarizeCapabilities(
    capabilities?.canonical_dimensions,
    capabilities?.dimensions,
  );
  const summary = canonicalSummary ?? documentedCapabilitySummary();
  const isCompact = variant === 'compact';
  const showFallbackWarning = !canonicalSummary && !capabilitiesLoading;

  return (
    <section
      data-testid="scientific-scope-disclosure"
      data-context={context}
      data-variant={variant}
      data-capability-source={summary.source}
      aria-label="Scientific scope and governance disclosure"
      className={`rounded-xl border border-slate-700/80 bg-slate-950/70 p-4 space-y-3 ${className}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2.5">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-emerald-400" aria-hidden="true" />
          <h2 className="text-[11px] font-mono font-bold uppercase tracking-wider text-slate-200">
            Scientific scope &amp; governance
          </h2>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="rounded border border-purple-700/60 bg-purple-950/40 px-2 py-0.5 text-[10px] font-mono font-bold text-purple-200">
            STATUS: {SCIENTIFIC_GOVERNANCE.overallStatus}
          </span>
          <span className="rounded border border-amber-700/60 bg-amber-950/40 px-2 py-0.5 text-[10px] font-mono font-bold text-amber-200">
            {SCIENTIFIC_GOVERNANCE.calibrationStatus}
          </span>
          <span className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] font-mono text-slate-300">
            SCIENTIFICALLY_VALIDATED = {SCIENTIFIC_GOVERNANCE.scientificallyValidated}
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-[11px]">
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-2.5 space-y-1">
          <div className="font-mono text-[10px] uppercase text-slate-400">
            Reported provisional RSI
          </div>
          <div
            data-testid="scientific-scope-reported-rsi"
            className="font-mono font-bold text-cyan-300 break-all"
          >
            {RSI_GOVERNANCE.reportedText}
          </div>
          <div className="text-[10px] text-slate-500">{SCIENTIFIC_GOVERNANCE.reportedRsiLabel}</div>
        </div>
        <div
          data-testid="scientific-scope-withdrawn-rsi-box"
          className="rounded-lg border border-slate-800 bg-slate-900/40 p-2.5 space-y-1"
        >
          <div className="font-mono text-[10px] uppercase text-slate-400">
            Withdrawn value (not reported)
          </div>
          <div
            data-testid="scientific-scope-withdrawn-rsi"
            className="font-mono text-slate-500 line-through break-all"
          >
            {RSI_GOVERNANCE.withdrawnText}
          </div>
          <div className="text-[10px] text-slate-500">{SCIENTIFIC_GOVERNANCE.withdrawnRsiLabel}</div>
        </div>
      </div>

      <p
        data-testid="scientific-scope-rsi-distinction"
        className="text-[10px] text-amber-200/90 leading-relaxed"
      >
        {RSI_DISTINCTION}
      </p>

      <div
        data-testid="scientific-scope-information-classes"
        className="rounded-lg border border-slate-800 bg-slate-900/50 p-2.5 space-y-1.5"
      >
        <div className="font-mono text-[10px] uppercase text-slate-300">Information classes</div>
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-1.5">
          {INFORMATION_CLASSES.map((informationClass) => (
            <div
              key={informationClass.id}
              data-testid={`scientific-scope-information-class-${informationClass.id}`}
              data-information-class={informationClass.id}
              className="rounded border border-slate-700/70 bg-slate-950/60 px-2 py-1 text-[10px] leading-snug"
            >
              <span className="font-mono font-bold text-slate-200">{informationClass.label}</span>
              <span className="text-slate-400"> — {informationClass.description}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-2.5 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-[10px] font-mono uppercase text-slate-300">
            <Layers className="w-3.5 h-3.5 text-cyan-400" aria-hidden="true" />
            Representation capability
          </div>
          <CapabilityBadge summary={summary} loading={capabilitiesLoading} />
        </div>

        {capabilitiesLoading ? (
          <p className="text-[10px] text-slate-400">Loading canonical capability metadata…</p>
        ) : (
          <>
            <div
              data-testid="scientific-scope-capability-counts"
              className="flex flex-wrap gap-1.5 text-[10px] font-mono"
            >
              <span className="rounded border border-emerald-700/60 bg-emerald-950/40 px-1.5 py-0.5 text-emerald-300">
                {summary.fullyExecutable}/{summary.total} fully executable
              </span>
              <span className="rounded border border-amber-700/60 bg-amber-950/40 px-1.5 py-0.5 text-amber-200">
                {summary.partiallyExecutable} partial
              </span>
              <span className="rounded border border-orange-700/60 bg-orange-950/40 px-1.5 py-0.5 text-orange-300">
                {summary.unsupported} unsupported
              </span>
              <span className="rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-slate-300">
                {summary.schemaOnly} schema-only
              </span>
            </div>

            {showFallbackWarning && (
              <p className="flex items-start gap-1.5 text-[10px] text-amber-200">
                <AlertTriangle className="w-3 h-3 shrink-0 mt-0.5" aria-hidden="true" />
                <span>
                  {capabilitiesError
                    ? 'The capability endpoint did not return metadata. '
                    : 'No capability metadata was returned. '}
                  The counts above are the documented engine profile, not live API metadata.
                </span>
              </p>
            )}

            <div className="flex flex-wrap gap-1.5">
              {summary.dimensions
                .filter(
                  (dimension) =>
                    !isCompact || dimension.executionCapability !== 'IMPLEMENTED_AND_EXECUTABLE',
                )
                .map((dimension) => (
                  <span
                    key={dimension.id}
                    data-testid={`scientific-scope-capability-${dimension.id}`}
                    data-capability={dimension.executionCapability}
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-mono ${
                      CAPABILITY_CHIP_CLASS[dimension.executionCapability] ??
                      CAPABILITY_CHIP_CLASS.NOT_REPORTED
                    }`}
                  >
                    {dimension.label}: {dimension.capabilityLabel}
                  </span>
                ))}
            </div>

            {isCompact && (
              <div
                data-testid="scientific-scope-inference-limits"
                className="flex flex-wrap gap-1.5 text-[10px] font-mono"
              >
                <span className="rounded border border-orange-700/60 bg-orange-950/30 px-1.5 py-0.5 text-orange-300">
                  Cross-sensor TOST: {MULTISOURCE_DISCLOSURE.crossSensorTostInference}
                </span>
                <span className="rounded border border-amber-700/60 bg-amber-950/30 px-1.5 py-0.5 text-amber-200">
                  Sampling alternatives: deterministic subsets, not independent evidence
                </span>
              </div>
            )}
          </>
        )}
      </div>

      <div className="rounded-lg border border-orange-800/50 bg-orange-950/20 p-2.5 text-[10px] text-orange-200">
        <span className="font-mono font-bold">Depth regime: {DEPTH_CAPABILITY.executionCapability}</span>{' '}
        — {DEPTH_CAPABILITY.disclosure}
      </div>

      {context === 'multisource' && !isCompact && (
        <ul className="list-disc pl-4 space-y-0.5 text-[10px] text-slate-300">
          {MULTISOURCE_DISCLOSURE.points.map((point) => (
            <li key={point}>{point}</li>
          ))}
        </ul>
      )}

      <p
        data-testid="scientific-scope-context-note"
        className="flex items-start gap-1.5 border-t border-slate-800 pt-2 text-[10px] leading-relaxed text-slate-400"
      >
        <FlaskConical className="w-3 h-3 shrink-0 mt-0.5 text-cyan-400" aria-hidden="true" />
        <span>{CONTEXT_NOTES[context]}</span>
      </p>
    </section>
  );
};
