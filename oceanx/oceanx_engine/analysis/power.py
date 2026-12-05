"""
Prospective statistical power and minimum-detectable-effect analysis.

DIAGNOSTIC ONLY
===============
This module quantifies how often OceanX's *existing* Schuirmann TOST decision
would reach each outcome under a stated true trend difference. It is a
prospective power audit, not an inference engine. It:

* never mutates a stability verdict, an experiment result, ``PROT``, ``alpha``,
  or any scientific threshold;
* never re-implements the TOST decision or the classification precedence: those
  are always delegated to
  :func:`oceanx.oceanx_engine.analysis.stability.compute_tost_equivalence` and
  :func:`oceanx.oceanx_engine.analysis.stability.classify_finding_stability`;
* never treats ``INCONCLUSIVE`` as ``STABLE`` or ``UNSTABLE``.

Evidence classes (never merged without an explicit label)
--------------------------------------------------------
``REAL_DATA_ESTIMATE``
    An uncertainty (standard error) taken from an actually executed production
    comparison (e.g. the stored Phase 7.3 ``se_delta``).

``SYNTHETIC_POWER_ESTIMATE``
    A Monte-Carlo power estimate from an explicit synthetic DGP, or from a
    synthetic Gaussian sampling model for the difference, driven through the
    production TOST / classification functions.

``THEORETICAL_APPROXIMATION``
    The closed-form normal sampling model that is algebraically equivalent to
    the production TOST rule when ``df is None``.

The closed form is::

    power(delta) = Phi((PROT - delta)/SE - z) - Phi((-PROT - delta)/SE + z)

with ``z = Phi^-1(1 - alpha)``. It is the exact probability that the 90%
two-sided interval ``delta +/- z*SE`` lies strictly inside ``[-PROT, +PROT]``.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Literal, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from scipy import stats
from scipy.signal import lfilter

from oceanx.oceanx_engine.analysis.bootstrap import InsufficientSupportError
from oceanx.oceanx_engine.analysis.contracts import StabilityStatus
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_NOISE_FLOOR,
    DEFAULT_PROT_THRESHOLD,
    DEFAULT_REVERSAL_MIN_DELTA,
    classify_finding_stability,
    compute_tost_equivalence,
)

logger = logging.getLogger(__name__)

POWER_ANALYSIS_VERSION: str = "1.0.0"
POWER_ANALYSIS_METHOD_ID: str = "OCEANX-PROSPECTIVE-TOST-POWER-AUDIT"

EVIDENCE_REAL_DATA_ESTIMATE: str = "REAL_DATA_ESTIMATE"
EVIDENCE_SYNTHETIC_POWER_ESTIMATE: str = "SYNTHETIC_POWER_ESTIMATE"
EVIDENCE_THEORETICAL_APPROXIMATION: str = "THEORETICAL_APPROXIMATION"

EVIDENCE_CLASSES: Tuple[str, ...] = (
    EVIDENCE_REAL_DATA_ESTIMATE,
    EVIDENCE_SYNTHETIC_POWER_ESTIMATE,
    EVIDENCE_THEORETICAL_APPROXIMATION,
)

DEFAULT_ALPHA: float = 0.05
DEFAULT_POWER_TARGET: float = 0.80

#: Scientifically interpretable effect-size grid required by the mission.
DEFAULT_DELTA_GRID: Tuple[float, ...] = (
    0.000,
    0.002,
    0.004,
    0.005,
    0.006,
    0.008,
    0.0090,
    0.0095,
    0.0099,
    0.0100,
    0.0101,
    0.0105,
    0.0110,
    0.0120,
    0.0150,
    0.0200,
    0.0500,
)

COMPARISON_KINDS: Tuple[str, ...] = ("same_cadence", "cross_cadence")
CADENCES: Tuple[str, ...] = ("daily", "weekly", "monthly")


# ---------------------------------------------------------------------------
# Result contracts
# ---------------------------------------------------------------------------


class PowerGridPoint(BaseModel):
    """Power/diagnostics for one true trend difference on the grid."""

    true_delta_c_per_year: float = Field(description="True trend difference (Alternative - Baseline)")
    true_delta_class: str = Field(
        description="inside_corridor / near_boundary / outside_corridor / at_boundary"
    )

    equivalence_power_theoretical: float = Field(
        description="Closed-form TOST equivalence power (THEORETICAL_APPROXIMATION)"
    )
    equivalence_power_theoretical_evidence_class: str = Field(
        default=EVIDENCE_THEORETICAL_APPROXIMATION,
        description="Evidence class of the closed-form value",
    )
    equivalence_power_mc: Optional[float] = Field(
        default=None, description="Monte-Carlo TOST equivalence power (SYNTHETIC_POWER_ESTIMATE)"
    )
    equivalence_power_mc_evidence_class: Optional[str] = Field(
        default=None, description="Evidence class of the Monte-Carlo power value"
    )
    equivalence_power_mc_ci: Optional[Tuple[float, float]] = Field(
        default=None, description="Wilson 95% interval for the Monte-Carlo power"
    )
    equivalence_power_mc_mcse: Optional[float] = Field(
        default=None, description="Binomial Monte-Carlo standard error of the power estimate"
    )

    detection_power_theoretical: float = Field(
        description="Conventional two-sided difference-detection power (THEORETICAL_APPROXIMATION)"
    )

    p_stable: float = Field(description="Theoretical P(STABLE)")
    p_unstable: float = Field(description="Theoretical P(UNSTABLE)")
    p_inconclusive: float = Field(description="Theoretical P(INCONCLUSIVE)")
    p_false_stable: Optional[float] = Field(
        default=None,
        description="P(STABLE | true |delta| > PROT): false stability declaration",
    )
    p_false_unstable: Optional[float] = Field(
        default=None,
        description="P(UNSTABLE | true |delta| <= PROT): false non-equivalence declaration",
    )
    assumptions: str = Field(description="Assumptions specific to this grid point")


class CadencePowerProfile(BaseModel):
    """Prospective power profile for one representation comparison design."""

    cadence_id: str = Field(description="Cadence / representation identifier")
    representation_id: str = Field(description="Alternative representation identifier")
    comparison_kind: Literal["same_cadence", "cross_cadence"] = Field(
        description="Whether the comparison has contemporaneous calendar pairing"
    )
    n_baseline: Optional[int] = Field(default=None)
    n_alternative: Optional[int] = Field(default=None)

    dataset_identity: str = Field(description="Dataset identity")
    analysis_period: str = Field(description="Inclusive analysis period")
    representation_configuration: str = Field(description="Human-readable representation contrast")
    estimand: str = Field(description="The estimand actually tested")
    statistical_method: str = Field(description="Inference method actually used")
    prot_threshold: float = Field(description="PROT corridor half-width (C/year)")
    alpha: float = Field(description="One-sided TOST significance level")

    observed_delta_c_per_year: Optional[float] = Field(
        default=None, description="Delta estimated on the real data, when available"
    )
    observed_standard_error: float = Field(
        description="Standard error of the difference used by the production TOST"
    )
    standard_error_method: str = Field(
        description="'independent' / 'paired' / 'method_b' / 'upper_bound' / 'hac_independent'"
    )
    uncertainty_source_class: str = Field(description="Evidence class of the standard error")

    power_target: float = Field(description="Target power used for the minimum detectable effect")
    minimum_detectable_equivalence_delta: Optional[float] = Field(
        default=None,
        description=(
            "Largest |true delta| that can be declared equivalent at the target power. "
            "None when equivalence is unreachable even at delta = 0."
        ),
    )
    minimum_detectable_difference: float = Field(
        description="Smallest |true delta| detectable as a significant difference at the target power"
    )
    equivalence_power_at_zero: float = Field(
        description="Theoretical TOST equivalence power when the true difference is zero"
    )

    grid: List[PowerGridPoint] = Field(description="Power table across true differences")

    simulation_seed: Optional[int] = Field(default=None)
    n_repetitions: Optional[int] = Field(
        default=None, description="Monte-Carlo repetitions used for SYNTHETIC power values"
    )

    assumptions: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump(mode="json")


class PowerAnalysisResult(BaseModel):
    """Machine-readable container for a full prospective power audit."""

    method_id: str = Field(default=POWER_ANALYSIS_METHOD_ID)
    method_version: str = Field(default=POWER_ANALYSIS_VERSION)
    dataset_identity: str
    analysis_period: str
    prot_threshold: float
    alpha: float
    power_target: float
    evidence_classes: Dict[str, str] = Field(
        default_factory=lambda: {
            "REAL_DATA_ESTIMATE": "Standard error taken from an executed production comparison",
            "SYNTHETIC_POWER_ESTIMATE": "Monte-Carlo power under an explicit synthetic DGP",
            "THEORETICAL_APPROXIMATION": "Closed-form normal sampling model of the production TOST",
        }
    )
    profiles: List[CadencePowerProfile] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump(mode="json")


# ---------------------------------------------------------------------------
# Closed-form power algebra
# ---------------------------------------------------------------------------


def _coerce_finite(value: Any) -> Optional[float]:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def tost_equivalence_power(
    delta: float,
    se: float,
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
    alpha: float = DEFAULT_ALPHA,
) -> float:
    """
    Exact TOST equivalence power under a normal sampling model for ``delta_hat``.

    ``power(delta) = Phi((PROT - delta)/SE - z) - Phi((-PROT - delta)/SE + z)``.

    Returns 0.0 for invalid or non-finite inputs, or when ``SE`` is not strictly
    positive. A zero value here means "no probability of declaring equivalence",
    which is the fail-closed interpretation.
    """
    d = _coerce_finite(delta)
    s = _coerce_finite(se)
    prot_raw = _coerce_finite(prot_threshold)
    prot = abs(prot_raw) if prot_raw is not None else None
    a = _coerce_finite(alpha)

    if d is None or s is None or prot is None or a is None:
        return 0.0
    if s <= 0.0 or prot <= 0.0 or not (0.0 < a < 1.0):
        return 0.0

    z = float(stats.norm.ppf(1.0 - a))
    upper = float(stats.norm.cdf((prot - d) / s - z))
    lower = float(stats.norm.cdf((-prot - d) / s + z))
    power = upper - lower
    if not math.isfinite(power):
        return 0.0
    return float(min(1.0, max(0.0, power)))


def tost_detection_power(
    delta: float,
    se: float,
    alpha: float = DEFAULT_ALPHA,
) -> float:
    """
    Conventional two-sided power to detect a non-zero trend difference.

    This is *not* equivalence power. It is ``P(reject H0: delta = 0)`` for a
    two-sided normal test, i.e. ``P(|delta_hat| > z_{1-alpha/2} * SE)``.
    """
    d = _coerce_finite(delta)
    s = _coerce_finite(se)
    a = _coerce_finite(alpha)
    if d is None or s is None or a is None or s <= 0.0 or not (0.0 < a < 1.0):
        return 0.0
    crit = float(stats.norm.ppf(1.0 - a / 2.0)) * s
    power = float(stats.norm.sf(crit, loc=d, scale=s) + stats.norm.cdf(-crit, loc=d, scale=s))
    if not math.isfinite(power):
        return 0.0
    return float(min(1.0, max(0.0, power)))


def minimum_detectable_difference(
    se: float,
    alpha: float = DEFAULT_ALPHA,
    power_target: float = DEFAULT_POWER_TARGET,
) -> float:
    """
    Smallest ``|delta|`` whose conventional two-sided detection power reaches
    ``power_target``. Closed form: ``(z_{1-alpha/2} + z_target) * SE`` for the
    equal-tail normal approximation; refined by bisection for exactness.
    """
    s = _coerce_finite(se)
    a = _coerce_finite(alpha)
    target = _coerce_finite(power_target)
    if s is None or a is None or target is None or s <= 0.0 or not (0.0 < a < 1.0):
        raise ValueError("minimum_detectable_difference requires finite se > 0 and alpha in (0, 1).")
    if not (0.0 < target < 1.0):
        raise ValueError("power_target must lie strictly between 0 and 1.")

    lo, hi = 0.0, max(1e-12, 20.0 * s)
    # Expand the bracket until detection power exceeds the target.
    for _ in range(60):
        if tost_detection_power(hi, s, a) >= target:
            break
        hi *= 2.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if tost_detection_power(mid, s, a) < target:
            lo = mid
        else:
            hi = mid
    return float(0.5 * (lo + hi))


def minimum_detectable_equivalence_delta(
    se: float,
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
    alpha: float = DEFAULT_ALPHA,
    power_target: float = DEFAULT_POWER_TARGET,
) -> Optional[float]:
    """
    Largest ``|true delta|`` for which the TOST equivalence power still reaches
    ``power_target``.

    Returns ``None`` when even ``delta = 0`` cannot reach the target, i.e. when
    the design cannot establish equivalence anywhere inside the corridor.
    """
    s = _coerce_finite(se)
    prot = _coerce_finite(prot_threshold)
    a = _coerce_finite(alpha)
    target = _coerce_finite(power_target)
    if s is None or prot is None or a is None or target is None:
        raise ValueError("minimum_detectable_equivalence_delta requires finite inputs.")
    if s <= 0.0 or prot <= 0.0 or not (0.0 < a < 1.0) or not (0.0 < target < 1.0):
        raise ValueError("se and prot_threshold must be positive; alpha and power_target in (0, 1).")

    if tost_equivalence_power(0.0, s, prot, a) < target:
        return None

    lo, hi = 0.0, prot
    if tost_equivalence_power(hi, s, prot, a) >= target:
        return float(hi)
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if tost_equivalence_power(mid, s, prot, a) >= target:
            lo = mid
        else:
            hi = mid
    return float(0.5 * (lo + hi))


def wilson_score_interval(
    successes: int,
    n: int,
    z: float = 1.959963984540054,
) -> Tuple[float, float]:
    """Wilson score interval for a binomial proportion."""
    if n <= 0:
        return (float("nan"), float("nan"))
    p = successes / float(n)
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt(max(0.0, p * (1.0 - p) / n + z * z / (4.0 * n * n))) / denom
    return (float(max(0.0, centre - half)), float(min(1.0, centre + half)))


def _delta_class(delta: float, prot: float) -> str:
    ad = abs(delta)
    if abs(ad - prot) <= 1e-12:
        return "at_boundary"
    if ad < prot:
        return "near_boundary" if ad >= 0.8 * prot else "inside_corridor"
    return "near_boundary" if ad <= 1.2 * prot else "outside_corridor"


# ---------------------------------------------------------------------------
# Monte-Carlo power from the synthetic Gaussian sampling model
# ---------------------------------------------------------------------------


def monte_carlo_tost_power(
    delta: float,
    se: float,
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
    alpha: float = DEFAULT_ALPHA,
    n_reps: int = 2000,
    seed: int = 42,
) -> Dict[str, Any]:
    """
    Synthetic power by drawing ``delta_hat ~ N(delta, se)`` and routing every
    draw through the production :func:`compute_tost_equivalence`.

    This is the fast Gaussian sampling model (``SYNTHETIC_POWER_ESTIMATE``). It
    exists to attach Monte-Carlo uncertainty to the closed form; the full-series
    DGP below is the primary synthetic evidence.
    """
    d = _coerce_finite(delta)
    s = _coerce_finite(se)
    prot = _coerce_finite(prot_threshold)
    a = _coerce_finite(alpha)
    if d is None or s is None or prot is None or a is None or s <= 0.0 or prot <= 0.0:
        raise ValueError("monte_carlo_tost_power requires finite delta, se > 0, prot > 0.")
    if not isinstance(n_reps, int) or n_reps < 1:
        raise ValueError("n_reps must be a positive integer.")

    rng = np.random.default_rng(int(seed))
    draws = rng.normal(loc=d, scale=s, size=n_reps)
    successes = 0
    for draw in draws:
        tost = compute_tost_equivalence(
            delta=float(draw),
            se=float(s),
            prot_threshold=float(prot),
            alpha=float(a),
            df=None,
            se_method="power_audit_gaussian_sampling_model",
        )
        if tost.is_equivalent:
            successes += 1

    power = successes / float(n_reps)
    lo, hi = wilson_score_interval(successes, n_reps)
    mcse = math.sqrt(max(0.0, power * (1.0 - power)) / n_reps) if n_reps else float("nan")
    return {
        "power": float(power),
        "ci": (float(lo), float(hi)),
        "mcse": float(mcse),
        "successes": int(successes),
        "n_reps": int(n_reps),
        "seed": int(seed),
        "evidence_class": EVIDENCE_SYNTHETIC_POWER_ESTIMATE,
        "true_delta_c_per_year": float(d),
        "standard_error": float(s),
        "prot_threshold": float(prot),
        "alpha": float(a),
    }


# ---------------------------------------------------------------------------
# Theoretical status probabilities
# ---------------------------------------------------------------------------


def theoretical_status_probabilities(
    delta: float,
    se: float,
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
    alpha: float = DEFAULT_ALPHA,
) -> Dict[str, float]:
    """
    Normal-model probabilities of STABLE / UNSTABLE / INCONCLUSIVE for a given
    true difference, mirroring the production classification precedence.

    ``DIRECTIONAL_REVERSAL`` is not modelled here because it depends on the
    signs of both individual trends, not only on the difference. It is counted
    by :func:`run_production_power_simulation`.
    """
    d = _coerce_finite(delta)
    s = _coerce_finite(se)
    prot_raw = _coerce_finite(prot_threshold)
    prot = abs(prot_raw) if prot_raw is not None else None
    a = _coerce_finite(alpha)
    if d is None or s is None or prot is None or a is None or s <= 0.0 or prot <= 0.0:
        return {
            "p_stable": 0.0,
            "p_unstable": 0.0,
            "p_inconclusive": 1.0,
        }

    p_stable = tost_equivalence_power(d, s, prot, a)

    # UNSTABLE requires |delta_hat| >= PROT *and* a 95% CI excluding zero, i.e.
    # |delta_hat| > z_{1-alpha/2} * SE. The binding threshold is the larger.
    z95 = float(stats.norm.ppf(1.0 - a / 2.0))
    threshold = max(prot, z95 * s)
    p_unstable = float(
        stats.norm.sf(threshold, loc=d, scale=s) + stats.norm.cdf(-threshold, loc=d, scale=s)
    )
    p_inconclusive = 1.0 - p_stable - p_unstable
    return {
        "p_stable": float(min(1.0, max(0.0, p_stable))),
        "p_unstable": float(min(1.0, max(0.0, p_unstable))),
        "p_inconclusive": float(min(1.0, max(0.0, p_inconclusive))),
    }


# ---------------------------------------------------------------------------
# Profile builder
# ---------------------------------------------------------------------------


def build_power_grid(
    se: float,
    deltas: Sequence[float] = DEFAULT_DELTA_GRID,
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
    alpha: float = DEFAULT_ALPHA,
    mc_reps: int = 2000,
    seed: int = 42,
) -> List[PowerGridPoint]:
    """Build the per-delta power table, using the production TOST for the MC path."""
    s = _coerce_finite(se)
    prot = _coerce_finite(prot_threshold)
    if s is None or s <= 0.0 or prot is None or prot <= 0.0:
        raise ValueError("build_power_grid requires finite se > 0 and prot_threshold > 0.")

    points: List[PowerGridPoint] = []
    for index, delta in enumerate(deltas):
        d = float(delta)
        theoretical = tost_equivalence_power(d, s, prot, alpha)
        detection = tost_detection_power(d, s, alpha)
        probs = theoretical_status_probabilities(d, s, prot, alpha)

        mc_power: Optional[float] = None
        mc_ci: Optional[Tuple[float, float]] = None
        mc_mcse: Optional[float] = None
        mc_evidence: Optional[str] = None
        if mc_reps and mc_reps > 0:
            mc = monte_carlo_tost_power(
                d, s, prot, alpha, n_reps=int(mc_reps), seed=int(seed) + index
            )
            mc_power = mc["power"]
            mc_ci = mc["ci"]
            mc_mcse = mc["mcse"]
            mc_evidence = EVIDENCE_SYNTHETIC_POWER_ESTIMATE

        ad = abs(d)
        points.append(
            PowerGridPoint(
                true_delta_c_per_year=d,
                true_delta_class=_delta_class(d, prot),
                equivalence_power_theoretical=theoretical,
                equivalence_power_mc=mc_power,
                equivalence_power_mc_evidence_class=mc_evidence,
                equivalence_power_mc_ci=mc_ci,
                equivalence_power_mc_mcse=mc_mcse,
                detection_power_theoretical=detection,
                p_stable=probs["p_stable"],
                p_unstable=probs["p_unstable"],
                p_inconclusive=probs["p_inconclusive"],
                p_false_stable=theoretical if ad > prot else None,
                p_false_unstable=probs["p_unstable"] if ad <= prot else None,
                assumptions=(
                    "Gaussian sampling model delta_hat ~ N(delta, SE) with SE treated as known; "
                    "TOST normal quantiles (df=None), alpha=0.05, PROT=+/-0.010 C/yr."
                ),
            )
        )
    return points


def build_cadence_profile(
    cadence_id: str,
    representation_id: str,
    standard_error: float,
    comparison_kind: Literal["same_cadence", "cross_cadence"],
    standard_error_method: str,
    uncertainty_source_class: str = EVIDENCE_REAL_DATA_ESTIMATE,
    observed_delta: Optional[float] = None,
    n_baseline: Optional[int] = None,
    n_alternative: Optional[int] = None,
    dataset_identity: str = "NOAA OISST v2.1 (AVHRR-only), Bay of Bengal",
    analysis_period: str = "2021-01-01 to 2025-12-31",
    representation_configuration: str = "",
    estimand: str = "Delta_beta = beta_alt - beta_baseline (C/year)",
    statistical_method: str = "Schuirmann TOST with production uncertainty routing",
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
    alpha: float = DEFAULT_ALPHA,
    power_target: float = DEFAULT_POWER_TARGET,
    deltas: Sequence[float] = DEFAULT_DELTA_GRID,
    mc_reps: int = 2000,
    seed: int = 42,
    assumptions: Optional[Iterable[str]] = None,
    limitations: Optional[Iterable[str]] = None,
) -> CadencePowerProfile:
    """Assemble a complete, labelled power profile for one comparison design."""
    if uncertainty_source_class not in EVIDENCE_CLASSES:
        raise ValueError(f"Unknown uncertainty_source_class: {uncertainty_source_class!r}")

    se = float(standard_error)
    grid = build_power_grid(
        se=se,
        deltas=deltas,
        prot_threshold=prot_threshold,
        alpha=alpha,
        mc_reps=mc_reps,
        seed=seed,
    )

    base_assumptions = [
        "Difference estimator is approximately normal with the stated standard error treated as known.",
        "TOST uses normal quantiles (df=None) and one-sided alpha=0.05 per test.",
        "PROT is frozen at +/-0.010 C/year; power analysis never relaxes it.",
    ]
    base_limitations = [
        "Power is diagnostic evidence only; it never changes a stability verdict.",
        "INCONCLUSIVE is neither STABLE nor UNSTABLE and is reported separately.",
    ]

    return CadencePowerProfile(
        cadence_id=cadence_id,
        representation_id=representation_id,
        comparison_kind=comparison_kind,
        n_baseline=n_baseline,
        n_alternative=n_alternative,
        dataset_identity=dataset_identity,
        analysis_period=analysis_period,
        representation_configuration=representation_configuration,
        estimand=estimand,
        statistical_method=statistical_method,
        prot_threshold=float(prot_threshold),
        alpha=float(alpha),
        observed_delta_c_per_year=observed_delta,
        observed_standard_error=se,
        standard_error_method=standard_error_method,
        uncertainty_source_class=uncertainty_source_class,
        power_target=float(power_target),
        minimum_detectable_equivalence_delta=minimum_detectable_equivalence_delta(
            se, prot_threshold, alpha, power_target
        ),
        minimum_detectable_difference=minimum_detectable_difference(se, alpha, power_target),
        equivalence_power_at_zero=tost_equivalence_power(0.0, se, prot_threshold, alpha),
        grid=grid,
        simulation_seed=int(seed),
        n_repetitions=int(mc_reps),
        assumptions=base_assumptions + list(assumptions or []),
        limitations=base_limitations + list(limitations or []),
    )


# ---------------------------------------------------------------------------
# Synthetic full-series DGP driven through the production pipeline
# ---------------------------------------------------------------------------


@dataclass
class HarmonicSeriesSpec:
    """Explicit synthetic DGP for a regional SST series (SYNTHETIC)."""

    n_days: int = 1826
    start: str = "2021-01-01"
    intercept_c: float = 28.0
    trend_c_per_year: float = 0.0
    seasonal_amplitude_c: float = 0.72
    seasonal_phase_rad: float = 2.8356121154859815
    ar1_phi: float = 0.0
    innovation_sigma_c: float = 0.35
    burn_in_days: int = 200
    missing_mode: Literal["none", "random", "episodic", "monsoon"] = "none"
    missing_fraction: float = 0.0


def simulate_harmonic_series(
    spec: HarmonicSeriesSpec,
    seed: int,
) -> Tuple[np.ndarray, pd.DatetimeIndex]:
    """
    Generate one synthetic daily regional SST series.

    ``y_t = intercept + trend * t_years + A cos(2*pi*t_years + phase) + AR(1)``

    The annual harmonic and AR(1) disturbance mirror Model A and the
    dependence-sensitive benchmark DGP. All output is SYNTHETIC.
    """
    if spec.n_days < 2:
        raise ValueError("n_days must be at least 2.")
    if not (0.0 <= spec.ar1_phi < 1.0):
        raise ValueError("ar1_phi must lie in [0, 1).")
    if spec.innovation_sigma_c < 0:
        raise ValueError("innovation_sigma_c must be non-negative.")

    rng = np.random.default_rng(int(seed))
    total = int(spec.n_days) + int(spec.burn_in_days)
    innovations = rng.normal(0.0, float(spec.innovation_sigma_c), size=total)
    if spec.ar1_phi > 0.0:
        noise = lfilter([1.0], [1.0, -float(spec.ar1_phi)], innovations)
    else:
        noise = innovations
    noise = noise[int(spec.burn_in_days):]

    index = pd.date_range(spec.start, periods=int(spec.n_days), freq="D")
    t_years = (index - index[0]).days.to_numpy(dtype=np.float64) / 365.25
    seasonal = float(spec.seasonal_amplitude_c) * np.cos(2.0 * np.pi * t_years + float(spec.seasonal_phase_rad))
    values = float(spec.intercept_c) + float(spec.trend_c_per_year) * t_years + seasonal + noise

    if spec.missing_mode != "none" and spec.missing_fraction > 0.0:
        values = _apply_missingness(values, index, spec.missing_mode, spec.missing_fraction, rng)
    return values, index


def _apply_missingness(
    values: np.ndarray,
    index: pd.DatetimeIndex,
    mode: str,
    fraction: float,
    rng: np.random.Generator,
) -> np.ndarray:
    out = np.asarray(values, dtype=np.float64).copy()
    n = len(out)
    if not (0.0 < fraction < 1.0):
        return out
    if mode == "random":
        mask = rng.random(n) < fraction
        out[mask] = np.nan
        return out
    if mode == "episodic":
        target = int(round(fraction * n))
        removed = 0
        while removed < target:
            block = int(rng.integers(3, max(4, n // 40)))
            start = int(rng.integers(0, max(1, n - block)))
            out[start:start + block] = np.nan
            removed += block
        return out
    if mode == "monsoon":
        months = index.month.to_numpy()
        mask = np.isin(months, (6, 7, 8, 9)) & (rng.random(n) < fraction)
        out[mask] = np.nan
        return out
    raise ValueError(f"Unknown missing_mode: {mode!r}")


def aggregate_series_to_cadence(
    values: np.ndarray,
    timestamps: pd.DatetimeIndex,
    cadence: Literal["daily", "weekly", "monthly"],
    min_valid_frac: float = 0.5,
) -> Tuple[np.ndarray, pd.DatetimeIndex]:
    """
    Aggregate a daily series to the production weekly/monthly cadence using the
    same binning conventions as ``preprocessing.temporal.aggregate_temporal_resolution``:
    ISO week ``W-MON`` (left-closed, left-labelled) and calendar month ``MS``.

    Bins whose valid fraction falls below ``min_valid_frac`` become ``NaN``
    (never zero-filled, never interpolated).
    """
    if cadence == "daily":
        return np.asarray(values, dtype=np.float64), pd.DatetimeIndex(timestamps)
    if cadence not in ("weekly", "monthly"):
        raise ValueError(f"Unsupported cadence: {cadence!r}")
    if not (0.0 < min_valid_frac <= 1.0):
        raise ValueError("min_valid_frac must lie in (0, 1].")

    series = pd.Series(np.asarray(values, dtype=np.float64), index=pd.DatetimeIndex(timestamps))
    rule = "W-MON" if cadence == "weekly" else "MS"
    grouped = series.resample(rule, closed="left", label="left")
    mean = grouped.mean()
    valid = grouped.count()
    size = grouped.size()
    threshold = np.ceil(float(min_valid_frac) * size.astype(np.float64))
    keep = valid.astype(np.float64) >= threshold
    mean = mean.where(keep)
    return mean.to_numpy(dtype=np.float64), pd.DatetimeIndex(mean.index)


@dataclass
class ProductionPowerSpec:
    """Configuration for the full-series synthetic power simulation (SYNTHETIC)."""

    cadence: Literal["daily", "weekly", "monthly"] = "weekly"
    comparison_kind: Literal["same_cadence", "cross_cadence"] = "cross_cadence"
    representation_id: str = "REP_1"
    base_spec: HarmonicSeriesSpec = field(default_factory=HarmonicSeriesSpec)
    representation_noise_sigma_c: float = 0.0
    pairing: Literal["shared_source", "independent_source"] = "shared_source"
    n_reps: int = 200
    bootstrap_replications: int = 100
    seed: int = 42
    n_baseline: Optional[int] = None
    n_alternative: Optional[int] = None


def _build_comparison_series(
    spec: ProductionPowerSpec,
    delta: float,
    rep_seed: int,
) -> Tuple[np.ndarray, pd.DatetimeIndex, np.ndarray, pd.DatetimeIndex]:
    """Construct baseline and alternative series for one synthetic realization."""
    base_vals, base_index = simulate_harmonic_series(spec.base_spec, seed=rep_seed)
    t_years = (base_index - base_index[0]).days.to_numpy(dtype=np.float64) / 365.25
    ramp = float(delta) * t_years

    if spec.comparison_kind == "same_cadence":
        # Spatial coarsening: both series are daily; the alternative adds a small
        # representation-specific perturbation on top of the true difference.
        if spec.representation_noise_sigma_c > 0.0:
            pert_spec = HarmonicSeriesSpec(
                n_days=spec.base_spec.n_days,
                start=spec.base_spec.start,
                intercept_c=0.0,
                trend_c_per_year=0.0,
                seasonal_amplitude_c=0.0,
                seasonal_phase_rad=0.0,
                ar1_phi=spec.base_spec.ar1_phi,
                innovation_sigma_c=spec.representation_noise_sigma_c,
                burn_in_days=spec.base_spec.burn_in_days,
            )
            perturbation, _ = simulate_harmonic_series(pert_spec, seed=rep_seed + 7919)
        else:
            perturbation = np.zeros_like(base_vals)
        alt_daily = base_vals + ramp + perturbation
        return base_vals, base_index, alt_daily, base_index

    # Cross-cadence: the alternative is a temporal aggregation of the underlying
    # daily process, exactly as REP_1/REP_2 are built from the daily field.
    if spec.pairing == "shared_source":
        alt_daily = base_vals + ramp
    else:
        alt_spec = HarmonicSeriesSpec(
            n_days=spec.base_spec.n_days,
            start=spec.base_spec.start,
            intercept_c=spec.base_spec.intercept_c,
            trend_c_per_year=spec.base_spec.trend_c_per_year + float(delta),
            seasonal_amplitude_c=spec.base_spec.seasonal_amplitude_c,
            seasonal_phase_rad=spec.base_spec.seasonal_phase_rad,
            ar1_phi=spec.base_spec.ar1_phi,
            innovation_sigma_c=spec.base_spec.innovation_sigma_c,
            burn_in_days=spec.base_spec.burn_in_days,
            missing_mode=spec.base_spec.missing_mode,
            missing_fraction=spec.base_spec.missing_fraction,
        )
        alt_daily, _ = simulate_harmonic_series(alt_spec, seed=rep_seed + 104729)

    alt_vals, alt_index = aggregate_series_to_cadence(alt_daily, base_index, spec.cadence)
    return base_vals, base_index, alt_vals, alt_index


def run_production_power_simulation(
    spec: ProductionPowerSpec,
    deltas: Sequence[float] = (0.0, 0.002, 0.005, 0.008, 0.010, 0.015, 0.050),
) -> Dict[str, Any]:
    """
    Full-series synthetic power simulation that drives the *actual* production
    inference path for every realization:

    ``simulate -> compute_paired_trend_inference -> classify_finding_stability``.

    Returns per-delta decision frequencies for STABLE, UNSTABLE, INCONCLUSIVE,
    DIRECTIONAL_REVERSAL and INVALID, plus the mean standard error actually used.
    All output is ``SYNTHETIC_POWER_ESTIMATE``.
    """
    if spec.cadence not in CADENCES:
        raise ValueError(f"Unsupported cadence: {spec.cadence!r}")
    if spec.comparison_kind not in COMPARISON_KINDS:
        raise ValueError(f"Unsupported comparison_kind: {spec.comparison_kind!r}")
    if spec.n_reps < 1:
        raise ValueError("n_reps must be positive.")

    se_choice = "independent" if spec.comparison_kind == "cross_cadence" else "auto"
    results: List[Dict[str, Any]] = []

    for delta_index, delta in enumerate(deltas):
        counts = {status.value: 0 for status in StabilityStatus}
        standard_errors: List[float] = []
        deltas_hat: List[float] = []
        paired_ses: List[float] = []
        independent_ses: List[float] = []
        covariances: List[float] = []
        correlations: List[float] = []
        failures = 0

        for rep in range(int(spec.n_reps)):
            rep_seed = int(spec.seed) + delta_index * 100_003 + rep * 17 + 1
            try:
                base_vals, base_index, alt_vals, alt_index = _build_comparison_series(
                    spec, float(delta), rep_seed
                )
                paired = compute_paired_trend_inference(
                    base_vals,
                    base_index,
                    alt_vals,
                    alt_index,
                    baseline_id="REP_0",
                    alternative_id=spec.representation_id,
                    n_replications=int(spec.bootstrap_replications),
                    random_seed=rep_seed,
                )
                classification = classify_finding_stability(
                    paired,
                    prot_threshold=DEFAULT_PROT_THRESHOLD,
                    alpha=DEFAULT_ALPHA,
                    se_choice=se_choice,
                    noise_floor=DEFAULT_NOISE_FLOOR,
                    min_reversal_delta=DEFAULT_REVERSAL_MIN_DELTA,
                )
            except (InsufficientSupportError, ValueError, RuntimeError) as exc:
                failures += 1
                logger.debug("Synthetic realization failed (delta=%s, rep=%s): %s", delta, rep, exc)
                continue

            counts[classification.status.value] += 1
            tost = classification.tost_result
            if tost is not None and math.isfinite(float(tost.se)):
                standard_errors.append(float(tost.se))
            deltas_hat.append(float(classification.delta_trend))
            paired_ses.append(float(paired.paired_se))
            independent_ses.append(float(paired.independent_se_diff))
            covariances.append(float(paired.covariance))
            correlations.append(float(paired.correlation))

        n_valid = int(spec.n_reps) - failures
        denominator = n_valid if n_valid > 0 else 1
        results.append(
            {
                "true_delta_c_per_year": float(delta),
                "n_reps": int(spec.n_reps),
                "n_valid": int(n_valid),
                "n_failed": int(failures),
                "p_stable": counts[StabilityStatus.STABLE.value] / denominator,
                "p_unstable": counts[StabilityStatus.UNSTABLE.value] / denominator,
                "p_inconclusive": counts[StabilityStatus.INCONCLUSIVE.value] / denominator,
                "p_directional_reversal": counts[StabilityStatus.DIRECTIONAL_REVERSAL.value] / denominator,
                "p_invalid": counts[StabilityStatus.INVALID.value] / denominator,
                "mean_standard_error": float(np.mean(standard_errors)) if standard_errors else float("nan"),
                "mean_paired_se": float(np.mean(paired_ses)) if paired_ses else float("nan"),
                "mean_independent_se_diff": float(np.mean(independent_ses)) if independent_ses else float("nan"),
                "mean_covariance": float(np.mean(covariances)) if covariances else float("nan"),
                "mean_correlation": float(np.mean(correlations)) if correlations else float("nan"),
                "mean_delta_hat": float(np.mean(deltas_hat)) if deltas_hat else float("nan"),
                "standard_error_method": se_choice,
                "evidence_class": EVIDENCE_SYNTHETIC_POWER_ESTIMATE,
            }
        )

    return {
        "method_id": POWER_ANALYSIS_METHOD_ID,
        "method_version": POWER_ANALYSIS_VERSION,
        "evidence_class": EVIDENCE_SYNTHETIC_POWER_ESTIMATE,
        "dgp": {
            "cadence": spec.cadence,
            "comparison_kind": spec.comparison_kind,
            "representation_id": spec.representation_id,
            "pairing": spec.pairing,
            "base_spec": {
                "n_days": spec.base_spec.n_days,
                "start": spec.base_spec.start,
                "intercept_c": spec.base_spec.intercept_c,
                "trend_c_per_year": spec.base_spec.trend_c_per_year,
                "seasonal_amplitude_c": spec.base_spec.seasonal_amplitude_c,
                "seasonal_phase_rad": spec.base_spec.seasonal_phase_rad,
                "ar1_phi": spec.base_spec.ar1_phi,
                "innovation_sigma_c": spec.base_spec.innovation_sigma_c,
                "missing_mode": spec.base_spec.missing_mode,
                "missing_fraction": spec.base_spec.missing_fraction,
            },
            "representation_noise_sigma_c": spec.representation_noise_sigma_c,
        },
        "seed": int(spec.seed),
        "n_reps": int(spec.n_reps),
        "bootstrap_replications": int(spec.bootstrap_replications),
        "results": results,
        "limitations": [
            "Synthetic DGP; never oceanographic evidence.",
            "The production paired-inference and classification functions are used unchanged.",
        ],
    }


__all__ = [
    "POWER_ANALYSIS_METHOD_ID",
    "POWER_ANALYSIS_VERSION",
    "EVIDENCE_REAL_DATA_ESTIMATE",
    "EVIDENCE_SYNTHETIC_POWER_ESTIMATE",
    "EVIDENCE_THEORETICAL_APPROXIMATION",
    "EVIDENCE_CLASSES",
    "DEFAULT_DELTA_GRID",
    "DEFAULT_POWER_TARGET",
    "PowerGridPoint",
    "CadencePowerProfile",
    "PowerAnalysisResult",
    "tost_equivalence_power",
    "tost_detection_power",
    "minimum_detectable_difference",
    "minimum_detectable_equivalence_delta",
    "wilson_score_interval",
    "monte_carlo_tost_power",
    "theoretical_status_probabilities",
    "build_power_grid",
    "build_cadence_profile",
    "HarmonicSeriesSpec",
    "simulate_harmonic_series",
    "aggregate_series_to_cadence",
    "ProductionPowerSpec",
    "run_production_power_simulation",
]
