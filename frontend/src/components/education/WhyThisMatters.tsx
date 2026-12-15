import React from 'react';
import { Compass } from 'lucide-react';

interface WhyThisMattersProps {
  children: React.ReactNode;
  label?: string;
  className?: string;
}

/**
 * Explains why a configuration, parameter, screen or action exists at all.
 * Used instead of burying the rationale in a tooltip.
 */
export const WhyThisMatters: React.FC<WhyThisMattersProps> = ({
  children,
  label = 'Why this matters',
  className = '',
}) => (
  <p
    data-testid="why-this-matters"
    className={`flex items-start gap-1.5 text-[11px] leading-relaxed text-slate-400 ${className}`}
  >
    <Compass className="mt-0.5 h-3.5 w-3.5 shrink-0 text-indigo-400/80" aria-hidden="true" />
    <span>
      <span className="mr-1 font-semibold text-slate-300">{label}:</span>
      {children}
    </span>
  </p>
);
