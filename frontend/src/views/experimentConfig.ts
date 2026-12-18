import { isValidIsoCalendarDate } from '../utils/dateValidation';

export type SamplingStrategyOption = 'stratified_observation' | 'spatial_pixel' | 'temporal_random';

export interface SpatialSubdomainDraft {
  latMin: number;
  latMax: number;
  lonMin: number;
  lonMax: number;
}

export interface ExperimentConfigDraft {
  name: string;
  description: string;
  researchQuestion: string;
  startDate: string;
  endDate: string;
  latMin: number;
  latMax: number;
  lonMin: number;
  lonMax: number;
  protThreshold: number;
  bootstrapReps: number;
  minObservations: number;
  globalSeed: number;
  useFastSynthetic: boolean;
  evaluateSeasonalDiagnostic: boolean;
  seasonalDiagnosticAlpha: number;
  seasonalDiagnosticBootstraps: number;
  seasonalDiagnosticSeed: number;
  temporalResolutions: Array<'weekly' | 'monthly'>;
  spatialResolutions: number[];
  spatialSubdomains: SpatialSubdomainDraft[];
  samplingDensities: number[];
  samplingStrategy: SamplingStrategyOption;
  samplingSeed: number;
  /** Harmonic regression model. 'model_a' = annual cycle (default). 'model_b' = annual + semiannual. */
  modelSpecification: 'model_a' | 'model_b';
  /** Seasonal selections for temporal_window dimension. Each entry is a standard season name. */
  seasonalSelections: Array<'JJAS' | 'DJF' | 'MAM' | 'OND'>;
}

export const DEFAULT_CONFIG_DRAFT: ExperimentConfigDraft = {
  name: 'Standard Representation Stability Audit (2021–2025)',
  description: '',
  researchQuestion: '',
  startDate: '2021-01-01',
  endDate: '2025-12-31',
  latMin: 5.0,
  latMax: 15.0,
  lonMin: 80.0,
  lonMax: 90.0,
  protThreshold: 0.010,
  bootstrapReps: 200,
  minObservations: 30,
  globalSeed: 42,
  useFastSynthetic: false,
  evaluateSeasonalDiagnostic: true,
  seasonalDiagnosticAlpha: 0.01,
  seasonalDiagnosticBootstraps: 4999,
  seasonalDiagnosticSeed: 42,
  temporalResolutions: ['weekly', 'monthly'],
  spatialResolutions: [0.50, 1.00],
  spatialSubdomains: [],
  samplingDensities: [0.75, 0.50, 0.25],
  samplingStrategy: 'stratified_observation',
  samplingSeed: 42,
  modelSpecification: 'model_a',
  seasonalSelections: [],
};

export type RepresentationCountDraft = Pick<
  ExperimentConfigDraft,
  'temporalResolutions' | 'spatialResolutions' | 'spatialSubdomains' | 'samplingDensities'
>;

/** Count every alternative representation selected in a draft (excluding REP_0). */
export function countAlternativeRepresentations(draft: RepresentationCountDraft): number {
  return (
    draft.temporalResolutions.length +
    draft.spatialResolutions.length +
    draft.spatialSubdomains.length +
    draft.samplingDensities.length
  );
}

export function countConfiguredRepresentations(draft: RepresentationCountDraft): number {
  return 1 + countAlternativeRepresentations(draft);
}

/**
 * The documented standard OAT suite is REP_0 plus every temporal and spatial
 * alternative in the default draft. Sampling-density alternatives are not part
 * of that suite; they belong to the configured default suite below.
 */
export const STANDARD_OAT_REPRESENTATION_COUNT =
  1 + DEFAULT_CONFIG_DRAFT.temporalResolutions.length + DEFAULT_CONFIG_DRAFT.spatialResolutions.length;

export const CONFIGURED_DEFAULT_REPRESENTATION_COUNT =
  countConfiguredRepresentations(DEFAULT_CONFIG_DRAFT);

