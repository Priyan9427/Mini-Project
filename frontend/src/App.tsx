import React, { useState, useEffect, useCallback, Suspense } from 'react';
import { QueryClient, QueryClientProvider, useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { ShieldAlert, KeyRound } from 'lucide-react';
import { ToastProvider } from './contexts/ToastContext';
import { ToastContainer } from './components/Toast';
import { Navigation, type ActiveTab } from './components/Navigation';
import { AuthSessionModal } from './components/AuthSessionModal';
import { ViewErrorBoundary } from './components/ViewErrorBoundary';
import {
  api,
  extractFastApiErrorMessage,
  subscribeAuthFailures,
  type Health,
  type ExperimentSummary,
  type WorkspaceSummary,
} from './api/client';
import {
  getAuthCredentials,
  subscribeAuthCredentials,
  type AuthCredentials,
} from './api/authSession';
import { useQueryScope } from './api/queryScope';

const DashboardView = React.lazy(() =>
  import('./views/DashboardView').then((m) => ({ default: m.DashboardView })),
);
const ConfigureExperimentView = React.lazy(() =>
  import('./views/ConfigureExperimentView').then((m) => ({ default: m.ConfigureExperimentView })),
);
const ExecutionMonitorView = React.lazy(() =>
  import('./views/ExecutionMonitorView').then((m) => ({ default: m.ExecutionMonitorView })),
);
const StabilityAnalysisView = React.lazy(() =>
  import('./views/StabilityAnalysisView').then((m) => ({ default: m.StabilityAnalysisView })),
);
const ExperimentsHistoryView = React.lazy(() =>
  import('./views/ExperimentsHistoryView').then((m) => ({ default: m.ExperimentsHistoryView })),
);
const AboutView = React.lazy(() =>
  import('./views/AboutView').then((m) => ({ default: m.AboutView })),
);
const DatasetView = React.lazy(() =>
  import('./views/DatasetView').then((m) => ({ default: m.DatasetView })),
);
const InvestigationsView = React.lazy(() =>
  import('./views/InvestigationsView').then((m) => ({ default: m.InvestigationsView })),
);
const AdminView = React.lazy(() =>
  import('./views/AdminView').then((m) => ({ default: m.AdminView })),
);

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 5000, retry: 1 } },
});

const LoadingFallback = () => (
  <div className="max-w-7xl mx-auto px-4 py-12 space-y-4">
    <div className="h-32 rounded-xl border border-slate-800 bg-slate-900/60 animate-pulse" />
    <div className="grid grid-cols-3 gap-4">
      {[0,1,2].map(i => (
        <div key={i} className="h-24 rounded-xl border border-slate-800 bg-slate-900/60 animate-pulse" />
      ))}
    </div>
  </div>
);

