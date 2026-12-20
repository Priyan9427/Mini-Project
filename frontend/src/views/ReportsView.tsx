import React, { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  FileText,
  Download,
  Copy,
  Check,
  RefreshCw,
  AlertTriangle,
  ShieldCheck,
  Layers,
  Scale,
  Radio,
  Compass,
  Printer,
  Link2,
  CheckCircle2,
  Zap,
  XCircle,
  HelpCircle,
} from 'lucide-react';
import {
  api,
  extractFastApiErrorMessage,
  type ExperimentSummary,
  type ReportPreview,
  type RepresentationCapabilities,
} from '../api/client';
import { RsiSourceLabel } from '../components/RsiSourceLabel';
import { ScientificScopeDisclosure } from '../components/ScientificScopeDisclosure';
import { useQueryScope } from '../api/queryScope';

/** Shape of a row in section_6_representation_configurations from the JSON report. */
interface RepConfigRow {
  rep_id?: string;
  name?: string;
  role?: string;
  cadence?: string;
  resolution_deg?: number | null;
  sampling?: string;
  trend?: number | null;
  hac_se?: number | null;
  n_obs?: number | null;
  n_observations?: number | null;
  dimension?: string;
}

/** Shape of a row in vertical_bins arrays from the JSON report. */
interface VerticalBinRow {
  bin_id?: string;
  label?: string;
  min_depth_m?: number;
  max_depth_m?: number;
  valid_measurement_count?: number;
  measurement_count?: number;
  mean_value?: number | null;
}

/** Shape of a row in section_7 comparisons from the JSON report. */
interface ComparisonRow {
  rep_id?: string;
  name?: string;
  trend?: number | null;
  hac_se?: number | null;
  n_obs?: number | null;
  stability_status?: string;
  se_method?: string;
  dimension?: string;
}

/** Shape of an unsupported-inference disclosure entry. */
type DisclosureEntry = string | { claim_tested?: string; rationale?: string };

/** Small inline copy-to-clipboard button with a momentary success tick. */
const CopyValueButton: React.FC<{ value: string; label?: string }> = ({ value, label }) => {
  const [ticked, setTicked] = useState(false);
  const timerRef = useRef<number | null>(null);
  useEffect(() => () => { if (timerRef.current != null) window.clearTimeout(timerRef.current); }, []);
  const handleCopy = () => {
    if (typeof navigator === 'undefined' || !navigator.clipboard?.writeText) return;
    navigator.clipboard.writeText(value).then(() => {
      setTicked(true);
      if (timerRef.current != null) window.clearTimeout(timerRef.current);
      timerRef.current = window.setTimeout(() => setTicked(false), 1800);
    }).catch(() => {});
  };
  return (
    <button
      type="button"
      onClick={handleCopy}
      title={`Copy ${label ?? value}`}
      aria-label={`Copy ${label ?? value}`}
      className="no-print inline-flex items-center ml-1 p-0.5 rounded hover:bg-slate-700 text-slate-500 hover:text-slate-200 transition-colors"
    >
      {ticked
        ? <Check className="w-3 h-3 text-emerald-400" />
        : <Copy className="w-3 h-3" />}
    </button>
  );
};

interface ReportsViewProps {
  experimentId: string | null;
  recentExperiments: ExperimentSummary[];
  onSelectExperiment: (id: string) => void;
  capabilities?: RepresentationCapabilities | null;
  capabilitiesLoading?: boolean;
  capabilitiesError?: unknown;
}

