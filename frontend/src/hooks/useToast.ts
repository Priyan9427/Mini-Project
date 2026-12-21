import { useToastContext, type ToastType } from '../contexts/toastContextAtom';

/**
 * Hook for showing and dismissing toast notifications from anywhere inside ToastProvider.
 *
 * @example
 * const { showToast } = useToast();
 * showToast({ message: 'Export complete', type: 'success' });
 */
export function useToast() {
  const ctx = useToastContext();
  if (!ctx) {
    throw new Error('useToast must be called inside <ToastProvider>');
  }
  return ctx;
}

export type { ToastType };
