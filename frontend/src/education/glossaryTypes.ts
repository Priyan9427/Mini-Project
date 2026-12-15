/**
 * Canonical OceanX glossary types.
 *
 * `GLOSSARY` in `glossary.ts` is the single source of truth for every
 * user-facing explanation: `TermHelp`, `ScreenGuide` and the tests all read
 * from it, so a term can never say one thing in one screen and something else
 * in another.
 *
 * Content rules enforced by review (see `docs/education/OCEANX_BEGINNER_GUIDE.md`):
 * - `simple` must explain the actual meaning, not swap jargon for a synonym.
 * - `research` must preserve the formal term, assumptions and limitations.
 * - `status` records what the *implementation* does, never what the proposal
 *   intended. A term is not `IMPLEMENTED` because it appears in a document.
 */

export type ImplementationStatus =
  | 'IMPLEMENTED'
  | 'PARTIALLY_IMPLEMENTED'
  | 'UNSUPPORTED'
  | 'DOCUMENTED_ONLY'
  | 'NOT_APPLICABLE';

export interface GlossaryEntry {
  /** Stable identifier used by screens and tests. */
  id: string;
  /** The formal scientific or engineering term shown in Research View. */
  formal: string;
  /** The plain-language display label used in Simple View. */
  simpleLabel: string;
  /** Everyday-English meaning. Never weakens a limitation. */
  simple: string;
  /** Formal meaning, including assumptions or boundaries that matter. */
  research: string;
  /** Why OceanX has this concept at all. */
  why: string;
  /** Optional short worked example. */
  example?: string;
  /** Screens where the term is visible. */
  where: string[];
  /** What the current implementation actually supports. */
  status: ImplementationStatus;
  /** Implementation or documentation reference backing the entry. */
  source: string;
  /** Boundary the reader must not cross, when one exists. */
  caveat?: string;
}

export const IMPLEMENTATION_STATUS_LABELS: Record<ImplementationStatus, string> = {
  IMPLEMENTED: 'Implemented',
  PARTIALLY_IMPLEMENTED: 'Partially implemented',
  UNSUPPORTED: 'Unsupported',
  DOCUMENTED_ONLY: 'Documented only',
  NOT_APPLICABLE: 'Not applicable',
};

export const IMPLEMENTATION_STATUS_CLASSES: Record<ImplementationStatus, string> = {
  IMPLEMENTED: 'border-emerald-700/60 bg-emerald-950/40 text-emerald-300',
  PARTIALLY_IMPLEMENTED: 'border-amber-700/60 bg-amber-950/40 text-amber-200',
  UNSUPPORTED: 'border-orange-700/60 bg-orange-950/40 text-orange-300',
  DOCUMENTED_ONLY: 'border-slate-600/70 bg-slate-800/60 text-slate-300',
  NOT_APPLICABLE: 'border-slate-700/60 bg-slate-900/60 text-slate-400',
};
