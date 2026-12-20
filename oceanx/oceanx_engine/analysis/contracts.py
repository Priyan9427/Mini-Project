"""
Data contracts and schema definitions for the OceanX statistical inference,
uncertainty quantification, and finding stability engine.
"""

from enum import Enum
from typing import Any, Dict, List, Literal, Optional, Tuple
import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from oceanx.oceanx_engine.analysis.calibration import (
    METHOD_STATUS_CALIBRATION_ACCEPTED,
    METHOD_STATUS_CALIBRATION_NOT_ACCEPTED,
)


class StabilityStatus(str, Enum):
    """Mutually exclusive scientific stability classification."""
    STABLE = "STABLE"                                  # Equivalence confirmed within ±PROT (TOST p < 0.05)
    UNSTABLE = "UNSTABLE"                              # Statistically significant divergence exceeding PROT
    INCONCLUSIVE = "INCONCLUSIVE"                      # Insufficient precision to confirm stability or prove instability
    DIRECTIONAL_REVERSAL = "DIRECTIONAL_REVERSAL"      # Statistically established opposing trend direction
    INVALID = "INVALID"                                # Insufficient valid data or failed inference


class SeasonalDiagnosticStatus(str, Enum):
    """Mutually exclusive seasonal model diagnostic classification."""
    NOT_EVALUATED = "NOT_EVALUATED"                                    # Diagnostic disabled or skipped
    PASSED = "PASSED"                                                  # Evaluated: no statistically significant semiannual harmonic detected (not proof of annual-model adequacy)
    POTENTIAL_MISSPECIFICATION_DETECTED = "POTENTIAL_MISSPECIFICATION_DETECTED"  # Statistically significant semiannual harmonic detected (p < alpha; never suppressed by exploratory amplitude reference)
    INCONCLUSIVE_INSUFFICIENT_SUPPORT = "INCONCLUSIVE_INSUFFICIENT_SUPPORT"      # Insufficient observations (<30), temporal span (<365.25d), or irregular grid (<35% consecutive)
    INCONCLUSIVE_HIGH_AUTOCORRELATION = "INCONCLUSIVE_HIGH_AUTOCORRELATION"      # Severe autocorrelation (rho>=0.80 or N_eff<60) prevents separating red noise from semiannual cycle
    INCONCLUSIVE_DEPENDENCE_MODEL = "INCONCLUSIVE_DEPENDENCE_MODEL"              # Non-stationary dependence (rho>=0.98) or unmodeled seasonal-lag / long-range residual dependence
    INCONCLUSIVE_NUMERICAL_FAILURE = "INCONCLUSIVE_NUMERICAL_FAILURE"            # Degenerate zero variance, rank-deficient, or ill-conditioned design matrix
    INCONCLUSIVE_INSUFFICIENT_DATA = "INCONCLUSIVE_INSUFFICIENT_DATA"            # Legacy compatibility alias for insufficient support / numerical failure


