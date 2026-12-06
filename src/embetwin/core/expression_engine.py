from __future__ import annotations

import ast
import operator
from typing import Any, Dict, Optional, Union
from embetwin.core.types import DataType, BOOLEAN_TRUE, BOOLEAN_FALSE


# Supported binary operators (Python AST node names)
_BINARY_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.And: operator.and_,
    ast.Or: operator.or_,
}

# Supported unary operators (Python AST node names)
# UAdd = unary positive, USub = unary negative, Not = logical NOT
_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
    ast.Not: operator.not_,
}

# Comparison operators
_COMPARISON_OPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}

# Set of all comparison operator AST node types for validation
_COMPARISON_OP_TYPES = {
    ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
}


class ExpressionError(Exception):
    """Raised when an expression cannot be safely evaluated."""

    pass


class ExpressionSecurityError(ExpressionError):
    """Raised when an expression fails security validation."""

    pass


class ExpressionTypeError(ExpressionError):
    """Raised when an expression type mismatch occurs."""

    pass


def _validate_ast_node(node: ast.AST, _in_compare: bool = False) -> None:
    """Recursively validate that an AST node contains only supported operations.

    Args:
        node: The AST node to validate
        _in_compare: Internal flag - True if we're validating inside a comparison
    """
    if isinstance(node, ast.Constant):
        # Literals (bool, int, float, str, None)
        if not isinstance(node.value, (bool, int, float, str, type(None))):
            raise ExpressionSecurityError(
                f"Unsupported constant type: {type(node.value)}"
            )
        return

    if isinstance(node, ast.Name):
        # Variable reference - allowed
        return

    if isinstance(node, ast.BoolOp):
        # AND/OR operations
        for value in node.values:
            _validate_ast_node(value, _in_compare=False)
        return

    if isinstance(node, ast.BinOp):
        # Binary operations: +, -, *, /, %
        # Only allow supported operator types
        if type(node.op) not in _BINARY_OPS:
            raise ExpressionSecurityError(
                f"Unsupported binary operator: {type(node.op).__name__}"
            )
        # Recursively validate operands
        _validate_ast_node(node.left, _in_compare=False)
        _validate_ast_node(node.right, _in_compare=False)
        return

    if isinstance(node, ast.Compare):
        # Comparison: validate left, comparators, and ops
        _validate_ast_node(node.left, _in_compare=False)
        for comparator in node.comparators:
            _validate_ast_node(comparator, _in_compare=False)
        for op in node.ops:
            # Comparison operators are allowed when inside a Compare node
            if type(op) in _COMPARISON_OP_TYPES:
                continue
            _validate_ast_node(op, _in_compare=True)
        return

    if isinstance(node, ast.UnaryOp):
        # -, +, not
        if type(node.op) not in _UNARY_OPS:
            raise ExpressionSecurityError(
                f"Unsupported unary operator: {type(node.op).__name__}"
            )
        _validate_ast_node(node.operand, _in_compare=False)
        return

    if isinstance(node, ast.Expression):
        _validate_ast_node(node.body, _in_compare=False)
        return

    # Reject anything else
    raise ExpressionSecurityError(
        f"Unsupported AST node type: {type(node).__name__}"
    )


def _evaluate_ast_node(
    node: ast.AST,
    variables: Dict[str, Any],
) -> Any:
    """Evaluate a validated AST node recursively.

    Supports:
    - Boolean constants (True, False)
    - Numeric constants
    - Variable references
    - Binary: +, -, *, /, %
    - Logical: AND, OR
    - Comparisons: ==, !=, <, <=, >, >=
    - Parentheses
    - Unary: -, not
    """
    if isinstance(node, ast.Constant):
        return node.value

    if isinstance(node, ast.Name):
        # Variable reference
        if node.id not in variables:
            raise ExpressionError(f"Unknown variable: {node.id}")
        return variables[node.id]

    if isinstance(node, ast.BoolOp):
        # AND or OR
        op_func = operator.and_ if isinstance(node.op, ast.And) else operator.or_
        result = _evaluate_ast_node(node.values[0], variables)
        for value_node in node.values[1:]:
            result = op_func(result, _evaluate_ast_node(value_node, variables))
        return result

    if isinstance(node, ast.BinOp):
        # Binary operation
        op_func = _BINARY_OPS.get(type(node.op))
        if op_func is None:
            raise ExpressionError(f"Unsupported binary operator")
        left = _evaluate_ast_node(node.left, variables)
        right = _evaluate_ast_node(node.right, variables)
        return op_func(left, right)

    if isinstance(node, ast.Compare):
        left = _evaluate_ast_node(node.left, variables)
        for op, comparator in zip(node.ops, node.comparators):
            right = _evaluate_ast_node(comparator, variables)
            comp_func = _COMPARISON_OPS.get(type(op))
            if comp_func is None:
                raise ExpressionError(f"Unsupported comparison operator")
            result = comp_func(left, right)
            left = result  # Chain comparisons
        return result

    if isinstance(node, ast.UnaryOp):
        op_func = _UNARY_OPS.get(type(node.op))
        if op_func is None:
            raise ExpressionError(f"Unsupported unary operator: {type(node.op)}")
        operand = _evaluate_ast_node(node.operand, variables)
        return op_func(operand)

    # Should not reach here after validation
    raise ExpressionError(f"Cannot evaluate node: {type(node).__name__}")


