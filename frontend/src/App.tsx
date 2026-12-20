import React, { useState, useEffect, useCallback, Suspense } from 'react';
import { QueryClient, QueryClientProvider, useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { ShieldAlert, KeyRound } from 'lucide-react';
import { ToastProvider } from './contexts/ToastContext';
import { ToastContainer } from './components/Toast';
import { Navigation, type ActiveTab } from './components/Navigation';
import { AuthSessionModal } from './components/AuthSessionModal';
import { KeyboardShortcutsModal } from './components/KeyboardShortcutsModal';
import { useKeyboardShortcuts } from './hooks/useKeyboardShortcuts';
import { DEFAULT_CONFIG_DRAFT, type ExperimentConfigDraft } from './views/experimentConfig';
import { DemonstrationStepper } from './components/DemonstrationStepper';
import {
  isWorkflowStep,
  parseNavigation,
  resolveStep,
  resolveTab,
  serializeNavigation,
  type NavigationContext,
  type NavigationState,
  type WorkspaceTab,
  type WorkflowStep,
} from './components/navigationState';
import { DEMONSTRATION_STAGES } from './components/demonstrationStages';
import { ScreenGuide } from './components/education/ScreenGuide';

// Route-level code splitting: each tab is fetched on first visit instead of being
// bundled into the initial payload. Combined with the lazy Plotly boundary, this
// keeps the entry chunk free of the charting runtime and unused views.
const DashboardView = React.lazy(() =>
  import('./views/DashboardView').then((m) => ({ default: m.DashboardView })),
);
const DatasetExplorerView = React.lazy(() =>
  import('./views/DatasetExplorerView').then((m) => ({ default: m.DatasetExplorerView })),
);
const MultisourceView = React.lazy(() =>
  import('./views/MultisourceView').then((m) => ({ default: m.MultisourceView })),
);
const ConfigureExperimentView = React.lazy(() =>
  import('./views/ConfigureExperimentView').then((m) => ({ default: m.ConfigureExperimentView })),
);
const ExecutionMonitorView = React.lazy(() =>
  import('./views/ExecutionMonitorView').then((m) => ({ default: m.ExecutionMonitorView })),
);
const RepresentationsView = React.lazy(() =>
  import('./views/RepresentationsView').then((m) => ({ default: m.RepresentationsView })),
);
const StabilityAnalysisView = React.lazy(() =>
  import('./views/StabilityAnalysisView').then((m) => ({ default: m.StabilityAnalysisView })),
);
const ProvenanceView = React.lazy(() =>
  import('./views/ProvenanceView').then((m) => ({ default: m.ProvenanceView })),
);
const ExperimentsHistoryView = React.lazy(() =>
  import('./views/ExperimentsHistoryView').then((m) => ({ default: m.ExperimentsHistoryView })),
);
const AttributionView = React.lazy(() =>
  import('./views/AttributionView').then((m) => ({ default: m.AttributionView })),
);
const InterpretationView = React.lazy(() =>
  import('./views/InterpretationView').then((m) => ({ default: m.InterpretationView })),
);
const ReportsView = React.lazy(() =>
  import('./views/ReportsView').then((m) => ({ default: m.ReportsView })),
);
const ResearchWorkbenchView = React.lazy(() =>
  import('./views/ResearchWorkbenchView').then((m) => ({ default: m.ResearchWorkbenchView })),
);
const EvaluationPlatformView = React.lazy(() =>
  import('./views/EvaluationPlatformView').then((m) => ({ default: m.EvaluationPlatformView })),
);
const AboutView = React.lazy(() =>
  import('./views/AboutView').then((m) => ({ default: m.AboutView })),
);
import {
  api,
  extractFastApiErrorMessage,
  subscribeAuthFailures,
  type Health,
  type ExperimentSummary,
  type RepresentationCapabilities,
  type RepresentationInfo,
  type WorkspaceSummary,
} from './api/client';
import {
  getAuthCredentials,
  subscribeAuthCredentials,
  type AuthCredentials,
} from './api/authSession';
import { useQueryScope } from './api/queryScope';
import { ViewErrorBoundary } from './components/ViewErrorBoundary';

const WORKSPACE_TAB_LABELS: Record<WorkspaceTab, string> = {
  experiments: 'Experiments',
  configure: 'Configure Experiment',
  monitor: 'Execution Monitor',
  reports: 'Reports',
  workbench: 'Research Workbench',
  evaluation: 'Evaluation',
  about: 'About OceanX',
};

function canonicalUrl(search: string): string {
  return `${window.location.pathname}${search}${window.location.hash}`;
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5000,
      retry: 1,
    },
  },
});