class SeasonalDiagnosticResult(BaseModel):
    """Typed result for seasonal model misspecification diagnostic."""
    status: SeasonalDiagnosticStatus = Field(description="Diagnostic classification status")
    is_misspecified: bool = Field(description="Whether potential seasonal misspecification was detected")
    selected_model: str = Field(default="model_a", description="Model selected for analysis (production baseline preserved)")
    alternative_model_available: str = Field(default="model_b", description="Alternative model available for sensitivity analysis")
    test_method: str = Field(default="null_imposed_sieve_bootstrap", description="Statistical testing method used")
    method_name: str = Field(default="null_imposed_sieve_bootstrap", description="Canonical diagnostic method identifier")
    method_version: str = Field(default="2.1.0-issue1.3-final", description="Validated engine version identifier")
    method_status: str = Field(
        default=METHOD_STATUS_CALIBRATION_ACCEPTED,
        description=(
            "Governance approval status of the diagnostic method. "
            "Accepted under the unconditional false-alarm rate metric: "
            "all 15 SUPPORTED null scenarios pass the [0.005, 0.015] corridor."
        ),
    )
    test_statistic_name: str = Field(default="studentized_nested_partial_F", description="Asymptotically pivotal discrepancy statistic identifier")
    p_value: Optional[float] = Field(default=None, description="Monte Carlo parametric/sieve bootstrap p-value")
    mc_p_value_se: Optional[float] = Field(default=None, description="Binomial Monte Carlo standard error of bootstrap p-value")
    p_value_resolution: Optional[float] = Field(default=None, description="Minimum Monte Carlo p-value step 1/(B+1)")
    f_stat: Optional[float] = Field(default=None, description="Raw nested partial F discrepancy statistic")
    studentized_f_stat: Optional[float] = Field(default=None, description="AR-sieve spectral-gain studentized partial F statistic")
    hac_wald_stat: Optional[float] = Field(default=None, description="Experimental HAC Wald statistic (populated only if method='hac_wald')")
    hac_f_stat: Optional[float] = Field(default=None, description="Experimental HAC F-normalized statistic (populated only if method='hac_wald')")
    hac_p_value: Optional[float] = Field(default=None, description="Experimental HAC Wald p-value (populated only if method='hac_wald')")
    hac_chi2_p_value: Optional[float] = Field(default=None, description="Experimental asymptotic chi2 p-value (populated only if method='hac_wald')")
    classical_f_stat: Optional[float] = Field(default=None, description="Classical OLS nested F-statistic (reference only)")
    classical_p_value: Optional[float] = Field(default=None, description="Classical OLS F-test p-value (reference only)")
    semiannual_amplitude: Optional[float] = Field(default=None, description="Estimated semiannual amplitude in °C")
    semiannual_amplitude_se: Optional[float] = Field(default=None, description="Delta-method standard error for semiannual amplitude in °C")
    noise_floor_adjusted_amplitude: Optional[float] = Field(
        default=None,
        description="Operational noise-floor adjusted semiannual amplitude: sqrt(max(0, A_hat^2 - Tr(V_gamma))) (not claimed universally unbiased)",
    )
    debiased_amplitude: Optional[float] = Field(
        default=None,
        description="Alias for noise_floor_adjusted_amplitude retained for backwards compatibility",
    )
    exploratory_amplitude_threshold: Optional[float] = Field(
        default=None,
        description="Informational unapproved exploratory amplitude reference in °C (non-gating; never suppresses p < alpha)",
    )
    exploratory_amplitude_threshold_status: Optional[str] = Field(
        default="EXPLORATORY_UNAPPROVED_NON_GATING",
        description="Governance status marking exploratory amplitude reference as unapproved and non-gating",
    )
    exceeds_exploratory_amplitude_threshold: Optional[bool] = Field(
        default=None,
        description="Informational indicator whether adjusted amplitude >= exploratory reference (never alters status)",
    )
    amplitude_interpretation: Optional[str] = Field(
        default=None,
        description="Documented interpretation and limitations of raw vs noise-floor-adjusted amplitude",
    )
    semiannual_phase_radians: Optional[float] = Field(default=None, description="Estimated semiannual phase in radians")
    temporal_span_days: Optional[float] = Field(default=None, description="Observed temporal span in days")
    n_semiannual_cycles: Optional[float] = Field(
        default=None,
        description="Estimated number of complete semiannual cycles in temporal span (span_days / 182.625)",
    )
    contiguous_daily_ratio: Optional[float] = Field(default=None, description="Fraction of consecutive daily observation steps")
    innovation_autocorr_lag1: Optional[float] = Field(
        default=None,
        description="Sample lag-1 autocorrelation of centered sieve innovations",
    )
    estimated_phi: Optional[float] = Field(default=None, description="Estimated AR(1) residual autocorrelation coefficient")
    estimated_ar_order: Optional[int] = Field(default=None, description="Selected AR order for disturbance sieve")
    ar_coefficients: Optional[List[float]] = Field(default=None, description="Estimated AR coefficients")
    spectral_radius: Optional[float] = Field(default=None, description="Companion matrix maximum eigenvalue modulus")
    effective_sample_size: Optional[float] = Field(default=None, description="Effective temporal sample size under autocorrelation")
    bootstrap_replications: Optional[int] = Field(default=None, description="Number of bootstrap replications")
    random_seed: Optional[int] = Field(default=None, description="Deterministic random seed used")
    delta_bic: Optional[float] = Field(default=None, description="BIC difference (BIC_B - BIC_A)")
    bandwidth: Optional[int] = Field(default=None, description="Bandwidth (experimental HAC mode only)")
    innovation_assumptions: Optional[str] = Field(default=None, description="Documented AR sieve and innovation assumptions")
    supported_operating_domain: Optional[str] = Field(default=None, description="Documented validated operating domain")
    status_interpretation: Optional[str] = Field(default=None, description="Precise statistical meaning of returned status")
    warning: Optional[str] = Field(default=None, description="Diagnostic warning message if misspecification or inconclusive state detected")
    failure_reasons: Optional[List[str]] = Field(default=None, description="Reasons for inconclusive evaluation")


