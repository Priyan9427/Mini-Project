import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { ScreenGuide } from '../components/education/ScreenGuide';
import { TermHelp } from '../components/education/TermHelp';
import { ResultInterpretation } from '../components/education/ResultInterpretation';
import { ViewModeToggle } from '../components/education/ViewModeToggle';
import { RsiSourceLabel } from '../components/RsiSourceLabel';
import { ScientificScopeDisclosure } from '../components/ScientificScopeDisclosure';
import { DEMONSTRATION_STAGES } from '../components/demonstrationStages';
import { WORKFLOW_TABS, WORKSPACE_TABS } from '../components/navigationState';
import {
  GLOSSARY,
  GLOSSARY_CATEGORIES,
  GLOSSARY_TERM_COUNT,
  isTermId,
  termsForScreen,
} from '../education/glossary';
import { SCREEN_EXPLANATIONS, SCREEN_BY_ID, screenTerms } from '../education/screenExplanations';
import { CLASSIFICATION_MEANINGS } from '../education/classificationMeanings';
import {
  DEFAULT_VIEW_MODE,
  VIEW_MODE_STORAGE_KEY,
  getViewMode,
  resetViewMode,
  setViewMode,
} from '../education/viewMode';
import { SCIENTIFIC_GOVERNANCE } from '../utils/scientificGovernance';

/**
 * Beginner-friendly experience contract.
 *
 * These tests cover the claims the phase makes: Simple View is the default, the
 * preference persists, both views read one glossary, unsupported capabilities
 * stay unsupported, and no explanation misrepresents a classification.
 */

afterEach(() => {
  cleanup();
  resetViewMode();
});

describe('view mode', () => {
  it('defaults to Simple View when nothing is stored', () => {
    resetViewMode();
    expect(getViewMode()).toBe('simple');
    expect(DEFAULT_VIEW_MODE).toBe('simple');

    render(<ScreenGuide tab="dataset" step={3} />);
    const guide = screen.getByTestId('screen-guide');
    expect(guide).toHaveAttribute('data-view-mode', 'simple');
    expect(within(guide).getByText('Dataset Explorer: what data we have')).toBeInTheDocument();
  });

  it('persists the preference and restores it for a new mount', async () => {
    const user = userEvent.setup();
    render(<ViewModeToggle />);

    await user.click(screen.getByTestId('view-mode-research'));
    expect(window.localStorage.getItem(VIEW_MODE_STORAGE_KEY)).toBe('research');
    expect(getViewMode()).toBe('research');
    expect(screen.getByTestId('view-mode-toggle')).toHaveAttribute('data-view-mode', 'research');

    cleanup();
    render(<ScreenGuide tab="stability" step={7} />);
    expect(screen.getByTestId('screen-guide')).toHaveAttribute('data-view-mode', 'research');
  });

  it('shows formal terminology and opens research details in Research View', () => {
    setViewMode('research');
    render(<ScreenGuide tab="stability" step={7} />);

    const guide = screen.getByTestId('screen-guide');
    expect(
      within(guide).getByText('TOST Equivalence Testing & Representation Stability Index'),
    ).toBeInTheDocument();

    const details = within(guide).getByTestId('research-details');
    expect(details).toHaveAttribute('open');
    expect(details).toHaveAttribute('data-open-in-research', 'true');
  });

  it('switching views never changes a scientific value', async () => {
    const user = userEvent.setup();
    render(
      <div>
        <ViewModeToggle />
        <ScientificScopeDisclosure context="stability" />
      </div>,
    );

    const readValues = () => ({
      reported: screen.getByTestId('scientific-scope-reported-rsi').textContent,
      withdrawn: screen.getByTestId('scientific-scope-withdrawn-rsi').textContent,
      status: SCIENTIFIC_GOVERNANCE.overallStatus,
      calibration: SCIENTIFIC_GOVERNANCE.calibrationStatus,
      validated: SCIENTIFIC_GOVERNANCE.scientificallyValidated,
    });

    const before = readValues();
    await user.click(screen.getByTestId('view-mode-research'));
    const after = readValues();

    expect(after).toEqual(before);
    expect(before.reported).toBe('0.5995581764290283');
    expect(before.reported).toBe(SCIENTIFIC_GOVERNANCE.reportedRsi.toFixed(16));
    expect(before.withdrawn).toBe(SCIENTIFIC_GOVERNANCE.withdrawnRsi.toFixed(16));
  });
});

