"""
Verification Framework - Comparison Logic

Comparison utilities for verification assertions.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple, Union

from embetwin.verification.scenario_models import (
    TestResultStatus,
    FailureClassification,
)
from embetwin.verification.assertion_engine import compare_values, ComparisonResult


def compare_traces(
    expected_trace: List[Dict[str, Any]],
    actual_trace: List[Dict[str, Any]],
    tolerance: float = 0.001,
) -> Dict[str, Any]:
    """
    Compare two simulation traces.

    Returns a comparison result with match status and differences.
    """
    differences: List[Dict[str, Any]] = []
    match = True

    if len(expected_trace) != len(actual_trace):
        match = False
        differences.append({
            "type": "trace_length_mismatch",
            "expected_length": len(expected_trace),
            "actual_length": len(actual_trace),
        })

    # Compare entry by entry
    min_len = min(len(expected_trace), len(actual_trace))
    for i in range(min_len):
        exp = expected_trace[i]
        act = actual_trace[i]

        # Compare time
        if abs(exp.get("time", 0) - act.get("time", 0)) > tolerance:
            match = False
            differences.append({
                "type": "time_mismatch",
                "entry_index": i,
                "expected_time": exp.get("time"),
                "actual_time": act.get("time"),
            })

        # Compare state
        if exp.get("state") != act.get("state"):
            match = False
            differences.append({
                "type": "state_mismatch",
                "entry_index": i,
                "expected_state": exp.get("state"),
                "actual_state": act.get("state"),
            })

        # Compare event
        if exp.get("event") != act.get("event"):
            match = False
            differences.append({
                "type": "event_mismatch",
                "entry_index": i,
                "expected_event": exp.get("event"),
                "actual_event": act.get("event"),
            })

    return {
        "match": match,
        "differences": differences,
        "difference_count": len(differences),
        "expected_length": len(expected_trace),
        "actual_length": len(actual_trace),
    }


def compare_outputs(
    expected_outputs: Dict[str, Any],
    actual_outputs: Dict[str, Any],
    tolerances: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """
    Compare output dictionaries.

    Returns match status and per-output differences.
    """
    tolerances = tolerances or {}
    differences: List[Dict[str, Any]] = []
    match = True

    all_keys = set(expected_outputs.keys()) | set(actual_outputs.keys())

    for key in all_keys:
        exp_val = expected_outputs.get(key)
        act_val = actual_outputs.get(key)

        if exp_val is None and act_val is None:
            continue
        if exp_val is None or act_val is None:
            match = False
            differences.append({
                "output": key,
                "expected": exp_val,
                "actual": act_val,
                "type": "missing_value",
            })
            continue

        comp = compare_values(exp_val, act_val, tolerance=tolerances.get(key))
        if not comp.match:
            match = False
            differences.append({
                "output": key,
                "expected": exp_val,
                "actual": act_val,
                "difference": comp.difference,
                "method": comp.comparison_method,
            })

    return {
        "match": match,
        "differences": differences,
        "difference_count": len(differences),
        "expected_keys": list(expected_outputs.keys()),
        "actual_keys": list(actual_outputs.keys()),
    }


def classify_failure_from_trace(
    trace_entries: List[Dict[str, Any]],
    expected_state: Optional[str] = None,
    expected_outputs: Optional[Dict[str, Any]] = None,
    expected_event_time: Optional[float] = None,
    actual_state: Optional[str] = None,
    actual_outputs: Optional[Dict[str, Any]] = None,
    actual_event_time: Optional[float] = None,
) -> Optional[FailureClassification]:
    """
    Classify a failure based on trace comparison.

    Returns the most likely failure classification.
    """
    # Check timing mismatch
    if expected_event_time is not None and actual_event_time is not None:
        if abs(expected_event_time - actual_event_time) > 1.0:
            return FailureClassification.TIMING_MISMATCH

    # Check state mismatch
    if expected_state is not None and actual_state is not None:
        if expected_state != actual_state:
            return FailureClassification.MODEL_MISMATCH

    # Check output mismatch
    if expected_outputs is not None and actual_outputs is not None:
        comp = compare_outputs(expected_outputs, actual_outputs)
        if not comp.match:
            # Check if it's an event ordering issue
            for diff in comp.differences:
                if diff.get("type") == "missing_value":
                    return FailureClassification.EVENT_ORDERING_MISMATCH
            return FailureClassification.MODEL_MISMATCH

    # Default
    return FailureClassification.MODEL_MISMATCH


def is_simulator_defect(
    failure_classification: FailureClassification,
    context: Dict[str, Any],
) -> bool:
    """
    Determine if a failure is likely a simulator defect.

    Certain classifications strongly indicate simulator defects:
    - NON_DETERMINISTIC_EXECUTION
    - EVENT_ORDERING_MISMATCH (when deterministic ordering is guaranteed)
    """
    simulator_defect_indicators = {
        FailureClassification.NON_DETERMINISTIC_EXECUTION,
        FailureClassification.EVENT_ORDERING_MISMATCH,
        FailureClassification.TIMING_MISMATCH,
    }
    return failure_classification in simulator_defect_indicators