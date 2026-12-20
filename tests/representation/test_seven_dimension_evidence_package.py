"""Contract and integrity tests for the seven-dimension genuine evidence package.

The package under ``docs/evidence/seven_dimension_representation_evidence/`` is
the persisted output of ``scripts/execute_seven_dimension_representation_evidence.py``.
These tests intentionally use only the Python standard library so they can run
without importing pandas/oceanx; they verify the package as a data artifact:

* required files, deterministic canonical JSON/LF serialization, no wall-clock
  or random fields (genuine observation timestamps are preserved);
* per-file and bundle checksums and deterministic input digests;
* genuine-observational markers, no synthetic inputs, no OISST depth fabrication;
* ARGO bias-correction dependency disclosure and non-independence of ARGO-OISST;
* honest capability statuses (5 executable, 1 partial, 1 schema-only, inference blocked);
* retained rejected probes, guard exceptions and blocked experiments;
* preserved stale deterministic payload text versus disclosed corrected values.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_PACKAGE_DIR = _REPO_ROOT / "docs" / "evidence" / "seven_dimension_representation_evidence"
_SCRIPT_PATH = _REPO_ROOT / "scripts" / "execute_seven_dimension_representation_evidence.py"

_REQUIRED_FILES = {
    "README.md",
    "experiment_manifest.json",
    "failure_exclusion_report.json",
    "implementation_matrix.json",
    "integrity_checksums.json",
    "reproducibility_report.json",
    "results.json",
}
_JSON_FILES = _REQUIRED_FILES - {"README.md"}

_EXPECTED_BUNDLE_SHA256 = (
    "30880f71db414b19dfe5912027f4b19f516317e763e6907adb338984c922d56c"
)
_EXPECTED_SCRIPT_SHA256 = (
    "a53cf1b6210e20bede2b64677f92c5034af00d98273b89cd71f7dc2aab9ce23c"
)
_EXPECTED_MULTISOURCE_PAYLOAD_SHA256 = (
    "0196203173e3e5a4e189137a1ebfc1c1d5ee13439f4cea3423b7e743617a5d2c"
)
_COMMITTED_MULTISOURCE_PAYLOAD_SHA256 = (
    "c70948b5dedba71aee49ab377597e56807d52c9d1b10b372aa440a5027e09fb3"
)

_BANNED_WALL_CLOCK_KEYS = {
    "assembly_timestamp",
    "cached_at_utc",
    "created_at",
    "evaluated_at_utc",
    "execution_metadata",
    "generated_at_utc",
    "ingested_at_utc",
    "updated_at_utc",
    "validated_at_utc",
    "validation_id",
}

_CANONICAL_DIMENSIONS = (
    "spatial_resolution",
    "temporal_resolution",
    "sampling_density",
    "temporal_window",
    "spatial_subdomain",
    "depth_regime",
    "source_composition",
)

_EXPECTED_CAPABILITY = {
    "spatial_resolution": "IMPLEMENTED_AND_EXECUTABLE",
    "temporal_resolution": "IMPLEMENTED_AND_EXECUTABLE",
    "sampling_density": "IMPLEMENTED_AND_EXECUTABLE",
    "temporal_window": "IMPLEMENTED_AND_EXECUTABLE",
    "spatial_subdomain": "IMPLEMENTED_AND_EXECUTABLE",
    "depth_regime": "PARTIALLY_IMPLEMENTED",
    "source_composition": "SCHEMA_ONLY",
}

_EXPECTED_ACCEPTED_CONFIG_IDS = {
    "ALT_SPATIAL_0P50": "evcfg_47651c9bfbf6084c",
    "ALT_SPATIAL_1P00": "evcfg_e3420f73ec8e7dc8",
    "ALT_TEMPORAL_WEEKLY": "evcfg_a909b5637a8bfae5",
    "ALT_TEMPORAL_MONTHLY": "evcfg_f8f868808304c89c",
    "ALT_SAMPLING_0P50": "evcfg_40ba45bbb145447b",
    "ALT_SUBDOMAIN_6N14N_82E88E": "evcfg_50d6c10f9d60beb2",
    "ALT_WINDOW_JJAS": "evcfg_60382b6da34338a1",
    "ALT_WINDOW_2022_2023": "evcfg_6e0be980e30a145b",
}

_EXPECTED_TRENDS = {
    "REP_0": 0.08073837867954167,
    "ALT_SPATIAL_0P50": 0.08070413505627522,
    "ALT_SPATIAL_1P00": 0.08074831741337239,
    "ALT_TEMPORAL_WEEKLY": 0.0794423089124886,
    "ALT_TEMPORAL_MONTHLY": 0.08181790003136553,
    "ALT_SAMPLING_0P50": 0.0804796051553334,
    "ALT_SUBDOMAIN_6N14N_82E88E": 0.08438293420573093,
    "ALT_WINDOW_JJAS": 0.040763514100126436,
    "ALT_WINDOW_2022_2023": 0.2642972055885008,
}

_EXPECTED_STABILITY_STATUS = {
    "REP_0_vs_ALT_SPATIAL_0P50": "STABLE",
    "REP_0_vs_ALT_SPATIAL_1P00": "STABLE",
    "REP_0_vs_ALT_TEMPORAL_WEEKLY": "INCONCLUSIVE",
    "REP_0_vs_ALT_TEMPORAL_MONTHLY": "INCONCLUSIVE",
    "REP_0_vs_ALT_SAMPLING_0P50": "STABLE",
    "REP_0_vs_ALT_SUBDOMAIN_6N14N_82E88E": "STABLE",
    "REP_0_vs_ALT_WINDOW_JJAS": "INCONCLUSIVE",
    "REP_0_vs_ALT_WINDOW_2022_2023": "INCONCLUSIVE",
}

_EXPECTED_DEPTH_SLICE_CONFIG_IDS = {
    "BIN_0_5": "evcfg_64f3d34eebd31cb8",
    "BIN_5_20": "evcfg_340fbf7f49ac4e3c",
    "BIN_20_50": "evcfg_c274df6a2ef513bb",
    "BIN_50_100": "evcfg_d28dbaae9916a436",
    "BIN_100_200": "evcfg_774881746c1f9fcb",
    "BIN_200_500": "evcfg_f97ae362aef5d203",
    "BIN_500_2000": "evcfg_a656c24b1efae363",
}

_EXPECTED_DEPTH_BIN_COUNTS = {
    "BIN_0_5": 294,
    "BIN_5_20": 372,
    "BIN_20_50": 254,
    "BIN_50_100": 425,
    "BIN_100_200": 854,
    "BIN_200_500": 1329,
    "BIN_500_2000": 4613,
}

_EXPECTED_SOURCE_CONFIG_IDS = {
    "argo_individual": "evcfg_06e7ac0e84b39f6c",
    "rama_2021_individual": "evcfg_d9a59ce5cba0d418",
    "rama_2024_individual": "evcfg_1846cc704fe321ed",
    "oisst_argo_descriptive": "evcfg_831d173ae30b1ee1",
    "oisst_argo_fusion": "evcfg_5b3eb7424a48ba09",
    "all_sources_descriptive": "evcfg_360dc024435ed6b7",
    "oisst_argo_rama2021": "evcfg_69db21fb79e56ba9",
    "oisst_argo_rama2024": "evcfg_97210ae4a8464d5e",
}

_EXPECTED_SOURCE_STANDALONE_OUTCOMES = {
    "argo_individual": "UNSUPPORTED",
    "rama_2021_individual": "INVALID",
    "rama_2024_individual": "UNSUPPORTED",
    "oisst_argo_descriptive": "WARNING",
    "oisst_argo_fusion": "UNSUPPORTED",
    "all_sources_descriptive": "NOT_COMPARABLE",
    "oisst_argo_rama2021": "NOT_COMPARABLE",
    "oisst_argo_rama2024": "NOT_COMPARABLE",
}

_EXPECTED_LOO_CONFIG_IDS = {
    "loo_exclude_noaa_oisst": "evcfg_d55f68d4dd78de1b",
    "loo_exclude_argo": "evcfg_3331646260ba8015",
}

_OISST_DEPTH_REFUSAL = (
    "Cannot manufacture depth-resolved observations from surface-only satellite "
    "dataset 'noaa_oisst_v21_bob' (~0.2 m OISST SST)."
)


def _strict_loads(raw: str):
    def _reject_constant(value: str):
        raise ValueError(f"non-finite JSON constant not allowed: {value}")

    return json.loads(raw, parse_constant=_reject_constant)


@pytest.fixture(scope="module")
def package_raw() -> dict[str, str]:
    assert _PACKAGE_DIR.is_dir(), f"evidence package missing: {_PACKAGE_DIR}"
    return {
        path.name: path.read_text(encoding="utf-8")
        for path in sorted(_PACKAGE_DIR.iterdir())
        if path.is_file()
    }


@pytest.fixture(scope="module")
def package_json(package_raw: dict[str, str]) -> dict[str, dict]:
    return {
        name: _strict_loads(package_raw[name])
        for name in sorted(_JSON_FILES)
    }


@pytest.fixture(scope="module")
def results(package_json: dict[str, dict]) -> dict:
    return package_json["results.json"]


@pytest.fixture(scope="module")
def manifest(package_json: dict[str, dict]) -> dict:
    return package_json["experiment_manifest.json"]


@pytest.fixture(scope="module")
def failure_report(package_json: dict[str, dict]) -> dict:
    return package_json["failure_exclusion_report.json"]


@pytest.fixture(scope="module")
def matrix(package_json: dict[str, dict]) -> dict:
    return package_json["implementation_matrix.json"]


@pytest.fixture(scope="module")
def reproducibility(package_json: dict[str, dict]) -> dict:
    return package_json["reproducibility_report.json"]


def _walk(obj, path: str = ""):
    if isinstance(obj, dict):
        for key, value in obj.items():
            child = f"{path}/{key}"
            yield child, key, value
            yield from _walk(value, child)
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            child = f"{path}/{index}"
            yield child, None, value
            yield from _walk(value, child)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# Package presence, determinism and serialization
# ---------------------------------------------------------------------------


def test_package_contains_exactly_the_required_files(package_raw: dict[str, str]):
    assert set(package_raw) == _REQUIRED_FILES
    for name, raw in package_raw.items():
        assert raw, f"{name} is empty"
        assert "\r" not in raw, f"{name} must use LF line endings"
        assert raw.endswith("\n"), f"{name} must end with a single trailing newline"
        assert not raw.endswith("\n\n"), f"{name} must not have a trailing blank line"


def test_json_files_are_canonical_sorted_utf8_without_non_finite_values(
    package_raw: dict[str, str],
    package_json: dict[str, dict],
):
    for name, payload in package_json.items():
        expected = (
            json.dumps(
                payload,
                indent=2,
                sort_keys=True,
                ensure_ascii=False,
                allow_nan=False,
            )
            + "\n"
        )
        assert package_raw[name] == expected, f"{name} is not canonical sorted JSON"


def test_no_wall_clock_random_or_absolute_host_paths_in_json(
    package_json: dict[str, dict],
):
    for name, payload in package_json.items():
        for path, key, value in _walk(payload):
            if key is not None:
                assert key not in _BANNED_WALL_CLOCK_KEYS, f"{name}:{path} is wall-clock"
            if isinstance(value, str):
                assert not re.match(r"^[A-Za-z]:[\\/]", value), f"{name}:{path} absolute path"
                assert "/Users/" not in value and "\\Users\\" not in value
                assert "AppData" not in value


def test_genuine_observation_timestamps_are_preserved(results: dict):
    timestamps = [
        value
        for path, key, value in _walk(results)
        if key == "timestamp_utc" and isinstance(value, str)
    ]
    assert timestamps, "genuine observation timestamps must not be stripped"
    sample = results["depth_regime_evidence"]["source_records"]["argo_combined"]
    profile_timestamps = [
        summary["timestamp_utc"] for summary in sample["profile_summaries"]
    ]
    assert profile_timestamps and all(value.endswith("Z") for value in profile_timestamps)
    assert any(value.startswith("2024-01-") for value in profile_timestamps)


# ---------------------------------------------------------------------------
# Checksums and deterministic input digests
# ---------------------------------------------------------------------------


def test_integrity_checksums_match_every_file_and_bundle(
    package_raw: dict[str, str],
    package_json: dict[str, dict],
):
    integrity = package_json["integrity_checksums.json"]
    assert integrity["algorithm"] == "sha256"
    assert set(integrity["files"]) == _REQUIRED_FILES - {"integrity_checksums.json"}

    for name, expected_digest in integrity["files"].items():
        actual = _sha256_bytes(package_raw[name].encode("utf-8"))
        assert actual == expected_digest, f"checksum mismatch for {name}"

    canonical_bundle = json.dumps(
        {"files": integrity["files"], "inputs": integrity["inputs"]},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    assert _sha256_bytes(canonical_bundle) == integrity["bundle_sha256"]
    assert integrity["bundle_sha256"] == _EXPECTED_BUNDLE_SHA256


def test_deterministic_input_digests_match_repository_files(
    package_json: dict[str, dict],
):
    integrity_inputs = package_json["integrity_checksums.json"]["inputs"]
    repro_inputs = package_json["reproducibility_report.json"]["input_digests"]
    assert integrity_inputs == repro_inputs

    # Git may check the script out with CRLF on Windows; the digest is of the LF form.
    script_bytes = _SCRIPT_PATH.read_bytes().replace(b"\r\n", b"\n")
    assert integrity_inputs["script_sha256"] == _EXPECTED_SCRIPT_SHA256
    assert _sha256_bytes(script_bytes) == _EXPECTED_SCRIPT_SHA256

    assert integrity_inputs["oisst_source_cache_subset_sha256"] == (
        "92dc35b3c0a96d75509c0ac6534a347d9a69c3bb7c78974992d68fab23e1e673"
    )


@pytest.mark.real_noaa
def test_input_digests_match_the_locally_cached_observations(
    package_json: dict[str, dict],
):
    """Needs ``data/sources``, which is git-ignored, so CI cannot run this.

    The tracked OISST cache manifest is checked here too: its digest was taken
    from a CRLF working copy and does not match an LF checkout.
    """
    integrity_inputs = package_json["integrity_checksums.json"]["inputs"]
    for entry in integrity_inputs["source_netcdf_files"]:
        source = _REPO_ROOT / entry["path"]
        assert source.is_file(), f"missing source file {entry['path']}"
        data = source.read_bytes()
        assert len(data) == entry["bytes"]
        assert _sha256_bytes(data) == entry["sha256"]

    for key in (
        "oisst_cache_manifest",
        "argo_source_cache_manifest",
        "rama_source_cache_manifest",
    ):
        entry = integrity_inputs[key]
        manifest_path = _REPO_ROOT / entry["path"]
        assert _sha256_bytes(manifest_path.read_bytes()) == entry["actual_sha256"]
        assert entry["entry_count"] > 0


# ---------------------------------------------------------------------------
# Implementation matrix and governance honesty
# ---------------------------------------------------------------------------


def test_implementation_matrix_covers_all_seven_dimensions_honestly(matrix: dict):
    assert set(matrix["dimensions"]) == set(_CANONICAL_DIMENSIONS)
    assert matrix["capability_report"] == _EXPECTED_CAPABILITY
    assert matrix["capability_summary_counts"] == {
        "dimensions_total": 7,
        "implemented_and_executable": 5,
        "partially_implemented": 1,
        "schema_only": 1,
        "unsupported": 0,
        "statistical_inference_blocked_dimensions": 2,
    }
    assert matrix["legacy_api_keys_preserved"] == {
        "in_situ_argo": "UNSUPPORTED",
        "depth_representation": "UNSUPPORTED",
        "multi_sensor_satellite": "UNSUPPORTED",
    }
    assert matrix["governance_and_statistical_controls_preserved"] == {
        "calibration_gate_status": "CALIBRATION_NOT_ACCEPTED",
        "operational_governance_status": "INCONCLUSIVE",
        "prot_threshold_degc_per_year": 0.01,
        "scientifically_validated_count": 0,
        "selection_status_overclaimed": False,
        "thresholds_relaxed": False,
    }

    for dimension in _CANONICAL_DIMENSIONS:
        entry = matrix["dimensions"][dimension]
        assert entry["implementation_status"] == _EXPECTED_CAPABILITY[dimension]
        # A schema-only dimension must not claim that a change of it was executed.
        materialized = "NO" if _EXPECTED_CAPABILITY[dimension] == "SCHEMA_ONLY" else "YES"
        for field in ("implementation_proved", "execution_proved"):
            assert entry[field] == materialized, f"{dimension}.{field}"
        for field in ("genuine_evidence_proved", "reproducibility_proved"):
            assert entry[field] == "YES", f"{dimension}.{field}"
        assert entry["evidence_scope"]
        assert entry["evidence_references"]

        if _EXPECTED_CAPABILITY[dimension] == "IMPLEMENTED_AND_EXECUTABLE":
            assert entry["statistical_inference_blocked"] == "NO"
            assert entry["blocker_reasons"] == []
            assert entry["experiment_representation_ids"]
        else:
            assert entry["statistical_inference_blocked"] == "YES"
            assert entry["blocker_reasons"], f"{dimension} must state blockers"
            assert entry["evidence_scope"].startswith("descriptive_ingestion_qc_validation")
            assert entry["experiment_representation_ids"] == []

    assert "five dimensions execute" in matrix["evidence_scope"]
    assert "statistical inference explicitly blocked" in matrix["evidence_scope"]


def test_readme_status_matrix_and_disclosures_match_matrix(
    package_raw: dict[str, str],
    matrix: dict,
):
    readme = package_raw["README.md"]
    assert "5 IMPLEMENTED_AND_EXECUTABLE, 1 PARTIALLY_IMPLEMENTED, 1 SCHEMA_ONLY, 0 UNSUPPORTED" in readme
    assert "ARGO" in readme and "bias correction" in readme
    assert "not independent source validation" in readme
    for dimension in _CANONICAL_DIMENSIONS:
        entry = matrix["dimensions"][dimension]
        row = (
            f"| `{dimension}` | {entry['implementation_status']} | "
            f"{entry['evidence_scope']} | {entry['implementation_proved']} | {entry['execution_proved']} | YES | YES | "
            f"{entry['statistical_inference_blocked']} |"
        )
        assert row in readme, f"README matrix row mismatch for {dimension}"


# ---------------------------------------------------------------------------
# Manifest, accepted representations and stability results
# ---------------------------------------------------------------------------


def test_experiment_manifest_declares_genuine_inputs_and_configs(manifest: dict):
    assert manifest["baseline_representation_id"] == "REP_0"
    assert manifest["baseline_config"]["config_id"] == "evcfg_89d9be73e9ffeba4"
    assert manifest["repo_base_commit"] == "a7328db1da4cfaa78dfc37b3f7204a4bda5da9b5"
    assert manifest["domain_bbox"] == {
        "lat_min": 5.0,
        "lat_max": 15.0,
        "lon_min": 80.0,
        "lon_max": 90.0,
    }
    assert manifest["study_period"]["start_date"] == "2021-01-01"
    assert manifest["study_period"]["end_date"] == "2025-12-31"
    assert manifest["replay_command"].startswith(
        ".venv/Scripts/python.exe scripts/execute_seven_dimension_representation_evidence.py"
    )

    accepted = {item["config"]["config_id"] for item in manifest["accepted_representations"]}
    assert len(manifest["accepted_representations"]) == 8
    assert accepted == set(_EXPECTED_ACCEPTED_CONFIG_IDS.values())

    probes = {
        probe["config"]["config_id"]: probe
        for probe in manifest["rejected_and_unsupported_probes"]
    }
    assert set(probes) == {
        "evcfg_b3b373573c816180",
        "evcfg_61641956e6eaea54",
        "evcfg_b4df921f42339ec6",
        "evcfg_a338ec9b5842b2fa",
        "evcfg_ea6f7dbb01e7aca8",
    }
    assert {
        config_id: (probe["outcome"], probe["is_executable"])
        for config_id, probe in probes.items()
    } == {
        "evcfg_b3b373573c816180": ("UNSUPPORTED", False),
        "evcfg_61641956e6eaea54": ("INVALID", False),
        "evcfg_b4df921f42339ec6": ("INVALID", False),
        "evcfg_a338ec9b5842b2fa": ("INVALID", False),
        "evcfg_ea6f7dbb01e7aca8": ("UNSUPPORTED", False),
    }

    assert {
        name: entry["config"]["config_id"]
        for name, entry in manifest["depth_slice_configs"].items()
    } == _EXPECTED_DEPTH_SLICE_CONFIG_IDS
    assert {
        name: entry["config_id"]
        for name, entry in manifest["source_composition_configs"].items()
    } == _EXPECTED_SOURCE_CONFIG_IDS
    assert {
        entry["config_id"]
        for entry in manifest["leave_one_source_out_configs"].values()
    } == set(_EXPECTED_LOO_CONFIG_IDS.values())

    inputs = manifest["genuine_observational_inputs"]
    assert inputs["noaa_oisst_v21"]["is_synthetic"] == 0
    assert inputs["noaa_oisst_v21"]["is_surface_only"] is True
    assert inputs["noaa_oisst_v21"]["daily_cache_files"] == 1826
    assert "including ARGO" in inputs["noaa_oisst_v21"]["argo_bias_correction_dependency"]
    assert "not independent source validation" in inputs["noaa_oisst_v21"]["argo_bias_correction_dependency"]
    assert inputs["argo"]["accepted_observations"] == 8152
    assert inputs["rama"]["accepted_observations"] == {
        "rama_2021": 0,
        "rama_2024": 1141,
    }
    assert len(inputs["argo"]["files"]) == 3
    assert len(inputs["rama"]["files"]) == 2


def test_results_preserve_baseline_and_genuine_oisst_sweep(results: dict):
    baseline = results["baseline"]
    assert baseline["config"]["config_id"] == "evcfg_89d9be73e9ffeba4"
    assert baseline["validation"]["overall_outcome"] == "VALID"
    assert baseline["validation"]["is_executable"] is True
    assert baseline["non_imputation_verified"] is True
    assert baseline["dataset_attrs"]["is_synthetic"] == 0
    assert baseline["dataset_attrs"]["source_cache_subset_sha256"] == (
        "92dc35b3c0a96d75509c0ac6534a347d9a69c3bb7c78974992d68fab23e1e673"
    )
    assert baseline["coverage"]["grid_shape"] == [40, 40]
    assert baseline["coverage"]["timestep_count"] == 1826
    assert baseline["coverage"]["valid_observations"] == 2770042
    assert baseline["series_summary"]["first_timestamp"] == "2021-01-01"
    assert baseline["series_summary"]["last_timestamp"] == "2025-12-31"

    regional = baseline["regional_summary"]
    assert regional["eligible_ocean_cells"] == 1517
    assert regional["excluded_cell_count"] == 83
    assert regional["exclusion_reasons"] == {"permanent_land": 83}
    assert regional["effective_ocean_area_km2"] == pytest.approx(
        1152651.6589879193, rel=1e-12
    )

    hac = baseline["hac"]
    assert hac["trend"] == pytest.approx(_EXPECTED_TRENDS["REP_0"], abs=1e-12)
    assert hac["hac_se"] == pytest.approx(0.025396492828889436, abs=1e-12)
    assert hac["p_value"] == pytest.approx(0.0015020642962593701, abs=1e-12)
    assert hac["amplitude"] == pytest.approx(0.7207642169376748, abs=1e-12)
    assert hac["phase_radians"] == pytest.approx(2.8356121154859815, abs=1e-12)
    assert hac["r_squared"] == pytest.approx(0.44060131500621413, abs=1e-12)
    assert hac["rmse"] == pytest.approx(0.5832170905933795, abs=1e-12)
    assert hac["t_stat"] == pytest.approx(3.1791152905844866, abs=1e-12)
    assert hac["ci_95_lower"] == pytest.approx(0.03092907918444418, abs=1e-12)
    assert hac["ci_95_upper"] == pytest.approx(0.13054767817463916, abs=1e-12)

    assert set(results["representations"]) == set(_EXPECTED_ACCEPTED_CONFIG_IDS)
    for rep_id, expected_trend in _EXPECTED_TRENDS.items():
        if rep_id == "REP_0":
            continue
        rep = results["representations"][rep_id]
        assert rep["config"]["config_id"] == _EXPECTED_ACCEPTED_CONFIG_IDS[rep_id]
        assert rep["hac"]["trend"] == pytest.approx(expected_trend, abs=1e-12)
        assert rep["non_imputation_verified"] is True
        assert rep["dataset_attrs"]["is_synthetic"] == 0
        assert rep["validation"]["is_executable"] is True
        expected_outcome = "WARNING" if rep_id == "ALT_SUBDOMAIN_6N14N_82E88E" else "VALID"
        assert rep["validation"]["overall_outcome"] == expected_outcome

    assert results["representations"]["ALT_TEMPORAL_WEEKLY"]["series_summary"] == {
        "first_timestamp": "2020-12-28",
        "last_timestamp": "2025-12-29",
        "n_timesteps": 262,
    }
    assert results["representations"]["ALT_TEMPORAL_MONTHLY"]["series_summary"]["n_timesteps"] == 60
    assert results["representations"]["ALT_WINDOW_JJAS"]["series_summary"]["n_timesteps"] == 610
    assert results["representations"]["ALT_WINDOW_2022_2023"]["series_summary"]["n_timesteps"] == 730
    for rep_id, rep in results["representations"].items():
        gate = rep["identifiability_gate"]
        assert gate["is_valid"] is True, rep_id
        assert gate["temporal_span_days"] >= gate["required_span_days"], rep_id
    assert results["representations"]["ALT_SPATIAL_0P50"]["coverage"]["grid_shape"] == [20, 20]
    assert results["representations"]["ALT_SPATIAL_1P00"]["coverage"]["grid_shape"] == [10, 10]
    assert results["representations"]["ALT_SUBDOMAIN_6N14N_82E88E"]["coverage"]["grid_shape"] == [32, 24]


def test_stability_classifications_and_subdomain_qualification(results: dict):
    comparisons = results["comparisons"]
    assert set(comparisons) == set(_EXPECTED_STABILITY_STATUS)
    for comparison_id, expected_status in _EXPECTED_STABILITY_STATUS.items():
        comparison = comparisons[comparison_id]
        classification = comparison["stability_classification"]
        assert classification["status"] == expected_status
        assert classification["prot_threshold"] == 0.01
        delta = classification["delta_trend"]
        alt_id = comparison["alternative_id"]
        expected_delta = _EXPECTED_TRENDS[alt_id] - _EXPECTED_TRENDS["REP_0"]
        assert delta == pytest.approx(expected_delta, abs=1e-12)

    subdomain = comparisons["REP_0_vs_ALT_SUBDOMAIN_6N14N_82E88E"]
    assert subdomain["paired_support_summary"]["support_relationship"] == "nested_subdomain"
    assert subdomain["calendar_overlap_days"] == 1826
    assert subdomain["stability_classification"]["status"] == "STABLE"

    assert comparisons["REP_0_vs_ALT_TEMPORAL_WEEKLY"]["calendar_overlap_days"] == 1823
    assert comparisons["REP_0_vs_ALT_TEMPORAL_MONTHLY"]["calendar_overlap_days"] == 1795
    assert comparisons["REP_0_vs_ALT_WINDOW_JJAS"]["calendar_overlap_days"] == 1583
    assert comparisons["REP_0_vs_ALT_WINDOW_2022_2023"]["calendar_overlap_days"] == 730
    for comparison_id, shared_days in (
        ("REP_0_vs_ALT_WINDOW_JJAS", 610),
        ("REP_0_vs_ALT_WINDOW_2022_2023", 730),
    ):
        support = comparisons[comparison_id]["paired_support_summary"]
        assert support["support_relationship"] == "restricted_calendar_support"
        assert support["shared_timesteps"] == shared_days
        assert support["is_paired_se"] is False

    rsi = results["rsi"]
    assert rsi["rsi_final"] == pytest.approx(0.5802624429625265, abs=1e-12)
    assert rsi["rsi_raw"] == pytest.approx(0.5802624429625265, abs=1e-12)
    assert rsi["has_directional_reversal"] is False
    assert rsi["reversal_penalty_applied"] is False

    governance = results["governance_status"]
    assert governance["operational_governance_status"] == "INCONCLUSIVE"
    assert governance["calibration_gate_status"] == "CALIBRATION_NOT_ACCEPTED"  # read-only evidence JSON
    assert governance["scientifically_validated_count"] == 0
    assert governance["prot_threshold_degc_per_year"] == 0.01


# ---------------------------------------------------------------------------
# Depth regime: genuine ARGO/RAMA, QC, conversion, bins, blocked inference
# ---------------------------------------------------------------------------


def test_depth_regime_uses_genuine_argo_rama_and_discloses_exclusions(
    results: dict,
    failure_report: dict,
):
    depth = results["depth_regime_evidence"]
    ranges = depth["argo_observed_ranges"]
    assert ranges["accepted_observations"] == 8152
    assert ranges["depth_min_m"] == 0.0
    assert ranges["depth_max_m"] == pytest.approx(2014.6957, abs=1e-6)
    assert ranges["pressure_min_dbar"] == 0.0
    assert ranges["pressure_max_dbar"] == 2036.0
    assert ranges["pressure_to_depth_conversion"] == "saunders_fofonoff_1976"

    argo_record = depth["source_records"]["argo_combined"]
    assert argo_record["platform_or_station_count"] == 18
    assert argo_record["profile_count"] == 57
    temporal = argo_record["temporal_extent"]
    assert temporal["unique_dates"] == 23
    assert temporal["start_utc"].startswith("2024-01-")
    assert temporal["end_utc"].startswith("2024-01-")
    assert depth["source_records"]["argo_per_file_brief"]
    assert [entry["accepted_observation_objects"] for entry in depth["source_records"]["argo_per_file_brief"]] == [
        574,
        1422,
        8152,
    ]

    bins = depth["explicit_vertical_bins"]
    assert len(bins) == 7
    assert {entry["bin_id"]: entry["measurement_count"] for entry in bins} == (
        _EXPECTED_DEPTH_BIN_COUNTS
    )
    for entry in bins:
        assert entry["min_depth_m"] < entry["max_depth_m"]
        assert entry["measurement_count"] == entry["valid_measurement_count"]
        assert entry["unique_profiles_or_stations"] == 57
        assert entry["has_missing_gap"] is False
        assert entry["units"] == "degree_Celsius"

    accounting = depth["explicit_vertical_bin_accounting"]
    assert accounting["accepted_observations_total"] == 8152
    assert accounting["sum_binned_accepted_observations"] == 8141
    assert accounting["accepted_deeper_than_2000m_outside_explicit_bins"] == 11
    assert sum(_EXPECTED_DEPTH_BIN_COUNTS.values()) == 8141

    # Rejected observations and QC accounting are retained in the failure report.
    qc = failure_report["observation_and_source_exclusions"]["argo_combined_qc_accounting"]
    assert qc["total_raw_measurements"] == 10159
    assert qc["accepted_measurements"] == 8152
    assert qc["rejected_qc_measurements"] == 11
    assert qc["rejected_duplicate_records"] == 1996
    assert qc["adjusted_measurement_count"] == 7184
    assert qc["raw_fallback_measurement_count"] == 968
    assert qc["data_mode_counts"] == {"D": 8826, "R": 1333}
    assert qc["qc_flag_counts"] == {"1": 10148, "3": 8, "4": 3}
    assert qc["valid_fraction"] == pytest.approx(0.8024, abs=1e-9)

    rama_2021 = depth["source_records"]["rama_2021"]
    assert rama_2021["qc_accounting"]["accepted_measurements"] == 0
    assert rama_2021["qc_accounting"]["total_raw_measurements"] == 735
    assert rama_2021["qc_accounting"]["rejected_missing_or_nan"] == 734
    assert rama_2021["qc_accounting"]["rejected_qc_unavailable"] == 1

    rama_2024 = depth["source_records"]["rama_2024"]
    assert rama_2024["qc_accounting"]["accepted_measurements"] == 1141
    assert rama_2024["temporal_extent"]["start_utc"] == "2024-01-01T00:00:00Z"
    assert rama_2024["temporal_extent"]["end_utc"] == "2024-01-03T23:00:00Z"
    assert rama_2024["temporal_extent"]["unique_dates"] == 3
    assert (
        rama_2024["spatial_extent"]["lat_min"],
        rama_2024["spatial_extent"]["lat_max"],
        rama_2024["spatial_extent"]["lon_min"],
        rama_2024["spatial_extent"]["lon_max"],
    ) == (-8.0, -8.0, 65.0, 65.0)

    deeper = failure_report["observation_and_source_exclusions"]["argo_combined_depth_accounting"]
    assert deeper["accepted_observations"] == 8152
    assert deeper["explicit_seven_bin_sum"] == 8141
    assert deeper["accepted_deeper_than_2000m_outside_explicit_bins"] == 11


def test_depth_slices_and_inference_are_explicitly_blocked(
    results: dict,
    failure_report: dict,
):
    depth = results["depth_regime_evidence"]
    slices = depth["descriptive_depth_slices"]
    assert set(slices) == set(_EXPECTED_DEPTH_SLICE_CONFIG_IDS)
    for bin_id, expected_count in _EXPECTED_DEPTH_BIN_COUNTS.items():
        slice_record = slices[bin_id]
        assert slice_record["config"]["config_id"] == _EXPECTED_DEPTH_SLICE_CONFIG_IDS[bin_id]
        assert slice_record["validation_outcome"] == "UNSUPPORTED"
        assert slice_record["statistical_inference_status"] == "BLOCKED"
        # The generator issues the same content-derived ID as the reissue step.
        assert (
            slice_record["raw_output_config_id_before_reissue"]
            == _EXPECTED_DEPTH_SLICE_CONFIG_IDS[bin_id]
        )
        assert slice_record["validation_reasons"]
        assert slice_record["summary"]["retained_observation_count"] == expected_count
        provenance = slice_record["provenance"]
        assert provenance["output_config_id"] == _EXPECTED_DEPTH_SLICE_CONFIG_IDS[bin_id]
        assert provenance["reissued_output_config_id"] == _EXPECTED_DEPTH_SLICE_CONFIG_IDS[bin_id]
        assert provenance["validation_outcome"] == "UNSUPPORTED"

    refusal = depth["oisst_subsurface_refusal"]
    assert refusal == {
        "raised_exception_type": "ValueError",
        "raised_message": _OISST_DEPTH_REFUSAL,
        "refused": True,
    }
    assert (
        failure_report["observation_and_source_exclusions"]["oisst_subsurface_depth_refusal"]["refused"]
        is True
    )

    feasibility = depth["trend_estimand_feasibility"]
    assert feasibility["argo_combined"]["trend_estimand_verdict"] == (
        "UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE"
    )
    assert feasibility["argo_combined"]["unique_dates"] == 23
    assert feasibility["argo_combined"]["observed_span_days"] == pytest.approx(30.418, abs=1e-6)
    assert feasibility["argo_combined"]["annual_cycle_coverage_fraction"] == pytest.approx(
        0.08328, abs=1e-9
    )
    assert feasibility["rama_2021"]["trend_estimand_verdict"] == (
        "UNSUPPORTED_INSUFFICIENT_OBSERVATIONS"
    )
    assert feasibility["rama_2024"]["trend_estimand_verdict"] == (
        "UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE"
    )

    compatibility = depth["compatibility_reports"]
    assert compatibility["argo_combined_vs_oisst"]["overall_status"] == (
        "COMPATIBLE_WITH_LIMITATIONS"
    )
    assert compatibility["argo_combined_vs_oisst"]["statistical_inference_supported"] is False
    assert compatibility["rama_2021_vs_oisst"]["overall_status"] == "NOT_COMPATIBLE"
    assert compatibility["rama_2024_vs_oisst"]["overall_status"] == "NOT_COMPATIBLE"
    assert depth["blocked_statistical_inference"]["status"] == "BLOCKED"
    assert depth["blocked_statistical_inference"]["reasons"]


# ---------------------------------------------------------------------------
# Source composition: genuine validation, descriptive colocation, disclosure
# ---------------------------------------------------------------------------


def test_source_composition_validation_outcomes_and_loo_guards(
    results: dict,
    failure_report: dict,
):
    source = results["source_composition_evidence"]
    configs = source["configurations"]
    assert set(configs) == set(_EXPECTED_SOURCE_CONFIG_IDS)
    for name, expected_id in _EXPECTED_SOURCE_CONFIG_IDS.items():
        entry = configs[name]
        assert entry["config"]["config_id"] == expected_id
        assert entry["standalone_validation"]["overall_outcome"] == (
            _EXPECTED_SOURCE_STANDALONE_OUTCOMES[name]
        )

    assert configs["oisst_argo_descriptive"]["standalone_validation"]["is_executable"] is True
    for name in ("argo_individual", "oisst_argo_fusion", "rama_2024_individual"):
        assert configs[name]["standalone_validation"]["is_executable"] is False
    assert configs["rama_2021_individual"]["standalone_validation"]["is_executable"] is False
    assert configs["all_sources_descriptive"]["vs_baseline_validation"]["overall_outcome"] == (
        "NOT_COMPARABLE"
    )

    loo_by_excluded = {
        entry["excluded_source"]: entry for entry in source["leave_one_source_out"]
    }
    assert set(loo_by_excluded) == {"noaa_oisst_v21_bob", "argo_99b925edd63a"}
    exclude_oisst = loo_by_excluded["noaa_oisst_v21_bob"]
    assert exclude_oisst["config"]["config_id"] == "evcfg_d55f68d4dd78de1b"
    assert exclude_oisst["retained_sources"] == ["argo_99b925edd63a"]
    assert exclude_oisst["standalone_validation"]["overall_outcome"] == "UNSUPPORTED"

    exclude_argo = loo_by_excluded["argo_99b925edd63a"]
    assert exclude_argo["config"]["config_id"] == "evcfg_3331646260ba8015"
    assert exclude_argo["retained_sources"] == ["noaa_oisst_v21_bob"]
    assert exclude_argo["standalone_validation"]["overall_outcome"] == "VALID"
    assert exclude_argo["standalone_validation"]["is_executable"] is True

    duplicate_guard = source["duplicate_source_guard"]
    assert duplicate_guard["guard_triggered"] is True
    assert duplicate_guard["raised_exception_type"] == "ValueError"
    assert "Duplicate source_dataset_id" in duplicate_guard["raised_message"]
    assert (
        failure_report["observation_and_source_exclusions"]["duplicate_source_guard"]["guard_triggered"]
        is True
    )

    assert source["independent_source_validation"] is False
    disclosure = source["noaa_oisst_argo_dependency_disclosure"]
    assert disclosure["independent_source_validation"] is False
    assert "bias correction" in disclosure["statement"]
    assert "including ARGO" in disclosure["statement"]
    assert "not independent source validation" in disclosure["statement"]

    blocked = source["blocked_statistical_inference"]
    assert blocked["status"] == "BLOCKED"
    assert {entry["status"] for entry in blocked["experiments"]} == {"UNSUPPORTED"}
    assert {entry["experiment"] for entry in blocked["experiments"]} >= {
        "source_removal_trend_stability",
        "cross_sensor_fusion_and_tost",
    }


def test_descriptive_multisource_payload_preserves_stale_text_and_discloses_corrections(
    results: dict,
    failure_report: dict,
    reproducibility: dict,
):
    source = results["source_composition_evidence"]
    descriptive = source["descriptive_multisource_experiment"]
    assert descriptive["deterministic_payload_sha256"] == _EXPECTED_MULTISOURCE_PAYLOAD_SHA256
    payload = descriptive["deterministic_payload"]
    assert payload["deterministic_payload_sha256"] == _EXPECTED_MULTISOURCE_PAYLOAD_SHA256
    assert (
        reproducibility["input_integrity_notes"]["deterministic_payload_reference"][
            "deterministic_payload_sha256"
        ]
        == _EXPECTED_MULTISOURCE_PAYLOAD_SHA256
    )
    assert payload["ratified_baseline_days"] == 1826
    assert payload["data_provenance_labels"] == {
        "argo_surface": "REAL_OBSERVATION",
        "colocated_pairs": "DERIVED_OR_HARMONIZED_OBSERVATION",
        "noaa_oisst": "REAL_OBSERVATION",
        "rama_2021": "REAL_OBSERVATION",
        "rama_2024": "REAL_OBSERVATION",
    }

    agreement = payload["statistical_outputs"]["descriptive_agreement"]
    assert agreement["n_pairs"] == 294
    assert agreement["n_days"] == 23
    assert agreement["n_clusters"] == 57
    assert agreement["n_platforms"] == 18
    assert agreement["mean_delta_c"] == pytest.approx(0.070436, abs=1e-9)
    assert agreement["cluster_mean_delta_c"] == pytest.approx(0.073837, abs=1e-9)
    assert agreement["rmse_c"] == pytest.approx(0.257068, abs=1e-9)
    assert agreement["mae_c"] == pytest.approx(0.166129, abs=1e-9)
    assert agreement["depth_min_m"] == 0.0
    assert agreement["depth_max_m"] == pytest.approx(4.972, abs=1e-9)
    assert agreement["equivalence_claimed"] is False
    assert agreement["classification"] is None
    assert "TOST" in agreement["inferential_limitation"]
    assert "stability" in agreement["inferential_limitation"]

    # The committed deterministic payload retains stale limitations text verbatim
    # to preserve its SHA-256; corrected values are disclosed separately.
    limitations = payload["limitations"]
    assert any("31 days" in line and "8.5%" in line for line in limitations)
    assert any("8S/80.5E" in line for line in limitations)
    assert payload["ratified_compatibility_gate"]["argo_surface_vs_oisst"][
        "overlap_metrics"
    ]["overlap_days"] == 31

    corrected = descriptive["corrected_actual_values"]
    assert corrected["argo_surface_observed_span_days"] == pytest.approx(30.418044, abs=1e-6)
    assert corrected["argo_surface_annual_cycle_coverage_fraction"] == pytest.approx(
        0.08328, abs=1e-9
    )
    assert corrected["argo_surface_unique_dates"] == 23
    assert corrected["rama_2024_lat_min"] == -8.0
    assert corrected["rama_2024_lat_max"] == -8.0
    assert corrected["rama_2024_lon_min"] == 65.0
    assert corrected["rama_2024_lon_max"] == 65.0
    assert corrected["rama_2024_unique_dates"] == 3
    assert "historical figures" in descriptive["stale_text_disclosure"].lower()
    assert "31 days" in descriptive["stale_text_disclosure"]
    assert "8S/80.5E" in descriptive["stale_text_disclosure"]
    assert "preserved byte-for-byte" in descriptive["stale_text_disclosure"]

    failure_disclosure = failure_report["stale_or_historical_disclosures"][
        "committed_multisource_limitations_text"
    ]
    assert failure_disclosure["preserved_deterministic_payload_sha256"] == (
        _COMMITTED_MULTISOURCE_PAYLOAD_SHA256
    )
    assert "31 days/8.5%" in failure_disclosure["disclosure"]
    assert "30.418" in failure_disclosure["disclosure"]
    assert "65.0" in failure_disclosure["disclosure"]
    assert failure_disclosure["corrected_actual_values"]["argo_surface_unique_dates"] == 23
    assert any("31 days" in line for line in failure_disclosure["stale_text_retained_unchanged"])

    assert "stale" in reproducibility["limitations"][2].lower()


# ---------------------------------------------------------------------------
# Failure retention, guards and historical discrepancies
# ---------------------------------------------------------------------------


def test_failure_report_retains_rejected_probes_guards_and_blockers(failure_report: dict):
    assert "retained" in failure_report["retention_policy"].lower()
    assert failure_report["package_id"] == "seven_dimension_representation_evidence_v1"

    probes = {
        probe["probe_id"]: probe
        for probe in failure_report["rejected_and_unsupported_configuration_probes"]
    }
    assert set(probes) == {
        "PROBE_SPATIAL_0P75",
        "PROBE_WINDOW_2022",
        "PROBE_SEASON_INT_7",
        "PROBE_SEASON_STR_7",
        "PROBE_DEPTH_50_100",
    }
    assert probes["PROBE_WINDOW_2022"]["outcome"] == "INVALID"
    assert probes["PROBE_WINDOW_2022"]["config_id"] == "evcfg_61641956e6eaea54"
    assert "365.25" in probes["PROBE_WINDOW_2022"]["primary_reason"]
    assert probes["PROBE_SPATIAL_0P75"]["outcome"] == "UNSUPPORTED"
    assert probes["PROBE_SPATIAL_0P75"]["config_id"] == "evcfg_b3b373573c816180"
    assert probes["PROBE_SEASON_INT_7"]["outcome"] == "INVALID"
    assert "single calendar month" in probes["PROBE_SEASON_INT_7"]["primary_reason"]
    assert probes["PROBE_SEASON_STR_7"]["outcome"] == "INVALID"
    assert probes["PROBE_SEASON_STR_7"]["config_id"] == "evcfg_a338ec9b5842b2fa"
    assert probes["PROBE_DEPTH_50_100"]["outcome"] == "UNSUPPORTED"
    assert probes["PROBE_DEPTH_50_100"]["config_id"] == "evcfg_ea6f7dbb01e7aca8"
    assert "surface/foundation sst" in probes["PROBE_DEPTH_50_100"]["primary_reason"].lower()
    assert "unsupported on oisst" in probes["PROBE_DEPTH_50_100"]["primary_reason"].lower()
    for probe in probes.values():
        assert probe["is_executable"] is False
        assert probe["reasons"]

    guard_probes = {
        probe["probe_id"]: probe
        for probe in failure_report["materializer_guard_probes"]
    }
    assert set(guard_probes) == {
        "GUARD_COMPOSITION_CHANGE",
        "GUARD_DEPTH_CHANGE",
        "GUARD_NON_SURFACE_ONLY",
    }
    for probe in guard_probes.values():
        assert probe["guard_triggered"] is True
        assert probe["raised_exception_type"] == "ValueError"
        assert probe["expected_message_fragment"] in probe["raised_message"]
        assert probe["raised_message"]

    blocked = failure_report["blocked_experiments"]
    assert {entry["status"] for entry in blocked} == {
        "UNSUPPORTED",
        "UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE",
        "UNSUPPORTED_INSUFFICIENT_OBSERVATIONS",
    }
    assert {entry["experiment"] for entry in blocked} >= {
        "subsurface_trend_and_tost_inference",
        "cross_sensor_trend_tost_stability_and_source_removal",
        "argo_standalone_annual_cycle_trend",
        "rama_2021_trend",
        "rama_2024_trend",
    }
    for entry in blocked:
        assert entry["reasons"], f"{entry['experiment']} must state its blocker"
        assert entry["dimension"] in {"depth_regime", "source_composition"}

    assert failure_report["calibration_and_governance"] == {
        "calibration_gate_status": "CALIBRATION_NOT_ACCEPTED",
        "operational_governance_status": "INCONCLUSIVE",
        "scientifically_validated_count": 0,
        "thresholds_relaxed": False,
    }

    exclusions = failure_report["observation_and_source_exclusions"]
    assert "never zero-filled" in exclusions["non_imputation_policy"]
    baseline_coverage = exclusions["oisst_baseline_coverage"]
    assert baseline_coverage["grid_shape"] == [40, 40]
    assert baseline_coverage["timestep_count"] == 1826
    assert baseline_coverage["valid_observations"] == 2770042
    assert baseline_coverage["depth_min_m"] is None
    assert baseline_coverage["depth_max_m"] is None


def test_historical_disclosures_are_recorded_not_silently_falsified(failure_report: dict):
    disclosures = failure_report["stale_or_historical_disclosures"]
    legacy = disclosures["legacy_synthetic_or_parameterised_depth_rows"]
    assert legacy["path"] == "docs/evidence/multisource_results.json"
    assert "not genuine observational depth evidence" in legacy["disclosure"]

    discrepancies = disclosures["pre_existing_documentation_discrepancies_not_silently_edited"]
    assert len(discrepancies) >= 7
    combined = " ".join(discrepancies)
    assert "+0.0729" in combined and "0.2595" in combined
    assert "schema v3" in combined
    assert "0.002" in combined
    assert "RUN_MANIFEST.json" in combined
    assert ".env.example" in combined
    assert "SCEN_07" in combined

    frozen = disclosures["root_readme_frozen"]
    assert frozen["commit"] == "a7328db1da4cfaa78dfc37b3f7204a4bda5da9b5"
    assert "4 of 7 executable" in frozen["disclosure"]


# ---------------------------------------------------------------------------
# Reproducibility report
# ---------------------------------------------------------------------------


def test_reproducibility_report_declares_canonical_serialization_and_platform_shim(
    reproducibility: dict,
):
    serialization = reproducibility["deterministic_serialization"]
    assert serialization["encoding"] == "UTF-8"
    assert serialization["line_endings"] == "LF"
    assert "sort_keys=True" in serialization["json_format"]
    assert "allow_nan=False" in serialization["json_format"]
    assert "null" in serialization["non_finite_floats"]
    assert "Repository-relative" in serialization["path_policy"]

    excluded = reproducibility["excluded_wall_clock_and_random_fields"]
    assert "generated_at_utc" in excluded["top_level_and_nested_keys_excluded"]
    assert set(excluded["top_level_and_nested_keys_excluded"]) == {
        "assembly_timestamp",
        "cached_at_utc",
        "created_at",
        "evaluated_at_utc",
        "execution_metadata",
        "generated_at_utc",
        "ingested_at_utc",
        "updated_at_utc",
        "validated_at_utc",
        "validation_id",
    }
    assert "genuine observation timestamps are preserved" in excluded["note"]
    assert "profile_summaries[].timestamp_utc" in excluded["preserved_genuine_observation_timestamps"]

    environment = reproducibility["environment"]
    assert environment["oceanx_version"] == "0.5.0"
    assert environment["python_version"] == "3.12.16"
    assert reproducibility["host_python_import_workaround"]["applied"] is True
    assert "no scientific code" in reproducibility["host_python_import_workaround"]["scope"].lower()

    seeds = reproducibility["seeds_and_parameters"]
    assert seeds["global_seed"] == 42
    assert seeds["prot_threshold_degc_per_year"] == 0.01
    assert seeds["bootstrap_replications"] == 200
    assert seeds["seasonal_diagnostic_seed"] == 42
    assert seeds["seasonal_diagnostic_bootstraps"] == 4999
    assert len(seeds["per_comparison_seeds"]) == 8
    assert len(seeds["per_representation_seeds"]) == 9

    configs = reproducibility["deterministic_transformations_and_configs"]
    assert configs["canonical_config_ids"]["baseline"] == "evcfg_89d9be73e9ffeba4"
    probe_ids = {
        name: config_id
        for name, config_id in configs["canonical_config_ids"].items()
        if name.startswith("PROBE_")
    }
    assert probe_ids == {
        "PROBE_SPATIAL_0P75": "evcfg_b3b373573c816180",
        "PROBE_WINDOW_2022": "evcfg_61641956e6eaea54",
        "PROBE_SEASON_INT_7": "evcfg_b4df921f42339ec6",
        "PROBE_SEASON_STR_7": "evcfg_a338ec9b5842b2fa",
        "PROBE_DEPTH_50_100": "evcfg_ea6f7dbb01e7aca8",
    }

    replay = reproducibility["replay_verification_method"]
    assert len(replay["steps"]) == 4
    assert any("two independent temporary output directories" in step for step in replay["steps"])