def evaluate_expression(
    expression: str,
    variables: Dict[str, Any],
    allow_negative: bool = True,
) -> Any:
    """Safely evaluate a boolean or numeric expression.

    This function uses Python's AST module to parse and evaluate expressions
    without using eval() or exec(). It validates the AST before evaluation.

    Supported constructs:
    - Variables (references to simulation variables)
    - Constants: bool, int, float
    - Arithmetic: +, -, *, /, %
    - Logical: AND, OR (short-circuit)
    - Comparisons: ==, !=, <, <=, >, >=
    - Parentheses for grouping
    - Unary: -, not

    Example expressions:
        temperature >= 30
        enabled and temperature >= threshold
        sensor_value > 100

    Raises:
        ExpressionSecurityError: If the expression contains unsafe operations
        ExpressionTypeError: If variable types are incompatible
        ExpressionError: If the expression cannot be evaluated
    """
    if not expression or not expression.strip():
        raise ExpressionError("Expression is empty")

    try:
        parsed = ast.parse(expression, mode="eval")
    except SyntaxError as e:
        raise ExpressionError(f"Invalid expression syntax: {e}") from e

    # Validate AST for security
    _validate_ast_node(parsed.body)

    # Evaluate
    try:
        result = _evaluate_ast_node(parsed.body, variables)
    except ZeroDivisionError:
        raise ExpressionError("Division by zero in expression")
    except Exception as e:
        raise ExpressionError(f"Evaluation error: {e}") from e

    return result


def expression_is_true(
    expression: str,
    variables: Dict[str, Any],
) -> bool:
    """Evaluate an expression and return a boolean result.

    Convenience function for guard conditions.
    """
    result = evaluate_expression(expression, variables)
    if isinstance(result, bool):
        return result
    if isinstance(result, (int, float)):
        return result != 0
    return bool(result)


# Type-specific expression validators
def validate_bool_expression(expression: str, variables: Dict[str, Any]) -> bool:
    """Validate and evaluate a boolean expression.

    Ensures the result is strictly boolean.
    """
    result = evaluate_expression(expression, variables)
    if isinstance(result, bool):
        return result
    raise ExpressionTypeError(
        f"Expression did not evaluate to bool, got {type(result).__name__}: {result}"
    )


def validate_numeric_expression(
    expression: str,
    variables: Dict[str, Any],
    allow_float: bool = True,
) -> Union[int, float]:
    """Validate and evaluate a numeric expression.

    Ensures the result is numeric.
    """
    result = evaluate_expression(expression, variables)
    if isinstance(result, (int, float)):
        return result
    raise ExpressionTypeError(
        f"Expression did not evaluate to numeric, got {type(result).__name__}: {result}"
    )


# Pre-compiled expression cache for performance
_expression_cache: Dict[str, ast.Expression] = {}


def compile_expression(expression: str) -> ast.Expression:
    """Compile an expression string into an AST, with caching.

    The AST is validated but not immediately evaluated.
    Returns the parsed AST body for later evaluation.
    """
    if expression in _expression_cache:
        return _expression_cache[expression]

    try:
        parsed = ast.parse(expression, mode="eval")
    except SyntaxError as e:
        raise ExpressionError(f"Invalid expression syntax: {e}") from e

    _validate_ast_node(parsed.body)
    _expression_cache[expression] = parsed.body
    return parsed.body


def evaluate_compiled(
    compiled: ast.Expression,
    variables: Dict[str, Any],
) -> Any:
    """Evaluate a previously compiled expression AST.

    This separates parsing from evaluation, allowing the AST to be
    validated once and evaluated multiple times with different variable values.
    """
    return _evaluate_ast_node(compiled, variables)