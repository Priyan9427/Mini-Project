"""Calendar arithmetic shared by validation, materialization and support records.

This module depends on nothing else in OceanX, so the validator, the generators
and both execution paths can apply one definition of which days a window or
season keeps, and describe a comparison in one vocabulary.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd


SEASON_MONTH_MAP: Dict[str, List[int]] = {
    "DJF": [12, 1, 2],
    "MAM": [3, 4, 5],
    "JJA": [6, 7, 8],
    "SON": [9, 10, 11],
    "JJAS": [6, 7, 8, 9],
    "OND": [10, 11, 12],
    "ON": [10, 11],
    "JF": [1, 2],
    "NDJ": [11, 12, 1],
}

#: Observational trends need at least one full annual cycle between the first
#: and last kept day. Same value as the runtime identifiability gate.
MIN_OBSERVATIONAL_SPAN_DAYS = 365.25


def resolve_seasonal_months(selections: Sequence[Union[int, str]]) -> List[int]:
    """Expand seasonal codes (e.g. 'JJAS', 'DJF') or integer months into sorted unique calendar months [1..12]."""
    months: set[int] = set()
    for item in selections:
        if isinstance(item, int):
            if 1 <= item <= 12:
                months.add(item)
            else:
                raise ValueError(f"Invalid calendar month: {item}")
        else:
            code = str(item).strip().upper()
            if code in SEASON_MONTH_MAP:
                months.update(SEASON_MONTH_MAP[code])
            elif code.isdigit() and 1 <= int(code) <= 12:
                months.add(int(code))
            else:
                raise ValueError(f"Unknown season code {item!r}.")
    return sorted(months)


def temporal_selection_mask(
    times: pd.DatetimeIndex,
    windows: Sequence[Any],
    seasonal_selections: Sequence[Union[int, str]],
) -> np.ndarray:
    """True for each timestamp kept by the union of windows, intersected with the seasons."""
    naive = times.tz_localize(None) if times.tz is not None else times
    keep = np.ones(len(naive), dtype=bool)
    if windows:
        in_window = np.zeros(len(naive), dtype=bool)
        for win in windows:
            start = pd.Timestamp(win.start_date).normalize()
            end_exclusive = pd.Timestamp(win.end_date).normalize() + pd.Timedelta(days=1)
            in_window |= np.asarray((naive >= start) & (naive < end_exclusive), dtype=bool)
        keep &= in_window
    if seasonal_selections:
        keep &= np.isin(naive.month, resolve_seasonal_months(seasonal_selections))
    return keep


def sampling_identity(representation: Any) -> Optional[Tuple[float, Any, Any]]:
    """Which observations a sampling specification keeps. ``None`` means all of them."""
    density = representation.sampling_density
    if density is None or float(density) >= 1.0 - 1e-9:
        return None
    return float(density), representation.sampling_strategy, representation.sampling_seed


def _calendar_relationship(n_baseline: int, n_alternative: int, n_shared: int) -> Optional[str]:
    """Name a calendar difference between two same-cadence series, or None if there is none."""
    if n_shared == n_baseline == n_alternative:
        return None
    if n_shared == 0:
        return "disjoint_calendar_support"
    if n_shared == n_alternative:
        return "restricted_calendar_support"
    if n_shared == n_baseline:
        return "expanded_calendar_support"
    return "partially_overlapping_calendar_support"


def build_paired_support_summary(
    times_baseline: Any,
    times_alternative: Any,
    *,
    is_same_cadence: bool,
    is_same_sampling: bool,
    is_same_domain: bool,
    is_nested_subdomain: bool,
    effective_paired_sample_size: Optional[int],
    se_method: Optional[str],
) -> Dict[str, Any]:
    """State what a comparison actually compared.

    ``support_relationship`` is ``identical_support`` only when domain, calendar,
    cadence and sampling all match. Otherwise every difference is named and
    joined with ``+``, so one never hides another.

    ``shared_timesteps`` is a real intersection of timestamps. It is ``None``
    across cadences, where a weekly mean labelled with a Monday is not the same
    observation as that Monday's daily value. ``is_paired_se`` says whether the
    uncertainty used for classification came from pairing the two series.
    """
    base = pd.DatetimeIndex(pd.to_datetime(times_baseline)).unique()
    alt = pd.DatetimeIndex(pd.to_datetime(times_alternative)).unique()
    shared = int(len(base.intersection(alt))) if is_same_cadence else None

    differences: List[str] = []
    if not is_same_domain:
        differences.append("nested_subdomain" if is_nested_subdomain else "different_spatial_domain")
    calendar = (
        "same_calendar_different_cadence"
        if shared is None
        else _calendar_relationship(len(base), len(alt), shared)
    )
    if calendar is not None:
        differences.append(calendar)
    if not is_same_sampling:
        differences.append("subsampled_observations")

    if shared is None:
        paired_timesteps = (
            int(effective_paired_sample_size) if effective_paired_sample_size is not None else len(alt)
        )
    elif effective_paired_sample_size is not None:
        # Days missing from either series cannot have been paired.
        paired_timesteps = min(shared, int(effective_paired_sample_size))
    else:
        paired_timesteps = shared

    return {
        "paired_unit": (
            "daily_regional_mean_series" if is_same_cadence else "cross_cadence_regional_mean_series"
        ),
        "paired_timesteps": paired_timesteps,
        "baseline_timesteps": int(len(base)),
        "alternative_timesteps": int(len(alt)),
        "shared_timesteps": shared,
        "is_same_cadence": bool(is_same_cadence),
        "is_paired_se": se_method in ("paired", "method_b"),
        "support_relationship": "+".join(differences) or "identical_support",
    }
