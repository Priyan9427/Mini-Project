import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  CheckCircle2,
  Compass,
  Download,
  Eye,
  FileText,
  Layers,
  Play,
  RefreshCw,
  ShieldCheck,
  Sliders,
} from 'lucide-react';
import {
  api,
  extractFastApiErrorMessage,
  type ControlledInvestigation,
  type ControlledInvestigationRun,
  type DatasetInfo,
  type GenerationProtocolSummary,
  type InvestigationReplayVerification,
  type MultidimensionalStabilityProfile,
  type RegisteredEvidenceConfig,
  type RepresentationCapabilities,
} from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';
import {
  AlternativeComparisonPanel,
  BaselineSummary,
  GenerationSummaryPanel,
  InvestigationSummary,
} from '../components/InvestigationOverview';
import { RepresentationCapabilityGuide } from '../components/RepresentationCapabilityGuide';
import { ScientificScopeDisclosure } from '../components/ScientificScopeDisclosure';
import { StatusBadge } from '../components/StatusBadge';
import {
  EvidenceInspector,
  InvestigationLineagePanel,
  ReplayVerificationDetails,
} from '../components/InvestigationProvenance';
import { findRegisteredConfig } from '../utils/investigationPresentation';
import { useQueryScope } from '../api/queryScope';

const ACTIVE_INV = new Set(['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING', 'CANCELLING']);

const LEVEL_STYLES: Record<string, string> = {
  HIGH: 'border-emerald-600/60 bg-emerald-950/30 text-emerald-300',
  MEDIUM: 'border-amber-600/60 bg-amber-950/30 text-amber-300',
  LOW: 'border-rose-600/60 bg-rose-950/30 text-rose-300',
  INCONCLUSIVE: 'border-purple-600/60 bg-purple-950/30 text-purple-300',
  UNSUPPORTED: 'border-orange-600/60 bg-orange-950/30 text-orange-300',
  UNAVAILABLE: 'border-rose-600/60 bg-rose-950/30 text-rose-300',
  NOT_ASSESSED: 'border-slate-700 bg-slate-900/60 text-slate-400',
};

interface ResearchWorkbenchViewProps {
  isAuthenticated?: boolean;
  onRequestAuth?: () => void;
  /** URL-backed selected investigation; keeps refresh and direct routes stable. */
  investigationId?: string | null;
  onSelectInvestigation?: (id: string | null, options?: { replace?: boolean }) => void;
  /** Canonical capability metadata from the app shell; falls back to a local query when omitted. */
  capabilities?: RepresentationCapabilities | null;
  capabilitiesLoading?: boolean;
  capabilitiesError?: unknown;
}

