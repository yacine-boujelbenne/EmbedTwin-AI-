"""
Verification Framework Package

Provides independent verification of simulation results against
approved behavioral models.

Modules:
- scenario_models: Typed models for scenarios, assertions, plans, results
- oracle_base: Independent verification oracle base classes
- oracle_registry: Oracle registry and reference runner
- planner: Verification plan generation
- assertion_engine: Assertion evaluation against independent oracles
- comparison: Trace and output comparison utilities
- coverage: Verification coverage metrics
- diagnostics: Failure diagnosis and bounded repair
- report_generator: Verification report generation
- regression: Regression testing
"""

from embetwin.verification.scenario_models import (
    ExpectedAssertion,
    TestScenario,
    VerificationRequirement,
    VerificationPlan,
    VerificationResult,
    ScenarioResult,
    VerificationReport,
    OracleType,
    TestResultStatus,
    FailureClassification,
    AssertionType,
    Criticality,
)
from embetwin.verification.oracle_base import (
    OracleBase,
    OracleResult,
    RequirementOracle,
    ReferenceModelOracle,
    ApprovedTraceOracle,
    PropertyOracle,
    MetamorphicOracle,
    OracleRegistry,
    get_default_registry,
)
from embetwin.verification.oracle_registry import (
    ReferenceRunner,
    create_oracle_registry,
    load_approved_traces,
)
from embetwin.verification.planner import VerificationPlanner, create_verification_plan
from embetwin.verification.assertion_engine import (
    AssertionEngine,
    ComparisonResult,
    compare_values,
    evaluate_assertion_simple,
)
from embetwin.verification.comparison import (
    compare_traces,
    compare_outputs,
    classify_failure_from_trace,
    is_simulator_defect,
)
from embetwin.verification.coverage import CoverageMetrics, calculate_coverage
from embetwin.verification.diagnostics import (
    DiagnosisReport,
    DiagnosisEngine,
    classification_from_result,
    BoundedRepairManager,
)
from embetwin.verification.report_generator import (
    VerificationReportGenerator,
    generate_verification_report,
)
from embetwin.verification.regression import RegressionTest, RegressionSuite, run_regression_check

__all__ = [
    # Scenario models
    "ExpectedAssertion",
    "TestScenario",
    "VerificationRequirement",
    "VerificationPlan",
    "VerificationResult",
    "ScenarioResult",
    "VerificationReport",
    "OracleType",
    "TestResultStatus",
    "FailureClassification",
    "AssertionType",
    "Criticality",
    # Oracle base
    "OracleBase",
    "OracleResult",
    "RequirementOracle",
    "ReferenceModelOracle",
    "ApprovedTraceOracle",
    "PropertyOracle",
    "MetamorphicOracle",
    "OracleRegistry",
    "get_default_registry",
    # Oracle registry
    "ReferenceRunner",
    "create_oracle_registry",
    "load_approved_traces",
    # Planner
    "VerificationPlanner",
    "create_verification_plan",
    # Assertion engine
    "AssertionEngine",
    "ComparisonResult",
    "compare_values",
    "evaluate_assertion_simple",
    # Comparison
    "compare_traces",
    "compare_outputs",
    "classify_failure_from_trace",
    "is_simulator_defect",
    # Coverage
    "CoverageMetrics",
    "calculate_coverage",
    # Diagnostics
    "DiagnosisReport",
    "DiagnosisEngine",
    "classification_from_result",
    "BoundedRepairManager",
    # Report generator
    "VerificationReportGenerator",
    "generate_verification_report",
    # Regression
    "RegressionTest",
    "RegressionSuite",
    "run_regression_check",
]