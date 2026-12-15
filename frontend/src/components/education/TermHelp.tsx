import React, { useId, useState } from 'react';
import { HelpCircle } from 'lucide-react';
import { GLOSSARY, type GlossaryEntry } from '../../education/glossary';
import { IMPLEMENTATION_STATUS_CLASSES, IMPLEMENTATION_STATUS_LABELS } from '../../education/glossaryTypes';
import { useViewMode } from '../../education/useViewMode';

interface TermHelpProps {
  /** Glossary id. Unknown ids are a programming error and render nothing. */
  term: string;
  /** Override the visible text; defaults to the Simple or Research label. */
  label?: string;
  /** Force a mode instead of following the global view mode. */
  mode?: 'simple' | 'research';
  className?: string;
}

/**
 * Contextual explanation for one scientific term.
 *
 * The glossary is the single source of wording: this component never contains
 * its own copy of an explanation, so Simple View and Research View cannot drift
 * apart and tests can compare what is rendered against `GLOSSARY`.
 */
export const TermHelp: React.FC<TermHelpProps> = ({ term, label, mode, className = '' }) => {
  const { mode: globalMode } = useViewMode();
  const activeMode = mode ?? globalMode;
  const entry: GlossaryEntry | undefined = GLOSSARY[term];
  const [open, setOpen] = useState(false);
  const panelId = useId();

  if (!entry) return null;

  const visibleLabel = label ?? (activeMode === 'simple' ? entry.simpleLabel : entry.formal);

  return (
    <span className={`inline-flex flex-wrap items-baseline gap-1 align-baseline ${className}`}>
      <span className="text-slate-200">{visibleLabel}</span>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-controls={panelId}
        aria-label={`Explain: ${entry.formal}`}
        data-testid="term-help"
        data-term={entry.id}
        data-term-mode={activeMode}
        className="inline-flex items-center gap-0.5 rounded border border-slate-700/70 bg-slate-900/70 px-1 py-0.5 text-[9px] font-mono text-slate-400 hover:border-cyan-700/60 hover:text-cyan-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
      >
        <HelpCircle className="h-3 w-3" aria-hidden="true" />
        <span>{open ? 'hide' : 'what?'}</span>
      </button>

      {open && (
        <span
          id={panelId}
          role="group"
          aria-label={`Explanation of ${entry.formal}`}
          data-testid="term-help-panel"
          data-term={entry.id}
          className="mt-1 block w-full rounded-lg border border-slate-700/70 bg-slate-950/80 p-2.5 text-[11px] leading-relaxed text-slate-300"
        >
          <span className="mb-1 flex flex-wrap items-center gap-1.5">
            <span className="font-mono text-[10px] uppercase tracking-wide text-slate-400">
              {entry.formal}
            </span>
            <span
              data-testid="term-help-status"
              data-term-status={entry.status}
              className={`rounded border px-1 py-0.5 text-[9px] font-mono font-bold uppercase ${IMPLEMENTATION_STATUS_CLASSES[entry.status]}`}
            >
              {IMPLEMENTATION_STATUS_LABELS[entry.status]}
            </span>
          </span>

          <span data-testid="term-help-simple" className="block">
            <span className="font-semibold text-slate-200">Simple: </span>
            {entry.simple}
          </span>
          <span data-testid="term-help-research" className="mt-1 block">
            <span className="font-semibold text-slate-200">Research: </span>
            {entry.research}
          </span>
          {entry.example && (
            <span data-testid="term-help-example" className="mt-1 block text-slate-400">
              <span className="font-semibold text-slate-300">Example: </span>
              {entry.example}
            </span>
          )}
          <span className="mt-1 block text-slate-400">
            <span className="font-semibold text-slate-300">Why OceanX uses it: </span>
            {entry.why}
          </span>
          {entry.caveat && (
            <span
              data-testid="term-help-caveat"
              className="mt-1 block rounded border border-amber-800/50 bg-amber-950/20 p-1.5 text-amber-200/90"
            >
              {entry.caveat}
            </span>
          )}
          <span className="mt-1 block text-[10px] font-mono text-slate-500">{entry.source}</span>
        </span>
      )}
    </span>
  );
};
