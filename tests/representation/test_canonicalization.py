"""
Tests for RFC 8785 JSON Canonicalization Scheme (JCS) and domain normalization.

Verifies strict normalization rules:
1. Object key-order invariance.
2. Nested object canonicalization.
3. Unicode handling (raw UTF-8, UTF-16 code unit key sorting).
4. Numeric serialization (ECMA-262 compliance, integer formatting).
5. Negative-zero behavior (-0.0 -> 0).
6. NaN and infinity rejection.
7. Timezone-aware timestamps (ISO 8601 UTC string).
8. Naive timestamp policy (strict rejection).
9. Equivalent Python and NumPy scalar normalization.
10. Unsupported-object rejection (no silent str() conversion).
11. Known RFC 8785 test vectors.
"""

from datetime import date, datetime, timezone
import hashlib
import math
from typing import Any
import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.representation.canonicalization import (
    compute_canonical_sha256,
    jcs_canonicalize,
    normalize_to_jcs,
)


# --- Production Canonicalization Test Suite (RFC 8785) ---

def test_1_object_key_order_invariance():
    """Dictionaries with different insertion orders produce identical canonical bytes and hash."""
    d1 = {"b": 1, "a": 2, "c": 3}
    d2 = {"c": 3, "a": 2, "b": 1}
    b1 = jcs_canonicalize(d1)
    b2 = jcs_canonicalize(d2)
    assert b1 == b2
    assert b1 == b'{"a":2,"b":1,"c":3}'
    assert hashlib.sha256(b1).hexdigest() == hashlib.sha256(b2).hexdigest()


def test_2_nested_object_canonicalization():
    """Deeply nested dictionaries and arrays are canonically sorted with minimal whitespace."""
    nested = {
        "z": [3, 2, {"y": 1, "x": 2}],
        "a": {"c": True, "b": None},
    }
    b = jcs_canonicalize(nested)
    assert b == b'{"a":{"b":null,"c":true},"z":[3,2,{"x":2,"y":1}]}'


def test_3_unicode_handling():
    """Unicode strings are emitted as raw UTF-8 octets, and keys sorted by UTF-16 code units."""
    data = {
        "region": "Bay of Bengal \u00b0C",
        "\u00e9t\u00e9": "summer",
        "\u03c0": "pi",
        "\u4e16\u754c": "world",
    }
    b = jcs_canonicalize(data)
    # Must contain raw UTF-8, not escaped \uXXXX
    assert "°C".encode("utf-8") in b
    assert "\\u00b0".encode("utf-8") not in b


def test_4_numeric_serialization():
    """Integers serialize without decimals; floats format per ECMA-262 rules without trailing zeros."""
    data = {
        "int_val": 42,
        "float_integer": 1.0,
        "float_quarter": 0.25,
        "large_int": 9007199254740991,  # 2^53 - 1
    }
    b = jcs_canonicalize(data)
    assert b'1.0' not in b
    assert b'"float_integer":1' in b
    assert b'"float_quarter":0.25' in b
    assert b'"int_val":42' in b


def test_5_negative_zero_behavior():
    """Both +0.0 and -0.0 serialize identically as JSON number 0."""
    b_pos = jcs_canonicalize({"val": 0.0})
    b_neg = jcs_canonicalize({"val": -0.0})
    assert b_pos == b'{"val":0}'
    assert b_neg == b'{"val":0}'
    assert b_pos == b_neg


def test_6_nan_and_infinity_rejection():
    """NaN and +/-Infinity are strictly rejected with ValueError."""
    with pytest.raises(ValueError, match="Non-finite float"):
        jcs_canonicalize({"val": float("nan")})

    with pytest.raises(ValueError, match="Non-finite float"):
        jcs_canonicalize({"val": float("inf")})

    with pytest.raises(ValueError, match="Non-finite float"):
        jcs_canonicalize({"val": float("-inf")})

    with pytest.raises(ValueError, match="Non-finite float"):
        jcs_canonicalize({"val": np.nan})


