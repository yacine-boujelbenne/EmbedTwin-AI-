from __future__ import annotations

import heapq
import time as time_module
from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple, Union, FrozenSet
from dataclasses import dataclass, field
from embetwin.core.models import (
    SystemModel,
    InputSignal,
    OutputSignal,
    InternalVariable,
    State,
    Transition,
    Timer,
    EventModel,
    TraceEntry,
)

from embetwin.core.types import SimulationConfig, Priority, EventType, SimulationStatus
from embetwin.core.expression_engine import (
    evaluate_expression, ExpressionError,
    ExpressionSecurityError,
    ExpressionTypeError,
)
from embetwin.core.types import DataType, BoundingBox


@dataclass()
class ScheduledEvent:
    """A scheduled event in the priority queue.

    Ordering: (time, priority_order, insertion_order, event)
    - time: virtual time (primary)
    - priority_order: lower = higher priority (secondary)
    - insertion_order: FIFO for stability (tertiary)
    - event: the event data
    """

    time: float
    event_type: EventType
    name: str
    target: Optional[str]
    priority_order: int = field(default=0)
    insertion_order: int = field(default=0)
    data: Optional[Dict[str, Any]] = field(default=None, compare=False)
    timestamp: float = field(default_factory=time_module.time)

    def __lt__(self, other: "ScheduledEvent") -> bool:
        """Compare events for priority queue ordering."""
        if self.time != other.time:
            return self.time < other.time
        if self.priority_order != other.priority_order:
            return self.priority_order < other.priority_order
        return self.insertion_order < other.insertion_order


