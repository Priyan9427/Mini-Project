import type { ActiveTab } from './Navigation';
import { DEMONSTRATION_STAGES } from './demonstrationStages';

/**
 * Workflow navigation is step-first: `step` is the source of truth and the
 * workspace tab is derived from it. `DEMONSTRATION_STAGES` remains the only
 * definition of the 13 scientific steps; the maps below are derived from it at
 * module initialization and validated for completeness and uniqueness.
 */

export type WorkflowStep =
  | 1
  | 2
  | 3
  | 4
  | 5
  | 6
  | 7
  | 8
  | 9
  | 10
  | 11
  | 12
  | 13;

export type WorkflowTab =
  | 'dashboard'
  | 'dataset'
  | 'representations'
  | 'stability'
  | 'attribution'
  | 'sources'
  | 'interpretation'
  | 'provenance';

export type WorkspaceTab =
  | 'experiments'
  | 'configure'
  | 'monitor'
  | 'reports'
  | 'workbench'
  | 'evaluation'
  | 'about';

export const WORKFLOW_TABS: readonly WorkflowTab[] = [
  'dashboard',
  'dataset',
  'representations',
  'stability',
  'attribution',
  'sources',
  'interpretation',
  'provenance',
];

export const WORKSPACE_TABS: readonly WorkspaceTab[] = [
  'experiments',
  'configure',
  'monitor',
  'reports',
  'workbench',
  'evaluation',
  'about',
];

export const ALL_TABS: readonly ActiveTab[] = [...WORKFLOW_TABS, ...WORKSPACE_TABS];

export interface NavigationContext {
  experimentId: string | null;
  investigationId: string | null;
}

export type NavigationState =
  | ({
      kind: 'workflow';
      step: WorkflowStep;
      tab: WorkflowTab;
    } & NavigationContext)
  | ({
      kind: 'workspace';
      step: null;
      tab: WorkspaceTab;
    } & NavigationContext);

export interface ParseResult {
  state: NavigationState;
  canonicalSearch: string;
  needsReplace: boolean;
}

function isWorkflowStepNumber(value: number): value is WorkflowStep {
  return Number.isInteger(value) && value >= 1 && value <= 13;
}

export function isWorkflowStep(value: number): value is WorkflowStep {
  return isWorkflowStepNumber(value);
}

function buildStepToTab(): Record<WorkflowStep, WorkflowTab> {
  const stageByStep = new Map<number, (typeof DEMONSTRATION_STAGES)[number]>();

  for (const stage of DEMONSTRATION_STAGES) {
    if (!isWorkflowStepNumber(stage.step)) {
      throw new Error(`DEMONSTRATION_STAGES contains an invalid step: ${String(stage.step)}`);
    }
    if (stageByStep.has(stage.step)) {
      throw new Error(`DEMONSTRATION_STAGES defines step ${stage.step} more than once.`);
    }
    if (!(WORKFLOW_TABS as readonly string[]).includes(stage.tab)) {
      throw new Error(
        `DEMONSTRATION_STAGES step ${stage.step} points at non-workflow tab "${stage.tab}".`
      );
    }
    stageByStep.set(stage.step, stage);
  }

  if (stageByStep.size !== 13) {
    throw new Error(
      `DEMONSTRATION_STAGES must define exactly 13 steps; found ${stageByStep.size}.`
    );
  }

  const mapping = {} as Record<WorkflowStep, WorkflowTab>;
  for (let step = 1; step <= 13; step += 1) {
    const stage = stageByStep.get(step);
    if (!stage) {
      throw new Error(`DEMONSTRATION_STAGES is missing step ${step}.`);
    }
    mapping[step as WorkflowStep] = stage.tab as WorkflowTab;
  }

  return Object.freeze(mapping);
}

function buildFirstStepByWorkflowTab(): Record<WorkflowTab, WorkflowStep> {
  const firstSteps = new Map<WorkflowTab, WorkflowStep>();

  for (const stage of DEMONSTRATION_STAGES) {
    const tab = stage.tab as WorkflowTab;
    if (!firstSteps.has(tab)) {
      firstSteps.set(tab, stage.step as WorkflowStep);
    }
  }

  const mapping = {} as Record<WorkflowTab, WorkflowStep>;
  for (const tab of WORKFLOW_TABS) {
    const step = firstSteps.get(tab);
    if (step === undefined) {
      throw new Error(`DEMONSTRATION_STAGES does not assign any step to workflow tab "${tab}".`);
    }
    mapping[tab] = step;
  }

  return Object.freeze(mapping);
}