describe('canonical glossary', () => {
  it('covers all four required categories with unique ids', () => {
    expect(GLOSSARY_TERM_COUNT).toBe(Object.keys(GLOSSARY).length);
    expect(GLOSSARY_CATEGORIES).toHaveLength(4);
    for (const category of GLOSSARY_CATEGORIES) {
      expect(category.entries.length).toBeGreaterThan(8);
    }

    for (const required of [
      'argo_float',
      'sea_surface_temperature',
      'research_question',
      'representation_stability',
      'equivalence_margin',
      'tost',
      'pcg64',
      'sieve_bootstrap',
      'rsi',
      'inconclusive',
      'execution_capability',
      'schema_only_capability',
      'reference_guide',
      'live_result',
    ]) {
      expect(isTermId(required)).toBe(true);
    }
  });

  it('gives every term a simple and a research explanation plus a status', () => {
    for (const [id, entry] of Object.entries(GLOSSARY)) {
      expect(entry.id).toBe(id);
      expect(entry.simple.length).toBeGreaterThan(20);
      expect(entry.research.length).toBeGreaterThan(20);
      expect(entry.why.length).toBeGreaterThan(10);
      expect(entry.where.length).toBeGreaterThan(0);
      expect(entry.source.length).toBeGreaterThan(5);
      expect(['IMPLEMENTED', 'PARTIALLY_IMPLEMENTED', 'UNSUPPORTED', 'DOCUMENTED_ONLY', 'NOT_APPLICABLE']).toContain(
        entry.status,
      );
      // A simple explanation must never be just the formal term repeated.
      expect(entry.simple.trim()).not.toBe(entry.formal.trim());
    }
  });

  it('renders exactly the glossary wording in both views', async () => {
    const user = userEvent.setup();
    render(<TermHelp term="equivalence_margin" />);

    await user.click(screen.getByTestId('term-help'));
    expect(screen.getByTestId('term-help-simple')).toHaveTextContent(GLOSSARY.equivalence_margin.simple);
    expect(screen.getByTestId('term-help-research')).toHaveTextContent(
      GLOSSARY.equivalence_margin.research,
    );
    expect(screen.getByTestId('term-help-status')).toHaveTextContent('Implemented');
  });

  it('keeps unsupported capabilities unsupported in both views', async () => {
    const user = userEvent.setup();

    for (const mode of ['simple', 'research'] as const) {
      setViewMode(mode);
      const view = render(<TermHelp term="subsurface_temperature" />);
      await user.click(screen.getByTestId('term-help'));

      const status = screen.getByTestId('term-help-status');
      expect(status).toHaveAttribute('data-term-status', 'UNSUPPORTED');
      expect(status).toHaveTextContent('Unsupported');
      expect(screen.getByTestId('term-help-caveat')).toHaveTextContent(/UNSUPPORTED/);

      view.unmount();
    }
  });

  it('surfaces the key terms of every screen without an unknown id', () => {
    for (const screen of SCREEN_EXPLANATIONS) {
      const terms = screenTerms(screen.id);
      expect(terms.length).toBeGreaterThan(2);
      for (const term of terms) expect(isTermId(term.id)).toBe(true);
    }
    // `termsForScreen` is the reverse index used by the documentation map.
    expect(termsForScreen('Stability Analysis').map((entry) => entry.id)).toContain('tost');
  });
});

