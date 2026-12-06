"""Property-based tests for the EmbedTwin AI simulation framework.

Uses hypothesis to test invariants and properties of the simulation
engine, expression engine, and model validation.
"""
from __future__ import annotations

import json
from hypothesis import given, strategies as st, assume, settings
from embetwin.core.models import SystemModel, InputSignal, OutputSignal, State, Transition
from embetwin.core.types import DataType, Priority, SimulationConfig
from embetwin.simulation.engine import SimulationEngine


# Strategy for valid DataType values - only generate compatible initial values
def data_type_strategy():
    """Strategy that generates DataType values with compatible initial values."""
    return st.one_of(
        st.just(DataType.INT),
        st.just(DataType.FLOAT),
        st.just(DataType.BOOL),
    )


# Strategy for valid priority values
priority_values = st.sampled_from([Priority.CRITICAL, Priority.HIGH, Priority.NORMAL, Priority.LOW])


@given(
    data_type=data_type_strategy(),
    priority=priority_values,
    max_events=st.integers(min_value=1, max_value=100),
    max_time=st.floats(min_value=0.1, max_value=10.0),
)
@settings(max_examples=50, deadline=10000)
def test_deterministic_execution(data_type, priority, max_events, max_time):
    """Property: Same model + same inputs = same trace (deterministic)."""
    # Determine initial value based on data type
    if data_type == DataType.INT:
        init_val = 42
    elif data_type == DataType.FLOAT:
        init_val = 1.0
    else:  # BOOL
        init_val = True
    
    data = {
        "system_id": "prop_test",
        "name": "Property Based Test",
        "initial_state": "S0",
        "inputs": {
            "x": {
                "name": "x",
                "data_type": data_type,
                "initial_value": init_val
            }
        },
        "outputs": {
            "y": {
                "name": "y",
                "data_type": DataType.BOOL,
                "initial_value": False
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
                "guard_condition": "x >= 1.0",
                "priority": priority,
                "actions": []
            }
        },
        "execution_configuration": {
            "max_events": max_events,
            "max_time": max_time
        }
    }
    
    model = SystemModel(**data)
    engine = SimulationEngine(model)
    traces1 = engine.run()
    
    # Run again with same model
    engine2 = SimulationEngine(model)
    traces2 = engine2.run()
    
    # Traces should be identical (compare by content, not identity)
    assert len(traces1) == len(traces2), \
        f"Deterministic failure: different number of traces"
    for t1, t2 in zip(traces1, traces2):
        assert t1.to_dict() == t2.to_dict(), \
            f"Trace content differs: {t1.to_dict()} != {t2.to_dict()}"


@given(
    max_events=st.integers(min_value=1, max_value=50),
)
@settings(max_examples=20, deadline=10000)
def test_scheduler_monotonicity(max_events):
    """Property: Event heap should maintain monotonic time ordering.
    
    Events with earlier times should be processed before events with later times.
    At the same time, events should be processed in FIFO order (stable).
    """
    # Create a model with both S0 and S1 states
    data = {
        "system_id": "sched_test",
        "name": "Scheduler Test",
        "initial_state": "S0",
        "inputs": {
            "x": {
                "name": "x",
                "data_type": DataType.FLOAT,
                "initial_value": 0.0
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
                "guard_condition": "x >= 1.0",
                "priority": Priority.NORMAL,
                "actions": []
            }
        },
        "execution_configuration": {
            "max_events": max_events
        }
    }
    
    model = SystemModel(**data)
    engine = SimulationEngine(model)
    traces = engine.run()
    
    # All trace times should be non-decreasing (monotonic)
    for i in range(1, len(traces)):
        assert traces[i].time >= traces[i-1].time, \
            f"Scheduler monotonicity failure: trace[{i}].time={traces[i].time} < trace[{i-1}].time={traces[i-1].time}"