export const STEP_TO_TAB = buildStepToTab();
export const WORKFLOW_TAB_FIRST_STEP = buildFirstStepByWorkflowTab();

export function isWorkflowTab(tab: ActiveTab): tab is WorkflowTab {
  return (WORKFLOW_TABS as readonly string[]).includes(tab);
}

export function isWorkspaceTab(tab: ActiveTab): tab is WorkspaceTab {
  return (WORKSPACE_TABS as readonly string[]).includes(tab);
}

/**
 * Strict step grammar: only the exact strings "1" through "13" are accepted.
 * Values such as "0", "05", "+1", "1.0", and whitespace are rejected rather
 * than coerced.
 */
export function parseWorkflowStep(raw: string | null): WorkflowStep | null {
  if (raw === null) return null;
  if (!/^(?:[1-9]|1[0-3])$/.test(raw)) return null;
  const value = Number(raw);
  return isWorkflowStepNumber(value) ? value : null;
}

export function parseAnyTab(raw: string | null): ActiveTab | null {
  if (raw === null) return null;
  return (ALL_TABS as readonly string[]).includes(raw) ? (raw as ActiveTab) : null;
}

export function cleanId(raw: string | null): string | null {
  if (raw === null) return null;
  const trimmed = raw.trim();
  return trimmed.length > 0 ? trimmed : null;
}

export function serializeNavigation(state: NavigationState): string {
  const params = new URLSearchParams();
  params.set('tab', state.tab);
  if (state.kind === 'workflow') {
    params.set('step', String(state.step));
  }
  if (state.experimentId) {
    params.set('exp', state.experimentId);
  }
  if (state.investigationId) {
    params.set('inv', state.investigationId);
  }
  return `?${params.toString()}`;
}

function finalize(state: NavigationState, currentSearch: string): ParseResult {
  const canonicalSearch = serializeNavigation(state);
  return {
    state,
    canonicalSearch,
    needsReplace: canonicalSearch !== currentSearch,
  };
}

export function parseNavigation(search: string): ParseResult {
  const params = new URLSearchParams(search);
  const context: NavigationContext = {
    experimentId: cleanId(params.get('exp')),
    investigationId: cleanId(params.get('inv')),
  };
  const step = parseWorkflowStep(params.get('step'));
  const tab = parseAnyTab(params.get('tab'));

  // A valid step is the most specific workflow intent and always wins over a
  // conflicting or missing tab.
  if (step !== null) {
    return finalize(
      {
        kind: 'workflow',
        step,
        tab: STEP_TO_TAB[step],
        ...context,
      },
      search
    );
  }

  // Legacy tab-only links keep working. Workflow tabs resolve to their
  // canonical first step; workspace tabs have no workflow position.
  if (tab !== null && isWorkflowTab(tab)) {
    return finalize(
      {
        kind: 'workflow',
        step: WORKFLOW_TAB_FIRST_STEP[tab],
        tab,
        ...context,
      },
      search
    );
  }

  if (tab !== null && isWorkspaceTab(tab)) {
    return finalize(
      {
        kind: 'workspace',
        step: null,
        tab,
        ...context,
      },
      search
    );
  }

  return finalize(
    {
      kind: 'workflow',
      step: 1,
      tab: 'dashboard',
      ...context,
    },
    search
  );
}

export function resolveStep(step: WorkflowStep, context: NavigationContext): NavigationState {
  return {
    kind: 'workflow',
    step,
    tab: STEP_TO_TAB[step],
    ...context,
  };
}

export function resolveTab(tab: ActiveTab, context: NavigationContext): NavigationState {
  if (isWorkflowTab(tab)) {
    return {
      kind: 'workflow',
      step: WORKFLOW_TAB_FIRST_STEP[tab],
      tab,
      ...context,
    };
  }
  return {
    kind: 'workspace',
    step: null,
    tab,
    ...context,
  };
}