class RegionalTimeSeriesResult(BaseModel):
    """Regional area-weighted SST time series and diagnostic accounting."""
    rep_id: str = Field(description="Representation identifier")
    n_timesteps: int = Field(description="Number of time points")
    mean_sst: float = Field(description="Mean regional SST over time (°C)")
    min_sst: float = Field(description="Minimum regional SST (°C)")
    max_sst: float = Field(description="Maximum regional SST (°C)")
    std_sst: float = Field(description="Standard deviation of regional SST (°C)")
    mean_valid_ocean_area_km2: float = Field(description="Average valid observed ocean area (km^2)")
    effective_ocean_area_km2: float = Field(description="Total geographic effective ocean area (km^2)")
    mean_coverage_percentage: float = Field(description="Average observational coverage percentage (%)")
    is_restricted_cell_sensitivity: bool = Field(
        default=False,
        description="Whether this series represents the >=95% temporal availability sensitivity subset",
    )
    eligible_ocean_cells: Optional[int] = Field(default=None, description="Count of eligible ocean cells in target region")
    total_eligible_ocean_area_km2: Optional[float] = Field(default=None, description="Total eligible ocean area (km^2)")
    valid_analyzed_area_km2: Optional[float] = Field(default=None, description="Average valid analyzed ocean area (km^2)")
    spatial_coverage: Optional[float] = Field(default=None, description="Average observational spatial coverage fraction [0.0, 1.0]")
    temporal_completeness: Optional[float] = Field(default=None, description="Observational temporal completeness fraction [0.0, 1.0]")
    excluded_cell_count: Optional[int] = Field(default=None, description="Count of excluded cells in the bounding domain")
    exclusion_reasons: Optional[Dict[str, int]] = Field(default=None, description="Categorized count of excluded cells")


class RegionalTrendResult(BaseModel):
    """
    Area-weighted regional trend aggregation from pixel-wise estimates and diagnostics.

    Implements:
        beta_regional = sum_{i in valid}(A_i * beta_i) / sum_{i in valid}(A_i)
    over all eligible, validly analyzed ocean cells.
    """
    rep_id: str = Field(description="Representation identifier (e.g. 'REP_0')")
    regional_trend: float = Field(description="Area-weighted regional trend rate (°C/year)")
    eligible_ocean_cells: int = Field(description="Count of eligible ocean cells in target region")
    total_eligible_ocean_area_km2: float = Field(description="Total eligible ocean area in target region (km^2)")
    valid_analyzed_cells: int = Field(description="Count of valid ocean cells included in the regional trend")
    valid_analyzed_area_km2: float = Field(description="Valid analyzed ocean area included in denominator (km^2)")
    spatial_coverage: float = Field(description="Ratio of valid analyzed area to total eligible ocean area [0.0, 1.0]")
    temporal_completeness: float = Field(description="Observational temporal completeness fraction across analyzed cells [0.0, 1.0]")
    excluded_cell_count: int = Field(description="Count of excluded cells in bounding domain")
    exclusion_reasons: Dict[str, int] = Field(
        default_factory=dict,
        description="Categorized breakdown of excluded cells (e.g. permanent_land, below_coverage_threshold, insufficient_observations, singular_or_numerical_failure)",
    )
    is_coverage_threshold_met: bool = Field(
        default=True,
        description="Whether spatial coverage meets the inclusive 50% pilot threshold",
    )
    earth_model: str = Field(default="WGS84 Authalic Sphere (R_E = 6371.0072 km)")
    weighting_basis: str = Field(default="Valid physical ocean area A_i (km^2)")