export const ResearchWorkbenchView: React.FC<ResearchWorkbenchViewProps> = ({
  isAuthenticated = false,
  onRequestAuth,
  investigationId,
  onSelectInvestigation,
  capabilities,
  capabilitiesLoading: capabilitiesLoadingProp,
  capabilitiesError: capabilitiesErrorProp,
}) => {
  const qc = useQueryClient();
  const queryScope = useQueryScope();

  // Phase 2 — Baseline Investigation Inputs
  const [invName, setInvName] = useState('Bay of Bengal Multidimensional Warming Study');
  const [researchQuestion, setResearchQuestion] = useState(
    'Does Bay of Bengal SST warming trend persist across observational representations?'
  );
  const [startDate, setStartDate] = useState('2021-01-01');
  const [endDate, setEndDate] = useState('2025-12-31');
  const [latMin, setLatMin] = useState(5.0);
  const [latMax, setLatMax] = useState(15.0);
  const [lonMin, setLonMin] = useState(80.0);
  const [lonMax, setLonMax] = useState(90.0);
  const [isSynthetic, setIsSynthetic] = useState(false);

  // Phase 3 — Representation Generation Protocol Controls
  const [spatialResChoices, setSpatialResChoices] = useState<number[]>([0.5, 0.1]);
  const [temporalChoices, setTemporalChoices] = useState<string[]>(['weekly']);
  const [seasonChoices, setSeasonChoices] = useState<string[]>([]);
  const [samplingChoices, setSamplingChoices] = useState<number[]>([0.5]);
  const [testDepthOnOisst, setTestDepthOnOisst] = useState(false);
  const [include2D, setInclude2D] = useState(true);

  // Phase 4 — Scheduling & Active Inspection
  const [execMode, setExecMode] = useState<'sequential' | 'parallel'>('parallel');
  const [maxWorkers, setMaxWorkers] = useState(2);
  const [activeBaselineId, setActiveBaselineId] = useState<string | null>(null);
  const [selectedAltIds, setSelectedAltIds] = useState<string[]>([]);
  const [genSummary, setGenSummary] = useState<GenerationProtocolSummary | null>(null);
  const [internalInvId, setInternalInvId] = useState<string | null>(null);
  const [inspectedRun, setInspectedRun] = useState<ControlledInvestigationRun | null>(null);
  // Async results are stored with the investigation identity that produced them.
  // Rendering is additionally gated on that identity, so a response that lands
  // after the user has switched investigations can never be shown under the new
  // one, even if a future refactor removes the synchronous reset below.
  const [replayRes, setReplayRes] = useState<{
    investigationId: string;
    scope: string;
    result: InvestigationReplayVerification;
  } | null>(null);
  const [exportNotice, setExportNotice] = useState<{
    investigationId: string;
    scope: string;
    message: string;
  } | null>(null);
  const [exportBusy, setExportBusy] = useState<{
    investigationId: string;
    scope: string;
    format: 'json' | 'csv' | 'markdown';
  } | null>(null);

  const selectedInvId = investigationId !== undefined ? investigationId : internalInvId;

  const selectInvestigation = useCallback(
    (id: string | null, options?: { replace?: boolean }) => {
      setInternalInvId(id);
      onSelectInvestigation?.(id, options);
    },
    [onSelectInvestigation]
  );

  const { data: datasetInfo } = useQuery<DatasetInfo>({
    queryKey: ['datasetInfo', queryScope, latMin, latMax, lonMin, lonMax],
    queryFn: () => api.getDatasetInfo({ lat_min: latMin, lat_max: latMax, lon_min: lonMin, lon_max: lonMax }),
    enabled: isAuthenticated,
  });

  const { data: registeredConfigs = [] } = useQuery<RegisteredEvidenceConfig[]>({
    queryKey: ['registeredEvidenceConfigs', queryScope],
    queryFn: () => api.listEvidenceConfigurations({ limit: 100 }),
    enabled: isAuthenticated,
  });

  const {
    data: ownCapabilities,
    isLoading: ownCapabilitiesLoading,
    error: ownCapabilitiesError,
  } = useQuery<RepresentationCapabilities>({
    queryKey: ['representationCapabilities', queryScope],
    queryFn: () => api.getRepresentationCapabilities(),
    enabled: isAuthenticated && capabilities === undefined,
    staleTime: 5 * 60 * 1000,
  });

  const representationCapabilities =
    capabilities !== undefined ? capabilities : (ownCapabilities ?? null);
  const capabilitiesLoading =
    capabilities !== undefined ? Boolean(capabilitiesLoadingProp) : ownCapabilitiesLoading;
  const capabilitiesError =
    capabilities !== undefined ? capabilitiesErrorProp : ownCapabilitiesError;

  const {
    data: investigations = [],
    isLoading: investigationsLoading,
    error: investigationsError,
    refetch: refetchInvestigations,
  } = useQuery<ControlledInvestigation[]>({
    queryKey: ['controlledInvestigations', queryScope],
    queryFn: () => api.listControlledInvestigations(25),
    enabled: isAuthenticated,
    refetchInterval: (q) => {
      if (q.state.error) return false;
      return (q.state.data || []).some((i) => ACTIVE_INV.has(i.status)) ? 1500 : false;
    },
  });

  const effectiveInvId = selectedInvId || investigations[0]?.investigation_id || null;

  // Composite identity for all local, investigation-specific evidence state.
  // It includes the authenticated-session scope so that an account/tenant
  // change resets analysis state even when the investigation id is unchanged.
  const identityKey = `${queryScope}::${effectiveInvId ?? ''}`;

  // Session boundary: an authentication change invalidates local replay/export
  // evidence even when the same investigation id remains selected. Query data
  // is separately partitioned by queryScope in every tenant-scoped query key.
  const [scopedAuthScope, setScopedAuthScope] = useState(queryScope);
  if (scopedAuthScope !== queryScope) {
    setScopedAuthScope(queryScope);
    setReplayRes(null);
    setExportNotice(null);
    setExportBusy(null);
  }

  // Investigation identity boundary. React renders (and commits the DOM) only
  // after this comparison, so the previous investigation's local analysis state
  // is gone before the new investigation's loading state can paint. Draft form
  // fields are deliberately outside this boundary and remain editable.
  //
  // Replay/export results are intentionally NOT cleared on an investigation
  // change alone: they are stored with the investigation id that produced them
  // and rendered only under that id, so keeping them lets the user return to
  // the origin investigation and still see its result. They can never appear
  // under a different investigation or authenticated session.
  const [scopedIdentity, setScopedIdentity] = useState<string | null>(identityKey);
  if (scopedIdentity !== identityKey) {
    setScopedIdentity(identityKey);
    setActiveBaselineId(null);
    setSelectedAltIds([]);
    setGenSummary(null);
    setInspectedRun(null);
  }

  // Latest committed identity for asynchronous callbacks. React Query already
  // partitions cached data by investigation id and session scope; this token
  // does the same for mutation and export results that live in local state.
  const identityRef = useRef<string | null>(identityKey);
  useEffect(() => {
    identityRef.current = identityKey;
  });

  const {
    data: activeInv,
    isLoading: activeInvLoading,
    error: activeInvError,
    refetch: refetchActiveInv,
  } = useQuery<ControlledInvestigation>({
    queryKey: ['controlledInvestigationDetail', effectiveInvId, queryScope],
    queryFn: () => api.getControlledInvestigation(effectiveInvId!),
    enabled: isAuthenticated && Boolean(effectiveInvId),
    refetchInterval: (q) => {
      if (q.state.error) return false;
      return q.state.data && ACTIVE_INV.has(q.state.data.status) ? 1500 : false;
    },
  });

  const isInvTerminal = Boolean(activeInv && !ACTIVE_INV.has(activeInv.status));
  const activeInvErrorStatus = (activeInvError as { response?: { status?: number } } | null)?.response
    ?.status;

  const { data: stabilityProfile, error: stabilityProfileError, refetch: refetchStabilityProfile } = useQuery<MultidimensionalStabilityProfile>({
    queryKey: ['stabilityProfile', effectiveInvId, activeInv?.status, queryScope],
    queryFn: () => api.getControlledInvestigationStabilityProfile(effectiveInvId!),
    enabled: isAuthenticated && Boolean(effectiveInvId && isInvTerminal && activeInv?.baseline_finding),
  });

  const { data: reportPreview, error: reportPreviewError, refetch: refetchReportPreview } = useQuery({
    queryKey: ['controlledInvestigationReport', effectiveInvId, activeInv?.status, queryScope],
    queryFn: () => api.getControlledInvestigationReport(effectiveInvId!),
    enabled: isAuthenticated && Boolean(effectiveInvId && isInvTerminal && activeInv?.baseline_finding),
  });

  const {
    data: replayHistory = [],
    error: replayHistoryError,
    refetch: refetchReplayHistory,
  } = useQuery<InvestigationReplayVerification[]>({
    queryKey: ['controlledInvestigationReplays', effectiveInvId, queryScope],
    queryFn: () =>
      typeof api.listControlledInvestigationReplays === 'function'
        ? api.listControlledInvestigationReplays(effectiveInvId!)
        : Promise.resolve([]),
    enabled: isAuthenticated && Boolean(effectiveInvId && isInvTerminal),
  });

  // A stale bookmarked `inv=` value must not leave the Workbench on an error
  // screen after the investigation list has loaded. Only replace the selection
  // when the backend confirms the requested investigation no longer exists.
  useEffect(() => {
    if (!isAuthenticated || investigationsLoading) return;
    if (!selectedInvId || investigations.length === 0) return;
    if (activeInvErrorStatus !== 404) return;
    if (investigations.some((i) => i.investigation_id === selectedInvId)) return;
    // Recovering from a stale bookmark intentionally rewrites the external URL
    // selection, so a synchronous state update in this effect is required.
    // oxlint-disable-next-line react/set-state-in-effect
    selectInvestigation(investigations[0].investigation_id, { replace: true });
  }, [
    activeInvErrorStatus,
    investigations,
    investigationsLoading,
    isAuthenticated,
    selectInvestigation,
    selectedInvId,
  ]);

  const baselineMutation = useMutation({
    mutationFn: (identity: string) =>
      api.defineBaselineInvestigation({
        name: invName.trim(),
        research_question: researchQuestion.trim(),
        start_date: startDate,
        end_date: endDate,
        lat_min: latMin,
        lat_max: latMax,
        lon_min: lonMin,
        lon_max: lonMax,
        is_synthetic: isSynthetic,
      }).then((created) => ({ created, identity })),
    onSuccess: ({ created, identity }) => {
      if (identityRef.current !== identity) return;
      setActiveBaselineId(created.config_id);
      qc.invalidateQueries({ queryKey: ['registeredEvidenceConfigs'] });
    },
  });

  const generateMutation = useMutation({
    mutationFn: (identity: string) =>
      api.generateRepresentations({
        baseline_config_id: effectiveBaselineId!,
        protocol: {
          spatial_resolutions: spatialResChoices,
          temporal_resolutions: temporalChoices,
          // Each ticked season is a separate alternative representation.
          seasonal_selections: seasonChoices.map((s) => [s]),
          sampling_densities: samplingChoices,
          depth_bins: testDepthOnOisst ? ['BIN_50_100'] : [],
          sampling_strategy: 'stratified_observation',
          sampling_seed: 42,
          include_2d_combinations: include2D,
          max_generated: 12,
        },
        is_synthetic: isSynthetic,
        register_accepted: true,
      }).then((summary) => ({ summary, identity })),
    onSuccess: ({ summary, identity }) => {
      if (identityRef.current !== identity) return;
      setGenSummary(summary);
      const ids = summary.accepted
        .map((a) => (a.config as { config_id?: string } | undefined)?.config_id)
        .filter((x): x is string => Boolean(x));
      setSelectedAltIds(ids);
      qc.invalidateQueries({ queryKey: ['registeredEvidenceConfigs'] });
    },
  });

  const launchMutation = useMutation({
    mutationFn: (identity: string) =>
      api.startControlledInvestigation({
        name: invName.trim(),
        baseline_config_id: effectiveBaselineId!,
        alternative_config_ids: selectedAltIds,
        execution_mode: execMode,
        max_workers: maxWorkers,
        max_retries: 1,
        use_fast_synthetic: isSynthetic,
      }).then((created) => ({ created, identity })),
    onSuccess: ({ created, identity }) => {
      // Selecting the newly created investigation is the deliberate result of
      // pressing Launch, but only while the initiating identity is still
      // current. A late response after an investigation or session switch is
      // never attributed to the new selection.
      if (identityRef.current !== identity) return;
      selectInvestigation(created.investigation_id);
      qc.invalidateQueries({ queryKey: ['controlledInvestigations'] });
      qc.invalidateQueries({ queryKey: ['controlledInvestigationDetail', created.investigation_id] });
    },
  });

  const replayMutation = useMutation({
    mutationFn: (vars: { id: string; scope: string }) =>
      api.replayControlledInvestigation(vars.id),
    onSuccess: (rep, vars) => {
      // Store the result with the investigation and session that produced it.
      // The render gate below keeps it invisible under any other investigation
      // or account, while allowing it to reappear if the user navigates back
      // to the origin investigation in the same session.
      setReplayRes({ investigationId: vars.id, scope: vars.scope, result: rep });
      qc.invalidateQueries({ queryKey: ['controlledInvestigationReplays', vars.id] });
      qc.invalidateQueries({ queryKey: ['controlledInvestigationReport', vars.id] });
    },
  });

  const baselineConfigs = registeredConfigs.filter((c) => c.role === 'baseline');
  const effectiveBaselineId = activeBaselineId || baselineConfigs[0]?.config_id || null;

  const toggleNumber = (list: number[], val: number, setFn: (v: number[]) => void) =>
    setFn(list.includes(val) ? list.filter((x) => x !== val) : [...list, val]);
  const toggleStr = (list: string[], val: string, setFn: (v: string[]) => void) =>
    setFn(list.includes(val) ? list.filter((x) => x !== val) : [...list, val]);

  const effectChartData = useMemo(() => {
    if (!activeInv || activeInv.runs.length === 0) return null;
    const validRuns = activeInv.runs.filter((r) => r.effect_estimate != null);
    if (validRuns.length === 0) return null;
    return [
      {
        type: 'bar' as const,
        x: validRuns.map((r) => r.rep_id),
        y: validRuns.map((r) => Number(r.effect_estimate)),
        name: 'Effect Estimate (°C/yr)',
        marker: {
          color: validRuns.map((r) =>
            r.role === 'baseline'
              ? '#38bdf8'
              : r.stability_status === 'STABLE'
                ? '#0e7a42'
                : r.stability_status === 'INCONCLUSIVE'
                  ? '#b46400'
                  : '#a51c1c'
          ),
        },
      },
    ];
  }, [activeInv]);

  const handleExport = async (fmt: 'json' | 'csv' | 'markdown') => {
    if (!effectiveInvId || exportBusy) return;
    // Bind the download and its user-visible result to the investigation and
    // authenticated session that initiated it. Switching either clears local
    // state synchronously; the scope tags stop a late result from being
    // attached to the new identity.
    const targetId = effectiveInvId;
    const targetScope = queryScope;
    setExportNotice(null);
    setExportBusy({ investigationId: targetId, scope: targetScope, format: fmt });
    try {
      const fn = await api.exportControlledInvestigation(targetId, fmt);
      setExportNotice({
        investigationId: targetId,
        scope: targetScope,
        message: `Downloaded ${fn}`,
      });
    } catch (err) {
      setExportNotice({
        investigationId: targetId,
        scope: targetScope,
        message: `Export failed: ${extractFastApiErrorMessage(err)}`,
      });
    } finally {
      // The operation is finished regardless of which investigation is now
      // selected. Only clear the busy entry that belongs to this operation so
      // a concurrent export for another investigation is not disturbed.
      setExportBusy((prev) =>
        prev &&
        prev.investigationId === targetId &&
        prev.scope === targetScope &&
        prev.format === fmt
          ? null
          : prev
      );
    }
  };

  // Render only state that was produced by the currently selected investigation
  // within the current authenticated session.
  const activeReplayRes =
    replayRes &&
    replayRes.investigationId === effectiveInvId &&
    replayRes.scope === queryScope
      ? replayRes.result
      : null;
  const activeExportNotice =
    exportNotice &&
    exportNotice.investigationId === effectiveInvId &&
    exportNotice.scope === queryScope
      ? exportNotice.message
      : null;
  const activeExportBusy =
    exportBusy &&
    exportBusy.investigationId === effectiveInvId &&
    exportBusy.scope === queryScope
      ? exportBusy.format
      : null;

  return (
    <div className="max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8 space-y-6">
      {/* Header */}
      <div className="border-b border-slate-800 pb-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <div className="flex items-center space-x-2 text-xs font-mono text-cyan-400">
            <Compass className="w-4 h-4" />
            <span>RESEARCHER INVESTIGATION WORKBENCH (END-TO-END WORKFLOW)</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-white mt-0.5">
            Evidence Configuration, Repeated Analysis, Attribution &amp; Replay
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            A fixed baseline representation is compared against alternative representations under one
            locked analysis procedure, with explicit execution and scientific-status accounting.
          </p>
        </div>
        {investigations.length > 0 && (
          <select
            aria-label="Select investigation in workbench"
            value={effectiveInvId || ''}
            onChange={(e) => selectInvestigation(e.target.value || null)}
            className="min-w-0 max-w-full px-3 py-1.5 rounded bg-slate-900 border border-slate-700 text-xs font-mono text-slate-200"
          >
            {investigations.map((i) => (
              <option key={i.investigation_id} value={i.investigation_id}>
                {i.name} [{i.status}] ({i.is_synthetic ? 'SYNTHETIC' : 'EMPIRICAL'})
              </option>
            ))}
          </select>
        )}
      </div>

      <ScientificScopeDisclosure
        capabilities={representationCapabilities}
        capabilitiesLoading={capabilitiesLoading}
        capabilitiesError={capabilitiesError}
        context="workbench"
        variant="compact"
      />

      {effectiveInvId && (
        <div
          data-testid="workbench-active-investigation"
          className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-[11px] font-mono text-slate-400 flex flex-wrap items-center gap-x-3 gap-y-1"
        >
          <span className="text-slate-500 uppercase text-[10px]">Selected investigation</span>
          <strong className="text-slate-200 break-all">{effectiveInvId}</strong>
          {activeInv && (
            <>
              <span>{activeInv.name}</span>
              <StatusBadge status={activeInv.status} />
              <span className="text-slate-500">
                {activeInv.runs.length} persisted run{activeInv.runs.length === 1 ? '' : 's'}
              </span>
              <span className="text-slate-500">
                {activeInv.is_synthetic ? 'SYNTHETIC EVIDENCE' : 'EMPIRICAL EVIDENCE'}
              </span>
            </>
          )}
        </div>
      )}

      <div
        data-testid="calibration-status-banner"
        role="status"
        className="rounded-xl border border-amber-700/60 bg-amber-950/25 p-3 text-xs text-amber-200 flex items-start gap-2"
      >
        <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold font-mono">Method status: CALIBRATION_ACCEPTED.</span>{' '}
          Unconditional type-I error rate: MA(1) &theta;=+0.40 holdout 60/4000 = 1.500% &le; 1.5%
          ceiling. Results remain provisional — calibration acceptance does not constitute
          scientific validation (SCIENTIFICALLY_VALIDATED = 0).
        </div>
      </div>

      {/* Step 1 & 2: Investigation Setup & Dataset Metadata */}
      {!isAuthenticated && (
        <div
          data-testid="workbench-auth-required"
          className="rounded-xl border border-amber-700/60 bg-amber-950/25 p-4 text-xs text-amber-200 flex items-center justify-between gap-3"
        >
          <span>Session authentication is required to register configurations, generate representations, or run investigations.</span>
          {onRequestAuth && (
            <button
              type="button"
              onClick={onRequestAuth}
              className="px-3 py-1 rounded bg-amber-600/20 hover:bg-amber-600/30 border border-amber-500/40 text-amber-100 font-mono shrink-0"
            >
              Authenticate API
            </button>
          )}
        </div>
      )}

      <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-white flex items-center space-x-2">
            <Sliders className="w-4 h-4 text-cyan-400" />
            <span>1. Research Question, Dataset Selection &amp; Baseline Configuration</span>
          </h2>
          <span
            className={`px-2 py-0.5 rounded text-[11px] font-mono border ${
              isSynthetic
                ? 'border-amber-600/60 bg-amber-950/40 text-amber-300'
                : 'border-emerald-600/60 bg-emerald-950/40 text-emerald-300'
            }`}
          >
            {isSynthetic ? 'SYNTHETIC BENCHMARK MODE' : 'REAL NOAA OISST v2.1 EMPIRICAL'}
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <div className="md:col-span-2 space-y-1">
            <label htmlFor="workbench-research-question" className="font-mono text-slate-400">Research Question</label>
            <input
              id="workbench-research-question"
              type="text"
              value={researchQuestion}
              onChange={(e) => setResearchQuestion(e.target.value)}
              className="w-full px-3 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100"
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="workbench-investigation-title" className="font-mono text-slate-400">Investigation Title</label>
            <input
              id="workbench-investigation-title"
              type="text"
              value={invName}
              onChange={(e) => setInvName(e.target.value)}
              className="w-full px-3 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100"
            />
          </div>
          <div className="space-y-1">
            <label className="font-mono text-slate-400">Date Range (Empirical &gt;= 365d)</label>
            <div className="flex gap-2">
              <input
                type="date"
                aria-label="Start date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="flex-1 px-2 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100 font-mono"
              />
              <input
                type="date"
                aria-label="End date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="flex-1 px-2 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100 font-mono"
              />
            </div>
          </div>
          <div className="space-y-1">
            <label className="font-mono text-slate-400">Bounding Box (Lat/Lon °)</label>
            <div className="grid grid-cols-4 gap-1 font-mono">
              <input type="number" step="0.5" value={latMin} onChange={(e) => setLatMin(Number(e.target.value))} className="px-1.5 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100" aria-label="Minimum latitude" />
              <input type="number" step="0.5" value={latMax} onChange={(e) => setLatMax(Number(e.target.value))} className="px-1.5 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100" aria-label="Maximum latitude" />
              <input type="number" step="0.5" value={lonMin} onChange={(e) => setLonMin(Number(e.target.value))} className="px-1.5 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100" aria-label="Minimum longitude" />
              <input type="number" step="0.5" value={lonMax} onChange={(e) => setLonMax(Number(e.target.value))} className="px-1.5 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100" aria-label="Maximum longitude" />
            </div>
          </div>
          <div className="flex flex-col justify-end gap-2">
            <label className="inline-flex items-center space-x-2 font-mono text-slate-300">
              <input type="checkbox" checked={isSynthetic} onChange={(e) => setIsSynthetic(e.target.checked)} />
              <span>Use Synthetic Benchmark Dataset</span>
            </label>
            <button
              type="button"
              onClick={() => baselineMutation.mutate(identityKey)}
              disabled={baselineMutation.isPending}
              className="px-3 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-white font-medium transition disabled:opacity-40"
            >
              {baselineMutation.isPending ? 'Registering Baseline...' : 'Validate & Register Baseline'}
            </button>
          </div>
        </div>

        {datasetInfo && (
          <div className="text-[11px] font-mono text-slate-400 bg-slate-950/70 p-3 rounded border border-slate-800 space-y-1">
            <div>
              Dataset: <strong className="text-slate-200">{datasetInfo.dataset_name}</strong> | Grid: {datasetInfo.spatial_resolution}° | Ocean Area:{' '}
              {datasetInfo.effective_ocean_area_km2.toFixed(0)} km² ({datasetInfo.admitted_ocean_cells} ocean cells)
            </div>
            <div className="text-amber-300/90">
              Unsupported Note: {datasetInfo.observation_level_note}
            </div>
          </div>
        )}

        {baselineMutation.isError && baselineMutation.variables === identityKey && (
          <div role="alert" className="p-2.5 rounded border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono">
            {extractFastApiErrorMessage(baselineMutation.error)}
          </div>
        )}
      </section>

      {/* Step 3: Representation Configuration Interface */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-white flex items-center space-x-2">
            <Layers className="w-4 h-4 text-cyan-400" />
            <span>2. Multidimensional Representation Generator, Capability Guide &amp; Validation Gate</span>
          </h2>
          <span className="text-xs font-mono text-slate-400">
            Baseline: <strong className="text-cyan-300">{effectiveBaselineId || 'Register baseline first'}</strong>
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs font-mono">
          <div className="p-3 rounded bg-slate-950/70 border border-slate-800 space-y-1.5">
            <div className="text-slate-400 uppercase text-[10px]">Spatial Scales</div>
            {[0.5, 1.0, 0.1].map((res) => (
              <label key={res} className="flex items-center space-x-2 text-slate-200">
                <input
                  type="checkbox"
                  checked={spatialResChoices.includes(res)}
                  onChange={() => toggleNumber(spatialResChoices, res, setSpatialResChoices)}
                />
                <span>{res.toFixed(2)}° {res < 0.25 ? '(Invalid Upsample)' : ''}</span>
              </label>
            ))}
          </div>

          <div className="p-3 rounded bg-slate-950/70 border border-slate-800 space-y-1.5">
            <div className="text-slate-400 uppercase text-[10px]">Temporal Scales</div>
            {['weekly', 'monthly'].map((cad) => (
              <label key={cad} className="flex items-center space-x-2 text-slate-200">
                <input
                  type="checkbox"
                  checked={temporalChoices.includes(cad)}
                  onChange={() => toggleStr(temporalChoices, cad, setTemporalChoices)}
                />
                <span>{cad}</span>
              </label>
            ))}
          </div>

          <div className="p-3 rounded bg-slate-950/70 border border-slate-800 space-y-1.5">
            <div className="text-slate-400 uppercase text-[10px]">Seasonal Windows</div>
            {['JJAS', 'DJF', 'MAM', 'OND'].map((s) => (
              <label key={s} className="flex items-center space-x-2 text-slate-200">
                <input
                  type="checkbox"
                  checked={seasonChoices.includes(s)}
                  onChange={() => toggleStr(seasonChoices, s, setSeasonChoices)}
                />
                <span>{s}</span>
              </label>
            ))}
          </div>

          <div className="p-3 rounded bg-slate-950/70 border border-slate-800 space-y-1.5">
            <div className="text-slate-400 uppercase text-[10px]">Sampling Density</div>
            {[0.5, 0.25].map((d) => (
              <label key={d} className="flex items-center space-x-2 text-slate-200">
                <input
                  type="checkbox"
                  checked={samplingChoices.includes(d)}
                  onChange={() => toggleNumber(samplingChoices, d, setSamplingChoices)}
                />
                <span>{Math.round(d * 100)}% seeded</span>
              </label>
            ))}
          </div>

          <div className="p-3 rounded bg-slate-950/70 border border-slate-800 space-y-2 flex flex-col justify-between">
            <div className="space-y-1.5">
              <div className="text-slate-400 uppercase text-[10px]">Options &amp; Guardrails</div>
              <label className="flex items-center space-x-2 text-slate-200">
                <input type="checkbox" checked={include2D} onChange={(e) => setInclude2D(e.target.checked)} />
                <span>2D Interactions</span>
              </label>
              <label className="flex items-center space-x-2 text-amber-300">
                <input type="checkbox" checked={testDepthOnOisst} onChange={(e) => setTestDepthOnOisst(e.target.checked)} />
                <span>Test Depth Guard</span>
              </label>
            </div>
            <button
              type="button"
              disabled={!effectiveBaselineId || generateMutation.isPending}
              onClick={() => generateMutation.mutate(identityKey)}
              className="px-3 py-1.5 rounded bg-cyan-600 hover:bg-cyan-500 text-white font-sans font-medium transition disabled:opacity-40"
            >
              {generateMutation.isPending ? 'Generating...' : 'Generate & Validate'}
            </button>
          </div>
        </div>

        <RepresentationCapabilityGuide
          capabilities={representationCapabilities}
          isLoading={capabilitiesLoading}
          error={capabilitiesError}
        />

        {genSummary && (
          <GenerationSummaryPanel
            summary={genSummary}
            baselineConfig={findRegisteredConfig(
              registeredConfigs,
              genSummary.baseline_config_id,
            )}
          />
        )}

        {/* Step 4 Launch Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-800 text-xs font-mono">
          <div className="flex flex-wrap items-center gap-3 text-slate-300">
            <span>Selected Executable Alternatives (pending launch): <strong>{selectedAltIds.length}</strong></span>
            <select
              value={execMode}
              onChange={(e) => setExecMode(e.target.value as 'sequential' | 'parallel')}
              className="px-2 py-1 rounded bg-slate-950 border border-slate-700"
            >
              <option value="sequential">sequential</option>
              <option value="parallel">parallel</option>
            </select>
            <label className="flex items-center space-x-1">
              <span>Workers:</span>
              <input
                type="number"
                min={1}
                max={4}
                value={maxWorkers}
                onChange={(e) => setMaxWorkers(Math.max(1, Math.min(4, Number(e.target.value) || 1)))}
                className="w-12 px-1.5 py-0.5 rounded bg-slate-950 border border-slate-700"
              />
            </label>
          </div>
          <button
            type="button"
            disabled={!effectiveBaselineId || selectedAltIds.length === 0 || launchMutation.isPending}
            onClick={() => launchMutation.mutate(identityKey)}
            className="inline-flex items-center space-x-1.5 px-4 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-sans font-medium transition disabled:opacity-40"
          >
            <Play className="w-3.5 h-3.5" />
            <span>{launchMutation.isPending ? 'Launching...' : 'Execute Controlled Investigation'}</span>
          </button>
        </div>

        {((generateMutation.isError && generateMutation.variables === identityKey) ||
          (launchMutation.isError && launchMutation.variables === identityKey)) && (
          <div role="alert" className="p-2.5 rounded border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono">
            {extractFastApiErrorMessage(
              generateMutation.isError && generateMutation.variables === identityKey
                ? generateMutation.error
                : launchMutation.error
            )}
          </div>
        )}
      </section>

      {/* Active investigation: summary -> baseline -> alternatives -> stability -> telemetry -> replay */}
      {isAuthenticated && (investigationsLoading || activeInvLoading) && !activeInv && (
        <div
          data-testid="workbench-investigation-loading"
          role="status"
          className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-xs font-mono text-slate-400 flex items-center gap-2"
        >
          <RefreshCw className="w-4 h-4 text-cyan-400 animate-spin shrink-0" />
          <span>Loading persisted investigation evidence, baseline reference, and replay history…</span>
        </div>
      )}

      {isAuthenticated && (investigationsError || activeInvError) && (
        <div
          data-testid="workbench-investigation-error"
          role="alert"
          className="rounded-xl border border-rose-800 bg-rose-950/30 p-4 text-xs font-mono text-rose-200 space-y-3"
        >
          <div>
            {activeInvErrorStatus === 404 && selectedInvId ? (
              <>
                Investigation <strong className="break-all">{selectedInvId}</strong> was not found in
                the persisted store. The saved link or previous selection is stale.
              </>
            ) : (
              <>Could not load investigation data: {extractFastApiErrorMessage(activeInvError || investigationsError)}</>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => {
                void refetchInvestigations();
                void refetchActiveInv();
                void refetchStabilityProfile();
                void refetchReportPreview();
                void refetchReplayHistory();
              }}
              className="inline-flex items-center space-x-1.5 px-3 py-1 rounded bg-rose-900/50 hover:bg-rose-800/60 border border-rose-700"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Retry Loading Investigation</span>
            </button>
            {activeInvErrorStatus === 404 && investigations.length > 0 && (
              <button
                type="button"
                onClick={() => selectInvestigation(investigations[0].investigation_id, { replace: true })}
                className="px-3 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200"
              >
                Open latest investigation
              </button>
            )}
          </div>
        </div>
      )}

      {isAuthenticated &&
        !investigationsLoading &&
        !activeInvLoading &&
        !investigationsError &&
        !activeInvError &&
        investigations.length === 0 && (
          <div
            data-testid="workbench-investigations-empty"
            className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-xs text-slate-400"
          >
            No controlled investigations are recorded yet. Register a baseline, generate and
            select alternatives above, then execute a controlled investigation to populate the
            scientific summary, baseline reference, and comparison evidence.
          </div>
        )}

      {activeInv && ACTIVE_INV.has(activeInv.status) && (
        <div
          data-testid="workbench-execution-in-progress"
          role="status"
          className="rounded-xl border border-blue-800/60 bg-blue-950/20 p-3 text-xs font-mono text-blue-100 flex flex-wrap items-center gap-x-3 gap-y-1"
        >
          <RefreshCw className="w-4 h-4 text-blue-300 animate-spin shrink-0" />
          <span>
            Investigation executing: <strong>{activeInv.status}</strong> ·{' '}
            {activeInv.progress.completed_runs}/{activeInv.progress.total_runs} runs completed
          </span>
          <span className="text-blue-300/80">
            Evidence updates automatically. Stability profile and report export become available
            when execution reaches a terminal state.
          </span>
        </div>
      )}

      {activeInv && (
        <div className="space-y-6">
          <InvestigationSummary
            investigation={activeInv}
            registeredConfigs={registeredConfigs}
            stabilityProfile={stabilityProfile}
            generationSummary={genSummary}
          />

          <InvestigationLineagePanel
            investigation={activeInv}
            stabilityProfile={stabilityProfile}
            replayHistory={replayHistory}
          />

          <BaselineSummary
            investigation={activeInv}
            registeredConfigs={registeredConfigs}
            stabilityProfile={stabilityProfile}
          />

          <AlternativeComparisonPanel
            investigation={activeInv}
            registeredConfigs={registeredConfigs}
            stabilityProfile={stabilityProfile}
          />

          {/* Multidimensional Stability Matrix + Attribution */}
          {stabilityProfile && (
            <section data-testid="workbench-stability-profile" className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4">
              <h2 className="text-sm font-semibold text-white">6. Multidimensional Stability Profile &amp; Non-Causal Attribution</h2>
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2 text-xs font-mono">
                {Object.values(stabilityProfile.dimension_profiles).map((dp) => (
                  <div key={dp.dimension} className={`p-3 rounded-lg border ${LEVEL_STYLES[dp.rating] || LEVEL_STYLES.NOT_ASSESSED}`}>
                    <div className="text-[10px] opacity-80">{dp.display_label}</div>
                    <div className="font-bold text-sm mt-1">{dp.rating}</div>
                    <div className="text-[10px] opacity-75 mt-1">n={dp.valid_count}/{dp.tested_count}</div>
                  </div>
                ))}
              </div>
              <div
                data-testid="workbench-status-interpretation"
                className="p-3 rounded border border-slate-800 bg-slate-950/70 text-xs space-y-2"
              >
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 font-mono text-[11px] text-slate-400">
                  <span>Tested: <strong className="text-slate-200">{stabilityProfile.tested_configurations_count}</strong></span>
                  <span>Valid: <strong className="text-slate-200">{stabilityProfile.valid_comparisons_count}</strong></span>
                  <span>INCONCLUSIVE: <strong className="text-purple-300">{stabilityProfile.inconclusive_count}</strong></span>
                  <span>UNSUPPORTED: <strong className="text-orange-300">{stabilityProfile.unsupported_count}</strong></span>
                  <span>FAILED/INELIGIBLE: <strong className="text-rose-300">{stabilityProfile.failed_or_ineligible_count}</strong></span>
                </div>
                {stabilityProfile.overall_status_explanation && (
                  <p className="text-slate-200">{stabilityProfile.overall_status_explanation}</p>
                )}
                <p className="text-[11px] text-slate-400">
                  Run outcome is execution status, not a stability verdict. The baseline{' '}
                  <code className="text-slate-300">BASELINE_REFERENCE</code> is the reference finding and is not a comparison.
                </p>
                {stabilityProfile.warnings.length > 0 && (
                  <div className="text-[11px] text-amber-200/90">
                    <div className="font-semibold uppercase text-[10px] text-amber-300">Warnings</div>
                    <ul className="list-disc list-inside space-y-0.5 max-h-32 overflow-y-auto">
                      {stabilityProfile.warnings.map((w, idx) => (
                        <li key={`warn-${idx}`}>{w}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {stabilityProfile.scope_limitations.length > 0 && (
                  <details className="text-[11px] text-slate-400">
                    <summary className="cursor-pointer text-slate-300">
                      Scope limitations ({stabilityProfile.scope_limitations.length})
                    </summary>
                    <ul className="list-disc list-inside space-y-0.5 mt-1 max-h-32 overflow-y-auto">
                      {stabilityProfile.scope_limitations.map((lim, idx) => (
                        <li key={`lim-${idx}`}>{lim}</li>
                      ))}
                    </ul>
                  </details>
                )}
              </div>
              <div className="p-3 rounded border border-slate-800 bg-slate-950/70 text-xs space-y-1">
                <div className="font-mono text-cyan-300">
                  Attribution Mode: {stabilityProfile.attribution.attribution_mode} | Interaction Detected:{' '}
                  {stabilityProfile.interaction_detected ? 'YES' : 'NO'}
                </div>
                <p className="text-slate-200">{stabilityProfile.attribution.overall_statement}</p>
                <p className="text-[11px] text-slate-400 italic">{stabilityProfile.attribution.causal_caveat}</p>
              </div>
            </section>
          )}

          {/* Section 7: Execution Telemetry & Inspectable Runs */}
          <section
            data-testid="workbench-execution-telemetry"
            aria-labelledby="execution-telemetry-heading"
            className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4"
          >
            <div>
              <div className="text-[10px] font-mono uppercase tracking-wider text-cyan-400">
                Execution record
              </div>
              <h2 id="execution-telemetry-heading" className="text-sm font-semibold text-white mt-0.5">
                7. Execution Telemetry &amp; Inspectable Runs
              </h2>
              <p className="text-[11px] text-slate-400 mt-1">
                Run outcomes record whether execution completed. They are not the scientific
                finding status shown in the summaries above.
              </p>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs font-mono">
              <div className="p-3 rounded-lg border border-slate-800 bg-slate-900/40">
                <div className="text-slate-400">EXECUTION STATUS</div>
                <div className="text-white font-bold mt-1">{activeInv.status}</div>
              </div>
              <div className="p-3 rounded-lg border border-slate-800 bg-slate-900/40">
                <div className="text-slate-400">COMPLETED / TOTAL RUNS</div>
                <div className="text-cyan-300 font-bold mt-1">
                  {activeInv.progress.completed_runs} / {activeInv.progress.total_runs}
                </div>
              </div>
              <div className="p-3 rounded-lg border border-slate-800 bg-slate-900/40">
                <div className="text-slate-400">SUCCESS / INCONCLUSIVE</div>
                <div className="text-emerald-300 font-bold mt-1">
                  {activeInv.progress.succeeded_runs} / {activeInv.progress.inconclusive_runs}
                </div>
                <div className="text-[10px] text-slate-500 mt-0.5">execution outcomes</div>
              </div>
              <div className="p-3 rounded-lg border border-slate-800 bg-slate-900/40">
                <div className="text-slate-400">FAILED / UNSUPPORTED</div>
                <div className="text-rose-300 font-bold mt-1">
                  {activeInv.progress.failed_runs + activeInv.progress.invalid_config_runs} / {activeInv.progress.unsupported_runs}
                </div>
                <div className="text-[10px] text-slate-500 mt-0.5">execution outcomes</div>
              </div>
              <div className="p-3 rounded-lg border border-slate-800 bg-slate-900/40">
                <div className="text-slate-400">OVERALL FINDING STATUS</div>
                <div className="text-white font-bold mt-1">
                  {stabilityProfile?.overall_finding_status || activeInv.overall_stability || 'UNAVAILABLE'}
                </div>
                <div className="text-[10px] text-slate-500 mt-0.5">scientific status</div>
              </div>
              <div className="p-3 rounded-lg border border-slate-800 bg-slate-900/40">
                <div className="text-slate-400">RUNTIME</div>
                <div className="text-slate-200 font-bold mt-1">
                  {activeInv.duration_seconds != null ? `${activeInv.duration_seconds.toFixed(2)}s` : `${activeInv.progress.total_duration_ms.toFixed(0)}ms`}
                </div>
              </div>
            </div>

            {/* Effect-Size Plotly Chart + Inspectable Run Comparison Table */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            {effectChartData && (
              <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
                <h3 className="text-xs font-mono text-slate-400 uppercase mb-2">Effect Size Across Configurations</h3>
                <PlotlyChart
                  data={effectChartData}
                  layout={{
                    height: 260,
                    paper_bgcolor: 'transparent',
                    plot_bgcolor: '#0f172a',
                    yaxis: { title: { text: 'Trend (°C/yr)' }, gridcolor: '#1e293b', linecolor: '#334155', tickcolor: '#475569', color: '#94a3b8' },
                    xaxis: { gridcolor: '#1e293b', linecolor: '#334155', tickcolor: '#475569', color: '#94a3b8' },
                  }}
                  config={{ displayModeBar: true, responsive: true, displaylogo: false }}
                />
              </div>
            )}

            <div className={`${effectChartData ? 'lg:col-span-2' : 'lg:col-span-3'} rounded-xl border border-slate-800 bg-slate-900/50 p-4 space-y-3`}>
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-mono text-slate-400 uppercase">Repeated Analysis Runs &amp; Evidence Inspector</h3>
                <span className="text-[11px] font-mono text-slate-500">Click Inspect to view provenance</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead className="bg-slate-950/80 text-slate-400 text-[10px] uppercase border-b border-slate-800">
                    <tr>
                      <th className="py-2 px-2">Rep</th>
                      <th className="py-2 px-2">Outcome</th>
                      <th className="py-2 px-2">Stability</th>
                      <th className="py-2 px-2">Effect</th>
                      <th className="py-2 px-2">Delta</th>
                      <th className="py-2 px-2">Inspect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 text-slate-300">
                    {activeInv.runs.map((r) => (
                      <tr key={r.run_id} className="hover:bg-slate-800/20">
                        <td className="py-2 px-2">{r.rep_id}</td>
                        <td className="py-2 px-2">{r.outcome_status}</td>
                        <td className="py-2 px-2">
                          {r.stability_status === 'BASELINE_REFERENCE' ? (
                            <span title="Reference run; not a stability verdict">
                              BASELINE_REFERENCE <span className="text-slate-500">(reference)</span>
                            </span>
                          ) : (
                            r.stability_status || '—'
                          )}
                        </td>
                        <td className="py-2 px-2">{r.effect_estimate != null ? r.effect_estimate.toFixed(4) : '—'}</td>
                        <td className="py-2 px-2">{r.delta_trend != null ? r.delta_trend.toFixed(4) : '—'}</td>
                        <td className="py-2 px-2">
                          <button
                            type="button"
                            onClick={() => setInspectedRun(r)}
                            className="inline-flex items-center space-x-1 px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-cyan-300"
                          >
                            <Eye className="w-3 h-3" />
                            <span>Inspect</span>
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            </div>
          </section>

          {/* Phase 6: Deep Evidence Inspection Drawer */}
          {inspectedRun && (
            <EvidenceInspector
              investigation={activeInv}
              run={inspectedRun}
              registeredConfigs={registeredConfigs}
              stabilityProfile={stabilityProfile}
              replayHistory={replayHistory}
              onClose={() => setInspectedRun(null)}
            />
          )}

          {/* Phase 7 & 8: Replay Verification & Multi-Format Research Report Export */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-sm font-semibold text-white flex items-center space-x-2">
                <ShieldCheck className="w-4 h-4 text-emerald-400" />
                <span>8. Investigation Replay &amp; Research Report Export</span>
              </h2>
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <button
                  type="button"
                  disabled={!isInvTerminal || replayMutation.isPending}
                  onClick={() =>
                    replayMutation.mutate({ id: activeInv.investigation_id, scope: queryScope })
                  }
                  className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 disabled:opacity-40"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  <span>
                    {replayMutation.isPending &&
                    replayMutation.variables?.id === effectiveInvId &&
                    replayMutation.variables?.scope === queryScope
                      ? 'Replaying...'
                      : 'Verify Deterministic Replay'}
                  </span>
                </button>
                <button
                  type="button"
                  disabled={!isInvTerminal || activeExportBusy !== null}
                  onClick={() => void handleExport('json')}
                  className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded bg-blue-950/60 hover:bg-blue-900/60 border border-blue-800 text-blue-200 disabled:opacity-40"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>{activeExportBusy === 'json' ? 'Exporting…' : 'Export JSON'}</span>
                </button>
                <button
                  type="button"
                  disabled={!isInvTerminal || activeExportBusy !== null}
                  onClick={() => void handleExport('csv')}
                  className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded bg-blue-950/60 hover:bg-blue-900/60 border border-blue-800 text-blue-200 disabled:opacity-40"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>{activeExportBusy === 'csv' ? 'Exporting…' : 'Export CSV'}</span>
                </button>
                <button
                  type="button"
                  disabled={!isInvTerminal || activeExportBusy !== null}
                  onClick={() => void handleExport('markdown')}
                  className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded bg-blue-950/60 hover:bg-blue-900/60 border border-blue-800 text-blue-200 disabled:opacity-40"
                >
                  <FileText className="w-3.5 h-3.5" />
                  <span>{activeExportBusy === 'markdown' ? 'Exporting…' : 'Export Markdown'}</span>
                </button>
              </div>
            </div>

            <div className="text-[11px] font-mono text-slate-400 space-y-1">
              <p data-testid="replay-original-investigation">
                Original investigation: <strong className="text-slate-200">{activeInv.investigation_id}</strong>{' '}
                · {activeInv.runs.length} persisted run{activeInv.runs.length === 1 ? '' : 's'} ·{' '}
                {activeInv.alternative_config_ids.length} alternative configuration
                {activeInv.alternative_config_ids.length === 1 ? '' : 's'}
              </p>
              <p data-testid="replay-scope-note">
                A replay re-executes the persisted investigation to verify numerical and lineage
                parity. It does not create a new investigation, finding, or classification. A
                returned endpoint status alone is not a reproducibility claim.
              </p>
            </div>

            {activeReplayRes && (
              <div
                data-testid="replay-tier-banner"
                className={`p-3 rounded border text-xs font-mono space-y-2 ${
                  activeReplayRes.replay_tier === 'EXACT_REPLAY' && activeReplayRes.replay_verified
                    ? 'border-emerald-700/60 bg-emerald-950/25 text-emerald-200'
                    : activeReplayRes.replay_tier === 'COMPATIBLE_REPLAY'
                      ? 'border-amber-700/60 bg-amber-950/25 text-amber-200'
                      : 'border-rose-700/60 bg-rose-950/25 text-rose-200'
                }`}
              >
                <div className="flex flex-wrap items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 shrink-0" />
                  <span>
                    Replay Tier: <strong>{activeReplayRes.replay_tier}</strong> | replay_id=
                    {activeReplayRes.replay_id ?? 'not recorded'} | max_abs_diff={activeReplayRes.max_abs_diff} |
                    baseline={String(activeReplayRes.baseline_parity_verified)} | runs=
                    {String(activeReplayRes.run_parity_verified)} | classification=
                    {String(activeReplayRes.classification_parity_verified)} | lineage=
                    {String(activeReplayRes.lineage_hash_verified)}
                    {activeReplayRes.unavailability_reason
                      ? ` | Reason: ${activeReplayRes.unavailability_reason}`
                      : ''}
                  </span>
                </div>
                <details open>
                  <summary className="cursor-pointer text-[10px] uppercase tracking-wide">
                    Replay verification details
                  </summary>
                  <div className="mt-2">
                    <ReplayVerificationDetails replay={activeReplayRes} />
                  </div>
                </details>
              </div>
            )}

            {replayMutation.isError &&
              replayMutation.variables?.id === effectiveInvId &&
              replayMutation.variables?.scope === queryScope && (
              <div role="alert" className="p-2.5 rounded border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono">
                Replay failed: {extractFastApiErrorMessage(replayMutation.error)}
              </div>
            )}

            {replayHistory.length > 0 && (
              <div
                data-testid="workbench-replay-history"
                className="p-3 rounded border border-slate-800 bg-slate-950/60 space-y-1.5 text-xs font-mono"
              >
                <div className="text-slate-400 text-[10px] uppercase">
                  Persisted Replay Verification History ({replayHistory.length})
                </div>
                <div className="space-y-1">
                  {replayHistory.map((item, idx) => (
                    <details
                      key={`${item.replay_id ?? item.verified_at_utc}-${idx}`}
                      className="border-t border-slate-800/60 pt-1 first:border-t-0 first:pt-0"
                    >
                      <summary className="cursor-pointer flex flex-wrap items-center justify-between gap-2 text-slate-300">
                        <span className="min-w-0 break-words">
                          <strong className={item.replay_verified ? 'text-emerald-300' : 'text-amber-300'}>
                            {item.replay_tier}
                          </strong>{' '}
                          | replay_id={item.replay_id ?? 'not recorded'} | verified=
                          {String(item.replay_verified)} | max_abs_diff={item.max_abs_diff}
                        </span>
                        <span className="text-slate-500 text-[10px]">{item.verified_at_utc}</span>
                      </summary>
                      <div className="mt-2 pb-1">
                        <ReplayVerificationDetails replay={item} />
                      </div>
                    </details>
                  ))}
                </div>
              </div>
            )}

            {isInvTerminal && replayHistory.length === 0 && (
              <div
                data-testid="replay-not-verified"
                className="p-2.5 rounded border border-amber-800/60 bg-amber-950/20 text-amber-200 text-xs font-mono"
              >
                No replay verification has been recorded for this investigation. Exact
                reproducibility has not been established. Run the replay verification before
                describing the investigation as reproducible.
              </div>
            )}

            {(stabilityProfileError || reportPreviewError || replayHistoryError) && (
              <div role="alert" className="p-2.5 rounded border border-amber-800 bg-amber-950/30 text-amber-200 text-xs font-mono flex flex-wrap items-center justify-between gap-2">
                <span>
                  {extractFastApiErrorMessage(
                    stabilityProfileError || reportPreviewError || replayHistoryError
                  )}
                </span>
                <button
                  type="button"
                  onClick={() => {
                    void refetchStabilityProfile();
                    void refetchReportPreview();
                    void refetchReplayHistory();
                  }}
                  className="inline-flex items-center space-x-1 px-2 py-0.5 rounded bg-amber-900/40 hover:bg-amber-900/60 border border-amber-700 text-amber-100"
                >
                  <RefreshCw className="w-3 h-3" />
                  <span>Retry</span>
                </button>
              </div>
            )}

            {activeExportNotice && (
              <div
                role="status"
                data-testid="workbench-export-notice"
                className="text-xs font-mono text-cyan-300"
              >
                {activeExportNotice}
              </div>
            )}

            {isInvTerminal && (
              <div
                data-testid="report-traceability-summary"
                className="p-3 rounded border border-slate-800 bg-slate-950/60 text-[11px] font-mono text-slate-300 space-y-1"
              >
                <div className="text-[10px] uppercase tracking-wide text-slate-400">
                  Report package traceability
                </div>
                <p>
                  Investigation: <strong className="text-slate-200">{activeInv.investigation_id}</strong>{' '}
                  · Evidence origin:{' '}
                  <strong className="text-slate-200">
                    {reportPreview?.evidence_origin ??
                      (activeInv.is_synthetic ? 'SYNTHETIC_BENCHMARK' : 'REAL_NOAA_OISST_EMPIRICAL')}
                  </strong>
                </p>
                <p>
                  JSON export contains the 11-section report with run records, baseline findings,
                  lineage hashes and replay provenance. CSV export contains per-run identifiers,
                  configuration and transformation references, dataset/lineage hashes and replay
                  outcome. Markdown export contains the human-readable report with the provenance
                  and replay section.
                </p>
                <p className="text-slate-400">
                  Exports preserve execution outcomes separately from scientific classifications
                  and label synthetic evidence. Missing values are exported as absent rather than
                  inferred.
                </p>
              </div>
            )}

            {reportPreview && (
              <pre
                data-testid="report-preview"
                className="p-3 rounded bg-slate-950/80 border border-slate-800 text-[11px] font-mono text-slate-300 overflow-x-auto max-h-64 whitespace-pre-wrap"
              >
                {reportPreview.markdown}
              </pre>
            )}
          </section>
        </div>
      )}
    </div>
  );
};
