import React from 'react';
import { Compass } from 'lucide-react';
import type { ActiveTab } from '../Navigation';
import type { WorkflowStep } from '../navigationState';
import { isWorkflowStep } from '../navigationState';
import { DEMONSTRATION_STAGES } from '../demonstrationStages';
import { getScreenExplanation, screenTerms } from '../../education/screenExplanations';
import { useViewMode } from '../../education/useViewMode';
import { PlainLanguageExplanation } from './PlainLanguageExplanation';
import { WhyThisMatters } from './WhyThisMatters';
import { ResearchDetails } from './ResearchDetails';
import { ResultInterpretation } from './ResultInterpretation';
import { NextStepGuidance } from './NextStepGuidance';
import { TermHelp } from './TermHelp';
import { ViewModeToggle } from './ViewModeToggle';

interface ScreenGuideProps {
  tab: ActiveTab;
  /** Current canonical workflow step, when the tab is a workflow section. */
  step?: number | null;
  onNavigateStep?: (step: WorkflowStep) => void;
  onNavigateTab?: (tab: ActiveTab) => void;
  /** Optional live classification, when the caller knows the evaluated result. */
  classification?: string | null;
}

/** Screens whose content is a result rather than an input or an archive. */
const RESULT_SCREENS: readonly ActiveTab[] = ['dashboard', 'stability', 'interpretation', 'reports'];

/**
 * Page-level orientation panel: what this screen is, why it exists, what to do,
 * what the numbers mean, what it does not establish, and what comes next.
 *
 * It is rendered once per screen from the canonical `screenExplanations` record,
 * so no view has to hardcode an explanation and no two screens can disagree.
 */
export const ScreenGuide: React.FC<ScreenGuideProps> = ({
  tab,
  step,
  onNavigateStep,
  onNavigateTab,
  classification,
}) => {
  const { isResearch } = useViewMode();
  const screen = getScreenExplanation(tab);
  const terms = screenTerms(tab);
  const stage = step
    ? DEMONSTRATION_STAGES.find((candidate) => candidate.step === Number(step))
    : undefined;
  const nextHref = screen.next;

  const handleNext = () => {
    if (nextHref.step != null && isWorkflowStep(nextHref.step) && onNavigateStep) {
      onNavigateStep(nextHref.step);
      return;
    }
    if (nextHref.tab && onNavigateTab) {
      onNavigateTab(nextHref.tab);
    }
  };

  const canNavigate = Boolean(
    (nextHref.step != null && onNavigateStep) || (nextHref.tab && onNavigateTab),
  );

  return (
    <section
      data-testid="screen-guide"
      data-screen={tab}
      data-view-mode={isResearch ? 'research' : 'simple'}
      aria-label="About this screen"
      className="mx-auto w-full max-w-7xl px-4 pt-4 sm:px-6 lg:px-8"
    >
      <div className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-900/40 p-3.5">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <Compass className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
          {stage ? (
            <span
              data-testid="screen-guide-step"
              className="rounded border border-cyan-800/60 bg-cyan-950/40 px-1.5 py-0.5 text-[9px] font-mono font-bold uppercase tracking-wide text-cyan-300"
            >
              Step {stage.step} of 13 · {stage.category}
            </span>
          ) : (
            <span
              data-testid="screen-guide-step"
              className="rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-[9px] font-mono font-bold uppercase tracking-wide text-slate-400"
            >
              Workspace tool
            </span>
          )}
          <h2 className="text-sm font-semibold text-slate-100">
            {isResearch ? screen.researchTitle : screen.title}
          </h2>
          {/* The one place where the explanation level is chosen. It sits with
              the explanation it governs, so it stays reachable at every width
              and never competes with the header for horizontal space. */}
          <div className="ml-auto">
            <ViewModeToggle variant="full" />
          </div>
        </div>

        <PlainLanguageExplanation>{screen.what}</PlainLanguageExplanation>
        <WhyThisMatters>{screen.why}</WhyThisMatters>
        <PlainLanguageExplanation label="Look at:" variant="muted">
          {screen.doThis}
        </PlainLanguageExplanation>

        <div className="flex flex-wrap gap-1.5">
          {terms.map((term) => (
            <span
              key={term.id}
              className="rounded-full border border-slate-700/70 bg-slate-950/60 px-2 py-0.5 text-[10px] text-slate-300"
            >
              <TermHelp term={term.id} />
            </span>
          ))}
        </div>

        {RESULT_SCREENS.includes(tab) ? (
          <ResultInterpretation
            testId="screen-guide-result"
            heading="What this result means"
            classification={classification ?? null}
            indicates={screen.takeaway}
            doesNotEstablish={screen.notEstablished}
          />
        ) : (
          <ResultInterpretation
            testId="screen-guide-result"
            heading="What this screen tells you"
            indicates={screen.takeaway}
            doesNotEstablish={screen.notEstablished}
          />
        )}

        <ResearchDetails title="What the numbers mean, method and assumptions">
          <div className="space-y-1.5">
            {screen.values.map((value) => (
              <p key={value.label}>
                <span className="font-mono text-[10px] uppercase tracking-wide text-slate-400">
                  {value.label}:
                </span>{' '}
                {value.meaning}
              </p>
            ))}
          </div>
          <div className="space-y-1 border-t border-slate-800 pt-2">
            <p className="text-[10px] font-mono uppercase tracking-wide text-slate-400">
              Method and evidence
            </p>
            <ul className="list-disc space-y-0.5 pl-4">
              {screen.research.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <p className="text-[10px] font-mono text-slate-500">{screen.source}</p>
          </div>
        </ResearchDetails>

        <NextStepGuidance label={screen.next.label} onNavigate={canNavigate ? handleNext : undefined} />
      </div>
    </section>
  );
};
