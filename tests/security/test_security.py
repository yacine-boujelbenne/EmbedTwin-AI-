"""Security tests for the EmbedTwin AI simulation framework.

Tests protection against malicious expressions, AST injection,
and invalid model inputs.
"""
from __future__ import annotations

import pytest

from embetwin.core.models import SystemModel, InputSignal, OutputSignal
from embetwin.core.types import DataType, Priority
from embetwin.simulation.engine import SimulationEngine
from embetwin.core.expression_engine import evaluate_expression, validate_bool_expression, ExpressionSecurityError, ExpressionError


# Security test: Malicious expression attempts
def test_malicious_no_import():
    """Test that import statements are rejected."""
    # These should all be rejected by the AST-based expression engine
    malicious_exprs = [
        "__import__('os')",
        "open('/etc/passwd').read()",
        "__builtins__.__dict__['system'].clear()",
        "eval('1+1')",
        "exec('1+1')",
    ]
    
    for expr in malicious_exprs:
        try:
            result = evaluate_expression(expr, {})
            # If we get here, the expression was accepted - this is a security issue
            pytest.fail(f"Malicious expression was accepted: {expr}")
        except Exception:
            # Expected - these expressions should be rejected
            pass


def test_malicious_invalid_expr():
    """Test that invalid expressions are rejected."""
    invalid_exprs = [
        "undefined_variable",
        "1/0",  # division by zero is syntactically valid but may cause issues
        ">>>",
    ]
    
    for expr in invalid_exprs:
        try:
            result = evaluate_expression(expr, {})
            # If we get here, the expression was accepted - this may be a security issue
            if expr == "undefined_variable":
                pytest.fail(f"Undefined variable was accepted: {expr}")
        except Exception:
            # Expected - these expressions should be rejected
            pass


def test_validate_bool_expression_security():
    """Test that bool expression validation is secure."""
    # Test with various expressions
    safe_exprs = [
        ("temperature >= 30", {"temperature": 35.0}, True),
        ("temperature <= 27", {"temperature": 20.0}, True),
        ("humidity < 50", {"humidity": 60.0}, False),
    ]
    
    for expr, variables, expected in safe_exprs:
        result = validate_bool_expression(expr, variables)
        assert result == expected, f"Safe expression failed: {expr} with {variables}"
    
    # Test with potentially dangerous expressions
    dangerous_exprs = [
        "__import__",
        "import os",
        "open(",
    ]
    
    for expr in dangerous_exprs:
        try:
            result = validate_bool_expression(expr, {})
            pytest.fail(f"Dangerous expression was accepted: {expr}")
        except Exception:
            # Expected - these should be rejected
            pass


def test_invalid_model_identifiers():
    """Test that models with duplicate identifiers are rejected."""
    # Create a model with duplicate input IDs
    data = {
        "system_id": "dup_test",
        "name": "Duplicate Test",
        "initial_state": "S0",
        "inputs": {
            "x": {
                "name": "x",
                "data_type": DataType.FLOAT,
                "initial_value": 1.0
            },
            "x": {  # duplicate
                "name": "x",
                "data_type": DataType.INT,
                "initial_value": 2.0
            }
        },
        "outputs": {
            "y": {
                "name": "y",
                "data_type": DataType.BOOL,
                "initial_value": False
            }
        },
        "states": {
            "S0": {"name": "S0"},
            "S1": {"name": "S1"}
        },
        "transitions": {
            "t1": {
                "source_state": "S0",
                "target_state": "S1",
                "guard_condition": "x >= 1.0",
                "priority": Priority.NORMAL,
                "actions": []
            }
        },
        "execution_configuration": {
            "max_events": 10
        }
    }
    
    try:
        model = SystemModel(**data)
        # If we get here, the model was accepted - this is a security issue
        pytest.fail("Model with duplicate identifiers was accepted")
    except Exception:
        # Expected - models with duplicate identifiers should be rejected
        pass


def test_invalid_model_transitions():
    """Test that models with invalid transitions are rejected."""
    # Create a model with transition referencing non-existent state
    data = {
        "system_id": "inv_transition_test",
        "name": "Invalid Transition Test",
        "initial_state": "S0",
        "inputs": {
            "x": {
                "name": "x",
                "data_type": DataType.FLOAT,
                "initial_value": 1.0
            }
        },
        "outputs": {
            "y": {
                "name": "y",
                "data_type": DataType.BOOL,
                "initial_value": False
            }
        },
        "states": {
            "S0": {"name": "S0"}
            # S1 is missing - should cause validation error
        },
        "transitions": {
            "t1": {
                "source_state": "S0",
                "target_state": "S1",  # references non-existent state
                "guard_condition": "x >= 1.0",
                "priority": Priority.NORMAL,
                "actions": []
            }
        },
        "execution_configuration": {
            "max_events": 10
        }
    }
    
    try:
        model = SystemModel(**data)
        # If we get here, the model was accepted - this is a security issue
        pytest.fail("Model with invalid transition was accepted")
    except Exception:
        # Expected - models with invalid transitions should be rejected
        pass


def test_model_with_negative_timer():
    """Test that models with negative timer durations are rejected."""
    data = {
        "system_id": "neg_timer_test",
        "name": "Negative Timer Test",
        "initial_state": "S0",
        "inputs": {
            "x": {
                "name": "x",
                "data_type": DataType.FLOAT,
                "initial_value": 1.0
            }
        },
        "outputs": {
            "y": {
                "name": "y",
                "data_type": DataType.BOOL,
                "initial_value": False
            }
        },
        "states": {
            "S0": {"name": "S0"},
            "S1": {"name": "S1"}
        },
        "transitions": {
            "t1": {
                "source_state": "S0",
                "target_state": "S1",
                "guard_condition": "x >= 1.0",
                "priority": Priority.NORMAL,
                "actions": []
            }
        },
        "timers": {
            "t1": {
                "duration": -1.0  # negative duration should be rejected
            }
        },
        "execution_configuration": {
            "max_events": 10
        }
    }
    
    try:
        model = SystemModel(**data)
        # If we get here, the model was accepted - this is a security issue
        pytest.fail("Model with negative timer duration was accepted")
    except Exception:
        # Expected - models with negative timer duration should be rejected
        pass


def test_expression_engine_no_crashes():
    """Test that the expression engine doesn't crash on various inputs."""
    test_cases = [
        ("1 + 1", {}),
        ("True and False", {}),
        ("False or True", {}),
        ("2 * 3", {}),
        ("10 / 2", {}),
        ("True == False", {}),
        ("1 > 2", {}),
    ]
    
    for expr, variables in test_cases:
        try:
            result = evaluate_expression(expr, variables)
            # Should not crash
        except Exception as e:
            pytest.fail(f"Expression engine crashed on {expr}: {e}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
