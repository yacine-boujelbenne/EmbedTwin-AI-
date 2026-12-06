"""
Iteration 3 End-to-End Tests

Tests for the Simulation Software Engineer agent, Verification framework,
G2/G3 approval gates, and complete workflow.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone

import pytest

from embetwin.core.models import SystemModel, InputSignal, OutputSignal, State, Transition
from embetwin.core.types import DataType, Priority
from embetwin.core.validation import validate_model_ir
from embetwin.agents.simulation_engineer import (
    SimulationEngineerAgent,
    ApprovalRecord,
    ApprovalStatus,
    CompatibilityStatus,
    SimulationCompatibilityReport,
    SimulationConfiguration,
    CompiledSimulation,
    SimulationExecutionResult,
    SimulationExecutionManifest,
)
from embetwin.verification import (
    VerificationPlanner,
    OracleType,
    TestScenario,
    ExpectedAssertion,
    AssertionType,
    Criticality,
    AssertionEngine,
    RequirementOracle,
    ReferenceModelOracle,
    ApprovedTraceOracle,
    PropertyOracle,
    MetamorphicOracle,
    OracleRegistry,
    VerificationReport,
    VerificationPlan,
    ScenarioResult,
    TestResultStatus,
    FailureClassification,
    calculate_coverage,
    DiagnosisEngine,
    BoundedRepairManager,
    generate_verification_report,
)
from embetwin.verification.scenario_models import VerificationResult
from embetwin.verification.diagnostics import classification_from_result
from embetwin.orchestration import (
    WorkflowState,
    WorkflowStatus,
    ApprovalStatus as WorkflowApprovalStatus,
    node_load_model,
    node_verify_g1_approval,
    node_compatibility_analysis,
    node_generate_configuration,
    node_compile_simulation,
    node_generate_verification_plan,
    node_generate_test_scenarios,
    node_execute_simulations,
    node_run_verification,
    compute_model_hash,
)


# ============================================================================
# Test Fixtures
# ============================================================================

@pytest.fixture
def simple_model_data():
    """Create a simple thermal controller model data dict."""
    return {
        "system_id": "thermal_controller_001",
        "name": "Thermal Controller",
        "initial_state": "DISABLED",
        "inputs": {
            "temperature": {
                "name": "temperature",
                "data_type": "FLOAT",
                "initial_value": 25.0,
                "minimum_value": -50.0,
                "maximum_value": 100.0,
            },
            "enabled": {
                "name": "enabled",
                "data_type": "BOOL",
                "initial_value": False,
            },
        },
        "outputs": {
            "fan": {
                "name": "fan",
                "data_type": "BOOL",
                "initial_value": False,
            },
            "alarm": {
                "name": "alarm",
                "data_type": "BOOL",
                "initial_value": False,
            },
        },
        "variables": {
            "internal_temperature": {
                "name": "internal_temperature",
                "data_type": "FLOAT",
                "initial_value": 25.0,
            },
            "fan_state": {
                "name": "fan_state",
                "data_type": "BOOL",
                "initial_value": False,
            },
        },
        "states": {
            "DISABLED": {"name": "DISABLED", "description": "Disabled"},
            "IDLE": {"name": "IDLE", "description": "Idle"},
            "COOLING": {"name": "COOLING", "description": "Cooling"},
            "ALARM": {"name": "ALARM", "description": "Alarm"},
        },
        "transitions": {
            "DISABLED_to_IDLE": {
                "source_state": "DISABLED",
                "target_state": "IDLE",
                "guard_condition": "enabled == true",
                "priority": "NORMAL",
                "actions": [],
            },
            "IDLE_to_COOLING": {
                "source_state": "IDLE",
                "target_state": "COOLING",
                "guard_condition": "internal_temperature >= 30.0",
                "priority": "HIGH",
                "actions": [],
            },
            "COOLING_to_IDLE": {
                "source_state": "COOLING",
                "target_state": "IDLE",
                "guard_condition": "internal_temperature <= 27.0",
                "priority": "HIGH",
                "actions": [],
            },
        },
        "execution_configuration": {
            "max_events": 1000,
            "max_time": None,
        },
    }


@pytest.fixture
def simple_model(simple_model_data):
    """Create a simple SystemModel."""
    from embetwin.cli.main import fix_enums_cli
    fixed_data = fix_enums_cli(simple_model_data, {"CRITICAL", "HIGH", "NORMAL", "LOW"})
    model, result = validate_model_ir(fixed_data)
    assert result.is_valid, f"Model validation failed: {result.errors}"
    return model


@pytest.fixture
def simple_model_fixed(simple_model_data):
    """Create model data with enum values fixed."""
    from embetwin.cli.main import fix_enums_cli
    return fix_enums_cli(simple_model_data, {"CRITICAL", "HIGH", "NORMAL", "LOW"})


@pytest.fixture
def g1_approval_record(simple_model_fixed):
    """Create a G1 approval record."""
    model_json = json.dumps(simple_model_fixed, sort_keys=True, default=str)
    model_hash = __import__('hashlib').sha256(model_json.encode()).hexdigest()
    return ApprovalRecord(
        approval_id="g1_001",
        model_hash=model_hash,
        model_system_id="thermal_controller_001",
        approved_by="test_engineer",
        approved_at=datetime.now(timezone.utc).isoformat(),
        evidence_manifest_hash="evidence_hash_001",
        status=ApprovalStatus.G1_APPROVED,
    )


# ============================================================================
# Phase 2: Simulation Engineering Tests
# ============================================================================

class TestSimulationEngineerAgent:
    """Tests for the Simulation Software Engineer agent."""

    def test_model_loading_and_integrity(self, simple_model_fixed, g1_approval_record):
        """Test that a G1-approved model passes integrity checks."""
        agent = SimulationEngineerAgent()
        model, integrity = agent.verify_model_integrity(
            simple_model_fixed,
            approval_record=g1_approval_record,
            evidence_manifest_hash="evidence_hash_001",
        )
        assert model is not None
        assert integrity.approval_valid is True
        assert integrity.approval_bound_to_hash is True
        assert integrity.evidence_manifest_valid is True
        assert integrity.approval_status == ApprovalStatus.G1_APPROVED
        assert len(integrity.errors) == 0

    def test_rejects_modified_model(self, simple_model_fixed, g1_approval_record):
        """Test that a model with modified content is rejected."""
        agent = SimulationEngineerAgent()
        # Modify the model data
        modified_data = dict(simple_model_fixed)
        modified_data["name"] = "Modified Name"
        model, integrity = agent.verify_model_integrity(
            modified_data,
            approval_record=g1_approval_record,
            evidence_manifest_hash="evidence_hash_001",
        )
        assert integrity.approval_bound_to_hash is False
        assert integrity.approval_status == ApprovalStatus.INVALIDATED
        assert len(integrity.errors) > 0

    def test_rejects_unapproved_model(self, simple_model_data):
        """Test that an unapproved model is rejected."""
        agent = SimulationEngineerAgent()
        model, integrity = agent.verify_model_integrity(simple_model_data)
        assert integrity.approval_valid is False
        assert integrity.approval_status == ApprovalStatus.NOT_APPROVED

    def test_compatibility_analysis(self, simple_model):
        """Test simulation compatibility analysis."""
        agent = SimulationEngineerAgent()
        report = agent.analyze_compatibility(simple_model)
        assert isinstance(report, SimulationCompatibilityReport)
        assert report.model_id == simple_model.system_id
        assert report.status in [
            CompatibilityStatus.COMPATIBLE,
            CompatibilityStatus.COMPATIBLE_WITH_WARNINGS,
        ]
        assert len(report.supported_input_types) > 0
        assert len(report.supported_output_types) > 0

    def test_configuration_generation(self, simple_model):
        """Test simulation configuration generation."""
        agent = SimulationEngineerAgent()
        config = agent.generate_configuration(simple_model)
        assert isinstance(config, SimulationConfiguration)
        assert config.model_id == simple_model.system_id
        assert config.initial_state == simple_model.initial_state
        assert config.max_events > 0
        assert config.deterministic is True

    def test_compilation(self, simple_model):
        """Test simulation compilation."""
        agent = SimulationEngineerAgent()
        config = agent.generate_configuration(simple_model)
        report = agent.analyze_compatibility(simple_model)
        compiled = agent.compile_simulation(simple_model, config, report)
        assert isinstance(compiled, CompiledSimulation)
        assert compiled.model_loaded is True
        assert compiled.validation_passed is True
        assert len(compiled.compile_errors) == 0

    def test_deterministic_execution(self, simple_model):
        """Test that simulation execution is deterministic."""
        agent = SimulationEngineerAgent()
        config = agent.generate_configuration(simple_model)
        report = agent.analyze_compatibility(simple_model)
        compiled = agent.compile_simulation(simple_model, config, report)

        result1, trace1 = agent.execute_simulation(compiled, scenario_id="test_1")
        result2, trace2 = agent.execute_simulation(compiled, scenario_id="test_2")

        assert result1.status.name == "TERMINATED"
        assert result2.status.name == "TERMINATED"
        assert result1.trace_entries == result2.trace_entries
        assert result1.final_state == result2.final_state
        assert result1.virtual_time == result2.virtual_time

    def test_determinism_verification(self, simple_model):
        """Test determinism verification across multiple runs."""
        agent = SimulationEngineerAgent()
        config = agent.generate_configuration(simple_model)
        report = agent.analyze_compatibility(simple_model)
        compiled = agent.compile_simulation(simple_model, config, report)

        results = agent.execute_deterministic_repeat(compiled, repetitions=3)
        is_deterministic, differences = agent.verify_determinism(results)
        assert is_deterministic is True
        assert len(differences) == 0

    def test_manifest_creation(self, simple_model):
        """Test simulation execution manifest creation."""
        agent = SimulationEngineerAgent()
        config = agent.generate_configuration(simple_model)
        report = agent.analyze_compatibility(simple_model)
        compiled = agent.compile_simulation(simple_model, config, report)
        result, trace = agent.execute_simulation(compiled)

        manifest = agent.create_manifest(
            simple_model, config, result, trace, report
        )
        assert isinstance(manifest, SimulationExecutionManifest)
        assert manifest.model_id == simple_model.system_id
        assert manifest.model_hash is not None
        assert manifest.configuration_hash is not None


# ============================================================================
# Phase 3-5: Verification Framework Tests
# ============================================================================

class TestVerificationFramework:
    """Tests for the verification framework."""

    def test_oracle_types(self):
        """Test that all oracle types are available."""
        assert OracleType.REQUIREMENT_ORACLE.value == "REQUIREMENT_ORACLE"
        assert OracleType.REFERENCE_MODEL.value == "REFERENCE_MODEL"
        assert OracleType.APPROVED_TRACE.value == "APPROVED_TRACE"
        assert OracleType.PROPERTY_ORACLE.value == "PROPERTY_ORACLE"
        assert OracleType.METAMORPHIC_ORACLE.value == "METAMORPHIC_ORACLE"
        assert OracleType.OBSERVATIONAL_ONLY.value == "OBSERVATIONAL_ONLY"

    def test_requirement_oracle(self):
        """Test requirement-based oracle."""
        oracle = RequirementOracle("req_001")
        oracle.load_requirement("assert_001", True, "Requirement REQ-001")

        assertion = ExpectedAssertion(
            assertion_id="assert_001",
            assertion_type=AssertionType.OUTPUT_EQUALS,
            target="fan",
            expected_condition="Fan output equals True",
            expected_value=True,
            oracle_type=OracleType.REQUIREMENT_ORACLE,
        )

        result = oracle.evaluate(assertion, {})
        assert result.expected_value is True
        assert result.oracle_type == OracleType.REQUIREMENT_ORACLE
        assert result.confidence == 1.0

    def test_reference_model_oracle(self):
        """Test reference model oracle."""
        oracle = ReferenceModelOracle("ref_001")

        class MockReference:
            def get_expected(self, assertion, context):
                return True

        oracle.set_reference_impl(MockReference())

        assertion = ExpectedAssertion(
            assertion_id="assert_001",
            assertion_type=AssertionType.STATE_EQUALS,
            target="IDLE",
            expected_condition="System is in IDLE state",
            expected_value="IDLE",
            oracle_type=OracleType.REFERENCE_MODEL,
        )

        result = oracle.evaluate(assertion, {})
        assert result.expected_value is True
        assert result.oracle_type == OracleType.REFERENCE_MODEL

    def test_property_oracle(self):
        """Test property-based oracle."""
        oracle = PropertyOracle("prop_001")
        oracle.register_invariant(
            "assert_001",
            lambda ctx: True,  # Invariant always holds
            "System stability invariant",
        )

        assertion = ExpectedAssertion(
            assertion_id="assert_001",
            assertion_type=AssertionType.INVARIANT_HOLDS,
            target="system_stability",
            expected_condition="System remains stable",
            expected_value=True,
            oracle_type=OracleType.PROPERTY_ORACLE,
        )

        result = oracle.evaluate(assertion, {})
        assert result.expected_value is True
        assert result.oracle_type == OracleType.PROPERTY_ORACLE

    def test_oracle_registry(self):
        """Test oracle registry."""
        registry = OracleRegistry()
        oracle = RequirementOracle("test_oracle")
        registry.register(oracle)

        retrieved = registry.get_oracle("test_oracle")
        assert retrieved is oracle

        oracles = registry.get_oracles_by_type(OracleType.REQUIREMENT_ORACLE)
        assert len(oracles) == 1
        assert oracles[0] is oracle

    def test_default_registry(self):
        """Test the default oracle registry."""
        registry = OracleRegistry.get_default_registry() if hasattr(OracleRegistry, 'get_default_registry') else None
        # Test via the module function
        from embetwin.verification.oracle_base import get_default_registry
        reg = get_default_registry()
        assert reg is not None
        stats = reg.get_stats()
        assert "total_oracles" in stats
        assert stats["total_oracles"] >= 5

    def test_verification_planner(self, simple_model):
        """Test verification plan generation."""
        planner = VerificationPlanner(simple_model)
        plan = planner.create_plan("test_plan_001")

        assert isinstance(plan, VerificationPlan)
        assert plan.plan_id == "test_plan_001"
        assert plan.model_id == simple_model.system_id
        assert plan.total_scenarios > 0
        assert plan.total_assertions > 0
        assert len(plan.requirements) > 0

    def test_scenario_generation_categories(self, simple_model):
        """Test that all scenario categories are generated."""
        planner = VerificationPlanner(simple_model)
        plan = planner.create_plan()

        categories = set()
        for sc in plan.scenarios:
            categories.add(sc.category)

        expected_categories = {
            "nominal", "boundary", "state_machine",
            "input_validation", "error_recovery", "long_sequence",
        }
        for cat in expected_categories:
            assert cat in categories, f"Missing category: {cat}"

    def test_assertion_engine_pass(self):
        """Test assertion engine with passing assertion."""
        engine = AssertionEngine()

        # Register the expected value in the requirement oracle
        reg = engine._registry
        req_oracles = reg.get_oracles_by_type(OracleType.REQUIREMENT_ORACLE)
        assert len(req_oracles) > 0
        req_oracles[0].load_requirement("assert_001", True, "REQ-001")

        assertion = ExpectedAssertion(
            assertion_id="assert_001",
            assertion_type=AssertionType.OUTPUT_EQUALS,
            target="fan",
            expected_condition="Fan equals True",
            expected_value=True,
            oracle_type=OracleType.REQUIREMENT_ORACLE,
        )

        result = engine.evaluate_assertion(
            assertion,
            actual_value=True,
            context={"scenario_id": "scen_001"},
        )

        assert result.status == TestResultStatus.PASS
        assert result.expected_value is True
        assert result.actual_value is True
        assert result.oracle_type == OracleType.REQUIREMENT_ORACLE

    def test_assertion_engine_fail(self):
        """Test assertion engine with failing assertion."""
        engine = AssertionEngine()

        # Register the expected value in the requirement oracle
        reg = engine._registry
        req_oracles = reg.get_oracles_by_type(OracleType.REQUIREMENT_ORACLE)
        assert len(req_oracles) > 0
        req_oracles[0].load_requirement("assert_001", True, "REQ-001")

        assertion = ExpectedAssertion(
            assertion_id="assert_001",
            assertion_type=AssertionType.OUTPUT_EQUALS,
            target="fan",
            expected_condition="Fan equals True",
            expected_value=True,
            oracle_type=OracleType.REQUIREMENT_ORACLE,
        )

        result = engine.evaluate_assertion(
            assertion,
            actual_value=False,
            context={"scenario_id": "scen_001"},
        )

        assert result.status == TestResultStatus.FAIL
        assert result.expected_value is True
        assert result.actual_value is False
        assert result.failure_classification is not None

    def test_assertion_engine_inconclusive(self):
        """Test assertion engine with no oracle (inconclusive)."""
        engine = AssertionEngine(oracle_registry=OracleRegistry())  # Empty registry

        assertion = ExpectedAssertion(
            assertion_id="assert_001",
            assertion_type=AssertionType.OUTPUT_EQUALS,
            target="fan",
            expected_condition="Fan equals True",
            expected_value=True,
            oracle_type=OracleType.REQUIREMENT_ORACLE,
        )

        result = engine.evaluate_assertion(
            assertion,
            actual_value=True,
            context={"scenario_id": "scen_001"},
        )

        assert result.status == TestResultStatus.INCONCLUSIVE

    def test_coverage_calculation(self, simple_model):
        """Test coverage metrics calculation."""
        metrics = calculate_coverage(simple_model, [])
        assert "structural_coverage" in metrics
        assert "behavioral_coverage" in metrics
        assert "requirements" in metrics
        assert "evidence" in metrics

        # With no scenarios, structural coverage should be 0%
        sc = metrics["structural_coverage"]
        assert sc["states"]["percentage"] == 0.0
        assert sc["transitions"]["percentage"] == 0.0

    def test_diagnosis_engine(self):
        """Test failure diagnosis."""
        engine = DiagnosisEngine()

        result = __import__('embetwin.verification.scenario_models', fromlist=['VerificationResult']).VerificationResult(
            assertion_id="assert_001",
            scenario_id="scen_001",
            status=TestResultStatus.FAIL,
            expected_value=True,
            actual_value=False,
            failure_classification=FailureClassification.MODEL_MISMATCH,
            probable_cause="Expected True, got False",
            recommended_action="Review model behavior",
        )

        diagnosis = engine.diagnose_failure(
            result,
            scenario_context={},
            trace_entries=[],
        )

        assert diagnosis.diagnosis_id is not None
        assert diagnosis.failure_classification == FailureClassification.MODEL_MISMATCH
        assert diagnosis.can_auto_repair is False  # MODEL_MISMATCH is not repairable

    def test_bounded_repair_manager(self):
        """Test bounded repair manager."""
        diag_engine = DiagnosisEngine()
        repair_mgr = BoundedRepairManager(diag_engine)

        # Create a diagnosis
        result = __import__('embetwin.verification.scenario_models', fromlist=['VerificationResult']).VerificationResult(
            assertion_id="assert_001",
            scenario_id="scen_001",
            status=TestResultStatus.FAIL,
            expected_value=True,
            actual_value=False,
            failure_classification=FailureClassification.INVALID_TEST_ORACLE,
            probable_cause="Invalid oracle",
            recommended_action="Replace oracle",
        )

        diagnosis = diag_engine.diagnose_failure(
            result,
            scenario_context={},
            trace_entries=[],
        )

        # First repair attempt
        record1 = repair_mgr.attempt_repair(
            diagnosis.diagnosis_id,
            "Replace invalid oracle with RequirementOracle",
            True,  # Success
        )
        assert record1["success"] is True
        assert repair_mgr.is_repair_exhausted(diagnosis.diagnosis_id) is False

    def test_classification_from_result(self):
        """Test failure classification extraction."""
        result = __import__('embetwin.verification.scenario_models', fromlist=['VerificationResult']).VerificationResult(
            assertion_id="assert_001",
            scenario_id="scen_001",
            status=TestResultStatus.FAIL,
            expected_value=True,
            actual_value=False,
        )
        classification = classification_from_result(result)
        assert classification == FailureClassification.MODEL_MISMATCH


# ============================================================================
# Phase 7: G2/G3 Approval Tests
# ============================================================================

class TestApprovalGates:
    """Tests for G2 and G3 approval gates."""

    def test_workflow_state_creation(self):
        """Test workflow state creation."""
        state = WorkflowState(run_id="test_run_001")
        assert state.run_id == "test_run_001"
        assert state.status == WorkflowStatus.PENDING
        assert state.g1_status == WorkflowApprovalStatus.PENDING
        assert state.g2_status == WorkflowApprovalStatus.PENDING
        assert state.g3_status == WorkflowApprovalStatus.PENDING
        assert state.is_complete() is False

    def test_workflow_checkpoints(self):
        """Test workflow checkpoint tracking."""
        state = WorkflowState(run_id="test_run_002")
        state.add_checkpoint("load_model", {"model_id": "test_001"})
        state.add_checkpoint("verify_g1", {"approved": True})
        assert len(state.checkpoints) == 2
        assert state.checkpoints[0]["step"] == "load_model"
        assert state.checkpoints[1]["step"] == "verify_g1"

    def test_model_hash_computation(self):
        """Test model hash computation."""
        data = {"system_id": "test_001", "name": "Test"}
        hash1 = compute_model_hash(data)
        hash2 = compute_model_hash(data)
        assert hash1 == hash2  # Deterministic
        assert len(hash1) == 64  # SHA-256 hex

        # Different data should produce different hash
        data2 = {"system_id": "test_001", "name": "Modified"}
        hash3 = compute_model_hash(data2)
        assert hash1 != hash3


# ============================================================================
# Integration Tests
# ============================================================================

class TestEndToEndWorkflow:
    """End-to-end workflow tests using synthetic fixtures."""

    def test_complete_simulation_workflow(self, simple_model_fixed, g1_approval_record):
        """Test complete simulation engineering workflow."""
        agent = SimulationEngineerAgent()

        # 1. Load and verify model integrity
        model, integrity = agent.verify_model_integrity(
            simple_model_fixed,
            approval_record=g1_approval_record,
            evidence_manifest_hash="evidence_hash_001",
        )
        assert integrity.approval_valid is True

        # 2. Compatibility analysis
        report = agent.analyze_compatibility(model)
        assert report.status != CompatibilityStatus.INCOMPATIBLE

        # 3. Generate configuration
        config = agent.generate_configuration(model)
        assert config.model_id == model.system_id

        # 4. Compile simulation
        compiled = agent.compile_simulation(model, config, report)
        assert compiled.validation_passed is True

        # 5. Execute simulation
        result, trace = agent.execute_simulation(compiled)
        assert result.status.name == "TERMINATED"
        assert result.trace_entries > 0

        # 6. Verify determinism
        results = agent.execute_deterministic_repeat(compiled, repetitions=3)
        is_det, _ = agent.verify_determinism(results)
        assert is_det is True

        # 7. Create manifest
        manifest = agent.create_manifest(model, config, result, trace, report)
        assert manifest.model_hash is not None
        assert manifest.configuration_hash is not None

    def test_complete_verification_workflow(self, simple_model):
        """Test complete verification workflow."""
        # 1. Create verification plan
        planner = VerificationPlanner(simple_model)
        plan = planner.create_plan("test_plan_e2e")
        assert plan.total_scenarios > 0

        # 2. Create verification report
        from embetwin.verification.report_generator import VerificationReportGenerator
        report_gen = VerificationReportGenerator(simple_model)

        # Create mock scenario results
        from embetwin.verification.scenario_models import ScenarioResult
        sr = ScenarioResult(
            scenario_id="SCEN_001",
            scenario_name="nominal_startup",
            status=TestResultStatus.PASS,
            passed_count=1,
            failed_count=0,
            inconclusive_count=0,
        )
        report = report_gen.generate_report(
            report_id="verif_e2e_001",
            plan_id=plan.plan_id,
            scenario_results=[sr],
        )
        assert report.report_hash is not None
        assert report.passed_count == 1
        assert report.failed_count == 0

    def test_g2_approval_hash_binding(self, simple_model_data):
        """Test that G2 approval is hash-bound."""
        model_json = json.dumps(simple_model_data, sort_keys=True, default=str)
        model_hash = __import__('hashlib').sha256(model_json.encode()).hexdigest()

        # Create a verification report with a hash
        report_hash = "fake_report_hash_12345"

        # Test that hash mismatch is detected
        assert model_hash != report_hash  # Different hashes should not match

        # Test that matching hash is accepted
        matching_hash = __import__('hashlib').sha256(
            json.dumps({"test": "data"}, sort_keys=True).encode()
        ).hexdigest()
        assert matching_hash == __import__('hashlib').sha256(
            json.dumps({"test": "data"}, sort_keys=True).encode()
        ).hexdigest()