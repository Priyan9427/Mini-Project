import React from 'react';
import { statusLabel, statusTone, type StatusTone } from '../utils/investigationPresentation';

const TONE_CLASSES: Record<StatusTone, string> = {
  positive: 'border-emerald-600/60 bg-emerald-950/30 text-emerald-300',
  warning: 'border-amber-600/60 bg-amber-950/30 text-amber-300',
  inconclusive: 'border-purple-600/60 bg-purple-950/30 text-purple-300',
  negative: 'border-rose-600/60 bg-rose-950/30 text-rose-300',
  unsupported: 'border-orange-600/60 bg-orange-950/30 text-orange-300',
  neutral: 'border-slate-700 bg-slate-900/60 text-slate-300',
  baseline: 'border-cyan-600/60 bg-cyan-950/30 text-cyan-300',
};

interface StatusBadgeProps {
  status: string | null | undefined;
  tone?: StatusTone;
  label?: string;
  className?: string;
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({
  status,
  tone,
  label,
  className = '',
}) => (
  <span
    className={`inline-flex items-center rounded border px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wide ${TONE_CLASSES[tone ?? statusTone(status)]} ${className}`}
  >
    {label ?? statusLabel(status)}
  </span>
);
