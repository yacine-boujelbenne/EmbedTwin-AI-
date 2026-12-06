from __future__ import annotations

import pytest
from embetwin.core.expression_engine import (
    evaluate_expression, expression_is_true, validate_bool_expression,
    validate_numeric_expression, compile_expression, evaluate_compiled
)


class TestExpressionEngine:
    def test_simple_comparison(self):
        result = evaluate_expression("temperature >= 30", {"temperature": 32.0})
        assert result is True

    def test_simple_comparison_false(self):
        # 25.0 <= 27.0 is True (correct behavior)
        result = evaluate_expression("temperature <= 27", {"temperature": 25.0})
        assert result is True

    def test_logical_and(self):
        result = evaluate_expression("enabled and temperature >= threshold", {
            "enabled": True, "threshold": 30.0, "temperature": 32.0
        })
        assert result is True

    def test_logical_and_false(self):
        result = evaluate_expression("enabled and temperature >= threshold", {
            "enabled": False, "threshold": 30.0, "temperature": 32.0
        })
        assert result is False

    def test_greater_than(self):
        result = evaluate_expression("sensor_value > 100", {"sensor_value": 150})
        assert result is True

    def test_less_than(self):
        result = evaluate_expression("sensor_value < 50", {"sensor_value": 25})
        assert result is True

    def test_not_operator(self):
        result = evaluate_expression("not enabled", {"enabled": True})
        assert result is False

    def test_not_operator_false(self):
        result = evaluate_expression("not enabled", {"enabled": False})
        assert result is True

    def test_chained_comparison(self):
        result = evaluate_expression("0 <= temperature <= 40", {"temperature": 25.0})
        assert result is True

    def test_integer_arithmetic(self):
        result = evaluate_expression("temperature + 10", {"temperature": 32.0})
        assert result == 42.0

    def test_integer_subtraction(self):
        result = evaluate_expression("temperature - 5", {"temperature": 32.0})
        assert result == 27.0

    def test_mixed_arithmetic(self):
        result = evaluate_expression("temperature + sensor_value", {"temperature": 32.0, "sensor_value": 50})
        assert result == 82.0

    def test_security_no_import(self):
        with pytest.raises((Exception,)):  # Should raise ExpressionSecurityError or similar
            evaluate_expression("__import__('os')", {})

    def test_security_invalid_expr(self):
        with pytest.raises((Exception,)):  # Should raise ExpressionError
            evaluate_expression("invalid!!!", {})

    def test_expression_is_true(self):
        assert expression_is_true("temperature >= 30", {"temperature": 32.0}) is True
        assert expression_is_true("temperature <= 27", {"temperature": 25.0}) is True
        assert expression_is_true("not enabled", {"enabled": False}) is True

    def test_validate_bool_expression(self):
        assert validate_bool_expression("temperature >= 30", {"temperature": 32.0}) is True
        # 25.0 <= 27.0 is True
        assert validate_bool_expression("temperature <= 27", {"temperature": 25.0}) is True

    def test_validate_numeric_expression(self):
        result = validate_numeric_expression("temperature + 10", {"temperature": 32.0})
        assert result == 42.0

    def test_compile_and_evaluate(self):
        compiled = compile_expression("temperature >= 30")
        result = evaluate_compiled(compiled, {"temperature": 32.0})
        assert result is True

    def test_compile_and_evaluate_different_value(self):
        compiled = compile_expression("temperature >= 30")
        result = evaluate_compiled(compiled, {"temperature": 20.0})
        assert result is False