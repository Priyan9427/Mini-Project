/**
 * Global keyboard shortcut handler for OceanX.
 * Uses Alt+key combinations to avoid browser conflicts.
 * Plain single-key shortcuts (e.g. "?") are also supported.
 */
import { useEffect } from 'react';

type ShortcutMap = Record<string, () => void>;

export function useKeyboardShortcuts(shortcuts: ShortcutMap): void {
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      // Skip if focus is in an input, textarea, or select
      const tag = (e.target as HTMLElement)?.tagName?.toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select') return;
      // Skip if modifier keys other than Alt are held
      if (e.ctrlKey || e.metaKey) return;

      const key = `${e.altKey ? 'alt+' : ''}${e.key.toLowerCase()}`;
      if (shortcuts[key]) {
        e.preventDefault();
        shortcuts[key]();
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [shortcuts]);
}
