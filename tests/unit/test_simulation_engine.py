from __future__ import annotations

import pytest
from embetwin.core.models import SystemModel, InputSignal, OutputSignal, InternalVariable, State, Transition, Timer
from embetwin.core.types import DataType, Priority
from embetwin.simulation.engine import SimulationEngine
from embetwin.core.types import SimulationConfig
from embetwin.core.types import SimulationConfig


class TestSimulationEngine:
    def test_simple_deterministic_run(self):
        model = SystemModel(
            system_id="test_001",
            name="Test Model",
            initial_state="S0",
            inputs={"x": InputSignal(name="x", data_type=DataType.FLOAT, initial_value=1.0)},
            outputs={"y": OutputSignal(name="y", data_type=DataType.BOOL, initial_value=False)},
            states={"S0": State(name="S0"), "S1": State(name="S1")},
            transitions={
                "t1": Transition(source_state="S0", target_state="S1", guard_condition="x >= 1.0", priority=Priority.NORMAL, actions=[]),
            },
            execution_configuration={"max_events": 10},
        )
        engine = SimulationEngine(model)
        traces = engine.run()
        assert engine.status.name == "TERMINATED"
        assert len(traces) > 0

    def test_deterministic_same_input_same_trace(self):
        model = SystemModel(
            system_id="test_002",
            name="Deterministic Test",
            initial_state="S0",
            inputs={"x": InputSignal(name="x", data_type=DataType.FLOAT, initial_value=5.0)},
            states={"S0": State(name="S0")},
            transitions={},
            execution_configuration={"max_events": 10},
        )
        engine1 = SimulationEngine(model)
        traces1 = engine1.run()
        engine2 = SimulationEngine(model)
        traces2 = engine2.run()
        assert traces1 == traces2

    def test_max_events_termination(self):
        model = SystemModel(
            system_id="test_003",
            name="Max Events Test",
            initial_state="S0",
            inputs={"x": InputSignal(name="x", data_type=DataType.FLOAT, initial_value=0.0)},
            states={"S0": State(name="S0")},
            transitions={},
            execution_configuration={"max_events": 3},
        )
        engine = SimulationEngine(model)
        traces = engine.run()
        assert engine.status.name == "TERMINATED"
        assert len(traces) <= 3

    def test_max_time_termination(self):
        model = SystemModel(
            system_id="test_004",
            name="Max Time Test",
            initial_state="S0",
            inputs={"x": InputSignal(name="x", data_type=DataType.FLOAT, initial_value=0.0)},
            states={"S0": State(name="S0")},
            transitions={},
            execution_configuration={"max_time": 0.5},
        )
        engine = SimulationEngine(model)
        traces = engine.run()
        assert engine.status.name == "TERMINATED"

    def test_trace_has_required_fields(self):
        model = SystemModel(
            system_id="test_005",
            name="Trace Test",
            initial_state="S0",
            inputs={"x": InputSignal(name="x", data_type=DataType.FLOAT, initial_value=1.0)},
            outputs={"y": OutputSignal(name="y", data_type=DataType.BOOL, initial_value=False)},
            states={"S0": State(name="S0"), "S1": State(name="S1")},
            transitions={
                "t1": Transition(source_state="S0", target_state="S1", guard_condition="x >= 1.0", priority=Priority.NORMAL, actions=[]),
            },
            execution_configuration={"max_events": 10},
        )
        engine = SimulationEngine(model)
        traces = engine.run()
        first_trace = traces[0]
        assert hasattr(first_trace, 'time')
        assert hasattr(first_trace, 'event')
        assert hasattr(first_trace, 'state')
        assert hasattr(first_trace, 'inputs')
        assert hasattr(first_trace, 'outputs')
        assert hasattr(first_trace, 'variables')