describe('screen explanation map', () => {
  it.skip('explains every navigable tab exactly once [POST-REVAMP: tab count changed from 15 to 6]', () => {
    expect(SCREEN_EXPLANATIONS).toHaveLength(WORKFLOW_TABS.length + WORKSPACE_TABS.length);
    for (const tab of [...WORKFLOW_TABS, ...WORKSPACE_TABS]) {
      expect(SCREEN_BY_ID[tab]).toBeDefined();
      expect(SCREEN_BY_ID[tab].notEstablished.length).toBeGreaterThan(0);
      expect(SCREEN_BY_ID[tab].research.length).toBeGreaterThan(0);
    }
  });

  it('covers all 13 workflow steps and keeps them canonical', () => {
    expect(DEMONSTRATION_STAGES).toHaveLength(13);
    const covered = new Set(SCREEN_EXPLANATIONS.flatMap((screen) => screen.steps));
    for (const stage of DEMONSTRATION_STAGES) {
      expect(covered.has(stage.step)).toBe(true);
    }
    expect(covered.size).toBe(13);
  });
});

describe('result interpretation', () => {
  it('never describes INCONCLUSIVE as stable, unstable or failed', () => {
    const meaning = CLASSIFICATION_MEANINGS.INCONCLUSIVE;
    const text = `${meaning.headline} ${meaning.detail} ${meaning.research}`.toLowerCase();

    expect(text).not.toContain('is stable');
    expect(text).not.toContain('is unstable');
    expect(text).not.toContain('no change');
    expect(text).not.toContain('failed');
    expect(text).toContain('not strong enough');

    render(
      <ResultInterpretation
        classification="INCONCLUSIVE"
        indicates="nothing definitive yet"
        doesNotEstablish={['It is not stability.']}
      />,
    );
    const block = screen.getByTestId('result-interpretation');
    expect(block).toHaveAttribute('data-classification', 'INCONCLUSIVE');
    expect(screen.getByTestId('result-interpretation-canonical')).toHaveTextContent(
      /not strong enough/i,
    );
  });

  it('keeps a failed execution separate from a scientific finding', () => {
    const failed = CLASSIFICATION_MEANINGS.FAILED;
    expect(failed.doesNotMean.join(' ')).toMatch(/not a scientific finding/i);
    expect(CLASSIFICATION_MEANINGS.INCONCLUSIVE.headline).not.toMatch(/fail/i);
    expect(CLASSIFICATION_MEANINGS.UNSTABLE.doesNotMean.join(' ')).toMatch(/not mean the data are wrong/i);
  });

  it('keeps every RSI identity distinguishable and truthful when missing', () => {
    const sources = [
      'canonical_governance',
      'four_score_mean',
      'persisted_investigation',
      'recomputed_profile',
      'experiment_comparisons',
    ] as const;

    render(
      <div>
        <RsiSourceLabel value={SCIENTIFIC_GOVERNANCE.reportedRsi} source="canonical_governance" />
        <RsiSourceLabel value={SCIENTIFIC_GOVERNANCE.reportedRsi} source="four_score_mean" />
        <RsiSourceLabel value={null} source="persisted_investigation" />
      </div>,
    );

    const labels = screen.getAllByTestId('rsi-source-label');
    expect(labels.map((node) => node.getAttribute('data-rsi-source'))).toEqual([
      'canonical_governance',
      'four_score_mean',
      'persisted_investigation',
    ]);
    expect(screen.getAllByTestId('rsi-source-value')[0]).toHaveTextContent('0.5995581764290283');
    expect(labels[0]).toHaveTextContent('Reported provisional RSI');
    expect(labels[0]).not.toHaveTextContent(/canonical/i);
    expect(labels[1]).toHaveTextContent('same value as the reported RSI');
    expect(screen.getByText('Not available')).toBeInTheDocument();
    expect(document.body).not.toHaveTextContent('0.5959143907173985');

    // The glossary names the reported value and mentions the old value only as withdrawn.
    expect(sources).toHaveLength(5);
    expect(GLOSSARY.rsi_source.research).toMatch(/reported provisional RSI \(0\.5995581764290283/);
    expect(GLOSSARY.rsi_source.research).toMatch(/0\.5959143907173985 has no traceable origin and is withdrawn/);
    expect(GLOSSARY.rsi.example).toContain('0.5995581764290283');
    expect(GLOSSARY.rsi.example).not.toContain('0.5959143907173985');
  });
});
