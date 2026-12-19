"""Integrity of the multi-year ingestor's path from download to production cache.

Covers two defects reproduced on 2026-12-17 (docs/FINAL_SPRINT/NETCDF_REGRESSION_REPORT.md):

1. A day that failed scientific validation was left in ``staging/verified`` and
   then imported into the cache as verified.
2. The importer wrote files and ``cache_manifest.json`` without the cache lock,
   losing other writers' entries and recording partial files as verified.

All paths are under ``tmp_path``; the remote is mocked.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.ingestion.cache import NetCDFCache
from scripts import ingest_oisst_multiyear as ingest_mod

DAY = "2021-01-01"
NAME = "oisst_bob_20210101.nc"


def _dataset(day: str = DAY, sst: float = 28.5) -> xr.Dataset:
    lats = np.arange(5.125, 15.0, 0.25, dtype=np.float32)
    lons = np.arange(80.125, 90.0, 0.25, dtype=np.float32)
    shape = (1, len(lats), len(lons))
    dims = ("time", "lat", "lon")
    return xr.Dataset(
        {
            "sst": (dims, np.full(shape, sst, dtype=np.float32)),
            "anom": (dims, np.zeros(shape, dtype=np.float32)),
            "err": (dims, np.full(shape, 0.25, dtype=np.float32)),
            "ice": (dims, np.zeros(shape, dtype=np.float32)),
        },
        coords={"time": pd.date_range(day, periods=1), "lat": lats, "lon": lons},
    )


def _write(path: Path, day: str = DAY, sst: float = 28.5) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    _dataset(day, sst).to_netcdf(path)
    return path


def _engine(tmp_path: Path, payload: Path | None = None) -> ingest_mod.MultiYearIngestionEngine:
    engine = ingest_mod.MultiYearIngestionEngine(
        staging_dir=tmp_path / "staging", cache_dir=tmp_path / "cache", max_workers=1, delay_seconds=0.0
    )

    class _Response:
        status_code = 200
        reason = "OK"

        def iter_content(self, chunk_size: int = 65536):
            assert payload is not None, "unexpected download"
            yield payload.read_bytes()

    engine.session.get = lambda *a, **k: _Response()  # type: ignore[method-assign]
    return engine


def _manifest(tmp_path: Path) -> dict:
    path = tmp_path / "cache" / "cache_manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _sha(path: Path) -> str:
    return NetCDFCache._calculate_sha256(path)


# --- Defect 1: only validated data may be promoted ------------------------------------


def test_day_that_fails_validation_is_never_promoted(tmp_path: Path):
    bad = _write(tmp_path / "remote" / "bad.nc", sst=42.0)
    engine = _engine(tmp_path, bad)

    summary = engine.run_ingestion_batch(DAY, DAY)

    assert (summary["batch_success"], summary["batch_failure"]) == (0, 1)
    assert engine.state["dates"][DAY]["status"] == "FAILED"
    assert not (tmp_path / "staging" / "verified" / NAME).exists()
    assert not (tmp_path / "cache" / NAME).exists()
    assert NAME not in _manifest(tmp_path)

    second = _engine(tmp_path, bad).run_ingestion_batch(DAY, DAY)
    assert second["already_valid_initial"] == 0
    assert second["batch_failure"] == 1


@pytest.mark.parametrize("ledger", ["absent", "failed", "claims_validated"])
def test_bad_file_left_by_an_older_run_is_not_imported(tmp_path: Path, ledger: str):
    """Older versions left rejected files in verified/, and could later record them as VALIDATED."""
    engine = _engine(tmp_path)
    stale = _write(engine.verified_staging_dir / NAME, sst=42.0)
    good = "oisst_bob_20210102.nc"
    _write(engine.verified_staging_dir / good, day="2021-01-02")
    if ledger == "failed":
        engine.state["dates"][DAY] = {"status": "FAILED", "error": "Physical SST out of bounds"}
    elif ledger == "claims_validated":
        engine.state["dates"][DAY] = {
            "status": "VALIDATED",
            "file_size": stale.stat().st_size,
            "sha256": _sha(stale),
            "location": "production_cache",
        }

    engine.import_staged_to_production_cache()

    assert not (tmp_path / "cache" / NAME).exists()
    assert NAME not in _manifest(tmp_path)
    assert engine.state["dates"][DAY]["status"] == "FAILED"
    # One bad day must not block the good ones.
    assert (tmp_path / "cache" / good).exists()
    assert _manifest(tmp_path)[good]["verified"] is True


def test_bad_file_already_in_cache_is_not_trusted_once_the_day_failed(tmp_path: Path):
    """The manifest fast path must not turn a FAILED day back into a VALIDATED one."""
    cached = _write(tmp_path / "cache" / NAME, sst=42.0)
    (tmp_path / "cache" / "cache_manifest.json").write_text(
        json.dumps({NAME: {"key": NAME, "sha256": _sha(cached), "size_bytes": cached.stat().st_size, "checksum_verified": True}}),
        encoding="utf-8",
    )
    engine = _engine(tmp_path, _write(tmp_path / "remote" / "good.nc", sst=28.5))
    engine.state["dates"][DAY] = {"status": "FAILED", "error": "Physical SST out of bounds"}

    summary = engine.run_ingestion_batch(DAY, DAY)

    assert summary["already_valid_initial"] == 0
    assert summary["batch_success"] == 1
    with xr.open_dataset(tmp_path / "cache" / NAME) as ds:
        assert float(ds["sst"].max()) == pytest.approx(28.5, abs=0.01)
    assert _manifest(tmp_path)[NAME]["sha256"] == _sha(tmp_path / "cache" / NAME)


# --- Defect 2: the importer must use the cache's own safety ---------------------------


def test_import_keeps_an_entry_another_writer_adds_meanwhile(tmp_path: Path, monkeypatch):
    engine = _engine(tmp_path)
    _write(engine.verified_staging_dir / NAME)
    other = NetCDFCache(tmp_path / "cache")
    real_copy = shutil.copy2
    fired = []

    def copy_with_concurrent_save(src, dst, **kwargs):
        if not fired:
            fired.append(True)
            other.atomic_save_dataset("other_writer.nc", _dataset())
        return real_copy(src, dst, **kwargs)

    monkeypatch.setattr(shutil, "copy2", copy_with_concurrent_save)
    engine.import_staged_to_production_cache()

    assert fired
    assert {NAME, "other_writer.nc"} <= set(_manifest(tmp_path))
    assert NetCDFCache(tmp_path / "cache").has_valid("other_writer.nc")


def test_interrupted_copy_leaves_no_partial_file_and_a_rerun_completes(tmp_path: Path, monkeypatch):
    engine = _engine(tmp_path)
    src = _write(engine.verified_staging_dir / NAME)
    real_copy = shutil.copy2

    def half_copy(source, dst, **kwargs):
        Path(dst).write_bytes(Path(source).read_bytes()[:5000])
        raise KeyboardInterrupt

    monkeypatch.setattr(shutil, "copy2", half_copy)
    with pytest.raises(KeyboardInterrupt):
        engine.import_staged_to_production_cache()
    assert not (tmp_path / "cache" / NAME).exists()
    assert not list((tmp_path / "cache").glob("*.tmp*"))

    monkeypatch.setattr(shutil, "copy2", real_copy)
    assert engine.import_staged_to_production_cache() == 1
    assert _sha(tmp_path / "cache" / NAME) == _sha(src) == _manifest(tmp_path)[NAME]["sha256"]


def test_truncated_destination_from_an_older_run_is_repaired(tmp_path: Path):
    engine = _engine(tmp_path)
    src = _write(engine.verified_staging_dir / NAME)
    dst = tmp_path / "cache" / NAME
    dst.write_bytes(src.read_bytes()[:5000])
    (tmp_path / "cache" / "cache_manifest.json").write_text(
        json.dumps({NAME: {"key": NAME, "sha256": _sha(src), "size_bytes": 5000, "verified": True, "checksum_verified": True}}),
        encoding="utf-8",
    )

    engine.import_staged_to_production_cache()

    entry = _manifest(tmp_path)[NAME]
    assert _sha(dst) == _sha(src) == entry["sha256"]
    assert entry["size_bytes"] == dst.stat().st_size


def test_damaged_manifest_is_quarantined_and_never_replaced_by_a_shorter_one(tmp_path: Path):
    cache = NetCDFCache(tmp_path / "cache")
    kept = [f"kept_{i}.nc" for i in range(4)]
    for key in kept:
        cache.atomic_save_dataset(key, _dataset())
    engine = _engine(tmp_path)
    _write(engine.verified_staging_dir / NAME)
    (tmp_path / "cache" / "cache_manifest.json").write_text('{"kept_0.nc": {', encoding="utf-8")

    engine.import_staged_to_production_cache()

    assert set(_manifest(tmp_path)) == {*kept, NAME}
    assert list((tmp_path / "cache").glob("cache_manifest.corrupted.*.json"))


def test_import_does_not_replace_a_valid_cached_day(tmp_path: Path):
    """The API may have cached the day itself; its valid file and provenance stay."""
    cache = NetCDFCache(tmp_path / "cache")
    cache.atomic_save_dataset(NAME, _dataset(sst=29.0), source_url="https://example.org/original")
    before = _manifest(tmp_path)[NAME]
    engine = _engine(tmp_path)
    _write(engine.verified_staging_dir / NAME, sst=28.5)

    assert engine.import_staged_to_production_cache() == 0

    after = _manifest(tmp_path)[NAME]
    assert after["sha256"] == before["sha256"] == _sha(tmp_path / "cache" / NAME)
    assert after["source_url"] == "https://example.org/original"
