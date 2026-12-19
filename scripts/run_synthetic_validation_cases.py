"""
Synthetic validation Cases A, B and C (SYNTHETIC DATA ONLY).

Runs the cases pre-registered in docs/FINAL_SPRINT/SYNTHETIC_VALIDATION_REPORT.md
(Part 1, commit 43e6a35) through unmodified production functions:

  A       known stable finding
  B       finding that depends on one source (the harness, not OceanX, merges sources)
  C       instability that appears only when two changes occur together
  engine  Case A, seed 0, through ControlledInvestigationEngine with a temporary database

Extra scenarios, registered later in Part 4 of the same report:

  weakened, reversed   the trend differs inside a subdomain
  missing              the observed trend is biased by data that go missing over time

Every per-seed record is written to docs/evidence/synthetic_validation/. Gridded
fields are never saved. Results are synthetic and are not real-world validation.

Usage:
  python scripts/run_synthetic_validation_cases.py --case all --seeds 20 --workers 4
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import logging
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import numpy as np
import pandas as pd
from scipy.signal import lfilter
import xarray as xr

from oceanx.benchmarks.scenarios import _base_evidence_config
from oceanx.oceanx_engine.analysis.attribution import compute_multidimensional_attribution
from oceanx.oceanx_engine.analysis.bootstrap import run_moving_block_bootstrap
from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.analysis.power import (
    HarmonicSeriesSpec,
    simulate_harmonic_series,
    wilson_score_interval,
)
from oceanx.oceanx_engine.analysis.regional import compute_regional_sst_series
from oceanx.oceanx_engine.analysis.rsi import compute_rsi
from oceanx.oceanx_engine.analysis.stability import classify_finding_stability
from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    EvidenceConfigSpec,
    SamplingRepresentationSpec,
)
from oceanx.oceanx_engine.ingestion.sources_contracts import (
    DepthRange,
    DepthScope,
    ObservationGeometry,
    QCAccounting,
    SourceDatasetRecord,
    SourceProvenanceRecord,
    SourceSystem,
    SourceVariableSpec,
    TemporalExtentSummary,
)
from oceanx.oceanx_engine.orchestration.investigation_contracts import (
    AlternativeRunRecord,
    BaselineFindingRecord,
    InvestigationRunOutcome,
)
from oceanx.oceanx_engine.orchestration.runner import derive_deterministic_seed
from oceanx.oceanx_engine.representation.generators.composition import SourceCompositionGenerator
from oceanx.oceanx_engine.representation.generators.protocol import materialize_gridded_configuration
from oceanx.oceanx_engine.stability.attribution import InstabilityAttributionEngine
from oceanx.oceanx_engine.stability.comparator import FindingComparisonEngine
from oceanx.oceanx_engine.stability.normalizer import (
    normalize_alternative_run,
    normalize_baseline_finding,
)

OUT_DIR = REPO_ROOT / "docs" / "evidence" / "synthetic_validation"

# Registered settings (Part 1, section 1.1). Do not change after the first run.
SEED_BASE = 20261217
N_DAYS = 1826
START, END = "2021-01-01", "2025-12-31"
N_BOOT = 200
SAMPLING_SEED = 99
BURN_IN = 200
TREND = 0.08
REALISTIC_NOISE = (0.97, 0.5)
QUIET_NOISE = (0.9, 0.05)
CELL_NOISE = (0.9, 0.1)
SOURCE_NOISE = (0.9, 0.05)
S1_DRIFT = 0.24
ALWAYS_RATE = 0.9
BBOX_A = {"lat_min": 6.0, "lat_max": 14.0, "lon_min": 82.0, "lon_max": 88.0}
BBOX_D = {"lat_min": 9.0, "lat_max": 11.0, "lon_min": 84.0, "lon_max": 86.0}
SPARSE_EXTRA, DENSE_EXTRA = 0.48, -0.12
SOURCES = ("S1", "S2", "S3")
FLAGGED = ("UNSTABLE", "DIRECTIONAL_REVERSAL")
CONTEXT = DatasetCapabilityContext(is_synthetic=True)


# ---------------------------------------------------------------------------
# Synthetic data
# ---------------------------------------------------------------------------


def master_seed(index: int) -> int:
    return SEED_BASE + index


def ocean_series(s: int, trend: float, noise: Tuple[float, float]) -> Tuple[np.ndarray, pd.DatetimeIndex]:
    phi, sd = noise
    spec = HarmonicSeriesSpec(
        n_days=N_DAYS,
        start=START,
        trend_c_per_year=trend,
        ar1_phi=phi,
        innovation_sigma_c=sd * float(np.sqrt(1.0 - phi**2)),
        burn_in_days=BURN_IN,
    )
    return simulate_harmonic_series(spec, 10 * s + 1)


def ar1_array(rng: np.random.Generator, shape: Tuple[int, ...], noise: Tuple[float, float]) -> np.ndarray:
    phi, sd = noise
    innov = rng.normal(0.0, sd * np.sqrt(1.0 - phi**2), size=(BURN_IN + shape[0],) + shape[1:])
    return lfilter([1.0], [1.0, -phi], innov, axis=0)[BURN_IN:]


def years(times: pd.DatetimeIndex) -> np.ndarray:
    return (times - times[0]).days.to_numpy(dtype=np.float64) / 365.25


def interaction_layout() -> Tuple[np.ndarray, np.ndarray]:
    """Case C extra-trend map and always-missing mask on the 40 x 40 grid."""
    extra = np.zeros((40, 40))
    missing = np.zeros((40, 40), dtype=bool)
    i0, j0 = 16, 16  # 9N, 84E
    for k in range(4):
        i, j = i0 + 2 * k, j0 + 2 * k
        missing[i : i + 2, j : j + 2] = True
        missing[i, j] = False
        extra[i, j] = SPARSE_EXTRA
        j = j0 + 2 * (3 - k)
        extra[i : i + 2, j : j + 2] = DENSE_EXTRA
    return extra, missing


def gridded_field(
    s: int,
    *,
    interaction: bool = False,
    noise: Optional[Tuple[float, float]] = None,
    trend_map: Optional[np.ndarray] = None,
) -> xr.Dataset:
    ocean, times = ocean_series(s, TREND, noise or REALISTIC_NOISE)
    lats = np.round(np.arange(5.125, 15.0, 0.25), 3)
    lons = np.round(np.arange(80.125, 90.0, 0.25), 3)
    sst = ar1_array(np.random.default_rng(10 * s + 2), (N_DAYS, lats.size, lons.size), CELL_NOISE)
    sst += ocean[:, None, None] - 0.05 * (lats - 10.0)[None, :, None]
    if interaction:
        extra, missing = interaction_layout()
        sst += years(times)[:, None, None] * extra[None]
        sst[:, missing] = np.nan
    if trend_map is not None:
        sst += years(times)[:, None, None] * (trend_map - TREND)[None]
    return xr.Dataset(
        {
            "sst": (("time", "lat", "lon"), sst.astype(np.float32)),
            "geographic_ocean_mask": (("lat", "lon"), np.ones((lats.size, lons.size), dtype=bool)),
        },
        coords={"time": times, "lat": lats.astype(np.float32), "lon": lons.astype(np.float32)},
        attrs={"is_synthetic": 1, "data_source": "Synthetic validation case (deterministic model)"},
    )


def subdomain_trend_map(inside: float) -> np.ndarray:
    """Trend map with `inside` in BBOX_A and a compensating trend outside it."""
    box = np.zeros((40, 40), dtype=bool)
    box[4:36, 8:32] = True
    weight = np.cos(np.deg2rad(np.arange(5.125, 15.0, 0.25)))[:, None] * np.ones((1, 40))
    frac = float(weight[box].sum() / weight.sum())
    return np.where(box, inside, (TREND - frac * inside) / (1.0 - frac))


def growing_gaps_field(s: int) -> xr.Dataset:
    """Missing-data scenario: the warmer southern quarter is observed less and less often."""
    ds = gridded_field(s)
    sst = ds["sst"].values
    sst[:, :10, :] += 0.5
    p_missing = 0.8 * years(pd.DatetimeIndex(ds["time"].values)) / 5.0
    gaps = np.random.default_rng(10 * s + 3).random((N_DAYS, 10, 40)) < p_missing[:, None, None]
    sst[:, :10, :][gaps] = np.nan
    ds["sst"] = (ds["sst"].dims, sst)
    return ds


# ---------------------------------------------------------------------------
# Configurations
# ---------------------------------------------------------------------------


def base_config() -> EvidenceConfigSpec:
    cfg = _base_evidence_config()
    temporal = cfg.representation.temporal.model_copy(update={"end_date": END})
    return cfg.model_copy(
        update={
            "config_id": None,
            "representation": cfg.representation.model_copy(update={"temporal": temporal}),
        }
    )


def variant(
    base: EvidenceConfigSpec,
    role: str,
    *,
    resolution: Optional[float] = None,
    bbox: Optional[Dict[str, float]] = None,
    aggregation: Optional[str] = None,
    sampling: Optional[float] = None,
) -> EvidenceConfigSpec:
    rep = base.representation
    spatial: Dict[str, Any] = {}
    update: Dict[str, Any] = {}
    if resolution is not None:
        spatial.update(grid_resolution_deg=resolution, spatial_aggregation="coarsen_conservative")
    if bbox is not None:
        spatial.update(bounding_box=dict(bbox), spatial_domain_name="Subdomain")
    if spatial:
        update["spatial"] = rep.spatial.model_copy(update=spatial)
    if aggregation is not None:
        update["temporal"] = rep.temporal.model_copy(
            update={"aggregation": aggregation, "sampling_frequency": aggregation}
        )
    if sampling is not None:
        update["sampling"] = SamplingRepresentationSpec(
            mode="controlled_subsample",
            sampling_density=sampling,
            sampling_strategy="stratified_observation",
            sampling_seed=SAMPLING_SEED,
        )
    return base.model_copy(
        update={
            "config_id": None,
            "dimension_role": role,
            "representation": rep.model_copy(update=update),
        }
    )


def case_a_configs(base: EvidenceConfigSpec) -> Dict[str, Tuple[EvidenceConfigSpec, List[str]]]:
    return {
        "REP_1": (variant(base, "temporal_resolution", aggregation="weekly"), ["temporal_resolution"]),
        "REP_2": (variant(base, "temporal_resolution", aggregation="monthly"), ["temporal_resolution"]),
        "REP_3": (variant(base, "spatial_resolution", resolution=0.5), ["spatial_resolution"]),
        "REP_4": (variant(base, "spatial_resolution", resolution=1.0), ["spatial_resolution"]),
        "REP_SAMP_50": (variant(base, "sampling_density", sampling=0.5), ["sampling_density"]),
        "REP_SUBDOMAIN": (variant(base, "spatial_subdomain", bbox=BBOX_A), ["spatial_subdomain"]),
    }


def case_c_configs(base: EvidenceConfigSpec) -> Dict[str, Tuple[EvidenceConfigSpec, List[str]]]:
    return {
        "REP_3": (variant(base, "spatial_resolution", resolution=0.5), ["spatial_resolution"]),
        "REP_SUBDOMAIN": (variant(base, "spatial_subdomain", bbox=BBOX_D), ["spatial_subdomain"]),
        "REP_JOINT": (
            variant(base, "spatial_subdomain", resolution=0.5, bbox=BBOX_D),
            ["spatial_resolution", "spatial_subdomain"],
        ),
    }


def synthetic_source(name: str) -> SourceDatasetRecord:
    var = SourceVariableSpec(
        name="sst", standard_name="sea_surface_temperature", units="degree_Celsius", is_adjusted=False
    )
    return SourceDatasetRecord(
        source_dataset_id=f"synthetic_source_{name}",
        source_system=SourceSystem.NOAA_OISST,
        dataset_label=f"Synthetic source {name}",
        observation_geometry=ObservationGeometry.GRIDDED_2D,
        variables=[var],
        primary_variable=var,
        depth_range=DepthRange(min_depth_m=0.2, max_depth_m=0.2, depth_scope=DepthScope.SATELLITE_SURFACE),
        temporal_extent=TemporalExtentSummary(
            start_utc=f"{START}T00:00:00Z", end_utc=f"{END}T00:00:00Z", unique_dates=N_DAYS
        ),
        qc_accounting=QCAccounting(
            qc_standard="synthetic",
            accepted_qc_flags=["1"],
            total_raw_measurements=N_DAYS,
            accepted_measurements=N_DAYS,
            valid_fraction=1.0,
        ),
        provenance=SourceProvenanceRecord(
            source_system=SourceSystem.NOAA_OISST,
            provider="synthetic",
            dataset_name=f"synthetic_{name}",
            combined_sha256=hashlib.sha256(name.encode()).hexdigest(),
        ),
    )


def source_configs() -> Tuple[EvidenceConfigSpec, Dict[str, EvidenceConfigSpec]]:
    records = [synthetic_source(n) for n in SOURCES]
    gen = SourceCompositionGenerator()
    combined = gen.build_combined_config(base_config(), records)
    loo = gen.generate_leave_one_source_out(base_config(), records)
    return combined, {SOURCES[i]: r.output_config for i, r in enumerate(loo)}


# ---------------------------------------------------------------------------
# Production analysis of a set of series
# ---------------------------------------------------------------------------


class Analysis:
    """One baseline and its alternatives, analysed with production functions."""

    def __init__(self, s: int, base_cfg: EvidenceConfigSpec, y: np.ndarray, times: pd.DatetimeIndex):
        self.s = s
        self.base_cfg = base_cfg
        self.y, self.times = np.asarray(y, dtype=np.float64), times
        self.base = self._single("REP_0", self.y, times, "daily")
        self.alts: Dict[str, Dict[str, Any]] = {}

    def _single(self, rep_id: str, y: np.ndarray, times: pd.DatetimeIndex, cadence: str) -> Dict[str, Any]:
        hac = fit_harmonic_regression_with_hac(y, timestamps=times, cadence=cadence, rep_id=rep_id)
        boot = run_moving_block_bootstrap(
            time_series=y,
            timestamps=times,
            rep_id=rep_id,
            n_replications=N_BOOT,
            random_seed=derive_deterministic_seed(self.s, rep_id),
            evaluate_seasonal_diagnostic=False,
        )
        return {
            "trend": float(hac.trend),
            "hac_se": float(hac.hac_se),
            "hac_p": float(hac.p_value),
            "boot_se": float(boot.trend_boot_se),
            "boot_ci95": [float(boot.trend_ci_95_lower), float(boot.trend_boot_ci_95_upper)],
            "n": int(np.isfinite(y).sum()),
        }

    def add(
        self, rep_id: str, cfg: EvidenceConfigSpec, dims: List[str], y: np.ndarray, times: pd.DatetimeIndex
    ) -> None:
        cadence = cfg.representation.temporal.aggregation
        y = np.asarray(y, dtype=np.float64)
        paired = compute_paired_trend_inference(
            self.y,
            self.times,
            y,
            times,
            alternative_id=rep_id,
            n_replications=N_BOOT,
            random_seed=derive_deterministic_seed(self.s, f"REP_0_vs_{rep_id}"),
        )
        stability = classify_finding_stability(paired, changed_dimension="+".join(dims))
        self.alts[rep_id] = {
            "cfg": cfg,
            "dims": dims,
            "single": self._single(rep_id, y, times, cadence),
            "paired": paired,
            "stability": stability,
        }

    def compare(self, se_key: str) -> Tuple[Any, Dict[str, Any], Dict[str, Any]]:
        """Production normalizer and comparator. se_key 'boot_se' is what OceanX does."""
        b = self.base
        uncertainty: Dict[str, Any] = {"bootstrap_se": b[se_key], "hac_p_value": b["hac_p"]}
        if se_key == "boot_se":
            uncertainty.update(
                bootstrap_ci_95_lower=b["boot_ci95"][0], bootstrap_ci_95_upper=b["boot_ci95"][1]
            )
        finding = BaselineFindingRecord(
            finding_id="baseline",
            investigation_id="synthetic",
            research_question=self.base_cfg.research_question,
            target_variables=["sst"],
            evidence_configuration={"config_id": self.base_cfg.config_id},
            finding_direction="warming" if b["trend"] > 0 else "cooling",
            effect_estimate={"effective_trend_degC_per_yr": b["trend"]},
            uncertainty_information=uncertainty,
            sample_size={"n_timesteps": b["n"]},
        )
        base_norm = normalize_baseline_finding(finding, config=self.base_cfg)
        alts, comps = {}, {}
        for rep_id, a in self.alts.items():
            run = AlternativeRunRecord(
                run_id=rep_id,
                investigation_id="synthetic",
                rep_id=rep_id,
                role="alternative",
                config_id=str(a["cfg"].config_id),
                config_version=1,
                config_hash=a["cfg"].config_hash(),
                changed_dimensions=a["dims"],
                outcome_status=InvestigationRunOutcome.SUCCESS,
                stability_status=a["stability"].status.value,
                effect_estimate=a["single"]["trend"],
                delta_trend=float(a["paired"].delta_trend),
                uncertainty_se=a["single"][se_key],
                sample_size=a["single"]["n"],
                started_at_utc="1970-01-01T00:00:00Z",
            )
            alts[rep_id] = normalize_alternative_run(run, base_norm, alt_config=a["cfg"])
            comps[rep_id] = FindingComparisonEngine().compare(
                base_norm, alts[rep_id], run_record=run, paired_result=a["paired"], stability_result=a["stability"]
            )
        return base_norm, alts, comps

    def attribution(self, rep_ids: Sequence[str]) -> Dict[str, Any]:
        base_norm, alts, comps = self.compare("boot_se")
        rep = InstabilityAttributionEngine().attribute(
            baseline=base_norm,
            alternatives_by_rep={r: alts[r] for r in rep_ids},
            comparisons=[comps[r] for r in rep_ids],
        )
        multi = compute_multidimensional_attribution(
            {r: self.alts[r]["stability"] for r in rep_ids},
            dimension_by_rep={r: "+".join(self.alts[r]["dims"]) for r in rep_ids},
        )
        return {
            "engine_mode": rep.attribution_mode,
            "engine_primary": rep.primary_associated_dimensions,
            "engine_shares": {
                d: rnd(e.relative_impact_weight)
                for d, e in rep.dimension_evidence.items()
                if e.relative_impact_weight is not None
            },
            "engine_interactions": [
                {
                    "rep_id": i.rep_id,
                    "emergent": i.emergent_instability,
                    "observed": rnd(i.observed_delta),
                    "expected_additive": rnd(i.expected_additive_delta),
                    "residual": rnd(i.interaction_residual),
                }
                for i in rep.interaction_attributions
            ],
            "engine_statement": rep.overall_statement,
            "multidim_dominant": multi.dominant_dimension,
            "multidim_weights": {
                "temporal": rnd(multi.weight_temporal),
                "spatial": rnd(multi.weight_spatial),
                "sampling": rnd(multi.weight_sampling),
            },
            "multidim_unresolved": multi.unresolved_rep_ids,
            "multidim_statement": multi.attribution_statement,
        }

    def rsi(self, rep_ids: Sequence[str]) -> Dict[str, Any]:
        r = compute_rsi(
            {k: self.alts[k]["stability"] for k in rep_ids},
            total_expected_reps=len(rep_ids),
            dimension_by_rep={k: "+".join(self.alts[k]["dims"]) for k in rep_ids},
        )
        return {
            "rsi": rnd(r.rsi_final),
            "category": r.qualitative_category,
            "scores": {k: rnd(v) for k, v in r.scores_by_rep.items()},
        }

    def records(self) -> Dict[str, Any]:
        _, _, comps = self.compare("boot_se")
        _, _, comps_hac = self.compare("hac_se")
        out: Dict[str, Any] = {}
        for rep_id, a in self.alts.items():
            st = a["stability"]
            out[rep_id] = {
                "status": st.status.value,
                "delta": rnd(st.delta_trend),
                "se_used": rnd(st.tost_result.se) if st.tost_result is not None else None,
                "se_method": st.uncertainty_method_selected,
                "tost_p": rnd(st.tost_p_value),
                "trend": rnd(a["single"]["trend"]),
                "hac_se": rnd(a["single"]["hac_se"]),
                "boot_se": rnd(a["single"]["boot_se"]),
                "valid_comparison": comps[rep_id].is_valid_comparison,
                "category": comps[rep_id].conclusion_category.value,
                "flips": [f.value for f in comps[rep_id].conclusion_flips],
                "category_if_hac_significance": comps_hac[rep_id].conclusion_category.value,
            }
        return out

    def result(self, index: int) -> Dict[str, Any]:
        base = {k: ([rnd(v) for v in val] if isinstance(val, list) else rnd(val)) for k, val in self.base.items()}
        return {"seed_index": index, "seed": self.s, "baseline": base, "alternatives": self.records()}


def rnd(x: Any) -> Any:
    if x is None or isinstance(x, (bool, int)):
        return x
    return float(f"{float(x):.6g}")


def regional(ds: xr.Dataset) -> Tuple[np.ndarray, pd.DatetimeIndex]:
    da, _, _ = compute_regional_sst_series(ds)
    return da.values, pd.DatetimeIndex(da["time"].values)


def analyse_grid(
    s: int, ds: xr.Dataset, configs: Dict[str, Tuple[EvidenceConfigSpec, List[str]]], base: EvidenceConfigSpec
) -> Analysis:
    def make(cfg: EvidenceConfigSpec) -> Tuple[np.ndarray, pd.DatetimeIndex]:
        done = materialize_gridded_configuration(ds, base, cfg, context=CONTEXT)
        return regional(done.dataset)

    an = Analysis(s, base, *make(base))
    for rep_id, (cfg, dims) in configs.items():
        an.add(rep_id, cfg, dims, *make(cfg))
    return an


# ---------------------------------------------------------------------------
# Cases (one seed)
# ---------------------------------------------------------------------------


def run_case_a(index: int) -> Dict[str, Any]:
    logging.disable(logging.CRITICAL)
    s = master_seed(index)
    base = base_config()
    an = analyse_grid(s, gridded_field(s, interaction=False), case_a_configs(base), base)
    out = an.result(index)
    out["rsi_canonical_four"] = an.rsi(["REP_1", "REP_2", "REP_3", "REP_4"])
    return out


def run_case_b(index: int) -> Dict[str, Any]:
    logging.disable(logging.CRITICAL)
    s = master_seed(index)
    combined, loo = source_configs()
    out: Dict[str, Any] = {"seed_index": index, "seed": s, "arms": {}}
    for arm, ocean_trend, drift in (("dependent", 0.0, S1_DRIFT), ("control", TREND, 0.0)):
        for level, noise in (("realistic", REALISTIC_NOISE), ("quiet", QUIET_NOISE)):
            ocean, times = ocean_series(s, ocean_trend, noise)
            errors = ar1_array(np.random.default_rng(10 * s + 2), (N_DAYS, 3), SOURCE_NOISE)
            obs = ocean[:, None] + errors
            obs[:, 0] += drift * years(times)
            an = Analysis(s, combined, obs.mean(axis=1), times)
            for i, name in enumerate(SOURCES):
                kept = [j for j in range(3) if j != i]
                an.add(f"WITHOUT_{name}", loo[name], ["source_composition"], obs[:, kept].mean(axis=1), times)
            rec = an.result(index)
            rec["attribution"] = an.attribution(list(an.alts))
            out["arms"][f"{arm}_{level}"] = rec
    return out


def run_case_c(index: int) -> Dict[str, Any]:
    logging.disable(logging.CRITICAL)
    s = master_seed(index)
    base = base_config()
    out: Dict[str, Any] = {"seed_index": index, "seed": s, "arms": {}}
    for arm, interaction in (("interaction", True), ("control", False)):
        an = analyse_grid(s, gridded_field(s, interaction=interaction), case_c_configs(base), base)
        rec = an.result(index)
        rec["attribution_with_joint"] = an.attribution(["REP_3", "REP_SUBDOMAIN", "REP_JOINT"])
        rec["attribution_single_only"] = an.attribution(["REP_3", "REP_SUBDOMAIN"])
        rec["rsi_single_only"] = an.rsi(["REP_3", "REP_SUBDOMAIN"])
        rec["rsi_with_joint"] = an.rsi(["REP_3", "REP_SUBDOMAIN", "REP_JOINT"])
        out["arms"][arm] = rec
    return out


def _run_subdomain_trend(index: int, inside: float) -> Dict[str, Any]:
    logging.disable(logging.CRITICAL)
    s = master_seed(index)
    base = base_config()
    cfgs = {"REP_SUBDOMAIN": case_a_configs(base)["REP_SUBDOMAIN"]}
    out: Dict[str, Any] = {"seed_index": index, "seed": s, "arms": {}}
    for level, noise in (("realistic", REALISTIC_NOISE), ("quiet", QUIET_NOISE)):
        ds = gridded_field(s, noise=noise, trend_map=subdomain_trend_map(inside))
        out["arms"][level] = analyse_grid(s, ds, cfgs, base).result(index)
    return out


def run_weakened(index: int) -> Dict[str, Any]:
    return _run_subdomain_trend(index, 0.04)


def run_reversed(index: int) -> Dict[str, Any]:
    return _run_subdomain_trend(index, -0.08)


def run_missing(index: int) -> Dict[str, Any]:
    logging.disable(logging.CRITICAL)
    s = master_seed(index)
    base = base_config()
    ds = growing_gaps_field(s)
    standard = ["REP_3", "REP_4", "REP_SAMP_50"]
    an = analyse_grid(s, ds, {k: case_a_configs(base)[k] for k in standard}, base)
    full = materialize_gridded_configuration(ds, base, base, context=CONTEXT).dataset
    da, _, _ = compute_regional_sst_series(full, min_temporal_availability=0.95)
    an.add("CELLS_95PCT_OBSERVED", base, ["observation_subset"], da.values, pd.DatetimeIndex(da["time"].values))
    out = an.result(index)
    out["attribution_standard_alternatives"] = an.attribution(standard)
    return out


def source_materialization_refusals() -> Dict[str, Any]:
    """Case B: ask production to materialize the source changes and record its answer."""
    combined, loo = source_configs()
    ds = gridded_field(master_seed(0), interaction=False)
    ctx = DatasetCapabilityContext(
        is_synthetic=True, registered_sources={f"synthetic_source_{n}": synthetic_source(n) for n in SOURCES}
    )
    out: Dict[str, Any] = {}
    for name, cfg in loo.items():
        for label, parent in (("from_combined", combined), ("from_single_source", base_config())):
            try:
                materialize_gridded_configuration(ds, parent, cfg, context=ctx)
                out[f"without_{name}_{label}"] = {"refused": False, "message": None}
            except ValueError as exc:
                out[f"without_{name}_{label}"] = {"refused": True, "message": str(exc)}
    return out


def run_engine_case(index: int = 0) -> Dict[str, Any]:
    """Case A, seed 0, through the whole engine with a temporary database."""
    from oceanx.oceanx_engine.evidence.registry import EvidenceConfigurationRegistry
    from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification
    from oceanx.oceanx_engine.orchestration.investigation_contracts import SchedulePolicy
    from oceanx.oceanx_engine.orchestration.investigation_engine import ControlledInvestigationEngine
    from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase

    logging.disable(logging.CRITICAL)
    s = master_seed(index)
    base = base_config()
    tenant = "synthetic_validation"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        db = ExperimentDatabase(db_path=Path(tmp) / "synthetic.db", artifact_dir=Path(tmp) / "artifacts")
        registry = EvidenceConfigurationRegistry(db)
        base_reg = registry.register_configuration(base, tenant_id=tenant, role="baseline", context=CONTEXT)
        ids = []
        for rep_id, (cfg, _) in case_a_configs(base).items():
            reg = registry.register_configuration(
                cfg.model_copy(update={"name": f"Synthetic {rep_id}"}),
                tenant_id=tenant,
                role="alternative",
                parent_baseline_id=base_reg.config_id,
                context=CONTEXT,
            )
            ids.append(reg.config_id)
        res = ControlledInvestigationEngine(db, evidence_registry=registry).execute_investigation(
            name="Synthetic validation Case A",
            baseline_config_id=base_reg.config_id,
            alternative_config_ids=ids,
            baseline_ds=gridded_field(s, interaction=False),
            analysis_spec=AnalysisSpecification(bootstrap_replications=N_BOOT),
            schedule_policy=SchedulePolicy(per_run_timeout_seconds=1200.0, total_timeout_seconds=3600.0),
            global_seed=s,
            tenant_id=tenant,
            is_synthetic=True,
            context=CONTEXT,
        )
    return {
        "seed_index": index,
        "seed": s,
        "status": res.status,
        "error": res.error_message,
        "overall_stability": res.overall_stability,
        "rsi_all_alternatives": rnd(res.rsi_score),
        "runs": [
            {
                "config_rep": "REP_0" if r.role == "baseline" else list(case_a_configs(base))[ids.index(r.config_id)],
                "engine_rep_id": r.rep_id,
                "changed_dimensions": r.changed_dimensions,
                "outcome": r.outcome_status.value,
                "stability_status": r.stability_status,
                "trend": rnd(r.effect_estimate),
                "delta": rnd(r.delta_trend),
                "se_used": rnd(r.effective_se),
                "se_method": r.se_method,
                "error": r.error_message,
            }
            for r in res.runs
        ],
    }


# ---------------------------------------------------------------------------
# Scoring against the registered expectations
# ---------------------------------------------------------------------------


def check(
    name: str, hits: Sequence[bool], rule: Callable[[float], bool], rule_text: str, **extra: Any
) -> Dict[str, Any]:
    n, k = len(hits), int(sum(bool(h) for h in hits))
    rate = k / n
    lo, hi = wilson_score_interval(k, n)
    return {
        "expectation": name,
        "count": k,
        "n": n,
        "rate": rnd(rate),
        "wilson95": [rnd(lo), rnd(hi)],
        "rule": rule_text,
        "met": bool(rule(rate)),
        **extra,
    }


def always(name: str, hits: Sequence[bool], **extra: Any) -> Dict[str, Any]:
    return check(name, hits, lambda r: r >= ALWAYS_RATE - 1e-12, "at least 90% of seeds", **extra)


def never(name: str, hits: Sequence[bool], **extra: Any) -> Dict[str, Any]:
    return check(name, hits, lambda r: r == 0.0, "never", **extra)


def tally(values: Sequence[Any]) -> Dict[str, int]:
    return dict(sorted(Counter(str(v) for v in values).items()))


def delta_stats(recs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    d = np.array([r["delta"] for r in recs])
    return {
        "mean_delta": rnd(d.mean()),
        "sd_delta": rnd(d.std(ddof=1)) if len(d) > 1 else None,
        "mean_se_used": rnd(np.mean([r["se_used"] for r in recs])),
        "status": tally([r["status"] for r in recs]),
        "category": tally([r["category"] for r in recs]),
    }


def score_a(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    reps = list(rows[0]["alternatives"])
    st = {r: [row["alternatives"][r]["status"] for row in rows] for r in reps}
    checks = [always(f"{r} STABLE", [x == "STABLE" for x in st[r]]) for r in reps if r not in ("REP_1", "REP_2")]
    checks += [
        always(f"{r} INCONCLUSIVE", [x == "INCONCLUSIVE" for x in st[r]], predicted_method_failure=True)
        for r in ("REP_1", "REP_2")
    ]
    checks.append(
        never("any run UNSTABLE or DIRECTIONAL_REVERSAL", [any(st[r][i] in FLAGGED for r in reps) for i in range(len(rows))])
    )
    rsi = np.array([row["rsi_canonical_four"]["rsi"] for row in rows])
    checks.append(
        always("canonical-four RSI within 0.60 +/- 0.01", [abs(x - 0.60) <= 0.01 for x in rsi], predicted_method_failure=True)
    )
    return {
        "checks": checks,
        "alternatives": {r: delta_stats([row["alternatives"][r] for row in rows]) for r in reps},
        "rsi_canonical_four": {"min": rnd(rsi.min()), "mean": rnd(rsi.mean()), "max": rnd(rsi.max())},
    }


def score_b(rows: List[Dict[str, Any]], refusals: Dict[str, Any]) -> Dict[str, Any]:
    checks = [
        check(
            "production refuses to materialize a source removal",
            [v["refused"] for v in refusals.values()],
            lambda r: r == 1.0,
            "every attempt",
        )
    ]
    arms = {a: [row["arms"][a] for row in rows] for a in rows[0]["arms"]}
    alts = [f"WITHOUT_{n}" for n in SOURCES]
    for level in ("realistic", "quiet"):
        dep, ctl = arms[f"dependent_{level}"], arms[f"control_{level}"]
        for a in alts:
            checks.append(always(f"{level}: {a} flagged", [r["alternatives"][a]["status"] in FLAGGED for r in dep]))
        for route, key in (("bootstrap, production", "category"), ("HAC, as registered", "category_if_hac_significance")):
            hits = [r["alternatives"]["WITHOUT_S1"][key] == "DISAPPEARED" for r in dep]
            if level == "quiet":
                checks.append(check(f"quiet: WITHOUT_S1 DISAPPEARED ({route})", hits, lambda r: 0.60 <= r <= 0.85, "60-85%"))
            else:
                checks.append(check(f"realistic: WITHOUT_S1 DISAPPEARED ({route})", hits, lambda r: r < 0.50, "under 50%"))
            checks.append(
                never(
                    f"{level}: WITHOUT_S2 or WITHOUT_S3 DISAPPEARED ({route})",
                    [any(r["alternatives"][a][key] == "DISAPPEARED" for a in alts[1:]) for r in dep],
                )
            )
        checks.append(
            always(f"{level}: engine names source dependency", [r["attribution"]["engine_primary"] == ["source_dependency"] for r in dep])
        )
        checks.append(
            never(f"{level}: engine statement names S1", ["S1" in r["attribution"]["engine_statement"] for r in dep])
        )
        for a in alts:
            checks.append(always(f"{level} control: {a} STABLE", [r["alternatives"][a]["status"] == "STABLE" for r in ctl]))
    return {
        "checks": checks,
        "refusals": refusals,
        "alternatives": {
            arm: {a: delta_stats([r["alternatives"][a] for r in recs]) for a in alts} for arm, recs in arms.items()
        },
        "categories_if_hac_significance": {
            arm: {a: tally([r["alternatives"][a]["category_if_hac_significance"] for r in recs]) for a in alts}
            for arm, recs in arms.items()
        },
        "attribution": {
            arm: {
                "engine_mode": tally([r["attribution"]["engine_mode"] for r in recs]),
                "multidim_dominant": tally([r["attribution"]["multidim_dominant"] for r in recs]),
                "example_statement": recs[0]["attribution"]["engine_statement"],
            }
            for arm, recs in arms.items()
        },
    }


def max_share(att: Dict[str, Any]) -> Dict[str, float]:
    return {
        "engine": max(att["engine_shares"].values(), default=0.0),
        "multidim": max((w for w in att["multidim_weights"].values() if w is not None), default=0.0),
    }


def score_c(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    it = [row["arms"]["interaction"] for row in rows]
    ct = [row["arms"]["control"] for row in rows]
    st = lambda recs, rep: [r["alternatives"][rep]["status"] for r in recs]
    joint = [r["attribution_with_joint"] for r in it]
    single = [r["attribution_single_only"] for r in it]
    checks = [
        always("0.50 deg alone STABLE", [x == "STABLE" for x in st(it, "REP_3")]),
        always("subdomain alone STABLE", [x == "STABLE" for x in st(it, "REP_SUBDOMAIN")]),
        always("both changes UNSTABLE", [x == "UNSTABLE" for x in st(it, "REP_JOINT")]),
        always(
            "engine with joint run: interaction_dominated and emergent",
            [a["engine_mode"] == "interaction_dominated" and any(i["emergent"] for i in a["engine_interactions"]) for a in joint],
        ),
        always("engine, single changes only: none_observed", [a["engine_mode"] == "none_observed" for a in single]),
        never(
            "engine, single changes only: warns that combinations were untested",
            [any(w in a["engine_statement"].lower() for w in ("combin", "interaction", "joint", "untested")) for a in single],
        ),
        always(
            "compute_multidimensional_attribution, single changes only: 100% spatial",
            [a["multidim_dominant"] == "spatial_coarsening" and a["multidim_weights"]["spatial"] == 1.0 for a in single],
            predicted_method_failure=True,
        ),
        always(
            "RSI, single changes only: above 0.80 and Robustly Stable",
            [r["rsi_single_only"]["rsi"] > 0.80 and r["rsi_single_only"]["category"] == "Robustly Stable" for r in it],
            predicted_method_failure=True,
        ),
        never(
            "control: any instability or interaction",
            [
                any(r["alternatives"][a]["status"] in FLAGGED for a in r["alternatives"])
                or bool(r["attribution_with_joint"]["engine_interactions"])
                for r in ct
            ],
        ),
    ]
    full = [max(max_share(a).values()) >= 1.0 - 1e-9 for a in single]
    engine_full = [max_share(a)["engine"] >= 1.0 - 1e-9 for a in single]
    return {
        "checks": checks,
        "case_pass_rule": {
            "rule": "fails if either attribution function reports a 100% share from single changes only",
            "seeds_with_100_percent_share": int(sum(full)),
            "seeds_with_100_percent_share_from_interaction_engine": int(sum(engine_full)),
            "n": len(full),
            "case_c_passes": not any(full),
        },
        "alternatives": {
            arm: {a: delta_stats([r["alternatives"][a] for r in recs]) for a in recs[0]["alternatives"]}
            for arm, recs in (("interaction", it), ("control", ct))
        },
        "interaction_residual_mean": rnd(
            np.mean([i["residual"] for a in joint for i in a["engine_interactions"]] or [np.nan])
        ),
        "modes": {
            "interaction_with_joint": tally([a["engine_mode"] for a in joint]),
            "interaction_single_only": tally([a["engine_mode"] for a in single]),
            "control_with_joint": tally([r["attribution_with_joint"]["engine_mode"] for r in ct]),
        },
        "multidim_with_joint": tally([f"{a['multidim_dominant']} {a['multidim_weights']['spatial']}" for a in joint]),
        "rsi_single_only": {
            "min": rnd(min(r["rsi_single_only"]["rsi"] for r in it)),
            "mean": rnd(np.mean([r["rsi_single_only"]["rsi"] for r in it])),
        },
        "rsi_with_joint_mean": rnd(np.mean([r["rsi_with_joint"]["rsi"] for r in it])),
        "example_statements": {
            "engine_single_only": single[0]["engine_statement"],
            "engine_with_joint": joint[0]["engine_statement"],
            "multidim_single_only": single[0]["multidim_statement"],
        },
    }


def _arm_summary(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        level: delta_stats([row["arms"][level]["alternatives"]["REP_SUBDOMAIN"] for row in rows])
        for level in ("realistic", "quiet")
    }


def _sub(rows: List[Dict[str, Any]], level: str, key: str) -> List[str]:
    return [row["arms"][level]["alternatives"]["REP_SUBDOMAIN"][key] for row in rows]


def score_weakened(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    checks = [
        always(f"{lv}: subdomain UNSTABLE", [x == "UNSTABLE" for x in _sub(rows, lv, "status")])
        for lv in ("quiet", "realistic")
    ]
    checks.append(always("quiet: category WEAKENED", [x == "WEAKENED" for x in _sub(rows, "quiet", "category")]))
    checks.append(
        check(
            "realistic: category WEAKENED",
            [x == "WEAKENED" for x in _sub(rows, "realistic", "category")],
            lambda r: 0.40 <= r <= 0.75,
            "40-75%",
        )
    )
    return {"checks": checks, "alternatives": _arm_summary(rows)}


def score_reversed(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    real = _sub(rows, "realistic", "status")
    return {
        "checks": [
            always("quiet: DIRECTIONAL_REVERSAL", [x == "DIRECTIONAL_REVERSAL" for x in _sub(rows, "quiet", "status")]),
            always("realistic: UNSTABLE", [x == "UNSTABLE" for x in real]),
            check(
                "realistic: DIRECTIONAL_REVERSAL",
                [x == "DIRECTIONAL_REVERSAL" for x in real],
                lambda r: r < 0.10,
                "under 10%",
                predicted_method_failure=True,
            ),
        ],
        "alternatives": _arm_summary(rows),
    }


def score_missing(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    reps = list(rows[0]["alternatives"])
    want = {"CELLS_95PCT_OBSERVED": "UNSTABLE", "REP_SAMP_50": "STABLE", "REP_3": "STABLE", "REP_4": "UNSTABLE"}
    checks = [
        always(f"{r} {w}", [row["alternatives"][r]["status"] == w for row in rows]) for r, w in want.items()
    ]
    att = [row["attribution_standard_alternatives"] for row in rows]
    checks.append(
        always(
            "engine names spatial resolution",
            [a["engine_primary"] == ["spatial_scale"] for a in att],
            predicted_method_failure=True,
        )
    )
    checks.append(
        never(
            "engine names missing data",
            ["missing" in a["engine_statement"].lower() for a in att],
            predicted_method_failure=True,
        )
    )
    return {
        "checks": checks,
        "alternatives": {r: delta_stats([row["alternatives"][r] for row in rows]) for r in reps},
        "example_statement": att[0]["engine_statement"],
    }


CASES: Dict[str, Tuple[Callable[[int], Dict[str, Any]], Callable[[List[Dict[str, Any]]], Dict[str, Any]]]] = {
    "A": (run_case_a, score_a),
    "B": (run_case_b, lambda rows: score_b(rows, source_materialization_refusals())),
    "C": (run_case_c, score_c),
    "weakened": (run_weakened, score_weakened),
    "reversed": (run_reversed, score_reversed),
    "missing": (run_missing, score_missing),
}


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------


def file_digests() -> Dict[str, str]:
    """Digest of every Python file in oceanx/, with line endings normalized."""
    return {
        p.relative_to(REPO_ROOT).as_posix(): hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for p in sorted((REPO_ROOT / "oceanx").rglob("*.py"))
    }


def git_state() -> Dict[str, str]:
    """Commit and uncommitted oceanx/ diff. Read once at start, because HEAD can move during a run."""

    def git(*args: str) -> bytes:
        return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, check=True).stdout

    return {
        "commit": git("rev-parse", "HEAD").decode().strip(),
        "oceanx_git_diff_sha256": hashlib.sha256(git("diff", "HEAD", "--", "oceanx")).hexdigest(),
    }


def source_state(git: Dict[str, str], before: Dict[str, str], after: Dict[str, str]) -> Dict[str, Any]:
    """Identify the oceanx/ code used: git state plus the modules actually loaded."""
    loaded = {
        Path(m.__file__).resolve().relative_to(REPO_ROOT).as_posix()
        for name, m in list(sys.modules.items())
        if name.split(".")[0] == "oceanx" and getattr(m, "__file__", None)
    }
    used = sorted(p for p in loaded if p in before)
    changed = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))
    return {
        **git,
        "loaded_module_count": len(used),
        "loaded_modules_sha256": hashlib.sha256("".join(f"{p} {before[p]}\n" for p in used).encode()).hexdigest(),
        "loaded_modules_changed_during_run": [p for p in changed if p in loaded],
        "other_files_changed_during_run": [p for p in changed if p not in loaded],
    }


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def run_seeds(fn: Callable[[int], Dict[str, Any]], n: int, workers: int) -> List[Dict[str, Any]]:
    if workers <= 1:
        return [fn(i) for i in range(n)]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(fn, range(n)))


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run synthetic validation Cases A, B and C.")
    parser.add_argument("--case", choices=[*CASES, "engine", "all"], default="all")
    parser.add_argument("--seeds", type=int, default=20, help="Number of seeds, taken in registered order.")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    if not 1 <= args.seeds <= 20:
        parser.error("--seeds must be between 1 and 20 (the registered seeds).")

    git = git_state()
    for case in [*CASES, "engine"] if args.case == "all" else [args.case]:
        before = file_digests()
        payload: Dict[str, Any] = {
            "case": case,
            "is_synthetic": True,
            "registration": "docs/FINAL_SPRINT/SYNTHETIC_VALIDATION_REPORT.md "
            + ("Part 1, commit 43e6a35" if case in ("A", "B", "C", "engine") else "Part 4"),
        }
        if case == "engine":
            payload["result"] = run_engine_case(0)
        else:
            run, score = CASES[case]
            rows = run_seeds(run, args.seeds, args.workers)
            summary = score(rows)
            payload.update(n_seeds=len(rows), bootstrap_replications=N_BOOT, summary=summary, seeds=rows)
        payload["source_state"] = source_state(git, before, file_digests())
        changed = payload["source_state"]["loaded_modules_changed_during_run"]
        path = args.out / f"case_{case.lower()}.json"
        write_json(path, payload)
        print(f"{case}: wrote {path} (loaded modules changed during run: {changed or 'none'})")
        for c in payload.get("summary", {}).get("checks", []):
            print(f"  {'MET    ' if c['met'] else 'NOT MET'} {c['count']:>2}/{c['n']}  {c['expectation']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
