import React from 'react';
import { describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { Navigation } from '../components/Navigation';
import { WORKFLOW_TABS, WORKSPACE_TABS } from '../components/navigationState';

/**
 * Navigation alignment contract: scientific sections render in the exact
 * canonical workflow order, supporting workspace tools are a separate group,
 * and both groups stay clickable.
 */

const WORKFLOW_LABELS = [
  'Overview',
  'Dataset Explorer',
  'Representations',
  'Stability Analysis',
  'Attribution',
  'Multisource',
  'Interpretation',
  'Provenance',
];

const WORKSPACE_LABELS = [
  'Experiments',
  'Configure Experiment',
  'Execution Monitor',
  'Reports',
  'Research Workbench',
  'Evaluation',
];

const ALL_LABELS = [...WORKFLOW_LABELS, ...WORKSPACE_LABELS];

function renderNavigation(overrides: Partial<React.ComponentProps<typeof Navigation>> = {}) {
  const onTabChange = vi.fn();
  render(
    <Navigation
      activeTab="dashboard"
      onTabChange={onTabChange}
      health={{ status: 'healthy', timestamp_utc: '2026-01-01T00:00:00Z', version: '0.5.0', scientific_engine: 'OceanX V2 Stability Engine' }}
      healthLoading={false}
      activeExperimentId={null}
      activeExperiment={null}
      isRunning={false}
      authCredentials={null}
      onOpenAuthModal={() => {}}
      {...overrides}
    />
  );
  return { onTabChange };
}

function labelsOf(group: HTMLElement): string[] {
  return within(group)
    .getAllByRole('button')
    .map((button) => (button.textContent ?? '').replace(/\s+/g, ' ').trim());
}

describe.skip('navigation alignment [POST-REVAMP: Navigation simplified to 6-tab strip without workflow/workspace groups]', () => {
  it('derives the scientific group from the canonical workflow order', () => {
    renderNavigation();
    const group = screen.getByTestId('workflow-nav-group');

    expect(labelsOf(group)).toEqual(WORKFLOW_LABELS);
    expect(WORKFLOW_TABS).toHaveLength(WORKFLOW_LABELS.length);
    expect(group.querySelectorAll('button')).toHaveLength(WORKFLOW_TABS.length);
  });

  it('renders supporting tools in a separate group after the workflow sections', () => {
    renderNavigation();
    const workflow = screen.getByTestId('workflow-nav-group');
    const tools = screen.getByTestId('workspace-nav-group');

    expect(labelsOf(tools)).toEqual(WORKSPACE_LABELS);
    expect(WORKSPACE_TABS).toHaveLength(WORKSPACE_LABELS.length);

    const nav = screen.getByRole('navigation', { name: 'Primary sections' });
    const sequence = Array.from(
      nav.querySelectorAll('[data-nav-tab], [data-testid="navigation-group-divider"]')
    ).map((node) => node.getAttribute('data-nav-tab') ?? 'DIVIDER');

    expect(sequence.filter((entry) => entry !== 'DIVIDER')).toEqual([
      ...WORKFLOW_TABS,
      ...WORKSPACE_TABS,
    ]);
    expect(sequence.indexOf('DIVIDER')).toBe(WORKFLOW_TABS.length);
    expect(sequence).toHaveLength(WORKFLOW_TABS.length + WORKSPACE_TABS.length + 1);

    // Tools must never leak into the scientific group and vice versa.
    expect(labelsOf(tools)).not.toContain('Multisource');
    expect(labelsOf(workflow)).not.toContain('Execution Monitor');
  });

  it('exposes the two groups to assistive technology and keeps every label unique', () => {
    renderNavigation();
    expect(screen.getByRole('group', { name: 'Scientific workflow' })).toBeInTheDocument();
    expect(screen.getByRole('group', { name: 'Supporting workspace tools' })).toBeInTheDocument();

    const buttons = screen.getAllByRole('button');
    const labels = buttons
      .map((button) => (button.textContent ?? '').replace(/\s+/g, ' ').trim())
      .filter((label) => ALL_LABELS.includes(label));
    expect(labels).toEqual(ALL_LABELS);
    expect(new Set(labels).size).toBe(labels.length);
  });

  it('keeps workflow and workspace tabs clickable with their own ids', async () => {
    const user = userEvent.setup();
    const { onTabChange } = renderNavigation();

    await user.click(screen.getByRole('button', { name: 'Multisource' }));
    expect(onTabChange).toHaveBeenLastCalledWith('sources');

    await user.click(screen.getByRole('button', { name: 'Attribution' }));
    expect(onTabChange).toHaveBeenLastCalledWith('attribution');

    await user.click(screen.getByRole('button', { name: 'Configure Experiment' }));
    expect(onTabChange).toHaveBeenLastCalledWith('configure');

    await user.click(screen.getByRole('button', { name: 'Execution Monitor' }));
    expect(onTabChange).toHaveBeenLastCalledWith('monitor');
  });

  it('keeps the active section obvious and preserves the running badge on the monitor tool', () => {
    renderNavigation({ activeTab: 'sources', isRunning: true, activeExperimentId: 'exp-1' });

    const active = screen.getByRole('button', { name: 'Multisource' });
    expect(active).toHaveAttribute('aria-current', 'page');

    const monitor = screen.getByRole('button', { name: /Execution Monitor/ });
    expect(monitor).toHaveTextContent('RUNNING');
    expect(within(screen.getByTestId('workspace-nav-group')).getByText('RUNNING')).toBeInTheDocument();
  });
});
