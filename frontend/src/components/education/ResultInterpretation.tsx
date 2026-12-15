import React from 'react';
import { CircleHelp, ShieldAlert, TriangleAlert } from 'lucide-react';
import { getClassificationMeaning } from '../../education/classificationMeanings';
import { useViewMode } from '../../education/useViewMode';

interface ResultInterpretationProps {
  /** What the result indicates, in plain language. */
  indicates: React.ReactNode;
  /** What evidence supports it. Optional. */
  supportedBy?: React.ReactNode;
  /** What it does not establish. Rendered as a warning list. */
  doesNotEstablish?: readonly string[];
  /** Optional limitations list. */
  limitations?: readonly string[];
  /**
   * Backend classification, when the block explains a classified result. The
   * canonical meaning is used so INCONCLUSIVE and FAILED cannot be mislabelled.
   */
  classification?: string | null;
  /** Section heading. Screens without a computed result use the second wording. */
  heading?: string;
  className?: string;
  testId?: string;
}

/**
 * Explains a result: what it indicates, what supports it, what it does not
 * establish, and which limitations apply.
 *
 * The component never computes, rounds or reclassifies anything. When a
 * classification is supplied it renders the canonical wording from
 * `education/classificationMeanings.ts`, which is guarded by tests.
 */
export const ResultInterpretation: React.FC<ResultInterpretationProps> = ({
  indicates,
  supportedBy,
  doesNotEstablish = [],
  limitations = [],
  classification,
  heading = 'What this result means',
  className = '',
  testId = 'result-interpretation',
}) => {
  const { isResearch } = useViewMode();
  const meaning = getClassificationMeaning(classification);

  return (
    <section
      data-testid={testId}
      data-classification={classification ?? undefined}
      aria-label="Result interpretation"
      className={`space-y-2 rounded-xl border border-slate-700/70 bg-slate-950/70 p-3 ${className}`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <CircleHelp className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
        <h3 className="text-[11px] font-mono font-bold uppercase tracking-wider text-slate-200">
          {heading}
        </h3>
        {meaning && (
          <span
            data-testid="result-interpretation-classification"
            data-tone={meaning.tone}
            className="rounded border border-slate-600/70 bg-slate-800/60 px-1.5 py-0.5 text-[9px] font-mono font-bold uppercase text-slate-200"
          >
            {meaning.label}
          </span>
        )}
      </div>

      {meaning && (
        <div data-testid="result-interpretation-canonical" className="space-y-1">
          <p className="text-xs font-semibold text-slate-100">{meaning.headline}</p>
          <p className="text-[11px] leading-relaxed text-slate-300">{meaning.detail}</p>
          {isResearch && (
            <p className="text-[11px] leading-relaxed text-slate-400">{meaning.research}</p>
          )}
        </div>
      )}

      <p data-testid="result-interpretation-indicates" className="text-[11px] leading-relaxed text-slate-300">
        <span className="font-semibold text-slate-200">What it indicates: </span>
        {indicates}
      </p>

      {supportedBy && (
        <p className="text-[11px] leading-relaxed text-slate-300">
          <span className="font-semibold text-slate-200">What supports it: </span>
          {supportedBy}
        </p>
      )}

      {doesNotEstablish.length > 0 && (
        <div data-testid="result-interpretation-not-established" className="space-y-1">
          <p className="flex items-center gap-1 text-[10px] font-mono font-bold uppercase tracking-wide text-orange-300">
            <ShieldAlert className="h-3 w-3" aria-hidden="true" />
            What it does not establish
          </p>
          <ul className="list-disc space-y-0.5 pl-4 text-[11px] leading-relaxed text-orange-100/90">
            {doesNotEstablish.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      {limitations.length > 0 && (
        <div className="space-y-1">
          <p className="flex items-center gap-1 text-[10px] font-mono font-bold uppercase tracking-wide text-amber-300">
            <TriangleAlert className="h-3 w-3" aria-hidden="true" />
            Limitations
          </p>
          <ul className="list-disc space-y-0.5 pl-4 text-[11px] leading-relaxed text-amber-100/90">
            {limitations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
};
