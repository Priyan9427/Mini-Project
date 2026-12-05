import React, { useState } from 'react';
import { KeyRound, ShieldAlert, X, LogOut, CheckCircle2 } from 'lucide-react';
import {
  clearAuthCredentials,
  getAuthCredentials,
  maskApiKey,
  setAuthCredentials,
} from '../api/authSession';

interface AuthSessionModalProps {
  onClose: () => void;
  authNotice?: string | null;
  onCredentialsChanged: () => void;
}

export const AuthSessionModal: React.FC<AuthSessionModalProps> = ({
  onClose,
  authNotice,
  onCredentialsChanged,
}) => {
  const existing = getAuthCredentials();
  const [apiKey, setApiKey] = useState(existing?.apiKey || '');
  const [tenantId, setTenantId] = useState(existing?.tenantId || '');
  const [formError, setFormError] = useState<string | null>(null);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    const cleanKey = apiKey.trim();
    const cleanTenant = tenantId.trim();

    if (!cleanKey) {
      setFormError('Enter a valid X-API-Key issued by the OceanX server.');
      return;
    }
    if (cleanTenant && !/^[a-zA-Z0-9_-]{3,64}$/.test(cleanTenant)) {
      setFormError('Optional X-Tenant-ID must be 3-64 alphanumeric characters, underscores, or hyphens.');
      return;
    }

    setAuthCredentials(cleanKey, cleanTenant || undefined);
    onCredentialsChanged();
    onClose();
  };

  const handleSignOut = () => {
    clearAuthCredentials();
    setApiKey('');
    setTenantId('');
    onCredentialsChanged();
    onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="auth-modal-title"
    >
      <div className="w-full max-w-md rounded-xl border border-slate-700 bg-slate-900 shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-800">
          <div className="flex items-center space-x-2 text-blue-400">
            <KeyRound className="w-4 h-4" />
            <h2 id="auth-modal-title" className="text-sm font-semibold text-white">
              Session API Authentication
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close authentication modal"
            className="p-1 rounded text-slate-400 hover:text-white hover:bg-slate-800"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSave} className="p-5 space-y-4 text-xs">
          {authNotice && (
            <div role="alert" className="p-3 rounded-lg border border-amber-700/60 bg-amber-950/30 text-amber-200 flex items-start space-x-2">
              <ShieldAlert className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
              <span>{authNotice}</span>
            </div>
          )}

          {formError && (
            <div className="p-3 rounded-lg border border-rose-800 bg-rose-950/30 text-rose-200 flex items-start space-x-2">
              <ShieldAlert className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
              <span>{formError}</span>
            </div>
          )}

          {existing && (
            <div className="p-2.5 rounded border border-emerald-800/60 bg-emerald-950/20 text-emerald-300 font-mono flex items-center space-x-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
              <span>Active key: {maskApiKey(existing.apiKey)}</span>
              {existing.tenantId && <span className="text-slate-400">({existing.tenantId})</span>}
            </div>
          )}

          <div className="space-y-1.5">
            <label htmlFor="oceanx-api-key-input" className="block font-medium text-slate-200">
              API Key (<code className="font-mono text-blue-300">X-API-Key</code>)
            </label>
            <input
              id="oceanx-api-key-input"
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="Enter issued API key..."
              autoComplete="off"
              className="w-full px-3 py-2 rounded bg-slate-950 border border-slate-700 focus:border-blue-500 focus:outline-none text-slate-100 font-mono"
            />
            <p className="text-[11px] text-slate-400">
              Stored in session-scoped memory/sessionStorage only (cleared when the browser tab closes; never written to localStorage).
            </p>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="oceanx-tenant-id-input" className="block font-medium text-slate-200">
              Tenant Context Override (Optional <code className="font-mono text-blue-300">X-Tenant-ID</code>)
            </label>
            <input
              id="oceanx-tenant-id-input"
              type="text"
              value={tenantId}
              onChange={(e) => setTenantId(e.target.value)}
              placeholder="Leave blank to use key's server-assigned tenant"
              autoComplete="off"
              className="w-full px-3 py-2 rounded bg-slate-950 border border-slate-700 focus:border-blue-500 focus:outline-none text-slate-100 font-mono"
            />
            <p className="text-[11px] text-slate-500">
              Authoritative tenant identity and RBAC role are enforced server-side from your API key; mismatched headers return HTTP 403.
            </p>
          </div>

          <div className="flex items-center justify-between pt-2 border-t border-slate-800">
            {existing ? (
              <button
                type="button"
                onClick={handleSignOut}
                className="inline-flex items-center space-x-1.5 px-3 py-2 rounded bg-slate-800 hover:bg-slate-700 text-rose-300 border border-slate-700 font-medium"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>Clear Session</span>
              </button>
            ) : (
              <span />
            )}
            <div className="flex items-center space-x-2">
              <button
                type="button"
                onClick={onClose}
                className="px-3 py-2 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 font-medium"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-4 py-2 rounded bg-blue-600 hover:bg-blue-500 text-white font-semibold"
              >
                Save Credentials
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
};
