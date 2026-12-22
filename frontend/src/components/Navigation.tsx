import React from 'react';
import { Radio, KeyRound } from 'lucide-react';
import type { Health } from '../api/client';
import { maskApiKey, type AuthCredentials } from '../api/authSession';

// All tabs the system has ever known — keeping old names for backwards compat with
// still-compiled but unused modules (education/, navigationState, tests).
export type ActiveTab =
  | 'dashboard'
  | 'configure'
  | 'monitor'
  | 'stability'
  | 'experiments'
  | 'about'
  | 'dataset'
  | 'sources'
  | 'representations'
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
  isRunning: boolean;
  authCredentials: AuthCredentials | null;
  onOpenAuthModal: () => void;
}

const TABS: { id: ActiveTab; label: string }[] = [
  { id: 'dashboard', label: 'Overview' },
  { id: 'configure', label: 'Run' },
  { id: 'dataset', label: 'Dataset' },
  { id: 'monitor', label: 'Monitor' },
  { id: 'stability', label: 'Results' },
  { id: 'experiments', label: 'History' },
  { id: 'evaluation', label: 'Investigations' },
  { id: 'reports', label: 'Admin' },
  { id: 'about', label: 'About' },
];

export const Navigation: React.FC<NavigationProps> = ({
  activeTab,
  onTabChange,
  health,
  healthLoading,
  isRunning,
  authCredentials,
  onOpenAuthModal,
}) => {
  const healthy = health?.status === 'healthy';

  return (
    <header className="sticky top-0 z-30 bg-slate-950 border-b border-slate-800">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-14 flex items-center gap-6">
        {/* Logo */}
        <div className="flex items-center gap-2 shrink-0">
          <Radio className="w-5 h-5 text-blue-400" />
          <span className="font-bold text-white tracking-tight text-sm">OceanX</span>
          <span
            className={`w-2 h-2 rounded-full ml-1 ${
              healthLoading
                ? 'bg-slate-600'
                : healthy
                ? 'bg-emerald-400'
                : 'bg-red-500'
            }`}
            title={healthLoading ? 'Checking...' : healthy ? 'API healthy' : 'API down'}
          />
        </div>

        {/* Tabs */}
        <nav className="flex items-center gap-1 flex-1 overflow-x-auto scrollbar-none">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              onClick={() => onTabChange(tab.id)}
              className={`relative px-3 py-1.5 rounded-md text-sm font-medium whitespace-nowrap transition-colors ${
                activeTab === tab.id
                  ? 'bg-blue-600/20 text-blue-300 border border-blue-600/40'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/60'
              }`}
            >
              {tab.label}
              {tab.id === 'monitor' && isRunning && (
                <span className="absolute -top-0.5 -right-0.5 w-2 h-2 rounded-full bg-amber-400 animate-pulse" />
              )}
            </button>
          ))}
        </nav>

        {/* Version badge */}
        <span className="hidden lg:block shrink-0 text-[11px] font-mono text-slate-600">
          v{health?.version ?? '0.6.0'}
        </span>

        {/* Auth button */}
        <button
          onClick={onOpenAuthModal}
          className="shrink-0 flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-mono border transition-colors
            border-slate-700 text-slate-400 hover:text-slate-200 hover:border-slate-600"
        >
          <KeyRound className="w-3 h-3" />
          {authCredentials ? (
            <span className="text-emerald-400">{maskApiKey(authCredentials.apiKey)}</span>
          ) : (
            <span>Auth</span>
          )}
        </button>
      </div>
    </header>
  );
};
