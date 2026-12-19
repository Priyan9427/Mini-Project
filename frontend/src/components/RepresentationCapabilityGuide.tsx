import React from 'react';
import { AlertTriangle, Layers, ShieldCheck } from 'lucide-react';
import type { RepresentationCapabilities } from '../api/client';
import { StatusBadge } from './StatusBadge';
import { statusTone } from '../utils/investigationPresentation';

const CANONICAL_DIMENSIONS = [
  'spatial_resolution',
  'temporal_resolution',
  'sampling_density',
  'temporal_window',
  'spatial_subdomain',
  'depth_regime',
  'source_composition',
] as const;

const DIMENSION_LABELS: Record<(typeof CANONICAL_DIMENSIONS)[number], string> = {
  spatial_resolution: 'Spatial resolution',
  temporal_resolution: 'Temporal resolution',
  sampling_density: 'Sampling density',
  temporal_window: 'Temporal window / season',
  spatial_subdomain: 'Spatial subdomain',
  depth_regime: 'Depth regime',
  source_composition: 'Source composition',
};

interface RepresentationCapabilityGuideProps {
  capabilities?: RepresentationCapabilities | null;
  isLoading?: boolean;
  error?: unknown;
}

export const RepresentationCapabilityGuide: React.FC<RepresentationCapabilityGuideProps> = ({
  capabilities,
  isLoading = false,
  error,
}) => {
  if (isLoading) {
    return (
      <div
        data-testid="representation-capability-guide-loading"
        className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-[11px] text-slate-400"
      >
        Loading representation capability metadata…
      </div>
    );
  }

  if (error || !capabilities) {
    return (
      <div
        data-testid="representation-capability-guide-unavailable"
        className="rounded-lg border border-amber-800/60 bg-amber-950/20 p-3 text-[11px] text-amber-200 flex items-start gap-1.5"
      >
        <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" aria-hidden="true" />
        <span>
          Representation capability metadata could not be loaded. No execution-capability
          claims are shown when the backend metadata is unavailable.
        </span>
      </div>
    );
  }

  return (
    <details
      data-testid="representation-capability-guide"
      className="rounded-lg border border-slate-800 bg-slate-950/50 p-3"
      open
    >
      <summary className="cursor-pointer text-[11px] font-mono uppercase tracking-wide text-slate-300">
        <span className="inline-flex items-center gap-1.5">
          <Layers className="w-3.5 h-3.5 text-cyan-400" aria-hidden="true" />
          Representation dimension guide ({CANONICAL_DIMENSIONS.length})
        </span>
      </summary>
      <p className="text-[11px] text-slate-400 mt-2">
        Execution capability is read from the backend capability matrix. A dimension that is
        not executable is shown for scientific context only; it is not offered as a runnable
        alternative here.
      </p>
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-2 mt-3">
        {CANONICAL_DIMENSIONS.map((dimension) => {
          const entry = capabilities.dimensions[dimension];
          const executionCapability =
            entry?.execution_capability ??
            capabilities.canonical_dimensions[dimension] ??
            null;
          const isExecutable = executionCapability === 'IMPLEMENTED_AND_EXECUTABLE';
          return (
            <div
              key={dimension}
              data-testid={`representation-capability-${dimension}`}
              className="rounded border border-slate-800 bg-slate-900/60 p-2.5 space-y-1.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-1.5">
                <span className="text-[11px] font-semibold text-slate-200">
                  {DIMENSION_LABELS[dimension]}
                </span>
                <StatusBadge
                  status={executionCapability}
                  tone={isExecutable ? 'positive' : statusTone(executionCapability)}
                />
              </div>
              {entry?.status && (
                <div className="font-mono text-[10px] text-slate-500">
                  API status: {entry.status}
                </div>
              )}
              {entry?.notes && (
                <p className="text-[10px] text-slate-300">{entry.notes}</p>
              )}
              {entry?.limitations && (
                <p className="text-[10px] text-amber-200/90">{entry.limitations}</p>
              )}
              {!entry?.notes && !entry?.limitations && (
                <p className="text-[10px] text-slate-500">
                  No descriptive metadata was returned for this dimension.
                </p>
              )}
            </div>
          );
        })}
      </div>
      <div className="mt-3 flex items-start gap-1.5 text-[10px] text-slate-400 border-t border-slate-800 pt-2">
        <ShieldCheck className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" aria-hidden="true" />
        <span>
          Only IMPLEMENTED_AND_EXECUTABLE dimensions are offered as executable alternatives.
          PARTIALLY_IMPLEMENTED dimensions have architecture (validation, feasibility checks)
          but cannot execute end-to-end with the current data archive — depth_regime requires
          ≥365.25 days of in-situ data; source_composition requires two independent multi-year
          sources. Both return explicit UNSUPPORTED_INSUFFICIENT_DATA when attempted.
        </span>
      </div>
    </details>
  );
};
