from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple, Union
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
    Priority,
    EventType,
    SimulationStatus,
)
from embetwin.core.types import DataType, BoundingBox, SimulationConfig


class EventHandler:
    """Handler for discrete events in the simulation.

    Responsible for processing individual event types and
    coordinating with the simulation engine state.
    """

    def __init__(self, engine: Any):
        self.engine = engine

    def handle(self, event: Any) -> bool:
        """Handle a scheduled event.

        Subclasses should implement this to process specific event types.

        Returns:
            True if the event was handled successfully, False otherwise.
        """
        raise NotImplementedError()

    def inject_input(self, signal_name: str, value: Any, time: float) -> None:
        """Inject an input value at a specific time."""
        self.engine.inject_input(signal_name, value, time)


class TimerManager:
    """Manages timer operations within the simulation.

    Tracks active timers and handles expiration events.
    """

    def __init__(self, engine: Any):
        self.engine = engine
        self._timers: Dict[str, Any] = {}

    def start(self, timer_name: str, duration: float, event_name: str) -> None:
        """Start a timer with the given duration.

        Args:
            timer_name: Name of the timer (must be defined in model)
            duration: Duration in virtual time units
            event_name: Name of the event to fire on expiration
        """
        if timer_name not in self.engine.model.timers:
            raise ValueError(f"Timer '{timer_name}' not defined in model")

        self.engine.schedule_event(
            event_type=EventType.TIMER_EXPIRATION,
            name=event_name,
            time=self.engine.virtual_time + duration,
            data={"timer_name": timer_name},
            priority=Priority.NORMAL,
        )

    def stop(self, timer_name: str) -> None:
        """Stop a timer.

        Args:
            timer_name: Name of the timer to stop
        """
        if timer_name in self.engine._active_timers:
            self.engine._active_timers[timer_name].active = False

    def is_active(self, timer_name: str) -> bool:
        """Check if a timer is currently active.

        Args:
            timer_name: Name of the timer to check

        Returns:
            True if the timer is active
        """
        return timer_name in self.engine._active_timers and self.engine._active_timers[timer_name].active