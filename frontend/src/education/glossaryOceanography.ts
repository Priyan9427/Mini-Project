import type { GlossaryEntry } from './glossaryTypes';

/**
 * Category A - oceanography fundamentals.
 *
 * Source basis: `docs/SCIENTIFIC_METHODOLOGY.md` §1-3 (OISST v2.1 AVHRR-only,
 * Bay of Bengal domain, 0.25° grid, 1,517 admitted ocean cells) and the
 * multisource disclosures in `frontend/src/utils/scientificGovernance.ts`.
 * The five proposal documents named in the phase brief were not present on the
 * machine, so nothing here is attributed to them.
 */
export const OCEANOGRAPHY_TERMS: GlossaryEntry[] = [
  {
    id: 'ocean_observation',
    formal: 'Ocean observation',
    simpleLabel: 'A measurement of the ocean',
    simple:
      'A recorded measurement of the ocean at a particular place and time - for example a temperature reading.',
    research:
      'A georeferenced, time-stamped measurement of a physical ocean variable, here bulk sea surface temperature in °C. Observations carry provenance (instrument, platform, processing) and missing-data structure.',
    why: 'Every number OceanX reports is derived from observations, so the evidence trail starts here.',
    example:
      'One daily 0.25° OISST grid cell over the Bay of Bengal on 2021-01-01 holds one observation of bulk SST.',
    where: ['Dataset Explorer', 'Multisource', 'Representations'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §1.1; oceanx ingestion and cache validation',
  },
  {
    id: 'sea_surface_temperature',
    formal: 'Sea surface temperature (SST)',
    simpleLabel: 'Temperature of the top of the sea',
    simple:
      'How warm the very top layer of the ocean is. In OceanX this is the one physical quantity every analysis is built on.',
    research:
      'Bulk sea-surface temperature at approximately 0.2 m depth, from NOAA High-Resolution Daily OISST v2.1 AVHRR-only, in °C. It is a skin/bulk blend produced by satellite interpolation, not a single in-situ thermometer reading.',
    why: 'The research question is whether a warming trend in SST survives changes to how the data are grouped.',
    example: 'A trend of +0.08074 °C/year means the fitted surface temperature rises about 0.08 °C each year.',
    where: ['Overview', 'Dataset Explorer', 'Representations', 'Stability Analysis', 'Interpretation'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §1.1',
    caveat: 'OISST is a surface product. It cannot establish anything about temperature below the surface.',
  },
  {
    id: 'subsurface_temperature',
    formal: 'Subsurface temperature',
    simpleLabel: 'Temperature below the surface',
    simple:
      'Water temperature measured at some depth under the surface, for example 100 m or 500 m down.',
    research:
      'Temperature at a specified depth or depth range below the ocean surface, as measured by profiling floats or moorings rather than satellites.',
    why:
      'Subsurface behaviour is a natural extension of the research question, so OceanX must be explicit that its satellite pipeline does not test it.',
    where: ['Dataset Explorer', 'Multisource', 'Stability Analysis'],
    status: 'UNSUPPORTED',
    source: 'frontend/src/utils/scientificGovernance.ts DEPTH_CAPABILITY; docs/SCIENTIFIC_METHODOLOGY.md §9',
    caveat:
      'Depth regime is PARTIALLY_IMPLEMENTED: genuine ARGO/RAMA descriptive depth slices, QC and vertical binning execute, but cross-depth representation-stability inference is UNSUPPORTED and OISST subsurface values are never fabricated.',
  },
  {
    id: 'argo_float',
    formal: 'ARGO profiling float',
    simpleLabel: 'A drifting robot that measures the deep ocean',
    simple:
      'An autonomous float that sinks, drifts and rises through the water, recording temperature and salinity at many depths as it climbs.',
    research:
      'An autonomous Lagrangian profiling platform providing temperature/salinity profiles over roughly 0-2,000 m, with quality-control flags per level. Profiles are irregular in space and time, unlike a satellite grid.',
    why: 'ARGO is the in-situ source in the cross-source comparison the application shows: one descriptive ARGO-OISST comparison for January 2024.',
    example:
      'The reference pilot records 57 ARGO profiles and 8,152 accepted quality-controlled levels across the Bay of Bengal domain.',
    where: ['Multisource', 'Interpretation', 'Reports'],
    status: 'PARTIALLY_IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §9; frontend/src/components/demonstrationStages.ts step 10',
    caveat:
      'ARGO 0-5 m temperature is not identical to OISST foundation SST; agreement between them is descriptive, not a validation of either product.',
  },
  {
    id: 'satellite_observation',
    formal: 'Satellite observation',
    simpleLabel: 'A measurement taken from space',
    simple:
      'A reading of the ocean surface inferred from a satellite sensor looking down at the sea.',
    research:
      'Radiometric retrieval of surface temperature from a polar-orbiting sensor (here AVHRR), gap-filled by optimal interpolation onto a regular grid. Cloud cover and retrieval error are handled by interpolation, which is itself an assumption.',
    why: 'Satellites are the only source with daily basin-scale coverage, which is why the baseline representation uses them.',
    where: ['Overview', 'Dataset Explorer', 'Representations'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §1.1',
    caveat: 'Satellite gaps are interpolated, not observed. OceanX never fills missing values with zero or with invented data.',
  },
  {
    id: 'marine_sensor',
    formal: 'Marine sensor / in-situ platform',
    simpleLabel: 'A measuring device in the water',
    simple:
      'A physical instrument in the sea - on a float, a mooring or a ship - that records measurements directly.',
    research:
      'A deployed instrument providing point measurements (mooring, float, vessel system) with its own accuracy, drift and sampling schedule, distinct from a gridded satellite product.',
    why: 'OceanX distinguishes in-situ platforms from the satellite grid because the two cannot be treated as interchangeable evidence.',
    example: 'RAMA mooring 8s65e contributes 1,141 observations across 16 depths in the reference pilot.',
    where: ['Multisource', 'Reports'],
    status: 'PARTIALLY_IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §9; frontend/src/components/demonstrationStages.ts step 10',
    caveat: 'Mooring data are descriptive only. No depth-stratified in-situ validation or cross-sensor TOST has been completed.',
  },
  {
    id: 'historical_dataset',
    formal: 'Historical dataset',
    simpleLabel: 'A long record of past measurements',
    simple: 'An archive of measurements collected over years and kept so that trends can be studied later.',
    research:
      'A versioned, checksummed archive of past observations or derived products. OceanX verifies file-level SHA-256 checksums against a cache manifest before analysis.',
    why: 'Trend estimation needs a multi-year record, and reproducibility needs that record to be provably the same one.',
    where: ['Dataset Explorer', 'Provenance'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §1.1; Dataset Explorer cache manifest inspection',
  },
  {
    id: 'spatial_coverage',
    formal: 'Spatial coverage',
    simpleLabel: 'How much of the map is actually measured',
    simple:
      'The share of the study area that has real measurements at a given time, rather than missing or land cells.',
    research:
      'The fraction of the effective ocean area with valid data, A_valid(t)/A_eff. Missing cells are excluded from the area-weighted regional average instead of being treated as zero.',
    why: 'Monsoon cloud cover removes large areas for days at a time; ignoring that would bias the regional mean.',
    example: 'The Bay of Bengal domain admits 1,517 ocean cells out of 1,600 grid cells; 83 are land-masked.',
    where: ['Overview', 'Dataset Explorer', 'Interpretation', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §1.2, §3',
  },
  {
    id: 'temporal_coverage',
    formal: 'Temporal coverage',
    simpleLabel: 'How much of the time period is actually covered',
    simple: 'The share of days, weeks or months in the study period that have usable data.',
    research:
      'The count and continuity of valid time steps in a series, including gap structure. Several OceanX diagnostics fail closed on insufficient temporal support rather than extrapolating.',
    why: 'A short or gappy series cannot support an annual-cycle model or a stable trend.',
    example:
      'The semiannual-misspecification diagnostic requires at least 365.25 days of span and n >= 30; shorter series return an explicit INCONCLUSIVE status.',
    where: ['Dataset Explorer', 'Stability Analysis', 'Execution Monitor'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §10.4',
  },
  {
    id: 'depth',
    formal: 'Depth / depth regime',
    simpleLabel: 'How deep in the water',
    simple: 'The vertical position in the ocean, measured downwards from the surface.',
    research:
      'The vertical coordinate or depth band of an observation. Treating depth as a representation dimension would require depth-resolved evidence, which the OISST pipeline does not have.',
    why:
      'The project explicitly separates a surface finding from a depth claim, so the UI marks depth regime as partially implemented and keeps cross-depth statistical inference unsupported rather than silently absent.',
    where: ['Multisource', 'Stability Analysis', 'Configure Experiment'],
    status: 'PARTIALLY_IMPLEMENTED',
    source: 'oceanx/oceanx_engine/representation/dimensions.py; DEPTH_CAPABILITY',
    caveat:
      'Genuine in-situ descriptive depth slices execute, but surface-only OISST does not establish depth stability under any configuration.',
  },
  {
    id: 'sampling',
    formal: 'Sampling',
    simpleLabel: 'Which measurements we actually use',
    simple: 'The rule that decides which measurements enter an analysis and which are left out.',
    research:
      'The selection of observational units (days, cells, profiles) by cadence, mask and validity criteria. OceanX never samples with replacement when building representations and never zero-fills gaps.',
    why: 'Different sampling rules would change the answer for a reason that has nothing to do with the ocean.',
    where: ['Dataset Explorer', 'Representations', 'Configure Experiment'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §2, §3',
  },
  {
    id: 'spatial_resolution',
    formal: 'Spatial resolution',
    simpleLabel: 'How we divide the ocean area',
    simple: 'The size of the map squares used to average the ocean, such as quarter-degree or one-degree boxes.',
    research:
      'Grid-cell size of a representation. OceanX compares 0.25° (~27.8 km), 0.50° (~55.5 km) and 1.00° (~111.0 km) cells built by area-weighted block averaging, retaining a coarse cell only above 50% valid ocean area.',
    why: 'If the warming trend only appears at one grid size, the finding depends on an arbitrary choice.',
    example: 'REP_3 averages 2x2 fine cells into 0.50° cells; REP_4 averages 4x4 into 1.00° cells.',
    where: ['Representations', 'Stability Analysis', 'Attribution'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §2.1; dimension `spatial_resolution`',
  },
  {
    id: 'temporal_resolution',
    formal: 'Temporal resolution / cadence',
    simpleLabel: 'How often the data are summarised',
    simple: 'Whether the series uses every day, every week or every month.',
    research:
      'The time step of a representation: daily native cadence, ISO weekly means (minimum 4 valid days), or calendar-month means (minimum 15 valid days). Changing cadence changes both N and the autocorrelation structure.',
    why:
      'Temporal aggregation is the dominant source of sensitivity in the reference pilot, so it is a first-class dimension.',
    where: ['Representations', 'Stability Analysis', 'Attribution', 'Configure Experiment'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §2, §6.2',
  },
  {
    id: 'study_domain',
    formal: 'Study domain',
    simpleLabel: 'The patch of ocean being studied',
    simple:
      'The exact geographic box the project looks at - here the Bay of Bengal between 5-15°N and 80-90°E.',
    research:
      'A bounded latitude/longitude domain with a land-sea mask and an area integration rule. Domain changes are a separate representation dimension (`spatial_subdomain`), not a spatial-resolution change.',
    why: 'A trend is only meaningful relative to a stated area; widening the box would answer a different question.',
    example: '1,600 grid cells, 1,517 admitted ocean cells, effective ocean area 1,152,651.66 km².',
    where: ['Overview', 'Dataset Explorer', 'Representations'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §1.1',
  },
];
