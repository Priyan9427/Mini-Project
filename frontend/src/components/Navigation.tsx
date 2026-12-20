import React, { useCallback, useEffect, useRef, useState } from 'react';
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
  Keyboard,
  Lock,
  History,
  FileText,
  GitBranch,
  FlaskConical,
  BarChart3,
  ChevronLeft,
  ChevronRight,
  Info,
} from 'lucide-react';
import type { ExperimentSummary, Health } from '../api/client';
import { maskApiKey, type AuthCredentials } from '../api/authSession';
import { WORKFLOW_TABS, WORKSPACE_TABS } from './navigationState';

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
  | 'evaluation'
  | 'about';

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
  onOpenShortcutsModal?: () => void;
}

/**
 * Presentation metadata only. The tab *order* is never defined here: it is
 * derived from `WORKFLOW_TABS` and `WORKSPACE_TABS`, which are themselves
 * derived from the single canonical `DEMONSTRATION_STAGES` definition. Adding
 * a tab without a label is a compile error, and reordering the workflow is a
 * one-place change.
 */
const TAB_PRESENTATION: Record<ActiveTab, { label: string; icon: React.ReactNode }> = {
  dashboard: { label: 'Overview', icon: <Compass className="w-3.5 h-3.5" /> },
  dataset: { label: 'Dataset Explorer', icon: <Database className="w-3.5 h-3.5" /> },
  representations: { label: 'Representations', icon: <Layers className="w-3.5 h-3.5" /> },
  stability: { label: 'Stability Analysis', icon: <Scale className="w-3.5 h-3.5" /> },
  attribution: { label: 'Attribution', icon: <GitBranch className="w-3.5 h-3.5" /> },
  sources: { label: 'Multisource', icon: <Radio className="w-3.5 h-3.5" /> },
  interpretation: { label: 'Interpretation', icon: <Scale className="w-3.5 h-3.5" /> },
  provenance: { label: 'Provenance', icon: <ShieldCheck className="w-3.5 h-3.5" /> },
  experiments: { label: 'Experiments', icon: <History className="w-3.5 h-3.5" /> },
  configure: { label: 'Configure Experiment', icon: <Sliders className="w-3.5 h-3.5" /> },
  monitor: { label: 'Execution Monitor', icon: <Activity className="w-3.5 h-3.5" /> },
  reports: { label: 'Reports', icon: <FileText className="w-3.5 h-3.5" /> },
  workbench: { label: 'Research Workbench', icon: <FlaskConical className="w-3.5 h-3.5" /> },
  evaluation: { label: 'Evaluation', icon: <BarChart3 className="w-3.5 h-3.5" /> },
  about: { label: 'About', icon: <Info className="w-3.5 h-3.5" /> },
};

