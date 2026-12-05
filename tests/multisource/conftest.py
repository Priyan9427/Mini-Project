"""Bounded, explicitly synthetic fixtures for multisource orchestration tests.

These fixtures are *labelled synthetic* by construction. They exist only to drive
the pipeline deterministically; no test may present them as real ARGO/RAMA
observations. The real-evidence demonstration is produced separately by
``oceanx.oceanx_engine.multisource.experiment`` against the archived NetCDF files.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import numpy as np
import pytest
import xarray as xr

from oceanx.oceanx_engine.multisource.harmonization import OisstDay

BOB_BBOX = {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0}

# Grid deliberately offset by 0.125 deg from the observation so nearest-cell
# snapping is exercised (distance ~19.5 km, within the 25 km tolerance).
OISST_LAT = np.array([10.125, 10.375, 10.625, 10.875])
OISST_LON = np.array([84.125, 84.375, 84.625, 84.875])


def make_argo_erddap_nc(
    path: Path,
    *,
    days: List[str] = ("2024-01-03", "2024-01-04"),
    lat: float = 10.5,
    lon: float = 84.5,
) -> Path:
    """Synthetic ARGO ERDDAP-format file: one 0-5 m profile per supplied day."""
    n = len(days)
    ds = xr.Dataset(
        data_vars={
            "platform_number": (("profile",), np.array(["2902768"] * n)),
            "cycle_number": (("profile",), np.array(list(range(1, n + 1)))),
            "time": (("profile",), np.array([f"{d}T06:00:00" for d in days], dtype="datetime64[s]")),
            "latitude": (("profile",), np.full(n, lat)),
            "longitude": (("profile",), np.full(n, lon)),
            "position_qc": (("profile",), np.array(["1"] * n)),
            "data_mode": (("profile",), np.array(["D"] * n)),
            "rowSize": (("profile",), np.array([2] * n)),
            "pres": (("obs",), np.array([1.0, 3.5] * n)),
            "temp": (("obs",), np.array([28.6, 28.5] * n)),
            "temp_qc": (("obs",), np.array(["1", "1"] * n)),
            "pres_adjusted": (("obs",), np.array([1.02, 3.52] * n)),
            "temp_adjusted": (("obs",), np.array([28.62, 28.52] * n)),
            "temp_adjusted_qc": (("obs",), np.array(["1", "1"] * n)),
            "psal_adjusted": (("obs",), np.array([34.2, 34.2] * n)),
            "psal_adjusted_qc": (("obs",), np.array(["1", "1"] * n)),
        }
    )
    ds.to_netcdf(path)
    return path


def make_rama_hourly_nc(path: Path, *, lat: float = 10.5, lon: float = 84.5) -> Path:
    """Synthetic OceanSITES-style RAMA file with genuine-looking QC flags."""
    ds = xr.Dataset(
        data_vars={
            "site_code": (("timeseries",), np.array(["bob_10n85e"])),
            "wmo_platform_code": (("timeseries",), np.array(["53005"])),
            "latitude": (("timeseries",), np.array([lat])),
            "longitude": (("timeseries",), np.array([lon])),
            "rowSize": (("timeseries",), np.array([2])),
            "timeseriesIndex": (("obs",), np.array([0, 0])),
            "depth": (("obs",), np.array([1.0, 50.0])),
            "time": (("obs",), np.array(
                ["2024-01-03T00:00:00", "2024-01-03T00:00:00"], dtype="datetime64[s]"
            )),
            "TEMP": (("obs",), np.array([28.7, 27.1])),
            "TEMP_QC": (("obs",), np.array([1, 1])),
            "TEMP_DM": (("obs",), np.array(["D", "D"])),
        }
    )
    ds.to_netcdf(path)
    return path


def make_oisst_cache(cache_dir: Path, days: List[str], *, fill: float = 28.0) -> Dict[str, Path]:
    """Synthetic OISST-shaped daily subsets (time, zlev, lat, lon) in Celsius."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    out: Dict[str, Path] = {}
    for day in days:
        sst = np.full((len(OISST_LAT), len(OISST_LON)), fill, dtype=float)
        ds = xr.Dataset(
            data_vars={
                "sst": (("time", "zlev", "lat", "lon"), sst[np.newaxis, np.newaxis, :, :]),
                "anom": (("time", "zlev", "lat", "lon"), np.zeros((1, 1, len(OISST_LAT), len(OISST_LON)))),
                "err": (("time", "zlev", "lat", "lon"), np.full((1, 1, len(OISST_LAT), len(OISST_LON)), 0.1)),
                "ice": (("time", "zlev", "lat", "lon"), np.zeros((1, 1, len(OISST_LAT), len(OISST_LON)))),
            },
            coords={
                "time": np.array([np.datetime64(f"{day}T12:00:00")]),
                "zlev": np.array([0.0]),
                "lat": OISST_LAT,
                "lon": OISST_LON,
            },
        )
        ds["sst"].attrs["units"] = "Celsius"
        path = cache_dir / f"oisst_bob_{day.replace('-', '')}.nc"
        ds.to_netcdf(path)
        out[day] = path
    return out


@pytest.fixture
def synthetic_sources(tmp_path: Path) -> Dict[str, Path]:
    """Create a bounded synthetic sources tree mirroring the real layout."""
    sources = tmp_path / "sources"
    (sources / "argo").mkdir(parents=True)
    (sources / "rama").mkdir(parents=True)
    days = ["2024-01-03", "2024-01-04"]
    make_argo_erddap_nc(sources / "argo" / "argo_TEST_0.0_5.0.nc", days=days)
    make_rama_hourly_nc(sources / "rama" / "rama_hourly_TEST.nc")
    cache = tmp_path / "cache"
    make_oisst_cache(cache, days)
    return {"sources": sources, "cache": cache, "tmp": tmp_path}


@pytest.fixture
def oisst_day() -> OisstDay:
    return OisstDay(
        day="2024-01-03",
        lat=OISST_LAT,
        lon=OISST_LON,
        sst=np.full((len(OISST_LAT), len(OISST_LON)), 28.0),
        units="Celsius",
        source_file="oisst_bob_20240103.nc",
        source_sha256="0" * 64,
    )
