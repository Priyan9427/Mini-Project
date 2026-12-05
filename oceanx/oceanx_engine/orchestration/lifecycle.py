r"""
Experiment lifecycle state machine and event management.

Enforces strictly validated lifecycle transitions for OceanX scientific experiments:
    CREATED -> VALIDATING -> QUEUED -> RUNNING -> COMPLETED
                                              \-> FAILED
                                              \-> CANCELLING -> CANCELLED
                                                             \-> FAILED
"""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional, Set
import uuid

from oceanx.oceanx_engine.orchestration.contracts import (
    LifecycleEvent,
    LifecycleState,
)

logger = logging.getLogger(__name__)


class InvalidStateTransitionError(Exception):
    """Raised when an illegal lifecycle state transition is attempted."""
    pass


TERMINAL_LIFECYCLE_STATES: frozenset[LifecycleState] = frozenset({
    LifecycleState.COMPLETED,
    LifecycleState.FAILED,
    LifecycleState.PARTIAL_FAILURE,
    LifecycleState.CANCELLED,
})


class LifecycleManager:
    """
    Manages state transitions, validates lifecycle invariants, and records
    immutable lifecycle audit events for an experiment run.
    """

    # Definitive transition graph
    LEGAL_TRANSITIONS: Dict[LifecycleState, Set[LifecycleState]] = {
        LifecycleState.CREATED: {
            LifecycleState.VALIDATING,
            LifecycleState.CANCELLED,
        },
        LifecycleState.VALIDATING: {
            LifecycleState.QUEUED,
            LifecycleState.FAILED,
            LifecycleState.CANCELLED,
        },
        LifecycleState.QUEUED: {
            LifecycleState.RUNNING,
            LifecycleState.FAILED,
            LifecycleState.CANCELLED,
        },
        LifecycleState.RUNNING: {
            LifecycleState.COMPLETED,
            LifecycleState.FAILED,
            LifecycleState.PARTIAL_FAILURE,
            LifecycleState.CANCELLING,
        },
        LifecycleState.CANCELLING: {
            LifecycleState.CANCELLED,
            LifecycleState.FAILED,
        },
        LifecycleState.COMPLETED: set(),        # Terminal state
        LifecycleState.FAILED: set(),           # Terminal state
        LifecycleState.PARTIAL_FAILURE: set(),  # Terminal state
        LifecycleState.CANCELLED: set(),        # Terminal state
    }

    def __init__(self, initial_state: LifecycleState = LifecycleState.CREATED):
        self._current_state = initial_state
        self._history: List[LifecycleEvent] = []
        # Record initialization event
        now_utc = datetime.now(timezone.utc).isoformat()
        init_event = LifecycleEvent(
            event_id=str(uuid.uuid4()),
            timestamp_utc=now_utc,
            previous_state=None,
            new_state=initial_state,
            event_type="INITIALIZE",
            diagnostic_info={"message": f"Experiment initialized in state {initial_state.value}"},
        )
        self._history.append(init_event)

    @property
    def current_state(self) -> LifecycleState:
        """Current state of the experiment."""
        return self._current_state

    @property
    def history(self) -> List[LifecycleEvent]:
        """Immutable copy of recorded lifecycle events."""
        return list(self._history)

    def is_terminal(self) -> bool:
        """Returns True if the current state is a terminal state."""
        return len(self.LEGAL_TRANSITIONS[self._current_state]) == 0

    def transition_to(
        self,
        new_state: LifecycleState,
        event_type: str = "TRANSITION",
        diagnostic_info: Optional[Dict[str, Any]] = None,
    ) -> LifecycleEvent:
        """
        Transition experiment to a new state if legally permitted.

        Raises:
        -------
        InvalidStateTransitionError
            If transition from current_state to new_state is forbidden.
        """
        if diagnostic_info is None:
            diagnostic_info = {}

        allowed = self.LEGAL_TRANSITIONS.get(self._current_state, set())
        if new_state not in allowed:
            err_msg = (
                f"Illegal state transition from '{self._current_state.value}' to '{new_state.value}'. "
                f"Allowed target states: {[s.value for s in allowed]}"
            )
            logger.error(err_msg)
            raise InvalidStateTransitionError(err_msg)

        now_utc = datetime.now(timezone.utc).isoformat()
        prev_state = self._current_state
        self._current_state = new_state

        event = LifecycleEvent(
            event_id=str(uuid.uuid4()),
            timestamp_utc=now_utc,
            previous_state=prev_state,
            new_state=new_state,
            event_type=event_type,
            diagnostic_info=diagnostic_info,
        )
        self._history.append(event)
        logger.info(f"Lifecycle transitioned: {prev_state.value} -> {new_state.value} [{event_type}]")
        return event

    def request_cancellation(self, reason: str = "User requested cancellation") -> LifecycleEvent:
        """
        Request cancellation of an active or queued experiment.
        """
        if self._current_state in (LifecycleState.CREATED, LifecycleState.VALIDATING, LifecycleState.QUEUED):
            return self.transition_to(
                LifecycleState.CANCELLED,
                event_type="CANCEL_REQUEST",
                diagnostic_info={"reason": reason},
            )
        elif self._current_state == LifecycleState.RUNNING:
            return self.transition_to(
                LifecycleState.CANCELLING,
                event_type="CANCEL_REQUEST",
                diagnostic_info={"reason": reason},
            )
        elif self._current_state == LifecycleState.CANCELLING:
            # Already cancelling
            return self._history[-1]
        else:
            raise InvalidStateTransitionError(
                f"Cannot cancel experiment in terminal state '{self._current_state.value}'"
            )

    def mark_failed(self, error_message: str, error_details: Optional[Dict[str, Any]] = None) -> LifecycleEvent:
        """
        Direct transition to FAILED state from any non-terminal state.
        """
        if self.is_terminal():
            raise InvalidStateTransitionError(
                f"Cannot mark experiment as FAILED from terminal state '{self._current_state.value}'"
            )

        payload = {"error_message": error_message}
        if error_details:
            payload["details"] = error_details

        # If in RUNNING or VALIDATING or CANCELLING, direct to FAILED is legal
        if LifecycleState.FAILED in self.LEGAL_TRANSITIONS.get(self._current_state, set()):
            return self.transition_to(LifecycleState.FAILED, event_type="FAILURE", diagnostic_info=payload)
        
        # If in CREATED or QUEUED, move through legal path or fail
        if self._current_state in (LifecycleState.CREATED, LifecycleState.QUEUED):
            # For CREATED -> VALIDATING -> FAILED
            if self._current_state == LifecycleState.CREATED:
                self.transition_to(LifecycleState.VALIDATING, event_type="VALIDATION_START")
            return self.transition_to(LifecycleState.FAILED, event_type="FAILURE", diagnostic_info=payload)

        raise InvalidStateTransitionError(
            f"Unable to transition from '{self._current_state.value}' to FAILED."
        )
