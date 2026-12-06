"""
Verification Framework - Diagnostics

Failure diagnosis and bounded repair support.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
from pydantic import BaseModel, Field

from embetwin.verification.scenario_models import (
    VerificationResult,
    FailureClassification,
    TestResultStatus,
)
from embetwin.verification.comparison import (
    classify_failure_from_trace,
    is_simulator_defect,
)


class DiagnosisReport(BaseModel):
    """Diagnosis report for a verification failure."""

    diagnosis_id: str
    scenario_id: str
    requirement_id: Optional[str] = None
    failure_classification: FailureClassification
    expected_value: Any
    actual_value: Any
    expected_state: Optional[str]
    actual_state: Optional[str]
    expected_event_time: Optional[float]
    actual_event_time: Optional[float]
    relevant_trace_entries: List[Dict[str, Any]] = Field(default_factory=list)
    relevant_evidence: List[str] = Field(default_factory=list)
    probable_cause: str
    recommended_action: str
    is_simulator_defect: bool = False
    can_auto_repair: bool = False
    repair_suggestion: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    class Config:
        arbitrary_types_allowed = True


class DiagnosisEngine:
    """
    Diagnoses verification failures and supports bounded repair.

    When verification detects a failure:
    1. Collect the failing scenario
    2. Inspect the relevant trace
    3. Retrieve supporting evidence
    4. Classify the failure
    5. Identify the failure origin
    6. Produce a diagnosis report
    7. Recommend a correction
    8. Apply only permitted corrections
    9. Re-run affected tests
    10. Re-run regression tests

    Strict repair boundaries:
    - AI may propose/automatically apply limited corrections to non-semantic
      simulation configuration, invalid scenario formatting, incorrect test
      scheduling parameters, deterministic execution settings, artifact serialization
    - AI must NOT silently modify approved system behavior, state transitions,
      thresholds, timing requirements, input/output semantics, evidence, or
      expected verification results
    - Maximum 2 repair attempts for permitted issues
    - After 2 unsuccessful attempts: stop, preserve artifacts, report failure
    """

    MAX_REPAIR_ATTEMPTS = 2

    def __init__(self):
        self._diagnosis_registry: Dict[str, DiagnosisReport] = {}
        self._repair_attempts: Dict[str, int] = {}

    def diagnose_failure(
        self,
        verification_result: VerificationResult,
        scenario_context: Dict[str, Any],
        trace_entries: List[Dict[str, Any]] = None,
    ) -> DiagnosisReport:
        """
        Diagnose a single verification failure.

        Classifies the failure, identifies origin, and recommends action.
        """
        trace_entries = trace_entries or []
        diagnosis_id = f"diag_{verification_result.assertion_id}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"

        # Classify failure
        classification = classification_from_result(verification_result)

        # Determine if it's a simulator defect
        is_defect = is_simulator_defect(classification, scenario_context)

        # Determine if auto-repair is allowed
        can_repair = self._can_auto_repair(classification)

        # Generate probable cause and recommended action
        probable_cause = self._generate_probable_cause(
            classification, verification_result, scenario_context
        )
        recommended_action = self._generate_recommended_action(
            classification, verification_result, can_repair
        )

        # Repair suggestion
        repair_suggestion = None
        if can_repair:
            repair_suggestion = self._generate_repair_suggestion(
                classification, verification_result, scenario_context
            )

        report = DiagnosisReport(
            diagnosis_id=diagnosis_id,
            scenario_id=verification_result.scenario_id,
            failure_classification=classification,
            expected_value=verification_result.expected_value,
            actual_value=verification_result.actual_value,
            expected_state=verification_result.expected_state,
            actual_state=verification_result.actual_state,
            expected_event_time=verification_result.expected_event_time,
            actual_event_time=verification_result.actual_event_time,
            relevant_trace_entries=trace_entries,
            relevant_evidence=verification_result.evidence_ids,
            probable_cause=probable_cause,
            recommended_action=recommended_action,
            is_simulator_defect=is_defect,
            can_auto_repair=can_repair,
            repair_suggestion=repair_suggestion,
        )

        # Register diagnosis
        self._diagnosis_registry[diagnosis_id] = report
        self._repair_attempts[diagnosis_id] = 0

        return report

    def can_attempt_repair(self, diagnosis_id: str) -> bool:
        """Check if repair attempts remain for this diagnosis."""
        attempts = self._repair_attempts.get(diagnosis_id, 0)
        return attempts < self.MAX_REPAIR_ATTEMPTS

    def record_repair_attempt(self, diagnosis_id: str, success: bool) -> bool:
        """
        Record a repair attempt.

        Returns True if the repair was successful, False otherwise.
        After MAX_REPAIR_ATTEMPTS unsuccessful attempts, no more repairs allowed.
        """
        if diagnosis_id not in self._repair_attempts:
            self._repair_attempts[diagnosis_id] = 0

        self._repair_attempts[diagnosis_id] += 1

        if success:
            return True

        # Check if we've exhausted repair attempts
        if self._repair_attempts[diagnosis_id] >= self.MAX_REPAIR_ATTEMPTS:
            return False  # No more repairs allowed

        return True  # Can try again

    def get_diagnosis(self, diagnosis_id: str) -> Optional[DiagnosisReport]:
        """Get a diagnosis report by ID."""
        return self._diagnosis_registry.get(diagnosis_id)

    def get_all_diagnoses(self) -> List[DiagnosisReport]:
        """Get all diagnosis reports."""
        return list(self._diagnosis_registry.values())

    # ------------------------------------------------------------------
    # Private Methods
    # ------------------------------------------------------------------

    def _can_auto_repair(self, classification: FailureClassification) -> bool:
        """Determine if auto-repair is allowed for this failure classification."""
        # Repairable: non-semantic configuration issues
        repairable = {
            FailureClassification.INVALID_TEST_ORACLE,
            FailureClassification.INSUFFICIENT_EVIDENCE,
        }
        # Not repairable: semantic issues, simulator defects, model mismatches
        non_repairable = {
            FailureClassification.MODEL_MISMATCH,
            FailureClassification.SIMULATOR_DEFECT,
            FailureClassification.TIMING_MISMATCH,
            FailureClassification.EVENT_ORDERING_MISMATCH,
            FailureClassification.UNSUPPORTED_BEHAVIOR,
            FailureClassification.NON_DETERMINISTIC_EXECUTION,
        }
        return classification in repairable

    def _generate_probable_cause(
        self,
        classification: FailureClassification,
        result: VerificationResult,
        context: Dict[str, Any],
    ) -> str:
        """Generate probable cause for a failure."""
        cause_map = {
            FailureClassification.MODEL_MISMATCH: (
                f"Simulation output ({result.actual_value}) does not match "
                f"expected value ({result.expected_value}) from model behavior"
            ),
            FailureClassification.SIMULATOR_DEFECT: (
                "Simulation engine produced incorrect output - possible defect in "
                "transition logic or event scheduling"
            ),
            FailureClassification.TIMING_MISMATCH: (
                f"Event occurred at {result.actual_event_time} instead of "
                f"expected {result.expected_event_time}"
            ),
            FailureClassification.EVENT_ORDERING_MISMATCH: (
                "Events occurred in unexpected order - possible scheduler defect"
            ),
            FailureClassification.INVALID_TEST_ORACLE: (
                "Test oracle is invalid or misconfigured - expected result source unreliable"
            ),
            FailureClassification.UNSUPPORTED_BEHAVIOR: (
                "Model contains behavior not supported by simulation engine"
            ),
            FailureClassification.INSUFFICIENT_EVIDENCE: (
                "Insufficient evidence to determine expected behavior"
            ),
            FailureClassification.NON_DETERMINISTIC_EXECUTION: (
                "Simulation produced different results on repeated execution"
            ),
        }
        return cause_map.get(classification, "Unknown failure cause")

    def _generate_recommended_action(
        self,
        classification: FailureClassification,
        result: VerificationResult,
        can_repair: bool,
    ) -> str:
        """Generate recommended action for a failure."""
        if can_repair:
            return (
                f"Review and correct test configuration for assertion "
                f"{result.assertion_id}. May auto-repair non-semantic issues."
            )
        else:
            return (
                f"Manual review required for assertion {result.assertion_id}. "
                f"Failure classification: {classification.value}. "
                "Semantic model changes require G1 reapproval."
            )

    def _generate_repair_suggestion(
        self,
        classification: FailureClassification,
        result: VerificationResult,
        context: Dict[str, Any],
    ) -> Optional[str]:
        """Generate a specific repair suggestion for permitted repairs."""
        if classification == FailureClassification.INVALID_TEST_ORACLE:
            return (
                f"Replace invalid oracle for assertion {result.assertion_id} "
                "with REQUIREMENT_ORACLE or REFERENCE_MODEL"
            )
        if classification == FailureClassification.INSUFFICIENT_EVIDENCE:
            return (
                f"Add evidence manifest entries for assertion "
                f"{result.assertion_id} or mark as OBSERVATIONAL_ONLY"
            )
        return None


def classification_from_result(result: VerificationResult) -> FailureClassification:
    """Extract failure classification from a verification result."""
    if result.failure_classification:
        return result.failure_classification

    # Default based on status
    if result.status == TestResultStatus.FAIL:
        return FailureClassification.MODEL_MISMATCH
    return FailureClassification.INSUFFICIENT_EVIDENCE


# ============================================================================
# Bounded Repair Manager
# ============================================================================

class BoundedRepairManager:
    """
    Manages bounded repair attempts with strict limits.

    Maximum 2 repair attempts for permitted configuration or scenario issues.
    After 2 unsuccessful attempts: stop, preserve artifacts, report failure.
    """

    def __init__(self, diagnosis_engine: DiagnosisEngine):
        self._diagnosis_engine = diagnosis_engine
        self._repair_history: List[Dict[str, Any]] = []

    def attempt_repair(
        self,
        diagnosis_id: str,
        repair_action: str,
        repair_result: bool,
    ) -> Dict[str, Any]:
        """
        Record a repair attempt and determine if more repairs are allowed.

        Returns a dict with:
        - success: whether the repair succeeded
        - can_retry: whether more repair attempts are allowed
        - attempts_used: number of attempts used
        - max_attempts: maximum allowed attempts
        """
        success = self._diagnosis_engine.record_repair_attempt(diagnosis_id, repair_result)
        attempts_used = self._diagnosis_engine._repair_attempts.get(diagnosis_id, 0)
        can_retry = success or self._diagnosis_engine.can_attempt_repair(diagnosis_id)

        record = {
            "diagnosis_id": diagnosis_id,
            "repair_action": repair_action,
            "success": repair_result,
            "attempts_used": attempts_used,
            "max_attempts": self._diagnosis_engine.MAX_REPAIR_ATTEMPTS,
            "can_retry": can_retry,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self._repair_history.append(record)

        return record

    def is_repair_exhausted(self, diagnosis_id: str) -> bool:
        """Check if repair attempts are exhausted for this diagnosis."""
        return not self._diagnosis_engine.can_attempt_repair(diagnosis_id)

    def get_repair_history(self) -> List[Dict[str, Any]]:
        """Get all repair history records."""
        return list(self._repair_history)