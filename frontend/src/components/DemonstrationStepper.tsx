import React, { useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Sparkles,
  Maximize2,
  Minimize2,
} from 'lucide-react';
import type { ExperimentSummary } from '../api/client';
import { DEMONSTRATION_STAGES } from './demonstrationStages';
import { isWorkflowStep, type WorkflowStep } from './navigationState';

interface DemonstrationStepperProps {
  currentStep: WorkflowStep | null;
  onNavigateStep: (step: WorkflowStep) => void;
  activeExperimentId: string | null;
  activeExperiment?: ExperimentSummary | null;
  onLaunchDemoStudy?: () => void;
}

export const DemonstrationStepper: React.FC<DemonstrationStepperProps> = ({
  currentStep,
  onNavigateStep,
  activeExperimentId,
  activeExperiment,
  onLaunchDemoStudy,
}) => {
  const [collapsed, setCollapsed] = useState(false);

  if (currentStep === null) {
    return null;
  }

  const stageIndex = DEMONSTRATION_STAGES.findIndex((stage) => stage.step === currentStep);
  const resolvedIndex = stageIndex >= 0 ? stageIndex : 0;
  const activeStage = DEMONSTRATION_STAGES[resolvedIndex];
  const isRefPilotActive = activeExperimentId === 'exp_noaa_oisst_20210101_20251231';
  const activeModeLabel =
    activeExperiment?.execution_mode === 'synthetic'
      ? 'SYNTHETIC RUN'
      : activeExperiment
        ? 'EMPIRICAL RUN'
        : 'NO ACTIVE RUN';

  const handlePrev = () => {
    if (resolvedIndex > 0) {
      const previous = DEMONSTRATION_STAGES[resolvedIndex - 1];
      if (isWorkflowStep(previous.step)) onNavigateStep(previous.step);
    }
  };

  const handleNext = () => {
    if (resolvedIndex < DEMONSTRATION_STAGES.length - 1) {
      const next = DEMONSTRATION_STAGES[resolvedIndex + 1];
      if (isWorkflowStep(next.step)) onNavigateStep(next.step);
    }
  };

  const handleJump = (step: number) => {
    if (!isWorkflowStep(step)) return;
    const target = DEMONSTRATION_STAGES.find((s) => s.step === step);
    if (target) {
      onNavigateStep(step);
    }
  };

  return (
    <div
      data-testid="demonstration-stepper"
      className="border-b border-blue-900/60 bg-gradient-to-r from-slate-950 via-slate-900 to-blue-950/40 text-slate-200 transition-all"
    >
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-2.5">
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
          {/* Left: Stage Title & Indicator */}
          <div className="flex items-center space-x-3">
            <div className="flex items-center space-x-2">
              <span className="p-1.5 rounded-lg bg-blue-600/20 text-blue-400 border border-blue-500/30">
                <Sparkles className="w-4 h-4" />
              </span>
              <div>
                <div className="flex items-center space-x-2">
                  <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-blue-950/80 text-blue-300 border border-blue-800 font-bold">
                    STEP {activeStage.step} OF {DEMONSTRATION_STAGES.length}
                  </span>
                  <span className="text-xs font-mono text-slate-400 hidden sm:inline">
                    [{activeStage.category}]
                  </span>
                </div>
                <h3 className="text-sm font-bold text-white tracking-tight flex items-center space-x-2">
                  <span>{activeStage.title}</span>
                </h3>
              </div>
            </div>
          </div>

          {/* Middle: Key Metric Pill + Active Context Guard */}
          <div className="hidden xl:flex items-center space-x-2 px-3 py-1 rounded-full bg-slate-950/80 border border-slate-800 text-xs font-mono">
            <span className="text-slate-400">
              {isRefPilotActive ? 'Baseline reference:' : '5Y Reference Guide:'}
            </span>
            <span className="font-semibold text-emerald-300">{activeStage.keyMetric}</span>
            {activeExperiment && !isRefPilotActive && (
              <span
                data-testid="stepper-active-run-mismatch"
                className="ml-1 px-1.5 py-0.5 rounded bg-amber-950/70 text-amber-300 border border-amber-700/60 text-[10px]"
              >
                Viewing {activeExperiment.name} ({activeModeLabel})
              </span>
            )}
          </div>

          {/* Right: Controls (Prev / Next / Jump / Toggle) */}
          <div className="flex flex-wrap items-center gap-2 xl:flex-nowrap xl:shrink-0">
            {onLaunchDemoStudy && (
              <button
                type="button"
                onClick={onLaunchDemoStudy}
                className="hidden sm:inline-flex items-center px-2 py-1 rounded bg-purple-950/80 hover:bg-purple-900 border border-purple-800 text-[11px] font-mono text-purple-300"
                title="Activate 5-Year BoB Observational Study"
              >
                {activeExperimentId === 'exp_noaa_oisst_20210101_20251231' ? 'BoB Pilot Active' : 'Select BoB Pilot'}
              </button>
            )}
            <select
              value={activeStage.step}
              onChange={(e) => handleJump(Number(e.target.value))}
              aria-label="Jump to scientific workflow stage"
              className="min-w-0 max-w-full px-2.5 py-1 rounded bg-slate-900 border border-slate-700 text-xs font-mono text-slate-200 focus:outline-none focus:border-blue-500"
              title="Jump to scientific workflow stage"
            >
              {DEMONSTRATION_STAGES.map((s) => (
                <option key={s.step} value={s.step}>
                  {s.step}. {s.title}
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={handlePrev}
              disabled={resolvedIndex === 0}
              className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed text-slate-200 border border-slate-700 transition"
              title="Previous Step"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>

            <button
              type="button"
              onClick={handleNext}
              disabled={resolvedIndex === DEMONSTRATION_STAGES.length - 1}
              className="inline-flex items-center space-x-1 px-3 py-1.5 rounded bg-blue-600 hover:bg-blue-500 disabled:opacity-40 disabled:cursor-not-allowed text-xs font-mono text-white transition font-medium"
              title="Next Step"
            >
              <span>Next</span>
              <ChevronRight className="w-3.5 h-3.5" />
            </button>

            <button
              type="button"
              onClick={() => setCollapsed(!collapsed)}
              className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-400 hover:text-slate-200 border border-slate-700 transition"
              title={collapsed ? 'Expand Stepper Details' : 'Collapse Stepper Details'}
            >
              {collapsed ? <Maximize2 className="w-3.5 h-3.5" /> : <Minimize2 className="w-3.5 h-3.5" />}
            </button>
          </div>
        </div>

        {/* Narrative Description & Stage Dots (Visible when expanded) */}
        {!collapsed && (
          <div className="mt-2.5 pt-2 border-t border-slate-800/80 flex flex-col md:flex-row md:items-center md:justify-between gap-2 text-xs">
            <div className="space-y-1">
              <span
                data-testid="stepper-value-source"
                className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[9px] font-mono font-bold uppercase tracking-wide ${
                  isRefPilotActive
                    ? 'border-blue-700/60 bg-blue-950/50 text-blue-300'
                    : 'border-slate-600/70 bg-slate-800/70 text-slate-300'
                }`}
              >
                {isRefPilotActive ? 'Baseline reference — 5Y pilot' : 'Reference guide — not a live result'}
              </span>
              <p className="text-slate-300 font-sans leading-relaxed text-[11px] sm:text-xs">
                {activeStage.shortSummary}
              </p>
            </div>

            {/* Visual Step Progress Bar */}
            <div className="flex items-center space-x-1 shrink-0">
              {DEMONSTRATION_STAGES.map((s) => (
                <button
                  key={s.step}
                  type="button"
                  onClick={() => handleJump(s.step)}
                  className={`w-4 h-1.5 rounded-full transition-all ${
                    s.step === activeStage.step
                      ? 'bg-blue-400 w-6'
                      : s.step < activeStage.step
                      ? 'bg-emerald-500/80'
                      : 'bg-slate-700 hover:bg-slate-600'
                  }`}
                  title={`${s.step}. ${s.title}`}
                />
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
