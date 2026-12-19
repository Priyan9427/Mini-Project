"""
Deterministic synthetic dataset generators for OceanX V2 testing.
Simulates NOAA OISST v2.1 structure, coordinates, variables, and land masks.
Vectorized for sub-millisecond execution.
"""

from datetime import datetime
from pathlib import Path
from typing import Optional, Sequence, Tuple
import numpy as np
import pandas as pd
import xarray as xr


def create_synthetic_oisst_dataset(
    start_date: str = "2021-01-01",
    num_days: int = 2,
    lat_range: Tuple[float, float] = (5.125, 14.875),
    lon_range: Tuple[float, float] = (80.125, 89.875),
    res: float = 0.25,
    ascending_lat: bool = True,
    mean_sst: float = 28.0,
    include_land_cells: bool = True,
    corrupt_units: bool = False,
    substitute_anomaly: bool = False,
    corrupt_res: bool = False,
    time_varying_ocean_missing: bool = False,
) -> xr.Dataset:
    """
    Create a deterministic synthetic OISST v2.1 xarray Dataset.
    """
    # Coordinates
    times = pd.date_range(start=start_date, periods=num_days, freq="D")
    
    num_lats = int(round((lat_range[1] - lat_range[0]) / res)) + 1
    if corrupt_res:
        # Create 0.50° grid spacing instead of 0.25°
        num_lats_corrupt = max(3, num_lats // 2)
        lats = np.linspace(lat_range[0], lat_range[1], num_lats_corrupt, dtype=np.float32)
    else:
        lats = np.linspace(lat_range[0], lat_range[1], num_lats, dtype=np.float32)

    if not ascending_lat:
        lats = lats[::-1]

    num_lons = int(round((lon_range[1] - lon_range[0]) / res)) + 1
    lons = np.linspace(lon_range[0], lon_range[1], num_lons, dtype=np.float32)

    zlev = np.array([0.0], dtype=np.float32)

    # Data array shape: (time, zlev, lat, lon)
    shape = (len(times), len(zlev), len(lats), len(lons))

    # Deterministic pseudo-random generator
    rng = np.random.default_rng(seed=42)

    # Base SST field: latitude temperature gradient + small noise
    lat_2d = np.abs(lats[:, np.newaxis])
    base_sst = mean_sst - 0.25 * lat_2d + rng.normal(0, 0.2, size=(len(lats), len(lons)))
    
    # Expand to 4D
    sst_data = np.broadcast_to(base_sst[np.newaxis, np.newaxis, :, :], shape).copy()

    # If substituting anomaly, values are near 0.0 (-1.5 to +1.5)
    if substitute_anomaly:
        sst_data = rng.normal(0.0, 0.5, size=shape).astype(np.float32)

    # Vectorized permanent land mask
    lat_mesh, lon_mesh = np.meshgrid(lats, lons, indexing="ij")
    if include_land_cells:
        land_patch = (lat_mesh >= 7.0) & (lat_mesh <= 9.0) & (lon_mesh >= 80.0) & (lon_mesh <= 81.5)
        sst_data[:, :, land_patch] = np.nan

    # Vectorized time-varying missing observations over ocean cells (day 1 only)
    if time_varying_ocean_missing and len(times) > 1:
        cloud_patch = (lat_mesh >= 12.0) & (lat_mesh <= 13.0) & (lon_mesh >= 85.0) & (lon_mesh <= 86.0)
        sst_data[1, :, cloud_patch] = np.nan  # NaN on day 1, finite on day 0

    # Anomaly, error, and ice fields
    anom_data = rng.normal(0.0, 0.4, size=shape).astype(np.float32)
    err_data = np.full(shape, 0.25, dtype=np.float32)
    ice_data = np.zeros(shape, dtype=np.float32)

    # Mask land in all variables
    land_mask = np.isnan(sst_data)
    anom_data[land_mask] = np.nan
    err_data[land_mask] = np.nan
    ice_data[land_mask] = np.nan

    coords = {
        "time": times,
        "zlev": zlev,
        "lat": lats,
        "lon": lons,
    }

    units_val = "Fahrenheit" if corrupt_units else "Celsius"

    data_vars = {
        "sst": (("time", "zlev", "lat", "lon"), sst_data.astype(np.float32), {
            "long_name": "Daily sea surface temperature",
            "units": units_val,
            "valid_min": -300,
            "valid_max": 4500,
        }),
        "anom": (("time", "zlev", "lat", "lon"), anom_data, {
            "long_name": "Daily sea surface temperature anomalies",
            "units": "Celsius",
            "valid_min": -1200,
            "valid_max": 1200,
        }),
        "err": (("time", "zlev", "lat", "lon"), err_data, {
            "long_name": "Estimated error standard deviation of analysed_sst",
            "units": "Celsius",
            "valid_min": 0,
            "valid_max": 1000,
        }),
        "ice": (("time", "zlev", "lat", "lon"), ice_data, {
            "long_name": "Sea ice concentration",
            "units": "%",
            "valid_min": 0,
            "valid_max": 100,
        }),
    }

    attrs = {
        "Conventions": "CF-1.6, ACDD-1.3",
        "title": "Synthetic NOAA/NCEI 1/4 Degree Daily Optimum Interpolation SST v2.1",
        "id": f"synthetic-oisst-{start_date}.nc",
        "institution": "OceanX Testing Framework",
        "is_synthetic": 1,
        "data_source": "Synthetic Benchmark (Deterministic Model)",
        "n_expected_observations": num_days,
        "n_available_observations": num_days,
        "n_missing_observations": 0,
    }

    return xr.Dataset(data_vars=data_vars, coords=coords, attrs=attrs)


def create_official_mask_oisst_dataset(
    mask: xr.DataArray,
    date: str,
    valid_fraction: float = 1.0,
    mean_sst: float = 28.5,
    include_aux_vars: bool = True,
) -> xr.Dataset:
    """
    Create one deterministic daily OISST-shaped dataset aligned to the official NOAA mask.

    SST is finite exactly on admitted ocean cells (mask == 1), so coverage computed
    against the official mask is 100% when ``valid_fraction`` is 1.0. Auxiliary
    variables (anom/err/ice) are included by default so the same fixture also
    exercises the real dataset-assembly path.
    """
    lats = np.asarray(mask.lat.values, dtype=np.float32)
    lons = np.asarray(mask.lon.values, dtype=np.float32)
    ocean = np.asarray(mask.values) == 1
    shape = (1, 1, len(lats), len(lons))

    sst = np.full(shape, mean_sst, dtype=np.float32)
    sst[0, 0, ~ocean] = np.nan
    if valid_fraction < 1.0:
        ocean_coords = np.argwhere(ocean)
        n_to_mask = int(len(ocean_coords) * (1.0 - valid_fraction))
        for r, c in ocean_coords[:n_to_mask]:
            sst[0, 0, r, c] = np.nan

    data_vars = {
        "sst": (
            ("time", "zlev", "lat", "lon"),
            sst,
            {"long_name": "Daily sea surface temperature", "units": "Celsius"},
        ),
    }

    if include_aux_vars:
        anom = np.zeros(shape, dtype=np.float32)
        anom[0, 0, ~ocean] = np.nan
        err = np.full(shape, 0.25, dtype=np.float32)
        err[0, 0, ~ocean] = np.nan
        ice = np.zeros(shape, dtype=np.float32)
        ice[0, 0, ~ocean] = np.nan
        data_vars.update(
            {
                "anom": (
                    ("time", "zlev", "lat", "lon"),
                    anom,
                    {"long_name": "Daily sea surface temperature anomalies", "units": "Celsius"},
                ),
                "err": (
                    ("time", "zlev", "lat", "lon"),
                    err,
                    {"long_name": "Estimated error standard deviation", "units": "Celsius"},
                ),
                "ice": (
                    ("time", "zlev", "lat", "lon"),
                    ice,
                    {"long_name": "Sea ice concentration", "units": "%"},
                ),
            }
        )

    return xr.Dataset(
        data_vars=data_vars,
        coords={
            "time": pd.date_range(date, periods=1, freq="D"),
            "zlev": np.array([0.0], dtype=np.float32),
            "lat": lats,
            "lon": lons,
        },
        attrs={
            "title": "Synthetic NOAA/NCEI OISST v2.1 Test Fixture",
            "institution": "OceanX Testing Framework",
            "is_synthetic": 1,
            "data_source": "Synthetic Test Fixture",
            "n_expected_observations": 1,
            "n_available_observations": 1,
            "n_missing_observations": 0,
        },
    )


def populate_synthetic_oisst_cache(
    cache_dir: Path,
    dates: Sequence[str],
    mask: Optional[xr.DataArray] = None,
    mean_sst: float = 28.5,
) -> Path:
    """
    Populate a NetCDF cache with deterministic synthetic daily files and a manifest.

    When ``mask`` is supplied the files are aligned to the official NOAA land-sea
    mask; otherwise the default synthetic OISST land patch is used. Files are
    written through :class:`NetCDFCache` so the manifest and SHA-256 checksums are
    genuine and exercise the same integrity path as production writes.
    """
    from oceanx.oceanx_engine.ingestion.cache import NetCDFCache

    cache_path = Path(cache_dir)
    cache = NetCDFCache(cache_dir=cache_path)
    for date in dates:
        if mask is not None:
            ds = create_official_mask_oisst_dataset(mask, date, mean_sst=mean_sst)
        else:
            ds = create_synthetic_oisst_dataset(start_date=date, num_days=1, mean_sst=mean_sst)
        try:
            cache.atomic_save_dataset(
                f"oisst_bob_{date.replace('-', '')}.nc",
                ds,
                source_url="internal://synthetic_test_fixture",
                extra_metadata={"date": date, "synthetic": True},
            )
        finally:
            ds.close()
    return cache_path


def create_synthetic_harmonic_dataset(
    start_date: str = "2021-01-01",
    num_years: float = 3.0,
    beta_0: float = 28.5,
    beta_1: float = 0.35,
    beta_2: float = 1.20,
    beta_3: float = 0.80,
    noise_std: float = 0.0,
    lat_range: Tuple[float, float] = (5.125, 14.875),
    lon_range: Tuple[float, float] = (80.125, 89.875),
    res: float = 0.25,
    include_land: bool = True,
    include_transient_gaps: bool = False,
    seed: int = 42,
) -> Tuple[xr.Dataset, dict]:
    """
    Generate synthetic SST dataset with known ground-truth harmonic parameters.

    y(t) = beta_0 + beta_1 * t + beta_2 * cos(2*pi*t) + beta_3 * sin(2*pi*t) + noise

    Returns:
    --------
    Tuple[xr.Dataset, dict]:
        (synthetic_dataset, ground_truth_parameters)
    """
    num_days = int(round(num_years * 365.25))
    times = pd.date_range(start=start_date, periods=num_days, freq="D")
    N = len(times)

    num_lats = int(round((lat_range[1] - lat_range[0]) / res)) + 1
    lats = np.linspace(lat_range[0], lat_range[1], num_lats, dtype=np.float32)

    num_lons = int(round((lon_range[1] - lon_range[0]) / res)) + 1
    lons = np.linspace(lon_range[0], lon_range[1], num_lons, dtype=np.float32)

    # Time coordinate in fractional solar years
    t = np.arange(N, dtype=np.float64) / 365.25
    omega = 2.0 * np.pi

    # Base harmonic series (1D time)
    base_signal = (
        beta_0
        + beta_1 * t
        + beta_2 * np.cos(omega * t)
        + beta_3 * np.sin(omega * t)
    )

    rng = np.random.default_rng(seed=seed)

    # Broadcast to 3D: (time, lat, lon)
    shape = (N, len(lats), len(lons))
    sst_data = np.broadcast_to(base_signal[:, np.newaxis, np.newaxis], shape).copy()

    if noise_std > 0.0:
        noise = rng.normal(0.0, noise_std, size=shape)
        sst_data += noise

    # Add land mask if requested
    lat_mesh, lon_mesh = np.meshgrid(lats, lons, indexing="ij")
    if include_land:
        land_patch = (lat_mesh >= 7.0) & (lat_mesh <= 9.0) & (lon_mesh >= 80.0) & (lon_mesh <= 81.5)
        sst_data[:, land_patch] = np.nan

    # Add transient missing observations if requested
    if include_transient_gaps and N > 10:
        # e.g., missing 5 days on an ocean cell
        ocean_lat_idx = len(lats) // 2
        ocean_lon_idx = len(lons) // 2
        sst_data[5:10, ocean_lat_idx, ocean_lon_idx] = np.nan

    amplitude = np.sqrt(beta_2**2 + beta_3**2)
    phase_rad = np.arctan2(beta_3, beta_2)
    t_annual = (phase_rad / (2.0 * np.pi)) % 1.0
    day_of_peak = (t_annual * 365.25) + 1.0

    ground_truth = {
        "beta_0": beta_0,
        "beta_1": beta_1,
        "beta_2": beta_2,
        "beta_3": beta_3,
        "amplitude": float(amplitude),
        "phase_radians": float(phase_rad),
        "day_of_peak": float(day_of_peak),
        "period_days": 365.25,
        "start_date": start_date,
        "num_days": N,
    }

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst_data.astype(np.float32), {
                "long_name": "Sea surface temperature",
                "units": "Celsius",
            }),
        },
        coords={
            "time": times,
            "lat": lats,
            "lon": lons,
        },
        attrs={
            "title": "Synthetic Harmonic Benchmark Dataset",
            "ground_truth_model": "HarmonicRegression",
        },
    )

    return ds, ground_truth


