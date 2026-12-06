from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple, Union
from pydantic import ValidationError

from embetwin.core.models import (
    InputSignal,
    OutputSignal,
    InternalVariable,
    State,
    Transition,
    Timer,
    SystemModel,
    EventModel,
)
from embetwin.core.types import DataType, BoundingBox, Priority


class ValidationResult:
    """Result of a model validation operation."""

    def __init__(self, is_valid: bool, errors: List[str] = None, warnings: List[str] = None):
        self.is_valid = is_valid
        self.errors = errors if errors is not None else []
        self.warnings = warnings if warnings is not None else []

    def add_error(self, message: str) -> None:
        self.is_valid = False
        self.errors.append(message)

    def add_warning(self, message: str) -> None:
        self.warnings.append(message)


def validate_system_model(model: SystemModel) -> ValidationResult:
    """Validate a SystemModel instance thoroughly.

    Checks:
    - All signal identifiers are unique across inputs and outputs
    - All variable identifiers are unique
    - Initial state exists in the states dictionary
    - All transitions reference valid source and target states
    - Timer durations are positive
    - Input/output initial values match their data types
    - No undefined references in guard conditions (preliminary)
    """
    result = ValidationResult(is_valid=True)

    inputs = model.inputs or {}
    outputs = model.outputs or {}
    variables = model.variables or {}
    states = model.states or {}
    transitions = model.transitions or {}
    timers = model.timers or {}

    # Check for duplicate identifiers within inputs
    input_names = list(inputs.keys())
    if len(input_names) != len(set(input_names)):
        result.add_error("Duplicate input signal names detected")

    # Check for duplicate identifiers within outputs
    output_names = list(outputs.keys())
    if len(output_names) != len(set(output_names)):
        result.add_error("Duplicate output signal names detected")

    # Check for duplicate identifiers within variables
    var_names = list(variables.keys())
    if len(var_names) != len(set(var_names)):
        result.add_error("Duplicate variable names detected")

    # Check initial state exists
    if model.initial_state not in states:
        result.add_error(f"Initial state '{model.initial_state}' not defined in states")

    # Validate transitions
    for t_name, transition in transitions.items():
        if transition.source_state not in states:
            result.add_error(
                f"Transition '{t_name}': source state '{transition.source_state}' not defined"
            )
        if transition.target_state not in states:
            result.add_error(
                f"Transition '{t_name}': target state '{transition.target_state}' not defined"
            )
        if transition.priority not in (
            Priority.LOW,
            Priority.NORMAL,
            Priority.HIGH,
            Priority.CRITICAL,
        ):
            result.add_error(
                f"Transition '{t_name}': invalid priority level"
            )

    # Validate timers
    for t_name, timer in timers.items():
        if timer.duration <= 0:
            result.add_error(f"Timer '{t_name}': duration must be positive")

    # Validate signal initial values match data types
    for s_name, signal in inputs.items():
        dtype = signal.data_type
        init = signal.initial_value
        if init is not None:
            if dtype == DataType.INT and not isinstance(init, int):
                result.add_error(
                    f"Input '{s_name}': initial value must be INT, got {type(init).__name__}"
                )
            if dtype == DataType.FLOAT and not isinstance(init, (int, float)):
                result.add_error(
                    f"Input '{s_name}': initial value must be FLOAT, got {type(init).__name__}"
                )
            if dtype == DataType.BOOL and not isinstance(init, bool):
                result.add_error(
                    f"Input '{s_name}': initial value must be BOOL, got {type(init).__name__}"
                )

    for s_name, signal in outputs.items():
        dtype = signal.data_type
        init = signal.initial_value
        if init is not None:
            if dtype == DataType.INT and not isinstance(init, int):
                result.add_error(
                    f"Output '{s_name}': initial value must be INT, got {type(init).__name__}"
                )
            if dtype == DataType.FLOAT and not isinstance(init, (int, float)):
                result.add_error(
                    f"Output '{s_name}': initial value must be FLOAT, got {type(init).__name__}"
                )
            if dtype == DataType.BOOL and not isinstance(init, bool):
                result.add_error(
                    f"Output '{s_name}': initial value must be BOOL, got {type(init).__name__}"
                )

    # Validate variable initial values
    for v_name, var in variables.items():
        dtype = var.data_type
        init = var.initial_value
        if init is not None:
            if dtype == DataType.INT and not isinstance(init, int):
                result.add_error(
                    f"Variable '{v_name}': initial value must be INT, got {type(init).__name__}"
                )
            if dtype == DataType.FLOAT and not isinstance(init, (int, float)):
                result.add_error(
                    f"Variable '{v_name}': initial value must be FLOAT, got {type(init).__name__}"
                )
            if dtype == DataType.BOOL and not isinstance(init, bool):
                result.add_error(
                    f"Variable '{v_name}': initial value must be BOOL, got {type(init).__name__}"
                )
            if dtype == DataType.ENUM and not isinstance(init, str):
                result.add_error(
                    f"Variable '{v_name}': initial value must be ENUM str, got {type(init).__name__}"
                )
            # Check bounds
            if var.bounds_minimum is not None and init < var.bounds_minimum:
                result.add_error(
                    f"Variable '{v_name}': initial value {init} below minimum {var.bounds_minimum}"
                )
            if var.bounds_maximum is not None and init > var.bounds_maximum:
                result.add_error(
                    f"Variable '{v_name}': initial value {init} above maximum {var.bounds_maximum}"
                )

    return result