class HACInferenceResult(BaseModel):
    """HAC / Newey-West standard error and inference diagnostics."""
    rep_id: str = Field(description="Representation identifier")
    trend: float = Field(description="Long-term linear trend rate (°C/year)")
    hac_se: float = Field(description="HAC standard error for trend rate (°C/year)")
    t_stat: float = Field(description="HAC t-statistic for trend")
    p_value: float = Field(description="Two-sided p-value against H0: beta_1 = 0")
    ci_90_lower: float = Field(description="90% two-sided confidence interval lower bound")
    ci_90_upper: float = Field(description="90% two-sided confidence interval upper bound")
    ci_95_lower: float = Field(description="95% two-sided confidence interval lower bound")
    ci_95_upper: float = Field(description="95% two-sided confidence interval upper bound")
    bandwidth_lags: int = Field(description="Newey-West Bartlett kernel lag truncation parameter")
    bandwidth_rule: str = Field(description="Documented bandwidth selection rule")
    degrees_of_freedom: int = Field(description="Residual degrees of freedom (N - K)")
    effective_sample_size: float = Field(description="Estimated effective temporal sample size")
    amplitude: float = Field(description="Seasonal cycle amplitude (°C)")
    amplitude_se: float = Field(description="Delta-method standard error for amplitude")
    phase_radians: float = Field(description="Seasonal cycle phase (radians)")
    phase_se: Optional[float] = Field(default=None, description="Delta-method standard error for phase")
    rmse: float = Field(description="Root mean square error of harmonic regression fit (°C)")
    r_squared: float = Field(description="Coefficient of determination")


class BootstrapResult(BaseModel):
    """Moving Block Bootstrap (MBB) time-series uncertainty evaluation."""
    model_config = ConfigDict(protected_namespaces=())

    rep_id: str = Field(description="Representation identifier")
    n_replications: int = Field(description="Number of bootstrap replications")
    block_length: int = Field(description="Selected block length (in timestamps)")
    block_selection_method: str = Field(description="Method used for block-length selection (e.g. Politis-White)")
    trend_boot_mean: float = Field(description="Mean of bootstrap trend estimates (°C/year)")
    trend_boot_se: float = Field(description="Standard error of bootstrap trend estimates (°C/year)")
    trend_ci_90_lower: float = Field(description="90% bootstrap percentile CI lower bound")
    trend_boot_ci_90_upper: float = Field(description="90% bootstrap percentile CI upper bound")
    trend_ci_95_lower: float = Field(description="95% bootstrap percentile CI lower bound")
    trend_boot_ci_95_upper: float = Field(description="95% bootstrap percentile CI upper bound")
    amplitude_boot_mean: float = Field(description="Mean of bootstrap amplitude estimates (°C)")
    amplitude_boot_se: float = Field(description="Standard error of bootstrap amplitude estimates (°C)")
    n_failed_replicates: int = Field(default=0, description="Count of invalid or non-converging bootstrap draws")
    random_seed: int = Field(description="RNG seed used for reproducibility")
    effective_sample_size: Optional[int] = Field(default=None, description="Number of valid observations resampled")
    n_contiguous_segments: Optional[int] = Field(default=None, description="Number of valid contiguous temporal segments")
    max_contiguous_segment_length: Optional[int] = Field(default=None, description="Length of longest contiguous temporal segment")
    model_specification: Optional[str] = Field(default="model_a", description="Harmonic model specification ('model_a' or 'model_b')")
    seasonal_diagnostic_status: Optional[str] = Field(default=None, description="Status of seasonal model diagnostic ('PASSED', 'POTENTIAL_MISSPECIFICATION_DETECTED', etc.)")
    seasonal_diagnostic_p_value: Optional[float] = Field(
        default=None,
        description="Monte Carlo sieve bootstrap p-value of seasonal diagnostic (or experimental HAC p-value if explicitly selected)",
    )


