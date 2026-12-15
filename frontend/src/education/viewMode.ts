/**
 * Simple / Research view-mode preference.
 *
 * This is the application's only view-mode setting. It follows the same shape as
 * `api/authSession.ts`: one module owns the key, a safe storage accessor, an
 * in-memory fallback for non-browser environments, and a listener set so the
 * UI stays in sync. It is a presentation preference only - it never touches
 * query data, scientific values or persisted results.
 *
 * Simple View is the default and is used whenever the stored value is absent or
 * unrecognised.
 */

export type ViewMode = 'simple' | 'research';

export const VIEW_MODE_STORAGE_KEY = 'oceanx_view_mode';

export const DEFAULT_VIEW_MODE: ViewMode = 'simple';

const listeners = new Set<() => void>();
let memoryMode: ViewMode | null = null;

function getStorageSafe(): Storage | null {
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      return window.localStorage;
    }
  } catch {
    return null;
  }
  return null;
}

function normalise(value: string | null | undefined): ViewMode | null {
  return value === 'simple' || value === 'research' ? value : null;
}

export function getViewMode(): ViewMode {
  const storage = getStorageSafe();
  const stored = normalise(storage?.getItem(VIEW_MODE_STORAGE_KEY));
  if (stored) {
    memoryMode = stored;
    return stored;
  }
  return memoryMode ?? DEFAULT_VIEW_MODE;
}

export function setViewMode(mode: ViewMode): ViewMode {
  memoryMode = mode;
  const storage = getStorageSafe();
  if (storage) {
    try {
      storage.setItem(VIEW_MODE_STORAGE_KEY, mode);
    } catch {
      // A full or disabled storage must not break the toggle.
    }
  }
  listeners.forEach((listener) => listener());
  return mode;
}

/** Test / reset helper: returns to the documented default. */
export function resetViewMode(): void {
  memoryMode = null;
  const storage = getStorageSafe();
  try {
    storage?.removeItem(VIEW_MODE_STORAGE_KEY);
  } catch {
    // ignore
  }
  listeners.forEach((listener) => listener());
}

export function subscribeViewMode(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export const VIEW_MODE_LABELS: Record<ViewMode, string> = {
  simple: 'Simple View',
  research: 'Research View',
};

export const VIEW_MODE_DESCRIPTIONS: Record<ViewMode, string> = {
  simple: 'Plain-language explanations, friendly labels and clear guidance on what to do.',
  research: 'Formal terminology, parameters, assumptions and evidence identifiers.',
};