interface NavigationItem {
  id: ActiveTab;
  label: string;
  icon: React.ReactNode;
  badge?: string;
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
  onOpenShortcutsModal,
}) => {
  // Scientific sections follow the canonical workflow order; supporting
  // workspace tools are a separate, visually distinct group.
  const workflowItems: NavigationItem[] = WORKFLOW_TABS.map((id) => ({ id, ...TAB_PRESENTATION[id] }));
  const toolItems: NavigationItem[] = WORKSPACE_TABS.map((id) => ({
    id,
    ...TAB_PRESENTATION[id],
    badge:
      id === 'monitor' ? (isRunning ? 'RUNNING' : activeExperimentId ? 'ACTIVE' : undefined) : undefined,
  }));

  const evidenceMode =
    activeExperiment?.execution_mode === 'synthetic'
      ? 'SYNTHETIC'
      : activeExperiment?.execution_mode
        ? 'EMPIRICAL'
        : null;

  const navRef = useRef<HTMLElement | null>(null);
  const [scrollState, setScrollState] = useState({
    hasOverflow: false,
    canScrollLeft: false,
    canScrollRight: false,
  });

  const updateScrollState = useCallback(() => {
    const el = navRef.current;
    if (!el) return;
    const maxScroll = el.scrollWidth - el.clientWidth;
    const next = {
      hasOverflow: maxScroll > 1,
      canScrollLeft: el.scrollLeft > 1,
      canScrollRight: maxScroll > 1 && el.scrollLeft < maxScroll - 1,
    };
    setScrollState((previous) =>
      previous.hasOverflow === next.hasOverflow &&
      previous.canScrollLeft === next.canScrollLeft &&
      previous.canScrollRight === next.canScrollRight
        ? previous
        : next
    );
  }, []);

  // Reveal the active tab without scrolling the page.
  const revealActiveTab = useCallback(() => {
    const el = navRef.current;
    if (!el) return;
    const active = el.querySelector<HTMLElement>('[data-active-tab="true"]');
    if (!active) return;
    const navRect = el.getBoundingClientRect();
    const tabRect = active.getBoundingClientRect();
    if (tabRect.left < navRect.left) {
      el.scrollLeft -= navRect.left - tabRect.left + 8;
    } else if (tabRect.right > navRect.right) {
      el.scrollLeft += tabRect.right - navRect.right + 8;
    }
  }, []);

  useEffect(() => {
    const el = navRef.current;
    if (!el) return;
    const handleResize = () => {
      updateScrollState();
      revealActiveTab();
    };
    updateScrollState();
    el.addEventListener('scroll', updateScrollState, { passive: true });
    const observer =
      typeof ResizeObserver === 'function' ? new ResizeObserver(handleResize) : null;
    observer?.observe(el);
    window.addEventListener('resize', handleResize);
    return () => {
      el.removeEventListener('scroll', updateScrollState);
      observer?.disconnect();
      window.removeEventListener('resize', handleResize);
    };
  }, [updateScrollState, revealActiveTab]);

  useEffect(() => {
    revealActiveTab();
    updateScrollState();
  }, [activeTab, revealActiveTab, updateScrollState]);

  // Vertical wheel/trackpad gestures scroll the strip horizontally while the
  // pointer is over it; native horizontal gestures keep working unchanged.
  useEffect(() => {
    const el = navRef.current;
    if (!el) return;
    const onWheel = (event: WheelEvent) => {
      const maxScroll = el.scrollWidth - el.clientWidth;
      if (maxScroll <= 1) return;
      if (Math.abs(event.deltaY) <= Math.abs(event.deltaX)) return;
      event.preventDefault();
      el.scrollLeft += event.deltaY;
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, []);

  const scrollTabs = (direction: -1 | 1) => {
    const el = navRef.current;
    if (!el) return;
    const amount = Math.max(140, Math.round(el.clientWidth * 0.7));
    const delta = direction * amount;
    if (typeof el.scrollBy === 'function') {
      el.scrollBy({ left: delta, behavior: 'smooth' });
    } else {
      el.scrollLeft += delta;
    }
    updateScrollState();
  };

  const handleNavKeyDown = (event: React.KeyboardEvent<HTMLElement>) => {
    const el = navRef.current;
    if (!el) return;
    const maxScroll = el.scrollWidth - el.clientWidth;
    if (maxScroll <= 1) return;
    if (event.key === 'ArrowRight') {
      event.preventDefault();
      el.scrollLeft = Math.min(maxScroll, el.scrollLeft + 120);
    } else if (event.key === 'ArrowLeft') {
      event.preventDefault();
      el.scrollLeft = Math.max(0, el.scrollLeft - 120);
    } else if (event.key === 'Home') {
      event.preventDefault();
      el.scrollLeft = 0;
    } else if (event.key === 'End') {
      event.preventDefault();
      el.scrollLeft = maxScroll;
    }
  };

  const renderTab = (item: NavigationItem) => {
    const isActive = activeTab === item.id;
    return (
      <button
        key={item.id}
        type="button"
        onClick={() => onTabChange(item.id)}
        aria-current={isActive ? 'page' : undefined}
        data-active-tab={isActive ? 'true' : undefined}
        data-nav-tab={item.id}
        className={`shrink-0 flex items-center space-x-1.5 px-2.5 py-2 text-[11px] font-medium rounded-t border-b-2 transition-all whitespace-nowrap focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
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
  };

  return (
    <header className="border-b border-slate-800 bg-slate-900/90 backdrop-blur sticky top-0 z-50">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          {/* Logo & Title */}
          <button
            type="button"
            aria-label="Go to OceanX dashboard overview"
            onClick={() => onTabChange('dashboard')}
            className="flex min-w-0 items-center space-x-3 rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2 focus-visible:ring-offset-slate-900"
          >
            <div className="p-2 bg-blue-600/20 border border-blue-500/40 rounded-lg text-blue-400 shrink-0">
              <Radio className="w-5 h-5" />
            </div>
            <div className="min-w-0 text-left">
              <div className="flex items-center space-x-2">
                <span className="text-lg font-bold tracking-tight text-white font-mono">OceanX</span>
                <span className="text-xs px-2 py-0.5 rounded bg-blue-950 text-blue-400 border border-blue-800 font-mono">
                  v{health?.version ?? '0.5.0'}
                </span>
              </div>
              {/* The tagline wraps to two lines on narrow screens and steals the
                  space the session chip needs, so it appears from sm upwards. */}
              <p className="hidden sm:block text-xs text-slate-400 font-medium">
                Representation-Aware Stability Analysis
              </p>
            </div>
          </button>

          {/* Health, Auth & Engine Status */}
          <div className="flex min-w-0 shrink-0 items-center space-x-2 sm:space-x-3 text-xs">
            {onOpenShortcutsModal && (
              <button
                type="button"
                onClick={onOpenShortcutsModal}
                aria-label="Keyboard shortcuts"
                title="Keyboard shortcuts (?)"
                className="hidden sm:flex items-center space-x-1 px-2 py-1 rounded border border-slate-700 bg-slate-900 text-slate-400 hover:text-slate-200 hover:bg-slate-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 transition font-mono text-[11px]"
              >
                <Keyboard className="w-3.5 h-3.5" />
                <span>?</span>
              </button>
            )}
            <button
              type="button"
              onClick={onOpenAuthModal}
              data-testid="auth-session-button"
              className={`flex min-w-0 max-w-[46vw] sm:max-w-none shrink-0 items-center space-x-1.5 px-2.5 py-1 rounded border font-mono transition ${
                authCredentials
                  ? 'bg-emerald-950/50 border-emerald-700/60 text-emerald-300 hover:bg-emerald-900/50'
                  : 'bg-amber-950/60 border-amber-700/60 text-amber-300 hover:bg-amber-900/60'
              }`}
              title="Manage session API key and tenant authentication context"
            >
              {authCredentials ? <KeyRound className="w-3.5 h-3.5 shrink-0" /> : <Lock className="w-3.5 h-3.5 shrink-0" />}
              {/* Below sm the masked key and tenant would truncate to "Session…",
                  so collapse to the plain word; the full context returns at sm+. */}
              <span className="truncate">
                <span className="sm:hidden">{authCredentials ? 'Session' : 'Sign in'}</span>
                <span className="hidden sm:inline">
                  {authCredentials
                    ? `Session ${maskApiKey(authCredentials.apiKey)}${authCredentials.tenantId ? ` (${authCredentials.tenantId})` : ''}`
                    : 'Authenticate API'}
                </span>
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

        {/* Tab Strip: scientific workflow first, supporting workspace tools second */}
        <div className="flex items-center gap-1.5">
          {scrollState.hasOverflow && (
            <button
              type="button"
              data-testid="tab-scroll-left"
              aria-label="Scroll workspace tabs left"
              onClick={() => scrollTabs(-1)}
              disabled={!scrollState.canScrollLeft}
              className="shrink-0 p-1.5 rounded border border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800 hover:text-white disabled:opacity-30 disabled:cursor-not-allowed focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
            </button>
          )}
          <nav
            ref={navRef}
            aria-label="Primary sections"
            tabIndex={0}
            onKeyDown={handleNavKeyDown}
            className="flex flex-1 min-w-0 space-x-1 overflow-x-auto py-1 scrollbar-none focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/60 rounded"
          >
            <div
              role="group"
              aria-label="Scientific workflow"
              data-testid="workflow-nav-group"
              className="flex flex-none items-center space-x-1"
            >
              <span
                data-testid="workflow-tab-label"
                aria-hidden="true"
                className="hidden lg:inline shrink-0 pr-1 text-[10px] font-mono font-bold tracking-wider text-blue-400/80"
              >
                WORKFLOW
              </span>
              {workflowItems.map(renderTab)}
            </div>
            <span
              aria-hidden="true"
              data-testid="navigation-group-divider"
              className="mx-1 h-4 w-px shrink-0 self-center bg-slate-700"
            />
            <div
              role="group"
              aria-label="Supporting workspace tools"
              data-testid="workspace-nav-group"
              className="flex flex-none items-center space-x-1"
            >
              <span
                data-testid="workspace-tab-label"
                aria-hidden="true"
                className="hidden lg:inline shrink-0 px-1 text-[10px] font-mono font-bold tracking-wider text-slate-500"
              >
                WORKSPACE
              </span>
              {toolItems.map(renderTab)}
            </div>
          </nav>
          {scrollState.hasOverflow && (
            <button
              type="button"
              data-testid="tab-scroll-right"
              aria-label="Scroll workspace tabs right"
              onClick={() => scrollTabs(1)}
              disabled={!scrollState.canScrollRight}
              className="shrink-0 p-1.5 rounded border border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800 hover:text-white disabled:opacity-30 disabled:cursor-not-allowed focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
            >
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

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