class PairedInferenceResult(BaseModel):
    """Paired uncertainty quantification between baseline and alternative representations."""
    baseline_id: str = Field(default="REP_0", description="Baseline representation identifier")
    alternative_id: str = Field(description="Alternative representation identifier")
    trend_baseline: float = Field(description="Baseline trend rate (°C/year)")
    trend_alternative: float = Field(description="Alternative trend rate (°C/year)")
    delta_trend: float = Field(description="Trend difference (Alternative - Baseline) in °C/year")
    paired_se: float = Field(description="Paired standard error SE(Delta_beta) accounting for covariance")
    covariance: float = Field(description="Estimated covariance Cov(beta_baseline, beta_alt)")
    correlation: float = Field(description="Estimated correlation Corr(beta_baseline, beta_alt)")
    independent_se_diff: float = Field(
        description="SE computed assuming independence: sqrt(Var_A + Var_B). Conditionally conservative under Cov(beta_0, beta_k) >= 0."
    )
    se_baseline: Optional[float] = Field(default=None, description="Standard error of baseline trend estimator SE_0")
    se_alternative: Optional[float] = Field(default=None, description="Standard error of alternative trend estimator SE_k")
    se_upper_bound: Optional[float] = Field(
        default=None,
        description="Covariance-independent upper bound SE(Delta_beta) = SE_0 + SE_k (conservative for all covariance values)",
    )
    paired_ci_90_lower: float = Field(description="90% paired confidence interval lower bound")
    paired_ci_90_upper: float = Field(description="90% paired confidence interval upper bound")
    paired_ci_95_lower: float = Field(description="95% paired confidence interval lower bound")
    paired_ci_95_upper: float = Field(description="95% paired confidence interval upper bound")
    method: str = Field(description="Method used for paired inference (e.g. Paired Moving Block Bootstrap)")
    effective_paired_sample_size: Optional[int] = Field(default=None, description="Number of observations on common paired support")
    n_replications: Optional[int] = Field(default=500, description="Number of bootstrap replications")
    n_failed_replicates: Optional[int] = Field(default=0, description="Count of failed paired bootstrap draws")
    random_seed: Optional[int] = Field(default=42, description="RNG seed for reproducibility")


class SpatialComparisonResult(BaseModel):
    """Area-weighted parameter map comparison across representations."""
    baseline_id: str = Field(description="Baseline representation identifier")
    alternative_id: str = Field(description="Alternative representation identifier")
    parameter_name: str = Field(description="Parameter compared (e.g. 'trend', 'amplitude', 'phase')")
    common_support_cells: int = Field(description="Count of grid cells on common support")
    common_support_area_km2: float = Field(description="Total physical ocean area on common support (km^2)")
    mean_baseline: float = Field(description="Area-weighted mean of baseline parameter")
    mean_alternative: float = Field(description="Area-weighted mean of alternative parameter")
    mean_difference: float = Field(description="Area-weighted mean difference (Alternative - Baseline)")
    mean_absolute_difference: float = Field(description="Area-weighted mean absolute difference (MAE)")
    rmsd: float = Field(description="Area-weighted root mean square difference")
    pattern_correlation: float = Field(description="Area-weighted Pearson spatial pattern correlation")
    is_circular: bool = Field(default=False, description="Whether circular differences and circular correlation were used")
    circular_correlation: Optional[float] = Field(default=None, description="Fisher/Jammalamadaka circular correlation coefficient")


class TOSTResult(BaseModel):
    """Schuirmann Two One-Sided Tests (TOST) equivalence test result."""
    delta_trend: float = Field(description="Estimated trend difference (Alternative - Baseline) in °C/year")
    prot_threshold: float = Field(default=0.010, description="Practical Regional Ocean Tolerance corridor (±PROT)")
    se: float = Field(description="Standard error utilized for TOST")
    se_method: str = Field(description="Standard error method ('paired', 'independent', etc.)")
    df: Optional[int] = Field(default=None, description="Degrees of freedom (None for standard normal)")
    alpha: float = Field(default=0.05, description="Significance level (alpha=0.05 -> 90% equivalence CI)")
    t1: float = Field(description="Lower test statistic: (delta - (-PROT)) / SE")
    p1: float = Field(description="Lower one-sided p-value: P(T > t1)")
    t2: float = Field(description="Upper test statistic: (PROT - delta) / SE")
    p2: float = Field(description="Upper one-sided p-value: P(T > t2)")
    tost_p_value: float = Field(description="Combined TOST equivalence p-value: max(p1, p2)")
    is_equivalent: bool = Field(description="True if both one-sided null hypotheses are rejected (tost_p_value < alpha)")
    ci_90_lower: float = Field(description="90% two-sided equivalence confidence interval lower bound")
    ci_90_upper: float = Field(description="90% two-sided equivalence confidence interval upper bound")
    ci_95_lower: float = Field(description="95% two-sided reference confidence interval lower bound")
    ci_95_upper: float = Field(description="95% two-sided reference confidence interval upper bound")
    inference_limitations: Optional[str] = Field(default=None, description="Statistical assumptions and caveats")


