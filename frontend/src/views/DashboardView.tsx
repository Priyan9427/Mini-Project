import React from 'react';
import { 
  Play, 
  Layers, 
  Calendar, 
  MapPin, 
  BarChart3, 
  CheckCircle2, 
  XCircle, 
  Clock, 
  ArrowRight,
  HelpCircle
} from 'lucide-react';
import type { ExperimentSummary, RepresentationCapabilities, RepresentationInfo, WorkspaceSummary } from '../api/client';
import { extractFastApiErrorMessage } from '../api/client';
import type { ActiveTab } from '../components/Navigation';
import { WorkflowStepBanner } from '../components/WorkflowStepBanner';
import { DataStatePanel, classifyRequestFailure } from '../components/DataStatePanel';
import { ScientificScopeDisclosure } from '../components/ScientificScopeDisclosure';
import { StabilityCategorySummary } from '../components/StabilityCategorySummary';
import { RsiSourceLabel } from '../components/RsiSourceLabel';
import { summarizeCapabilities } from '../utils/scientificGovernance';
import type { WorkflowStep } from '../components/navigationState';
import { RsiMeter } from '../components/RsiMeter';

interface DashboardViewProps {
  onQuickLaunch: (useFastSynthetic: boolean) => void;
  isLaunching: boolean;
  recentExperiments: ExperimentSummary[];
  onSelectExperiment: (id: string, tab?: 'monitor' | 'stability' | 'representations' | 'reports' | 'interpretation') => void;
  representations: RepresentationInfo[];
  onNavigate: (tab: ActiveTab) => void;
  workspaceSummary?: WorkspaceSummary | null;
  activeStep?: WorkflowStep | null;
  onNavigateStep?: (step: WorkflowStep) => void;
  /** Session state owned by App; protected data must never render without it. */
  isAuthenticated?: boolean;
  onRequestAuth?: () => void;
  experimentsLoading?: boolean;
  experimentsError?: unknown;
  onRetryExperiments?: () => void;
  workspaceSummaryLoading?: boolean;
  workspaceSummaryError?: unknown;
  onRetryWorkspaceSummary?: () => void;
  capabilities?: RepresentationCapabilities | null;
  capabilitiesLoading?: boolean;
  capabilitiesError?: unknown;
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  onQuickLaunch,
  isLaunching,
  recentExperiments,
  onSelectExperiment,
  representations,
  onNavigate,
  workspaceSummary = null,
  activeStep = null,
  onNavigateStep,
  isAuthenticated = false,
  onRequestAuth,
  experimentsLoading = false,
  experimentsError = null,
  onRetryExperiments,
  workspaceSummaryLoading = false,
  workspaceSummaryError = null,
  onRetryWorkspaceSummary,
  capabilities = null,
  capabilitiesLoading = false,
  capabilitiesError = null,
}) => {
  const dsSum = workspaceSummary?.dataset;
  const expSum = workspaceSummary?.experiments;
  const sciSum = workspaceSummary?.latest_scientific;
  const capabilitySummary = summarizeCapabilities(
    capabilities?.canonical_dimensions,
    capabilities?.dimensions,
  );
  const categoryCounts = sciSum
    ? {
        stable_count: sciSum.stable_count ?? null,
        unstable_count: sciSum.unstable_count ?? null,
        inconclusive_count: sciSum.inconclusive_count ?? null,
        reversal_count: sciSum.reversal_count ?? null,
        unsupported_count: sciSum.unsupported_count ?? null,
        missing_or_ineligible_count: sciSum.missing_or_ineligible_count ?? null,
      }
    : null;
  const gridHasLiveDataset = Boolean(dsSum);
  const gridSourceChip = (live: boolean) =>
    live
      ? 'border-emerald-700/60 bg-emerald-950/40 text-emerald-300'
      : 'border-slate-600/70 bg-slate-800/70 text-slate-300';
  return (
    <div className="space-y-8 max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8">
      <WorkflowStepBanner activeStep={activeStep} onNavigateStep={onNavigateStep} />

      <ScientificScopeDisclosure
        capabilities={capabilities}
        capabilitiesLoading={capabilitiesLoading}
        capabilitiesError={capabilitiesError}
        context="dashboard"
      />

      {Boolean(isAuthenticated && workspaceSummaryError && workspaceSummary) && (
        <DataStatePanel
          compact
          state={classifyRequestFailure(workspaceSummaryError)}
          title="Workspace summary refresh failed; showing the last successful response."
          detail={extractFastApiErrorMessage(workspaceSummaryError)}
          onRetry={onRetryWorkspaceSummary}
          testId="dashboard-workspace-stale"
        />
      )}

      {Boolean(isAuthenticated && experimentsError && recentExperiments.length > 0) && (
        <DataStatePanel
          compact
          state={classifyRequestFailure(experimentsError)}
          title="Experiment record refresh failed; showing the last successful response."
          detail={extractFastApiErrorMessage(experimentsError)}
          onRetry={onRetryExperiments}
          testId="dashboard-experiments-stale"
        />
      )}
      {/* KPI Stat Cards — only shown after authentication when data is available */}
      {isAuthenticated && (expSum || workspaceSummaryLoading) && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {/* Total Experiments */}
          <div className="rounded-xl border border-slate-700 bg-slate-900/70 p-4 flex items-center space-x-3 hover:border-slate-600 transition">
            <div className="shrink-0 p-2 rounded-lg bg-slate-800">
              <svg className="w-5 h-5 text-blue-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" />
              </svg>
            </div>
            <div className="min-w-0">
              <p className="text-[10px] font-mono text-slate-500 uppercase">Total Experiments</p>
              <p className="text-2xl font-bold text-white leading-none mt-0.5">
                {workspaceSummaryLoading && !expSum ? '…' : expSum?.total ?? '—'}
              </p>
            </div>
            <div className="ml-auto w-1 self-stretch rounded-full bg-blue-500 shrink-0" />
          </div>

          {/* Stable */}
          <div className="rounded-xl border border-emerald-800/50 bg-slate-900/70 p-4 flex items-center space-x-3 hover:border-emerald-700/60 transition">
            <div className="shrink-0 p-2 rounded-lg bg-emerald-950/60">
              <svg className="w-5 h-5 text-emerald-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <div className="min-w-0">
              <p className="text-[10px] font-mono text-slate-500 uppercase">Stable</p>
              <p className="text-2xl font-bold text-emerald-400 leading-none mt-0.5">
                {workspaceSummaryLoading && !sciSum ? '…' : sciSum?.stable_count ?? '—'}
              </p>
            </div>
            <div className="ml-auto w-1 self-stretch rounded-full bg-emerald-500 shrink-0" />
          </div>

          {/* Inconclusive */}
          <div className="rounded-xl border border-amber-800/50 bg-slate-900/70 p-4 flex items-center space-x-3 hover:border-amber-700/60 transition">
            <div className="shrink-0 p-2 rounded-lg bg-amber-950/60">
              <svg className="w-5 h-5 text-amber-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
            </div>
            <div className="min-w-0">
              <p className="text-[10px] font-mono text-slate-500 uppercase">Inconclusive</p>
              <p className="text-2xl font-bold text-amber-400 leading-none mt-0.5">
                {workspaceSummaryLoading && !sciSum ? '…' : sciSum?.inconclusive_count ?? '—'}
              </p>
            </div>
            <div className="ml-auto w-1 self-stretch rounded-full bg-amber-400 shrink-0" />
          </div>

          {/* Unstable */}
          <div className="rounded-xl border border-rose-800/50 bg-slate-900/70 p-4 flex items-center space-x-3 hover:border-rose-700/60 transition">
            <div className="shrink-0 p-2 rounded-lg bg-rose-950/60">
              <svg className="w-5 h-5 text-rose-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </div>
            <div className="min-w-0">
              <p className="text-[10px] font-mono text-slate-500 uppercase">Unstable</p>
              <p className="text-2xl font-bold text-rose-400 leading-none mt-0.5">
                {workspaceSummaryLoading && !sciSum ? '…' : sciSum?.unstable_count ?? '—'}
              </p>
            </div>
            <div className="ml-auto w-1 self-stretch rounded-full bg-rose-500 shrink-0" />
          </div>
        </div>
      )}

      {/* Hero / Mission Banner */}
      <div
        className={`relative overflow-hidden rounded-xl border bg-gradient-to-r from-slate-900 via-slate-900/90 to-blue-950/40 p-6 sm:p-8 shadow-xl ${
          activeStep === 1 ? 'border-blue-500/70 ring-2 ring-blue-500/40' : 'border-slate-800'
        }`}
      >
        <div className="relative z-10 max-w-3xl space-y-4">
          <div className="inline-flex items-center space-x-2 px-2.5 py-1 rounded-full bg-blue-500/10 border border-blue-500/30 text-blue-400 text-xs font-mono font-medium">
            <span>NOAA OISST v2.1 AVHRR Daily</span>
            <span>•</span>
            <span>Bay of Bengal Pilot</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-white">
            Representation-Aware Finding Stability Platform
          </h1>
          <p className="text-sm sm:text-base text-slate-300 leading-relaxed">
            Determine whether an oceanographic warming trend remains empirically stable when identical 
            satellite evidence is represented across alternative spatial and temporal scales. 
            OceanX tests stability via representation-aware uncertainty inference (paired Moving Block Bootstrap for same-cadence grids; Method A independent SE across temporal cadences) and Two One-Sided Tests (TOST) against 
            a strict Practical Equivalence Threshold (&plusmn;0.010 &deg;C/year).
          </p>
          <div className="pt-2 flex flex-wrap items-center gap-3">
            <button
              onClick={() => onQuickLaunch(true)}
              disabled={isLaunching}
              className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 active:bg-emerald-700 text-white font-medium text-xs sm:text-sm shadow-md transition disabled:opacity-50 disabled:cursor-not-allowed"
              title="Runs deterministic synthetic simulation with full coverage for rapid validation"
            >
              <Play className="w-4 h-4 fill-current" />
              <span>{isLaunching ? 'Submitting...' : 'Run Synthetic Benchmark'}</span>
            </button>
            <button
              onClick={() => onQuickLaunch(false)}
              disabled={isLaunching}
              className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-500 active:bg-blue-700 text-white font-medium text-xs sm:text-sm shadow-md transition disabled:opacity-50 disabled:cursor-not-allowed"
              title="Runs 5-year pilot on genuine NOAA OISST NetCDF observations (requires local cached data)"
            >
              <Play className="w-4 h-4 fill-current" />
              <span>{isLaunching ? 'Submitting...' : 'Run Observational NOAA Experiment'}</span>
            </button>
            <button
              onClick={() => onNavigate('configure')}
              className="inline-flex items-center space-x-2 px-4 py-2.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 font-medium text-xs sm:text-sm transition"
            >
              <span>Custom Configuration</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Research Demonstration Showcase Card */}
      <div
        data-testid="research-demonstration-card"
        className="rounded-xl border border-blue-500/40 bg-gradient-to-r from-blue-950/40 via-slate-900 to-indigo-950/30 p-5 sm:p-6 shadow-lg space-y-4"
      >
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-center space-x-2">
            <span className="px-2 py-0.5 rounded-full bg-blue-500/20 text-blue-300 border border-blue-400/40 text-[11px] font-mono font-bold">
              SCIENTIFIC RESEARCH DEMONSTRATION
            </span>
            <span className="text-xs font-mono text-slate-400">
              {sciSum ? `Latest completed experiment: ${sciSum.experiment_id}` : 'Workflow Protocol Overview'}
            </span>
          </div>
          <span
            className={`px-2.5 py-1 rounded border font-mono text-xs font-bold self-start sm:self-auto ${
              dsSum?.is_complete_archive
                ? 'bg-emerald-950/80 border-emerald-700/60 text-emerald-300'
                : 'bg-amber-950/80 border-amber-700/60 text-amber-300'
            }`}
          >
            {dsSum
              ? `${dsSum.is_complete_archive ? 'VERIFIED ARCHIVE' : 'PARTIAL COVERAGE'} (${dsSum.unique_available_valid_dates.toLocaleString()} / ${dsSum.total_expected_days.toLocaleString()} DAYS)`
              : 'AUTHENTICATE SESSION FOR LIVE ARCHIVE COUNTS'}
          </span>
        </div>

        <div className="space-y-1">
          <h2 className="text-lg sm:text-xl font-bold text-white tracking-tight">
            {sciSum ? sciSum.experiment_name : 'Bay of Bengal Warming & Representation Stability Workflow'}
          </h2>
          {sciSum ? (
            <p className="text-xs sm:text-sm text-slate-300 leading-relaxed">
              Live workspace evaluation across controlled representations (REP_0 through REP_4): baseline linear trend{' '}
              <strong className="text-blue-300">
                {sciSum.baseline_trend != null
                  ? `${sciSum.baseline_trend >= 0 ? '+' : ''}${sciSum.baseline_trend.toFixed(5)} °C/yr`
                  : 'Not available'}
              </strong>
              {sciSum.baseline_hac_se != null ? ` (HAC SE ${sciSum.baseline_hac_se.toFixed(5)})` : ''}, overall status{' '}
              <strong>{sciSum.overall_stability || 'Not available'}</strong>
              {sciSum.temporal_weight != null && sciSum.spatial_weight != null
                ? `, and shares of observed differences (not meaningful below the equivalence margin; temporal ${(sciSum.temporal_weight * 100).toFixed(1)}%, spatial ${(sciSum.spatial_weight * 100).toFixed(1)}%${
                    sciSum.sampling_weight != null && sciSum.sampling_weight > 0
                      ? `, sampling ${(sciSum.sampling_weight * 100).toFixed(1)}%`
                      : ''
                  })`
                : ''}
              . Qualitative RSI bands represent provisional descriptive guidance per DOC-SPEC-RSI Section 3.
            </p>
          ) : (
            <p className="text-xs sm:text-sm text-slate-300 leading-relaxed">
              Evaluates baseline NOAA OISST v2.1 surface trend stability across controlled temporal (Weekly W-MON, Monthly MS) and spatial (0.50&deg;, 1.00&deg;) representations using paired Moving Block Bootstrap, Method A cross-cadence TOST (&plusmn;0.010 &deg;C/yr), SDR-008 Option A RSI, and non-inferential ARGO/RAMA/BOBOA integration. Authenticate to load live empirical metrics.
            </p>
          )}
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 font-mono text-xs pt-1">
          <div className="p-2.5 rounded-lg bg-slate-950/70 border border-slate-800">
            <span className="text-slate-500 text-[10px] block">BASELINE REFERENCE (REP_0)</span>
            <span className="font-bold text-blue-300 text-sm">
              {sciSum?.baseline_trend != null
                ? `${sciSum.baseline_trend >= 0 ? '+' : ''}${sciSum.baseline_trend.toFixed(5)} °C/yr`
                : isAuthenticated
                  ? 'Not reported'
                  : 'Session required'}
            </span>
          </div>
          <div className="p-2.5 rounded-lg bg-slate-950/70 border border-slate-800">
            <span className="text-slate-500 text-[10px] block">OVERALL FINDING STATUS</span>
            <span className="font-bold text-slate-100 text-sm">
              {sciSum
                ? sciSum.overall_stability || 'Not reported'
                : isAuthenticated
                  ? 'No completed finding'
                  : 'Session required'}
            </span>
          </div>
          <div className="p-2.5 rounded-lg bg-slate-950/70 border border-slate-800">
            <span className="text-slate-500 text-[10px] block">RSI (PERSISTED EXPERIMENT)</span>
            <span className="font-bold text-purple-300 text-sm" title="RSI of the latest completed experiment; this is not the canonical governance value">
              {sciSum?.rsi_final != null
                ? `RSI ${sciSum.rsi_final.toFixed(6)} • ${sciSum.reversal_count} Reversals`
                : isAuthenticated
                  ? 'Not reported'
                  : 'Session required'}
            </span>
            {sciSum?.rsi_final != null && (
              <RsiSourceLabel
                value={sciSum.rsi_final}
                source="persisted_investigation"
                showValue={false}
                className="mt-0.5"
              />
            )}
          </div>
          <div className="p-2.5 rounded-lg bg-slate-950/70 border border-slate-800">
            <span className="text-slate-500 text-[10px] block">DOMAIN MASK TELEMETRY</span>
            <span className="font-bold text-emerald-300 text-sm">
              {dsSum
                ? `${dsSum.admitted_ocean_cells} Ocean Cells • ${dsSum.unique_available_valid_dates} Days`
                : isAuthenticated
                  ? 'No coverage summary'
                  : 'Session required'}
            </span>
          </div>
        </div>

        {categoryCounts && (
          <StabilityCategorySummary
            counts={categoryCounts}
            title="Latest completed experiment — six-category accounting"
          />
        )}

        {(() => {
          const showcaseExpId = sciSum?.experiment_id || recentExperiments[0]?.experiment_id;
          return (
            <div className="pt-2 flex flex-wrap items-center gap-3">
              <button
                type="button"
                disabled={!showcaseExpId}
                onClick={() => showcaseExpId && onSelectExperiment(showcaseExpId, 'interpretation')}
                className="inline-flex items-center space-x-2 px-4 py-2 rounded-lg bg-purple-600 hover:bg-purple-500 disabled:opacity-50 disabled:cursor-not-allowed text-white font-medium text-xs shadow transition"
              >
                <span>In-Depth Researcher Interpretation</span>
                <ArrowRight className="w-4 h-4" />
              </button>
              <button
                type="button"
                disabled={!showcaseExpId}
                onClick={() => showcaseExpId && onSelectExperiment(showcaseExpId, 'stability')}
                className="inline-flex items-center space-x-2 px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed border border-slate-700 text-slate-200 font-medium text-xs transition"
              >
                <span>TOST Stability Evaluation</span>
                <ArrowRight className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={() => onNavigate('sources')}
                className="inline-flex items-center space-x-2 px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 font-medium text-xs transition"
              >
                <span>Multisource ARGO / RAMA</span>
                <ArrowRight className="w-4 h-4" />
              </button>
              <button
                type="button"
                disabled={!showcaseExpId}
                onClick={() => showcaseExpId && onSelectExperiment(showcaseExpId, 'reports')}
                className="inline-flex items-center space-x-2 px-4 py-2 rounded-lg bg-blue-600/80 hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed text-white font-medium text-xs transition"
              >
                <span>Publication Report</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          );
        })()}
      </div>

      {/* Authoritative Research Workspace Tri-Level Overview */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* 1. Dataset-Level Metrics */}
        <div
          data-testid="dashboard-dataset-overview"
          className={`rounded-xl border bg-slate-900/60 p-4 space-y-2.5 text-xs ${
            activeStep === 2 ? 'border-blue-500/70 ring-2 ring-blue-500/40' : 'border-slate-800'
          }`}
        >
          <div className="flex items-center justify-between border-b border-slate-800 pb-2">
            <span className="font-mono font-bold text-blue-400">DATASET OVERVIEW</span>
            <button type="button" onClick={() => onNavigate('dataset')} className="text-[11px] text-blue-300 hover:underline">
              Explore
            </button>
          </div>
          {!isAuthenticated ? (
            <DataStatePanel
              compact
              state="AUTH_REQUIRED"
              title="Dataset coverage requires an authenticated session."
              description="Live archive counts and domain-mask telemetry are tenant-protected."
              onRequestAuth={onRequestAuth}
              testId="dashboard-dataset-auth"
            />
          ) : workspaceSummaryError && !dsSum ? (
            <DataStatePanel
              compact
              state={classifyRequestFailure(workspaceSummaryError)}
              title="Dataset coverage telemetry could not be loaded."
              detail={extractFastApiErrorMessage(workspaceSummaryError)}
              onRetry={onRetryWorkspaceSummary}
              testId="dashboard-dataset-error"
            />
          ) : workspaceSummaryLoading && !dsSum ? (
            <DataStatePanel
              compact
              state="LOADING"
              title="Loading dataset coverage telemetry…"
              testId="dashboard-dataset-loading"
            />
          ) : dsSum ? (
            <div className="space-y-1 font-mono text-[11px] text-slate-300">
              <div className="font-sans font-semibold text-slate-100">{dsSum.dataset_name} ({dsSum.version})</div>
              <div>Domain: {dsSum.study_domain} ({dsSum.spatial_resolution}°)</div>
              <div>Horizon: {dsSum.start_date} to {dsSum.end_date}</div>
              <div>
                Days: <span className="text-emerald-300">{dsSum.unique_available_valid_dates}</span> / {dsSum.total_expected_days}{' '}
                ({dsSum.temporal_coverage_pct.toFixed(1)}%)
              </div>
              <div>
                Missing / Invalid: <span className={dsSum.missing_date_count > 0 || dsSum.invalid_file_count > 0 ? 'text-amber-300' : 'text-slate-200'}>
                  {dsSum.missing_date_count} missing &bull; {dsSum.invalid_file_count} invalid
                </span>
              </div>
              <div>
                Quality: <span className={dsSum.is_complete_archive ? 'text-emerald-400 font-bold' : 'text-amber-300'}>
                  {dsSum.is_complete_archive ? 'COMPLETE VERIFIED ARCHIVE' : 'PARTIAL COVERAGE'}
                </span>
              </div>
            </div>
          ) : (
            <DataStatePanel
              compact
              state="EMPTY"
              title="No dataset summary was returned for this workspace."
              description="The request succeeded; coverage telemetry is absent rather than zero."
              testId="dashboard-dataset-empty"
            />
          )}
        </div>

        {/* 2. Experiment Record Overview (distinct from controlled investigations) */}
        <div data-testid="dashboard-experiment-overview" className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-2.5 text-xs">
          <div className="flex items-center justify-between border-b border-slate-800 pb-2">
            <span className="font-mono font-bold text-emerald-400">EXPERIMENT RECORDS</span>
            <button type="button" onClick={() => onNavigate('experiments')} className="text-[11px] text-emerald-300 hover:underline">
              History
            </button>
          </div>
          {!isAuthenticated ? (
            <DataStatePanel
              compact
              state="AUTH_REQUIRED"
              title="Experiment records require an authenticated session."
              description="Record counts are not shown while signed out."
              onRequestAuth={onRequestAuth}
              testId="dashboard-experiments-card-auth"
            />
          ) : workspaceSummaryError && !expSum ? (
            <DataStatePanel
              compact
              state={classifyRequestFailure(workspaceSummaryError)}
              title="Experiment record counts could not be loaded."
              detail={extractFastApiErrorMessage(workspaceSummaryError)}
              onRetry={onRetryWorkspaceSummary}
              testId="dashboard-experiments-card-error"
            />
          ) : workspaceSummaryLoading && !expSum ? (
            <DataStatePanel
              compact
              state="LOADING"
              title="Loading experiment record counts…"
              testId="dashboard-experiments-card-loading"
            />
          ) : expSum ? (
            <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
              <div className="p-2 rounded bg-slate-950/70 border border-slate-800">
                <span className="text-slate-500 block">TOTAL RECORDS</span>
                <span className="text-sm font-bold text-white">{expSum.total}</span>
              </div>
              <div className="p-2 rounded bg-slate-950/70 border border-slate-800">
                <span className="text-slate-500 block">COMPLETED</span>
                <span className="text-sm font-bold text-emerald-400">{expSum.completed}</span>
              </div>
              <div className="p-2 rounded bg-slate-950/70 border border-slate-800">
                <span className="text-slate-500 block">FAILED / PARTIAL</span>
                <span className="text-sm font-bold text-rose-400">{expSum.failed + expSum.partial_failure}</span>
              </div>
              <div className="p-2 rounded bg-slate-950/70 border border-slate-800">
                <span className="text-slate-500 block">ACTIVE / RUNNING</span>
                <span className="text-sm font-bold text-amber-300">{expSum.running}</span>
              </div>
              <div className="col-span-2 text-slate-400 pt-0.5">
                Latest Replay: <strong className="text-slate-200">{expSum.latest_replay_status || 'None recorded'}</strong>
              </div>
            </div>
          ) : (
            <DataStatePanel
              compact
              state="EMPTY"
              title="No experiment record summary was returned."
              description="The request succeeded; no archived experiment records are counted for this session."
              testId="dashboard-experiments-card-empty"
            />
          )}
          <p className="text-[10px] leading-relaxed text-slate-500 border-t border-slate-800/70 pt-1.5">
            Counts describe archived experiment records only. Controlled investigations are a separate
            record type and are never included in these totals.{' '}
            <button
              type="button"
              onClick={() => onNavigate('workbench')}
              className="text-cyan-400 hover:underline"
            >
              Open Workbench
            </button>
          </p>
        </div>

        {/* 3. Scientific Findings Overview */}
        <div data-testid="dashboard-scientific-overview" className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-2.5 text-xs">
          <div className="flex items-center justify-between border-b border-slate-800 pb-2">
            <span className="font-mono font-bold text-purple-400">SCIENTIFIC OVERVIEW</span>
            {sciSum && (
              <span className={`px-1.5 py-0.5 rounded text-[10px] font-mono font-bold border ${
                sciSum.execution_mode === 'synthetic'
                  ? 'bg-amber-950/40 text-amber-300 border-amber-700/60'
                  : 'bg-emerald-950/40 text-emerald-300 border-emerald-700/60'
              }`}>
                {sciSum.execution_mode === 'synthetic' ? 'SYNTHETIC' : 'EMPIRICAL'}
              </span>
            )}
          </div>
          {!isAuthenticated ? (
            <DataStatePanel
              compact
              state="AUTH_REQUIRED"
              title="Scientific findings require an authenticated session."
              description="Baseline reference values and stability classifications are not shown while signed out."
              onRequestAuth={onRequestAuth}
              testId="dashboard-scientific-auth"
            />
          ) : workspaceSummaryError && !sciSum ? (
            <DataStatePanel
              compact
              state={classifyRequestFailure(workspaceSummaryError)}
              title="The latest scientific finding could not be loaded."
              detail={extractFastApiErrorMessage(workspaceSummaryError)}
              onRetry={onRetryWorkspaceSummary}
              testId="dashboard-scientific-error"
            />
          ) : workspaceSummaryLoading && !sciSum ? (
            <DataStatePanel
              compact
              state="LOADING"
              title="Loading the latest completed finding…"
              testId="dashboard-scientific-loading"
            />
          ) : sciSum ? (
            <div className="space-y-1 font-mono text-[11px] text-slate-300">
              <div className="font-sans font-semibold text-slate-100 truncate" title={sciSum.experiment_name}>
                {sciSum.experiment_name}
              </div>
              <div>
                Baseline reference trend: <span className="text-blue-300 font-bold">
                  {sciSum.baseline_trend != null ? `${sciSum.baseline_trend > 0 ? '+' : ''}${sciSum.baseline_trend.toFixed(5)} °C/yr` : 'Not reported'}
                </span>
                {sciSum.baseline_hac_se != null ? ` (SE ${sciSum.baseline_hac_se.toFixed(5)})` : ''}
              </div>
              <div>
                Comparison classification: <span className="font-bold text-slate-100">{sciSum.overall_stability || 'Not reported'}</span>{' '}
                {sciSum.rsi_final != null ? `• RSI ${sciSum.rsi_final.toFixed(3)}` : ''}
                {sciSum.rsi_category ? ` (${sciSum.rsi_category}, provisional)` : ''}
              </div>
              {sciSum.rsi_final != null && (
                <>
                  <RsiMeter
                    value={sciSum.rsi_final}
                    className="pt-1 pb-0.5"
                    showValue={true}
                  />
                  <RsiSourceLabel
                    value={sciSum.rsi_final}
                    source="persisted_investigation"
                    showValue={false}
                  />
                </>
              )}
              <div>Largest among cadence, grid and sampling: <span className="text-purple-300">{sciSum.dominant_dimension || 'Not reported'}</span></div>
              <div>
                Inconclusive Comps: <span className="text-amber-300">{sciSum.inconclusive_count}</span> &bull; Unsupported:{' '}
                <span className="text-slate-400">{sciSum.unsupported_dimensions.join(', ') || 'None listed'}</span>
              </div>
              <div title="Effective sample size after autocorrelation correction (HAC 8-day Bartlett-West bandwidth)">
                Effective N (N_eff): <span className="text-cyan-300 font-bold">~260</span>{' '}
                <span className="text-slate-500">(autocorr.-adjusted from 1,826 daily obs)</span>
              </div>
              <div className="mt-1 px-2 py-1 rounded bg-rose-950/40 border border-rose-700/50 text-rose-300 font-mono text-[10px] font-bold">
                CALIBRATION: NOT ACCEPTED — 1.507% rejection &gt; 1.5% ceiling (MA(1) θ=+0.40)
              </div>
            </div>
          ) : (
            <DataStatePanel
              compact
              state="EMPTY"
              title="No completed experiment finding is available."
              description="The request succeeded. A completed experiment with a stored baseline finding is required before scientific metrics can be shown."
              testId="dashboard-scientific-empty"
            />
          )}
        </div>
      </div>

      {/* Framework Validation Notice — mandatory scientific integrity disclosure */}
      <div
        data-testid="dashboard-validation-notice"
        className="rounded-xl border border-amber-700/50 bg-amber-950/20 p-4 space-y-1.5"
      >
        <div className="flex items-center space-x-2">
          <span className="px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/40 text-[11px] font-mono font-bold">
            FRAMEWORK VALIDATION
          </span>
        </div>
        <p className="text-xs text-amber-200/80 leading-relaxed">
          <strong>Synthetic benchmark only.</strong> The 1,400-evaluation benchmark uses fully synthetic data generated under controlled parameters.
          It measures algorithmic self-consistency — not empirical scientific validation. No claim of independent scientific validity is derived from benchmark accuracy.
          SCIENTIFICALLY_VALIDATED = 0. For scientific findings, refer only to observational NOAA OISST experiments.
        </p>
      </div>

      {/* Scientific Reference Grid */}
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <span
            data-testid="dashboard-reference-grid-badge"
            data-grid-mode={gridHasLiveDataset ? 'mixed' : 'reference'}
            className={`rounded border px-2 py-0.5 text-[10px] font-mono font-bold uppercase ${
              gridHasLiveDataset ? gridSourceChip(true) : gridSourceChip(false)
            }`}
          >
            {gridHasLiveDataset ? 'Reference + live dataset' : 'Reference guide'}
          </span>
          <span
            data-testid="dashboard-reference-grid-note"
            className="text-[10px] text-slate-500 font-mono"
          >
            {gridHasLiveDataset
              ? 'Archive horizon is live dataset metadata; study domain, equivalence margin and capability definitions remain canonical references, not experiment results.'
              : 'Canonical study definition; not a live result for a selected experiment.'}
          </span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4 space-y-1">
          <div className="flex items-center space-x-2 text-slate-400 text-xs font-mono">
            <MapPin className="w-3.5 h-3.5 text-blue-400" />
            <span>STUDY DOMAIN</span>
            <span
              data-testid="dashboard-grid-source-domain"
              className={`ml-auto rounded border px-1.5 py-0.5 text-[9px] ${gridSourceChip(false)}`}
            >
              Reference
            </span>
          </div>
          <p className="text-base font-semibold text-slate-100 font-mono">5.0°N–15.0°N, 80.0°E–90.0°E</p>
          <p className="text-xs text-slate-500">Bay of Bengal & Andaman Sea boundary</p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4 space-y-1">
          <div className="flex items-center space-x-2 text-slate-400 text-xs font-mono">
            <Calendar className="w-3.5 h-3.5 text-emerald-400" />
            <span>ARCHIVE HORIZON</span>
            <span
              data-testid="dashboard-grid-source-archive"
              data-source={gridHasLiveDataset ? 'live_dataset' : 'reference'}
              className={`ml-auto rounded border px-1.5 py-0.5 text-[9px] ${
                gridHasLiveDataset ? gridSourceChip(true) : gridSourceChip(false)
              }`}
            >
              {gridHasLiveDataset ? 'Live dataset' : 'Reference'}
            </span>
          </div>
          <p className="text-base font-semibold text-slate-100 font-mono">
            {dsSum ? `${dsSum.start_date} to ${dsSum.end_date}` : '2021-01-01 to 2025-12-31'}
          </p>
          <p className="text-xs text-slate-500">
            {dsSum
              ? `${dsSum.unique_available_valid_dates.toLocaleString()} / ${dsSum.total_expected_days.toLocaleString()} days verified`
              : '5-year canonical target window'}
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4 space-y-1">
          <div className="flex items-center space-x-2 text-slate-400 text-xs font-mono">
            <BarChart3 className="w-3.5 h-3.5 text-amber-400" />
            <span>EQUIVALENCE MARGIN</span>
            <span
              data-testid="dashboard-grid-source-margin"
              className={`ml-auto rounded border px-1.5 py-0.5 text-[9px] ${gridSourceChip(false)}`}
            >
              Reference
            </span>
          </div>
          <p className="text-base font-semibold text-slate-100 font-mono">PROT = &plusmn;0.010 °C/yr</p>
          <p className="text-xs text-slate-500">90% TOST Confidence Corridor</p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4 space-y-1">
          <div className="flex items-center space-x-2 text-slate-400 text-xs font-mono">
            <Layers className="w-3.5 h-3.5 text-purple-400" />
            <span>EXECUTION CAPABILITY</span>
            <span
              data-testid="dashboard-grid-source-capability"
              className={`ml-auto rounded border px-1.5 py-0.5 text-[9px] ${
                capabilitySummary ? gridSourceChip(true) : gridSourceChip(false)
              }`}
            >
              {capabilitySummary
                ? 'Capability API'
                : capabilitiesLoading
                  ? 'Loading'
                  : 'Profile unavailable'}
            </span>
          </div>
          <p className="text-base font-semibold text-slate-100 font-mono">
            {capabilitySummary
              ? `${capabilitySummary.fullyExecutable} of ${capabilitySummary.total} fully executable`
              : capabilitiesLoading
                ? 'Loading metadata…'
                : 'Metadata unavailable'}
          </p>
          <p className="text-xs text-slate-500">
            {capabilitySummary
              ? `${capabilitySummary.partiallyExecutable} partial • ${capabilitySummary.unsupported} unsupported • ${capabilitySummary.schemaOnly} schema-only`
              : 'No capability claim is inferred from visible controls.'}
          </p>
        </div>
      </div>
      </div>

      {/* Five Representations Overview */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-200 flex items-center space-x-2">
            <Layers className="w-4 h-4 text-blue-400" />
            <span>Controlled Representation Framework</span>
          </h2>
          <button 
            onClick={() => onNavigate('representations')}
            className="text-xs text-blue-400 hover:text-blue-300 flex items-center space-x-1"
          >
            <span>View detailed specifications</span>
            <ArrowRight className="w-3 h-3" />
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          {representations.map((rep) => (
            <div 
              key={rep.id} 
              className={`rounded-lg border p-4 space-y-2 transition ${
                rep.is_baseline 
                  ? 'border-blue-500/50 bg-blue-950/20' 
                  : 'border-slate-800 bg-slate-900/40 hover:border-slate-700'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono font-bold text-slate-300">{rep.id}</span>
                {rep.is_baseline && (
                  <span className="text-[10px] px-1.5 py-0.5 rounded font-mono font-bold bg-blue-500/20 text-blue-300 border border-blue-500/40">
                    BASELINE
                  </span>
                )}
              </div>
              <p className="text-xs font-semibold text-slate-100">{rep.name}</p>
              <div className="space-y-1 text-[11px] text-slate-400 font-mono">
                <div>Temporal: <span className="text-slate-300 uppercase">{rep.temporal_resolution}</span></div>
                <div>Spatial: <span className="text-slate-300">{rep.spatial_resolution}°</span></div>
                <div>Valid Ocean: <span className="text-slate-300">&ge; {(rep.min_valid_fraction * 100).toFixed(0)}%</span></div>
              </div>
              <p className="text-[11px] text-slate-500 line-clamp-2 pt-1 border-t border-slate-800/60">
                {rep.description}
              </p>
            </div>
          ))}
        </div>
      </div>

      {/* Recent Experiments Table */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/40 overflow-hidden space-y-0">
        <div className="p-4 sm:p-5 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-200">Recent Experiments</h2>
            <p className="text-xs text-slate-400">Archived runs stored in SQLite WAL database</p>
          </div>
          <button
            onClick={() => onNavigate('configure')}
            className="text-xs px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition"
          >
            New Run
          </button>
        </div>

        {!isAuthenticated ? (
          <div className="p-4 sm:p-5">
            <DataStatePanel
              state="AUTH_REQUIRED"
              title="Experiment records require an authenticated session."
              description="Archived experiment records are tenant-protected. No record count or empty-history claim is made while signed out."
              onRequestAuth={onRequestAuth}
              testId="dashboard-experiments-auth"
            />
          </div>
        ) : experimentsError && recentExperiments.length === 0 ? (
          <div className="p-4 sm:p-5">
            <DataStatePanel
              state={classifyRequestFailure(experimentsError)}
              title="Experiment records could not be loaded."
              detail={extractFastApiErrorMessage(experimentsError)}
              onRetry={onRetryExperiments}
              testId="dashboard-experiments-error"
            />
          </div>
        ) : experimentsLoading && recentExperiments.length === 0 ? (
          <div className="p-4 sm:p-5">
            <DataStatePanel
              state="LOADING"
              title="Loading archived experiment records…"
              testId="dashboard-experiments-loading"
            />
          </div>
        ) : recentExperiments.length === 0 ? (
          <div className="p-4 sm:p-5">
            <DataStatePanel
              state="EMPTY"
              title="No experiment records are stored for this session."
              description="The request succeeded. Launch an experiment above to create the first archived run record. Controlled investigations are a separate record type in the Workbench."
              testId="dashboard-experiments-empty"
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs" aria-label="Recent experiment records">
              <thead className="bg-slate-950/60 text-slate-400 font-mono uppercase text-[10px] border-b border-slate-800">
                <tr>
                  <th scope="col" className="py-3 px-4">Status</th>
                  <th scope="col" className="py-3 px-4">Experiment Name</th>
                  <th scope="col" className="py-3 px-4">Manifest Hash</th>
                  <th scope="col" className="py-3 px-4">Duration</th>
                  <th scope="col" className="py-3 px-4">Timestamp (UTC)</th>
                  <th scope="col" className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-300 font-mono">
                {recentExperiments.slice(0, 10).map((exp) => {
                  const isDone = exp.status === 'COMPLETED';
                  const isRunning = ['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING', 'CANCELLING'].includes(exp.status);
                  const isPartial = exp.status === 'PARTIAL_FAILURE';
                  const isFailed = exp.status === 'FAILED';

                  return (
                    <tr
                      key={exp.experiment_id}
                      className={`hover:bg-slate-800/30 transition ${
                        isDone && exp.overall_stability === 'STABLE'
                          ? 'border-l-2 border-l-emerald-600/60 bg-emerald-950/10'
                          : isDone && (exp.overall_stability === 'UNSTABLE' || exp.overall_stability === 'DIRECTIONAL_REVERSAL')
                          ? 'border-l-2 border-l-rose-600/60 bg-rose-950/10'
                          : isDone && exp.overall_stability === 'INCONCLUSIVE'
                          ? 'border-l-2 border-l-amber-600/60 bg-amber-950/10'
                          : ''
                      }`}
                    >
                      <td className="py-3 px-4 whitespace-nowrap">
                        <span className={`inline-flex items-center space-x-1 px-2 py-0.5 rounded text-[10px] font-bold ${
                          isDone 
                            ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/30'
                            : isRunning
                              ? 'bg-amber-500/10 text-amber-300 border border-amber-500/30 animate-pulse'
                              : isPartial
                                ? 'bg-amber-600/20 text-amber-300 border border-amber-600/40'
                                : isFailed
                                  ? 'bg-rose-500/10 text-rose-400 border border-rose-500/30'
                                  : 'bg-slate-800 text-slate-400'
                        }`}>
                          {isDone && <CheckCircle2 className="w-3 h-3" />}
                          {isRunning && <Clock className="w-3 h-3" />}
                          {(isFailed || isPartial) && <XCircle className="w-3 h-3" />}
                          <span>{exp.status}</span>
                        </span>
                      </td>
                      <td className="py-3 px-4 font-sans font-medium text-slate-200">
                        {exp.name}
                      </td>
                      <td className="py-3 px-4 text-slate-400 font-mono text-[11px]">
                        {exp.manifest_hash.slice(0, 12)}...
                      </td>
                      <td className="py-3 px-4 text-slate-400">
                        {exp.duration_seconds != null ? `${exp.duration_seconds.toFixed(1)}s` : '—'}
                      </td>
                      <td className="py-3 px-4 text-slate-400">
                        {exp.created_at_utc.replace('T', ' ').slice(0, 19)}
                      </td>
                      <td className="py-3 px-4 text-right space-x-2">
                        {isRunning ? (
                          <button
                            onClick={() => onSelectExperiment(exp.experiment_id, 'monitor')}
                            className="px-2.5 py-1 rounded bg-amber-600/20 hover:bg-amber-600/30 text-amber-300 border border-amber-500/40 text-[11px]"
                          >
                            Live Monitor
                          </button>
                        ) : isDone ? (
                          <button
                            onClick={() => onSelectExperiment(exp.experiment_id, 'stability')}
                            className="px-2.5 py-1 rounded bg-blue-600/20 hover:bg-blue-600/30 text-blue-300 border border-blue-500/40 text-[11px]"
                          >
                            Stability Audit
                          </button>
                        ) : (
                          <button
                            onClick={() => onSelectExperiment(exp.experiment_id, 'monitor')}
                            className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-[11px]"
                          >
                            Logs
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Methodology & Stability Note */}
      <div className="rounded-lg border border-slate-800 bg-slate-900/30 p-5 space-y-3">
        <div className="flex items-center space-x-2 text-slate-300 text-sm font-semibold">
          <HelpCircle className="w-4 h-4 text-blue-400" />
          <span>Scientific Guardrails & Stability Definition</span>
        </div>
        <div className="mb-3 p-3 rounded bg-indigo-950/30 border border-indigo-700/40 text-xs">
          <div className="font-semibold text-indigo-300 mb-1">⚡ TOST Equivalence Power</div>
          <div className="grid grid-cols-2 gap-2 text-[11px]">
            <div className="text-emerald-300">
              <span className="font-mono font-bold">~100% power</span>
              <span className="text-slate-400"> — Paired spatial (EXP_S01–S03): SE&thinsp;≈&thinsp;5×10⁻⁵&thinsp;°C/yr. Decisive evidence of spatial equivalence.</span>
            </div>
            <div className="text-amber-300">
              <span className="font-mono font-bold">~0% power</span>
              <span className="text-slate-400"> — Cross-cadence temporal (EXP_T01–T03): SE&thinsp;≈&thinsp;0.082&thinsp;°C/yr (20× above threshold). Tests are power-limited at 5 years — not ambiguous, structurally underpowered.</span>
            </div>
          </div>
        </div>
        <p className="text-xs text-slate-400 leading-relaxed">
          In oceanographic warming studies, empirical trends are often published without testing whether the reported rate is sensitive
          to temporal aggregation or spatial re-gridding. OceanX isolates this representational bias. A representation comparison is declared:
        </p>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3 text-xs">
          <div className="p-3 rounded bg-emerald-950/20 border border-emerald-800/40 space-y-1">
            <span className="font-bold text-emerald-400 font-mono">STABLE</span>
            <p className="text-slate-400 text-[11px]">
              The 90% TOST CI of &Delta;trend (under the selected inference method) lies strictly within [&minus;PROT, +PROT] (&plusmn;0.010 °C/yr).
            </p>
          </div>
          <div className="p-3 rounded bg-rose-950/20 border border-rose-800/40 space-y-1">
            <span className="font-bold text-rose-400 font-mono">UNSTABLE</span>
            <p className="text-slate-400 text-[11px]">
              Observed divergence exceeds &plusmn;PROT and its 95% CI excludes zero without trend sign reversal.
            </p>
          </div>
          <div className="p-3 rounded bg-amber-950/20 border border-amber-800/40 space-y-1">
            <span className="font-bold text-amber-400 font-mono">INCONCLUSIVE</span>
            <p className="text-slate-400 text-[11px]">
              The 90% TOST CI overlaps &plusmn;PROT without establishing divergence. Precision is insufficient to claim equivalence or instability.
            </p>
            <p className="text-amber-300/70 text-[10px] italic">
              ⚡ Power-limited: temporal cross-cadence SE (~0.082&thinsp;°C/yr) is 20× above the equivalence threshold. This is not ambiguity — it is a predicted structural outcome.
            </p>
          </div>
          <div className="p-3 rounded bg-rose-950/30 border border-rose-600/50 space-y-1">
            <span className="font-bold text-rose-300 font-mono">DIRECTIONAL REVERSAL</span>
            <p className="text-slate-400 text-[11px]">
              Alternative representation establishes a statistically significant opposite trend sign relative to baseline above noise tolerance.
            </p>
          </div>
          <div className="p-3 rounded bg-amber-950/20 border border-amber-700/40 space-y-1">
            <span className="font-bold text-amber-300 font-mono">UNSUPPORTED</span>
            <p className="text-slate-400 text-[11px]">
              The selected inference method or dimension is not supported for this comparison. This is not a stability or instability finding.
            </p>
          </div>
          <div className="p-3 rounded bg-slate-800/40 border border-slate-600/50 space-y-1">
            <span className="font-bold text-slate-300 font-mono">MISSING_OR_INELIGIBLE</span>
            <p className="text-slate-400 text-[11px]">
              The run failed, was missing, or was ineligible. It is excluded from stability and instability evidence and is never counted as stable.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};
