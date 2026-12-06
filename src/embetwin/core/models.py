from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, FrozenSet, Union
from enum import Enum
from pydantic import Field, validator, model_validator, BaseModel

from embetwin.core.types import (
    DataType,
    SignalDirection,
    EventType,
    Priority,
    SimulationStatus,
    TraceEntry,
    SignalName,
    VariableName,
    StateName,
    TransitionId,
    TimerName,
    SystemId,
)


class InputSignal(BaseModel):
    """An input signal to the system."""

    name: SignalName
    data_type: DataType
    initial_value: Any = Field(default=None)
    minimum_value: Optional[Any] = Field(default=None)
    maximum_value: Optional[Any] = Field(default=None)
    description: str = ""

    @validator("initial_value")
    def validate_initial_value(cls, v: Any) -> Any:
        """Basic initial value validation - detailed checks in model_validator."""
        if v is not None:
            pass
        return v

    @validator("minimum_value", "maximum_value")
    def validate_bounds(cls, v: Any) -> Any:
        """Basic bounds value validation."""
        return v


class OutputSignal(BaseModel):
    """An output signal from the system."""

    name: SignalName
    data_type: DataType
    initial_value: Any = Field(default=None)
    description: str = ""

    @validator("initial_value")
    def validate_initial_value(cls, v: Any) -> Any:
        """Basic initial value validation - detailed checks in model_validator."""
        if v is not None:
            pass
        return v


class InternalVariable(BaseModel):
    """An internal variable within the system."""

    name: VariableName
    data_type: DataType
    initial_value: Any = Field(default=None)
    description: str = ""
    bounds_minimum: Optional[Any] = Field(default=None)
    bounds_maximum: Optional[Any] = Field(default=None)

    @validator("initial_value")
    def validate_initial_value(cls, v: Any) -> Any:
        """Basic initial value validation - detailed checks in model_validator."""
        if v is not None:
            pass
        return v

    def validate_value(self, value: Any) -> bool:
        """Validate a value against the variable's bounds and type."""
        if self.bounds_minimum is not None and value < self.bounds_minimum:
            return False
        if self.bounds_maximum is not None and value > self.bounds_maximum:
            return False
        return True


class State(BaseModel):
    """A state in the finite state machine."""

    name: StateName
    description: str = ""
    entry_actions: List[str] = Field(default_factory=list)
    exit_actions: List[str] = Field(default_factory=list)


class Transition(BaseModel):
    """A transition between states in the FSM."""

    source_state: StateName
    target_state: StateName
    guard_condition: Optional[str] = None
    priority: Priority = Priority.NORMAL
    actions: List[str] = Field(default_factory=list)
    triggering_event: Optional[str] = None

    @validator("source_state")
    def validate_source_state(cls, v: str) -> str:
        return v

    @validator("target_state")
    def validate_target_state(cls, v: str) -> str:
        return v


class Timer(BaseModel):
    """A timer that can trigger events at expiration."""

    name: TimerName
    duration: float = Field(default=1.0)
    active: bool = True
    expiration_event: Optional[str] = None

    @validator("duration")
    def validate_duration(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("Timer duration must be positive")
        return v


class EventModel(BaseModel):
    """A discrete event in the simulation scheduler."""

    name: str
    event_type: EventType
    time: float = Field(default=0.0)
    source: Optional[str] = None
    target: Optional[str] = None
    data: Optional[Dict[str, Any]] = None

    @validator("time")
    def validate_time(cls, v: float) -> float:
        if v < 0:
            raise ValueError("Event time must be non-negative")
        return v


class SystemModel(BaseModel):
    """The complete behavioral simulation model (the IR)."""

    system_id: SystemId
    name: str
    description: str = ""
    version: str = "1.0.0"
    inputs: Dict[str, InputSignal] = Field(default_factory=dict)
    outputs: Dict[str, OutputSignal] = Field(default_factory=dict)
    variables: Dict[str, InternalVariable] = Field(default_factory=dict)
    states: Dict[str, State] = Field(default_factory=dict)
    transitions: Dict[str, Transition] = Field(default_factory=dict)
    events: Dict[str, EventModel] = Field(default_factory=dict)
    timers: Dict[str, Timer] = Field(default_factory=dict)
    initial_state: StateName
    execution_configuration: Dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_model(self) -> "SystemModel":
        """Global validation across all fields."""
        # Check for duplicate identifiers
        all_ids = list(self.inputs.keys()) + list(self.outputs.keys()) + list(self.variables.keys())
        if len(all_ids) != len(set(all_ids)):
            raise ValueError("Duplicate signal/variable identifiers detected")

        # Validate initial state exists
        if self.initial_state not in self.states:
            raise ValueError(f"Initial state '{self.initial_state}' not defined in states")

        # Validate transitions reference valid states
        for t_name, transition in self.transitions.items():
            if transition.source_state not in self.states:
                raise ValueError(f"Transition '{t_name}': source state '{transition.source_state}' not defined")
            if transition.target_state not in self.states:
                raise ValueError(f"Transition '{t_name}': target state '{transition.target_state}' not defined")

        # Validate timer durations
        for t_name, timer in self.timers.items():
            if timer.duration <= 0:
                raise ValueError(f"Timer '{t_name}': duration must be positive")

        # Validate input initial values
        for s_name, signal in self.inputs.items():
            if signal.initial_value is not None:
                dtype = signal.data_type
                if dtype == DataType.INT and not isinstance(signal.initial_value, int):
                    raise ValueError(f"Input '{s_name}': initial value must be INT")
                if dtype == DataType.FLOAT and not isinstance(signal.initial_value, (int, float)):
                    raise ValueError(f"Input '{s_name}': initial value must be FLOAT")
                if dtype == DataType.BOOL and not isinstance(signal.initial_value, bool):
                    raise ValueError(f"Input '{s_name}': initial value must be BOOL")

        # Validate output initial values
        for s_name, signal in self.outputs.items():
            if signal.initial_value is not None:
                dtype = signal.data_type
                if dtype == DataType.INT and not isinstance(signal.initial_value, int):
                    raise ValueError(f"Output '{s_name}': initial value must be INT")
                if dtype == DataType.FLOAT and not isinstance(signal.initial_value, (int, float)):
                    raise ValueError(f"Output '{s_name}': initial value must be FLOAT")
                if dtype == DataType.BOOL and not isinstance(signal.initial_value, bool):
                    raise ValueError(f"Output '{s_name}': initial value must be BOOL")

        # Validate variable initial values
        for v_name, var in self.variables.items():
            dtype = var.data_type
            init = var.initial_value
            if init is not None:
                if dtype == DataType.INT and not isinstance(init, int):
                    raise ValueError(f"Variable '{v_name}': initial value must be INT")
                if dtype == DataType.FLOAT and not isinstance(init, (int, float)):
                    raise ValueError(f"Variable '{v_name}': initial value must be FLOAT")
                if dtype == DataType.BOOL and not isinstance(init, bool):
                    raise ValueError(f"Variable '{v_name}': initial value must be BOOL")
                if dtype == DataType.ENUM and not isinstance(init, str):
                    raise ValueError(f"Variable '{v_name}': initial value must be ENUM str")
                # Check bounds
                if var.bounds_minimum is not None and init < var.bounds_minimum:
                    raise ValueError(f"Variable '{v_name}': initial value {init} below minimum {var.bounds_minimum}")
                if var.bounds_maximum is not None and init > var.bounds_maximum:
                    raise ValueError(f"Variable '{v_name}': initial value {init} above maximum {var.bounds_maximum}")

        return self

# 