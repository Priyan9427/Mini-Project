import React from 'react';
import { BookOpen, GraduationCap } from 'lucide-react';
import { useViewMode } from '../../education/useViewMode';
import { VIEW_MODE_DESCRIPTIONS, VIEW_MODE_LABELS, type ViewMode } from '../../education/viewMode';

interface ViewModeToggleProps {
  className?: string;
  /** Compact variant for the header. */
  variant?: 'compact' | 'full';
}

const OPTIONS: { id: ViewMode; icon: React.ReactNode }[] = [
  { id: 'simple', icon: <BookOpen className="h-3 w-3" aria-hidden="true" /> },
  { id: 'research', icon: <GraduationCap className="h-3 w-3" aria-hidden="true" /> },
];

/**
 * Persistent Simple / Research View selector.
 *
 * One control, always visible in the header. It changes presentation only: no
 * query is refetched, no experiment is re-run and no stored result is altered.
 */
export const ViewModeToggle: React.FC<ViewModeToggleProps> = ({
  className = '',
  variant = 'compact',
}) => {
  const { mode, setMode } = useViewMode();
  const isFull = variant === 'full';

  return (
    <div
      data-testid="view-mode-toggle"
      data-view-mode={mode}
      role="group"
      aria-label="Explanation detail level"
      className={`inline-flex items-center gap-1 rounded-lg border border-slate-700/70 bg-slate-950/70 p-0.5 ${className}`}
    >
      {OPTIONS.map((option) => {
        const selected = mode === option.id;
        return (
          <button
            key={option.id}
            type="button"
            onClick={() => setMode(option.id)}
            aria-pressed={selected}
            aria-label={VIEW_MODE_LABELS[option.id]}
            data-testid={`view-mode-${option.id}`}
            title={VIEW_MODE_DESCRIPTIONS[option.id]}
            className={`inline-flex items-center gap-1 rounded px-1.5 py-1 text-[10px] font-mono font-bold uppercase tracking-wide transition focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
              selected
                ? 'bg-blue-600/25 text-blue-200 border border-blue-500/50'
                : 'border border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            {option.icon}
            {/* Labels return from 380px upwards, where the header still has room
                between the logo and the collapsed session chip. Below that the
                icons carry the control with an explicit aria-label. */}
            <span className={isFull ? '' : 'hidden min-[380px]:inline'}>
              {VIEW_MODE_LABELS[option.id]}
            </span>
          </button>
        );
      })}
    </div>
  );
};