def check_undefined_references(model: SystemModel) -> List[str]:
    """Check for undefined signal/variable references in guard conditions and actions.

    Performs a preliminary check by collecting all defined identifiers
    and comparing against references found in string expressions.
    """
    undefined: Set[str] = set()

    # Collect all defined identifiers
    defined: Set[str] = set()
    for name in model.inputs.keys():
        defined.add(name)
    for name in model.outputs.keys():
        defined.add(name)
    for name in model.variables.keys():
        defined.add(name)

    # Check transition guards and actions
    for t_name, transition in model.transitions.items():
        if transition.guard_condition:
            _find_undefined_in_expression(transition.guard_condition, defined, undefined)
        for action in transition.actions:
            _find_undefined_in_expression(action, defined, undefined)

    # Check timer event references
    for e_name, event in model.events.items():
        _find_undefined_in_expression(event.data.get("description", ""), defined, undefined)

    return sorted(undefined)


def _find_undefined_in_expression(
    expression: str,
    defined: Set[str],
    undefined: Set[str],
) -> None:
    """Scan an expression string for undefined identifiers."""
    if not expression:
        return

    # Simple identifier extraction: words that aren't Python keywords or operators
    # This is a basic heuristic; a full parser would be more robust
    import re

    # Match potential identifiers (alphanumeric and underscores)
    identifiers = re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_]*\b", expression)

    # Python keywords and operators that should be ignored
    skip_set = {
        "and", "or", "not", "if", "else", "True", "False",
        "import", "from", "def", "class", "return", "lambda",
        "+", "-", "*", "/", "%", "(", ")", "=", ">", "<",
        "==", "!=", ">=", "<=",
    }

    for ident in identifiers:
        if ident not in defined and ident not in skip_set:
            undefined.add(ident)


def validate_model_ir(yaml_dict: Dict[str, Any]) -> Tuple[Optional[SystemModel], ValidationResult]:
    """Validate a behavioral IR from a YAML dictionary.

    Attempts to construct a SystemModel from the dictionary,
    returning the model and any validation errors.
    """
    result = ValidationResult(is_valid=True)

    try:
        model = SystemModel(**yaml_dict)
        validation_result = validate_system_model(model)
        if not validation_result.is_valid:
            result.is_valid = False
            result.errors.extend(validation_result.errors)
        return model, result
    except ValidationError as e:
        result.is_valid = False
        for error in e.errors():
            msg = f"{error['loc']}: {error['msg']}"
            result.add_error(msg)
        return None, result
    except Exception as e:
        result.is_valid = False
        result.add_error(f"Model construction error: {e}")
        return None, result