def test_7_timezone_aware_timestamps():
    """Timezone-aware datetime and pandas Timestamp normalize to ISO 8601 UTC string."""
    dt_utc = datetime(2021, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    ts_utc = pd.Timestamp("2021-01-01T12:00:00Z")

    b_dt = jcs_canonicalize({"time": dt_utc})
    b_ts = jcs_canonicalize({"time": ts_utc})

    expected = b'{"time":"2021-01-01T12:00:00Z"}'
    assert b_dt == expected
    assert b_ts == expected


def test_8_naive_timestamp_policy():
    """Naive datetimes and timestamps are strictly rejected to prevent timezone ambiguity."""
    naive_dt = datetime(2021, 1, 1, 12, 0, 0)
    naive_ts = pd.Timestamp("2021-01-01 12:00:00")

    with pytest.raises(ValueError, match="is prohibited in canonicalization"):
        jcs_canonicalize({"time": naive_dt})

    with pytest.raises(ValueError, match="is prohibited in canonicalization"):
        jcs_canonicalize({"time": naive_ts})


def test_9_equivalent_python_and_numpy_scalar_normalization():
    """Native Python scalars and NumPy equivalents produce bit-for-bit identical canonical outputs."""
    py_data = {
        "b": True,
        "i": 42,
        "f": 28.5,
    }
    np_data = {
        "b": np.bool_(True),
        "i": np.int64(42),
        "f": np.float64(28.5),
    }

    b_py = jcs_canonicalize(py_data)
    b_np = jcs_canonicalize(np_data)

    assert b_py == b_np
    assert hashlib.sha256(b_py).hexdigest() == hashlib.sha256(b_np).hexdigest()


def test_10_unsupported_object_rejection():
    """Unsupported custom objects are strictly rejected with TypeError, not converted via str()."""
    class CustomConfig:
        pass

    with pytest.raises(TypeError, match="Unsupported type"):
        jcs_canonicalize({"obj": CustomConfig()})

    with pytest.raises(TypeError, match="Unsupported type"):
        jcs_canonicalize({"func": lambda x: x})

    with pytest.raises(TypeError, match="Unsupported type"):
        jcs_canonicalize({"complex": complex(1, 2)})


def test_11_known_rfc8785_test_vectors():
    """Verify known standard RFC 8785 test vectors."""
    # Test Vector A: Empty object and simple arrays
    assert jcs_canonicalize({}) == b"{}"
    assert jcs_canonicalize([]) == b"[]"
    assert jcs_canonicalize({"a": []}) == b'{"a":[]}'

    # Test Vector B: Key sorting with numbers and strings
    tv_b = {"1": 1, "a": "A", "b": "B", "10": 10}
    # RFC 8785 sorts keys lexicographically: "1", "10", "a", "b"
    assert jcs_canonicalize(tv_b) == b'{"1":1,"10":10,"a":"A","b":"B"}'

    # Test Vector C: Float formatting (subnormals, scientific notation per ECMA-262)
    assert jcs_canonicalize({"val": 100000000000000000000.0}) == b'{"val":100000000000000000000}'
    assert jcs_canonicalize({"val": 1e21}) == b'{"val":1e+21}'
    assert jcs_canonicalize({"val": 1e-6}) == b'{"val":0.000001}'
    assert jcs_canonicalize({"val": 1e-7}) == b'{"val":1e-7}'


def test_12_escaping_and_special_characters():
    """Verify standard JSON escaping rules per RFC 8785: quotes, backslashes, control characters."""
    special = {
        "quote": 'hello "world"',
        "backslash": "C:\\path\\to\\file",
        "newline": "line1\nline2",
        "tab": "col1\tcol2",
        "carriage_return": "cr\r",
    }
    b = jcs_canonicalize(special)
    assert b'hello \\"world\\"' in b
    assert b'C:\\\\path\\\\to\\\\file' in b
    assert b'line1\\nline2' in b
    assert b'col1\\tcol2' in b
    assert b'cr\\r' in b


def test_13_non_string_dictionary_keys_rejected():
    """Non-string dictionary keys must be strictly rejected with TypeError."""
    with pytest.raises(TypeError, match="is not a string"):
        jcs_canonicalize({123: "numeric_key"})

    with pytest.raises(TypeError, match="is not a string"):
        jcs_canonicalize({("tuple", "key"): "val"})


def test_14_integer_range_overflow_rejected():
    """Integers exceeding IEEE 754 safe range [-(2^53-1), 2^53-1] must raise ValueError."""
    safe_max = 9007199254740991
    # Safe integer succeeds
    assert jcs_canonicalize({"n": safe_max}) == b'{"n":9007199254740991}'
    assert jcs_canonicalize({"n": -safe_max}) == b'{"n":-9007199254740991}'

    # Exceeding safe integer raises ValueError
    with pytest.raises(ValueError, match="exceeds IEEE 754 safe integer range"):
        jcs_canonicalize({"n": safe_max + 1})

    with pytest.raises(ValueError, match="exceeds IEEE 754 safe integer range"):
        jcs_canonicalize({"n": -(safe_max + 1)})


def test_15_compute_canonical_sha256_consistency():
    """Verify compute_canonical_sha256 produces bit-for-bit SHA-256 hex digest of JCS bytes."""
    payload = {
        "b": [1, 2, 3],
        "a": {"foo": "bar", "val": 42.0},
    }
    raw_bytes = jcs_canonicalize(payload)
    expected_hash = hashlib.sha256(raw_bytes).hexdigest()
    computed_hash = compute_canonical_sha256(payload)

    assert computed_hash == expected_hash
    assert len(computed_hash) == 64


def test_16_rfc8785_utf16_surrogate_sorting():
    """
    RFC 8785 Section 3.2.3 requires dictionary keys to be sorted by UTF-16 code units.
    Astral characters (code points > U+FFFF) encode to surrogate pairs (0xD800..0xDFFF),
    which sort before high BMP characters (e.g. U+E000).
    """
    data = {
        "\uE000": "high_bmp",
        "\U0001f600": "astral_emoji",
    }
    canonical = jcs_canonicalize(data)
    # Emoji UTF-16 lead surrogate is \uD83D (0xD83D < 0xE000), so emoji key must sort FIRST
    expected = b'{"\xf0\x9f\x98\x80":"astral_emoji","\xee\x80\x80":"high_bmp"}'
    assert canonical == expected


def test_17_scientific_numeric_edge_cases():
    """
    Verify diverse NumPy integer and float types serialize identically to native Python scalars.
    Also verify negative-zero normalization across multidimensional structures.
    """
    data_np = {
        "i8": np.int8(-128),
        "u8": np.uint8(255),
        "i16": np.int16(-32768),
        "u16": np.uint16(65535),
        "i32": np.int32(-2147483648),
        "u32": np.uint32(4294967295),
        "f32": np.float32(12.5),
        "f64": np.float64(12.5),
        "zeros": [np.float32(-0.0), np.float64(-0.0), -0.0, 0.0],
    }
    data_py = {
        "i8": -128,
        "u8": 255,
        "i16": -32768,
        "u16": 65535,
        "i32": -2147483648,
        "u32": 4294967295,
        "f32": 12.5,
        "f64": 12.5,
        "zeros": [0.0, 0.0, 0.0, 0.0],
    }
    assert jcs_canonicalize(data_np) == jcs_canonicalize(data_py)
    assert compute_canonical_sha256(data_np) == compute_canonical_sha256(data_py)


def test_18_fingerprint_sensitivity_to_modifications():
    """
    Verify that altering even a microscopic parameter changes the canonical SHA-256 fingerprint.
    """
    spec_base = {
        "alpha": 0.05,
        "bootstrap_replications": 1000,
        "prot_threshold": 0.010000,
        "kernel": "bartlett",
    }
    spec_modified = {
        "alpha": 0.05,
        "bootstrap_replications": 1000,
        "prot_threshold": 0.010001,  # 1 micro-degree difference
        "kernel": "bartlett",
    }
    h_base = compute_canonical_sha256(spec_base)
    h_mod = compute_canonical_sha256(spec_modified)
    assert h_base != h_mod


def test_19_pydantic_model_canonicalization():
    """
    Verify that Pydantic models (such as AnalysisSpecification) can be passed directly
    to jcs_canonicalize and compute_canonical_sha256 without manual serialization.
    """
    from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification

    # Note: AnalysisSpecification now uses extra="forbid".
    # Use only real fields. The former `alpha` kwarg was not a valid field;
    # seasonal_diagnostic_alpha is the correct name.
    spec = AnalysisSpecification(
        bootstrap_replications=500,
        prot_threshold=0.015,
        seasonal_diagnostic_alpha=0.05,
    )
    digest = compute_canonical_sha256(spec)
    assert len(digest) == 64
    assert isinstance(digest, str)
    # Key-order invariance of dump
    dump1 = spec.model_dump()
    dump2 = dict(reversed(list(dump1.items())))
    assert compute_canonical_sha256(dump1) == compute_canonical_sha256(dump2) == digest


