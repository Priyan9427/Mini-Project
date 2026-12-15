import type { GlossaryEntry } from './glossaryTypes';
import { OCEANOGRAPHY_TERMS } from './glossaryOceanography';
import { RESEARCH_TERMS } from './glossaryResearch';
import { STATISTICS_TERMS } from './glossaryStatistics';
import { APPLICATION_TERMS } from './glossaryApplication';

export type GlossaryCategory = 'oceanography' | 'research' | 'statistics' | 'application';

export const GLOSSARY_CATEGORIES: readonly {
  id: GlossaryCategory;
  label: string;
  entries: readonly GlossaryEntry[];
}[] = [
  { id: 'oceanography', label: 'Oceanography fundamentals', entries: OCEANOGRAPHY_TERMS },
  { id: 'research', label: 'Research concepts', entries: RESEARCH_TERMS },
  { id: 'statistics', label: 'Statistical concepts', entries: STATISTICS_TERMS },
  { id: 'application', label: 'Application terminology', entries: APPLICATION_TERMS },
];

const ALL_ENTRIES: GlossaryEntry[] = GLOSSARY_CATEGORIES.flatMap((category) => [...category.entries]);

function buildGlossary(entries: GlossaryEntry[]): Readonly<Record<string, GlossaryEntry>> {
  const map: Record<string, GlossaryEntry> = {};
  for (const entry of entries) {
    if (map[entry.id]) {
      throw new Error(`Duplicate glossary id: ${entry.id}`);
    }
    if (!entry.simple.trim() || !entry.research.trim()) {
      throw new Error(`Glossary entry ${entry.id} is missing an explanation`);
    }
    map[entry.id] = entry;
  }
  return Object.freeze(map);
}

/**
 * The canonical glossary. `TermHelp`, `ScreenGuide` and the unit tests all read
 * from this object, so there is exactly one wording per term.
 */
export const GLOSSARY = buildGlossary(ALL_ENTRIES);

export type TermId = keyof typeof GLOSSARY;

export const GLOSSARY_TERM_COUNT = ALL_ENTRIES.length;

export function getTerm(id: TermId): GlossaryEntry {
  return GLOSSARY[id];
}

export function isTermId(value: string): value is TermId {
  return Object.prototype.hasOwnProperty.call(GLOSSARY, value);
}

/** Category membership, used by the guide and the glossary panel. */
export function categoryOf(id: TermId): GlossaryCategory {
  const category = GLOSSARY_CATEGORIES.find((candidate) =>
    candidate.entries.some((entry) => entry.id === id),
  );
  return category?.id ?? 'application';
}

/** Every term whose `where` list mentions the given screen. */
export function termsForScreen(screen: string): GlossaryEntry[] {
  return ALL_ENTRIES.filter((entry) => entry.where.includes(screen));
}

export type { GlossaryEntry };
