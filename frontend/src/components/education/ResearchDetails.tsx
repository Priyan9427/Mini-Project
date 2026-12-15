import React from 'react';
import { ChevronDown, Microscope } from 'lucide-react';
import { useViewMode } from '../../education/useViewMode';

interface ResearchDetailsProps {
  children: React.ReactNode;
  /** Summary text, e.g. "Research details" or "Method and assumptions". */
  title?: string;
  /** Open by default in Research View. Defaults to true. */
  openInResearch?: boolean;
  className?: string;
}

/**
 * Expandable advanced information: methodology, parameters, assumptions and
 * evidence identifiers. Research View opens it by default; Simple View keeps it
 * one click away so nothing is hidden, only deferred.
 */
export const ResearchDetails: React.FC<ResearchDetailsProps> = ({
  children,
  title = 'Research details',
  openInResearch = true,
  className = '',
}) => {
  const { isResearch, mode } = useViewMode();

  return (
    <details
      // Remount on mode change so the default open state follows the view.
      key={mode}
      open={isResearch && openInResearch}
      data-testid="research-details"
      data-open-in-research={openInResearch ? 'true' : 'false'}
      className={`group rounded-lg border border-slate-800 bg-slate-950/60 ${className}`}
    >
      <summary className="flex cursor-pointer list-none items-center gap-1.5 px-2.5 py-1.5 text-[11px] font-mono font-bold uppercase tracking-wide text-slate-400 hover:text-slate-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500">
        <Microscope className="h-3.5 w-3.5 shrink-0 text-cyan-400/80" aria-hidden="true" />
        <span>{title}</span>
        <ChevronDown
          className="ml-auto h-3.5 w-3.5 transition-transform group-open:rotate-180"
          aria-hidden="true"
        />
      </summary>
      <div className="space-y-2 border-t border-slate-800 px-2.5 py-2 text-[11px] leading-relaxed text-slate-300">
        {children}
      </div>
    </details>
  );
};
