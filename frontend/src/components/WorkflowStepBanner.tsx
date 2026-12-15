import React from 'react';
import { DEMONSTRATION_STAGES } from './demonstrationStages';
import { isWorkflowStep, type WorkflowStep } from './navigationState';

interface WorkflowStepBannerProps {
  /** Active canonical step. Only shared-tab contenders render the banner. */
  activeStep?: WorkflowStep | null;
  onNavigateStep?: (step: WorkflowStep) => void;
}

/**
 * Visible step identity for the tabs that host multiple workflow steps.
 * It reuses the canonical titles already defined in DEMONSTRATION_STAGES and
 * never introduces scientific values of its own.
 */
export const WorkflowStepBanner: React.FC<WorkflowStepBannerProps> = ({
  activeStep,
  onNavigateStep,
}) => {
  if (activeStep == null) return null;

  const active = DEMONSTRATION_STAGES.find((stage) => stage.step === activeStep);
  if (!active) return null;

  const peers = DEMONSTRATION_STAGES.filter((stage) => stage.tab === active.tab);
  if (peers.length < 2) return null;

  return (
    <div
      data-testid="shared-step-banner"
      data-active-step={active.step}
      className="rounded-xl border border-blue-700/50 bg-blue-950/30 px-4 py-3 space-y-2"
    >
      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
        <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded bg-blue-500/20 text-blue-300 border border-blue-500/40">
          WORKFLOW STEP {active.step} OF {DEMONSTRATION_STAGES.length}
        </span>
        <span className="text-xs font-mono text-slate-400">[{active.category}]</span>
        <span className="text-sm font-semibold text-white">{active.title}</span>
        <span className="text-[11px] font-mono text-slate-500">
          Shared {active.tab} view
        </span>
      </div>
      <div
        className="flex flex-wrap items-center gap-1.5"
        role="group"
        aria-label={`Workflow steps sharing the ${active.tab} view`}
      >
        {peers.map((peer) => {
          const isActive = peer.step === active.step;
          const canNavigate = isWorkflowStep(peer.step) && Boolean(onNavigateStep);
          return (
            <button
              key={peer.step}
              type="button"
              disabled={!canNavigate}
              aria-current={isActive ? 'step' : undefined}
              onClick={() => {
                if (isWorkflowStep(peer.step)) onNavigateStep?.(peer.step);
              }}
              className={`px-2 py-1 rounded text-[11px] font-mono border transition ${
                isActive
                  ? 'bg-blue-600 text-white border-blue-400 font-semibold'
                  : 'bg-slate-900/70 text-slate-300 border-slate-700 hover:border-blue-500 hover:text-white disabled:opacity-70 disabled:hover:border-slate-700 disabled:hover:text-slate-300'
              }`}
              title={peer.title}
            >
              Step {peer.step}
            </button>
          );
        })}
      </div>
    </div>
  );
};
