"""
RFC 8785 JSON Canonicalization Scheme (JCS) serializer and hasher.

Provides two-stage canonicalization:
1. Domain Normalization: Validates types, rejects non-finite floats, converts
   NumPy scalars/arrays, strictly enforces timezone-aware UTC datetime strings,
   and normalizes IEEE 754 -0.0 to 0.0.
2. JCS Canonicalization: Calls rfc8785.dumps() to produce bit-for-bit deterministic
   UTF-8 bytes conforming to RFC 8785 / ECMA-262 specifications.
"""

from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import math
from typing import Any
import numpy as np
import pandas as pd
import rfc8785


def normalize_to_jcs(obj: Any) -> Any:
    """
    Stage 1: Scientific Domain Normalization.
    
    Transforms domain-specific Python, NumPy, and pandas objects into pure JSON-compatible
    structures ready for RFC 8785 serialization.

    Strict Policies:
    - Timezone Policy: Timestamps MUST be timezone-aware. Naive timestamps raise ValueError.
      Aware timestamps are normalized to UTC and formatted as ISO 8601 strings (%Y-%m-%dT%H:%M:%SZ).
    - Date Policy: date objects are formatted as ISO 8601 calendar strings (%Y-%m-%d).
    - Integer Policy: Exceeding IEEE 754 safe integer range [-(2^53-1), 2^53-1] raises ValueError.
    - Float Policy: NaN, Infinity, -Infinity raise ValueError.
    - Negative Zero: -0.0 is normalized to 0.0.
    - Precision: Native float IEEE 754 precision is preserved.
    - Dict Key Policy: Keys must be strings; non-string keys raise TypeError.
    - Unsupported Types: Custom objects or unknown types raise TypeError.
    """
    if obj is None:
        return None

    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)

    if isinstance(obj, (int, np.integer)):
        int_val = int(obj)
        if abs(int_val) > 9007199254740991:
            raise ValueError(f"Integer {int_val} exceeds IEEE 754 safe integer range [-(2^53-1), 2^53-1]")
        return int_val

    if isinstance(obj, (float, np.floating)):
        val = float(obj)
        if math.isnan(val) or math.isinf(val):
            raise ValueError(f"Non-finite float value '{val}' cannot be serialized to RFC 8785 JSON.")
        if val == 0.0 and math.copysign(1.0, val) < 0.0:
            return 0.0
        return val

    if isinstance(obj, Decimal):
        if not obj.is_finite():
            raise ValueError(f"Non-finite Decimal '{obj}' cannot be serialized to RFC 8785 JSON.")
        f_val = float(obj)
        if f_val == 0.0 and math.copysign(1.0, f_val) < 0.0:
            return 0.0
        return f_val

    if isinstance(obj, str):
        return obj

    if isinstance(obj, (pd.Timestamp, datetime)):
        if isinstance(obj, pd.Timestamp):
            dt = obj.to_pydatetime()
        else:
            dt = obj
        if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
            raise ValueError(
                f"Timezone-naive timestamp '{obj}' is prohibited in canonicalization. "
                f"All timestamps must be explicitly timezone-aware (preferably UTC)."
            )
        utc_dt = dt.astimezone(timezone.utc)
        return utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    if isinstance(obj, date) and not isinstance(obj, datetime):
        return obj.strftime("%Y-%m-%d")

    if isinstance(obj, np.ndarray):
        return [normalize_to_jcs(item) for item in obj.tolist()]

    if isinstance(obj, (list, tuple)):
        return [normalize_to_jcs(item) for item in obj]

    if isinstance(obj, dict):
        normalized_dict = {}
        for k, v in obj.items():
            if not isinstance(k, str):
                raise TypeError(f"Dictionary key {k} of type {type(k)} is not a string.")
            normalized_dict[k] = normalize_to_jcs(v)
        return normalized_dict

    # Check for Pydantic model
    if hasattr(obj, "model_dump"):
        return normalize_to_jcs(obj.model_dump())
    if hasattr(obj, "dict"):
        return normalize_to_jcs(obj.dict())

    raise TypeError(
        f"Unsupported type '{type(obj).__name__}' for RFC 8785 canonicalization. "
        f"Arbitrary object serialization via str() is prohibited."
    )


def jcs_canonicalize(data: Any) -> bytes:
    """
    Stage 2: RFC 8785 Canonical Byte Serialization.
    
    Applies Stage 1 domain normalization, then calls rfc8785.dumps() to produce
    deterministic canonical UTF-8 bytes.
    """
    normalized = normalize_to_jcs(data)
    return rfc8785.dumps(normalized)


def compute_canonical_sha256(data: Any) -> str:
    """
    Compute SHA-256 cryptographic digest over RFC 8785 canonical bytes.
    """
    canonical_bytes = jcs_canonicalize(data)
    return hashlib.sha256(canonical_bytes).hexdigest()