class StabilityClassificationResult(BaseModel):
    """TOST practical equivalence testing and scientific stability classification."""
    baseline_id: str = Field(default="REP_0", description="Baseline representation identifier")
    alternative_id: str = Field(description="Alternative representation identifier")
    delta_trend: float = Field(description="Trend difference (Alternative - Baseline) in °C/year")
    prot_threshold: float = Field(default=0.010, description="Absolute Practical Regional Ocean Tolerance (PROT) in °C/year")
    status: StabilityStatus = Field(description="STABLE, UNSTABLE, INCONCLUSIVE, or INVALID")
    paired_ci_90: Tuple[float, float] = Field(description="90% paired confidence interval [lower, upper]")
    paired_ci_95: Tuple[float, float] = Field(description="95% paired confidence interval [lower, upper]")
    tost_p_value: float = Field(description="Two One-Sided Tests (TOST) equivalence p-value")
    is_directional_reversal: bool = Field(description="True if trends have opposite signs and both differ from zero")
    justification: str = Field(description="Transparent scientific explanation of classification decision")
    tost_result: Optional[TOSTResult] = Field(default=None, description="Detailed Schuirmann TOST evaluation result")
    uncertainty_method_selected: Optional[str] = Field(
        default="independent",
        description="Uncertainty quantification method selected for TOST: 'independent', 'method_b', 'paired', 'upper_bound'",
    )
    method_b_evaluation: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Detailed Method B applicability evaluation and clause accounting",
    )


class AttributionResult(BaseModel):
    """Single-factor attribution of observed trend discrepancy to representation dimension."""
    baseline_id: str = Field(default="REP_0")
    alternative_id: str
    dimension: Literal[
        "temporal_resolution",
        "spatial_resolution",
        "sampling_density",
        "temporal_window",
        "spatial_subdomain",
        "depth_regime",
        "source_composition",
        "multi_dimension",  # COMB-DIM: combined multi-factor alternatives not attributable to one axis
    ] = Field(
        description="Isolated canonical representation dimension, or 'multi_dimension' for combined-factor alternatives"
    )
    factor_level_baseline: str = Field(description="e.g. 'daily' or '0.25 degree'")
    factor_level_alternative: str = Field(description="e.g. 'weekly' or '0.50 degree'")
    delta_trend: float = Field(description="Observed trend discrepancy in °C/year")
    stability_status: StabilityStatus = Field(description="Stability classification result")
    attribution_statement: str = Field(description="Formal scientific attribution statement")


class MultidimensionalAttributionResult(BaseModel):
    """Experiment-level attribution across temporal, spatial, and sampling representation dimensions."""
    temporal_impact: Optional[float] = Field(default=None, description="Mean absolute trend divergence I_temporal (°C/yr)")
    spatial_impact: Optional[float] = Field(default=None, description="Mean absolute trend divergence I_spatial (°C/yr)")
    sampling_impact: Optional[float] = Field(default=None, description="Mean absolute trend divergence I_sampling (°C/yr)")
    weight_temporal: Optional[float] = Field(default=None, description="Relative temporal contribution W_temporal in [0.0, 1.0]")
    weight_spatial: Optional[float] = Field(default=None, description="Relative spatial contribution W_spatial in [0.0, 1.0]")
    weight_sampling: Optional[float] = Field(default=None, description="Relative sampling density contribution W_sampling in [0.0, 1.0]")
    dominant_dimension: str = Field(description="'temporal_aggregation', 'spatial_coarsening', 'sampling_density', 'co_equal', or 'unavailable'")
    max_discrepancy_rep: Optional[str] = Field(default=None, description="Representation with the largest absolute discrepancy")
    max_discrepancy_delta: Optional[float] = Field(default=None, description="Magnitude of largest absolute discrepancy (°C/yr)")
    temporal_reps_evaluated: List[str] = Field(default_factory=list)
    spatial_reps_evaluated: List[str] = Field(default_factory=list)
    sampling_reps_evaluated: List[str] = Field(default_factory=list)
    dimension_impacts: Dict[str, float] = Field(
        default_factory=dict,
        description=(
            "Mean absolute trend divergence per canonical representation dimension "
            "(all seven dimensions; not limited to the three RSI sub-indices)"
        ),
    )
    dimension_reps_evaluated: Dict[str, List[str]] = Field(
        default_factory=dict,
        description="Representation ids contributing to each canonical dimension impact",
    )
    unresolved_rep_ids: List[str] = Field(
        default_factory=list,
        description=(
            "Representations whose changed dimension is ambiguous, unknown, or "
            "multi-dimensional and therefore cannot be attributed to one axis"
        ),
    )
    single_attributions: Dict[str, AttributionResult] = Field(default_factory=dict)
    attribution_statement: str = Field(description="Comprehensive scientific attribution summary")
    limitations: str = Field(
        default="Observational representation sensitivity; does not imply physical causality. Spatio-temporal interactions unmodeled."
    )
    interaction_effects: List["InteractionEffect"] = Field(
        default_factory=list,
        description=(
            "Detected joint interactions: combined multi-dimension alternatives whose instability "
            "cannot be attributed to any individual dimension tested alone. "
            "Empty when no such pattern is found or when individual dimension tests were not registered."
        ),
    )


