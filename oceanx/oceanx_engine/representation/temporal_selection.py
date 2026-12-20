"""Calendar arithmetic shared by validation, materialization and support records.

This module depends on nothing else in OceanX, so the validator, the generators
and both execution paths can apply one definition of which days a window or
season keeps, and describe a comparison in one vocabulary.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd


logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

#: Minimum temporal window duration (days) required for seasonal-decomposition
#: in Model A.  Windows shorter than this produce a WARNING but are not
#: rejected outright — the caller decides whether to abort.
_MIN_WINDOW_DAYS: int = 365

#: Default number of seasonal harmonics used in the OLS trend decomposition.
_DEFAULT_SEASONAL_HARMONICS: int = 1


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
    """Expand seasonal codes (e.g. 'JJAS', 'DJF') or integer months into sorted unique calendar months [1..12].

    Parameters
    ----------
    selections:
        Sequence of integer month numbers (1–12) or standard season-code
        strings ('DJF', 'MAM', 'JJA', 'SON', 'JJAS', 'OND', 'ON', 'JF',
        'NDJ').  Integer strings such as '3' are also accepted.

    Returns
    -------
    List[int]
        Sorted, deduplicated list of calendar months (1–12).

    Raises
    ------
    ValueError
        If an integer is outside 1–12 or a string is not a recognised season
        code or month integer.
    """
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


def validate_temporal_windows(
    windows: Sequence[Any],
    *,
    baseline_start: Optional[Union[str, pd.Timestamp]] = None,
    baseline_end: Optional[Union[str, pd.Timestamp]] = None,
    min_days: int = _MIN_WINDOW_DAYS,
) -> None:
    """Validate a sequence of TemporalWindowSpec-like objects before masking.

    Checks performed for every window in ``windows``:

    1. ``end_date`` must be strictly after ``start_date`` (raises
       :exc:`ValueError` with a descriptive message if violated).
    2. The window must overlap the baseline date range
       ``[baseline_start, baseline_end]`` when both are provided; if the window
       falls entirely outside the baseline, raise :exc:`ValueError`.
    3. If the window duration is below ``min_days``, emit a ``WARNING`` log —
       Model A requires at least one full annual cycle (365 days) for seasonal
       decomposition, but short windows are not outright rejected so that
       callers can apply their own gate.

    An INFO message is logged for every window, reporting its duration and
    (when baseline bounds are known) its overlap fraction with the baseline.

    The degenerate edge case where a window exactly spans the entire baseline
    is treated as a valid pass-through — no truncation occurs and no warning
    is raised.

    Parameters
    ----------
    windows:
        Sequence of objects with ``label``, ``start_date``, and ``end_date``
        string attributes (e.g. :class:`TemporalWindowSpec`).
    baseline_start:
        ISO date string or :class:`~pandas.Timestamp` for the first day in the
        baseline dataset (inclusive).  When provided, overlap is validated.
    baseline_end:
        ISO date string or :class:`~pandas.Timestamp` for the last day in the
        baseline dataset (inclusive).  When provided, overlap is validated.
    min_days:
        Minimum acceptable window duration in days (default
        :data:`_MIN_WINDOW_DAYS` = 365).  Windows shorter than this emit a
        WARNING but are not rejected.

    Raises
    ------
    ValueError
        If a window's ``end_date`` is not after ``start_date``, or if the
        window does not overlap the baseline date range when baseline bounds
        are supplied.
    """
    if not windows:
        return

    bl_start: Optional[pd.Timestamp] = (
        pd.Timestamp(baseline_start).normalize() if baseline_start is not None else None
    )
    bl_end: Optional[pd.Timestamp] = (
        pd.Timestamp(baseline_end).normalize() if baseline_end is not None else None
    )
    have_baseline = bl_start is not None and bl_end is not None
    baseline_days = int((bl_end - bl_start).days) + 1 if have_baseline else None

    for win in windows:
        start = pd.Timestamp(win.start_date).normalize()
        end = pd.Timestamp(win.end_date).normalize()
        duration_days = (end - start).days

        if end <= start:
            raise ValueError(
                f"TemporalWindowSpec '{win.label}': end_date ({win.end_date}) must be "
                f"strictly after start_date ({win.start_date})."
            )

        if have_baseline:
            # Overlap check: window must intersect [bl_start, bl_end].
            if end < bl_start or start > bl_end:
                raise ValueError(
                    f"TemporalWindowSpec '{win.label}' ({win.start_date} to "
                    f"{win.end_date}) does not overlap the baseline date range "
                    f"({baseline_start} to {baseline_end})."
                )
            overlap_start = max(start, bl_start)
            overlap_end = min(end, bl_end)
            overlap_days = max(0, (overlap_end - overlap_start).days + 1)
            overlap_frac = overlap_days / baseline_days if baseline_days else 0.0

            if duration_days < min_days:
                logger.warning(
                    "Window '%s' (%s to %s) is only %d days; minimum for seasonal "
                    "decomposition is %d days.",
                    win.label, win.start_date, win.end_date, duration_days, min_days,
                )

            logger.info(
                "Temporal window '%s': %s to %s, duration=%d days, "
                "overlap_fraction_with_baseline=%.3f",
                win.label, win.start_date, win.end_date, duration_days, overlap_frac,
            )
        else:
            if duration_days < min_days:
                logger.warning(
                    "Window '%s' (%s to %s) is only %d days; minimum for seasonal "
                    "decomposition is %d days.",
                    win.label, win.start_date, win.end_date, duration_days, min_days,
                )

            logger.info(
                "Temporal window '%s': %s to %s, duration=%d days.",
                win.label, win.start_date, win.end_date, duration_days,
            )


def temporal_selection_mask(
    times: pd.DatetimeIndex,
    windows: Sequence[Any],
    seasonal_selections: Sequence[Union[int, str]],
) -> np.ndarray:
    """Return a boolean mask selecting timestamps kept by the union of windows intersected with season filters.

    Windows are unioned first (a timestamp is kept if it falls inside *any*
    window), then the seasonal filter is applied as an intersection.  When
    ``windows`` is empty every timestamp passes the window gate.  When
    ``seasonal_selections`` is empty every timestamp passes the season gate.
    If a window exactly spans the entire ``times`` range the mask is all-True
    — this is treated as a valid identity pass-through.

    Each window is validated via :func:`validate_temporal_windows` before
    masking.  Baseline bounds are derived from the ``times`` index so overlap
    and duration checks have access to the actual series range.

    Parameters
    ----------
    times:
        Monotonic :class:`~pandas.DatetimeIndex` of observation timestamps.
    windows:
        Sequence of objects with ``label``, ``start_date``, and ``end_date``
        string attributes (e.g. :class:`TemporalWindowSpec`).
    seasonal_selections:
        Sequence of integer month numbers (1–12) or season-code strings.

    Returns
    -------
    np.ndarray
        Boolean array of shape ``(len(times),)``; ``True`` for kept timestamps.
    """
    naive = times.tz_localize(None) if times.tz is not None else times
    keep = np.ones(len(naive), dtype=bool)
    if windows:
        # Derive baseline bounds from the actual series for validation.
        bl_start: Optional[pd.Timestamp] = naive.min() if len(naive) > 0 else None
        bl_end: Optional[pd.Timestamp] = naive.max() if len(naive) > 0 else None
        validate_temporal_windows(
            windows,
            baseline_start=bl_start,
            baseline_end=bl_end,
        )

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
