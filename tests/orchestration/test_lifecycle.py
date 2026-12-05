"""
Unit tests for Experiment Lifecycle State Machine and Transition Guardrails.
"""

import pytest

from oceanx.oceanx_engine.orchestration.contracts import LifecycleState
from oceanx.oceanx_engine.orchestration.lifecycle import (
    InvalidStateTransitionError,
    LifecycleManager,
)


def test_lifecycle_happy_path_progression():
    """Verify standard linear lifecycle execution: CREATED -> VALIDATING -> QUEUED -> RUNNING -> COMPLETED."""
    lm = LifecycleManager(initial_state=LifecycleState.CREATED)
    assert lm.current_state == LifecycleState.CREATED
    assert len(lm.history) == 1
    assert not lm.is_terminal()

    # 1. CREATED -> VALIDATING
    e1 = lm.transition_to(LifecycleState.VALIDATING, event_type="VALIDATION_START")
    assert lm.current_state == LifecycleState.VALIDATING
    assert e1.previous_state == LifecycleState.CREATED
    assert e1.new_state == LifecycleState.VALIDATING

    # 2. VALIDATING -> QUEUED
    e2 = lm.transition_to(LifecycleState.QUEUED, event_type="ENQUEUED")
    assert lm.current_state == LifecycleState.QUEUED

    # 3. QUEUED -> RUNNING
    e3 = lm.transition_to(LifecycleState.RUNNING, event_type="STARTED")
    assert lm.current_state == LifecycleState.RUNNING

    # 4. RUNNING -> COMPLETED
    e4 = lm.transition_to(LifecycleState.COMPLETED, event_type="FINISHED")
    assert lm.current_state == LifecycleState.COMPLETED
    assert lm.is_terminal()
    assert len(lm.history) == 5


def test_illegal_transitions_prevented():
    """Verify that jumping states or illegal reverse transitions raise InvalidStateTransitionError."""
    lm = LifecycleManager(initial_state=LifecycleState.CREATED)

    # Cannot jump straight from CREATED to RUNNING
    with pytest.raises(InvalidStateTransitionError, match="Illegal state transition"):
        lm.transition_to(LifecycleState.RUNNING)

    # Cannot jump straight from CREATED to COMPLETED
    with pytest.raises(InvalidStateTransitionError):
        lm.transition_to(LifecycleState.COMPLETED)

    # Transition to VALIDATING
    lm.transition_to(LifecycleState.VALIDATING)

    # Cannot jump back to CREATED
    with pytest.raises(InvalidStateTransitionError):
        lm.transition_to(LifecycleState.CREATED)


def test_terminal_state_immutability():
    """Verify that once COMPLETED, FAILED, or CANCELLED, no further transitions are allowed."""
    # Test COMPLETED
    lm_comp = LifecycleManager(initial_state=LifecycleState.CREATED)
    lm_comp.transition_to(LifecycleState.VALIDATING)
    lm_comp.transition_to(LifecycleState.QUEUED)
    lm_comp.transition_to(LifecycleState.RUNNING)
    lm_comp.transition_to(LifecycleState.COMPLETED)

    with pytest.raises(InvalidStateTransitionError, match="Illegal state transition"):
        lm_comp.transition_to(LifecycleState.RUNNING)

    with pytest.raises(InvalidStateTransitionError):
        lm_comp.mark_failed("Belated error")

    # Test CANCELLED
    lm_canc = LifecycleManager(initial_state=LifecycleState.CREATED)
    lm_canc.request_cancellation(reason="Aborted before starting")
    assert lm_canc.current_state == LifecycleState.CANCELLED
    assert lm_canc.is_terminal()

    with pytest.raises(InvalidStateTransitionError):
        lm_canc.transition_to(LifecycleState.RUNNING)


def test_cancellation_during_running():
    """Verify cancellation requested while RUNNING moves to CANCELLING then CANCELLED."""
    lm = LifecycleManager(initial_state=LifecycleState.CREATED)
    lm.transition_to(LifecycleState.VALIDATING)
    lm.transition_to(LifecycleState.QUEUED)
    lm.transition_to(LifecycleState.RUNNING)

    # Cancel while RUNNING
    e_req = lm.request_cancellation(reason="User clicked cancel")
    assert lm.current_state == LifecycleState.CANCELLING
    assert not lm.is_terminal()

    # Complete cancellation
    e_done = lm.transition_to(LifecycleState.CANCELLED, event_type="CLEANUP_COMPLETE")
    assert lm.current_state == LifecycleState.CANCELLED
    assert lm.is_terminal()


def test_mark_failed_from_validating():
    """Verify mark_failed moves experiment to FAILED state with diagnostic payload."""
    lm = LifecycleManager(initial_state=LifecycleState.CREATED)
    lm.transition_to(LifecycleState.VALIDATING)

    e_fail = lm.mark_failed("Corrupt NetCDF file", {"file": "bad.nc", "error_code": 404})
    assert lm.current_state == LifecycleState.FAILED
    assert lm.is_terminal()
    assert e_fail.diagnostic_info["error_message"] == "Corrupt NetCDF file"
    assert e_fail.diagnostic_info["details"]["file"] == "bad.nc"