export const OceanXApp: React.FC = () => {
  const [navigation, setNavigation] = useState<NavigationState>(() => {
    if (typeof window === 'undefined') {
      return {
        kind: 'workflow',
        step: 1,
        tab: 'dashboard',
        experimentId: null,
        investigationId: null,
      };
    }
    return parseNavigation(window.location.search).state;
  });
  const activeTab = navigation.tab;
  const activeExperimentId = navigation.experimentId;
  const activeInvestigationId = navigation.investigationId;
  const currentStep = navigation.kind === 'workflow' ? navigation.step : null;

  const [configDraft, setConfigDraft] = useState<ExperimentConfigDraft>(DEFAULT_CONFIG_DRAFT);
  const [authCredentials, setAuthCredentialsState] = useState<AuthCredentials | null>(() => getAuthCredentials());
  const [authModalOpen, setAuthModalOpen] = useState<boolean>(false);
  const [authNotice, setAuthNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [shortcutsModalOpen, setShortcutsModalOpen] = useState<boolean>(false);
  const client = useQueryClient();
  // Non-secret partition for every tenant-scoped query key (see api/queryScope.ts).
  const queryScope = useQueryScope();

  const commitNavigation = useCallback(
    (next: NavigationState, mode: 'push' | 'replace' = 'push') => {
      setNavigation(next);
      if (typeof window === 'undefined') return;
      const nextSearch = serializeNavigation(next);
      if (nextSearch === window.location.search) return;
      const nextUrl = canonicalUrl(nextSearch);
      if (mode === 'replace') {
        window.history.replaceState(next, '', nextUrl);
      } else {
        window.history.pushState(next, '', nextUrl);
      }
    },
    []
  );

  // Canonicalize the initial URL once. Valid legacy links are upgraded with
  // replaceState so refresh and sharing stay honest without adding history.
  useEffect(() => {
    if (typeof window === 'undefined') return;
    const parsed = parseNavigation(window.location.search);
    if (parsed.needsReplace) {
      window.history.replaceState(parsed.state, '', canonicalUrl(parsed.canonicalSearch));
    }
  }, []);

  // Keep session credentials synchronized
  useEffect(() => {
    return subscribeAuthCredentials(() => {
      setAuthCredentialsState(getAuthCredentials());
    });
  }, []);

  // Listen for 401/403 API auth interceptor signals
  useEffect(() => {
    return subscribeAuthFailures((err) => {
      setAuthNotice(err.detail);
      if (err.statusCode === 401) {
        setAuthModalOpen(true);
      }
    });
  }, []);

  // Support browser back/forward navigation without state sync loops.
  // popstate restores step, experiment, and investigation directly from the
  // URL and only normalizes malformed input with replaceState.
  useEffect(() => {
    const onPopState = () => {
      const parsed = parseNavigation(window.location.search);
      setNavigation(parsed.state);
      if (parsed.needsReplace) {
        window.history.replaceState(parsed.state, '', canonicalUrl(parsed.canonicalSearch));
      }
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const handleNavigateStep = useCallback(
    (step: WorkflowStep) => {
      setActionError(null);
      commitNavigation(
        resolveStep(step, {
          experimentId: navigation.experimentId,
          investigationId: navigation.investigationId,
        }),
        'push'
      );
    },
    [navigation.experimentId, navigation.investigationId, commitNavigation]
  );

  const handleTabChange = useCallback(
    (tab: ActiveTab) => {
      setActionError(null);
      commitNavigation(
        resolveTab(tab, {
          experimentId: navigation.experimentId,
          investigationId: navigation.investigationId,
        }),
        'push'
      );
    },
    [navigation.experimentId, navigation.investigationId, commitNavigation]
  );

  // Context changes preserve the current workflow step when the tab stays put.
  const navigateState = useCallback(
    (
      nextTab: ActiveTab,
      nextExpId: string | null,
      nextInvestigationId: string | null | undefined = undefined,
      replace: boolean = false
    ) => {
      const context: NavigationContext = {
        experimentId: nextExpId,
        investigationId:
          nextInvestigationId === undefined ? navigation.investigationId : nextInvestigationId,
      };
      const next: NavigationState =
        nextTab === navigation.tab
          ? navigation.kind === 'workflow'
            ? { ...navigation, ...context }
            : { ...navigation, ...context }
          : resolveTab(nextTab, context);
      commitNavigation(next, replace ? 'replace' : 'push');
    },
    [navigation, commitNavigation]
  );

  const handleSetExperimentId = useCallback(
    (id: string) => {
      navigateState(activeTab, id);
    },
    [activeTab, navigateState]
  );

  // Health check query (public endpoint)
  const { data: health = null, isLoading: healthLoading } = useQuery<Health>({
    queryKey: ['health'],
    queryFn: api.getHealth,
    refetchInterval: 15000,
  });

  // Recent experiments list (requires authentication)
  const {
    data: recentExperiments = [],
    error: listExperimentsError,
    isLoading: experimentsLoading,
    refetch: refetchExperiments,
  } = useQuery<ExperimentSummary[]>({
    queryKey: ['experimentsList', queryScope],
    queryFn: () => api.listExperiments(50),
    enabled: Boolean(authCredentials),
    refetchInterval: (query) => {
      if (!authCredentials) return false;
      const items = query.state.data || [];
      const hasActive = items.some((e) =>
        ['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING', 'CANCELLING'].includes(e.status)
      );
      return hasActive ? 3000 : 10000;
    },
  });

  // Workspace overview telemetry (authenticated)
  const {
    data: workspaceSummary = null,
    error: workspaceSummaryError,
    isLoading: workspaceSummaryLoading,
    refetch: refetchWorkspaceSummary,
  } = useQuery<WorkspaceSummary>({
    queryKey: ['workspaceSummary', queryScope],
    queryFn: api.getWorkspaceSummary,
    enabled: Boolean(authCredentials),
  });

  // Representations list (public endpoint)
  const { data: repsData } = useQuery<{ representations: RepresentationInfo[] }>({
    queryKey: ['representationsList'],
    queryFn: api.getRepresentations,
  });
  const representations = repsData?.representations || [];

  // Canonical representation-capability matrix (public endpoint).
  const {
    data: representationCapabilities = null,
    isLoading: capabilitiesLoading,
    error: capabilitiesError,
  } = useQuery<RepresentationCapabilities>({
    queryKey: ['representationCapabilities'],
    queryFn: api.getRepresentationCapabilities,
  });

  // Default to the most recent experiment ONLY when URL lacks `exp=`
  const effectiveExperimentId = activeExperimentId ?? recentExperiments[0]?.experiment_id ?? null;
  const activeExperiment =
    recentExperiments.find((e) => e.experiment_id === effectiveExperimentId) ?? null;

  useEffect(() => {
    if (!activeExperimentId && recentExperiments.length > 0) {
      const context: NavigationContext = {
        experimentId: recentExperiments[0].experiment_id,
        investigationId: activeInvestigationId,
      };
      const next: NavigationState =
        navigation.kind === 'workflow'
          ? { ...navigation, ...context }
          : { ...navigation, ...context };
      // This effect keeps the external URL in sync with the implicit default
      // experiment after an authenticated list load; it is not derived state.
      // oxlint-disable-next-line react/set-state-in-effect
      commitNavigation(next, 'replace');
    }
  }, [
    recentExperiments,
    activeExperimentId,
    activeInvestigationId,
    navigation,
    commitNavigation,
  ]);

  const isRunning = recentExperiments.some((e) =>
    ['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING', 'CANCELLING'].includes(e.status)
  );

  // Keyboard shortcut map — Alt+1..5 for the first five workflow tabs; ? opens help
  const keyboardShortcuts = React.useMemo(() => ({
    'alt+1': () => handleTabChange('dashboard'),
    'alt+2': () => handleTabChange('dataset'),
    'alt+3': () => handleTabChange('representations'),
    'alt+4': () => handleTabChange('stability'),
    'alt+5': () => handleTabChange('attribution'),
    '?': () => setShortcutsModalOpen(true),
    'escape': () => setShortcutsModalOpen(false),
  }), [handleTabChange]);
  useKeyboardShortcuts(keyboardShortcuts);

  // Quick launch mutation
  const quickLaunchMutation = useMutation({
    mutationFn: (useFastSynthetic: boolean) => {
      if (!authCredentials) {
        setAuthNotice('Please authenticate with your API key before launching an experiment.');
        setAuthModalOpen(true);
        return Promise.reject(new Error('Authentication required before launching an experiment.'));
      }
      setActionError(null);
      return api.createExperiment({
        name: useFastSynthetic
          ? 'Bay of Bengal Synthetic Benchmark (Fast Model)'
          : 'Standard Bay of Bengal Pilot (NOAA Observational 5-Year)',
        start_date: '2021-01-01',
        end_date: '2025-12-31',
        lat_min: 5.0,
        lat_max: 15.0,
        lon_min: 80.0,
        lon_max: 90.0,
        analysis_spec: {
          harmonic_period_days: 365.25,
          min_observations: 30,
          bootstrap_replications: 200,
          prot_threshold: 0.010,
          operational_phase_cutoff: 0.05,
        },
        global_seed: 42,
        use_fast_synthetic: useFastSynthetic,
      });
    },
    onSuccess: (data) => {
      navigateState('monitor', data.experiment_id);
      client.invalidateQueries({ queryKey: ['experimentsList'] });
    },
    onError: (err) => {
      setActionError(extractFastApiErrorMessage(err));
    },
  });

  const handleSelectExperiment = (id: string, tab?: ActiveTab) => {
    if (!tab || tab === activeTab) {
      navigateState(activeTab, id);
      return;
    }
    commitNavigation(
      resolveTab(tab, {
        experimentId: id,
        investigationId: navigation.investigationId,
      }),
      'push'
    );
  };

  const handleSelectInvestigation = useCallback(
    (id: string | null, options?: { replace?: boolean }) => {
      commitNavigation(
        {
          kind: 'workspace',
          step: null,
          tab: 'workbench',
          experimentId: navigation.experimentId,
          investigationId: id,
        },
        options?.replace ? 'replace' : 'push'
      );
    },
    [navigation.experimentId, commitNavigation]
  );

  const handleExperimentCreated = (id: string) => {
    client.invalidateQueries({ queryKey: ['experimentsList'] });
    navigateState('monitor', id);
  };

  const handleCredentialsChanged = () => {
    setAuthCredentialsState(getAuthCredentials());
    setAuthNotice(null);
    setActionError(null);
    // Drop every cached query so data fetched under the previous identity can
    // never be rendered for the next account. Tenant-scoped query keys also
    // carry the new session scope, so any in-flight response is discarded.
    void client.cancelQueries();
    client.clear();
  };

  return (
    <div className="min-h-screen bg-[#0b0f19] text-slate-100 flex flex-col font-sans">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-50 focus:px-4 focus:py-2 focus:bg-blue-600 focus:text-white focus:rounded focus:outline-none"
      >
        Skip to main content
      </a>
      <Navigation
        activeTab={activeTab}
        onTabChange={handleTabChange}
        health={health}
        healthLoading={healthLoading}
        activeExperimentId={effectiveExperimentId}
        activeExperiment={activeExperiment}
        isRunning={isRunning}
        authCredentials={authCredentials}
        onOpenAuthModal={() => setAuthModalOpen(true)}
        onOpenShortcutsModal={() => setShortcutsModalOpen(true)}
      />

      {navigation.kind === 'workspace' ? (
        <section
          data-testid="workspace-context-bar"
          aria-label="Workspace context"
          className="border-b border-slate-800 bg-slate-950/80"
        >
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-2 flex flex-wrap items-center gap-x-3 gap-y-2 text-xs font-mono">
            <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700 font-bold">
              WORKSPACE
            </span>
            <span className="text-slate-100 font-semibold">
              {WORKSPACE_TAB_LABELS[navigation.tab]}
            </span>
            <span className="text-slate-500 hidden sm:inline">
              Operational surface — no workflow progress is claimed here.
            </span>
            <label className="w-full min-w-0 sm:ml-auto sm:w-auto flex flex-wrap items-center gap-2 text-slate-400">
              <span className="text-[11px] whitespace-nowrap">Resume workflow</span>
              <select
                aria-label="Resume scientific workflow"
                data-testid="workspace-workflow-resume"
                value=""
                onChange={(event) => {
                  const step = Number(event.target.value);
                  if (isWorkflowStep(step)) handleNavigateStep(step);
                }}
                className="w-full min-w-0 sm:w-auto px-2 py-1 rounded bg-slate-900 border border-slate-700 text-xs font-mono text-slate-200 focus:outline-none focus:border-blue-500"
              >
                <option value="" disabled>
                  Select step…
                </option>
                {DEMONSTRATION_STAGES.map((stage) => (
                  <option key={stage.step} value={stage.step}>
                    {stage.step}. {stage.title}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </section>
      ) : (
        <DemonstrationStepper
          currentStep={navigation.step}
          onNavigateStep={handleNavigateStep}
          activeExperimentId={effectiveExperimentId}
          activeExperiment={activeExperiment}
          onLaunchDemoStudy={() =>
            handleSelectExperiment('exp_noaa_oisst_20210101_20251231', 'interpretation')
          }
        />
      )}

      {authModalOpen && (
        <AuthSessionModal
          onClose={() => setAuthModalOpen(false)}
          authNotice={authNotice}
          onCredentialsChanged={handleCredentialsChanged}
        />
      )}

      {shortcutsModalOpen && (
        <KeyboardShortcutsModal onClose={() => setShortcutsModalOpen(false)} />
      )}

      {/* Global Auth / Error Notice Banner */}
      {(authNotice || actionError || listExperimentsError) && (
        <div className="max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 pt-4">
          <div role="alert" className="rounded-lg border border-amber-700/60 bg-amber-950/30 px-4 py-3 text-xs text-amber-200 flex items-center justify-between gap-3">
            <div className="flex items-center space-x-2">
              <ShieldAlert className="w-4 h-4 text-amber-400 shrink-0" />
              <span className="font-mono">
                {authNotice || actionError || extractFastApiErrorMessage(listExperimentsError)}
              </span>
            </div>
            <div className="flex items-center space-x-2 shrink-0">
              <button
                type="button"
                onClick={() => setAuthModalOpen(true)}
                className="inline-flex items-center space-x-1 px-2.5 py-1 rounded bg-amber-600/20 hover:bg-amber-600/30 border border-amber-500/40 text-amber-200"
              >
                <KeyRound className="w-3 h-3" />
                <span>Configure Auth</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setAuthNotice(null);
                  setActionError(null);
                }}
                className="px-2 py-1 text-slate-400 hover:text-white"
              >
                Dismiss
              </button>
            </div>
          </div>
        </div>
      )}

      <main id="main-content" className="flex-1 pb-16">
        <ScreenGuide
          tab={activeTab}
          step={currentStep}
          onNavigateStep={handleNavigateStep}
          onNavigateTab={handleTabChange}
        />
        <ViewErrorBoundary viewLabel={activeTab}>
        <Suspense
          fallback={
            <div
              role="status"
              aria-label="Loading view"
              className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-4"
            >
              {/* Hero skeleton */}
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 sm:p-8 space-y-3">
                <div className="skeleton h-4 w-32 rounded-full" />
                <div className="skeleton h-8 w-2/3 rounded" />
                <div className="skeleton h-4 w-full rounded" />
                <div className="skeleton h-4 w-5/6 rounded" />
                <div className="flex gap-3 pt-2">
                  <div className="skeleton h-9 w-40 rounded-lg" />
                  <div className="skeleton h-9 w-48 rounded-lg" />
                </div>
              </div>
              {/* Grid skeleton */}
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                {[0, 1, 2].map((i) => (
                  <div key={i} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-2.5">
                    <div className="skeleton h-3 w-24 rounded" />
                    <div className="skeleton h-4 w-full rounded" />
                    <div className="skeleton h-4 w-4/5 rounded" />
                    <div className="skeleton h-4 w-3/4 rounded" />
                  </div>
                ))}
              </div>
              <span className="sr-only">Loading view content…</span>
            </div>
          }
        >
        {activeTab === 'dashboard' && (
          <DashboardView
            onQuickLaunch={(useFastSynthetic) => quickLaunchMutation.mutate(useFastSynthetic)}
            isLaunching={quickLaunchMutation.isPending}
            recentExperiments={recentExperiments}
            onSelectExperiment={(id, tab) => handleSelectExperiment(id, tab)}
            representations={representations}
            onNavigate={handleTabChange}
            workspaceSummary={workspaceSummary}
            activeStep={currentStep}
            onNavigateStep={handleNavigateStep}
            isAuthenticated={Boolean(authCredentials)}
            onRequestAuth={() => setAuthModalOpen(true)}
            experimentsLoading={experimentsLoading}
            experimentsError={listExperimentsError}
            onRetryExperiments={() => void refetchExperiments()}
            workspaceSummaryLoading={workspaceSummaryLoading}
            workspaceSummaryError={workspaceSummaryError}
            onRetryWorkspaceSummary={() => void refetchWorkspaceSummary()}
            capabilities={representationCapabilities}
            capabilitiesLoading={capabilitiesLoading}
            capabilitiesError={capabilitiesError}
          />
        )}

        {activeTab === 'dataset' && (
          <DatasetExplorerView
            isAuthenticated={Boolean(authCredentials)}
            onRequestAuth={() => setAuthModalOpen(true)}
          />
        )}

        {activeTab === 'sources' && (
          <MultisourceView
            isAuthenticated={Boolean(authCredentials)}
            onRequestAuth={() => setAuthModalOpen(true)}
            activeStep={currentStep}
            onNavigateStep={handleNavigateStep}
            capabilities={representationCapabilities}
            capabilitiesLoading={capabilitiesLoading}
            capabilitiesError={capabilitiesError}
          />
        )}

        {activeTab === 'experiments' && (
          <ExperimentsHistoryView
            activeExperimentId={effectiveExperimentId}
            onSelectExperiment={(id, tab) => handleSelectExperiment(id, tab)}
            onNavigateConfigure={() => handleTabChange('configure')}
            isAuthenticated={Boolean(authCredentials)}
            onRequestAuth={() => setAuthModalOpen(true)}
            capabilities={representationCapabilities}
            capabilitiesLoading={capabilitiesLoading}
            capabilitiesError={capabilitiesError}
          />
        )}

        {activeTab === 'configure' && (
          <ConfigureExperimentView
            draft={configDraft}
            onDraftChange={setConfigDraft}
            onExperimentCreated={handleExperimentCreated}
            isAuthenticated={Boolean(authCredentials)}
            onRequestAuth={() => setAuthModalOpen(true)}
            capabilities={representationCapabilities}
            capabilitiesLoading={capabilitiesLoading}
            capabilitiesError={capabilitiesError}
          />
        )}

        {activeTab === 'monitor' && (
          <ExecutionMonitorView
            key={effectiveExperimentId ?? '__none__'}
            experimentId={effectiveExperimentId}
            onSelectExperiment={handleSetExperimentId}
            recentExperiments={recentExperiments}
            onNavigateToStability={(id) => handleSelectExperiment(id, 'stability')}
            onNavigateToProvenance={(id) => handleSelectExperiment(id, 'provenance')}
            isAuthenticated={Boolean(authCredentials)}
            onRequestAuth={() => setAuthModalOpen(true)}
          />
        )}

        {activeTab === 'representations' && (
          <RepresentationsView
            key={effectiveExperimentId ?? '__none__'}
            experimentId={effectiveExperimentId}
            recentExperiments={recentExperiments}
            onSelectExperiment={handleSetExperimentId}
            activeStep={currentStep}
            onNavigateStep={handleNavigateStep}
            capabilities={representationCapabilities}
            capabilitiesLoading={capabilitiesLoading}
            capabilitiesError={capabilitiesError}
          />
        )}

        {activeTab === 'stability' && (
          <StabilityAnalysisView
            key={effectiveExperimentId ?? '__none__'}
            experimentId={effectiveExperimentId}
            recentExperiments={recentExperiments}
            onSelectExperiment={handleSetExperimentId}
            capabilities={representationCapabilities}
            capabilitiesLoading={capabilitiesLoading}
            capabilitiesError={capabilitiesError}
          />
        )}

        {activeTab === 'attribution' && (
          <AttributionView
            key={effectiveExperimentId ?? '__none__'}
            experimentId={effectiveExperimentId}
            recentExperiments={recentExperiments}
            onSelectExperiment={handleSetExperimentId}
            activeStep={currentStep}
            onNavigateStep={handleNavigateStep}
            capabilities={representationCapabilities}
            capabilitiesLoading={capabilitiesLoading}
            capabilitiesError={capabilitiesError}
          />
        )}

        {activeTab === 'interpretation' && (
          <InterpretationView
            key={effectiveExperimentId ?? '__none__'}
            experimentId={effectiveExperimentId}
            recentExperiments={recentExperiments}
            onSelectExperiment={handleSetExperimentId}
            onNavigate={handleTabChange}
            capabilities={representationCapabilities}
            capabilitiesLoading={capabilitiesLoading}
            capabilitiesError={capabilitiesError}
          />
        )}

        {activeTab === 'provenance' && (
          <ProvenanceView
            key={effectiveExperimentId ?? '__none__'}
            experimentId={effectiveExperimentId}
            recentExperiments={recentExperiments}
            onSelectExperiment={handleSetExperimentId}
            capabilities={representationCapabilities}
            capabilitiesLoading={capabilitiesLoading}
            capabilitiesError={capabilitiesError}
          />
        )}

        {activeTab === 'reports' && (
          <ReportsView
            key={effectiveExperimentId ?? '__none__'}
            experimentId={effectiveExperimentId}
            recentExperiments={recentExperiments}
            onSelectExperiment={handleSetExperimentId}
            capabilities={representationCapabilities}
            capabilitiesLoading={capabilitiesLoading}
            capabilitiesError={capabilitiesError}
          />
        )}

        {activeTab === 'workbench' && (
          <ResearchWorkbenchView
            isAuthenticated={Boolean(authCredentials)}
            onRequestAuth={() => setAuthModalOpen(true)}
            investigationId={activeInvestigationId}
            onSelectInvestigation={handleSelectInvestigation}
            capabilities={representationCapabilities}
            capabilitiesLoading={capabilitiesLoading}
            capabilitiesError={capabilitiesError}
          />
        )}

        {activeTab === 'evaluation' && (
          <EvaluationPlatformView
            isAuthenticated={Boolean(authCredentials)}
            onRequestAuth={() => setAuthModalOpen(true)}
          />
        )}

        {activeTab === 'about' && <AboutView />}
        </Suspense>
        </ViewErrorBoundary>
      </main>

      <footer className="border-t border-slate-800/80 bg-slate-950 py-4 text-xs text-slate-500 font-mono">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-2">
          <div>
            OceanX &bull; Representation-Aware Finding Stability Analysis &bull; Bay of Bengal Pilot (5°N–15°N, 80°E–90°E)
          </div>
          <div className="text-[11px] text-slate-600">
            NOAA OISST v2.1 AVHRR Daily &bull; RFC 8785 Canonical JSON &bull; SQLite WAL
          </div>
        </div>
        <div
          data-testid="global-method-status"
          className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-2 text-[11px] font-mono text-amber-400/80"
        >
          Method status: CALIBRATION_NOT_ACCEPTED &middot; results are not presented as fully calibrated or authoritatively validated
        </div>
      </footer>
    </div>
  );
};

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <OceanXApp />
        <ToastContainer />
      </ToastProvider>
    </QueryClientProvider>
  );
}
