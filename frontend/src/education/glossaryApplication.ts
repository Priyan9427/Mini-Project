import type { GlossaryEntry } from './glossaryTypes';

/**
 * Category D - application terminology.
 *
 * Source basis: the implemented API and UI surfaces in this repository
 * (`frontend/src/api/client.ts`, the views, `RepresentationCapabilityGuide`,
 * `ScientificScopeDisclosure`) and the Phase 3 disclosure work. These entries
 * describe what the software does, not what the proposal intended.
 */
export const APPLICATION_TERMS: GlossaryEntry[] = [
  {
    id: 'execution_capability',
    formal: 'Execution capability',
    simpleLabel: 'What the system can actually test',
    simple:
      'Whether a kind of change can really be run today, can only be partly run, cannot be run at all, or exists only as a data structure.',
    research:
      'The engine capability matrix entry per canonical dimension: IMPLEMENTED_AND_EXECUTABLE, PARTIALLY_IMPLEMENTED, UNSUPPORTED or SCHEMA_ONLY, read from canonical API metadata rather than inferred from visible controls.',
    why: 'A control that exists is not a capability that works; the project states the difference explicitly.',
    example:
      'Spatial resolution, temporal resolution, sampling density, temporal window/season and spatial subdomain are fully executable; depth regime is PARTIALLY_IMPLEMENTED because only descriptive slices run and its statistical inference is blocked; source composition is PARTIALLY_IMPLEMENTED because independence checks, feasibility assessments, and API routes operate but no end-to-end comparison runs; no canonical dimension is currently UNSUPPORTED or SCHEMA_ONLY.',
    where: ['Configure Experiment', 'Overview', 'Representations', 'Multisource'],
    status: 'IMPLEMENTED',
    source: 'frontend/src/utils/scientificGovernance.ts; ScientificScopeDisclosure',
    caveat: 'When capability metadata is unavailable the UI shows the documented profile and says so; it never infers capability from a control.',
  },
  {
    id: 'configured_representation',
    formal: 'Configured representation',
    simpleLabel: 'A version that is set up but not necessarily run',
    simple: 'An analysis variant that exists in the configuration, whether or not it has been executed.',
    research:
      'A representation present in an experiment configuration (including the eight configured defaults). Configured counts are not execution counts.',
    why: 'Mixing "configured" with "executed" would inflate apparent evidence.',
    where: ['Configure Experiment', 'Representations'],
    status: 'IMPLEMENTED',
    source: 'ConfigureExperimentView; ScientificScopeDisclosure CONTEXT_NOTES.representations',
  },
  {
    id: 'selected_representation',
    formal: 'Selected representation',
    simpleLabel: 'The version you are currently looking at',
    simple: 'Whichever analysis variant the screen is focused on right now.',
    research:
      'The representation whose detail the UI is displaying. Selection is a view state; it is independent of execution state and of the stability verdict.',
    why: 'Users need to inspect one variant at a time without that implying it ran or passed.',
    where: ['Representations', 'Execution Monitor', 'Provenance'],
    status: 'IMPLEMENTED',
    source: 'RepresentationsView; ProvenanceView',
  },
  {
    id: 'executed_representation',
    formal: 'Executed representation',
    simpleLabel: 'A version that actually ran',
    simple: 'An analysis variant that the engine really computed for this experiment, with stored results.',
    research:
      'A representation with a persisted execution record and derived estimates. Only executed records can contribute to a comparison, and only completed ones can contribute evidence.',
    why: 'Evidence must come from something that was computed, not from something that was merely configured.',
    where: ['Experiments', 'Representations', 'Execution Monitor', 'Stability Analysis'],
    status: 'IMPLEMENTED',
    source: 'oceanx experiment lifecycle; ExperimentsHistoryView',
  },
  {
    id: 'completed_comparison',
    formal: 'Completed comparison',
    simpleLabel: 'A comparison that finished properly',
    simple: 'A finished baseline-versus-alternative comparison whose numbers can be used as evidence.',
    research:
      'A persisted comparison record with a terminal successful status and a classification. Failed or ineligible executions are excluded from alternative counts and from stability evidence.',
    why: 'Counting a crashed run as evidence would bias the stability picture.',
    where: ['Stability Analysis', 'Experiments', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'oceanx comparison records; belt-and-braces exclusion in stability aggregation',
  },
  {
    id: 'failed_execution',
    formal: 'Failed execution',
    simpleLabel: 'A run that did not finish',
    simple:
      'The engine stopped, for example because there were too few observations. This is an operational problem, not a scientific result.',
    research:
      'A non-terminal-success lifecycle outcome with a recorded error. It is excluded from scientific evidence and must never be rendered as a stability, instability or inconclusive finding.',
    why: 'Conflating a crash with a scientific verdict would misreport the project.',
    example: 'A representation with 2 valid observations fails at the HAC minimum of 4 and is excluded.',
    where: ['Execution Monitor', 'Experiments', 'Stability Analysis'],
    status: 'IMPLEMENTED',
    source: 'ExecutionMonitorView; engine eligibility guards',
    caveat: 'Execution status is separate from scientific finding status on every screen.',
  },
  {
    id: 'unsupported_dimension',
    formal: 'Unsupported dimension',
    simpleLabel: 'Something the system honestly cannot do',
    simple:
      'A kind of analysis the current data or engine cannot perform, shown as unsupported instead of hidden.',
    research:
      'An analysis or dimension capability that cannot be executed under the ratified scientific contract. In the current canonical matrix no dimension is UNSUPPORTED or SCHEMA_ONLY: `depth_regime` is PARTIALLY_IMPLEMENTED (genuine ingestion and descriptive slicing run; statistical inference blocked), and `source_composition` is PARTIALLY_IMPLEMENTED (independence checks, feasibility assessments, and API routes operational; no end-to-end comparison runs). Cross-depth and cross-sensor statistical trend/TOST/stability inference remains UNSUPPORTED. Legacy API keys (`in_situ_argo`, `depth_representation`, `multi_sensor_satellite`) preserve UNSUPPORTED status. Unsupported runs are excluded from evidence rather than reported as null results.',
    why: 'A silent gap looks like a passed test; an explicit gap is honest.',
    where: ['Configure Experiment', 'Multisource', 'Stability Analysis', 'Overview'],
    status: 'IMPLEMENTED',
    source: 'DEPTH_CAPABILITY; MULTISOURCE_DISCLOSURE; dimension capability matrix',
    caveat: 'UNSUPPORTED statistical inference is distinct from INCONCLUSIVE and must not be counted as either stability or instability; partial descriptive implementation is never advertised as full support.',
  },
  {
    id: 'schema_only_capability',
    formal: 'Schema-only capability',
    simpleLabel: 'The structure exists, but nothing is run',
    simple:
      'The database can store this kind of analysis, but the engine does not execute it yet.',
    research:
      'A dimension with persistence/schema support but no execution path. No canonical dimension currently has this status: `source_composition` was promoted from SCHEMA_ONLY to PARTIALLY_IMPLEMENTED when the composition pipeline (independence checks, feasibility assessments, API routes) became operational. The concept is retained because a future dimension could have this status before execution is wired up.',
    why: 'It separates "we designed for this" from "we can measure this".',
    where: ['Configure Experiment', 'Multisource'],
    status: 'IMPLEMENTED',
    source: 'dimension capability matrix; MULTISOURCE_DISCLOSURE',
    caveat: 'Schema support is not empirical multisource integration, and validating a composition is not running one.',
  },
  {
    id: 'reference_guide',
    formal: 'Reference guide value',
    simpleLabel: 'Background information, not your result',
    simple:
      'Numbers taken from the documented pilot study to explain the workflow. They are not computed from the experiment you have open.',
    research:
      'A documented value from the reference 5-year Bay of Bengal pilot, labelled as reference. It is never merged with, substituted for, or used to fill a missing live value.',
    why: 'The interface must teach the workflow before any experiment exists, without pretending data were produced.',
    where: ['Overview', 'Representations', 'Stability Analysis', 'Multisource', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'ScientificScopeDisclosure CONTEXT_NOTES; dashboard reference guide label',
    caveat: 'Reference values do not describe the selected experiment and do not constitute evidence for it.',
  },
  {
    id: 'live_result',
    formal: 'Live result',
    simpleLabel: 'Your actual computed result',
    simple: 'A number produced by the experiment currently selected, read from stored results.',
    research:
      'A value returned by the API for the selected experiment from persisted execution records, carrying its own RSI source label and provenance. Absence is reported as unavailable.',
    why: 'Only live results can support a claim about the selected experiment.',
    where: ['Overview', 'Stability Analysis', 'Interpretation', 'Reports', 'Provenance'],
    status: 'IMPLEMENTED',
    source: 'api/client.ts; views conditional on activeExperimentId',
    caveat: 'A live result is still provisional: calibration is not accepted and no result is scientifically validated.',
  },
  {
    id: 'current_investigation',
    formal: 'Current investigation',
    simpleLabel: 'The study you have open',
    simple: 'The controlled investigation selected in the address bar, if any.',
    research:
      'The investigation referenced by the `inv` URL parameter, whose persisted profile and results are displayed with investigation-specific labels distinct from canonical governance values.',
    why: 'Investigation context must survive refresh and navigation without being confused with a single experiment.',
    where: ['Research Workbench', 'Overview', 'Provenance'],
    status: 'PARTIALLY_IMPLEMENTED',
    source: 'App.tsx navigation state; ResearchWorkbenchView',
    caveat: 'Creating a controlled investigation is NOT VERIFIED in this release (0 registered evidence configurations).',
  },
  {
    id: 'dataset_catalog',
    formal: 'Dataset catalogue',
    simpleLabel: 'The list of available datasets',
    simple: 'An inventory of datasets the system knows about, with their metadata and access rules.',
    research:
      'A tenant-scoped registry of dataset entries with metadata and availability. Catalogue presence is metadata, not proof that observations were ingested or analysed.',
    why: 'Users need to see what is available before choosing evidence.',
    where: ['Multisource', 'Dataset Explorer'],
    status: 'IMPLEMENTED',
    source: 'MultisourceView tenant source catalogue; MULTISOURCE_DISCLOSURE',
    caveat: 'Catalogue availability is not ingestion.',
  },
  {
    id: 'ingested_records',
    formal: 'Ingested records',
    simpleLabel: 'Data actually loaded into the system',
    simple: 'Measurements that were really read in and stored, not just listed as available.',
    research:
      'Persisted observation rows traceable to a source file and ingestion event, with counts reported from the database rather than inferred from metadata.',
    why: 'The difference between "we have the file" and "we analysed the file" is the difference between a plan and evidence.',
    where: ['Dataset Explorer', 'Multisource', 'Experiments'],
    status: 'PARTIALLY_IMPLEMENTED',
    source: 'workspace summary record counts; Dataset Explorer',
    caveat: 'An empty workspace is reported as empty, never as zero-valued science.',
  },
  {
    id: 'evidence_configuration',
    formal: 'Evidence configuration',
    simpleLabel: 'A registered description of the evidence',
    simple:
      'A stored definition of which evidence a controlled investigation is allowed to use.',
    research:
      'A persisted configuration registering dataset identity, eligibility and provenance rules for an investigation. The table exists in schema v7 but contains zero rows in the release database.',
    why: 'Controlled investigations need an auditable statement of their evidence before they can be replayed.',
    where: ['Research Workbench'],
    status: 'DOCUMENTED_ONLY',
    source: 'schema v7 investigation tables; Phase 5B migration report',
    caveat: 'Zero registered configurations. No synthetic configuration is displayed to hide this.',
  },
  {
    id: 'report',
    formal: 'Scientific report',
    simpleLabel: 'The written summary of one analysis',
    simple:
      'A structured document assembled from the selected experiment, with sections for method, results, disclosures and provenance.',
    research:
      'A rendered report assembled from persisted results, preserving reference/live distinctions and RSI source labels. It is a presentation of evidence, not a new analysis.',
    why: 'A report is what a mentor or reviewer reads; it must not upgrade provisional findings.',
    where: ['Reports'],
    status: 'IMPLEMENTED',
    source: 'ReportsView',
    caveat: 'A report does not convert provisional results into validated science.',
  },
  {
    id: 'export',
    formal: 'Export',
    simpleLabel: 'Downloading the result as a file',
    simple: 'Saving the report or data to a file you can keep, print or share.',
    research:
      'Server-generated artifact download (Markdown/JSON and related formats) produced from the same persisted records as the on-screen view, subject to tenant authentication.',
    why: 'Review and archiving require a durable artifact rather than a screenshot.',
    where: ['Reports', 'Provenance'],
    status: 'IMPLEMENTED',
    source: 'ReportsView export actions; authenticated blob download',
  },
  {
    id: 'workspace_tool',
    formal: 'Supporting workspace tool',
    simpleLabel: 'A tool rather than a step in the study',
    simple:
      'A helper screen - experiments list, configuration, monitor, reports, workbench - that supports the study without being part of its 13 steps.',
    research:
      'An operational surface in the WORKSPACE navigation group. Tools keep their own routes, claim no workflow progress, and offer an explicit "resume workflow" control back into the 13-step sequence.',
    why: 'Operational work is necessary but must not be mistaken for scientific progress.',
    where: ['Experiments', 'Configure Experiment', 'Execution Monitor', 'Reports', 'Research Workbench', 'Evaluation'],
    status: 'IMPLEMENTED',
    source: 'frontend/src/components/navigationState.ts WORKSPACE_TABS; App.tsx workspace context bar',
  },
  {
    id: 'workflow_step',
    formal: 'Workflow step',
    simpleLabel: 'A stage of the study',
    simple:
      'One of the 13 ordered stages that take the project from question to verified evidence.',
    research:
      'A canonical stage in DEMONSTRATION_STAGES, authoritative for navigation: the active section is derived from the step, and selecting a section opens its first step.',
    why: 'A stable, ordered journey is what makes the project teachable and auditable.',
    where: ['Overview', 'all workflow screens'],
    status: 'IMPLEMENTED',
    source: 'frontend/src/components/demonstrationStages.ts; navigationState.ts',
  },
];
