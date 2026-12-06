"""
Verification Framework - Scenario Models

Typed models for test scenarios, expected assertions, and verification plans.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field, validator


class OracleType(str, Enum):
    """Classification of expected-result sources for assertions."""

    REQUIREMENT_ORACLE = "REQUIREMENT_ORACLE"
    REFERENCE_MODEL = "REFERENCE_MODEL"
    APPROVED_TRACE = "APPROVED_TRACE"
    PROPERTY_ORACLE = "PROPERTY_ORACLE"
    METAMORPHIC_ORACLE = "METAMORPHIC_ORACLE"
    OBSERVATIONAL_ONLY = "OBSERVATIONAL_ONLY"


class TestResultStatus(str, Enum):
    """Test result classification statuses."""

    PASS = "PASS"
    FAIL = "FAIL"
    INCONCLUSIVE = "INCONCLUSIVE"
    NOT_RUN = "NOT_RUN"
    BLOCKED = "BLOCKED"


class FailureClassification(str, Enum):
    """Failure classification types."""

    MODEL_MISMATCH = "MODEL_MISMATCH"
    SIMULATOR_DEFECT = "SIMULATOR_DEFECT"
    TIMING_MISMATCH = "TIMING_MISMATCH"
    EVENT_ORDERING_MISMATCH = "EVENT_ORDERING_MISMATCH"
    INVALID_TEST_ORACLE = "INVALID_TEST_ORACLE"
    UNSUPPORTED_BEHAVIOR = "UNSUPPORTED_BEHAVIOR"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    NON_DETERMINISTIC_EXECUTION = "NON_DETERMINISTIC_EXECUTION"


class AssertionType(str, Enum):
    """Types of verification assertions."""

    OUTPUT_EQUALS = "output_equals"
    OUTPUT_IN_RANGE = "output_in_range"
    STATE_EQUALS = "state_equals"
    TRANSITION_OCCURRED = "transition_occurred"
    TRANSITION_DID_NOT_OCCUR = "transition_did_not_occur"
    EVENT_AT_TIME = "event_at_time"
    EVENT_WITHIN_INTERVAL = "event_within_interval"
    INVARIANT_HOLDS = "invariant_holds"
    TEMPORAL_RELATIONSHIP = "temporal_relationship"


class Criticality(str, Enum):
    """Assertion criticality levels."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ExpectedAssertion(BaseModel):
    """A single verification assertion with expected-result source classification."""

    assertion_id: str
    assertion_type: AssertionType
    target: str  # signal name, state name, or event name
    expected_condition: str  # human-readable description
    expected_value: Optional[Any] = None
    tolerance: Optional[float] = None
    evidence_ids: List[str] = Field(default_factory=list)
    oracle_type: OracleType = OracleType.REQUIREMENT_ORACLE
    criticality: Criticality = Criticality.MEDIUM
    requirement_ids: List[str] = Field(default_factory=list)
    description: str = ""

    @validator("oracle_type")
    def validate_oracle_type(cls, v):
        if not isinstance(v, OracleType):
            return OracleType(v)
        return v


class TestScenario(BaseModel):
    """A test scenario for verification."""

    scenario_id: str
    name: str
    description: str
    model_id: str
    initial_inputs: Dict[str, Any] = Field(default_factory=dict)
    initial_variables: Dict[str, Any] = Field(default_factory=dict)
    input_events: List[Dict[str, Any]] = Field(default_factory=list)
    simulation_duration: Optional[float] = None
    expected_assertions: List[ExpectedAssertion] = Field(default_factory=list)
    evidence_ids: List[str] = Field(default_factory=list)
    oracle_type: OracleType = OracleType.REQUIREMENT_ORACLE
    priority: Criticality = Criticality.MEDIUM
    tags: List[str] = Field(default_factory=list)
    category: str = "nominal"  # nominal, boundary, state_machine, temporal, input_validation, error_recovery, long_sequence, property_based

    class Config:
        validate_assignment = True


class VerificationRequirement(BaseModel):
    """A single verification requirement with unique identifier and source references."""

    requirement_id: str
    description: str
    source_document: Optional[str] = None
    source_section: Optional[str] = None
    evidence_ids: List[str] = Field(default_factory=list)
    related_assertions: List[str] = Field(default_factory=list)
    status: TestResultStatus = TestResultStatus.NOT_RUN


