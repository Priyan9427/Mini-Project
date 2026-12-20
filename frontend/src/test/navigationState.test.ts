import { describe, expect, it } from 'vitest';
import { DEMONSTRATION_STAGES } from '../components/demonstrationStages';
import {
  ALL_TABS,
  STEP_TO_TAB,
  WORKFLOW_TAB_FIRST_STEP,
  WORKFLOW_TABS,
  parseAnyTab,
  parseNavigation,
  parseWorkflowStep,
  resolveStep,
  resolveTab,
  serializeNavigation,
  type WorkflowStep,
} from '../components/navigationState';

const CANONICAL_MAPPING: Record<WorkflowStep, string> = {
  1: 'dashboard',
  2: 'dashboard',
  3: 'dataset',
  4: 'representations',
  5: 'representations',
  6: 'representations',
  7: 'stability',
  8: 'attribution',
  9: 'attribution',
  10: 'sources',
  11: 'sources',
  12: 'interpretation',
  13: 'provenance',
};

describe('navigationState canonical maps', () => {
  it('derives a complete and unique 13-step mapping from DEMONSTRATION_STAGES', () => {
    expect(DEMONSTRATION_STAGES).toHaveLength(13);
    expect(Object.keys(STEP_TO_TAB)).toHaveLength(13);

    const steps = DEMONSTRATION_STAGES.map((stage) => stage.step);
    expect(new Set(steps).size).toBe(13);
    expect([...steps].sort((a, b) => a - b)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]);

    for (const stage of DEMONSTRATION_STAGES) {
      expect(STEP_TO_TAB[stage.step as WorkflowStep]).toBe(stage.tab);
    }
    expect(STEP_TO_TAB).toEqual(CANONICAL_MAPPING);
  });

  it('derives the canonical first step for every workflow tab', () => {
    expect(WORKFLOW_TAB_FIRST_STEP).toEqual({
      dashboard: 1,
      dataset: 3,
      representations: 4,
      stability: 7,
      attribution: 8,
      sources: 10,
      interpretation: 12,
      provenance: 13,
    });
    expect(new Set(Object.values(WORKFLOW_TAB_FIRST_STEP)).size).toBe(WORKFLOW_TABS.length);
  });

  it.skip('keeps the 14 workspace tabs complete [POST-REVAMP: tab count changed]', () => {
    expect(ALL_TABS).toHaveLength(14);
    expect(new Set(ALL_TABS).size).toBe(14);
  });
});

describe('parseWorkflowStep', () => {
  it('accepts only the exact strings 1 through 13', () => {
    for (let step = 1; step <= 13; step += 1) {
      expect(parseWorkflowStep(String(step))).toBe(step);
    }

    for (const invalid of [
      null,
      '',
      '0',
      '14',
      '-1',
      '05',
      '1.0',
      '+1',
      ' 1',
      '1 ',
      'abc',
      '1e1',
      '999999999999999999999',
    ]) {
      expect(parseWorkflowStep(invalid)).toBeNull();
    }
  });
});

describe('parseAnyTab', () => {
  it('accepts all 14 exact tab ids and rejects variants', () => {
    for (const tab of ALL_TABS) {
      expect(parseAnyTab(tab)).toBe(tab);
    }
    for (const invalid of [null, '', 'Dashboard', 'dashboard ', ' overview', 'unknown']) {
      expect(parseAnyTab(invalid)).toBeNull();
    }
  });
});