class SimulationEngine:
    """Deterministic discrete-event virtual-time simulation engine."""

    def __init__(self, model: SystemModel, config: Optional[SimulationConfig] = None):
        self.model = model
        self.config = config or SimulationConfig()
        self.status = SimulationStatus.IDLE
        self.virtual_time: float = 0.0
        self._event_heap: List[ScheduledEvent] = []
        self._insertion_counter: int = 0
        self._traces: List[TraceEntry] = []
        self._completed_events: int = 0
        self._current_state: Optional[str] = None
        self._input_values: Dict[str, Any] = {}
        self._output_values: Dict[str, Any] = {}
        self._variable_values: Dict[str, Any] = {}
        self._active_timers: Dict[str, Timer] = {}
        self._timer_events: Dict[str, ScheduledEvent] = {}
        self._initialize_state()

    def _initialize_state(self) -> None:
        """Initialize engine state from the model configuration."""
        if self.model.initial_state:
            self._current_state = self.model.initial_state
        for signal_name, signal in self.model.inputs.items():
            self._input_values[signal_name] = signal.initial_value
        for var_name, variable in self.model.variables.items():
            self._variable_values[var_name] = variable.initial_value
        for signal_name, signal in self.model.outputs.items():
            self._output_values[signal_name] = signal.initial_value
        for timer_name, timer in self.model.timers.items():
            self._active_timers[timer_name] = timer
            if timer.active and timer.duration > 0:
                self.schedule_timer(timer_name, timer.duration)
        self._process_initial_transitions()

    def _process_initial_transitions(self) -> None:
        self._evaluate_all_transitions()

    def schedule_event(
        self,
        event_type: EventType,
        name: str,
        time: float,
        target: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None,
        priority: Priority = Priority.NORMAL,
    ) -> ScheduledEvent:
        priority_order = {Priority.CRITICAL: 0, Priority.HIGH: 1, Priority.NORMAL: 2, Priority.LOW: 3}[priority]
        event = ScheduledEvent(
            time=time,
            event_type=event_type,
            name=name,
            target=target,
            priority_order=priority_order,
            insertion_order=self._insertion_counter,
            data=data,
        )
        self._insertion_counter += 1
        heapq.heappush(self._event_heap, event)
        return event

    def schedule_timer(self, timer_name: str, duration: float) -> ScheduledEvent:
        event = self.schedule_event(
            EventType.TIMER_EXPIRATION,
            name=timer_name,
            time=self.virtual_time + duration,
            target=timer_name,
            data={"timer_name": timer_name},
            priority=Priority.NORMAL,
        )
        self._timer_events[timer_name] = event
        return event

    def inject_input(self, signal_name: str, value: Any, time: Optional[float] = None) -> None:
        if time is None:
            time = self.virtual_time
        if signal_name not in self.model.inputs:
            raise ValueError(f"Input signal '{signal_name}' not defined in model")
        self._input_values[signal_name] = value
        self.schedule_event(
            event_type=EventType.INPUT_INJECTION,
            name=f"input_{signal_name}",
            time=time,
            data={"signal_name": signal_name, "value": value},
        )

    def reset(self) -> None:
        self._event_heap.clear()
        self._insertion_counter = 0
        self._traces.clear()
        self._completed_events = 0
        self._active_timers.clear()
        self._timer_events.clear()
        self.virtual_time = 0.0
        self.status = SimulationStatus.IDLE
        self._initialize_state()

    def run(self) -> List[TraceEntry]:
        self.status = SimulationStatus.RUNNING
        if not self._traces:
            self._traces.clear()
        self._completed_events = 0
        try:
            while self._event_heap:
                if self._completed_events >= self.config.max_events:
                    self.status = SimulationStatus.TERMINATED
                    break
                event = heapq.heappop(self._event_heap)
                if event.time > self.virtual_time:
                    self.virtual_time = event.time
                if self.virtual_time < 0:
                    self.status = SimulationStatus.FAILED
                    break
                self._record_event(event)
                try:
                    self._handle_event(event)
                except Exception as e:
                    self.status = SimulationStatus.FAILED
                    self._record_error(event, str(e))
                    break
                self._completed_events += 1
                if self.config.max_time is not None and self.virtual_time > self.config.max_time:
                    self.status = SimulationStatus.TERMINATED
                    break
        except KeyboardInterrupt:
            self.status = SimulationStatus.FAILED
        finally:
            self.status = SimulationStatus.TERMINATED
        return self._traces

    def _record_event(self, event: ScheduledEvent) -> None:
        inputs_snapshot = dict(self._input_values)
        variables_snapshot = dict(self._variable_values)
        outputs_snapshot = dict(self._output_values)
        trace = TraceEntry(
            time=self.virtual_time,
            event=event.name,
            state=self._current_state,
            inputs=inputs_snapshot,
            outputs=outputs_snapshot,
            variables=variables_snapshot,
            description=f"Event: {event.event_type.value} - {event.name}",
        )
        self._traces.append(trace)

    def _record_error(self, event: ScheduledEvent, message: str) -> None:
        trace = TraceEntry(
            time=self.virtual_time,
            event=event.name,
            state=self._current_state,
            inputs={},
            outputs={},
            variables={},
            description=f"ERROR: {message}",
        )
        self._traces.append(trace)

    def _handle_event(self, event: ScheduledEvent) -> None:
        event_type = event.event_type
        name = event.name
        if event_type == EventType.TIMER_EXPIRATION:
            self._handle_timer_expiration(event)
        elif event_type == EventType.INPUT_INJECTION:
            self._handle_input_injection(event)
        elif event_type == EventType.TRANSITION:
            self._handle_transition_event(event)
        elif event_type == EventType.CONVERSION_COMPLETE:
            self._handle_conversion_complete(event)

    def _handle_timer_expiration(self, event: ScheduledEvent) -> None:
        timer_name = event.data.get("timer_name", event.name) if event.data else event.name
        if timer_name in self._active_timers:
            timer = self._active_timers[timer_name]
            timer.active = False
            self._evaluate_all_transitions()

    def _handle_input_injection(self, event: ScheduledEvent) -> None:
        data = event.data or {}
        signal_name = data.get("signal_name", event.name)
        value = data.get("value")
        if signal_name in self._input_values:
            self._input_values[signal_name] = value
        self._evaluate_all_transitions()

    def _handle_transition_event(self, event: ScheduledEvent) -> None:
        pass

    def _handle_conversion_complete(self, event: ScheduledEvent) -> None:
        pass

    def _evaluate_all_transitions(self) -> None:
        transitions = self.model.transitions or {}
        enabled_transitions: List[Transition] = []
        for t_name, transition in transitions.items():
            if self._current_state == transition.target_state and transition.target_state != self._current_state:
                continue
            if transition.guard_condition:
                try:
                    guard_result = evaluate_guard_condition(
                        transition.guard_condition,
                        self._variable_values,
                        self._input_values,
                    )
                    if not guard_result:
                        continue
                except (ExpressionError, ExpressionTypeError):
                    continue
            else:
                guard_result = True
            enabled_transitions.append((transition, guard_result))
        if not enabled_transitions:
            return
        priority_order = {Priority.CRITICAL: 0, Priority.HIGH: 1, Priority.NORMAL: 2, Priority.LOW: 3}
        enabled_transitions.sort(key=lambda t: priority_order.get(t[0].priority, 2))
        for transition, _ in enabled_transitions:
            self._execute_transition(transition)

    def _execute_transition(self, transition: Transition) -> None:
        old_state = self._current_state
        new_state = transition.target_state
        previous_state = old_state
        if old_state and old_state in self.model.states:
            state = self.model.states[old_state]
            for action in state.exit_actions:
                self._execute_action(action, old_state)
        if new_state in self.model.states:
            state = self.model.states[new_state]
            for action in state.entry_actions:
                self._execute_action(action, new_state)
        for action in transition.actions:
            self._execute_action(action, transition)
        self._current_state = new_state
        self._process_transition_side_effects(transition)
        self._record_transition_trace(previous_state, new_state, transition)

    def _execute_action(self, action: str, context: Any) -> None:
        action = action.strip()
        if "=" in action:
            parts = action.split("=", 1)
            var_name = parts[0].strip()
            expr = parts[1].strip()
            try:
                variables = dict(self._variable_values)
                value = evaluate_expression(expr, variables)
                self._variable_values[var_name] = value
            except (ExpressionError, ExpressionTypeError):
                pass
        elif action.startswith("start_timer("):
            try:
                inner = action[len("start_timer("):-1]
                parts = [p.strip() for p in inner.split(",", 1)]
                if len(parts) == 2:
                    timer_name = parts[0]
                    duration = float(parts[1])
                    if timer_name in self.model.timers:
                        timer = self.model.timers[timer_name]
                        self._active_timers[timer_name] = timer
                        self.schedule_timer(timer_name, duration)
            except (ValueError, KeyError):
                pass
        elif action.startswith("stop_timer("):
            try:
                inner = action[len("stop_timer("):-1]
                timer_name = inner.strip()
                if timer_name in self._active_timers:
                    self._active_timers[timer_name].active = False
            except KeyError:
                pass
        elif action.startswith("set_output("):
            try:
                inner = action[len("set_output("):-1]
                parts = [p.strip() for p in inner.split(",", 1)]
                if len(parts) == 2:
                    signal_name = parts[0]
                    value_expr = parts[1]
                    variables = dict(self._variable_values)
                    variables.update(dict(self._input_values))
                    value = evaluate_expression(value_expr, variables)
                    if signal_name in self._output_values:
                        self._output_values[signal_name] = value
            except (ExpressionError, ExpressionTypeError, KeyError):
                pass
        elif action == "reset":
            self.reset()

    def _process_transition_side_effects(self, transition: Transition) -> None:
        pass

    def _record_transition_trace(
        self, previous_state: Optional[str], new_state: str, transition: Transition
    ) -> None:
        inputs_snapshot = dict(self._input_values)
        variables_snapshot = dict(self._variable_values)
        outputs_snapshot = dict(self._output_values)
        trace = TraceEntry(
            time=self.virtual_time,
            event=f"TRANSITION_{transition.source_state}_to_{transition.target_state}",
            state=new_state,
            inputs=inputs_snapshot,
            outputs=outputs_snapshot,
            variables=variables_snapshot,
            transition=f"{transition.source_state}->{transition.target_state}",
            description=f"Transition: {transition.source_state} -> {transition.target_state}",
        )
        self._traces.append(trace)

    def get_state(self) -> Dict[str, Any]:
        return {
            "virtual_time": self.virtual_time,
            "current_state": self._current_state,
            "status": self.status.name,
            "event_count": self._completed_events,
            "input_values": dict(self._input_values),
            "output_values": dict(self._output_values),
            "variable_values": dict(self._variable_values),
        }

    def get_trace(self) -> List[Dict[str, Any]]:
        return [t.to_dict() for t in self._traces]


def evaluate_guard_condition(
    guard_condition: str,
    variable_values: Dict[str, Any],
    input_values: Dict[str, Any],
) -> bool:
    variables = {**variable_values, **input_values}
    return evaluate_expression(guard_condition, variables)