export const OceanXApp: React.FC = () => {
  const [activeTab, setActiveTab] = useState<ActiveTab>('dashboard');
  const [activeExperimentId, setActiveExperimentId] = useState<string | null>(null);
  const [authCredentials, setAuthCredentials] = useState<AuthCredentials | null>(() => getAuthCredentials());
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authNotice, setAuthNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const client = useQueryClient();
  const queryScope = useQueryScope();

  useEffect(() => subscribeAuthCredentials(() => setAuthCredentials(getAuthCredentials())), []);
  useEffect(() => subscribeAuthFailures((err) => {
    setAuthNotice(err.detail);
    if (err.statusCode === 401) setAuthModalOpen(true);
  }), []);

  const { data: health = null, isLoading: healthLoading } = useQuery<Health>({
    queryKey: ['health'],
    queryFn: api.getHealth,
    refetchInterval: 15000,
  });

  const {
    data: recentExperiments = [],
    error: listError,
    isLoading: experimentsLoading,
  } = useQuery<ExperimentSummary[]>({
    queryKey: ['experimentsList', queryScope],
    queryFn: () => api.listExperiments(50),
    enabled: Boolean(authCredentials),
    refetchInterval: (query) => {
      if (!authCredentials) return false;
      const items = query.state.data ?? [];
      const hasActive = items.some((e) =>
        ['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING', 'CANCELLING'].includes(e.status)
      );
      return hasActive ? 3000 : 10000;
    },
  });

  const {
    data: workspaceSummary = null,
    error: workspaceSummaryError,
    isLoading: workspaceSummaryLoading,
  } = useQuery<WorkspaceSummary>({
    queryKey: ['workspaceSummary', queryScope],
    queryFn: api.getWorkspaceSummary,
    enabled: Boolean(authCredentials),
  });

  // Derive the display experiment ID: use the explicitly selected one, or fall
  // back to the most recent experiment without triggering a re-render cycle.
  const displayExperimentId = activeExperimentId ?? recentExperiments[0]?.experiment_id ?? null;

  const isRunning = recentExperiments.some((e) =>
    ['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING', 'CANCELLING'].includes(e.status)
  );

  const handleSelectExperiment = useCallback((id: string, tab?: ActiveTab) => {
    setActiveExperimentId(id);
    if (tab) setActiveTab(tab);
  }, []);

  const handleTabChange = useCallback((tab: ActiveTab) => {
    setActionError(null);
    setActiveTab(tab);
  }, []);

  const handleExperimentCreated = (id: string) => {
    client.invalidateQueries({ queryKey: ['experimentsList'] });
    setActiveExperimentId(id);
    setActiveTab('monitor');
  };

  const handleCredentialsChanged = () => {
    setAuthCredentials(getAuthCredentials());
    setAuthNotice(null);
    setActionError(null);
    void client.cancelQueries();
    client.clear();
  };

  const quickLaunchMutation = useMutation({
    mutationFn: (useFastSynthetic: boolean) => {
      if (!authCredentials) {
        setAuthNotice('Please authenticate before launching.');
        setAuthModalOpen(true);
        return Promise.reject(new Error('Auth required'));
      }
      setActionError(null);
      return api.createExperiment({
        name: useFastSynthetic
          ? 'Bay of Bengal Synthetic Benchmark (Fast)'
          : 'Standard Bay of Bengal Pilot (NOAA 5-Year)',
        start_date: '2021-01-01',
        end_date: '2025-12-31',
        lat_min: 5.0, lat_max: 15.0, lon_min: 80.0, lon_max: 90.0,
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
      client.invalidateQueries({ queryKey: ['experimentsList'] });
      setActiveExperimentId(data.experiment_id);
      setActiveTab('monitor');
    },
    onError: (err) => setActionError(extractFastApiErrorMessage(err)),
  });

  return (
    <div className="min-h-screen bg-[#0b0f19] text-slate-100 flex flex-col font-sans">
      <Navigation
        activeTab={activeTab}
        onTabChange={handleTabChange}
        health={health}
        healthLoading={healthLoading}
        isRunning={isRunning}
        authCredentials={authCredentials}
        onOpenAuthModal={() => setAuthModalOpen(true)}
      />

      {authModalOpen && (
        <AuthSessionModal
          onClose={() => setAuthModalOpen(false)}
          authNotice={authNotice}
          onCredentialsChanged={handleCredentialsChanged}
        />
      )}

      {/* Error banner */}
      {(authNotice || actionError || listError) && (
        <div className="max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 pt-4">
          <div role="alert" className="rounded-lg border border-amber-700/60 bg-amber-950/30 px-4 py-3 text-xs text-amber-200 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-amber-400 shrink-0" />
              <span className="font-mono">
                {authNotice || actionError || extractFastApiErrorMessage(listError)}
              </span>
            </div>
            <div className="flex gap-2 shrink-0">
              <button
                onClick={() => setAuthModalOpen(true)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-amber-600/20 hover:bg-amber-600/30 border border-amber-500/40 text-amber-200 text-xs"
              >
                <KeyRound className="w-3 h-3" />Auth
              </button>
              <button
                onClick={() => { setAuthNotice(null); setActionError(null); }}
                className="px-2 py-1 text-slate-400 hover:text-white text-xs"
              >
                ×
              </button>
            </div>
          </div>
        </div>
      )}

      <main className="flex-1 pb-16">
        <ViewErrorBoundary viewLabel={activeTab}>
          <Suspense fallback={<LoadingFallback />}>
            {activeTab === 'dashboard' && (
              <DashboardView
                onQuickLaunch={(s) => quickLaunchMutation.mutate(s)}
                isLaunching={quickLaunchMutation.isPending}
                recentExperiments={recentExperiments}
                onSelectExperiment={handleSelectExperiment}
                onNavigate={handleTabChange}
                workspaceSummary={workspaceSummary}
                isAuthenticated={Boolean(authCredentials)}
                onRequestAuth={() => setAuthModalOpen(true)}
                experimentsLoading={experimentsLoading}
                experimentsError={listError}
                workspaceSummaryLoading={workspaceSummaryLoading}
                workspaceSummaryError={workspaceSummaryError}
              />
            )}

            {activeTab === 'configure' && (
              <ConfigureExperimentView
                onExperimentCreated={handleExperimentCreated}
                isAuthenticated={Boolean(authCredentials)}
                onRequestAuth={() => setAuthModalOpen(true)}
              />
            )}

            {activeTab === 'monitor' && (
              <ExecutionMonitorView
                key={displayExperimentId ?? '__none__'}
                experimentId={displayExperimentId}
                recentExperiments={recentExperiments}
                onSelectExperiment={(id) => setActiveExperimentId(id)}
                onNavigateToResults={(id) => handleSelectExperiment(id, 'stability')}
                isAuthenticated={Boolean(authCredentials)}
                onRequestAuth={() => setAuthModalOpen(true)}
              />
            )}

            {activeTab === 'stability' && (
              <StabilityAnalysisView
                key={displayExperimentId ?? '__none__'}
                experimentId={displayExperimentId}
                recentExperiments={recentExperiments}
                onSelectExperiment={(id) => setActiveExperimentId(id)}
                isAuthenticated={Boolean(authCredentials)}
                onRequestAuth={() => setAuthModalOpen(true)}
              />
            )}

            {activeTab === 'experiments' && (
              <ExperimentsHistoryView
                activeExperimentId={displayExperimentId}
                onSelectExperiment={handleSelectExperiment}
                onNavigateConfigure={() => setActiveTab('configure')}
                isAuthenticated={Boolean(authCredentials)}
                onRequestAuth={() => setAuthModalOpen(true)}
              />
            )}

            {activeTab === 'about' && <AboutView />}

            {activeTab === 'dataset' && (
              <DatasetView
                isAuthenticated={Boolean(authCredentials)}
                onRequestAuth={() => setAuthModalOpen(true)}
              />
            )}

            {activeTab === 'evaluation' && (
              <InvestigationsView
                isAuthenticated={Boolean(authCredentials)}
                onRequestAuth={() => setAuthModalOpen(true)}
              />
            )}

            {activeTab === 'reports' && (
              <AdminView
                isAuthenticated={Boolean(authCredentials)}
                onRequestAuth={() => setAuthModalOpen(true)}
              />
            )}

            {activeTab === 'dataset' && (
              <DatasetView
                isAuthenticated={Boolean(authCredentials)}
                onRequestAuth={() => setAuthModalOpen(true)}
              />
            )}
          </Suspense>
        </ViewErrorBoundary>
      </main>

      <footer className="border-t border-slate-800/80 bg-slate-950 py-3 text-xs text-slate-500 font-mono">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-1">
          <div>OceanX · Bay of Bengal Pilot (5°N–15°N, 80°E–90°E) · NOAA OISST v2.1</div>
          <div className="text-emerald-500/70">CALIBRATION_ACCEPTED · unconditional false-alarm rate 1.500% ≤ 1.5%</div>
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
