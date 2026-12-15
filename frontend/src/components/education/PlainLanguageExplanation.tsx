import React from 'react';
import { Info } from 'lucide-react';

interface PlainLanguageExplanationProps {
  /** The explanation itself. Keep it to one or two sentences. */
  children: React.ReactNode;
  /** Optional short label rendered before the text. */
  label?: string;
  variant?: 'default' | 'muted';
  className?: string;
  testId?: string;
}

/**
 * A short, everyday-English explanation placed directly beneath a title, metric
 * or section. It never replaces the research explanation - `ResearchDetails` and
 * `TermHelp` carry the formal version.
 */
export const PlainLanguageExplanation: React.FC<PlainLanguageExplanationProps> = ({
  children,
  label,
  variant = 'default',
  className = '',
  testId = 'plain-language-explanation',
}) => (
  <p
    data-testid={testId}
    className={`flex items-start gap-1.5 text-xs leading-relaxed ${
      variant === 'muted' ? 'text-slate-400' : 'text-slate-300'
    } ${className}`}
  >
    <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-400/80" aria-hidden="true" />
    <span>
      {label && <span className="mr-1 font-semibold text-slate-200">{label}</span>}
      {children}
    </span>
  </p>
);