export function validateSpatialSubdomain(
  sub: SpatialSubdomainDraft,
  domain: Pick<ExperimentConfigDraft, 'latMin' | 'latMax' | 'lonMin' | 'lonMax'>,
): string[] {
  const values = [sub.latMin, sub.latMax, sub.lonMin, sub.lonMax];
  if (!values.every((v) => Number.isFinite(v))) {
    return ['coordinates must be finite numbers.'];
  }
  if (sub.latMax <= sub.latMin || sub.lonMax <= sub.lonMin) {
    return ['must satisfy lat_min < lat_max and lon_min < lon_max.'];
  }
  if (
    sub.latMin < domain.latMin - 1e-6 ||
    sub.latMax > domain.latMax + 1e-6 ||
    sub.lonMin < domain.lonMin - 1e-6 ||
    sub.lonMax > domain.lonMax + 1e-6
  ) {
    return ['must be strictly nested within the baseline domain.'];
  }

  const sameLatSpan = Math.abs(sub.latMax - sub.latMin - (domain.latMax - domain.latMin)) <= 1e-6;
  const sameLonSpan = Math.abs(sub.lonMax - sub.lonMin - (domain.lonMax - domain.lonMin)) <= 1e-6;
  if (sameLatSpan && sameLonSpan) {
    return ['must be strictly smaller than the baseline domain.'];
  }

  const edges: Array<[string, number]> = [
    ['lat_min', sub.latMin - domain.latMin],
    ['lat_max', sub.latMax - domain.latMin],
    ['lon_min', sub.lonMin - domain.lonMin],
    ['lon_max', sub.lonMax - domain.lonMin],
  ];
  for (const [label, delta] of edges) {
    const steps = delta / 0.25;
    if (Math.abs(steps - Math.round(steps)) > 1e-6) {
      return [`${label} must align to the native 0.25° baseline grid.`];
    }
  }

  const latCells = (sub.latMax - sub.latMin) / 0.25;
  const lonCells = (sub.lonMax - sub.lonMin) / 0.25;
  if (latCells < 1 - 1e-6 || lonCells < 1 - 1e-6) {
    return ['must span at least one native 0.25° grid cell in both axes.'];
  }
  return [];
}

