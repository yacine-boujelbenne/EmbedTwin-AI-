"""
Verification Framework - Assertion Engine

Evaluates assertions against simulation traces using independent oracles.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple, Union
from datetime import datetime, timezone
from pydantic import BaseModel

from embetwin.verification.scenario_models import (
    ExpectedAssertion,
    VerificationResult,
    TestResultStatus,
    FailureClassification,
    OracleType,
)
from embetwin.verification.oracle_base import (
    OracleBase,
    OracleResult,
    get_default_registry,
)


class ComparisonResult(BaseModel):
    """Result of comparing expected vs actual values."""

    assertion_id: str
    expected: Any
    actual: Any
    match: bool
    tolerance: Optional[float] = None
    difference: Optional[float] = None
    comparison_method: str = "exact"

    class Config:
        arbitrary_types_allowed = True


def compare_values(
    expected: Any,
    actual: Any,
    tolerance: Optional[float] = None,
) -> ComparisonResult:
    """Compare expected and actual values with optional tolerance."""
    match = False
    difference = None
    method = "exact"

    if expected is None and actual is None:
        match = True
        method = "exact"
    elif expected is None or actual is None:
        match = False
        method = "exact"
    elif isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        method = "numeric"
        if tolerance is not None:
            difference = abs(float(expected) - float(actual))
            match = difference <= tolerance
        else:
            match = expected == actual
            difference = abs(float(expected) - float(actual)) if expected != actual else 0.0
    elif isinstance(expected, bool) and isinstance(actual, bool):
        match = expected == actual
        method = "boolean"
    elif isinstance(expected, str) and isinstance(actual, str):
        match = expected == actual
        method = "string"
    else:
        match = expected == actual
        method = "exact"

    return ComparisonResult(
        assertion_id="",
        expected=expected,
        actual=actual,
        match=match,
        tolerance=tolerance,
        difference=difference,
        comparison_method=method,
    )


class AssertionEngine:
    """
    Evaluates assertions against simulation traces using independent oracles.

    The engine does NOT compute expected values itself - it delegates
    to independent oracles and compares their results against actual
    simulation output.
    """

    def __init__(self, oracle_registry=None):
        self._registry = oracle_registry or get_default_registry()
        self._evaluation_count = 0

    def evaluate_assertion(
        self,
        assertion: ExpectedAssertion,
        actual_value: Any,
        actual_state: Optional[str] = None,
        actual_event_time: Optional[float] = None,
        trace_entries: List[Dict[str, Any]] = None,
        context: Dict[str, Any] = None,
    ) -> VerificationResult:
        """
        Evaluate a single assertion against actual simulation output.

        Uses independent oracles to determine expected values, then
        compares against actual values from the simulation trace.

        Args:
            assertion: The assertion to evaluate
            actual_value: Actual value from simulation
            actual_state: Actual state from simulation
            actual_event_time: Actual event time from simulation
            trace_entries: Relevant trace entries
            context: Additional context for oracle evaluation

        Returns:
            VerificationResult with pass/fail/inconclusive status
        """
        self._evaluation_count += 1
        context = context or {}
        trace_entries = trace_entries or []

        # Get expected value from independent oracle
        oracle_result = self._registry.evaluate_assertion(assertion, context)

        if oracle_result is None:
            # No suitable oracle found - inconclusive
            return VerificationResult(
                assertion_id=assertion.assertion_id,
                scenario_id=context.get("scenario_id", ""),
                status=TestResultStatus.INCONCLUSIVE,
                expected_value=None,
                actual_value=actual_value,
                actual_state=actual_state,
                actual_event_time=actual_event_time,
                failure_classification=FailureClassification.INSUFFICIENT_EVIDENCE,
                probable_cause="No verification oracle available for this assertion type",
                recommended_action="Add appropriate oracle or mark as observational only",
                relevant_trace_entries=trace_entries,
                oracle_type=assertion.oracle_type,
                evidence_ids=assertion.evidence_ids,
                message="No oracle available - result inconclusive",
            )

        expected_value = oracle_result.expected_value
        oracle_type = oracle_result.oracle_type

        # Compare expected vs actual
        comparison = compare_values(
            expected_value,
            actual_value,
            tolerance=assertion.tolerance,
        )
        comparison.assertion_id = assertion.assertion_id

        # Determine pass/fail
        if comparison.match:
            status = TestResultStatus.PASS
            failure_classification = None
            probable_cause = None
            recommended_action = None
            message = f"Assertion passed: expected {expected_value}, actual {actual_value}"
        else:
            status = TestResultStatus.FAIL
            failure_classification = self._classify_failure(
                assertion, expected_value, actual_value,
                actual_state, actual_event_time, trace_entries
            )
            probable_cause = f"Expected {expected_value}, got {actual_value}"
            recommended_action = "Review model, simulator, or test oracle"
            message = f"Assertion failed: expected {expected_value}, actual {actual_value}"

        return VerificationResult(
            assertion_id=assertion.assertion_id,
            scenario_id=context.get("scenario_id", ""),
            status=status,
            expected_value=expected_value,
            actual_value=actual_value,
            expected_state=assertion.expected_condition if assertion.assertion_type.value == "state_equals" else None,
            actual_state=actual_state,
            expected_event_time=actual_event_time if assertion.assertion_type.value in ("event_at_time", "event_within_interval") else None,
            actual_event_time=actual_event_time,
            failure_classification=failure_classification,
            probable_cause=probable_cause,
            recommended_action=recommended_action,
            relevant_trace_entries=trace_entries,
            oracle_type=oracle_type,
            evidence_ids=assertion.evidence_ids,
            message=message,
        )

    def _classify_failure(
        self,
        assertion: ExpectedAssertion,
        expected: Any,
        actual: Any,
        actual_state: Optional[str],
        actual_event_time: Optional[float],
        trace_entries: List[Dict[str, Any]],
    ) -> Optional[FailureClassification]:
        """Classify the type of failure."""
        if assertion.oracle_type == OracleType.OBSERVATIONAL_ONLY:
            return FailureClassification.INVALID_TEST_ORACLE

        if assertion.assertion_type.value == "event_at_time" and actual_event_time is not None:
            if assertion.expected_value is not None:
                expected_time = float(assertion.expected_value)
                if abs(actual_event_time - expected_time) > 1.0:
                    return FailureClassification.TIMING_MISMATCH

        if assertion.assertion_type.value == "state_equals":
            if actual_state is not None and expected is not None:
                if str(actual_state) != str(expected):
                    return FailureClassification.MODEL_MISMATCH

        if assertion.assertion_type.value == "transition_occurred":
            return FailureClassification.MODEL_MISMATCH

        # Default classification
        return FailureClassification.MODEL_MISMATCH

    def get_stats(self) -> Dict[str, Any]:
        """Get assertion engine statistics."""
        return {
            "evaluation_count": self._evaluation_count,
            "registry_stats": self._registry.get_stats(),
        }


# ============================================================================
# Convenience Functions
# ============================================================================

def evaluate_assertion_simple(
    assertion: ExpectedAssertion,
    actual_value: Any,
    oracle_registry=None,
    context: Dict[str, Any] = None,
) -> VerificationResult:
    """Convenience function to evaluate a single assertion."""
    engine = AssertionEngine(oracle_registry)
    return engine.evaluate_assertion(assertion, actual_value, context=context or {})