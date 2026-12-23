import React from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Info,
  Users,
  BookOpen,
  FlaskConical,
  Radio,
  Layers,
  ShieldAlert,
  CheckCircle,
} from 'lucide-react';
import { api } from '../api/client';

export const AboutView: React.FC = () => {
  const { data: calStatus } = useQuery({
    queryKey: ['calibrationStatus'],
    queryFn: api.getCalibrationStatus,
    staleTime: 300000,
  });
  return (
    <div className="max-w-4xl mx-auto py-8 px-4 sm:px-6 lg:px-8 space-y-8">
      {/* Header */}
      <div className="border-b border-slate-800 pb-6">
        <div className="flex items-center space-x-2 text-xs font-mono text-blue-400 mb-2">
          <Info className="w-4 h-4" />
          <span>ABOUT OCEANX</span>
        </div>
        <div className="flex items-center space-x-4">
          <div className="p-3 bg-blue-600/20 border border-blue-500/40 rounded-xl">
            <Radio className="w-8 h-8 text-blue-400" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-white tracking-tight">OceanX</h1>
            <p className="text-sm text-slate-400 font-mono">
              Representation-Aware Sea-Surface Temperature Stability Analysis
            </p>
            <span className="inline-block mt-1 px-2 py-0.5 rounded bg-blue-950 text-blue-400 border border-blue-800 font-mono text-xs">
              v0.6.0
            </span>
          </div>
        </div>
      </div>

      {/* Scientific Status Banner — live from /calibration-status */}
      <div className="rounded-xl border border-amber-700/60 bg-amber-950/25 p-4 flex items-start space-x-2 text-xs text-amber-200 font-mono">
        <ShieldAlert className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <div className="flex items-center gap-2 font-semibold text-amber-300">
            {calStatus?.is_accepted && <CheckCircle className="w-3.5 h-3.5 text-emerald-400" />}
            {calStatus ? calStatus.status : 'CALIBRATION_ACCEPTED'}
            &mdash; Findings remain provisional (INCONCLUSIVE)
          </div>
          <div>
            Overall: INCONCLUSIVE &bull; Validated claims: 0 &bull; RSI 0.5996 (provisional, near design
            ceiling ~0.60) &bull; p-value at 30 lags: 0.0637 (not significant at α=0.05)
          </div>
          {calStatus && (
            <div className="text-amber-600 text-[11px] mt-0.5">
              Gate: {calStatus.gate_id} &bull;
              Corridor: [{calStatus.corridor_min.toFixed(3)}, {calStatus.corridor_max.toFixed(3)}] &bull;
              Critical: {calStatus.critical_scenario} = {(calStatus.critical_rate * 100).toFixed(1)}%
              ({calStatus.critical_rejections}/{calStatus.critical_total})
            </div>
          )}
        </div>
      </div>

      {/* Research Framework */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 space-y-4">
        <div className="flex items-center space-x-2 text-blue-300 font-semibold">
          <FlaskConical className="w-4 h-4" />
          <h2 className="text-sm">Research Framework</h2>
        </div>
        <p className="text-sm text-slate-300 leading-relaxed">
          OceanX is a representation-aware stability testing framework for sea-surface temperature trend
          claims. It systematically evaluates how alternative representation choices — temporal cadence,
          spatial resolution, and sampling density — affect trend estimates derived from NOAA OISST v2.1
          observations over the Bay of Bengal. The framework applies Heteroscedasticity- and
          Autocorrelation-Consistent (HAC) standard errors and Two One-Sided Tests (TOST) for equivalence
          testing.
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs font-mono">
          <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800 space-y-1">
            <div className="text-slate-400 text-[10px] uppercase">Study Domain</div>
            <div className="text-slate-100 font-semibold">Bay of Bengal (5°–15°N, 80°–90°E)</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800 space-y-1">
            <div className="text-slate-400 text-[10px] uppercase">Dataset</div>
            <div className="text-slate-100 font-semibold">NOAA OISST v2.1 · 0.25° Daily AVHRR</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800 space-y-1">
            <div className="text-slate-400 text-[10px] uppercase">Study Period</div>
            <div className="text-slate-100 font-semibold">2021–2025 (5-year pilot)</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800 space-y-1">
            <div className="text-slate-400 text-[10px] uppercase">Baseline Trend (8-lag HAC)</div>
            <div className="text-blue-300 font-semibold">+0.08074 °C/yr · SE 0.02540 · p=0.0015</div>
          </div>
        </div>
      </div>

      {/* Research Team */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-2 text-emerald-300 font-semibold">
            <Users className="w-4 h-4" />
            <h2 className="text-sm">Research Team</h2>
          </div>
          <span className="text-xs font-mono text-slate-400">Saveetha Engineering College</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {[
            { name: 'Varun A', role: 'Principal Researcher', initial: 'V' },
            { name: 'Saileshwaran Ganesan', role: 'Systems Engineer', initial: 'S' },
            { name: 'Priyan A', role: 'Data Analyst', initial: 'P' },
          ].map((member) => (
            <div
              key={member.name}
              className="p-4 rounded-lg bg-slate-950/60 border border-slate-800 space-y-2 text-center"
            >
              <div className="w-12 h-12 rounded-full bg-blue-600/20 border-2 border-blue-500/40 flex items-center justify-center mx-auto">
                <span className="text-blue-300 font-mono font-bold text-lg">{member.initial}</span>
              </div>
              <div className="text-sm font-semibold text-slate-100">{member.name}</div>
              <div className="text-xs text-slate-400 font-mono">{member.role}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Research Paper */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 space-y-3">
        <div className="flex items-center space-x-2 text-purple-300 font-semibold">
          <BookOpen className="w-4 h-4" />
          <h2 className="text-sm">Research Paper</h2>
        </div>
        <div className="p-4 rounded-lg bg-slate-950/60 border border-purple-800/40 space-y-3">
          <div className="text-sm font-semibold text-slate-100 leading-relaxed">
            OceanX: A Representation-Aware Framework for Stability Testing of Sea-Surface Temperature
            Trend Claims
          </div>
          <div className="text-xs text-slate-400 font-mono">
            <div>Varun A, Saileshwaran Ganesan, Priyan A</div>
            <div>Saveetha Engineering College</div>
          </div>
          <div className="p-3 rounded bg-slate-900 border border-slate-800 text-xs font-mono text-slate-300 space-y-1">
            <div className="text-slate-400 text-[10px] uppercase font-bold">Key Results (From Evidence Archive)</div>
            <div>Baseline trend: +0.08074 °C/yr (Model A, 8-lag HAC SE 0.02540, p=0.0015)</div>
            <div>Stability verdict: INCONCLUSIVE across all representations</div>
            <div>RSI Option A: 0.5996 (provisional — near design ceiling)</div>
            <div>Calibration: CALIBRATION_ACCEPTED (MA(1) rejection rate 1.500% ≤ 1.5% ceiling)</div>
            <div>ARGO colocation: 294 matched surface pairs</div>
          </div>
        </div>
      </div>

      {/* Technical Stack */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 space-y-3">
        <div className="flex items-center space-x-2 text-cyan-300 font-semibold">
          <Layers className="w-4 h-4" />
          <h2 className="text-sm">Technical Stack</h2>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs font-mono">
          {[
            { label: 'Backend API', value: 'FastAPI + SQLite WAL' },
            { label: 'Statistics', value: 'HAC SE + TOST equivalence' },
            { label: 'Satellite Data', value: 'NOAA OISST v2.1 NetCDF' },
            { label: 'Frontend', value: 'React + TanStack Query' },
            { label: 'Provenance', value: 'RFC 8785 Canonical JSON' },
            { label: 'Multisource', value: 'ARGO + PMEL RAMA/BOBOA' },
          ].map((item) => (
            <div
              key={item.label}
              className="p-2.5 rounded bg-slate-950/60 border border-slate-800 space-y-0.5"
            >
              <div className="text-slate-400 text-[10px] uppercase">{item.label}</div>
              <div className="text-slate-200">{item.value}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Footer note */}
      <div className="text-center text-xs font-mono text-slate-600 pb-4">
        OceanX v0.6.0 &bull; CALIBRATION_ACCEPTED &bull; Results are provisional and not scientifically
        validated &bull; Five-year pilot is insufficient for long-term climate attribution
      </div>
    </div>
  );
};
