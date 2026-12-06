from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple, Union
from embetwin.core.models import (
    SystemModel,
    State,
    Transition,
    TraceEntry,
    Priority,
    EventType,
)
from embetwin.core.expression_engine import evaluate_expression, ExpressionError


class FSM:
    """Finite State Machine driver for the simulation engine.

    Manages state transitions based on the SystemModel's transition definitions.
    Implements priority-based transition ordering and guard condition evaluation.
    """

    def __init__(self, engine: Any):
        self.engine = engine
        self._current_state: Optional[str] = None

    @property
    def current_state(self) -> Optional[str]:
        """Get the current FSM state."""
        return self._current_state

    def transition_to(self, target_state: str, transition: Any) -> bool:
        """Attempt to transition to a target state.

        Checks guard conditions and executes the transition if valid.

        Args:
            target_state: The state to transition to
            transition: The transition definition

        Returns:
            True if the transition was executed, False otherwise
        """
        from embetwin.simulation.engine import SimulationEngine

        # Check if target state exists in model
        if target_state not in self.engine.model.states:
            return False

        # Check if we're already in the target state
        if self._current_state == target_state:
            return True

        # Evaluate guard condition
        if transition.guard_condition:
            try:
                guard_result = evaluate_expression(
                    transition.guard_condition,
                    {
                        **self.engine._variable_values,
                        **self.engine._input_values,
                    },
                )
                if not guard_result:
                    return False  # Guard not met
            except (ExpressionError, ExpressionTypeError):
                return False  # Invalid guard

        # Execute the transition
        old_state = self._current_state
        self._current_state = target_state

        # Record transition trace
        self.engine._record_transition_trace(
            old_state, target_state, transition
        )

        return True

    def evaluate_transitions(self) -> List[Transition]:
        """Evaluate all enabled transitions from the current state.

        Returns a list of transitions whose guard conditions are met,
        sorted by priority (highest first).

        Returns:
            List of enabled transitions, sorted by priority
        """
        transitions = self.model.transitions or {}
        current = self._current_state
        enabled: List[Transition] = []

        for t_name, transition in transitions.items():
            # Skip transitions from states we're not in
            if current is not None and transition.source_state != current:
                continue

            # Evaluate guard condition
            if transition.guard_condition:
                try:
                    guard_result = evaluate_expression(
                        transition.guard_condition,
                        {
                            **self.engine._variable_values,
                            **self.engine._input_values,
                        },
                    )
                    if not guard_result:
                        continue
                except (ExpressionError, ExpressionTypeError):
                    continue
            else:
                # No guard - transition is enabled if source state matches
                if current is None and transition.source_state == self.engine.model.initial_state:
                    pass  # Initial state transition
                elif current == transition.source_state:
                    pass  # State match

            enabled.append(transition)

        # Sort by priority (CRITICAL > HIGH > NORMAL > LOW)
        priority_order = {
            Priority.CRITICAL: 0,
            Priority.HIGH: 1,
            Priority.NORMAL: 2,
            Priority.LOW: 3,
        }
        enabled.sort(key=lambda t: priority_order.get(t.priority, 2))

        return enabled

    def step(self) -> bool: """Execute one simulation step.

        Evaluates enabled transitions and executes the highest-priority one.

        Returns:
            True if a transition was executed, False if no transition was enabled
        """
        enabled = self.evaluate_transitions()

        if not enabled:
            return False

        # Execute the highest-priority transition
        transition = enabled[0]
        return self.transition_to(transition.target_state, transition)