@given(
    max_events=st.integers(min_value=1, max_value=50),
)
@settings(max_examples=20, deadline=10000)
def test_max_events_termination(max_events):
    """Property: Simulation should terminate when max_events is reached."""
    data = {
        "system_id": "termination_test",
        "name": "Termination Test",
        "initial_state": "S0",
        "inputs": {
            "x": {
                "name": "x",
                "data_type": DataType.FLOAT,
                "initial_value": 5.0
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
                "guard_condition": "x >= 1.0",
                "priority": Priority.NORMAL,
                "actions": []
            }
        },
        "execution_configuration": {
            "max_events": max_events
        }
    }
    
    model = SystemModel(**data)
    engine = SimulationEngine(model)
    traces = engine.run()
    
    # Simulation should be terminated
    assert engine.status.name == "TERMINATED", \
        f"Max events termination failure: engine.status={engine.status}"
    
    # Trace count should not exceed max_events
    assert len(traces) <= max_events, \
        f"Max events count failure: {len(traces)} traces > {max_events} max_events"


@given(
    max_time=st.floats(min_value=0.1, max_value=5.0),
)
@settings(max_examples=20, deadline=10000)
def test_max_time_termination(max_time):
    """Property: Simulation should terminate when max_time is reached."""
    data = {
        "system_id": "time_test",
        "name": "Time Test",
        "initial_state": "S0",
        "inputs": {
            "x": {
                "name": "x",
                "data_type": DataType.FLOAT,
                "initial_value": 0.0
            }
        },
        "states": {
            "S0": {"name": "S0"},
        },
        "transitions": {},
        "execution_configuration": {
            "max_time": max_time
        }
    }
    
    model = SystemModel(**data)
    engine = SimulationEngine(model)
    traces = engine.run()
    
    # Simulation should be terminated
    assert engine.status.name == "TERMINATED", \
        f"Max time termination failure: engine.status={engine.status}"


@given(
    data_type=data_type_strategy(),
)
@settings(max_examples=30, deadline=10000)
def test_input_signal_creation(data_type):
    """Property: InputSignal can be created with various data types."""
    if data_type == DataType.INT:
        initial_value = 42
    elif data_type == DataType.FLOAT:
        initial_value = 3.14
    else:  # BOOL
        initial_value = True
    
    signal = InputSignal(
        name="test_signal",
        data_type=data_type,
        initial_value=initial_value
    )
    
    assert signal.name == "test_signal"
    assert signal.data_type == data_type
    assert signal.initial_value == initial_value


@given(
    priority=st.sampled_from([Priority.CRITICAL, Priority.HIGH, Priority.NORMAL, Priority.LOW]),
)
@settings(max_examples=20, deadline=10000)
def test_transition_priority(priority):
    """Property: Transition priority should be preserved correctly."""
    from embetwin.core.models import Transition
    
    transition = Transition(
        source_state="S0",
        target_state="S1",
        guard_condition="True",
        priority=priority,
        actions=[]
    )
    
    assert transition.priority == priority


def test_model_clone_invariance():
    """Property: Creating two identical models should produce identical results."""
    data = {
        "system_id": "clone_test",
        "name": "Clone Test",
        "initial_state": "S0",
        "inputs": {
            "x": {
                "name": "x",
                "data_type": DataType.FLOAT,
                "initial_value": 2.5
            }
        },
        "outputs": {
            "y": {
                "name": "y",
                "data_type": DataType.BOOL,
                "initial_value": False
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
                "guard_condition": "x > 2.0",
                "priority": Priority.NORMAL,
                "actions": []
            }
        },
        "execution_configuration": {
            "max_events": 10
        }
    }
    
    model1 = SystemModel(**data)
    model2 = SystemModel(**data)
    
    # Models should be equal
    assert model1.system_id == model2.system_id
    assert model1.name == model2.name
    assert model1.initial_state == model2.initial_state
    assert model1.inputs == model2.inputs
    assert model1.outputs == model2.outputs
    assert model1.states == model2.states
    assert model1.transitions == model2.transitions


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