export function validateExperimentDraft(d: ExperimentConfigDraft): string[] {
  const errors: string[] = [];
  const trimmedName = d.name.trim();
  if (trimmedName.length < 3 || trimmedName.length > 120) {
    errors.push('Experiment name must be between 3 and 120 characters.');
  }
  if (!isValidIsoCalendarDate(d.startDate) || !isValidIsoCalendarDate(d.endDate)) {
    errors.push('Start date and end date must be valid YYYY-MM-DD calendar dates.');
  } else if (d.endDate <= d.startDate) {
    errors.push(`End date (${d.endDate}) must be strictly after start date (${d.startDate}).`);
  }

  if (!Number.isFinite(d.latMin) || !Number.isFinite(d.latMax)) {
    errors.push('Latitude bounds must be finite numbers.');
  } else if (d.latMin < -90 || d.latMax > 90 || d.latMin >= d.latMax) {
    errors.push('Latitude bounds must satisfy -90 <= lat_min < lat_max <= 90.');
  } else if (d.latMax - d.latMin < 0.25 - 1e-6) {
    errors.push('Latitude span must cover at least one 0.25° grid cell.');
  }

  if (!Number.isFinite(d.lonMin) || !Number.isFinite(d.lonMax)) {
    errors.push('Longitude bounds must be finite numbers.');
  } else if (d.lonMin < -180 || d.lonMax > 360 || d.lonMin >= d.lonMax) {
    errors.push('Longitude bounds must satisfy -180 <= lon_min < lon_max <= 360.');
  } else if (d.lonMax - d.lonMin < 0.25 - 1e-6) {
    errors.push('Longitude span must cover at least one 0.25° grid cell.');
  }

  if (!Number.isFinite(d.protThreshold) || d.protThreshold < 0.001 || d.protThreshold > 0.100) {
    errors.push('Equivalence Margin (PROT) must be within [0.001, 0.100] °C/yr.');
  }
  if (!Number.isInteger(d.bootstrapReps) || d.bootstrapReps < 10 || d.bootstrapReps > 1000) {
    errors.push('Bootstrap replications (B) must be an integer within [10, 1000].');
  }
  if (!Number.isInteger(d.minObservations) || d.minObservations < 4 || d.minObservations > 1000) {
    errors.push('Minimum observations (N_min) must be an integer within [4, 1000].');
  }
  if (!Number.isInteger(d.globalSeed) || d.globalSeed < 0) {
    errors.push('PRNG Global Seed must be a non-negative integer.');
  }

  if (d.evaluateSeasonalDiagnostic) {
    if (!Number.isFinite(d.seasonalDiagnosticAlpha) || d.seasonalDiagnosticAlpha < 0.001 || d.seasonalDiagnosticAlpha > 0.10) {
      errors.push('Seasonal diagnostic alpha must be within [0.001, 0.10].');
    }
    if (
      !Number.isInteger(d.seasonalDiagnosticBootstraps) ||
      d.seasonalDiagnosticBootstraps < 99 ||
      d.seasonalDiagnosticBootstraps > 20000
    ) {
      errors.push('Seasonal diagnostic bootstraps must be an integer within [99, 20000].');
    }
    if (!Number.isInteger(d.seasonalDiagnosticSeed) || d.seasonalDiagnosticSeed < 0) {
      errors.push('Seasonal diagnostic seed must be a non-negative integer.');
    }
  }

  const totalAlternatives =
    d.temporalResolutions.length +
    d.spatialResolutions.length +
    d.spatialSubdomains.length +
    d.samplingDensities.length;
  if (totalAlternatives === 0) {
    errors.push(
      'Select at least one alternative representation across Spatial Scale, Spatial Subdomain, Temporal Scale, or Sampling Density.'
    );
  }

  const seenSubdomains = new Set<string>();
  d.spatialSubdomains.forEach((sub, idx) => {
    const label = `Spatial subdomain ${idx + 1}`;
    const subErrors = validateSpatialSubdomain(sub, d);
    subErrors.forEach((message) => errors.push(`${label}: ${message}`));
    const key = [sub.latMin, sub.latMax, sub.lonMin, sub.lonMax].join('|');
    if (seenSubdomains.has(key)) {
      errors.push(`${label}: duplicate of an earlier subdomain.`);
    }
    seenSubdomains.add(key);
  });

  if (Number.isFinite(d.latMin) && Number.isFinite(d.latMax) && Number.isFinite(d.lonMin) && Number.isFinite(d.lonMax)) {
    const latCells = (d.latMax - d.latMin) / 0.25;
    const lonCells = (d.lonMax - d.lonMin) / 0.25;
    const isGridAligned =
      Math.abs(latCells - Math.round(latCells)) <= 1e-4 &&
      Math.abs(lonCells - Math.round(lonCells)) <= 1e-4;
    if (!isGridAligned) {
      errors.push('Latitude and longitude bounds must span exact multiples of 0.25°.');
    } else {
      const nLat = Math.round(latCells);
      const nLon = Math.round(lonCells);
      for (const sRes of d.spatialResolutions) {
        const factor = Math.round(sRes / 0.25);
        if (nLat < factor || nLon < factor || nLat % factor !== 0 || nLon % factor !== 0) {
          errors.push(
            `Domain (${nLat}×${nLon} at 0.25°) is incompatible with ${sRes.toFixed(2)}° spatial coarsening (requires cell counts divisible by ${factor}).`
          );
        }
      }
    }
  }

  for (const density of d.samplingDensities) {
    if (!Number.isFinite(density) || density <= 0 || density >= 1) {
      errors.push(`Sampling density must be strictly between 0% and 100% (got ${density}).`);
    }
  }
  if (d.samplingDensities.length > 0 && (!Number.isInteger(d.samplingSeed) || d.samplingSeed < 0)) {
    errors.push('Sampling PRNG seed must be a non-negative integer.');
  }

  return errors;
}
