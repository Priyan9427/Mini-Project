import React from 'react';
import { AlertTriangle, Inbox, KeyRound, RefreshCw, ShieldAlert } from 'lucide-react';

/**
 * Explicit data-availability states shared by the workflow surfaces.
 *
 * SUCCESS is never rendered by this component: callers render the actual data.
 * AUTH_REQUIRED and FORBIDDEN are deliberately distinct from EMPTY so that a
 * 401/403 response can never be presented as "no data exists".
 */
export type DataState = 'AUTH_REQUIRED' | 'LOADING' | 'EMPTY' | 'SUCCESS' | 'ERROR' | 'FORBIDDEN';

export type DataFailureState = 'AUTH_REQUIRED' | 'FORBIDDEN' | 'ERROR';

/** HTTP status for ApiAuthError and AxiosError-compatible failures. */
export function getHttpStatus(error: unknown): number | null {
  if (!error || typeof error !== 'object') return null;
  const statusCode = (error as { statusCode?: unknown }).statusCode;
  if (typeof statusCode === 'number') return statusCode;
  const response = (error as { response?: { status?: unknown } }).response;
  if (response && typeof response.status === 'number') return response.status;
  return null;
}

/**
 * Classify a failed request without collapsing authentication or authorization
 * failures into a generic error or, worse, into an empty result.
 */
export function classifyRequestFailure(error: unknown): DataFailureState {
  const status = getHttpStatus(error);
  if (status === 401) return 'AUTH_REQUIRED';
  if (status === 403) return 'FORBIDDEN';
  return 'ERROR';
}

interface DataStatePanelProps {
  state: Exclude<DataState, 'SUCCESS'>;
  title: string;
  description?: React.ReactNode;
  detail?: React.ReactNode;
  onRetry?: () => void;
  retryLabel?: string;
  retryDisabled?: boolean;
  onRequestAuth?: () => void;
  authLabel?: string;
  compact?: boolean;
  testId?: string;
  className?: string;
}

const CONTAINER_TONE: Record<Exclude<DataState, 'SUCCESS'>, string> = {
  AUTH_REQUIRED: 'border-amber-700/60 bg-amber-950/25 text-amber-200',
  LOADING: 'border-slate-800 bg-slate-900/50 text-slate-400',
  EMPTY: 'border-slate-800 bg-slate-900/50 text-slate-300',
  ERROR: 'border-rose-800 bg-rose-950/25 text-rose-200',
  FORBIDDEN: 'border-rose-800 bg-rose-950/25 text-rose-200',
};

const STATE_LABEL: Record<Exclude<DataState, 'SUCCESS'>, string> = {
  AUTH_REQUIRED: 'AUTHENTICATION REQUIRED',
  LOADING: 'LOADING',
  EMPTY: 'NO DATA RETURNED',
  ERROR: 'REQUEST FAILED',
  FORBIDDEN: 'ACCESS FORBIDDEN',
};

function StateIcon({ state }: { state: Exclude<DataState, 'SUCCESS'> }) {
  switch (state) {
    case 'AUTH_REQUIRED':
      return <KeyRound className="w-4 h-4 text-amber-400 shrink-0" aria-hidden="true" />;
    case 'LOADING':
      return <RefreshCw className="w-4 h-4 text-blue-400 animate-spin shrink-0" aria-hidden="true" />;
    case 'EMPTY':
      return <Inbox className="w-4 h-4 text-slate-400 shrink-0" aria-hidden="true" />;
    case 'FORBIDDEN':
      return <ShieldAlert className="w-4 h-4 text-rose-400 shrink-0" aria-hidden="true" />;
    case 'ERROR':
      return <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" aria-hidden="true" />;
  }
}

export const DataStatePanel: React.FC<DataStatePanelProps> = ({
  state,
  title,
  description,
  detail,
  onRetry,
  retryLabel = 'Retry',
  retryDisabled = false,
  onRequestAuth,
  authLabel = 'Authenticate',
  compact = false,
  testId,
  className = '',
}) => {
  const role = state === 'LOADING' || state === 'EMPTY' || state === 'AUTH_REQUIRED' ? 'status' : 'alert';
  return (
    <div
      role={role}
      data-testid={testId ?? `data-state-${state.toLowerCase()}`}
      data-state={state}
      className={`rounded-xl border ${CONTAINER_TONE[state]} ${
        compact ? 'px-3 py-2.5' : 'p-4 sm:p-5'
      } ${className}`}
    >
      <div className="flex items-start gap-2.5">
        <StateIcon state={state} />
        <div className="min-w-0 flex-1 space-y-1">
          <p className="text-[10px] font-mono uppercase tracking-wider opacity-70">{STATE_LABEL[state]}</p>
          <p className={`font-semibold ${compact ? 'text-xs' : 'text-sm'}`}>{title}</p>
          {description && (
            <div className={`${compact ? 'text-[11px]' : 'text-xs'} leading-relaxed opacity-90`}>
              {description}
            </div>
          )}
          {detail && (
            <p className="text-[11px] font-mono break-words opacity-80" data-testid="data-state-detail">
              {detail}
            </p>
          )}
          {(onRetry || (state === 'AUTH_REQUIRED' && onRequestAuth)) && (
            <div className="flex flex-wrap items-center gap-2 pt-1">
              {state === 'AUTH_REQUIRED' && onRequestAuth && (
                <button
                  type="button"
                  onClick={onRequestAuth}
                  className="inline-flex items-center gap-1.5 px-3 py-1 rounded bg-amber-600/20 hover:bg-amber-600/30 border border-amber-500/40 text-amber-100 font-mono text-[11px]"
                >
                  <KeyRound className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>{authLabel}</span>
                </button>
              )}
              {onRetry && (
                <button
                  type="button"
                  onClick={onRetry}
                  disabled={retryDisabled}
                  className="inline-flex items-center gap-1.5 px-3 py-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed border border-slate-600 text-slate-100 font-mono text-[11px]"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${retryDisabled ? 'animate-spin' : ''}`} aria-hidden="true" />
                  <span>{retryLabel}</span>
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
