import React, { useEffect, useRef } from 'react';
import { Keyboard, X } from 'lucide-react';

interface KeyboardShortcutsModalProps {
  onClose: () => void;
}

const SHORTCUTS = [
  { keys: ['Alt', '1'], description: 'Navigate to Overview (Dashboard)' },
  { keys: ['Alt', '2'], description: 'Navigate to Dataset Explorer' },
  { keys: ['Alt', '3'], description: 'Navigate to Representations' },
  { keys: ['Alt', '4'], description: 'Navigate to Stability Analysis' },
  { keys: ['Alt', '5'], description: 'Navigate to Attribution' },
  { keys: ['?'], description: 'Show this keyboard shortcuts help' },
  { keys: ['Esc'], description: 'Close any open modal / overlay' },
];

export const KeyboardShortcutsModal: React.FC<KeyboardShortcutsModalProps> = ({ onClose }) => {
  const modalRef = useRef<HTMLDivElement>(null);

  // Close on Escape
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [onClose]);

  // Focus the first focusable element when modal opens
  useEffect(() => {
    const firstFocusable = modalRef.current?.querySelector<HTMLElement>(
      'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
    );
    firstFocusable?.focus();
  }, []);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Keyboard shortcuts"
      className="fixed inset-0 z-[200] flex items-center justify-center p-4"
    >
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/60 backdrop-blur-sm"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Panel */}
      <div ref={modalRef} className="relative z-10 w-full max-w-sm rounded-xl border border-slate-700 bg-slate-900 shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <div className="flex items-center space-x-2">
            <Keyboard className="w-4 h-4 text-blue-400" />
            <h2 className="text-sm font-semibold text-slate-100 font-mono">Keyboard Shortcuts</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close keyboard shortcuts"
            className="p-1 rounded text-slate-400 hover:text-white hover:bg-slate-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Shortcut list */}
        <ul className="px-5 py-4 space-y-2.5">
          {SHORTCUTS.map((shortcut, i) => (
            <li key={i} className="flex items-center justify-between gap-4">
              <span className="text-xs text-slate-300 font-mono">{shortcut.description}</span>
              <span className="flex items-center gap-1 shrink-0">
                {shortcut.keys.map((k, ki) => (
                  <React.Fragment key={ki}>
                    {ki > 0 && <span className="text-slate-600 text-[10px]">+</span>}
                    <kbd className="inline-flex items-center px-1.5 py-0.5 rounded border border-slate-600 bg-slate-800 text-[11px] font-mono text-slate-200 shadow-sm">
                      {k}
                    </kbd>
                  </React.Fragment>
                ))}
              </span>
            </li>
          ))}
        </ul>

        <p className="border-t border-slate-800 px-5 py-3 text-[11px] text-slate-500 font-mono">
          Shortcuts are disabled when focus is inside an input field.
        </p>
      </div>
    </div>
  );
};
