from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple, Union
from embetwin.core.models import (
    SystemModel,
    InputSignal,
    OutputSignal,
    InternalVariable,
    TraceEntry,
)
from embetwin.core.expression_engine import evaluate_expression, ExpressionError


class SignalManager:
    """Manages input, output, and internal signal values.

    Responsible for:
    - Reading and writing signal values
    - Validating value ranges and types
    - Updating output values based on transitions
    - Tracking signal changes for trace recording
    """

    def __init__(self, engine: Any):
        self.engine = engine
        self._inputs: Dict[str, Any] = {}
        self._outputs: Dict[str, Any] = {}
        self._variables: Dict[str, Any] = {}

    def initialize(self) -> None:
        """Initialize signal values from the model configuration."""
        # Initialize inputs
        for signal_name, signal in self.engine.model.inputs.items():
            self._inputs[signal_name] = signal.initial_value

        # Initialize outputs
        for signal_name, signal in self.engine.model.outputs.items():
            self._outputs[signal_name] = signal.initial_value

        # Initialize variables
        for var_name, variable in self.engine.model.variables.items():
            self._variables[var_name] = variable.initial_value

    def get_input(self, signal_name: str) -> Any:
        """Get the current value of an input signal.

        Args:
            signal_name: Name of the input signal

        Returns:
            Current input value
        """
        if signal_name not in self._inputs:
            raise ValueError(f"Input signal '{signal_name}' not defined")
        return self._inputs[signal_name]

    def set_input(self, signal_name: str, value: Any) -> None:
        """Set the value of an input signal.

        Args:
            signal_name: Name of the input signal
            value: Value to set
        """
        if signal_name not in self._inputs:
            raise ValueError(f"Input signal '{signal_name}' not defined")
        self._inputs[signal_name] = value

    def get_output(self, signal_name: str) -> Any:
        """Get the current value of an output signal.

        Args:
            signal_name: Name of the output signal

        Returns:
            Current output value
        """
        if signal_name not in self._outputs:
            raise ValueError(f"Output signal '{signal_name}' not defined")
        return self._outputs[signal_name]

    def set_output(self, signal_name: str, value: Any) -> None:
        """Set the value of an output signal.

        Args:
            signal_name: Name of the output signal
            value: Value to set
        """
        if signal_name not in self._outputs:
            raise ValueError(f"Output signal '{signal_name}' not defined")
        self._outputs[signal_name] = value

    def get_variable(self, var_name: str) -> Any:
        """Get the current value of an internal variable.

        Args:
            var_name: Name of the internal variable

        Returns:
            Current variable value
        """
        if var_name not in self._variables:
            raise ValueError(f"Internal variable '{var_name}' not defined")
        return self._variables[var_name]

    def set_variable(self, var_name: str, value: Any) -> None:
        """Set the value of an internal variable.

        Args:
            var_name: Name of the internal variable
            value: Value to set
        """
        if var_name not in self._variables:
            raise ValueError(f"Internal variable '{var_name}' not defined")
        self._variables[var_name] = value

    def evaluate_guard(self, guard_condition: str) -> bool:
        """Evaluate a guard condition using current signal and variable values.

        Args:
            guard_condition: The guard expression string

        Returns:
            True if the guard evaluates to True, False otherwise
        """
        variables = {**self._variables, **self._inputs}
        try:
            return evaluate_expression(guard_condition, variables)
        except (ExpressionError, ExpressionTypeError):
            return False

    def snapshot(self) -> Dict[str, Any]:
        """Get a snapshot of all signal and variable values.

        Returns:
            Dictionary of all current values
        """
        return {
            **{f"input_{k}": v for k, v in self._inputs.items()},
            **{f"output_{k}": v for k, v in self._outputs.items()},
            **{f"variable_{k}": v for k, v in self._variables.items()},
        }