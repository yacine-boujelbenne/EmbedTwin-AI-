# EmbedTwin AI

## Deterministic Behavioral Simulation Foundation for Embedded Systems

### [Usage Guide](#usage) | [Installation](#installation) | [Quick Start](#quick-start) | [Commands](#commands) | [Testing](#testing) | [License](#license)

---

## Installation

```bash
# Clone the repository
git clone https://github.com/your-org/embetwin-ai.git
cd embetwin-ai

# Install dependencies
python3 -m pip install -e .

# Or install with dependencies
pip install pydantic hypothesis pytest pyyaml
```

## Quick Start

```bash
# List available devices
embedtwin list-devices

# Validate a model file (JSON or YAML)
embedtwin validate model.json
embedtwin validate model.yaml

# Run a simulation
embedtwin simulate model.json
embedtwin simulate model.json export  # also export traces

# Test simulation against device oracles
embedtwin test model.json

# Export model and traces
embedtwin export model.json
```

## Available Commands

### `embedtwin list-devices`
List available virtual devices:
```
Available devices:
  thermal_controller - Thermal controller with hysteresis
  sensor_interface - Sensor with asynchronous conversion
```

### `embedtwin validate <model_file>`
Validate a behavioral IR model file (JSON or YAML format).

```bash
embedtwin validate my_model.json
# Output: Model 'Model Name' (ID: my_model) is valid
#         Version: 1.0.0
#         Initial state: S0
#         Inputs: 2
#         Outputs: 1
#         Variables: 0
#         States: 3
#         Transitions: 2
#         Timers: 0
```

### `embedtwin simulate <model_file> [export]`
Run a deterministic simulation.

```bash
embedtwin simulate my_model.json
# Output:
#   Status: SimulationStatus.TERMINATED
#   Virtual time: 0.0
#   Trace entries: 3
#   Final state: S1
```

With `export` flag:
```bash
embedtwin simulate my_model.json export
# Output: Model exported to: my_model_export
#         Trace entries: 3
```

### `embedtwin test <model_file>`
Test simulation against device oracles.

```bash
embedtwin test my_model.json
# Output includes device type, simulation success, and oracle matches/mismatches
```

### `embedtwin export <model_file>`
Export model and trace data to a directory.

```bash
embedtwin export my_model.json
# Output: Model exported to: my_model_export
#         Model: Test Model
#         Trace entries: 3
```

## Model Format

### YAML Format (Recommended)
```yaml
system_id: my_model
name: My Model
initial_state: S0
inputs:
  sensor:
    name: sensor
    data_type: FLOAT
    initial_value: 25.0
outputs:
  result:
    name: result
    data_type: BOOL
    initial_value: False
states:
  S0:
    name: S0
  S1:
    name: S1
transitions:
  t1:
    source_state: S0
    target_state: S1
    guard_condition: sensor >= 30.0
    priority: NORMAL
    actions: []
execution_configuration:
  max_events: 1000
```

### JSON Format
```json
{
  "system_id": "my_model",
  "name": "My Model",
  "initial_state": "S0",
  "inputs": {
    "sensor": {
      "name": "sensor",
      "data_type": "FLOAT",
      "initial_value": 25.0
    }
  },
  "outputs": {
    "result": {
      "name": "result",
      "data_type": "BOOL",
      "initial_value": false
    }
  },
  "states": {
    "S0": {"name": "S0"},
    "S1": {"name": "S1"}
  },
  "transitions": {
    "t1": {
      "source_state": "S0",
      "target_state": "S1",
      "guard_condition": "sensor >= 30.0",
      "priority": "NORMAL",
      "actions": []
    }
  },
  "execution_configuration": {
    "max_events": 1000
  }
}
```

## Architecture

EmbedTwin AI consists of four main components:

1. **Behavioral IR** - Pydantic models defining the system state, inputs, outputs, variables, states, transitions, and timers
2. **Expression Engine** - Safe AST-based interpreter (no eval/exec)
3. **Simulation Engine** - Deterministic discrete-event simulation with priority queue scheduler
4. **Virtual Devices** - Thermal controller (hysteresis) and sensor interface (async conversion)

## Philosophy

- **Deterministic**: Same model + same inputs = same trace
- **Secure**: AST-based expression parsing, no eval/exec
- **Testable**: 62 tests (45 unit + 3 integration + 7 property + 7 security)
- **No AI dependencies**: No cloud APIs, no AI models, no paid services
- **Embedded-focused**: Designed for embedded systems simulation

## License

This project is licensed under the MIT License - see the LICENSE file for details.
