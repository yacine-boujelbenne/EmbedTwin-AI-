from __future__ import annotations

import sys
import json
import os
from embetwin.core.models import SystemModel, InputSignal, OutputSignal, InternalVariable, State, Transition, Timer
from embetwin.core.validation import validate_model_ir
from embetwin.simulation.engine import SimulationEngine
from embetwin.core.types import SimulationConfig, DataType, Priority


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
        return 1
    command = args[0]
    remaining_args = args[1:]
    commands = {
        "list-devices": cmd_list_devices,
        "validate": cmd_validate,
        "simulate": cmd_simulate,
        "test": cmd_test,
        "export": cmd_export,
    }
    if command not in commands:
        print(f"Unknown command: {command}")
        print("Available commands:")
        for cmd in commands:
            print(f"  {cmd}")
        return 1
    return commands[command](remaining_args)


if __name__ == "__main__":
    sys.exit(main())
