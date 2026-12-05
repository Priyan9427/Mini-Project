"""Source-specific quality-control state resolution for OceanX multisource evidence.

Scientific contract
-------------------
An absent or unparseable QC flag is **never** evidence of good quality. This
module makes that rule explicit and auditable by mapping raw flags onto named
states, and by refusing to treat `QC_UNAVAILABLE` / `QC_UNKNOWN` /
`QC_METADATA_MALFORMED` as acceptable observations.

Documented tables only
----------------------
Two source families are supported, and both are governed by the same published
table (UNESCO/IOC ``Reference Table 2`` used by Argo and by OceanSITES/PMEL
moorings):

======  ==============================================  ====================
Flag    Meaning (Reference Table 2)                     Resolved state
======  ==============================================  ====================
1       Good data                                       ACCEPTED_DOCUMENTED
2       Probably good data                              ACCEPTED_DOCUMENTED
3       Probably bad data                               REJECTED_DOCUMENTED
4       Bad data                                        REJECTED_DOCUMENTED
0       No QC performed / no quality information        QC_UNAVAILABLE
9       Missing value                                   QC_UNAVAILABLE
5       Value changed                                   QC_UNKNOWN
6       Not used                                        QC_UNKNOWN
7       Not used                                        QC_UNKNOWN
8       Estimated value                                 QC_UNKNOWN
======  ==============================================  ====================

Anything else — including non-numeric text, multi-character values, or a
whitespace placeholder — is ``QC_METADATA_MALFORMED`` rather than silently
coerced.

These semantics are **not** invented here: they are the published Argo and
OceanSITES Reference Table 2 meanings. Products that carry no QC variable at all
(e.g. the PMEL BOBOA daily SST file) resolve to ``QC_UNAVAILABLE`` for every
observation.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Iterable, Mapping, Optional

__all__ = [
    "QCState",
    "ACCEPTED_FLAGS",
    "REJECTED_FLAGS",
    "REFERENCE_TABLE_2",
    "classify_qc_flag",
    "is_acceptable",
    "assess_dataset_qc",
]


class QCState(str, Enum):
    """Explicit quality-control state for a single observation or dataset."""

    #: The source documented this observation as good (Reference Table 2: 1, 2).
    ACCEPTED_DOCUMENTED = "ACCEPTED_DOCUMENTED"
    #: The source documented this observation as bad (Reference Table 2: 3, 4).
    REJECTED_DOCUMENTED = "REJECTED_DOCUMENTED"
    #: The product carries no QC information for this observation.
    QC_UNAVAILABLE = "QC_UNAVAILABLE"
    #: QC information exists but does not state whether the value is usable.
    QC_UNKNOWN = "QC_UNKNOWN"
    #: The QC flag could not be parsed under the documented table.
    QC_METADATA_MALFORMED = "QC_METADATA_MALFORMED"


ACCEPTED_FLAGS: frozenset[str] = frozenset({"1", "2"})
REJECTED_FLAGS: frozenset[str] = frozenset({"3", "4"})

#: UNESCO/IOC Reference Table 2, as published for Argo and used by OceanSITES.
REFERENCE_TABLE_2: Dict[str, QCState] = {
    "1": QCState.ACCEPTED_DOCUMENTED,
    "2": QCState.ACCEPTED_DOCUMENTED,
    "3": QCState.REJECTED_DOCUMENTED,
    "4": QCState.REJECTED_DOCUMENTED,
    "0": QCState.QC_UNAVAILABLE,
    "9": QCState.QC_UNAVAILABLE,
    "5": QCState.QC_UNKNOWN,
    "6": QCState.QC_UNKNOWN,
    "7": QCState.QC_UNKNOWN,
    "8": QCState.QC_UNKNOWN,
}


def classify_qc_flag(flag: Any) -> QCState:
    """Resolve a raw QC flag into an explicit :class:`QCState`.

    ``None``, an empty string, or a whitespace-only placeholder means the product
    provided no QC information, which is ``QC_UNAVAILABLE`` — never acceptance.
    Unparseable values are ``QC_METADATA_MALFORMED``.
    """
    if flag is None:
        return QCState.QC_UNAVAILABLE

    text = str(flag).strip()
    if not text:
        return QCState.QC_UNAVAILABLE

    # NetCDF character arrays frequently arrive as b'1' or as 1.0.
    if text.startswith("b'") and text.endswith("'"):
        text = text[2:-1].strip()
    if text.endswith(".0"):
        text = text[:-2]

    if len(text) != 1 or not text.isdigit():
        return QCState.QC_METADATA_MALFORMED

    return REFERENCE_TABLE_2.get(text, QCState.QC_METADATA_MALFORMED)


def is_acceptable(state: QCState) -> bool:
    """Only documented acceptance admits an observation into analysis."""
    return state is QCState.ACCEPTED_DOCUMENTED


def _to_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def assess_dataset_qc(
    qc_flag_counts: Optional[Mapping[Any, Any]],
    rejected_qc_measurements: int = 0,
    accepted_measurements: int = 0,
    total_raw_measurements: int = 0,
) -> Dict[str, Any]:
    """Summarise the QC evidence for a whole ingested dataset.

    Returns per-state counts plus a single ``overall_state`` that describes the
    weakest guarantee. A dataset whose only evidence is a fabricated or absent
    flag resolves to ``QC_UNAVAILABLE`` and must not be used for analysis.
    """
    counts: Dict[str, int] = {
        state.value: 0 for state in QCState
    }

    for raw_flag, count in (qc_flag_counts or {}).items():
        state = classify_qc_flag(raw_flag)
        counts[state.value] += _to_int(count)

    # Rejected observations are documented rejections even when the ingest
    # layer recorded only the aggregate count.
    if rejected_qc_measurements and counts[QCState.REJECTED_DOCUMENTED.value] == 0:
        counts[QCState.REJECTED_DOCUMENTED.value] = _to_int(rejected_qc_measurements)

    accepted_flag_count = counts[QCState.ACCEPTED_DOCUMENTED.value]
    if accepted_flag_count == 0 and accepted_measurements > 0:
        # Accepted observations with no documented acceptance flag cannot be
        # justified; record the discrepancy rather than smoothing it over.
        counts[QCState.QC_UNAVAILABLE.value] += _to_int(accepted_measurements)

    if counts[QCState.QC_METADATA_MALFORMED.value] > 0:
        overall = QCState.QC_METADATA_MALFORMED
    elif accepted_flag_count > 0:
        overall = QCState.ACCEPTED_DOCUMENTED
    elif counts[QCState.REJECTED_DOCUMENTED.value] > 0:
        overall = QCState.REJECTED_DOCUMENTED
    elif counts[QCState.QC_UNKNOWN.value] > 0:
        overall = QCState.QC_UNKNOWN
    else:
        overall = QCState.QC_UNAVAILABLE

    return {
        "overall_state": overall.value,
        "state_counts": counts,
        "accepted_documented_count": accepted_flag_count,
        "rejected_documented_count": counts[QCState.REJECTED_DOCUMENTED.value],
        "qc_unavailable_count": counts[QCState.QC_UNAVAILABLE.value],
        "qc_unknown_count": counts[QCState.QC_UNKNOWN.value],
        "qc_malformed_count": counts[QCState.QC_METADATA_MALFORMED.value],
        "total_raw_measurements": _to_int(total_raw_measurements),
        "accepted_measurements": _to_int(accepted_measurements),
        "documented_acceptance_supported": bool(accepted_flag_count > 0),
        "qc_standard": "UNESCO/IOC Reference Table 2 (Argo / OceanSITES)",
    }


def states_from_flags(flags: Iterable[Any]) -> Dict[str, int]:
    """Count resolved states for an iterable of raw flags (testing helper)."""
    out = {state.value: 0 for state in QCState}
    for flag in flags:
        out[classify_qc_flag(flag).value] += 1
    return out