class InteractionEffect(BaseModel):
    """
    A detected joint interaction between two or more representation dimensions.

    An interaction effect is detected when a combined multi-dimension alternative is UNSTABLE
    or DIRECTIONAL_REVERSAL, but every individually-tested alternative for the same dimensions
    is STABLE or INCONCLUSIVE.  This indicates that the instability requires the simultaneous
    application of multiple changes and cannot be attributed to any single dimension.

    Naming: Synthetic Case C is the canonical example — subdomain + spatial resolution
    together cause instability, but neither alone does.
    """
    combined_rep_id: str = Field(description="Rep ID for the alternative that changes multiple dimensions simultaneously")
    component_dimensions: List[str] = Field(description="Canonical dimension names involved in the combined change")
    combined_status: StabilityStatus = Field(description="Stability status of the combined multi-dimension alternative")
    individual_statuses: Dict[str, Optional[StabilityStatus]] = Field(
        description=(
            "Stability status of the individually-tested alternative for each component dimension, "
            "keyed by dimension name. None if no individual test for that dimension was found."
        )
    )
    interaction_type: Literal["MASKING_INTERACTION", "AMPLIFYING_INTERACTION"] = Field(
        description=(
            "MASKING_INTERACTION: combined change is UNSTABLE/REVERSAL but all individually-tested "
            "components are STABLE or INCONCLUSIVE (instability masked when tested one at a time). "
            "AMPLIFYING_INTERACTION: combined |delta| substantially exceeds the sum of individual "
            "|delta| values (synergistic amplification)."
        )
    )
    combined_delta: float = Field(description="|delta_trend| of the combined alternative (°C/yr)")
    individual_deltas: Dict[str, Optional[float]] = Field(
        description="|delta_trend| for each individually-tested component dimension (°C/yr). None if not tested."
    )
    description: str = Field(description="Human-readable explanation of the detected interaction")


class RSIResult(BaseModel):
    """Representation Stability Index (RSI) evaluation and dimensional decomposition."""
    rsi_final: float = Field(description="Final coverage-adjusted and reversal-capped RSI in [0.0, 1.0]")
    rsi_raw: float = Field(description="Unadjusted mean score across valid representations in [0.0, 1.0]")
    rsi_temporal: Optional[float] = Field(default=None, description="Temporal dimension stability sub-index [0.0, 1.0]")
    rsi_spatial: Optional[float] = Field(default=None, description="Spatial dimension stability sub-index [0.0, 1.0]")
    rsi_sampling: Optional[float] = Field(default=None, description="Sampling density dimension stability sub-index [0.0, 1.0]")
    rsi_dimension_equal: Optional[float] = Field(
        default=None,
        description="Diagnostic dimension-balanced RSI weighting evaluated dimensions equally (same coverage scaling & reversal cap)",
    )
    dimension_weights_in_rsi: Dict[str, float] = Field(
        default_factory=dict,
        description="Effective representation share per dimension inside unadjusted rsi_raw (K_d / K_valid)",
    )
    coverage_ratio: float = Field(description="Ratio of successfully evaluated alternatives to 4 (K_valid / 4)")
    valid_representations_count: int = Field(description="Count of valid evaluated representations")
    has_directional_reversal: bool = Field(description="Whether a directional reversal occurred")
    reversal_penalty_applied: bool = Field(description="Whether the 0.30 reversal cap was triggered")
    scores_by_rep: Dict[str, float] = Field(default_factory=dict, description="Individual stability scores S_k for each alternative")
    qualitative_category: str = Field(description="Qualitative category (e.g. Robustly Stable, Moderately Stable, etc.)")
    interpretation: str = Field(description="Researcher-facing scientific explanation of the index score")