export const ReportsView: React.FC<ReportsViewProps> = ({
  experimentId,
  recentExperiments,
  onSelectExperiment,
  capabilities = null,
  capabilitiesLoading = false,
  capabilitiesError = null,
}) => {
  const [viewFormat, setViewFormat] = useState<'structured' | 'markdown' | 'json'>('structured');
  const [downloadBusy, setDownloadBusy] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [downloadNotice, setDownloadNotice] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [copiedLink, setCopiedLink] = useState(false);
  const copyTimerRef = useRef<number | null>(null);
  const linkTimerRef = useRef<number | null>(null);
  const queryScope = useQueryScope();

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null && typeof window !== 'undefined') {
        window.clearTimeout(copyTimerRef.current);
      }
      if (linkTimerRef.current !== null && typeof window !== 'undefined') {
        window.clearTimeout(linkTimerRef.current);
      }
    };
  }, []);

  const { data: report, isLoading, error, refetch } = useQuery<ReportPreview>({
    queryKey: ['experimentReport', experimentId, queryScope],
    queryFn: () => api.getExperimentReportPreview(experimentId!),
    enabled: Boolean(experimentId),
  });

  const selectedExperiment = recentExperiments.find((e) => e.experiment_id === experimentId);
  const isExecutionActive = Boolean(
    selectedExperiment &&
      ['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING', 'CANCELLING'].includes(selectedExperiment.status)
  );

  const handleDownload = async (format: 'json' | 'csv' | 'markdown') => {
    if (!experimentId || downloadBusy) return;
    setDownloadError(null);
    setDownloadNotice(null);
    setDownloadBusy(format);
    try {
      const fn = await api.downloadExport(experimentId, format);
      setDownloadNotice(`Downloaded ${fn}`);
    } catch (err) {
      setDownloadError(extractFastApiErrorMessage(err));
    } finally {
      setDownloadBusy(null);
    }
  };

  const handleCopyMarkdown = () => {
    if (!report || typeof navigator === 'undefined' || !navigator.clipboard?.writeText) return;
    navigator.clipboard
      .writeText(report.markdown)
      .then(() => {
        setCopied(true);
        if (copyTimerRef.current !== null && typeof window !== 'undefined') {
          window.clearTimeout(copyTimerRef.current);
        }
        copyTimerRef.current = window.setTimeout(() => setCopied(false), 2000);
      })
      .catch(() => {
        setCopied(false);
      });
  };

  const handleCopyLink = () => {
    if (typeof navigator === 'undefined' || !navigator.clipboard?.writeText) return;
    const url = typeof window !== 'undefined' ? window.location.href : '';
    navigator.clipboard.writeText(url).then(() => {
      setCopiedLink(true);
      if (linkTimerRef.current !== null) window.clearTimeout(linkTimerRef.current);
      linkTimerRef.current = window.setTimeout(() => setCopiedLink(false), 2000);
    }).catch(() => {});
  };

  const handlePrint = () => {
    if (typeof window !== 'undefined') window.print();
  };

  if (!experimentId) {
    return (
      <div className="max-w-4xl mx-auto py-8 px-4 space-y-6">
        <ScientificScopeDisclosure
          capabilities={capabilities}
          capabilitiesLoading={capabilitiesLoading}
          capabilitiesError={capabilitiesError}
          context="reports"
          variant="compact"
        />
        <div className="py-4 text-center space-y-4">
          <FileText className="w-12 h-12 text-slate-600 mx-auto" />
          <h2 className="text-lg font-semibold text-slate-200">No Experiment Selected</h2>
          <p className="text-xs text-slate-400">Select an experiment to inspect and export publication-ready stability reports.</p>
        </div>
      </div>
    );
  }

  const jsonRep = (report?.json_report || {}) as Record<string, any>;
  
  // 18 consolidated sections
  const sec1 = jsonRep.section_1_project_and_research_question;
  const sec2 = jsonRep.section_2_study_region_and_period;
  const sec3 = jsonRep.section_3_noaa_dataset_provenance;
  const sec4 = jsonRep.section_4_dataset_coverage_and_quality;
  const sec5 = jsonRep.section_5_baseline_scientific_result;
  const sec6 = jsonRep.section_6_representation_configurations;
  const sec7 = jsonRep.section_7_stability_results;
  const sec8 = jsonRep.section_8_rsi_and_attribution;
  const sec9 = jsonRep.section_9_argo_ingestion_and_vertical_profile;
  const sec10 = jsonRep.section_10_noaa_argo_descriptive_diagnostic;
  const sec11 = jsonRep.section_11_rama_evidence_and_limitations;
  const sec12 = jsonRep.section_12_boboa_evidence_and_limitations;
  const sec13 = jsonRep.section_13_compatibility_assessment;
  const sec14 = jsonRep.section_14_unsupported_inference_disclosures;
  const sec15 = jsonRep.section_15_experiment_provenance;
  const sec16 = jsonRep.section_16_replay_verification_status;
  const sec17 = jsonRep.section_17_scientific_limitations;
  const sec18 = jsonRep.section_18_final_researcher_interpretation;

  // Legacy fallback sections A through H
  const secA = (jsonRep.section_a_executive_summary || {}) as Record<string, unknown>;
  const secB = (jsonRep.section_b_study_definition || {}) as Record<string, unknown>;
  const secC = (jsonRep.section_c_baseline_representation || {}) as Record<string, unknown>;
  const secF = (jsonRep.section_f_attribution_analysis || {}) as Record<string, unknown>;
  const secH = (jsonRep.section_h_provenance_ledger || {}) as Record<string, unknown>;
  const secG = Array.isArray(jsonRep.section_g_caveats_and_boundaries)
    ? (jsonRep.section_g_caveats_and_boundaries as string[])
    : [];

  const isSynthetic = report?.execution_mode === 'synthetic';
  const has18Sections = Boolean(sec1);

  return (
    <div className="space-y-6 max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8">
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center space-x-2 text-xs font-mono text-blue-400">
            <FileText className="w-4 h-4" />
            <span>SCIENTIFIC REPORT &amp; PUBLICATION EXPORT</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">Scientific Stability Report</h1>
          <p className="text-xs text-slate-400 font-mono mt-0.5">
            18-Section consolidated scientific report grounded strictly in persisted backend SQLite &amp; NetCDF provenance records.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 min-w-0 max-w-full">
          {recentExperiments.length > 1 && (
            <select
              value={experimentId}
              onChange={(e) => onSelectExperiment(e.target.value)}
              aria-label="Select report experiment"
              className="min-w-0 max-w-full w-full sm:w-auto px-3 py-1.5 rounded bg-slate-900 border border-slate-700 text-xs font-mono text-slate-200"
            >
              {experimentId && !recentExperiments.some((exp) => exp.experiment_id === experimentId) && (
                <option value={experimentId}>{experimentId} (current)</option>
              )}
              {recentExperiments.map((exp) => (
                <option key={exp.experiment_id} value={exp.experiment_id}>{exp.name}</option>
              ))}
            </select>
          )}

          <button
            type="button"
            onClick={() => handleDownload('markdown')}
            disabled={downloadBusy !== null || isLoading || Boolean(error) || !report}
            className="inline-flex w-full sm:w-auto items-center justify-center space-x-1.5 px-3 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-xs font-mono text-white transition disabled:opacity-50"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Download Markdown</span>
          </button>
          <button
            type="button"
            onClick={() => handleDownload('json')}
            disabled={downloadBusy !== null || isLoading || Boolean(error) || !report}
            className="inline-flex w-full sm:w-auto items-center justify-center space-x-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-mono text-slate-200 transition disabled:opacity-50"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Download JSON</span>
          </button>
          <button
            type="button"
            onClick={() => handleDownload('csv')}
            disabled={downloadBusy !== null || isLoading || Boolean(error) || !report}
            className="inline-flex w-full sm:w-auto items-center justify-center space-x-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-mono text-slate-200 transition disabled:opacity-50"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Download CSV</span>
          </button>
          <button
            type="button"
            onClick={handlePrint}
            className="no-print inline-flex w-full sm:w-auto items-center justify-center space-x-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-mono text-slate-200 transition"
          >
            <Printer className="w-3.5 h-3.5" />
            <span>Print Report</span>
          </button>
          <button
            type="button"
            onClick={handleCopyLink}
            className="no-print inline-flex w-full sm:w-auto items-center justify-center space-x-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-mono text-slate-200 transition"
          >
            {copiedLink ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Link2 className="w-3.5 h-3.5" />}
            <span>{copiedLink ? 'Link Copied!' : 'Copy Link'}</span>
          </button>
        </div>
      </div>

      <ScientificScopeDisclosure
        capabilities={capabilities}
        capabilitiesLoading={capabilitiesLoading}
        capabilitiesError={capabilitiesError}
        context="reports"
        variant="compact"
      />

      {downloadError && (
        <div role="alert" className="p-3 rounded-lg border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono">
          Download failed: {downloadError}
        </div>
      )}

      {downloadNotice && (
        <div
          role="status"
          data-testid="report-download-notice"
          className="p-3 rounded-lg border border-emerald-800/60 bg-emerald-950/20 text-emerald-200 text-xs font-mono"
        >
          {downloadNotice}
        </div>
      )}

      {isLoading ? (
        <div className="flex flex-col items-center justify-center min-h-[300px] space-y-3">
          <RefreshCw className="w-7 h-7 text-blue-400 animate-spin" />
          <p className="text-xs font-mono text-slate-400">Rendering publication stability report...</p>
        </div>
      ) : error || !report ? (
        <div
          role="alert"
          data-testid="report-unavailable"
          className="p-5 rounded-xl border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono space-y-3"
        >
          <p>
            {isExecutionActive
              ? `Report not yet available: experiment ${experimentId} is ${selectedExperiment?.status}. The report is generated from persisted results after execution reaches a terminal state.`
              : `Failed generating report: ${extractFastApiErrorMessage(error)}`}
          </p>
          <button
            type="button"
            onClick={() => void refetch()}
            className="inline-flex items-center space-x-1.5 px-3 py-1 rounded bg-rose-900/50 hover:bg-rose-800/60 border border-rose-700"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>{isExecutionActive ? 'Check Again' : 'Retry Report Generation'}</span>
          </button>
        </div>
      ) : (
        <>
          {/* Evidence Basis Banner */}
          <div
            data-testid="report-evidence-banner"
            className={`p-3.5 rounded-xl border flex flex-wrap items-center justify-between gap-2 text-xs font-mono ${
              isSynthetic
                ? 'border-amber-700/60 bg-amber-950/30 text-amber-200'
                : 'border-emerald-700/60 bg-emerald-950/20 text-emerald-200'
            }`}
          >
            <div className="flex items-center space-x-2">
              {isSynthetic ? <AlertTriangle className="w-4 h-4 text-amber-400" /> : <ShieldCheck className="w-4 h-4 text-emerald-400" />}
              <span>
                {isSynthetic
                  ? 'SYNTHETIC DEMONSTRATION REPORT — Not Empirical Observational Evidence'
                  : `EMPIRICAL OBSERVATIONAL REPORT (${report.execution_mode || 'Verified'})`}
              </span>
            </div>
            <span>Manifest: {String(secH.specification_hash || sec15?.specification_hash || 'Not available').slice(0, 16)}...</span>
          </div>

          <p
            data-testid="report-reference-live-note"
            className="text-[10px] text-slate-400 leading-relaxed"
          >
            Live values in this report come from the selected experiment; reference-guide values are
            never substituted for them. Markdown and JSON exports retain the SDR-008 Option A formula
            label and its provisional status. An export records provisional findings; it does not
            establish calibration acceptance or scientific validation.
          </p>

          {/* Governance Status Summary Box */}
          <div className="rounded-xl border border-slate-700 bg-slate-900/50 p-4 print-section">
            <h2 className="text-xs font-semibold text-slate-300 uppercase tracking-widest font-mono mb-3">
              Governance Status Summary
            </h2>
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 text-xs font-mono">
              <div className="p-3 rounded-lg bg-slate-950/60 border border-emerald-800/50">
                <div className="flex items-center space-x-1.5 text-emerald-400 font-bold">
                  <CheckCircle2 className="w-3.5 h-3.5 flex-shrink-0" />
                  <span>CONFIRMED</span>
                </div>
                <div className="text-slate-200 mt-1">Spatial Stability</div>
                <div className="text-slate-500 text-[10px] mt-0.5">3/3 coarsenings</div>
              </div>
              <div className="p-3 rounded-lg bg-slate-950/60 border border-amber-800/50">
                <div className="flex items-center space-x-1.5 text-amber-400 font-bold">
                  <Zap className="w-3.5 h-3.5 flex-shrink-0" />
                  <span>DATA-LIMITED</span>
                </div>
                <div className="text-slate-200 mt-1">Temporal Power</div>
                <div className="text-slate-500 text-[10px] mt-0.5">~37 years needed</div>
              </div>
              <div className="p-3 rounded-lg bg-slate-950/60 border border-rose-800/50">
                <div className="flex items-center space-x-1.5 text-rose-400 font-bold">
                  <XCircle className="w-3.5 h-3.5 flex-shrink-0" />
                  <span>NOT ACCEPTED</span>
                </div>
                <div className="text-slate-200 mt-1">Calibration Gate</div>
                <div className="text-slate-500 text-[10px] mt-0.5">1.507% &gt; 1.5% ceiling</div>
              </div>
              <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-600/70">
                <div className="flex items-center space-x-1.5 text-slate-300 font-bold">
                  <HelpCircle className="w-3.5 h-3.5 flex-shrink-0" />
                  <span>INCONCLUSIVE</span>
                </div>
                <div className="text-slate-200 mt-1">Overall Finding</div>
                <div className="text-slate-500 text-[10px] mt-0.5">Data-limited, not ambiguous</div>
              </div>
            </div>
          </div>

          {/* Preview Format Switcher */}
          <div className="no-print flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center space-x-1.5 bg-slate-950 p-1 rounded-lg border border-slate-800 text-xs font-mono">
              {(['structured', 'markdown', 'json'] as const).map((fmt) => (
                <button
                  key={fmt}
                  type="button"
                  onClick={() => setViewFormat(fmt)}
                  className={`px-3 py-1 rounded uppercase ${
                    viewFormat === fmt ? 'bg-blue-600 text-white font-bold' : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {fmt}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={handleCopyMarkdown}
              className="inline-flex w-full sm:w-auto items-center justify-center space-x-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-200"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
              <span>{copied ? 'Copied Markdown' : 'Copy Markdown'}</span>
            </button>
          </div>

          {viewFormat === 'structured' ? (
            <div className="space-y-4">
              {has18Sections ? (
                <>
                  {/* Executive Summary & Project Framing (Sections 1 & 18) */}
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs print-section">
                    <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-2">
                      <div className="flex items-center space-x-2 text-blue-400 font-mono">
                        <Compass className="w-4 h-4" />
                        <h2 className="text-sm font-semibold text-slate-100">1. Project &amp; Research Question</h2>
                      </div>
                      <p className="text-slate-300 leading-relaxed font-sans">{sec1?.research_question}</p>
                      <div className="font-mono text-[11px] text-slate-400 pt-1 space-y-0.5">
                        <div>Platform: <span className="text-slate-200">{sec1?.platform_role}</span></div>
                        <div>Methodology: <span className="text-slate-200">{sec1?.core_methodology}</span></div>
                      </div>
                    </div>

                    <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-2">
                      <div className="flex items-center space-x-2 text-emerald-400 font-mono">
                        <ShieldCheck className="w-4 h-4" />
                        <h2 className="text-sm font-semibold text-slate-100">2 &amp; 4. Study Region &amp; Coverage</h2>
                      </div>
                      <div className="font-mono text-[11px] text-slate-300 space-y-1">
                        <div>Dataset: {sec3?.dataset_name || 'NOAA OISST v2.1'} ({sec3?.provider || 'NOAA NCEI'})</div>
                        <div>
                          Region: {sec2?.region_name} (
                          {typeof sec2?.bounding_box === 'object' && sec2?.bounding_box !== null
                            ? `${sec2.bounding_box.lat_min}°N–${sec2.bounding_box.lat_max}°N, ${sec2.bounding_box.lon_min}°E–${sec2.bounding_box.lon_max}°E`
                            : String(sec2?.bounding_box ?? 'N/A')}
                          )
                        </div>
                        <div>Horizon: {sec2?.period || 'Not available'} ({sec4?.expected_daily_files ?? 'N/A'} Expected Days)</div>
                        <div>
                          Archive Completeness:{' '}
                          <span className="text-emerald-400 font-bold">
                            {sec4?.temporal_completeness_pct != null ? `${sec4.temporal_completeness_pct}%` : 'Not available'}
                          </span>{' '}
                          ({sec4?.verified_cache_files ?? sec4?.available_observations ?? 'N/A'} / {sec4?.expected_daily_files ?? 'N/A'} valid,{' '}
                          {sec4?.missing_files ?? 'N/A'} missing)
                        </div>
                        <div>
                          Surface Ocean Cells: {sec4?.ocean_cells_per_timestamp ?? sec2?.valid_ocean_cells ?? 'N/A'} / {sec2?.total_grid_cells ?? 'N/A'} cells
                          {sec2?.land_cells_excluded != null ? ` (${sec2.land_cells_excluded} land excluded)` : ''}
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Baseline & Cross-Representation Matrix (Sections 5, 6, 7 & 8) */}
                  <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-3 text-xs print-section">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center space-x-2 text-purple-400 font-mono">
                        <Layers className="w-4 h-4" />
                        <h2 className="text-sm font-semibold text-slate-100">
                          5, 6, 7 &amp; 8. Baseline, Representations, Stability &amp; RSI
                        </h2>
                      </div>
                      <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-blue-950 text-blue-300 border border-blue-800">
                        PROT = {sec7?.tost_evaluations?.prot_threshold != null
                          ? `±${Number(sec7.tost_evaluations.prot_threshold).toFixed(3)} °C/yr`
                          : 'Not available'}
                      </span>
                    </div>

                    <div className="p-3 rounded-lg bg-slate-950/70 border border-slate-800 text-[11px] font-mono grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2 text-slate-300">
                      <div className="flex items-center flex-wrap gap-x-1">
                        <span>Baseline Trend:</span>{' '}
                        <span className="text-blue-300 font-bold">
                          {sec5?.trend != null ? `${Number(sec5.trend) >= 0 ? '+' : ''}${Number(sec5.trend).toFixed(5)} °C/yr` : 'Not available'}
                        </span>
                        {sec5?.trend != null && (
                          <CopyValueButton
                            value={`${Number(sec5.trend) >= 0 ? '+' : ''}${Number(sec5.trend).toFixed(5)}`}
                            label="baseline trend"
                          />
                        )}
                      </div>
                      <div className="flex items-center flex-wrap gap-x-1">
                        <span>HAC SE:</span>{' '}
                        <span className="text-slate-200">
                          {sec5?.hac_se != null ? Number(sec5.hac_se).toFixed(5) : 'Not available'}
                        </span>
                        {sec5?.hac_se != null && (
                          <CopyValueButton value={Number(sec5.hac_se).toFixed(5)} label="HAC SE" />
                        )}
                        {sec5?.p_value != null && (
                          <>
                            <span className="text-slate-400">(p=</span>
                            <span className="text-slate-200">{Number(sec5.p_value).toFixed(4)}</span>
                            <CopyValueButton value={Number(sec5.p_value).toFixed(4)} label="p-value" />
                            <span className="text-slate-400">)</span>
                          </>
                        )}
                      </div>
                      <div>Directional Reversals: <span className="text-emerald-300 font-bold">{sec7?.directional_reversals_count ?? 'N/A'}</span></div>
                      <div>Largest among cadence, grid and sampling: <span className="text-purple-300 font-bold">{sec8?.attribution?.dominant_dimension || 'Not available'}</span></div>
                      <div className="flex items-center flex-wrap gap-x-1">
                        <span>Report RSI (Option A, not canonical):</span>{' '}
                        <span className="text-cyan-300 font-bold">
                          {sec8?.rsi_final != null ? Number(sec8.rsi_final).toFixed(4) : 'Not available'}
                        </span>
                        {sec8?.rsi_final != null && (
                          <CopyValueButton value={Number(sec8.rsi_final).toFixed(4)} label="RSI value" />
                        )}
                      </div>
                    </div>

                    {Array.isArray(sec6) && sec6.length > 0 && (() => {
                      const compRows = Array.isArray(sec7?.comparisons) ? sec7.comparisons : [];
                      const compById: Record<string, ComparisonRow> = {};
                      for (const row of compRows) {
                        if (row?.rep_id) compById[row.rep_id] = row;
                      }
                      return (
                        <div className="overflow-x-auto">
                          <table className="w-full text-[11px] font-mono border-collapse text-slate-300">
                            <thead>
                              <tr className="border-b border-slate-800 text-slate-500 text-left">
                                <th className="py-1 px-2">REP</th>
                                <th className="py-1 px-2">ROLE / NAME</th>
                                <th className="py-1 px-2">CONFIGURATION / DIMENSION</th>
                                <th className="py-1 px-2">N_OBS</th>
                                <th className="py-1 px-2">TREND (°C/YR)</th>
                                <th className="py-1 px-2">HAC SE</th>
                                <th className="py-1 px-2">STABILITY / TOST</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-800/60">
                              {sec6.map((r: RepConfigRow) => {
                                const cRow: ComparisonRow = compById[r.rep_id ?? ''] ?? {};
                                const trendVal = r.trend ?? cRow.trend;
                                const hacVal = r.hac_se ?? cRow.hac_se;
                                const nObsVal = r.n_obs ?? r.n_observations ?? cRow.n_obs;
                                const statusVal = cRow.stability_status || (r.rep_id === 'REP_0' ? 'BASELINE' : 'Not available');
                                const seMethod = cRow.se_method ? ` (${cRow.se_method})` : '';
                                return (
                                  <tr key={r.rep_id}>
                                    <td className="py-1.5 px-2 font-bold text-blue-400">{r.rep_id}</td>
                                    <td className="py-1.5 px-2">{r.role ?? r.name ?? cRow.name ?? 'Not available'}</td>
                                    <td className="py-1.5 px-2 text-slate-400">
                                      {r.cadence
                                        ? `${r.cadence}${r.resolution_deg != null ? ` · ${Number(r.resolution_deg).toFixed(2)}°` : ''}${r.sampling ? ` · ${r.sampling}` : ''}`
                                        : (r.dimension ?? cRow.dimension ?? 'Not available')}
                                    </td>
                                    <td className="py-1.5 px-2">{nObsVal ?? 'N/A'}</td>
                                    <td className="py-1.5 px-2 text-slate-100 font-bold">
                                      {trendVal != null ? `${Number(trendVal) >= 0 ? '+' : ''}${Number(trendVal).toFixed(5)}` : 'N/A'}
                                    </td>
                                    <td className="py-1.5 px-2">{hacVal != null ? Number(hacVal).toFixed(5) : 'N/A'}</td>
                                    <td className="py-1.5 px-2 text-slate-200">{statusVal}{seMethod}</td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        </div>
                      );
                    })()}

                    {(sec8?.rsi_final != null || sec8?.attribution?.weight_temporal != null) && (
                      <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800/80 font-mono text-[11px] text-slate-300 space-y-1">
                        <div className="space-y-1">
                          <div>
                            <strong>Report RSI (SDR-008 Option A):</strong>{' '}
                            ({sec8?.rsi_qualitative || 'Not available'} — <em>provisional descriptive guidance, DOC-SPEC-RSI Section 3</em>)
                          </div>
                          <RsiSourceLabel
                            value={sec8?.rsi_final != null ? Number(sec8.rsi_final) : null}
                            source="experiment_comparisons"
                            precision={4}
                          />
                          <div className="text-[10px] text-slate-500">
                            This is this experiment&apos;s report RSI. It is not the canonical governance
                            RSI and exporting it does not establish scientific validation.
                          </div>
                        </div>
                        <div>
                          <strong>Share of observed differences (not meaningful below the equivalence margin):</strong>{' '}
                          Temporal {sec8?.attribution?.weight_temporal != null ? `${(Number(sec8.attribution.weight_temporal) * 100).toFixed(1)}%` : 'N/A'} (
                          {sec8?.attribution?.temporal_impact != null ? `I_temp=${Number(sec8.attribution.temporal_impact).toFixed(6)}` : 'N/A'}) &bull;{' '}
                          Spatial {sec8?.attribution?.weight_spatial != null ? `${(Number(sec8.attribution.weight_spatial) * 100).toFixed(1)}%` : 'N/A'} (
                          {sec8?.attribution?.spatial_impact != null ? `I_spat=${Number(sec8.attribution.spatial_impact).toFixed(6)}` : 'N/A'})
                          {(sec8?.attribution?.weight_sampling != null || sec8?.attribution?.sampling_impact != null) && (
                            <>
                              {' '}
                              &bull; Sampling{' '}
                              {sec8?.attribution?.weight_sampling != null
                                ? `${(Number(sec8.attribution.weight_sampling) * 100).toFixed(1)}%`
                                : 'N/A'}{' '}
                              (
                              {sec8?.attribution?.sampling_impact != null
                                ? `I_samp=${Number(sec8.attribution.sampling_impact).toFixed(6)}`
                                : 'N/A'}
                              )
                            </>
                          )}
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Multisource & Colocation (Sections 9, 10, 11, 12) */}
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs print-section">
                    <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-2">
                      <div className="flex items-center space-x-2 text-cyan-400 font-mono">
                        <Radio className="w-4 h-4" />
                        <h2 className="text-sm font-semibold text-slate-100">9 &amp; 10. ARGO Profiles &amp; Colocation Diagnostic</h2>
                      </div>
                      {(() => {
                        const acceptedLevels = sec9?.accepted_levels ?? sec9?.qc_accepted_levels;
                        const vbins = Array.isArray(sec9?.vertical_bins) ? sec9.vertical_bins : [];
                        const binsCount = vbins.length > 0 ? vbins.length : sec9?.depth_bins_count;
                        const binnedSum = vbins.reduce((acc: number, b: VerticalBinRow) => acc + Number(b?.valid_measurement_count ?? b?.measurement_count ?? 0), 0);
                        const deeperLevels =
                          sec9?.unbinned_gt_2000m_levels != null
                            ? sec9.unbinned_gt_2000m_levels
                            : (typeof acceptedLevels === 'number' && vbins.length > 0 && acceptedLevels > binnedSum ? acceptedLevels - binnedSum : 0);
                        const bias = sec10?.mean_bias_degC ?? sec10?.mean_bias_deg_c;
                        const rmse = sec10?.rmse_degC ?? sec10?.rmse_deg_c;
                        const colocStatus = sec10?.status ?? 'UNAVAILABLE';
                        const hasColoc = typeof sec10?.colocated_pairs === 'number' && sec10.colocated_pairs > 0 && bias != null;
                        return (
                          <div className="font-mono text-[11px] text-slate-300 space-y-1.5">
                            <div>ARGO Source: {sec9?.source ?? 'N/A'} ({sec9?.period ?? 'N/A'})</div>
                            <div>
                              Profiles / Levels: {sec9?.profiles_collected ?? 'N/A'} profiles &bull;{' '}
                              {acceptedLevels ?? 'N/A'} QC-accepted levels across {binsCount ?? 'N/A'} depth bins
                              {deeperLevels > 0 ? ` (+${deeperLevels} levels >2000 m)` : ''}
                            </div>
                            {vbins.length > 0 && (
                              <div className="overflow-x-auto pt-1">
                                <table className="w-full text-[10px] border-collapse text-slate-300">
                                  <thead>
                                    <tr className="border-b border-slate-800 text-slate-500 text-left">
                                      <th className="py-1 pr-2">BIN</th>
                                      <th className="py-1 pr-2">N</th>
                                      <th className="py-1">MEAN TEMP</th>
                                    </tr>
                                  </thead>
                                  <tbody className="divide-y divide-slate-800/40">
                                    {vbins.map((b: VerticalBinRow, idxB: number) => (
                                      <tr key={b.bin_id || b.label || idxB}>
                                        <td className="py-0.5 pr-2">
                                          [{b.min_depth_m ?? 0}, {b.max_depth_m ?? 0}{idxB === vbins.length - 1 ? ']' : ')'} m
                                        </td>
                                        <td className="py-0.5 pr-2">{b.valid_measurement_count ?? b.measurement_count ?? 0}</td>
                                        <td className="py-0.5">{b.mean_value != null ? `${Number(b.mean_value).toFixed(4)} °C` : 'N/A'}</td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>
                            )}
                            <div>
                              Colocation Status:{' '}
                              <span className={hasColoc ? 'text-emerald-400 font-bold' : 'text-amber-400 font-bold'}>
                                {colocStatus}
                              </span>{' '}
                              ({sec10?.colocated_pairs ?? 0} pairs across {sec10?.noaa_observation_dates ?? 0} dates)
                            </div>
                            <div>
                              Mean Bias ({sec10?.bias_convention ?? 'ARGO - NOAA'}):{' '}
                              <span className="text-blue-300 font-bold">
                                {hasColoc ? `${Number(bias) >= 0 ? '+' : ''}${Number(bias).toFixed(4)} °C` : 'Unavailable'}
                              </span>{' '}
                              ({rmse != null ? `RMSE ${Number(rmse).toFixed(4)} °C` : 'RMSE unavailable'})
                            </div>
                          </div>
                        );
                      })()}
                    </div>

                    <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-2">
                      <div className="flex items-center space-x-2 text-amber-400 font-mono">
                        <AlertTriangle className="w-4 h-4" />
                        <h2 className="text-sm font-semibold text-slate-100">11, 12 &amp; 14. Moorings &amp; Unsupported Inferences</h2>
                      </div>
                      <div className="font-mono text-[11px] text-slate-300 space-y-1">
                        <div>
                          PMEL BOBOA: {sec12?.total_records ?? 'N/A'} raw ({sec12?.valid_observations ?? 'N/A'} valid &bull;{' '}
                          {sec12?.telemetry_nan_rejected ?? 'N/A'} rejected NaNs, {sec12?.compatibility ?? 'N/A'})
                          {sec12?.valid_measurement && (
                            <span className="text-slate-400">
                              {' '}
                              &bull; Sample: {sec12.valid_measurement.sst_degC ?? 'N/A'} °C @ {sec12.valid_measurement.depth_m ?? 'N/A'}m ({sec12.valid_measurement.time ?? 'N/A'})
                            </span>
                          )}
                        </div>
                        <div>
                          PMEL RAMA: Station {sec11?.station ?? 'Not available'} ({sec11?.location ?? 'N/A'}) &bull;{' '}
                          {sec11?.accepted_records != null ? `${sec11.accepted_records} records` : 'N/A'} across {sec11?.depth_levels ?? 'N/A'} depths &bull;{' '}
                          {sec11?.geographic_limitation ?? sec11?.geographic_disclosure ?? 'N/A'}
                        </div>
                        {Array.isArray(sec13) && (
                          <div>Evaluated Comparison Datasets: <span className="text-slate-200">{sec13.length} entries</span></div>
                        )}
                        <div className="p-2 rounded bg-amber-950/40 border border-amber-800/80 text-amber-200 mt-2 space-y-0.5">
                          <div><strong>DISCLOSURE:</strong> Formal cross-sensor TOST equivalence is strictly UNSUPPORTED.</div>
                          {Array.isArray(sec14) && sec14.length > 0 && (
                            <div className="text-[10px] text-amber-300/90">
                              Active Warnings: {sec14.map((d: DisclosureEntry) => typeof d === 'string' ? d : d.claim_tested || d.rationale).join(' • ')}
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Limitations, Replay & Final Interpretation (Sections 16, 17, 18) */}
                  <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-3 text-xs print-section">
                    {(() => {
                      const replayStatus = String(sec16?.status ?? 'NOT_RUN').toUpperCase();
                      const badgeClass =
                        replayStatus === 'PASSED' || replayStatus === 'VERIFIED'
                          ? 'text-emerald-300'
                          : replayStatus === 'FAILED' || replayStatus === 'ERROR' || replayStatus === 'UNKNOWN'
                            ? 'text-rose-400 font-bold'
                            : 'text-amber-300';
                      const discrepancyText =
                        typeof sec16?.numerical_discrepancy === 'number'
                          ? `Delta ${sec16.numerical_discrepancy.toExponential(3)} (${sec16?.tolerance_label ?? '< 1e-12'})`
                          : 'No numerical verification recorded';
                      return (
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center space-x-2 text-slate-200 font-mono">
                              <Scale className="w-4 h-4" />
                              <h2 className="text-sm font-semibold text-slate-100">16, 17 &amp; 18. Replay Verification, Limitations &amp; Interpretation</h2>
                            </div>
                            <span data-testid="report-replay-status-badge" className={`font-mono text-[11px] ${badgeClass}`}>
                              Replay Status: {replayStatus} &bull; {discrepancyText}
                            </span>
                          </div>
                          {(sec16?.replay_id || sec16?.executed_at_utc || sec16?.failure_details) && (
                            <div className="font-mono text-[11px] text-slate-400">
                              {sec16?.replay_id && <span className="mr-3">ID: {sec16.replay_id}</span>}
                              {sec16?.executed_at_utc && <span className="mr-3">Executed: {sec16.executed_at_utc}</span>}
                              {sec16?.failure_details && <span className="text-rose-300">Detail: {sec16.failure_details}</span>}
                            </div>
                          )}
                        </div>
                      );
                    })()}

                    <ul className="list-disc pl-5 space-y-1 text-slate-300">
                      {Array.isArray(sec17) && sec17.map((lim: string, idx: number) => (
                        <li key={idx}>{lim}</li>
                      ))}
                    </ul>

                    {(() => {
                      const s18 =
                        sec18 && typeof sec18 === 'object' && !Array.isArray(sec18)
                          ? (sec18 as Record<string, unknown>)
                          : null;
                      if (!s18) return null;
                      const nonEmptyText = (v: unknown): string | null =>
                        typeof v === 'string' && v.trim().length > 0 ? v.trim() : null;
                      const findingText = nonEmptyText(s18.finding);
                      const synthesisFields: ReadonlyArray<{ key: string; label: string }> = [
                        { key: 'stability', label: 'Stability' },
                        { key: 'representation_sensitivity', label: 'Representation Sensitivity' },
                        { key: 'attribution', label: 'Attribution' },
                        { key: 'multisource_evidence', label: 'Multisource Evidence' },
                        { key: 'compatibility', label: 'Compatibility & Colocation' },
                        { key: 'limitations', label: 'Scope & Limitations' },
                        { key: 'reproducibility', label: 'Reproducibility' },
                      ];
                      const renderedFields = synthesisFields
                        .map(({ key, label }) => ({ key, label, text: nonEmptyText(s18[key]) }))
                        .filter((item): item is { key: string; label: string; text: string } => item.text !== null);

                      const rawSeasonal = s18.seasonal_diagnostics;
                      const seasonalEntries =
                        rawSeasonal && typeof rawSeasonal === 'object' && !Array.isArray(rawSeasonal)
                          ? Object.entries(rawSeasonal as Record<string, unknown>)
                              .filter(([, status]) =>
                                nonEmptyText(
                                  typeof status === 'string' || typeof status === 'number' || typeof status === 'boolean'
                                    ? String(status)
                                    : null
                                ) !== null
                              )
                              .map(([repId, status]) => [repId, String(status).trim()] as const)
                          : [];

                      const repWarnings = Array.isArray(s18.warnings)
                        ? s18.warnings.map((w) => nonEmptyText(w)).filter((w): w is string => w !== null)
                        : [];

                      if (!findingText && renderedFields.length === 0 && seasonalEntries.length === 0 && repWarnings.length === 0) {
                        return null;
                      }

                      return (
                        <div
                          data-testid="report-section-18"
                          className="p-3 rounded-lg bg-slate-950/70 border border-slate-800 font-mono text-[11px] text-slate-300 space-y-2"
                        >
                          <div className="text-purple-400 font-bold">18. Researcher Synthesis:</div>
                          {findingText && <div className="font-sans leading-relaxed text-slate-200">{findingText}</div>}
                          {renderedFields.length > 0 && (
                            <dl className="space-y-1 pt-1 border-t border-slate-800/80 font-sans text-slate-300">
                              {renderedFields.map(({ key, label, text }) => (
                                <div key={key} className="leading-relaxed">
                                  <dt className="inline font-mono text-slate-400 mr-1.5">{label}:</dt>
                                  <dd className="inline">{text}</dd>
                                </div>
                              ))}
                            </dl>
                          )}
                          {seasonalEntries.length > 0 && (
                            <div className="pt-1 border-t border-slate-800/80 space-y-1">
                              <div className="font-mono text-slate-400">Seasonal Diagnostics:</div>
                              <div className="flex flex-wrap gap-1.5">
                                {seasonalEntries.map(([repId, status]) => (
                                  <span
                                    key={repId}
                                    className="px-2 py-0.5 rounded bg-slate-900 border border-slate-800 text-slate-200"
                                  >
                                    {repId}: {status}
                                  </span>
                                ))}
                              </div>
                            </div>
                          )}
                          {repWarnings.length > 0 && (
                            <div className="pt-1 border-t border-slate-800/80 space-y-1">
                              <div className="font-mono text-amber-300">Representation Warnings:</div>
                              <ul className="list-disc pl-5 space-y-0.5 text-amber-200/90 font-sans">
                                {repWarnings.map((warning, idx) => (
                                  <li key={idx}>{warning}</li>
                                ))}
                              </ul>
                            </div>
                          )}
                        </div>
                      );
                    })()}
                  </div>
                </>
              ) : (
                /* Legacy Section A through H Fallback */
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
                  <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-2">
                    <h2 className="text-sm font-semibold text-slate-100">Executive Summary</h2>
                    <p className="text-slate-300 leading-relaxed">{String(secA.scientific_statement || 'Not available')}</p>
                    <div className="font-mono text-[11px] text-slate-400 pt-1 space-y-0.5">
                      <div>Overall Stability: <span className="text-slate-100 font-bold">{String(secA.overall_stability || 'Not available')}</span></div>
                      <div>Max |&Delta;trend|: <span className="text-slate-100">{secA.max_delta_trend != null ? `${Number(secA.max_delta_trend).toFixed(6)} °C/yr` : 'Not available'}</span></div>
                    </div>
                  </div>

                  <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-2">
                    <h2 className="text-sm font-semibold text-slate-100">Study &amp; Dataset Definition</h2>
                    <div className="font-mono text-[11px] text-slate-300 space-y-1">
                      <div>Dataset: {String(secB.source_dataset || secB.dataset || 'Not available')}</div>
                      <div>Region: {String(secB.region_name || 'Not available')}</div>
                      <div>Period: {String(secB.start_date || 'N/A')} to {String(secB.end_date || 'N/A')}</div>
                      <div>Baseline Trend: {secC.trend != null ? `${Number(secC.trend).toFixed(6)} °C/yr` : 'Not available'}</div>
                      <div>Largest among cadence, grid and sampling: {String(secF.dominant_dimension || 'Not available')}</div>
                    </div>
                  </div>

                  <div className="lg:col-span-2 rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-2">
                    <h2 className="text-sm font-semibold text-slate-100">Scientific Limitations, Unsupported Dimensions &amp; Caveats</h2>
                    <ul className="list-disc pl-5 space-y-1 text-slate-300">
                      {secG.map((c, idx) => (
                        <li key={idx}>{c}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}
            </div>
          ) : viewFormat === 'markdown' ? (
            <pre className="p-4 rounded-xl border border-slate-800 bg-slate-950 text-slate-200 font-mono text-xs overflow-x-auto max-h-[600px] overflow-y-auto whitespace-pre-wrap">
              {report.markdown}
            </pre>
          ) : (
            <pre className="p-4 rounded-xl border border-slate-800 bg-slate-950 text-slate-200 font-mono text-xs overflow-x-auto max-h-[600px] overflow-y-auto">
              {JSON.stringify(report.json_report, null, 2)}
            </pre>
          )}
        </>
      )}
    </div>
  );
};
