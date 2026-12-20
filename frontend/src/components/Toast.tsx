/**
 * Toast notification system — portal-based, slide-in from top-right.
 *
 * Supports four severity levels that map to the app's dark-theme palette:
 *   success  → emerald
 *   error    → rose
 *   warning  → amber
 *   info     → blue
 *
 * Auto-dismiss: 4 s (errors: 6 s). Max 5 visible at once.
 * Rendered via createPortal into document.body so stacking contexts don't clip.
 */
import React, { useContext } from 'react';
import { createPortal } from 'react-dom';
import { CheckCircle2, XCircle, AlertTriangle, Info, X } from 'lucide-react';
import { ToastContext, type ToastItem, type ToastType } from '../contexts/ToastContext';

// ── Per-type style tokens ─────────────────────────────────────────────────────

type StyleTokens = {
  container: string;
  icon: React.ReactElement;
  dismiss: string;
};

function styleFor(type: ToastType): StyleTokens {
  switch (type) {
    case 'success':
      return {
        container:
          'border border-emerald-700/60 bg-emerald-950/90 text-emerald-100 shadow-lg shadow-emerald-950/40',
        icon: <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />,
        dismiss: 'text-emerald-400 hover:text-emerald-100',
      };
    case 'error':
      return {
        container:
          'border border-rose-700/60 bg-rose-950/90 text-rose-100 shadow-lg shadow-rose-950/40',
        icon: <XCircle className="w-4 h-4 text-rose-400 shrink-0" />,
        dismiss: 'text-rose-400 hover:text-rose-100',
      };
    case 'warning':
      return {
        container:
          'border border-amber-700/60 bg-amber-950/90 text-amber-100 shadow-lg shadow-amber-950/40',
        icon: <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />,
        dismiss: 'text-amber-400 hover:text-amber-100',
      };
    case 'info':
    default:
      return {
        container:
          'border border-blue-700/60 bg-blue-950/90 text-blue-100 shadow-lg shadow-blue-950/40',
        icon: <Info className="w-4 h-4 text-blue-400 shrink-0" />,
        dismiss: 'text-blue-400 hover:text-blue-100',
      };
  }
}

// ── Single Toast item ─────────────────────────────────────────────────────────

interface ToastItemProps {
  toast: ToastItem;
  onDismiss: (id: string) => void;
}

const ToastItemComponent: React.FC<ToastItemProps> = ({ toast, onDismiss }) => {
  const tokens = styleFor(toast.type);

  return (
    <div
      role="alert"
      aria-live="assertive"
      aria-atomic="true"
      className={`toast-enter flex items-start gap-3 w-full max-w-sm rounded-lg px-4 py-3 text-xs font-mono backdrop-blur-sm pointer-events-auto ${tokens.container}`}
    >
      {tokens.icon}
      <span className="flex-1 leading-relaxed break-words">{toast.message}</span>
      <button
        type="button"
        aria-label="Dismiss notification"
        onClick={() => onDismiss(toast.id)}
        className={`shrink-0 mt-0.5 transition-colors ${tokens.dismiss}`}
      >
        <X className="w-3.5 h-3.5" />
      </button>
    </div>
  );
};

// ── Toast container (portalled into document.body) ────────────────────────────

export const ToastContainer: React.FC = () => {
  const ctx = useContext(ToastContext);
  if (!ctx || ctx.toasts.length === 0) return null;

  return createPortal(
    <div
      aria-label="Notifications"
      className="fixed top-4 right-4 z-[9999] flex flex-col gap-2 items-end pointer-events-none"
      style={{ maxWidth: '24rem' }}
    >
      {ctx.toasts.map((toast) => (
        <ToastItemComponent
          key={toast.id}
          toast={toast}
          onDismiss={ctx.dismissToast}
        />
      ))}
    </div>,
    document.body
  );
};
