/**
 * Toast context atom — the React context object, shared types, and accessor hook.
 * Separated from ToastContext.tsx (which contains the provider component) to
 * satisfy the react/only-export-components lint rule.
 */
import { createContext, useContext } from 'react';

export type ToastType = 'success' | 'error' | 'warning' | 'info';

export interface ToastItem {
  id: string;
  message: string;
  type: ToastType;
}

export interface ToastContextValue {
  toasts: ToastItem[];
  showToast: (opts: { message: string; type: ToastType }) => void;
  dismissToast: (id: string) => void;
}

export const ToastContext = createContext<ToastContextValue | null>(null);

export function useToastContext(): ToastContextValue | null {
  return useContext(ToastContext);
}
