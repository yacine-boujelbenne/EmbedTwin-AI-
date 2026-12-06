from __future__ import annotations

from enum import Enum, auto
from typing import Any, Dict, List, Optional, Union, Tuple, Set, FrozenSet
from datetime import datetime, timedelta


class DataType(Enum):
    """Supported data types for signals and variables."""

    BOOL = auto()
    INT = auto()
    FLOAT = auto()
    STRING = auto()
    ENUM = auto()


class SignalDirection(Enum):
    """Direction of a signal."""

    INPUT = auto()
    OUTPUT = auto()
    INTERNAL = auto()


class EventType(Enum):
    """Types of events in the simulation."""

    TRANSITION = auto()
    TIMER_EXPIRATION = auto()
    INPUT_INJECTION = auto()
    CONVERSION_COMPLETE = auto()


class Priority(Enum):
    """Transition priority levels."""

    LOW = auto()
    NORMAL = auto()
    HIGH = auto()
    CRITICAL = auto()


class SimulationStatus(Enum):
    """Status of a running simulation."""

    IDLE = auto()
    RUNNING = auto()
    PAUSED = auto()
    TERMINATED = auto()
    FAILED = auto()


class TraceEntry:
    """A single entry in the simulation trace."""

    def __init__(
        self,
        time: float,
        event: str,
        state: Optional[str],
        inputs: Dict[str, Any],
        outputs: Dict[str, Any],
        variables: Dict[str, Any],
        transition: Optional[str] = None,
        description: str = "",
    ):
        self.time = time
        self.event = event
        self.state = state
        self.inputs = inputs
        self.outputs = outputs
        self.variables = variables
        self.transition = transition
        self.description = description

    def to_dict(self) -> Dict[str, Any]:
        return {
            "time": self.time,
            "event": self.event,
            "state": self.state,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "variables": self.variables,
            "transition": self.transition,
            "description": self.description,
        }


class SimulationConfig:
    """Configuration for simulation execution."""

    def __init__(
        self,
        max_events: int = 10000,
        max_time: Optional[float] = None,
        terminate_on_idle: bool = False,
        reset_on_input_change: bool = True,
    ):
        self.max_events = max_events
        self.max_time = max_time
        self.terminate_on_idle = terminate_on_idle
        self.reset_on_input_change = reset_on_input_change


# Type aliases for the behavioral model
SignalName = str
VariableName = str
StateName = str
TransitionId = str
TimerName = str
SystemId = str


# Constant definitions for common values
BOOLEAN_TRUE = True
BOOLEAN_FALSE = False
DEFAULT_TIMEOUT = float("inf")


class BoundingBox:
    """Represents valid bounds for a signal or variable."""

    def __init__(
        self,
        minimum: Optional[Union[int, float]] = None,
        maximum: Optional[Union[int, float]] = None,
    ):
        self.minimum = minimum
        self.maximum = maximum

    def validate(self, value: Union[int, float]) -> bool:
        """Validate that a value falls within bounds."""
        if self.minimum is not None and value < self.minimum:
            return False
        if self.maximum is not None and value > self.maximum:
            return False
        return True

    def __repr__(self) -> str:
        return f"Bounds(min={self.minimum}, max={self.maximum})"