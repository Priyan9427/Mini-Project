import React from 'react';
import {
  Activity,
  Compass,
  Sliders,
  Layers,
  Scale,
  ShieldCheck,
  Database,
  Radio,
  KeyRound,
  Lock,
  History,
  FileText,
  GitBranch,
  FlaskConical,
  BarChart3
} from 'lucide-react';
import type { ExperimentSummary, Health } from '../api/client';
import { maskApiKey, type AuthCredentials } from '../api/authSession';

export type ActiveTab =
  | 'dashboard'
  | 'dataset'
  | 'sources'
  | 'experiments'
  | 'configure'
  | 'monitor'
  | 'representations'
  | 'stability'
  | 'attribution'
  | 'interpretation'
  | 'provenance'
  | 'reports'
  | 'workbench'
  | 'evaluation';

interface NavigationProps {
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  health: Health | null;
  healthLoading: boolean;
  activeExperimentId: string | null;
  activeExperiment?: ExperimentSummary | null;
  isRunning: boolean;
  authCredentials: AuthCredentials | null;
  onOpenAuthModal: () => void;
}

export const Navigation: React.FC<NavigationProps> = ({
  activeTab,
  onTabChange,
  health,
  healthLoading,
  activeExperimentId,
  activeExperiment = null,
  isRunning,
  authCredentials,
  onOpenAuthModal,
}) => {
  const navItems: { id: ActiveTab; label: string; icon: React.ReactNode; badge?: string }[] = [
    { id: 'dashboard', label: 'Overview', icon: <Compass className="w-3.5 h-3.5" /> },
    { id: 'dataset', label: 'Dataset Explorer', icon: <Database className="w-3.5 h-3.5" /> },
    { id: 'sources', label: 'Multisource', icon: <Radio className="w-3.5 h-3.5" /> },
    { id: 'experiments', label: 'Experiments', icon: <History className="w-3.5 h-3.5" /> },
    { id: 'configure', label: 'Configure Experiment', icon: <Sliders className="w-3.5 h-3.5" /> },
    {
      id: 'monitor',
      label: 'Execution Monitor',
      icon: <Activity className="w-3.5 h-3.5" />,
      badge: isRunning ? 'RUNNING' : activeExperimentId ? 'ACTIVE' : undefined,
    },
    { id: 'representations', label: 'Representations', icon: <Layers className="w-3.5 h-3.5" /> },
    { id: 'stability', label: 'Stability Analysis', icon: <Scale className="w-3.5 h-3.5" /> },
    { id: 'attribution', label: 'Attribution', icon: <GitBranch className="w-3.5 h-3.5" /> },
    { id: 'interpretation', label: 'Interpretation', icon: <Scale className="w-3.5 h-3.5" /> },
    { id: 'provenance', label: 'Provenance', icon: <ShieldCheck className="w-3.5 h-3.5" /> },
    { id: 'reports', label: 'Reports', icon: <FileText className="w-3.5 h-3.5" /> },
    { id: 'workbench', label: 'Research Workbench', icon: <FlaskConical className="w-3.5 h-3.5" /> },
    { id: 'evaluation', label: 'Evaluation', icon: <BarChart3 className="w-3.5 h-3.5" /> },
  ];

  const evidenceMode =
    activeExperiment?.execution_mode === 'synthetic'
      ? 'SYNTHETIC'
      : activeExperiment?.execution_mode
        ? 'EMPIRICAL'
        : null;

  return (
    <header className="border-b border-slate-800 bg-slate-900/90 backdrop-blur sticky top-0 z-50">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          {/* Logo & Title */}
          <div className="flex items-center space-x-3 cursor-pointer" onClick={() => onTabChange('dashboard')}>
            <div className="p-2 bg-blue-600/20 border border-blue-500/40 rounded-lg text-blue-400">
              <Radio className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <span className="text-lg font-bold tracking-tight text-white font-mono">OceanX</span>
                <span className="text-xs px-2 py-0.5 rounded bg-blue-950 text-blue-400 border border-blue-800 font-mono">
                  v{health?.version ?? '0.5.0'}
                </span>
              </div>
              <p className="text-xs text-slate-400 font-medium">Representation-Aware Stability Analysis</p>
            </div>
          </div>

          {/* Health, Auth & Engine Status */}
          <div className="flex items-center space-x-2 sm:space-x-3 text-xs">
            <button
              type="button"
              onClick={onOpenAuthModal}
              data-testid="auth-session-button"
              className={`flex items-center space-x-1.5 px-2.5 py-1 rounded border font-mono transition ${
                authCredentials
                  ? 'bg-emerald-950/50 border-emerald-700/60 text-emerald-300 hover:bg-emerald-900/50'
                  : 'bg-amber-950/60 border-amber-700/60 text-amber-300 hover:bg-amber-900/60'
              }`}
              title="Manage session API key and tenant authentication context"
            >
              {authCredentials ? <KeyRound className="w-3.5 h-3.5" /> : <Lock className="w-3.5 h-3.5" />}
              <span>
                {authCredentials
                  ? `Session ${maskApiKey(authCredentials.apiKey)}${authCredentials.tenantId ? ` (${authCredentials.tenantId})` : ''}`
                  : 'Authenticate API'}
              </span>
            </button>

            <div className="hidden sm:flex items-center space-x-2 px-3 py-1 rounded bg-slate-950 border border-slate-800">
              <span
                className={`w-2 h-2 rounded-full ${
                  healthLoading
                    ? 'bg-amber-400 animate-ping'
                    : health?.status === 'healthy'
                      ? 'bg-emerald-400'
                      : 'bg-rose-400'
                }`}
              />
              <span className="text-slate-400 font-mono">Engine:</span>
              <span className="text-slate-200 font-medium font-mono">
                {health?.scientific_engine || (healthLoading ? 'Connecting...' : 'Offline')}
              </span>
            </div>

            {activeExperimentId && (
              <div className="hidden md:flex items-center space-x-1.5 px-2.5 py-1 rounded bg-blue-950/60 border border-blue-800/60 text-blue-300 font-mono text-[11px]">
                <span className="text-blue-400 font-semibold">EXP:</span>
                <span className="truncate max-w-[120px]">{activeExperimentId}</span>
              </div>
            )}
          </div>
        </div>

        {/* Tab Strip */}
        <nav aria-label="Workspace sections" className="flex space-x-1 overflow-x-auto pb-1 scrollbar-none">
          {navItems.map((item) => {
            const isActive = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onTabChange(item.id)}
                className={`flex items-center space-x-1.5 px-2.5 py-2 text-[11px] font-medium rounded-t border-b-2 transition-all whitespace-nowrap ${
                  isActive
                    ? 'border-blue-500 text-blue-400 bg-slate-800/60 font-semibold'
                    : 'border-transparent text-slate-400 hover:text-slate-200 hover:bg-slate-800/30'
                }`}
              >
                {item.icon}
                <span>{item.label}</span>
                {item.badge && (
                  <span
                    className={`ml-1 px-1.5 py-0.2 text-[9px] font-mono rounded font-bold ${
                      item.badge === 'RUNNING'
                        ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40 animate-pulse'
                        : 'bg-blue-500/20 text-blue-300 border border-blue-500/40'
                    }`}
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {/* Active Researcher Context Strip */}
        <div
          data-testid="active-context-bar"
          className="border-t border-slate-800/70 py-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-slate-400"
        >
          <div className="flex flex-wrap items-center gap-3">
            <span>
              Dataset: <strong className="text-slate-200">{activeExperiment?.dataset_name || 'NOAA OISST v2.1 (0.25° Daily)'}</strong>
            </span>
            <span>
              Active Run:{' '}
              <strong className="text-slate-200">
                {activeExperiment ? `${activeExperiment.name} (${activeExperiment.experiment_id.slice(0, 12)})` : activeExperimentId || 'None selected'}
              </strong>
            </span>
          </div>
          <div className="flex items-center gap-2">
            {activeExperiment?.status && (
              <span className="px-1.5 py-0.5 rounded bg-slate-950 border border-slate-700 text-slate-200 text-[10px]">
                STATE: {activeExperiment.status}
              </span>
            )}
            {evidenceMode && (
              <span
                className={`px-1.5 py-0.5 rounded border text-[10px] font-bold ${
                  evidenceMode === 'SYNTHETIC'
                    ? 'bg-amber-950/50 border-amber-700/60 text-amber-300'
                    : 'bg-emerald-950/50 border-emerald-700/60 text-emerald-300'
                }`}
              >
                {evidenceMode === 'SYNTHETIC' ? 'SYNTHETIC EVIDENCE' : 'EMPIRICAL EVIDENCE'}
              </span>
            )}
          </div>
        </div>
      </div>
    </header>
  );
};