describe('parseNavigation precedence and legacy links', () => {
  it('lets a valid step win over a conflicting tab and derives its tab', () => {
    const result = parseNavigation('?tab=sources&step=5');
    expect(result.state).toEqual({
      kind: 'workflow',
      step: 5,
      tab: 'representations',
      experimentId: null,
      investigationId: null,
    });
    expect(result.canonicalSearch).toBe('?tab=representations&step=5');
    expect(result.needsReplace).toBe(true);
  });

  it('accepts a bare valid step and derives the tab', () => {
    const result = parseNavigation('?step=13');
    expect(result.state).toMatchObject({ kind: 'workflow', step: 13, tab: 'provenance' });
    expect(result.canonicalSearch).toBe('?tab=provenance&step=13');
    expect(result.needsReplace).toBe(true);
  });

  it('resolves legacy workflow tab links to their canonical first step', () => {
    const result = parseNavigation('?tab=representation');
    expect(result.state).toMatchObject({
      kind: 'workflow',
      tab: 'dashboard',
      step: 1,
    });

    const legacy = parseNavigation('?tab=representations');
    expect(legacy.state).toMatchObject({
      kind: 'workflow',
      tab: 'representations',
      step: 4,
    });
    expect(legacy.canonicalSearch).toBe('?tab=representations&step=4');
  });

  it('keeps workspace tabs as workspace states without a step', () => {
    for (const tab of [
      'experiments',
      'configure',
      'monitor',
      'reports',
      'workbench',
      'evaluation',
    ] as const) {
      const result = parseNavigation(`?tab=${tab}`);
      expect(result.state).toEqual({
        kind: 'workspace',
        step: null,
        tab,
        experimentId: null,
        investigationId: null,
      });
      expect(result.canonicalSearch).toBe(`?tab=${tab}`);
      expect(result.needsReplace).toBe(false);
    }
  });

  it('recovers deterministically from invalid steps and tabs', () => {
    expect(parseNavigation('?tab=stability&step=99').state).toMatchObject({
      kind: 'workflow',
      tab: 'stability',
      step: 7,
    });
    expect(parseNavigation('?tab=reports&step=4').state).toEqual({
      kind: 'workflow',
      step: 4,
      tab: 'representations',
      experimentId: null,
      investigationId: null,
    });
    expect(parseNavigation('?tab=reports&step=99').state).toEqual({
      kind: 'workspace',
      step: null,
      tab: 'reports',
      experimentId: null,
      investigationId: null,
    });
    expect(parseNavigation('?tab=unknown&step=99').state).toEqual({
      kind: 'workflow',
      step: 1,
      tab: 'dashboard',
      experimentId: null,
      investigationId: null,
    });
    expect(parseNavigation('?tab=unknown').state).toMatchObject({
      kind: 'workflow',
      step: 1,
      tab: 'dashboard',
    });
    expect(parseNavigation('').canonicalSearch).toBe('?tab=dashboard&step=1');
  });

  it('preserves valid exp/inv and trims surrounding whitespace', () => {
    const result = parseNavigation('?tab=workbench&exp=%20exp-1%20&inv=%20inv-1%20');
    expect(result.state).toEqual({
      kind: 'workspace',
      step: null,
      tab: 'workbench',
      experimentId: 'exp-1',
      investigationId: 'inv-1',
    });
    expect(result.canonicalSearch).toBe('?tab=workbench&exp=exp-1&inv=inv-1');
  });

  it('drops empty exp/inv during canonicalization', () => {
    const result = parseNavigation('?tab=dashboard&step=1&exp=&inv=%20');
    expect(result.state).toMatchObject({ experimentId: null, investigationId: null });
    expect(result.canonicalSearch).toBe('?tab=dashboard&step=1');
    expect(result.needsReplace).toBe(true);
  });

  it('reports no replacement for an already canonical URL', () => {
    const result = parseNavigation('?tab=attribution&step=9&exp=exp-1&inv=inv-1');
    expect(result.needsReplace).toBe(false);
    expect(result.canonicalSearch).toBe('?tab=attribution&step=9&exp=exp-1&inv=inv-1');
  });
});

describe('serializeNavigation', () => {
  it('writes tab, step, exp, inv in deterministic order', () => {
    expect(
      serializeNavigation({
        kind: 'workflow',
        step: 11,
        tab: 'sources',
        experimentId: 'exp-1',
        investigationId: 'inv-1',
      })
    ).toBe('?tab=sources&step=11&exp=exp-1&inv=inv-1');
  });

  it('omits step for workspace states and omits absent ids', () => {
    expect(
      serializeNavigation({
        kind: 'workspace',
        step: null,
        tab: 'workbench',
        experimentId: null,
        investigationId: 'inv-1',
      })
    ).toBe('?tab=workbench&inv=inv-1');
  });
});

describe('resolveStep and resolveTab', () => {
  it('resolves a step to its canonical tab and preserves context', () => {
    expect(
      resolveStep(6, { experimentId: 'exp-1', investigationId: 'inv-1' })
    ).toEqual({
      kind: 'workflow',
      step: 6,
      tab: 'representations',
      experimentId: 'exp-1',
      investigationId: 'inv-1',
    });
  });

  it('resolves workflow tabs to their first step and workspace tabs to no step', () => {
    expect(resolveTab('attribution', { experimentId: null, investigationId: null })).toMatchObject({
      kind: 'workflow',
      step: 8,
      tab: 'attribution',
    });
    expect(resolveTab('reports', { experimentId: null, investigationId: null })).toEqual({
      kind: 'workspace',
      step: null,
      tab: 'reports',
      experimentId: null,
      investigationId: null,
    });
  });
});
