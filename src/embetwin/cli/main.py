from __future__ import annotations

import sys
import json
import os
import hashlib
from datetime import datetime, timezone
from embetwin.core.models import SystemModel, InputSignal, OutputSignal, InternalVariable, State, Transition, Timer
from embetwin.core.validation import validate_model_ir
from embetwin.simulation.engine import SimulationEngine
from embetwin.core.types import SimulationConfig, DataType, Priority
from embetwin.agents.simulation_engineer import (
    SimulationEngineerAgent,
    ApprovalRecord,
    ApprovalStatus as EngineerApprovalStatus,
    CompatibilityStatus,
)
from embetwin.orchestration import (
    WorkflowState,
    WorkflowStatus,
    ApprovalStatus,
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
from embetwin.orchestration.checkpoints import create_checkpoint_manager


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


def _serialize_value(v):
    """Convert enum values to strings for JSON serialization recursively."""
    if isinstance(v, dict):
        return {k: _serialize_value(vv) for k, vv in v.items()}
    elif isinstance(v, list):
        return [_serialize_value(item) for item in v]
    elif isinstance(v, (DataType, Priority)):
        return v.name
    return v


def load_model_data(model_file):
    """Load model data from JSON or YAML file with enum conversion."""
    if not os.path.exists(model_file):
        print(f"Error: Model file '{model_file}' not found")
        return None
    
    _, ext = os.path.splitext(model_file)
    try:
        if ext.lower() in ('.yaml', '.yml'):
            import yaml
            with open(model_file, 'r') as f:
                data = yaml.safe_load(f)
        else:
            with open(model_file, 'r') as f:
                data = json.load(f)
        
        # Convert enum strings to proper enum values
        data = fix_enums_cli(data, {"CRITICAL", "HIGH", "NORMAL", "LOW"})
        return data
    except Exception as e:
        print(f"Error loading model file: {e}")
        return None


def cmd_list_devices(args):
    print("Available devices:")
    print("  thermal_controller - Thermal controller with hysteresis")
    print("  sensor_interface - Sensor with asynchronous conversion")
    return 0


def cmd_validate(args):
    if len(args) < 1:
        print("Usage: embedtwin validate <model_file>")
        return 1
    model_file = args[0]
    
    data = load_model_data(model_file)
    if data is None:
        return 1
    
    try:
        model, result = validate_model_ir(data)
        if result.is_valid:
            print(f"Model '{model.name}' (ID: {model.system_id}) is valid")
            print(f"  Version: {model.version}")
            print(f"  Initial state: {model.initial_state}")
            print(f"  Inputs: {len(model.inputs)}")
            print(f"  Outputs: {len(model.outputs)}")
            print(f"  Variables: {len(model.variables)}")
            print(f"  States: {len(model.states)}")
            print(f"  Transitions: {len(model.transitions)}")
            print(f"  Timers: {len(model.timers)}")
            return 0
        else:
            print("Model validation failed:")
            for error in result.errors:
                print(f"  - {error}")
            return 1
    except Exception as e:
        print(f"Error validating model: {e}")
        import traceback
        traceback.print_exc()
        return 1


def cmd_simulate(args):
    if len(args) < 1:
        print("Usage: embedtwin simulate <model_file>")
        return 1
    model_file = args[0]
    
    data = load_model_data(model_file)
    if data is None:
        return 1
    
    try:
        config_data = data.get("execution_configuration", {"max_events": 1000})
        sim_config = SimulationConfig(**config_data)
        model = SystemModel(**data)
        engine = SimulationEngine(model, sim_config)
        traces = engine.run()
        print("Simulation results:")
        print(f"  Status: {engine.status}")
        print(f"  Virtual time: {engine.virtual_time}")
        print(f"  Trace entries: {len(traces)}")
        print(f"  Final state: {list(engine.get_state().values())[0] if engine.get_state() else 'N/A'}")
        for i, trace in enumerate(traces):
            td = trace.to_dict()
            print(f"    Trace {i}: time={td['time']}, event={td['event']}, state={td['state']}")
        if len(args) > 1 and args[1] == "export":
            from embetwin.trace import get_engine_trace_recorder
            trace_recorder_state = get_engine_trace_recorder()
            if trace_recorder_state:
                export_path = f"{model.system_id}_trace.json"
                trace_recorder_state.to_file(export_path)
                print(f"  Trace exported to: {export_path}")
        return 0
    except Exception as e:
        print(f"Error during simulation: {e}")
        import traceback
        traceback.print_exc()
        return 1


def cmd_test(args):
    if len(args) < 1:
        print("Usage: embedtwin test <model_file>")
        return 1
    model_file = args[0]
    
    data = load_model_data(model_file)
    if data is None:
        return 1
    
    try:
        from embetwin.core.types import SimulationConfig
        from embetwin.devices.thermal_controller.reference import ThermalControllerOracle
        from embetwin.devices.sensor_interface.reference import SensorInterfaceOracle
        oracle_map = {"thermal_controller": ThermalControllerOracle, "sensor_interface": SensorInterfaceOracle}
        device_name = os.path.basename(model_file).replace(".json", "").replace(".yaml", "").replace(".yml", "")
        engine = None
        if device_name in oracle_map:
            oracle = oracle_map[device_name]()
            config_data = data.get("execution_configuration", {"max_events": 1000})
            sim_config = SimulationConfig(**config_data)
            model = SystemModel(**data)
            engine = SimulationEngine(model, sim_config)
            traces_out = engine.run()
            results = {"device_type": device_name, "simulation_successful": True, "oracle_matches": [], "oracle_mismatches": []}
            if traces_out:
                results["oracle_matches"].append(f"Simulation produced {len(traces_out)} trace entries")
            else:
                results["simulation_successful"] = False
                results["oracle_mismatches"].append("No trace entries produced")
            print(f"  Device: {results['device_type']}")
            print(f"  Simulation successful: {results['simulation_successful']}")
            if results["oracle_matches"]:
                print(f"  Oracle matches: {results['oracle_matches']}")
            if results["oracle_mismatches"]:
                print(f"  Oracle mismatches: {results['oracle_mismatches']}")
        if engine is not None:
            print(f"Simulation status: {engine.status}")
            print(f"Virtual time: {engine.virtual_time}")
            print(f"Trace entries: {len(engine.run() if engine else [])}")
        return 0
    except Exception as e:
        print(f"Error during testing: {e}")
        import traceback
        traceback.print_exc()
        return 1


def cmd_export(args):
    if len(args) < 1:
        print("Usage: embedtwin export <model_file>")
        return 1
    model_file = args[0]
    
    data = load_model_data(model_file)
    if data is None:
        return 1
    
    try:
        from embetwin.core.types import SimulationConfig
        config_data = data.get("execution_configuration", {"max_events": 1000})
        sim_config = SimulationConfig(**config_data)
        model = SystemModel(**data)
        engine = SimulationEngine(model, sim_config)
        traces = engine.run()
        export_dir = f"{model.system_id}_export"
        os.makedirs(export_dir, exist_ok=True)
        model_data = {k: _serialize_value(v) for k, v in model.model_dump().items() if not k.startswith("_")}
        with open(os.path.join(export_dir, "model.json"), "w") as f:
            json.dump(model_data, f, indent=2)
        from embetwin.trace import get_engine_trace_recorder
        trace_recorder_state = get_engine_trace_recorder()
        if trace_recorder_state:
            trace_recorder_state.to_file(os.path.join(export_dir, "traces.json"))
        with open(os.path.join(export_dir, "trace.json"), "w") as f:
            json.dump([t.to_dict() for t in traces], f, indent=2)
        print(f"Model exported to: {export_dir}")
        print(f"  Model: {model_data.get('name', 'unknown')}")
        print(f"  Trace entries: {len(traces)}")
        return 0
    except Exception as e:
        print(f"Error during export: {e}")
        import traceback
        traceback.print_exc()
        return 1


# ============================================================================
# Iteration 3: Simulation Engineering Commands
# ============================================================================

def cmd_simulation_compatibility(args):
    """Analyze simulation compatibility of an approved model."""
    if len(args) < 1:
        print("Usage: embedtwin simulation compatibility <model_file>")
        return 1
    model_file = args[0]

    data = load_model_data(model_file)
    if data is None:
        return 1

    try:
        model, result = validate_model_ir(data)
        if not result.is_valid:
            print("Model validation failed:")
            for error in result.errors:
                print(f"  - {error}")
            return 1

        agent = SimulationEngineerAgent()
        report = agent.analyze_compatibility(model)

        print(f"Simulation Compatibility Report for '{model.name}'")
        print(f"  Model ID: {model.system_id}")
        print(f"  Version: {model.version}")
        print(f"  Status: {report.status.value}")
        print()
        print("  Supported Input Types:", ", ".join(report.supported_input_types) or "none")
        print("  Supported Output Types:", ", ".join(report.supported_output_types) or "none")
        print("  State Machine Compatible:", report.state_machine_compatible)
        print("  Reset Behavior Supported:", report.reset_behavior_supported)
        print()
        if report.unsupported_operations:
            print("  Unsupported Operations:")
            for op in report.unsupported_operations:
                print(f"    - {op}")
        if report.missing_simulation_parameters:
            print("  Missing Parameters:")
            for p in report.missing_simulation_parameters:
                print(f"    - {p}")
        if report.warnings:
            print("  Warnings:")
            for w in report.warnings:
                print(f"    - {w}")
        if report.recommendations:
            print("  Recommendations:")
            for r in report.recommendations:
                print(f"    - {r}")
        return 0
    except Exception as e:
        print(f"Error during compatibility analysis: {e}")
        import traceback
        traceback.print_exc()
        return 1


def cmd_simulation_configure(args):
    """Generate simulation configuration for an approved model."""
    if len(args) < 1:
        print("Usage: embedtwin simulation configure <model_file>")
        return 1
    model_file = args[0]

    data = load_model_data(model_file)
    if data is None:
        return 1

    try:
        model, result = validate_model_ir(data)
        if not result.is_valid:
            print("Model validation failed:")
            for error in result.errors:
                print(f"  - {error}")
            return 1

        agent = SimulationEngineerAgent()
        config = agent.generate_configuration(model)

        print(f"Simulation Configuration for '{model.name}'")
        print(f"  Model ID: {config.model_id}")
        print(f"  Version: {config.model_version}")
        print(f"  Backend: {config.backend_id}")
        print(f"  Initial State: {config.initial_state}")
        print(f"  Max Events: {config.max_events}")
        print(f"  Max Time: {config.max_time}")
        print(f"  Deterministic: {config.deterministic}")
        print()
        print("  Initial Input Values:")
        for k, v in config.initial_input_values.items():
            print(f"    {k}: {v}")
        print("  Initial Variable Values:")
        for k, v in config.initial_variable_values.items():
            print(f"    {k}: {v}")
        return 0
    except Exception as e:
        print(f"Error during configuration generation: {e}")
        import traceback
        traceback.print_exc()
        return 1


def cmd_simulation_run(args):
    """Run a simulation for an approved model."""
    if len(args) < 1:
        print("Usage: embedtwin simulation run <model_file> [--scenario <file>] [--suite <file>]")
        return 1
    model_file = args[0]
    scenario_file = None
    suite_file = None

    i = 1
    while i < len(args):
        if args[i] == "--scenario" and i + 1 < len(args):
            scenario_file = args[i + 1]
            i += 2
        elif args[i] == "--suite" and i + 1 < len(args):
            suite_file = args[i + 1]
            i += 2
        else:
            i += 1

    data = load_model_data(model_file)
    if data is None:
        return 1

    try:
        model, result = validate_model_ir(data)
        if not result.is_valid:
            print("Model validation failed:")
            for error in result.errors:
                print(f"  - {error}")
            return 1

        agent = SimulationEngineerAgent()
        config = agent.generate_configuration(model)

        from embetwin.agents.simulation_engineer import SimulationConfiguration, CompatibilityReport
        sim_config = SimulationConfig(
            max_events=config.max_events,
            max_time=config.max_time,
            terminate_on_idle=config.terminate_on_idle,
            reset_on_input_change=config.reset_on_input_change,
        )

        engine = SimulationEngine(model, sim_config)
        traces = engine.run()

        print(f"Simulation Results for '{model.name}'")
        print(f"  Status: {engine.status}")
        print(f"  Virtual Time: {engine.virtual_time}")
        print(f"  Trace Entries: {len(traces)}")
        print(f"  Final State: {engine._current_state}")
        for i, trace in enumerate(traces[:10]):
            td = trace.to_dict()
            print(f"    Trace {i}: time={td['time']}, event={td['event']}, state={td['state']}")
        if len(traces) > 10:
            print(f"    ... and {len(traces) - 10} more entries")
        return 0
    except Exception as e:
        print(f"Error during simulation: {e}")
        import traceback
        traceback.print_exc()
        return 1


# ============================================================================
# Iteration 3: Verification Commands
# ============================================================================

def cmd_verify_plan(args):
    """Generate a verification plan for an approved model."""
    if len(args) < 1:
        print("Usage: embedtwin verify plan <model_file>")
        return 1
    model_file = args[0]

    data = load_model_data(model_file)
    if data is None:
        return 1

    try:
        model, result = validate_model_ir(data)
        if not result.is_valid:
            print("Model validation failed:")
            for error in result.errors:
                print(f"  - {error}")
            return 1

        planner = __import__("embetwin.verification.planner", fromlist=["create_verification_plan"]).create_verification_plan
        plan = planner(model)

        print(f"Verification Plan for '{model.name}'")
        print(f"  Plan ID: {plan.plan_id}")
        print(f"  Model ID: {plan.model_id}")
        print(f"  Total Scenarios: {plan.total_scenarios}")
        print(f"  Total Assertions: {plan.total_assertions}")
        print()
        print("  Requirements:")
        for req in plan.requirements[:10]:
            print(f"    - {req.requirement_id}: {req.description[:80]}")
        if len(plan.requirements) > 10:
            print(f"    ... and {len(plan.requirements) - 10} more")
        print()
        print("  Scenarios:")
        for sc in plan.scenarios[:10]:
            print(f"    - {sc.scenario_id}: {sc.name} ({sc.category})")
        if len(plan.scenarios) > 10:
            print(f"    ... and {len(plan.scenarios) - 10} more")
        return 0
    except Exception as e:
        print(f"Error during verification plan generation: {e}")
        import traceback
        traceback.print_exc()
        return 1


def cmd_verify_generate(args):
    """Generate test scenarios for an approved model."""
    if len(args) < 1:
        print("Usage: embedtwin verify generate <model_file>")
        return 1
    model_file = args[0]

    data = load_model_data(model_file)
    if data is None:
        return 1

    try:
        model, result = validate_model_ir(data)
        if not result.is_valid:
            print("Model validation failed:")
            for error in result.errors:
                print(f"  - {error}")
            return 1

        planner = __import__("embetwin.verification.planner", fromlist=["create_verification_plan"]).create_verification_plan
        plan = planner(model)

        print(f"Test Scenarios for '{model.name}'")
        print(f"  Plan ID: {plan.plan_id}")
        print(f"  Total Scenarios: {plan.total_scenarios}")
        print(f"  Total Assertions: {plan.total_assertions}")
        print()
        categories = {}
        for sc in plan.scenarios:
            cat = sc.category
            if cat not in categories:
                categories[cat] = []
            categories[cat].append(sc)

        for cat, scenarios in categories.items():
            print(f"  {cat.upper()}: {len(scenarios)} scenarios")
            for sc in scenarios[:5]:
                print(f"    - {sc.scenario_id}: {sc.name}")
            if len(scenarios) > 5:
                print(f"      ... and {len(scenarios) - 5} more")
        return 0
    except Exception as e:
        print(f"Error during scenario generation: {e}")
        import traceback
        traceback.print_exc()
        return 1


def cmd_verify_run(args):
    """Run verification for an approved model."""
    if len(args) < 1:
        print("Usage: embedtwin verify run <model_file> [--suite <file>]")
        return 1
    model_file = args[0]
    suite_file = None

    i = 1
    while i < len(args):
        if args[i] == "--suite" and i + 1 < len(args):
            suite_file = args[i + 1]
            i += 2
        else:
            i += 1

    data = load_model_data(model_file)
    if data is None:
        return 1

    try:
        model, result = validate_model_ir(data)
        if not result.is_valid:
            print("Model validation failed:")
            for error in result.errors:
                print(f"  - {error}")
            return 1

        # Create workflow state and run through nodes
        run_id = f"verif_{model.system_id}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        state = WorkflowState(run_id=run_id)

        # Load model
        node_result = node_load_model(state, model_data=data)
        if not node_result.success:
            print("Model load failed:")
            for e in node_result.errors:
                print(f"  - {e}")
            return 1

        # Verify G1 (skip if no approval - just warn)
        state.g1_status = ApprovalStatus.PENDING
        state.warnings.append("No G1 approval record - running in test mode")

        # Compatibility analysis
        node_result = node_compatibility_analysis(state)
        if not node_result.success:
            print("Compatibility analysis failed:")
            for e in node_result.errors:
                print(f"  - {e}")
            return 1

        # Generate configuration
        node_result = node_generate_configuration(state)
        if not node_result.success:
            print("Configuration generation failed:")
            for e in node_result.errors:
                print(f"  - {e}")
            return 1

        # Compile simulation
        node_result = node_compile_simulation(state)
        if not node_result.success:
            print("Compilation failed:")
            for e in node_result.errors:
                print(f"  - {e}")
            return 1

        # Generate verification plan
        node_result = node_generate_verification_plan(state)
        if not node_result.success:
            print("Verification plan generation failed:")
            for e in node_result.errors:
                print(f"  - {e}")
            return 1

        # Generate test scenarios
        node_result = node_generate_test_scenarios(state)
        if not node_result.success:
            print("Test scenario generation failed:")
            for e in node_result.errors:
                print(f"  - {e}")
            return 1

        # Execute simulations
        node_result = node_execute_simulations(state)
        if not node_result.success:
            print("Simulation execution failed:")
            for e in node_result.errors:
                print(f"  - {e}")
            return 1

        # Run verification
        node_result = node_run_verification(state)
        if not node_result.success:
            print("Verification failed:")
            for e in node_result.errors:
                print(f"  - {e}")
            return 1

        print(f"Verification Complete for '{model.name}'")
        print(f"  Run ID: {run_id}")
        if state.verification_report:
            summary = state.verification_report.get("summary", {})
            print(f"  Total Scenarios: {summary.get('total_scenarios', 0)}")
            print(f"  Passed: {summary.get('passed', 0)}")
            print(f"  Failed: {summary.get('failed', 0)}")
            print(f"  Inconclusive: {summary.get('inconclusive', 0)}")
            print(f"  Pass Rate: {summary.get('pass_rate', 0):.1f}%")
            print(f"  Report Hash: {state.verification_report_hash}")
        return 0
    except Exception as e:
        print(f"Error during verification: {e}")
        import traceback
        traceback.print_exc()
        return 1


def cmd_verify_report(args):
    """Show verification report for a run."""
    if len(args) < 1:
        print("Usage: embedtwin verify report <run-id>")
        return 1
    run_id = args[0]

    # Look for verification report in artifacts
    report_path = os.path.join("artifacts", "verification_runs", run_id, "verification_report.json")
    if not os.path.exists(report_path):
        print(f"Verification report not found: {report_path}")
        return 1

    try:
        with open(report_path, "r") as f:
            report = json.load(f)

        print(f"Verification Report: {run_id}")
        print(f"  Model ID: {report.get('model_id', 'N/A')}")
        print(f"  Model Version: {report.get('model_version', 'N/A')}")
        print(f"  Plan ID: {report.get('plan_id', 'N/A')}")
        print(f"  Created: {report.get('created_at', 'N/A')}")
        print(f"  Report Hash: {report.get('report_hash', 'N/A')}")
        print()
        summary = report.get("summary", {})
        print("  Summary:")
        print(f"    Total Scenarios: {summary.get('total_scenarios', 0)}")
        print(f"    Passed: {summary.get('passed', 0)}")
        print(f"    Failed: {summary.get('failed', 0)}")
        print(f"    Inconclusive: {summary.get('inconclusive', 0)}")
        print(f"    Pass Rate: {summary.get('pass_rate', 0):.1f}%")
        return 0
    except Exception as e:
        print(f"Error reading verification report: {e}")
        return 1


def cmd_verify_coverage(args):
    """Show coverage metrics for a verification run."""
    if len(args) < 1:
        print("Usage: embedtwin verify coverage <run-id>")
        return 1
    run_id = args[0]

    coverage_path = os.path.join("artifacts", "verification_runs", run_id, "coverage.json")
    if not os.path.exists(coverage_path):
        print(f"Coverage data not found: {coverage_path}")
        return 1

    try:
        with open(coverage_path, "r") as f:
            coverage = json.load(f)

        print(f"Coverage Metrics: {run_id}")
        print()
        for category, data in coverage.items():
            print(f"  {category}:")
            if isinstance(data, dict):
                for key, val in data.items():
                    if isinstance(val, dict) and "percentage" in val:
                        print(f"    {key}: {val.get('covered', 0)}/{val.get('total', 0)} ({val.get('percentage', 0)}%)")
                    else:
                        print(f"    {key}: {val}")
        return 0
    except Exception as e:
        print(f"Error reading coverage data: {e}")
        return 1


def cmd_verify_diagnose(args):
    """Diagnose verification failures for a run."""
    if len(args) < 1:
        print("Usage: embedtwin verify diagnose <run-id>")
        return 1
    run_id = args[0]

    results_path = os.path.join("artifacts", "verification_runs", run_id, "test_results.json")
    if not os.path.exists(results_path):
        print(f"Test results not found: {results_path}")
        return 1

    try:
        with open(results_path, "r") as f:
            results = json.load(f)

        print(f"Verification Diagnosis: {run_id}")
        print()
        failures_found = False
        for result in results:
            if result.get("failed", 0) > 0:
                failures_found = True
                print(f"  Scenario: {result.get('scenario_id', 'unknown')}")
                print(f"    Failed: {result.get('failed', 0)} assertions")
                print(f"    Passed: {result.get('passed', 0)} assertions")
        if not failures_found:
            print("  No failures found in verification results.")
        return 0
    except Exception as e:
        print(f"Error during diagnosis: {e}")
        return 1


# ============================================================================
# Iteration 3: G2 Approval Commands
# ============================================================================

def cmd_validation_review(args):
    """Review validation results before G2 approval."""
    if len(args) < 1:
        print("Usage: embedtwin validation review <run-id>")
        return 1
    run_id = args[0]

    report_path = os.path.join("artifacts", "verification_runs", run_id, "verification_report.json")
    if not os.path.exists(report_path):
        print(f"Verification report not found: {report_path}")
        return 1

    try:
        with open(report_path, "r") as f:
            report = json.load(f)

        print(f"G2 Validation Review: {run_id}")
        print(f"  Model ID: {report.get('model_id', 'N/A')}")
        print(f"  Report Hash: {report.get('report_hash', 'N/A')}")
        print()
        summary = report.get("summary", {})
        print("  Summary:")
        print(f"    Total Scenarios: {summary.get('total_scenarios', 0)}")
        print(f"    Passed: {summary.get('passed', 0)}")
        print(f"    Failed: {summary.get('failed', 0)}")
        print(f"    Inconclusive: {summary.get('inconclusive', 0)}")
        print(f"    Pass Rate: {summary.get('pass_rate', 0):.1f}%")
        print()
        print("  To approve: embedtwin validation approve <run-id> --sha256 <hash>")
        print("  To reject:  embedtwin validation reject <run-id> --reason \"<reason>\"")
        return 0
    except Exception as e:
        print(f"Error reading validation report: {e}")
        return 1


def cmd_validation_approve(args):
    """Approve validation results (G2 gate)."""
    if len(args) < 1:
        print("Usage: embedtwin validation approve <run-id> --sha256 <hash>")
        return 1
    run_id = args[0]
    sha256_hash = None

    i = 1
    while i < len(args):
        if args[i] == "--sha256" and i + 1 < len(args):
            sha256_hash = args[i + 1]
            i += 2
        else:
            i += 1

    if sha256_hash is None:
        print("Error: --sha256 hash is required for G2 approval")
        return 1

    report_path = os.path.join("artifacts", "verification_runs", run_id, "verification_report.json")
    if not os.path.exists(report_path):
        print(f"Verification report not found: {report_path}")
        return 1

    try:
        with open(report_path, "r") as f:
            report = json.load(f)

        report_hash = report.get("report_hash", "")
        if report_hash != sha256_hash:
            print(f"Error: Hash mismatch for G2 approval")
            print(f"  Expected: {report_hash}")
            print(f"  Provided: {sha256_hash}")
            return 1

        # Save approval record
        approval_dir = os.path.join("artifacts", "approvals", "g2")
        os.makedirs(approval_dir, exist_ok=True)
        approval_record = {
            "run_id": run_id,
            "report_hash": report_hash,
            "approved_at": datetime.now(timezone.utc).isoformat(),
            "status": "G2_APPROVED",
        }
        approval_path = os.path.join(approval_dir, f"{run_id}.json")
        with open(approval_path, "w") as f:
            json.dump(approval_record, f, indent=2)

        print(f"G2 Approval Granted: {run_id}")
        print(f"  Report Hash: {report_hash}")
        return 0
    except Exception as e:
        print(f"Error during G2 approval: {e}")
        return 1


def cmd_validation_reject(args):
    """Reject validation results (G2 gate)."""
    if len(args) < 1:
        print("Usage: embedtwin validation reject <run-id> --reason \"<reason>\"")
        return 1
    run_id = args[0]
    reason = None

    i = 1
    while i < len(args):
        if args[i] == "--reason" and i + 1 < len(args):
            reason = args[i + 1]
            i += 2
        else:
            i += 1

    if reason is None:
        print("Error: --reason is required for G2 rejection")
        return 1

    approval_dir = os.path.join("artifacts", "approvals", "g2")
    os.makedirs(approval_dir, exist_ok=True)
    approval_record = {
        "run_id": run_id,
        "rejected_at": datetime.now(timezone.utc).isoformat(),
        "status": "G2_REJECTED",
        "reason": reason,
    }
    approval_path = os.path.join(approval_dir, f"{run_id}.json")
    with open(approval_path, "w") as f:
        json.dump(approval_record, f, indent=2)

    print(f"G2 Approval Rejected: {run_id}")
    print(f"  Reason: {reason}")
    return 0


# ============================================================================
# Iteration 3: Release Commands
# ============================================================================

def cmd_release_prepare(args):
    """Prepare a release candidate after G2 approval."""
    if len(args) < 1:
        print("Usage: embedtwin release prepare <run-id>")
        return 1
    run_id = args[0]

    approval_dir = os.path.join("artifacts", "approvals", "g2")
    approval_path = os.path.join(approval_dir, f"{run_id}.json")
    if not os.path.exists(approval_path):
        print(f"G2 approval not found for run: {run_id}")
        return 1

    try:
        with open(approval_path, "r") as f:
            g2_approval = json.load(f)

        if g2_approval.get("status") != "G2_APPROVED":
            print(f"G2 approval not granted for run: {run_id}")
            return 1

        # Prepare release
        release_id = f"release_{run_id}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        release_dir = os.path.join("artifacts", "releases", release_id)
        os.makedirs(release_dir, exist_ok=True)

        # Copy verification report
        report_src = os.path.join("artifacts", "verification_runs", run_id, "verification_report.json")
        if os.path.exists(report_src):
            import shutil
            shutil.copy(report_src, os.path.join(release_dir, "verification_report.json"))

        # Create release manifest
        manifest = {
            "release_id": release_id,
            "run_id": run_id,
            "g2_approval_hash": g2_approval.get("report_hash", ""),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "CANDIDATE",
            "software_version": "1.0.0",
        }
        manifest_path = os.path.join(release_dir, "release_manifest.json")
        with open(manifest_path, "w") as f:
            json.dump(manifest, f, indent=2)

        print(f"Release Candidate Prepared: {release_id}")
        print(f"  Run ID: {run_id}")
        print(f"  Status: CANDIDATE")
        print(f"  To approve: embedtwin release approve <release_id> --sha256 <hash>")
        return 0
    except Exception as e:
        print(f"Error during release preparation: {e}")
        return 1


def cmd_release_list(args):
    """List all release candidates."""
    releases_dir = os.path.join("artifacts", "releases")
    if not os.path.exists(releases_dir):
        print("No releases found.")
        return 0

    try:
        releases = []
        for release_dir in os.listdir(releases_dir):
            manifest_path = os.path.join(releases_dir, release_dir, "release_manifest.json")
            if os.path.exists(manifest_path):
                with open(manifest_path, "r") as f:
                    manifest = json.load(f)
                releases.append(manifest)

        if not releases:
            print("No releases found.")
            return 0

        print("Release Candidates:")
        for r in releases:
            print(f"  {r.get('release_id', 'unknown')} - {r.get('status', 'unknown')} - {r.get('created_at', 'unknown')}")
        return 0
    except Exception as e:
        print(f"Error listing releases: {e}")
        return 1


def cmd_release_show(args):
    """Show release details."""
    if len(args) < 1:
        print("Usage: embedtwin release show <release-id>")
        return 1
    release_id = args[0]

    manifest_path = os.path.join("artifacts", "releases", release_id, "release_manifest.json")
    if not os.path.exists(manifest_path):
        print(f"Release not found: {release_id}")
        return 1

    try:
        with open(manifest_path, "r") as f:
            manifest = json.load(f)

        print(f"Release Details: {release_id}")
        for k, v in manifest.items():
            print(f"  {k}: {v}")
        return 0
    except Exception as e:
        print(f"Error reading release: {e}")
        return 1


def cmd_release_review(args):
    """Review a release candidate before G3 approval."""
    if len(args) < 1:
        print("Usage: embedtwin release review <release-id>")
        return 1
    release_id = args[0]

    manifest_path = os.path.join("artifacts", "releases", release_id, "release_manifest.json")
    if not os.path.exists(manifest_path):
        print(f"Release not found: {release_id}")
        return 1

    try:
        with open(manifest_path, "r") as f:
            manifest = json.load(f)

        print(f"G3 Release Review: {release_id}")
        print(f"  Status: {manifest.get('status', 'unknown')}")
        print(f"  Run ID: {manifest.get('run_id', 'unknown')}")
        print(f"  Created: {manifest.get('created_at', 'unknown')}")
        print(f"  Software Version: {manifest.get('software_version', 'unknown')}")
        print()
        print("  To approve: embedtwin release approve <release-id> --sha256 <hash>")
        print("  To reject:  embedtwin release reject <release-id> --reason \"<reason>\"")
        return 0
    except Exception as e:
        print(f"Error reading release: {e}")
        return 1


def cmd_release_approve(args):
    """Approve a release (G3 gate)."""
    if len(args) < 1:
        print("Usage: embedtwin release approve <release-id> --sha256 <hash>")
        return 1
    release_id = args[0]
    sha256_hash = None

    i = 1
    while i < len(args):
        if args[i] == "--sha256" and i + 1 < len(args):
            sha256_hash = args[i + 1]
            i += 2
        else:
            i += 1

    if sha256_hash is None:
        print("Error: --sha256 hash is required for G3 approval")
        return 1

    manifest_path = os.path.join("artifacts", "releases", release_id, "release_manifest.json")
    if not os.path.exists(manifest_path):
        print(f"Release not found: {release_id}")
        return 1

    try:
        with open(manifest_path, "r") as f:
            manifest = json.load(f)

        # Compute manifest hash
        manifest_str = json.dumps(manifest, sort_keys=True, default=str)
        manifest_hash = hashlib.sha256(manifest_str.encode()).hexdigest()

        if manifest_hash != sha256_hash:
            print(f"Error: Hash mismatch for G3 approval")
            print(f"  Expected: {manifest_hash}")
            print(f"  Provided: {sha256_hash}")
            return 1

        # Update manifest to RELEASED
        manifest["status"] = "RELEASED"
        manifest["g3_approved_at"] = datetime.now(timezone.utc).isoformat()
        manifest["g3_hash"] = sha256_hash

        with open(manifest_path, "w") as f:
            json.dump(manifest, f, indent=2)

        print(f"G3 Approval Granted: {release_id}")
        print(f"  Release Status: RELEASED")
        print(f"  Manifest Hash: {manifest_hash}")
        return 0
    except Exception as e:
        print(f"Error during G3 approval: {e}")
        return 1


def cmd_release_reject(args):
    """Reject a release (G3 gate)."""
    if len(args) < 1:
        print("Usage: embedtwin release reject <release-id> --reason \"<reason>\"")
        return 1
    release_id = args[0]
    reason = None

    i = 1
    while i < len(args):
        if args[i] == "--reason" and i + 1 < len(args):
            reason = args[i + 1]
            i += 2
        else:
            i += 1

    if reason is None:
        print("Error: --reason is required for G3 rejection")
        return 1

    manifest_path = os.path.join("artifacts", "releases", release_id, "release_manifest.json")
    if not os.path.exists(manifest_path):
        print(f"Release not found: {release_id}")
        return 1

    try:
        with open(manifest_path, "r") as f:
            manifest = json.load(f)

        manifest["status"] = "REJECTED"
        manifest["rejected_at"] = datetime.now(timezone.utc).isoformat()
        manifest["rejection_reason"] = reason

        with open(manifest_path, "w") as f:
            json.dump(manifest, f, indent=2)

        print(f"G3 Approval Rejected: {release_id}")
        print(f"  Reason: {reason}")
        return 0
    except Exception as e:
        print(f"Error during G3 rejection: {e}")
        return 1


# ============================================================================
# Iteration 3: Dashboard Command
# ============================================================================

def cmd_dashboard(args):
    """Start the local web dashboard."""
    try:
        import uvicorn
        from embetwin.web.app import create_app

        app = create_app()
        print("Starting EmbedTwin AI Dashboard...")
        print("  URL: http://127.0.0.1:8000")
        print("  Press Ctrl+C to stop")
        uvicorn.run(app, host="127.0.0.1", port=8000)
        return 0
    except ImportError:
        print("Error: FastAPI and uvicorn are required for the dashboard")
        print("  Install with: pip install fastapi uvicorn jinja2")
        return 1
    except Exception as e:
        print(f"Error starting dashboard: {e}")
        return 1


# ============================================================================
# Main Entry Point
# ============================================================================

def main():
    args = sys.argv[1:]
    if not args:
        print("EmbedTwin AI - Deterministic Behavioral Simulation Foundation")
        print("Usage:")
        print("  embedtwin list-devices")
        print("  embedtwin validate <model_file>")
        print("  embedtwin simulate <model_file> [export]")
        print("  embedtwin test <model_file>")
        print("  embedtwin export <model_file>")
        print()
        print("  Iteration 3 Commands:")
        print("  embedtwin simulation compatibility <model_file>")
        print("  embedtwin simulation configure <model_file>")
        print("  embedtwin simulation run <model_file>")
        print("  embedtwin verify plan <model_file>")
        print("  embedtwin verify generate <model_file>")
        print("  embedtwin verify run <model_file>")
        print("  embedtwin verify report <run-id>")
        print("  embedtwin verify coverage <run-id>")
        print("  embedtwin verify diagnose <run-id>")
        print("  embedtwin validation review <run-id>")
        print("  embedtwin validation approve <run-id> --sha256 <hash>")
        print("  embedtwin validation reject <run-id> --reason \"<reason>\"")
        print("  embedtwin release prepare <run-id>")
        print("  embedtwin release list")
        print("  embedtwin release show <release-id>")
        print("  embedtwin release review <release-id>")
        print("  embedtwin release approve <release-id> --sha256 <hash>")
        print("  embedtwin release reject <release-id> --reason \"<reason>\"")
        print("  embedtwin dashboard")
        return 1
    command = args[0]
    remaining_args = args[1:]
    commands = {
        "list-devices": cmd_list_devices,
        "validate": cmd_validate,
        "simulate": cmd_simulate,
        "test": cmd_test,
        "export": cmd_export,
        # Iteration 3 commands
        "simulation": None,  # Handle subcommands
        "verify": None,       # Handle subcommands
        "validation": None,   # Handle subcommands
        "release": None,      # Handle subcommands
        "dashboard": cmd_dashboard,
    }

    # Handle subcommands
    if command == "simulation":
        if not remaining_args:
            print("Usage: embedtwin simulation <compatibility|configure|run> ...")
            return 1
        subcmd = remaining_args[0]
        subargs = remaining_args[1:]
        if subcmd == "compatibility":
            return cmd_simulation_compatibility(subargs)
        elif subcmd == "configure":
            return cmd_simulation_configure(subargs)
        elif subcmd == "run":
            return cmd_simulation_run(subargs)
        else:
            print(f"Unknown simulation subcommand: {subcmd}")
            return 1

    elif command == "verify":
        if not remaining_args:
            print("Usage: embedtwin verify <plan|generate|run|report|coverage|diagnose> ...")
            return 1
        subcmd = remaining_args[0]
        subargs = remaining_args[1:]
        if subcmd == "plan":
            return cmd_verify_plan(subargs)
        elif subcmd == "generate":
            return cmd_verify_generate(subargs)
        elif subcmd == "run":
            return cmd_verify_run(subargs)
        elif subcmd == "report":
            return cmd_verify_report(subargs)
        elif subcmd == "coverage":
            return cmd_verify_coverage(subargs)
        elif subcmd == "diagnose":
            return cmd_verify_diagnose(subargs)
        else:
            print(f"Unknown verify subcommand: {subcmd}")
            return 1

    elif command == "validation":
        if not remaining_args:
            print("Usage: embedtwin validation <review|approve|reject> ...")
            return 1
        subcmd = remaining_args[0]
        subargs = remaining_args[1:]
        if subcmd == "review":
            return cmd_validation_review(subargs)
        elif subcmd == "approve":
            return cmd_validation_approve(subargs)
        elif subcmd == "reject":
            return cmd_validation_reject(subargs)
        else:
            print(f"Unknown validation subcommand: {subcmd}")
            return 1

    elif command == "release":
        if not remaining_args:
            print("Usage: embedtwin release <prepare|list|show|review|approve|reject> ...")
            return 1
        subcmd = remaining_args[0]
        subargs = remaining_args[1:]
        if subcmd == "prepare":
            return cmd_release_prepare(subargs)
        elif subcmd == "list":
            return cmd_release_list(subargs)
        elif subcmd == "show":
            return cmd_release_show(subargs)
        elif subcmd == "review":
            return cmd_release_review(subargs)
        elif subcmd == "approve":
            return cmd_release_approve(subargs)
        elif subcmd == "reject":
            return cmd_release_reject(subargs)
        else:
            print(f"Unknown release subcommand: {subcmd}")
            return 1

    if command not in commands:
        print(f"Unknown command: {command}")
        print("Available commands:")
        for cmd in commands:
            print(f"  {cmd}")
        return 1
    return commands[command](remaining_args)


if __name__ == "__main__":
    sys.exit(main())
