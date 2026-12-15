import { useCallback, useSyncExternalStore } from 'react';
import {
  getViewMode,
  setViewMode,
  subscribeViewMode,
  type ViewMode,
} from './viewMode';

/**
 * Reads the persisted view mode and keeps every consumer in sync.
 *
 * `useSyncExternalStore` is used instead of context so that the preference is
 * shared across independently mounted screens (header toggle and page-level
 * guidance) without introducing a second provider or a duplicate store.
 */
export function useViewMode(): {
  mode: ViewMode;
  isSimple: boolean;
  isResearch: boolean;
  setMode: (mode: ViewMode) => void;
  toggle: () => void;
} {
  const mode = useSyncExternalStore(subscribeViewMode, getViewMode, () => 'simple' as ViewMode);

  const setMode = useCallback((next: ViewMode) => {
    setViewMode(next);
  }, []);

  const toggle = useCallback(() => {
    setViewMode(mode === 'simple' ? 'research' : 'simple');
  }, [mode]);

  return {
    mode,
    isSimple: mode === 'simple',
    isResearch: mode === 'research',
    setMode,
    toggle,
  };
}