#: Ground truth of the opt-in time-varying E2E fixture. ``full_chain.spec.ts`` reads
#: these numbers from here, so the test and the generator cannot drift apart.
TREND_ANNUAL_E2E_TRUTH = {
    "south_trend_degC_per_yr": 0.15,
    "north_trend_degC_per_yr": 0.25,
    "split_latitude_degN": 10.0,
    "annual_amplitude_degC": 1.20,
    "annual_peak_fraction_of_year": 0.30,
    "noise_std_degC": 0.05,
    "noise_ar1": 0.5,
    "noise_seed": 20261217,
}


def create_synthetic_trend_annual_oisst_dataset(
    start_date: str = "2021-01-01",
    num_days: int = 2,
    lat_range: Tuple[float, float] = (5.125, 14.875),
    lon_range: Tuple[float, float] = (80.125, 89.875),
    res: float = 0.25,
    **base_kwargs,
) -> xr.Dataset:
    """
    Time-varying counterpart of the static synthetic OISST generator.

    SST = static field + zone trend * t + annual cycle + daily AR(1) zone noise, with
    one trend south of 10N and a larger one north of it. The zone contrast is a planted
    representation sensitivity: the full domain and a northern subdomain have
    different, known trends. Coordinates, attributes and auxiliary variables come
    from :func:`create_synthetic_oisst_dataset`, so only ``sst`` differs. The stock
    land patch is off by default because the engine applies the official NOAA mask;
    :func:`trend_annual_true_regional_trend` gives the true trend under that mask.
    """
    truth = TREND_ANNUAL_E2E_TRUTH
    base_kwargs.setdefault("include_land_cells", False)
    ds = create_synthetic_oisst_dataset(
        start_date=start_date,
        num_days=num_days,
        lat_range=lat_range,
        lon_range=lon_range,
        res=res,
        **base_kwargs,
    )
    years = np.arange(num_days, dtype=np.float64) / 365.25
    annual = truth["annual_amplitude_degC"] * np.cos(
        2.0 * np.pi * (years - truth["annual_peak_fraction_of_year"])
    )

    phi = truth["noise_ar1"]
    innovations = np.random.default_rng(truth["noise_seed"]).normal(
        0.0, truth["noise_std_degC"] * np.sqrt(1.0 - phi**2), size=(num_days, 2)
    )
    noise = np.empty((num_days, 2), dtype=np.float64)
    previous = np.zeros(2)
    for i, step in enumerate(innovations):
        previous = phi * previous + step
        noise[i] = previous

    zone = (ds["lat"].values.astype(np.float64) > truth["split_latitude_degN"]).astype(int)
    zone_trend = np.array([truth["south_trend_degC_per_yr"], truth["north_trend_degC_per_yr"]])
    signal = years[:, np.newaxis] * zone_trend[zone] + annual[:, np.newaxis] + noise[:, zone]
    sst = ds["sst"].values.astype(np.float64) + signal[:, np.newaxis, :, np.newaxis]
    ds["sst"] = (ds["sst"].dims, sst.astype(np.float32), ds["sst"].attrs)
    ds.attrs["synthetic_profile"] = "trend_annual"
    return ds


def trend_annual_true_regional_trend(
    mask: xr.DataArray,
    lat_min: float = -90.0,
    lat_max: float = 90.0,
) -> float:
    """
    Area-weighted true trend of the time-varying fixture over ocean cells of ``mask``.

    Computed from the planted zone trends and cos(latitude) weights only. It does not
    call any OceanX estimator, so a test can compare the two.
    """
    truth = TREND_ANNUAL_E2E_TRUTH
    lats = mask["lat"].values.astype(np.float64)
    inside = (lats > lat_min) & (lats < lat_max)
    ocean_cells = (mask.values == 1).sum(axis=1) * inside
    weights = np.cos(np.deg2rad(lats)) * ocean_cells
    zone_trend = np.where(
        lats > truth["split_latitude_degN"],
        truth["north_trend_degC_per_yr"],
        truth["south_trend_degC_per_yr"],
    )
    return float((weights * zone_trend).sum() / weights.sum())
