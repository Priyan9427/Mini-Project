"""Temporal-window comparisons mean the same thing on both execution paths.

A window or season can be launched as a registered experiment
(``ExperimentRunner``) or as a controlled investigation
(``ControlledInvestigationEngine``). These tests pin the defects found in the
temporal-window audit (docs/FINAL_SPRINT/SEVEN_DIMENSION_STATUS.md, D1-D6):

* the investigation baseline ignored its own season, window, cadence, grid and
  sampling, so a spatial comparison of two JJAS configurations was really JJAS
  against the full record;
* the support summary called restricted calendars ``identical_support``;
* selections that remove nothing, retain nothing, are too short or cover one
  calendar month were accepted and failed (or misled) later;
* cadence plus season failed on one path and passed on the other, and reused the
  frozen plain-monthly identity with unfiltered bin counts.

Synthetic cases run in CI. The genuine-OISST acceptance case needs the
git-ignored NOAA cache and is marked ``real_noaa``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.api.services.orchestration_service import (
    OrchestrationService,
    assemble_multi_year_dataset,
)
from oceanx.oceanx_engine.config.settings import BoundingBox, OceanXSettings, StudyPeriod
from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    EvidenceConfigSpec,
    TemporalWindowSpec,
)
from oceanx.oceanx_engine.evidence.validator import (
    ScientificEvidenceValidator,
    ValidationOutcome,
)
from oceanx.oceanx_engine.ingestion.oisst import OISSTIngestor
from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification
from oceanx.oceanx_engine.orchestration.investigation_engine import (
    ControlledInvestigationEngine,
)
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.preprocessing.temporal import aggregate_temporal_resolution
from oceanx.oceanx_engine.representation.generators.protocol import (
    ControlledRepresentationGenerator,
    GenerationProtocolRequest,
)
from oceanx.oceanx_engine.representation.generators.temporal import (
    TemporalRepresentationGenerator,
    _filter_seasonal_and_windows,
)
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset

REPO_ROOT = Path(__file__).resolve().parents[2]
TENANT = "tenant_window"
QUESTION = "Is the regional SST trend stable under this representation change?"
SMALL_BBOX = {"lat_min": 8.0, "lat_max": 12.0, "lon_min": 84.0, "lon_max": 88.0}
FULL_BBOX = {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0}
SYNTHETIC = DatasetCapabilityContext(is_synthetic=True)
OBSERVATIONAL = DatasetCapabilityContext(is_synthetic=False)


def _window(start: str, end: str, label: str = "w") -> TemporalWindowSpec:
    return TemporalWindowSpec(label=label, start_date=start, end_date=end)


def _config(
    config_id: str,
    role: str,
    *,
    start: str = "2021-01-01",
    end: str = "2023-12-31",
    bbox: Optional[Dict[str, float]] = None,
    resolution: float = 0.25,
    aggregation: str = "daily",
    seasons: Sequence[Any] = (),
    windows: Sequence[TemporalWindowSpec] = (),
    density: float = 1.0,
) -> EvidenceConfigSpec:
    base = EvidenceConfigSpec(research_question=QUESTION)
    rep = base.representation
    return base.model_copy(
        update={
            "config_id": config_id,
            "name": config_id,
            "dimension_role": role,
            "representation": rep.model_copy(
                update={
                    "spatial": rep.spatial.model_copy(
                        update={
                            "bounding_box": dict(bbox or SMALL_BBOX),
                            "grid_resolution_deg": resolution,
                            "spatial_aggregation": (
                                "native_grid" if resolution == 0.25 else "coarsen_conservative"
                            ),
                        }
                    ),
                    "temporal": rep.temporal.model_copy(
                        update={
                            "start_date": start,
                            "end_date": end,
                            "aggregation": aggregation,
                            "sampling_frequency": aggregation,
                            "seasonal_selections": list(seasons),
                            "temporal_windows": list(windows),
                        }
                    ),
                    "sampling": rep.sampling.model_copy(
                        update={
                            "mode": "full" if density >= 1.0 else "controlled_subsample",
                            "sampling_density": density,
                            "sampling_strategy": (
                                "full" if density >= 1.0 else "stratified_observation"
                            ),
                            "sampling_seed": None if density >= 1.0 else 42,
                        }
                    ),
                }
            ),
        }
    )


def _seasonally_diverging_dataset() -> xr.Dataset:
    """Three years whose JJAS trend differs strongly from the full-record trend.

    The stock synthetic fixture is constant in time, so a baseline that ignored
    its season would produce the same trend and hide the defect.
    """
    ds = create_synthetic_oisst_dataset(
        start_date="2021-01-01",
        num_days=1095,
        lat_range=(8.125, 11.875),
        lon_range=(84.125, 87.875),
        include_land_cells=False,
    )
    times = pd.DatetimeIndex(ds["time"].values)
    years = np.arange(times.size) / 365.25
    jjas = np.isin(times.month, [6, 7, 8, 9]).astype(float)
    rng = np.random.default_rng(7)
    weather = np.zeros(times.size)
    for i in range(1, times.size):
        weather[i] = 0.7 * weather[i - 1] + rng.normal(0.0, 0.05)
    series = 0.02 * years + 0.30 * years * jjas + 0.8 * np.cos(2 * np.pi * years) + weather
    cell_noise = rng.normal(0.0, 0.02, size=ds["sst"].shape)
    ds["sst"] = (ds["sst"].dims, ds["sst"].values + series[:, None, None, None] + cell_noise, ds["sst"].attrs)
    return ds


def _run_both_paths(
    tmp_path: Path,
    ds: xr.Dataset,
    baseline: EvidenceConfigSpec,
    alternatives: List[EvidenceConfigSpec],
    *,
    is_synthetic: bool,
    replications: int = 60,
):
    """Run registered configurations through the production manifest builder and both engines."""
    service = OrchestrationService(db_path=tmp_path / "w.db", artifact_dir=tmp_path / "art")
    try:
        ctx = DatasetCapabilityContext(is_synthetic=is_synthetic)
        registry = service.evidence_registry
        registry.register_configuration(
            baseline, tenant_id=TENANT, role="baseline", context=ctx, require_executable=True
        )
        for alt in alternatives:
            registry.register_configuration(
                alt,
                tenant_id=TENANT,
                role="alternative",
                parent_baseline_id=baseline.config_id,
                context=ctx,
                require_executable=True,
            )
        spec = AnalysisSpecification(
            bootstrap_replications=replications, evaluate_seasonal_diagnostic=False
        )
        ids = [a.config_id for a in alternatives]
        b_reg, a_regs, vals = registry.assert_executable_for_experiment(
            baseline.config_id, ids, tenant_id=TENANT, context=ctx
        )
        manifest, links = service._build_manifest_from_registered_configs(
            exp_id="exp_window_integrity",
            name="Window integrity",
            description=None,
            research_question=QUESTION,
            analysis_spec=spec,
            baseline_reg=b_reg,
            alternative_regs=a_regs,
            val_results=vals,
        )
        registered = ExperimentRunner(
            db=service.db, artifact_dir=tmp_path / "art", global_seed=42
        ).run_experiment(manifest=manifest, baseline_ds=ds)
        engine = ControlledInvestigationEngine(service.db, evidence_registry=registry)
        investigation = engine.execute_investigation(
            name="Window integrity",
            baseline_config_id=baseline.config_id,
            alternative_config_ids=ids,
            baseline_ds=ds,
            analysis_spec=spec,
            global_seed=42,
            tenant_id=TENANT,
            is_synthetic=is_synthetic,
            context=ctx,
        )
        replay = engine.replay_investigation(
            investigation.investigation_id, baseline_ds=ds, tenant_id=TENANT, context=ctx
        )
        rep_ids = {link["config_id"]: link["rep_id"] for link in links}
        return registered, investigation, replay, rep_ids
    finally:
        service.shutdown(wait=True)


def _assert_paths_agree(registered, investigation, rep_ids, config_id: str, baseline_days: int):
    assert investigation.error_message is None
    comp = registered.comparisons[f"REP_0_vs_{rep_ids[config_id]}"]
    assert comp.status == "SUCCESS", comp.error_message
    runs = {r.config_id: r for r in investigation.runs}
    base_run = next(r for r in investigation.runs if r.role == "baseline")
    reg_days = registered.representations["REP_0"].regional_summary.n_timesteps
    assert (reg_days, base_run.sample_size) == (baseline_days, baseline_days)
    # Coarsening preserves the regional mean, so equal deltas alone do not prove
    # that the baseline was analysed on its own grid.
    assert (
        investigation.baseline_finding.sample_size["eligible_ocean_cells"]
        == registered.representations["REP_0"].coverage_diagnostics["eligible_ocean_cells"]
    )
    assert runs[config_id].delta_trend == pytest.approx(
        comp.paired_inference.delta_trend, abs=1e-12
    )
    assert runs[config_id].changed_dimensions == [comp.changed_dimension]
    return comp, runs[config_id]


# --------------------------------------------------------------------------- D8


def test_subdomain_on_a_non_commensurate_grid_completes_and_replays(tmp_path: Path):
    """A 32x24 subdomain of a 40x40 domain gets a label, not PARTIAL_FAILURE.

    The engine compared the two pixel maps cell by cell and discarded the
    result. That comparison cannot work when one grid is not a whole-number
    coarsening of the other, so an ordinary subdomain failed for no reason.
    """
    ds = create_synthetic_oisst_dataset(
        start_date="2021-01-01",
        num_days=1095,
        lat_range=(5.125, 14.875),
        lon_range=(80.125, 89.875),
        include_land_cells=False,
    )
    assert (ds.sizes["lat"], ds.sizes["lon"]) == (40, 40)
    years = np.arange(ds.sizes["time"]) / 365.25
    series = 0.05 * years + 0.8 * np.cos(2 * np.pi * years)
    noise = np.random.default_rng(11).normal(0.0, 0.05, size=ds["sst"].shape)
    ds["sst"] = (ds["sst"].dims, ds["sst"].values + series[:, None, None, None] + noise, ds["sst"].attrs)

    registered, investigation, replay, rep_ids = _run_both_paths(
        tmp_path,
        ds,
        _config("base_full", "baseline", bbox=FULL_BBOX),
        [
            _config(
                "sub_32x24",
                "spatial_subdomain",
                bbox={"lat_min": 6.0, "lat_max": 14.0, "lon_min": 82.0, "lon_max": 88.0},
            )
        ],
        is_synthetic=True,
    )
    run = next(r for r in investigation.runs if r.config_id == "sub_32x24")
    assert run.error_message is None
    assert investigation.status == "COMPLETED"
    assert investigation.overall_stability != "UNAVAILABLE"
    comp, run = _assert_paths_agree(registered, investigation, rep_ids, "sub_32x24", 1095)
    assert run.stability_status == comp.stability_classification.status.value
    assert run.paired_support_summary["support_relationship"] == "nested_subdomain"
    assert replay.replay_verified is True
    assert replay.replay_tier == "EXACT_REPLAY"


# --------------------------------------------------------------------------- D1


def test_jjas_baseline_gives_the_same_comparison_on_both_paths(tmp_path: Path):
    """JJAS vs JJAS at 0.5 degrees compares JJAS days on both sides, on both paths."""
    ds = _seasonally_diverging_dataset()
    registered, investigation, replay, rep_ids = _run_both_paths(
        tmp_path,
        ds,
        _config("base_jjas", "baseline", seasons=["JJAS"]),
        [_config("jjas_050", "spatial_resolution", seasons=["JJAS"], resolution=0.5)],
        is_synthetic=True,
    )
    comp, run = _assert_paths_agree(registered, investigation, rep_ids, "jjas_050", 366)
    assert abs(run.delta_trend) < 1e-3
    assert run.stability_status == comp.stability_classification.status.value
    assert investigation.baseline_finding.sample_size["n_timesteps"] == 366
    assert investigation.baseline_finding.evidence_configuration["seasonal_selections"] == ["JJAS"]
    assert replay.replay_tier == "EXACT_REPLAY"
    assert replay.max_abs_diff == 0.0


def test_alternatives_are_still_derived_from_the_unfiltered_source(tmp_path: Path):
    """Dropping the season again must recover the full record, not the JJAS subset."""
    ds = _seasonally_diverging_dataset()
    registered, investigation, _, rep_ids = _run_both_paths(
        tmp_path,
        ds,
        _config("base_jjas", "baseline", seasons=["JJAS"]),
        [_config("full_record", "temporal_window")],
        is_synthetic=True,
    )
    _, run = _assert_paths_agree(registered, investigation, rep_ids, "full_record", 366)
    assert run.sample_size == 1095


_MID = _window("2021-07-01", "2023-06-30")


@pytest.mark.parametrize(
    "baseline_kwargs, alternative_kwargs, role, baseline_steps",
    [
        (
            {"aggregation": "weekly"},
            {"aggregation": "weekly", "resolution": 0.5},
            "spatial_resolution",
            157,
        ),
        ({"resolution": 0.5}, {"resolution": 1.0}, "spatial_resolution", 1095),
        ({"windows": [_MID]}, {"windows": [_MID], "resolution": 0.5}, "spatial_resolution", 730),
        ({"seasons": ["JJAS"]}, {"seasons": ["JJAS"], "density": 0.5}, "sampling_density", 366),
    ],
    ids=["weekly", "half-degree", "window", "season-sampling"],
)
def test_investigation_baseline_honours_its_own_representation(
    tmp_path: Path, baseline_kwargs, alternative_kwargs, role, baseline_steps
):
    ds = _seasonally_diverging_dataset()
    registered, investigation, _, rep_ids = _run_both_paths(
        tmp_path,
        ds,
        _config("base", "baseline", **baseline_kwargs),
        [_config("alt", role, **alternative_kwargs)],
        is_synthetic=True,
    )
    _assert_paths_agree(registered, investigation, rep_ids, "alt", baseline_steps)


# --------------------------------------------------------------------------- D2


def test_support_record_states_relationship_shared_days_and_se_type(tmp_path: Path):
    ds = _seasonally_diverging_dataset()
    early = _window("2021-01-01", "2022-06-30")
    registered, investigation, _, rep_ids = _run_both_paths(
        tmp_path,
        ds,
        _config("base_early", "baseline", windows=[early]),
        [
            _config("late", "temporal_window", windows=[_window("2022-01-01", "2023-12-31")]),
            _config("early_050", "spatial_resolution", windows=[early], resolution=0.5),
        ],
        is_synthetic=True,
    )
    late = registered.comparisons[f"REP_0_vs_{rep_ids['late']}"].paired_support_summary
    assert late["support_relationship"] == "partially_overlapping_calendar_support"
    assert late["shared_timesteps"] == 181
    assert late["paired_timesteps"] == 181
    assert late["is_paired_se"] is False
    assert late["shared_cell_day_observations"] == 181 * 16 * 16

    same = registered.comparisons[f"REP_0_vs_{rep_ids['early_050']}"].paired_support_summary
    assert same["support_relationship"] == "identical_support"
    assert same["shared_timesteps"] == same["paired_timesteps"] == 546
    assert same["is_paired_se"] is True

    # The investigation record states the same facts, not just the registered one.
    by_config = {r.config_id: r.paired_support_summary for r in investigation.runs}
    for config_id, expected in (("late", late), ("early_050", same)):
        for key in (
            "support_relationship",
            "shared_timesteps",
            "paired_timesteps",
            "is_same_cadence",
            "is_paired_se",
        ):
            assert by_config[config_id][key] == expected[key], (config_id, key)


def test_season_against_full_record_is_restricted_support(tmp_path: Path):
    registered, _, _, rep_ids = _run_both_paths(
        tmp_path,
        _seasonally_diverging_dataset(),
        _config("base_full", "baseline"),
        [
            _config("jjas", "temporal_window", seasons=["JJAS"]),
            _config("weekly", "temporal_resolution", aggregation="weekly"),
            _config("half", "sampling_density", density=0.5),
        ],
        is_synthetic=True,
    )
    summary = registered.comparisons[f"REP_0_vs_{rep_ids['jjas']}"].paired_support_summary
    assert summary["support_relationship"] == "restricted_calendar_support"
    assert summary["shared_timesteps"] == 366
    assert summary["is_paired_se"] is False
    # A weekly mean shares no timestep with a daily value, so no shared count is claimed.
    weekly = registered.comparisons[f"REP_0_vs_{rep_ids['weekly']}"].paired_support_summary
    assert weekly["support_relationship"] == "same_calendar_different_cadence"
    assert weekly["shared_timesteps"] is None
    assert weekly["is_paired_se"] is False
    # Half the observations on the same days is not identical support either.
    half = registered.comparisons[f"REP_0_vs_{rep_ids['half']}"].paired_support_summary
    assert half["support_relationship"] == "subsampled_observations"
    assert half["shared_timesteps"] == 1095


# ---------------------------------------------------------------------- D3 + D5

_FIVE_YEARS = {"start": "2021-01-01", "end": "2025-12-31"}


@pytest.mark.parametrize(
    "selection, rule_id, reason",
    [
        (
            {"windows": [_window("2021-01-01", "2025-12-31")]},
            "TEMP_SELECTION_REMOVES_NOTHING",
            "removes no days",
        ),
        (
            {"seasons": ["DJF", "MAM", "JJA", "SON"]},
            "TEMP_SELECTION_REMOVES_NOTHING",
            "removes no days",
        ),
        (
            {
                "windows": [
                    _window("2021-01-01", "2023-06-30", "a"),
                    _window("2023-07-01", "2025-12-31", "b"),
                ]
            },
            "TEMP_SELECTION_REMOVES_NOTHING",
            "removes no days",
        ),
        (
            {"windows": [_window("2022-01-01", "2022-03-31")], "seasons": ["JJAS"]},
            "TEMP_SELECTION_RETAINS_NOTHING",
            "retains no days",
        ),
        (
            {"windows": [_window("2022-01-01", "2022-12-31")]},
            "TEMP_SELECTION_SPAN_TOO_SHORT",
            "365.25",
        ),
        (
            {"windows": [_window("2022-01-01", "2022-12-31")], "seasons": ["JJAS"]},
            "TEMP_SELECTION_SPAN_TOO_SHORT",
            "365.25",
        ),
        ({"seasons": [6]}, "TEMP_SINGLE_MONTH_SEASON_COLLAPSE", "single calendar month"),
        ({"seasons": [6, 6]}, "TEMP_SINGLE_MONTH_SEASON_COLLAPSE", "single calendar month"),
        (
            {
                "windows": [
                    _window("2021-06-01", "2021-06-30", "a"),
                    _window("2023-06-01", "2023-06-30", "b"),
                ]
            },
            "TEMP_SINGLE_MONTH_SEASON_COLLAPSE",
            "single calendar month",
        ),
    ],
    ids=[
        "whole-record",
        "all-seasons",
        "windows-tile-record",
        "empty-intersection",
        "one-year",
        "one-season",
        "one-month",
        "repeated-month",
        "same-month-two-years",
    ],
)
def test_unusable_selection_is_rejected_before_execution(selection, rule_id, reason):
    result = ScientificEvidenceValidator().validate(
        _config("alt", "temporal_window", **_FIVE_YEARS, **selection),
        baseline=_config("base", "baseline", **_FIVE_YEARS),
        context=OBSERVATIONAL,
    )
    assert not result.is_executable
    assert result.overall_outcome is ValidationOutcome.INVALID
    assert rule_id in {f.rule_id for f in result.findings}
    assert reason in result.primary_reason


@pytest.mark.parametrize(
    "selection",
    [
        {"seasons": ["JJAS"]},
        {"windows": [_window("2022-01-01", "2023-12-31")]},
        # 366 elapsed days: the existing 365.25-day rule is applied, not tightened.
        {"windows": [_window("2022-01-01", "2023-01-02")]},
    ],
    ids=["jjas", "two-years", "just-long-enough"],
)
def test_usable_selection_is_accepted(selection):
    result = ScientificEvidenceValidator().validate(
        _config("alt", "temporal_window", **_FIVE_YEARS, **selection),
        baseline=_config("base", "baseline", **_FIVE_YEARS),
        context=OBSERVATIONAL,
    )
    assert result.is_executable, result.primary_reason


def test_span_is_measured_like_the_runtime_gate():
    """Elapsed days between the first and last kept day, as the runner measures them."""
    result = ScientificEvidenceValidator().validate(
        _config("alt", "temporal_window", **_FIVE_YEARS, windows=[_window("2022-01-01", "2023-01-01")]),
        context=OBSERVATIONAL,
    )
    assert not result.is_executable
    assert "365 days" in result.primary_reason


def test_synthetic_demo_keeps_its_documented_span_relaxation():
    """The one-year synthetic JJAS demo stays available, as a warning."""
    result = ScientificEvidenceValidator().validate(
        _config("alt", "temporal_window", end="2021-12-31", seasons=["JJAS"]), context=SYNTHETIC
    )
    assert result.is_executable
    assert "TEMP_SELECTION_SPAN_TOO_SHORT" in {f.rule_id for f in result.findings}


def test_selection_equal_to_the_baseline_days_is_rejected():
    """[6, 7, 8, 9] and JJAS keep the same days, so the data would be compared with itself."""
    result = ScientificEvidenceValidator().validate(
        _config("alt", "temporal_window", **_FIVE_YEARS, seasons=[6, 7, 8, 9]),
        baseline=_config("base", "baseline", **_FIVE_YEARS, seasons=["JJAS"]),
        context=OBSERVATIONAL,
    )
    assert not result.is_executable
    assert "COMP_SELECTION_SAME_DAYS_AS_BASELINE" in {f.rule_id for f in result.findings}


def test_window_plus_grid_change_is_reported_as_multifactor():
    result = ScientificEvidenceValidator().validate(
        _config("alt", "temporal_window", **_FIVE_YEARS, seasons=["JJAS"], resolution=0.5),
        baseline=_config("base", "baseline", **_FIVE_YEARS),
        context=OBSERVATIONAL,
    )
    finding = next(f for f in result.findings if f.rule_id == "COMP_MULTIFACTOR_VARIATION_WARNING")
    assert finding.details["changed_axes"] == ["spatial", "temporal_window"]


# --------------------------------------------------------------------------- D4


@pytest.mark.parametrize("cadence", ["weekly", "monthly"])
@pytest.mark.parametrize(
    "selection",
    [{"seasons": ["JJAS"]}, {"windows": [_window("2022-01-01", "2023-12-31")]}],
    ids=["season", "window"],
)
@pytest.mark.parametrize("context", [SYNTHETIC, OBSERVATIONAL], ids=["synthetic", "observational"])
def test_cadence_with_selection_is_rejected_for_both_paths(cadence, selection, context):
    """Both paths validate through this gate, so neither can start the combination."""
    result = ScientificEvidenceValidator().validate(
        _config("alt", "temporal_window", **_FIVE_YEARS, aggregation=cadence, **selection),
        baseline=_config("base", "baseline", **_FIVE_YEARS),
        context=context,
    )
    assert not result.is_executable
    assert result.overall_outcome is ValidationOutcome.UNSUPPORTED
    assert cadence in result.primary_reason
    assert "bin" in result.primary_reason


# --------------------------------------------------------------------------- D6


@pytest.mark.parametrize(
    "kwargs, plain_id",
    [
        ({"aggregation": "weekly"}, "REP_1"),
        ({"aggregation": "monthly"}, "REP_2"),
        ({"resolution": 0.5}, "REP_3"),
        ({"resolution": 1.0}, "REP_4"),
    ],
)
def test_frozen_identity_is_never_reused_for_a_restricted_calendar(tmp_path: Path, kwargs, plain_id):
    service = OrchestrationService(db_path=tmp_path / "id.db", artifact_dir=tmp_path / "art")
    try:
        plain = _config("plain", "temporal_resolution", **kwargs)
        seasonal = _config("seasonal", "temporal_window", seasons=["JJAS"], **kwargs)
        windowed = _config(
            "windowed", "temporal_window", windows=[_window("2022-01-01", "2023-12-31")], **kwargs
        )
        assert service._resolve_rep_id_for_spec(plain, 1) == plain_id
        assert service._resolve_rep_id_for_spec(seasonal, 1) == "REP_ALT_1"
        assert service._resolve_rep_id_for_spec(windowed, 2) == "REP_ALT_2"
    finally:
        service.shutdown(wait=True)


def test_bin_counts_describe_the_filtered_series():
    daily = _seasonally_diverging_dataset().squeeze("zlev", drop=True)
    monthly = aggregate_temporal_resolution(
        daily,
        target_freq="monthly",
        study_period=StudyPeriod(start_date="2021-01-01", end_date="2023-12-31"),
    )
    assert monthly.attrs["n_temporal_bins"] == 36
    kept = _filter_seasonal_and_windows(monthly, [], ["JJAS"])
    assert kept.sizes["time"] == 12
    assert kept.attrs["n_temporal_bins"] == 12
    assert kept.attrs["valid_temporal_bins"] == 12
    # Daily counts per bin no longer exist after aggregation, so no total is claimed.
    assert "contributing_daily_observations_total" not in kept.attrs
    assert monthly.attrs["n_temporal_bins"] == 36, "input must not be mutated"


def test_sampling_counts_describe_the_kept_days(tmp_path: Path):
    """JJAS at half density reports half of the JJAS observations, not of the full record."""
    registered, _, _, rep_ids = _run_both_paths(
        tmp_path,
        _seasonally_diverging_dataset(),
        _config("base_jjas", "baseline", seasons=["JJAS"]),
        [_config("half", "sampling_density", seasons=["JJAS"], density=0.5)],
        is_synthetic=True,
    )
    coverage = registered.representations[rep_ids["half"]].coverage_diagnostics
    assert coverage["original_observation_count"] == 366 * 16 * 16
    assert coverage["retained_observation_count"] == pytest.approx(366 * 16 * 16 / 2, rel=0.02)


def test_generated_window_candidates_are_labelled_temporal_window():
    base = _config("base", "baseline", **_FIVE_YEARS)
    summary = ControlledRepresentationGenerator().generate(
        base,
        GenerationProtocolRequest(
            spatial_resolutions=[],
            temporal_resolutions=["weekly"],
            temporal_windows=[_window("2022-01-01", "2023-12-31")],
            seasonal_selections=[["JJAS"]],
        ),
        context=OBSERVATIONAL,
    )
    assert summary.rejected_count == 0
    roles = [e.config.dimension_role for e in summary.accepted]
    assert roles == ["temporal_resolution", "temporal_window", "temporal_window"]
    assert len({e.config.name for e in summary.accepted}) == 3

    generator = TemporalRepresentationGenerator()
    assert generator.build_config(base, seasonal_selections=["JJAS"]).dimension_role == "temporal_window"
    assert generator.build_config(base, aggregation="weekly").dimension_role == "temporal_resolution"


# ------------------------------------------------------------------- acceptance


@pytest.mark.integration
@pytest.mark.real_noaa
def test_genuine_oisst_jjas_comparison_agrees_on_both_paths(tmp_path: Path):
    """Acceptance: genuine OISST, JJAS vs JJAS at 0.5 degrees, 610 baseline days, one delta."""
    cache_dir = REPO_ROOT / "data" / "cache"
    dates = pd.date_range("2021-01-01", "2025-12-31", freq="D")
    missing = [d for d in dates if not (cache_dir / f"oisst_bob_{d:%Y%m%d}.nc").exists()]
    if missing:
        pytest.skip(f"NOAA prerequisite missing: {len(missing)}/{len(dates)} daily files absent.")
    ds = assemble_multi_year_dataset(
        start_date="2021-01-01",
        end_date="2025-12-31",
        ingestor=OISSTIngestor(
            config=OceanXSettings(cache_dir=cache_dir, allow_remote_downloads=False)
        ),
        apply_masks=True,
        use_official_mask=True,
        spatial_domain=BoundingBox(**FULL_BBOX),
        allow_download=False,
    )
    assert ds.attrs.get("is_synthetic") == 0
    common = {**_FIVE_YEARS, "bbox": FULL_BBOX, "seasons": ["JJAS"]}
    registered, investigation, replay, rep_ids = _run_both_paths(
        tmp_path,
        ds,
        _config("real_jjas", "baseline", **common),
        [_config("real_jjas_050", "spatial_resolution", **common, resolution=0.5)],
        is_synthetic=False,
        replications=200,
    )
    comp, run = _assert_paths_agree(registered, investigation, rep_ids, "real_jjas_050", 610)
    print(
        f"\nACCEPTANCE registered delta={comp.paired_inference.delta_trend!r} "
        f"investigation delta={run.delta_trend!r} "
        f"baseline trend={investigation.baseline_finding.effect_estimate} "
        f"registered={comp.stability_classification.status.value} "
        f"investigation={run.stability_status} se={run.effective_se} "
        f"replay={replay.replay_tier} max_diff={replay.max_abs_diff}"
    )
    # Value the registered path already produced before the investigation fix.
    assert run.delta_trend == pytest.approx(-4.7832433598016255e-05, abs=1e-10)
    assert run.stability_status == comp.stability_classification.status.value
    for support in (comp.paired_support_summary, run.paired_support_summary):
        assert support["support_relationship"] == "identical_support"
        assert support["shared_timesteps"] == 610
        assert support["is_paired_se"] is True
    assert replay.replay_tier == "EXACT_REPLAY"
