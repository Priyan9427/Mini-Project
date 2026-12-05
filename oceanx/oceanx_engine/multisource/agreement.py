"""Descriptive (non-inferential) agreement between co-located observations.

What this is
------------
A summary of how two independent measurement systems differ over an overlapping
sample: bias, spread, and error magnitude, with explicit acknowledgement that the
pairs are *not* independent draws.

What this is **not**
--------------------
* It is **not** an equivalence test. TOST asks whether a trend difference lies
  inside ``PROT = +/-0.010 degC/yr``; that estimand does not exist for a
  co-located instantaneous temperature sample. Computing a TOST here would be a
  category error, so no test statistic, no p-value, and no ``STABLE`` /
  ``UNSTABLE`` classification is produced.
* It is **not** an RSI input. RSI Option A is defined over representation-pair
  trend comparisons and is not computed here.

Serial dependence
-----------------
Slocum float profiles and hourly mooring samples are strongly autocorrelated in
time and clustered in space. The per-observation variance therefore overstates
the information content of the sample. To make that visible, the summary also
reports the number of independent clusters (distinct platform-days) and a
cluster-level mean delta alongside the pooled statistics. Any confidence interval
reported is explicitly labelled as a naive normal approximation that ignores
serial dependence.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

import numpy as np
from pydantic import BaseModel, Field

from oceanx.oceanx_engine.multisource.harmonization import HarmonizedPair


class DescriptiveAgreement(BaseModel):
    """Non-inferential agreement summary for a co-located sample."""

    method: str = "Descriptive colocated point-vs-grid summary (non-inferential)"
    target_quantity: str = "sea water temperature"
    units: str = "degree_Celsius"

    n_pairs: int = 0
    n_platforms: int = 0
    n_days: int = 0
    n_clusters: int = 0
    depth_min_m: Optional[float] = None
    depth_max_m: Optional[float] = None
    distance_km_max: Optional[float] = None
    distance_km_mean: Optional[float] = None

    mean_delta_c: Optional[float] = None
    median_delta_c: Optional[float] = None
    sd_delta_c: Optional[float] = None
    rmse_c: Optional[float] = None
    mae_c: Optional[float] = None
    min_delta_c: Optional[float] = None
    max_delta_c: Optional[float] = None
    p05_delta_c: Optional[float] = None
    p95_delta_c: Optional[float] = None
    mean_abs_error_c: Optional[float] = None

    naive_ci95_halfwidth_c: Optional[float] = None
    cluster_mean_delta_c: Optional[float] = None
    cluster_sd_delta_c: Optional[float] = None

    per_platform: Dict[str, Dict[str, Optional[float]]] = Field(default_factory=dict)
    per_day: Dict[str, Dict[str, Optional[float]]] = Field(default_factory=dict)
    rejection_notes: List[str] = Field(default_factory=list)

    #: Explicit non-claims, persisted so no downstream consumer can misread this
    #: as a ratified stability result.
    equivalence_claimed: bool = False
    tost_performed: bool = False
    classification: Optional[str] = None
    rsi_computed: bool = False
    inferential_limitation: str = (
        "Pairs are autocorrelated and spatially clustered; this summary does not "
        "support trend-difference equivalence, TOST, RSI, or stability classification."
    )
    cluster_definition: str = "distinct (platform_or_station_id, UTC date)"


def _fmt(value: Optional[float]) -> Optional[float]:
    if value is None or not math.isfinite(value):
        return None
    return round(float(value), 6)


def compute_descriptive_agreement(
    pairs: Sequence[HarmonizedPair],
    rejection_notes: Optional[Sequence[str]] = None,
) -> DescriptiveAgreement:
    """Summarise ``argo/rama - oisst`` differences without inferential claims."""
    result = DescriptiveAgreement(rejection_notes=list(rejection_notes or []))
    if not pairs:
        result.rejection_notes.append("No co-located pairs were available for summary.")
        return result

    deltas = np.asarray([p.delta_c for p in pairs], dtype=float)
    distances = np.asarray([p.distance_km for p in pairs], dtype=float)
    depths = np.asarray([p.depth_m for p in pairs], dtype=float)

    result.n_pairs = int(deltas.size)
    result.n_platforms = len({p.platform_or_station_id for p in pairs})
    result.n_days = len({p.oisst_day for p in pairs})
    result.depth_min_m = _fmt(float(np.min(depths)))
    result.depth_max_m = _fmt(float(np.max(depths)))
    result.distance_km_max = _fmt(float(np.max(distances)))
    result.distance_km_mean = _fmt(float(np.mean(distances)))

    result.mean_delta_c = _fmt(float(np.mean(deltas)))
    result.median_delta_c = _fmt(float(np.median(deltas)))
    result.sd_delta_c = _fmt(float(np.std(deltas, ddof=1))) if deltas.size > 1 else None
    result.rmse_c = _fmt(float(np.sqrt(np.mean(deltas ** 2))))
    result.mae_c = _fmt(float(np.mean(np.abs(deltas))))
    result.mean_abs_error_c = result.mae_c
    result.min_delta_c = _fmt(float(np.min(deltas)))
    result.max_delta_c = _fmt(float(np.max(deltas)))
    result.p05_delta_c = _fmt(float(np.percentile(deltas, 5)))
    result.p95_delta_c = _fmt(float(np.percentile(deltas, 95)))

    # Cluster by (platform, day) to expose serial dependence.
    clusters: Dict[str, List[float]] = {}
    per_day: Dict[str, List[float]] = {}
    per_platform: Dict[str, List[float]] = {}
    for p in pairs:
        clusters.setdefault(f"{p.platform_or_station_id}|{p.oisst_day}", []).append(p.delta_c)
        per_day.setdefault(p.oisst_day, []).append(p.delta_c)
        per_platform.setdefault(p.platform_or_station_id, []).append(p.delta_c)
    result.n_clusters = len(clusters)

    cluster_means = np.asarray([float(np.mean(v)) for v in clusters.values()], dtype=float)
    result.cluster_mean_delta_c = _fmt(float(np.mean(cluster_means)))
    result.cluster_sd_delta_c = (
        _fmt(float(np.std(cluster_means, ddof=1))) if cluster_means.size > 1 else None
    )

    if deltas.size > 1:
        sd = float(np.std(deltas, ddof=1))
        halfwidth = 1.96 * sd / math.sqrt(deltas.size)
        result.naive_ci95_halfwidth_c = _fmt(halfwidth)

    for day, values in sorted(per_day.items()):
        arr = np.asarray(values, dtype=float)
        result.per_day[day] = {
            "n": int(arr.size),
            "mean_delta_c": _fmt(float(np.mean(arr))),
            "sd_delta_c": _fmt(float(np.std(arr, ddof=1))) if arr.size > 1 else None,
        }
    for platform, values in sorted(per_platform.items()):
        arr = np.asarray(values, dtype=float)
        result.per_platform[platform] = {
            "n": int(arr.size),
            "mean_delta_c": _fmt(float(np.mean(arr))),
            "sd_delta_c": _fmt(float(np.std(arr, ddof=1))) if arr.size > 1 else None,
        }

    result.rejection_notes.append(
        f"Pooled n={deltas.size} over {result.n_clusters} independent platform-day clusters; "
        "the pooled standard deviation is an optimistic summary of information content."
    )
    return result
