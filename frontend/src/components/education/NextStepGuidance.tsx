import React from 'react';
import { ArrowRight } from 'lucide-react';

interface NextStepGuidanceProps {
  /** What to do next, in plain language. */
  label: React.ReactNode;
  /** Optional secondary line explaining why that is next. */
  hint?: string;
  onNavigate?: () => void;
  /** Renders as static text when no handler is supplied (informational screens). */
  className?: string;
}

/**
 * Tells the user what happens next in the scientific workflow. When a handler is
 * supplied it becomes a real navigation control, so the guidance is never a dead
 * end that duplicates the stepper.
 */
export const NextStepGuidance: React.FC<NextStepGuidanceProps> = ({
  label,
  hint,
  onNavigate,
  className = '',
}) => {
  const content = (
    <>
      <ArrowRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span className="font-semibold uppercase tracking-wide">Next</span>
      <span className="normal-case tracking-normal">{label}</span>
    </>
  );

  return (
    <div
      data-testid="next-step-guidance"
      data-interactive={onNavigate ? 'true' : 'false'}
      className={`flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] ${className}`}
    >
      {onNavigate ? (
        <button
          type="button"
          onClick={onNavigate}
          className="inline-flex items-center gap-1.5 rounded border border-blue-700/60 bg-blue-950/40 px-2 py-1 font-mono text-[10px] text-blue-200 hover:bg-blue-900/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
        >
          {content}
        </button>
      ) : (
        <span className="inline-flex items-center gap-1.5 rounded border border-slate-700/70 bg-slate-900/60 px-2 py-1 font-mono text-[10px] text-slate-300">
          {content}
        </span>
      )}
      {hint && <span className="text-[10px] text-slate-500">{hint}</span>}
    </div>
  );
};
