import React, { useState, useEffect, useCallback, Suspense } from 'react';
import { QueryClient, QueryClientProvider, useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { ShieldAlert, KeyRound } from 'lucide-react';
import { Navigation, type ActiveTab } from './components/Navigation';
import { AuthSessionModal } from './components/AuthSessionModal';
import { DEFAULT_CONFIG_DRAFT, type ExperimentConfigDraft } from './views/experimentConfig';
import { DemonstrationStepper } from './components/DemonstrationStepper';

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
import {
  api,
  extractFastApiErrorMessage,
  subscribeAuthFailures,
  type Health,
  type ExperimentSummary,
  type RepresentationInfo,
  type WorkspaceSummary,
} from './api/client';
import {
  getAuthCredentials,
  subscribeAuthCredentials,
  type AuthCredentials,
} from './api/authSession';
import { useQueryScope } from './api/queryScope';

const VALID_TABS: readonly ActiveTab[] = [
  'dashboard',
  'dataset',
  'sources',
  'experiments',
  'configure',
  'monitor',
  'representations',
  'stability',
  'attribution',
  'interpretation',
  'provenance',
  'reports',
  'workbench',
  'evaluation',
];

const TAB_TO_STAGE: Record<ActiveTab, number> = {
  dashboard: 1,
  dataset: 3,
  sources: 10,
  experiments: 2,
  configure: 2,
  monitor: 2,
  representations: 4,
  stability: 7,
  attribution: 8,
  interpretation: 12,
  provenance: 13,
  reports: 12,
  workbench: 13,
  evaluation: 13,
};

function parseUrlState(): {
  tab: ActiveTab;
  experimentId: string | null;
  investigationId: string | null;
} {
  if (typeof window === 'undefined') {
    return { tab: 'dashboard', experimentId: null, investigationId: null };
  }
  const params = new URLSearchParams(window.location.search);
  const rawTab = params.get('tab');
  const tab: ActiveTab =
    rawTab && (VALID_TABS as readonly string[]).includes(rawTab) ? (rawTab as ActiveTab) : 'dashboard';
  const rawExp = params.get('exp');
  const experimentId = rawExp && rawExp.trim().length > 0 ? rawExp.trim() : null;
  const rawInv = params.get('inv');
  const investigationId = rawInv && rawInv.trim().length > 0 ? rawInv.trim() : null;
  return { tab, experimentId, investigationId };
}

function writeUrlState(
  tab: ActiveTab,
  experimentId: string | null,
  investigationId: string | null = null,
  replace: boolean = false
): void {
  if (typeof window === 'undefined') return;
  const params = new URLSearchParams(window.location.search);
  params.set('tab', tab);
  if (experimentId) {
    params.set('exp', experimentId);
  } else {
    params.delete('exp');
  }
  if (investigationId) {
    params.set('inv', investigationId);
  } else {
    params.delete('inv');
  }
  const nextSearch = `?${params.toString()}`;
  const currentSearch = window.location.search;
  if (nextSearch === currentSearch) return;
  const nextUrl = `${window.location.pathname}${nextSearch}${window.location.hash}`;
  if (replace) {
    window.history.replaceState({ tab, experimentId, investigationId }, '', nextUrl);
  } else {
    window.history.pushState({ tab, experimentId, investigationId }, '', nextUrl);
  }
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
  const initial = parseUrlState();
  const [activeTab, setActiveTabState] = useState<ActiveTab>(initial.tab);
  const [activeExperimentId, setActiveExperimentIdState] = useState<string | null>(initial.experimentId);
  const [activeInvestigationId, setActiveInvestigationIdState] = useState<string | null>(
    initial.investigationId
  );
  const [configDraft, setConfigDraft] = useState<ExperimentConfigDraft>(DEFAULT_CONFIG_DRAFT);
  const [authCredentials, setAuthCredentialsState] = useState<AuthCredentials | null>(() => getAuthCredentials());
  const [authModalOpen, setAuthModalOpen] = useState<boolean>(false);
  const [authNotice, setAuthNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const client = useQueryClient();
  // Non-secret partition for every tenant-scoped query key (see api/queryScope.ts).
  const queryScope = useQueryScope();

  // Keep session credentials synchronized
  useEffect(() => {
    return subscribeAuthCredentials(() => {
      setAuthCredentialsState(getAuthCredentials());
    });
  }, []);

  const [currentStage, setCurrentStage] = useState<number>(() => TAB_TO_STAGE[initial.tab] ?? 1);

  // Listen for 401/403 API auth interceptor signals
  useEffect(() => {
    return subscribeAuthFailures((err) => {
      setAuthNotice(err.detail);
      if (err.statusCode === 401) {
        setAuthModalOpen(true);
      }
    });
  }, []);

  // Support browser back/forward navigation without state sync loops
  useEffect(() => {
    const onPopState = () => {
      const parsed = parseUrlState();
      setActiveTabState(parsed.tab);
      setActiveExperimentIdState(parsed.experimentId);
      setActiveInvestigationIdState(parsed.investigationId);
      setCurrentStage(TAB_TO_STAGE[parsed.tab] ?? 1);
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const navigateState = useCallback(
    (
      nextTab: ActiveTab,
      nextExpId: string | null,
      nextInvestigationId: string | null | undefined = undefined,
      replace: boolean = false
    ) => {
      const resolvedInvestigationId =
        nextInvestigationId === undefined ? activeInvestigationId : nextInvestigationId;
      setActiveTabState(nextTab);
      setActiveExperimentIdState(nextExpId);
      setActiveInvestigationIdState(resolvedInvestigationId);
      setCurrentStage(TAB_TO_STAGE[nextTab] ?? 1);
      writeUrlState(nextTab, nextExpId, resolvedInvestigationId, replace);
    },
    [activeInvestigationId]
  );

  const handleTabChange = useCallback(
    (tab: ActiveTab) => {
      setActionError(null);
      navigateState(tab, activeExperimentId);
    },
    [activeExperimentId, navigateState]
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
  const { data: workspaceSummary = null } = useQuery<WorkspaceSummary>({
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

  // Default to the most recent experiment ONLY when URL lacks `exp=`
  const effectiveExperimentId = activeExperimentId ?? recentExperiments[0]?.experiment_id ?? null;
  const activeExperiment =
    recentExperiments.find((e) => e.experiment_id === effectiveExperimentId) ?? null;

  useEffect(() => {
    if (!activeExperimentId && recentExperiments.length > 0) {
      writeUrlState(activeTab, recentExperiments[0].experiment_id, activeInvestigationId, true);
    }
  }, [recentExperiments, activeExperimentId, activeTab, activeInvestigationId]);

  const isRunning = recentExperiments.some((e) =>
    ['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING', 'CANCELLING'].includes(e.status)
  );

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
    navigateState(tab || activeTab, id);
  };

  const handleSelectInvestigation = useCallback(
    (id: string | null, options?: { replace?: boolean }) => {
      navigateState('workbench', activeExperimentId, id, options?.replace ?? false);
    },
    [activeExperimentId, navigateState]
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
      />

      <DemonstrationStepper
        currentStage={currentStage}
        onSelectStage={(stage) => setCurrentStage(stage)}
        onNavigateTab={(tab) => handleTabChange(tab)}
        activeExperimentId={effectiveExperimentId}
        activeExperiment={activeExperiment}
        onLaunchDemoStudy={() => handleSelectExperiment('exp_noaa_oisst_20210101_20251231', 'interpretation')}
      />

      {authModalOpen && (
        <AuthSessionModal
          onClose={() => setAuthModalOpen(false)}
          authNotice={authNotice}
          onCredentialsChanged={handleCredentialsChanged}
        />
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

      <main className="flex-1 pb-16">
        <Suspense
          fallback={
            <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16 text-center text-xs font-mono text-slate-500">
              Loading view…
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
          />
        )}

        {activeTab === 'experiments' && (
          <ExperimentsHistoryView
            activeExperimentId={effectiveExperimentId}
            onSelectExperiment={(id, tab) => handleSelectExperiment(id, tab)}
            onNavigateConfigure={() => handleTabChange('configure')}
            isAuthenticated={Boolean(authCredentials)}
            onRequestAuth={() => setAuthModalOpen(true)}
          />
        )}

        {activeTab === 'configure' && (
          <ConfigureExperimentView
            draft={configDraft}
            onDraftChange={setConfigDraft}
            onExperimentCreated={handleExperimentCreated}
            isAuthenticated={Boolean(authCredentials)}
            onRequestAuth={() => setAuthModalOpen(true)}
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
          />
        )}

        {activeTab === 'stability' && (
          <StabilityAnalysisView
            key={effectiveExperimentId ?? '__none__'}
            experimentId={effectiveExperimentId}
            recentExperiments={recentExperiments}
            onSelectExperiment={handleSetExperimentId}
          />
        )}

        {activeTab === 'attribution' && (
          <AttributionView
            key={effectiveExperimentId ?? '__none__'}
            experimentId={effectiveExperimentId}
            recentExperiments={recentExperiments}
            onSelectExperiment={handleSetExperimentId}
          />
        )}

        {activeTab === 'interpretation' && (
          <InterpretationView
            key={effectiveExperimentId ?? '__none__'}
            experimentId={effectiveExperimentId}
            recentExperiments={recentExperiments}
            onSelectExperiment={handleSetExperimentId}
            onNavigate={handleTabChange}
          />
        )}

        {activeTab === 'provenance' && (
          <ProvenanceView
            key={effectiveExperimentId ?? '__none__'}
            experimentId={effectiveExperimentId}
            recentExperiments={recentExperiments}
            onSelectExperiment={handleSetExperimentId}
          />
        )}

        {activeTab === 'reports' && (
          <ReportsView
            key={effectiveExperimentId ?? '__none__'}
            experimentId={effectiveExperimentId}
            recentExperiments={recentExperiments}
            onSelectExperiment={handleSetExperimentId}
          />
        )}

        {activeTab === 'workbench' && (
          <ResearchWorkbenchView
            isAuthenticated={Boolean(authCredentials)}
            onRequestAuth={() => setAuthModalOpen(true)}
            investigationId={activeInvestigationId}
            onSelectInvestigation={handleSelectInvestigation}
          />
        )}

        {activeTab === 'evaluation' && (
          <EvaluationPlatformView
            isAuthenticated={Boolean(authCredentials)}
            onRequestAuth={() => setAuthModalOpen(true)}
          />
        )}
        </Suspense>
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
      <OceanXApp />
    </QueryClientProvider>
  );
}