class VerificationPlan(BaseModel):
    """A structured verification plan."""

    plan_id: str
    model_id: str
    model_version: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    requirements: List[VerificationRequirement] = Field(default_factory=list)
    scenarios: List[TestScenario] = Field(default_factory=list)
    total_scenarios: int = 0
    total_assertions: int = 0

    def add_requirement(self, requirement: VerificationRequirement) -> None:
        self.requirements.append(requirement)

    def add_scenario(self, scenario: TestScenario) -> None:
        self.scenarios.append(scenario)
        self.total_scenarios = len(self.scenarios)
        self.total_assertions = sum(len(s.expected_assertions) for s in self.scenarios)

    def get_scenario_by_id(self, scenario_id: str) -> Optional[TestScenario]:
        for s in self.scenarios:
            if s.scenario_id == scenario_id:
                return s
        return None

    def get_requirement_by_id(self, requirement_id: str) -> Optional[VerificationRequirement]:
        for r in self.requirements:
            if r.requirement_id == requirement_id:
                return r
        return None


class VerificationResult(BaseModel):
    """Result of verifying a single assertion."""

    assertion_id: str
    scenario_id: str
    status: TestResultStatus
    expected_value: Optional[Any] = None
    actual_value: Optional[Any] = None
    expected_state: Optional[str] = None
    actual_state: Optional[str] = None
    expected_event_time: Optional[float] = None
    actual_event_time: Optional[float] = None
    failure_classification: Optional[FailureClassification] = None
    probable_cause: Optional[str] = None
    recommended_action: Optional[str] = None
    relevant_trace_entries: List[Dict[str, Any]] = Field(default_factory=list)
    oracle_type: Optional[OracleType] = None
    evidence_ids: List[str] = Field(default_factory=list)
    message: str = ""

    class Config:
        validate_assignment = True


class ScenarioResult(BaseModel):
    """Result of executing a test scenario."""

    scenario_id: str
    scenario_name: str
    status: TestResultStatus = TestResultStatus.NOT_RUN
    assertions: List[VerificationResult] = Field(default_factory=list)
    passed_count: int = 0
    failed_count: int = 0
    inconclusive_count: int = 0
    execution_time_ms: float = 0.0
    trace_entries: List[Dict[str, Any]] = Field(default_factory=list)
    error_message: Optional[str] = None

    @property
    def assertion_count(self) -> int:
        return len(self.assertions)

    def add_result(self, result: VerificationResult) -> None:
        self.assertions.append(result)
        if result.status == TestResultStatus.PASS:
            self.passed_count += 1
        elif result.status == TestResultStatus.FAIL:
            self.failed_count += 1
        elif result.status == TestResultStatus.INCONCLUSIVE:
            self.inconclusive_count += 1

    def compute_status(self) -> TestResultStatus:
        """Compute overall scenario status from assertion results."""
        if not self.assertions:
            return TestResultStatus.NOT_RUN
        if all(r.status == TestResultStatus.PASS for r in self.assertions):
            return TestResultStatus.PASS
        if any(r.status == TestResultStatus.FAIL for r in self.assertions):
            return TestResultStatus.FAIL
        if any(r.status == TestResultStatus.INCONCLUSIVE for r in self.assertions):
            return TestResultStatus.INCONCLUSIVE
        return TestResultStatus.NOT_RUN


class VerificationReport(BaseModel):
    """Complete verification report."""

    report_id: str
    model_id: str
    model_version: str
    plan_id: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    scenario_results: List[ScenarioResult] = Field(default_factory=list)
    total_scenarios: int = 0
    passed_count: int = 0
    failed_count: int = 0
    inconclusive_count: int = 0
    not_run_count: int = 0
    blocked_count: int = 0
    coverage: Dict[str, Any] = Field(default_factory=dict)
    failures: List[Dict[str, Any]] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    report_hash: Optional[str] = None

    def add_scenario_result(self, result: ScenarioResult) -> None:
        self.scenario_results.append(result)
        self.total_scenarios = len(self.scenario_results)
        if result.status == TestResultStatus.PASS:
            self.passed_count += 1
        elif result.status == TestResultStatus.FAIL:
            self.failed_count += 1
        elif result.status == TestResultStatus.INCONCLUSIVE:
            self.inconclusive_count += 1
        elif result.status == TestResultStatus.NOT_RUN:
            self.not_run_count += 1
        elif result.status == TestResultStatus.BLOCKED:
            self.blocked_count += 1

    def compute_hash(self) -> str:
        """Compute SHA-256 hash of the report."""
        import hashlib
        import json
        serialized = json.dumps(self.model_dump(), sort_keys=True, default=str)
        self.report_hash = hashlib.sha256(serialized.encode()).hexdigest()
        return self.report_hash

    def get_summary(self) -> Dict[str, Any]:
        """Get a summary of verification results."""
        return {
            "total_scenarios": self.total_scenarios,
            "passed": self.passed_count,
            "failed": self.failed_count,
            "inconclusive": self.inconclusive_count,
            "not_run": self.not_run_count,
            "blocked": self.blocked_count,
            "pass_rate": (
                self.passed_count / self.total_scenarios * 100
                if self.total_scenarios > 0 else 0.0
            ),
            "report_hash": self.report_hash,
        }