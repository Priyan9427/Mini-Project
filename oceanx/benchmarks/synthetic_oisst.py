"""
Production synthetic OISST demonstration dataset generator for OceanX.

Clearly separated from real NOAA OISST v2.1 observational ingestion and test fixtures.
Only invoked when an experiment explicitly sets `use_fast_synthetic=True`; never used
as an automatic fallback when real NOAA data is missing or invalid.

Contract & Documented Limitation (DEF-042):
`create_synthetic_oisst_dataset` deterministically (`seed=42`) generates a spatially
varying meridional SST gradient and broadcasts that fixed 2D field identically across
`num_days`. This zero-temporal-variance static-map design is intentional for fast UI
demonstration runs and bit-for-bit historical `< 1e-12` replay compatibility, and
MUST NOT be treated as empirical NOAA OISST v2.1 temporal variability (which is verified
separately under `@pytest.mark.real_noaa`).
"""

from typing import Tuple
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
) -> xr.Dataset:
    """
    Generate a deterministic synthetic OISST v2.1-compatible xarray Dataset
    for explicit interactive demonstration runs (`use_fast_synthetic=True`).

    Note (DEF-042 documented behavior): The generated `sst` array broadcasts a fixed
    spatial gradient (`base_sst`) across all `num_days`, so daily SST variance across
    time is 0.0 °C (yielding degenerate HAC SEs on synthetic demos) while `is_synthetic=1`
    explicitly distinguishes outputs from empirical NOAA observations.
    """
    times = pd.date_range(start=start_date, periods=num_days, freq="D")

    num_lats = int(round((lat_range[1] - lat_range[0]) / res)) + 1
    lats = np.linspace(lat_range[0], lat_range[1], num_lats, dtype=np.float32)
    if not ascending_lat:
        lats = lats[::-1]

    num_lons = int(round((lon_range[1] - lon_range[0]) / res)) + 1
    lons = np.linspace(lon_range[0], lon_range[1], num_lons, dtype=np.float32)
    zlev = np.array([0.0], dtype=np.float32)

    shape = (len(times), len(zlev), len(lats), len(lons))
    rng = np.random.default_rng(seed=42)

    lat_2d = np.abs(lats[:, np.newaxis])
    base_sst = mean_sst - 0.25 * lat_2d + rng.normal(0, 0.2, size=(len(lats), len(lons)))
    sst_data = np.broadcast_to(base_sst[np.newaxis, np.newaxis, :, :], shape).copy()

    lat_mesh, lon_mesh = np.meshgrid(lats, lons, indexing="ij")
    if include_land_cells:
        land_patch = (lat_mesh >= 7.0) & (lat_mesh <= 9.0) & (lon_mesh >= 80.0) & (lon_mesh <= 81.5)
        sst_data[:, :, land_patch] = np.nan

    anom_data = rng.normal(0.0, 0.4, size=shape).astype(np.float32)
    err_data = np.full(shape, 0.25, dtype=np.float32)
    ice_data = np.zeros(shape, dtype=np.float32)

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

    data_vars = {
        "sst": (("time", "zlev", "lat", "lon"), sst_data.astype(np.float32), {
            "long_name": "Daily sea surface temperature",
            "units": "Celsius",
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
        "institution": "OceanX Scientific Platform (Synthetic Benchmark Mode)",
        "is_synthetic": 1,
        "data_source": "Synthetic Benchmark (Deterministic Model)",
        "n_expected_observations": num_days,
        "n_available_observations": num_days,
        "n_missing_observations": 0,
    }

    return xr.Dataset(data_vars=data_vars, coords=coords, attrs=attrs)
