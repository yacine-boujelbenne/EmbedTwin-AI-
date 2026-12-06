"""
Orchestration - Workflow Nodes

Individual nodes for the simulation and verification workflow.
Each node takes a WorkflowState, performs its function, and returns
a NodeResult with updated state and next step.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone

from embetwin.orchestration.state import WorkflowState, NodeResult, ApprovalStatus, WorkflowStatus
from embetwin.core.validation import validate_model_ir
from embetwin.core.models import SystemModel
from embetwin.core.types import DataType, Priority
from embetwin.agents.simulation_engineer import (
    SimulationEngineerAgent,
    ApprovalRecord,
    ApprovalStatus as EngineerApprovalStatus,
    CompatibilityStatus,
)


def fix_enums_cli(data, priority_set):
    """Convert string enums to proper enum types for CLI input (JSON/YAML format)."""
    type_map = {"FLOAT": DataType.FLOAT, "INT": DataType.INT, "BOOL": DataType.BOOL}

    def _fix(d):
        if isinstance(d, dict):
            fixed = {}
            for k, v in d.items():
                if isinstance(v, dict):
                    if "data_type" in v and v["data_type"] in type_map:
                        v = dict(v)
                        v["data_type"] = type_map[v["data_type"]]
                    if "priority" in v and v["priority"] in priority_set:
                        v = dict(v)
                        v["priority"] = Priority[v["priority"]]
                fixed[k] = _fix(v)
            return fixed
        elif isinstance(d, list):
            return [_fix(item) for item in d]
        return d

    return _fix(data)
from embetwin.verification import (
    VerificationPlanner,
    OracleType,
    TestScenario,
    ExpectedAssertion,
    AssertionType,
    Criticality,
    AssertionEngine,
    evaluate_assertion_simple,
)
from embetwin.verification.scenario_models import VerificationReport
from embetwin.verification.report_generator import generate_verification_report


def compute_model_hash(model_data: Dict[str, Any]) -> str:
    """Compute SHA-256 hash of model data."""
    import hashlib
    import json
    serialized = json.dumps(model_data, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode()).hexdigest()


# ------------------------------------------------------------------
# Node 1: Load Approved Model
# ------------------------------------------------------------------

def node_load_model(state: WorkflowState, model_file: str = None, model_data: Dict[str, Any] = None) -> NodeResult:
    """Load an approved behavioral model from file or data."""
    try:
        if model_data is None and model_file is not None:
            import json
            import os
            if not os.path.exists(model_file):
                return NodeResult(
                    node_name="load_model",
                    success=False,
                    errors=[f"Model file '{model_file}' not found"],
                )
            with open(model_file, "r") as f:
                if model_file.endswith((".yaml", ".yml")):
                    import yaml
                    model_data = yaml.safe_load(f)
                else:
                    model_data = json.load(f)

        if model_data is None:
            return NodeResult(
                node_name="load_model",
                success=False,
                errors=["No model data provided"],
            )

        # Fix enums from string representation
        model_data = fix_enums_cli(model_data, {"CRITICAL", "HIGH", "NORMAL", "LOW"})

        # Validate and construct model
        from embetwin.core.validation import validate_model_ir
        model, validation_result = validate_model_ir(model_data)

        if model is None:
            return NodeResult(
                node_name="load_model",
                success=False,
                errors=validation_result.errors,
            )

        # Compute model hash
        model_hash = compute_model_hash(model_data)

        state.model_data = model_data
        state.model = model
        state.model_hash = model_hash
        state.current_step = "verify_g1_approval"
        state.add_checkpoint("load_model", {"model_id": model.system_id, "hash": model_hash[:16]})

        return NodeResult(
            node_name="load_model",
            success=True,
            data={
                "model_id": model.system_id,
                "model_version": model.version,
                "model_hash": model_hash,
                "initial_state": model.initial_state,
            },
            next_step="verify_g1_approval",
        )

    except Exception as e:
        return NodeResult(
            node_name="load_model",
            success=False,
            errors=[str(e)],
        )


# ------------------------------------------------------------------
# Node 2: Verify G1 Approval
# ------------------------------------------------------------------

def node_verify_g1_approval(state: WorkflowState, approval_record: Dict[str, Any] = None) -> NodeResult:
    """Verify G1 approval and model hash integrity."""
    try:
        if state.model is None:
            return NodeResult(
                node_name="verify_g1_approval",
                success=False,
                errors=["No model loaded"],
            )

        if state.model_hash is None:
            return NodeResult(
                node_name="verify_g1_approval",
                success=False,
                errors=["Model hash not computed"],
            )

        # Check if approval record provided
        if approval_record is None:
            # Try to load from artifacts
            g1_path = state.model_data.get("approval", None) if state.model_data else None
            if g1_path:
                import json
                import os
                if os.path.exists(g1_path):
                    with open(g1_path, "r") as f:
                        approval_record = json.load(f)

        if approval_record is None:
            state.g1_status = ApprovalStatus.PENDING
            state.errors.append("No G1 approval record provided")
            return NodeResult(
                node_name="verify_g1_approval",
                success=False,
                errors=["No G1 approval record - model must be G1-approved before simulation"],
                next_step="wait_g1_approval",
            )

        # Create approval record object
        from embetwin.agents.simulation_engineer import ApprovalStatus as ApprovalStatusEnum
        approval = ApprovalRecord(
            approval_id=approval_record.get("approval_id", "unknown"),
            model_hash=approval_record.get("model_hash", ""),
            model_system_id=approval_record.get("model_system_id", ""),
            approved_by=approval_record.get("approved_by", "unknown"),
            approved_at=approval_record.get("approved_at", datetime.now(timezone.utc).isoformat()),
            evidence_manifest_hash=approval_record.get("evidence_manifest_hash", ""),
            status=ApprovalStatusEnum(approval_record.get("status", "G1_APPROVED")),
        )

        # Verify approval using the simulation engineer agent
        agent = SimulationEngineerAgent()
        model, integrity_result = agent.verify_model_integrity(
            state.model_data,
            approval_record=approval,
            evidence_manifest_hash=approval_record.get("evidence_manifest_hash"),
        )

        if not integrity_result.approval_valid:
            state.g1_status = ApprovalStatus.REJECTED
            state.errors.extend(integrity_result.errors)
            return NodeResult(
                node_name="verify_g1_approval",
                success=False,
                errors=integrity_result.errors,
                next_step="reject_model",
            )

        state.g1_status = ApprovalStatus.APPROVED
        state.g1_approval = approval_record
        state.g1_approved_at = datetime.now(timezone.utc).isoformat()
        state.current_step = "compatibility_analysis"
        state.add_checkpoint("verify_g1_approval", {"approved": True, "hash_bound": True})

        return NodeResult(
            node_name="verify_g1_approval",
            success=True,
            data={
                "approval_valid": True,
                "hash_bound": integrity_result.approval_bound_to_hash,
                "evidence_valid": integrity_result.evidence_manifest_valid,
            },
            next_step="compatibility_analysis",
        )

    except Exception as e:
        return NodeResult(
            node_name="verify_g1_approval",
            success=False,
            errors=[str(e)],
        )


# ------------------------------------------------------------------
# Node 3: Compatibility Analysis
# ------------------------------------------------------------------

def node_compatibility_analysis(state: WorkflowState) -> NodeResult:
    """Analyze simulation compatibility of the approved model."""
    try:
        if state.model is None:
            return NodeResult(
                node_name="compatibility_analysis",
                success=False,
                errors=["No model loaded"],
            )

        agent = SimulationEngineerAgent()
        report = agent.analyze_compatibility(state.model)

        state.compatibility_report = report.model_dump()
        state.current_step = "generate_configuration"
        state.add_checkpoint("compatibility_analysis", {"status": report.status.value})

        return NodeResult(
            node_name="compatibility_analysis",
            success=True,
            data={
                "status": report.status.value,
                "unsupported_operations": report.unsupported_operations,
                "warnings": report.warnings,
            },
            next_step="generate_configuration" if report.status != CompatibilityStatus.INCOMPATIBLE else "report_incompatible",
        )

    except Exception as e:
        return NodeResult(
            node_name="compatibility_analysis",
            success=False,
            errors=[str(e)],
        )


# ------------------------------------------------------------------
# Node 4: Generate Simulation Configuration
# ------------------------------------------------------------------

def node_generate_configuration(state: WorkflowState, user_overrides: Dict[str, Any] = None) -> NodeResult:
    """Generate simulation configuration from approved model."""
    try:
        if state.model is None:
            return NodeResult(
                node_name="generate_configuration",
                success=False,
                errors=["No model loaded"],
            )

        agent = SimulationEngineerAgent()
        config = agent.generate_configuration(state.model, user_overrides=user_overrides)

        state.simulation_configuration = config.model_dump()
        state.current_step = "compile_simulation"
        state.add_checkpoint("generate_configuration", {"config_id": state.model.system_id})

        return NodeResult(
            node_name="generate_configuration",
            success=True,
            data=config.model_dump(),
            next_step="compile_simulation",
        )

    except Exception as e:
        return NodeResult(
            node_name="generate_configuration",
            success=False,
            errors=[str(e)],
        )


# ------------------------------------------------------------------
# Node 5: Compile Simulation
# ------------------------------------------------------------------

def node_compile_simulation(state: WorkflowState) -> NodeResult:
    """Compile the approved IR for execution."""
    try:
        if state.model is None or state.simulation_configuration is None:
            return NodeResult(
                node_name="compile_simulation",
                success=False,
                errors=["Model or configuration not available"],
            )

        agent = SimulationEngineerAgent()
        from embetwin.agents.simulation_engineer import SimulationConfiguration

        config = SimulationConfiguration(**state.simulation_configuration)
        compatibility_report = None
        if state.compatibility_report:
            from embetwin.agents.simulation_engineer import SimulationCompatibilityReport
            compatibility_report = SimulationCompatibilityReport(**state.compatibility_report)

        compiled = agent.compile_simulation(state.model, config, compatibility_report)

        state.compiled_simulation = compiled.model_dump()
        state.current_step = "generate_verification_plan"
        state.add_checkpoint("compile_simulation", {
            "loaded": compiled.model_loaded,
            "validated": compiled.validation_passed,
        })

        return NodeResult(
            node_name="compile_simulation",
            success=True,
            data={
                "model_loaded": compiled.model_loaded,
                "validation_passed": compiled.validation_passed,
                "errors": compiled.compile_errors,
                "warnings": compiled.compile_warnings,
            },
            next_step="generate_verification_plan" if compiled.validation_passed else "fix_compilation",
        )

    except Exception as e:
        return NodeResult(
            node_name="compile_simulation",
            success=False,
            errors=[str(e)],
        )


# ------------------------------------------------------------------
# Node 6: Generate Verification Plan
# ------------------------------------------------------------------

def node_generate_verification_plan(state: WorkflowState, plan_id: str = None) -> NodeResult:
    """Generate verification plan from approved model."""
    try:
        if state.model is None:
            return NodeResult(
                node_name="generate_verification_plan",
                success=False,
                errors=["No model loaded"],
            )

        planner = __import__("embetwin.verification.planner", fromlist=["create_verification_plan"]).create_verification_plan
        plan = planner(state.model, plan_id)

        state.verification_plan = plan.model_dump()
        state.test_scenarios = [s.model_dump() for s in plan.scenarios]
        state.current_step = "generate_test_scenarios"
        state.add_checkpoint("generate_verification_plan", {
            "plan_id": plan.plan_id,
            "scenario_count": plan.total_scenarios,
        })

        return NodeResult(
            node_name="generate_verification_plan",
            success=True,
            data={
                "plan_id": plan.plan_id,
                "scenario_count": plan.total_scenarios,
                "assertion_count": plan.total_assertions,
            },
            next_step="generate_test_scenarios",
        )

    except Exception as e:
        return NodeResult(
            node_name="generate_verification_plan",
            success=False,
            errors=[str(e)],
        )


# ------------------------------------------------------------------
# Node 7: Generate Test Scenarios
# ------------------------------------------------------------------

def node_generate_test_scenarios(state: WorkflowState) -> NodeResult:
    """Generate and validate test scenarios."""
    try:
        if state.verification_plan is None:
            return NodeResult(
                node_name="generate_test_scenarios",
                success=False,
                errors=["Verification plan not available"],
            )

        # Validate all scenarios have valid oracles
        from embetwin.verification.oracle_base import get_default_registry
        registry = get_default_registry()

        validated_scenarios = []
        for scenario_data in state.test_scenarios:
            scenario = __import__("embetwin.verification.scenario_models", fromlist=["TestScenario"]).TestScenario(**scenario_data)
            # Validate oracle exists
            oracles = registry.get_oracles_by_type(scenario.oracle_type)
            if not oracles and scenario.oracle_type != OracleType.OBSERVATIONAL_ONLY:
                state.warnings.append(
                    f"Scenario {scenario.scenario_id}: no oracle for type {scenario.oracle_type.value}"
                )
            validated_scenarios.append(scenario.model_dump())

        state.test_scenarios = validated_scenarios
        state.current_step = "execute_simulations"
        state.add_checkpoint("generate_test_scenarios", {"count": len(validated_scenarios)})

        return NodeResult(
            node_name="generate_test_scenarios",
            success=True,
            data={"scenario_count": len(validated_scenarios)},
            next_step="execute_simulations",
        )

    except Exception as e:
        return NodeResult(
            node_name="generate_test_scenarios",
            success=False,
            errors=[str(e)],
        )


# ------------------------------------------------------------------
# Node 8: Execute Simulations
# ------------------------------------------------------------------

def node_execute_simulations(state: WorkflowState) -> NodeResult:
    """Execute simulations for all scenarios."""
    try:
        if state.compiled_simulation is None:
            return NodeResult(
                node_name="execute_simulations",
                success=False,
                errors=["Compiled simulation not available"],
            )

        agent = SimulationEngineerAgent()
        from embetwin.agents.simulation_engineer import CompiledSimulation

        compiled = CompiledSimulation(**state.compiled_simulation)

        results = []
        for scenario_data in state.test_scenarios:
            scenario_id = scenario_data.get("scenario_id", "unknown")
            result, trace = agent.execute_simulation(
                compiled,
                scenario_id=scenario_id,
            )
            results.append({
                "scenario_id": scenario_id,
                "execution_id": result.execution_id,
                "status": result.status.value,
                "trace_entries": result.trace_entries,
                "final_state": result.final_state,
                "virtual_time": result.virtual_time,
                "errors": result.errors,
            })
            state.traces.append(trace.model_dump())

        state.execution_results = results
        state.current_step = "run_verification"
        state.add_checkpoint("execute_simulations", {"executed": len(results)})

        return NodeResult(
            node_name="execute_simulations",
            success=True,
            data={"executions": len(results)},
            next_step="run_verification",
        )

    except Exception as e:
        return NodeResult(
            node_name="execute_simulations",
            success=False,
            errors=[str(e)],
        )


# ------------------------------------------------------------------
# Node 9: Run Verification
# ------------------------------------------------------------------

def node_run_verification(state: WorkflowState) -> NodeResult:
    """Run independent verification against simulation results."""
    try:
        if state.model is None or state.execution_results is None:
            return NodeResult(
                node_name="run_verification",
                success=False,
                errors=["Model or execution results not available"],
            )

        agent = SimulationEngineerAgent()
        assertion_engine = AssertionEngine()

        scenario_results = []
        for exec_result in state.execution_results:
            scenario_id = exec_result.get("scenario_id", "unknown")

            # Find scenario data
            scenario_data = None
            for s in state.test_scenarios:
                if s.get("scenario_id") == scenario_id:
                    scenario_data = s
                    break

            if scenario_data is None:
                continue

            scenario = __import__("embetwin.verification.scenario_models", fromlist=["TestScenario"]).TestScenario(**scenario_data)

            # Evaluate each assertion
            for assertion_data in scenario.expected_assertions:
                assertion = __import__("embetwin.verification.scenario_models", fromlist=["ExpectedAssertion"]).ExpectedAssertion(**assertion_data)

                # Get actual value from execution result
                actual_value = exec_result.get("final_outputs", {}).get(assertion.target)
                actual_state = exec_result.get("final_state")

                # Evaluate assertion
                vr = assertion_engine.evaluate_assertion(
                    assertion,
                    actual_value,
                    actual_state=actual_state,
                    context={"scenario_id": scenario_id},
                )

                scenario_results.append({
                    "scenario_id": scenario_id,
                    "assertion_id": vr.assertion_id,
                    "status": vr.status.value,
                    "expected_value": vr.expected_value,
                    "actual_value": vr.actual_value,
                    "message": vr.message,
                })

        # Generate verification report
        from embetwin.verification.report_generator import VerificationReportGenerator
        report_gen = VerificationReportGenerator(state.model)

        # Convert scenario_results to ScenarioResult objects
        from embetwin.verification.scenario_models import ScenarioResult
        sr_list = []
        for sr in scenario_results:
            sr_obj = ScenarioResult(
                scenario_id=sr["scenario_id"],
                scenario_name=sr["scenario_id"],
                status=__import__("embetwin.verification.scenario_models", fromlist=["TestResultStatus"]).TestResultStatus(sr["status"]),
            )
            sr_list.append(sr_obj)

        report = report_gen.generate_report(
            report_id=f"verif_{state.run_id}",
            plan_id=state.verification_plan.get("plan_id", "unknown") if state.verification_plan else "unknown",
            scenario_results=sr_list,
        )

        state.verification_report = report.model_dump()
        state.verification_report_hash = report.report_hash
        state.current_step = "wait_g2_approval"
        state.add_checkpoint("run_verification", {"report_hash": report.report_hash[:16] if report.report_hash else None})

        return NodeResult(
            node_name="run_verification",
            success=True,
            data={
                "report_id": report.report_id,
                "report_hash": report.report_hash,
                "summary": report.get_summary(),
            },
            next_step="wait_g2_approval",
        )

    except Exception as e:
        return NodeResult(
            node_name="run_verification",
            success=False,
            errors=[str(e)],
        )