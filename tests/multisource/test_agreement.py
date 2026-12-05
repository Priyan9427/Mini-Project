"""Descriptive agreement must stay descriptive.

The central assertion is a *negative* one: no matter how suggestive the summary
looks, it must never carry an equivalence claim, a TOST statistic, a stability
class, or an RSI value.
"""

from __future__ import annotations

import numpy as np
import pytest

from oceanx.oceanx_engine.multisource.agreement import compute_descriptive_agreement
from oceanx.oceanx_engine.multisource.harmonization import HarmonizedPair


def _pair(delta: float, *, platform: str = "2902768", day: str = "2024-01-03") -> HarmonizedPair:
    return HarmonizedPair(
        observation_id=f"argo:{platform}:{day}:{delta}",
        source_system="argo",
        platform_or_station_id=platform,
        timestamp_utc=f"{day}T06:00:00Z",
        latitude=10.5,
        longitude=84.5,
        depth_m=2.0,
        value=28.0 + delta,
        units="degree_Celsius",
        qc_flag="1",
        qc_state="ACCEPTED_DOCUMENTED",
        data_mode="D",
        source_file="argo.nc",
        source_sha256="a" * 64,
        oisst_day=day,
        oisst_lat=10.375,
        oisst_lon=84.375,
        oisst_sst=28.0,
        oisst_units="degree_Celsius",
        oisst_source_file="oisst.nc",
        distance_km=10.0,
        delta_c=delta,
    )


def test_agreement_never_makes_an_equivalence_claim():
    agreement = compute_descriptive_agreement([_pair(0.1), _pair(-0.1), _pair(0.0)])
    assert agreement.equivalence_claimed is False
    assert agreement.tost_performed is False
    assert agreement.rsi_computed is False
    assert agreement.classification is None
    assert "does not" in agreement.inferential_limitation
    assert "TOST" in agreement.inferential_limitation


def test_bias_and_error_metrics_are_arithmetically_correct():
    deltas = [0.1, -0.2, 0.3, 0.0]
    agreement = compute_descriptive_agreement([_pair(d) for d in deltas])
    assert agreement.n_pairs == 4
    assert agreement.mean_delta_c == pytest.approx(np.mean(deltas), abs=1e-6)
    assert agreement.median_delta_c == pytest.approx(float(np.median(deltas)), abs=1e-6)
    assert agreement.rmse_c == pytest.approx(float(np.sqrt(np.mean(np.square(deltas)))), abs=1e-6)
    assert agreement.mae_c == pytest.approx(float(np.mean(np.abs(deltas))), abs=1e-6)


def test_serial_dependence_is_exposed_as_clusters():
    # 10 observations from two platform-days: the cluster count must be 2.
    pairs = [_pair(0.05 * i, platform="A", day="2024-01-03") for i in range(5)]
    pairs += [_pair(-0.05 * i, platform="A", day="2024-01-04") for i in range(5)]
    agreement = compute_descriptive_agreement(pairs)
    assert agreement.n_pairs == 10
    assert agreement.n_clusters == 2
    assert agreement.n_days == 2
    assert agreement.n_platforms == 1
    assert any("cluster" in n for n in agreement.rejection_notes)


def test_empty_input_produces_no_fabricated_summary():
    agreement = compute_descriptive_agreement([])
    assert agreement.n_pairs == 0
    assert agreement.mean_delta_c is None
    assert agreement.classification is None
    assert agreement.equivalence_claimed is False
    assert agreement.rejection_notes


def test_single_pair_does_not_invent_spread():
    agreement = compute_descriptive_agreement([_pair(0.25)])
    assert agreement.n_pairs == 1
    assert agreement.sd_delta_c is None
    assert agreement.naive_ci95_halfwidth_c is None
    assert agreement.mean_delta_c == pytest.approx(0.25)
