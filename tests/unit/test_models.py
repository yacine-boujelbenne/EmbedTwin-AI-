from __future__ import annotations

import pytest
from embetwin.core.models import SystemModel, InputSignal, OutputSignal, InternalVariable, State, Transition, Timer
from embetwin.core.types import DataType, Priority


class TestInputSignal:
    def test_basic_creation(self):
        signal = InputSignal(name="test", data_type=DataType.FLOAT, initial_value=25.0)
        assert signal.name == "test"
        assert signal.data_type == DataType.FLOAT
        assert signal.initial_value == 25.0

    def test_int_data_type(self):
        signal = InputSignal(name="count", data_type=DataType.INT, initial_value=0)
        assert signal.data_type == DataType.INT

    def test_bool_data_type(self):
        signal = InputSignal(name="enabled", data_type=DataType.BOOL, initial_value=False)
        assert signal.data_type == DataType.BOOL


class TestOutputSignal:
    def test_basic_creation(self):
        signal = OutputSignal(name="led", data_type=DataType.BOOL, initial_value=False)
        assert signal.name == "led"
        assert signal.data_type == DataType.BOOL
        assert signal.initial_value == False

    def test_int_data_type(self):
        signal = OutputSignal(name="value", data_type=DataType.INT, initial_value=0)
        assert signal.data_type == DataType.INT


class TestInternalVariable:
    def test_basic_creation(self):
        var = InternalVariable(name="counter", data_type=DataType.INT, initial_value=0)
        assert var.name == "counter"
        assert var.data_type == DataType.INT
        assert var.initial_value == 0

    def test_bounds_validation(self):
        var = InternalVariable(
            name="temp", data_type=DataType.FLOAT, initial_value=25.0,
            bounds_minimum=-50.0, bounds_maximum=100.0
        )
        assert var.validate_value(25.0) is True
        assert var.validate_value(-60.0) is False
        assert var.validate_value(120.0) is False

    def test_without_bounds(self):
        var = InternalVariable(name="counter", data_type=DataType.INT, initial_value=0)
        assert var.validate_value(0) is True


class TestState:
    def test_basic_creation(self):
        state = State(name="IDLE", entry_actions=["action1"], exit_actions=["action2"])
        assert state.name == "IDLE"
        assert state.entry_actions == ["action1"]
        assert state.exit_actions == ["action2"]


class TestTransition:
    def test_basic_creation(self):
        transition = Transition(
            source_state="S0", target_state="S1",
            guard_condition="x > 0", priority=Priority.HIGH,
            actions=["set_output(led, true)"]
        )
        assert transition.source_state == "S0"
        assert transition.target_state == "S1"
        assert transition.guard_condition == "x > 0"
        assert transition.priority == Priority.HIGH
        assert transition.actions == ["set_output(led, true)"]


class TestTimer:
    def test_basic_creation(self):
        timer = Timer(name="my_timer", duration=5.0, active=True, expiration_event="timeout")
        assert timer.name == "my_timer"
        assert timer.duration == 5.0
        assert timer.active is True

    def test_invalid_duration(self):
        with pytest.raises(ValueError):
            Timer(name="bad_timer", duration=0, active=True, expiration_event="timeout")

    def test_negative_duration(self):
        with pytest.raises(ValueError):
            Timer(name="bad_timer", duration=-1.0, active=True, expiration_event="timeout")


class TestSystemModel:
    def test_basic_creation(self):
        model = SystemModel(
            system_id="test_001",
            name="Test Model",
            initial_state="S0",
            inputs={"x": InputSignal(name="x", data_type=DataType.FLOAT, initial_value=25.0)},
            outputs={"y": OutputSignal(name="y", data_type=DataType.BOOL, initial_value=False)},
            variables={"counter": InternalVariable(name="counter", data_type=DataType.INT, initial_value=0)},
            states={"S0": State(name="S0"), "S1": State(name="S1")},
            transitions={"t1": Transition(source_state="S0", target_state="S1")},
        )
        assert model.system_id == "test_001"
        assert model.name == "Test Model"
        assert model.initial_state == "S0"

    def test_duplicate_identifiers(self):
        with pytest.raises(ValueError, match="Duplicate signal/variable identifiers"):
            SystemModel(
                system_id="test_001",
                name="Test Model",
                initial_state="S0",
                inputs={"x": InputSignal(name="x", data_type=DataType.FLOAT, initial_value=25.0)},
                outputs={"y": OutputSignal(name="y", data_type=DataType.BOOL, initial_value=False)},
                variables={"x": InternalVariable(name="x", data_type=DataType.FLOAT, initial_value=25.0)},
                states={"S0": State(name="S0"), "S1": State(name="S1")},
                transitions={"t1": Transition(source_state="S0", target_state="S1")},
            )

    def test_invalid_initial_state(self):
        with pytest.raises(ValueError, match="Initial state 'S99' not defined in states"):
            SystemModel(
                system_id="test_001",
                name="Test Model",
                initial_state="S99",
                inputs={"x": InputSignal(name="x", data_type=DataType.FLOAT, initial_value=25.0)},
                outputs={"y": OutputSignal(name="y", data_type=DataType.BOOL, initial_value=False)},
                states={"S0": State(name="S0")},
                transitions={"t1": Transition(source_state="S0", target_state="S1")},
            )

    def test_transition_invalid_source(self):
        with pytest.raises(ValueError, match="source state 'S99' not defined"):
            SystemModel(
                system_id="test_001",
                name="Test Model",
                initial_state="S0",
                inputs={"x": InputSignal(name="x", data_type=DataType.FLOAT, initial_value=25.0)},
                outputs={"y": OutputSignal(name="y", data_type=DataType.BOOL, initial_value=False)},
                states={"S0": State(name="S0")},
                transitions={"t1": Transition(source_state="S99", target_state="S1")},
            )

    def test_transition_invalid_target(self):
        with pytest.raises(ValueError, match="target state 'S99' not defined"):
            SystemModel(
                system_id="test_001",
                name="Test Model",
                initial_state="S0",
                inputs={"x": InputSignal(name="x", data_type=DataType.FLOAT, initial_value=25.0)},
                outputs={"y": OutputSignal(name="y", data_type=DataType.BOOL, initial_value=False)},
                states={"S0": State(name="S0"), "S1": State(name="S1")},
                transitions={"t1": Transition(source_state="S0", target_state="S99")},
            )

    def test_invalid_timer_duration(self):
        with pytest.raises(ValueError, match="duration must be positive"):
            SystemModel(
                system_id="test_001",
                name="Test Model",
                initial_state="S0",
                inputs={"x": InputSignal(name="x", data_type=DataType.FLOAT, initial_value=25.0)},
                outputs={"y": OutputSignal(name="y", data_type=DataType.BOOL, initial_value=False)},
                states={"S0": State(name="S0"), "S1": State(name="S1")},
                transitions={"t1": Transition(source_state="S0", target_state="S1")},
                timers={"t1": Timer(name="t1", duration=0, active=True, expiration_event="timeout")},
            )

    def test_int_initial_value(self):
        model = SystemModel(
            system_id="test_001",
            name="Test Model",
            initial_state="S0",
            inputs={"x": InputSignal(name="x", data_type=DataType.INT, initial_value=42)},
            outputs={"y": OutputSignal(name="y", data_type=DataType.INT, initial_value=0)},
            variables={"counter": InternalVariable(name="counter", data_type=DataType.INT, initial_value=0)},
            states={"S0": State(name="S0"), "S1": State(name="S1")},
            transitions={"t1": Transition(source_state="S0", target_state="S1")},
        )
        assert model.inputs["x"].initial_value == 42

    def test_bool_initial_value(self):
        model = SystemModel(
            system_id="test_001",
            name="Test Model",
            initial_state="S0",
            inputs={"en": InputSignal(name="en", data_type=DataType.BOOL, initial_value=True)},
            outputs={"y": OutputSignal(name="y", data_type=DataType.BOOL, initial_value=False)},
            states={"S0": State(name="S0"), "S1": State(name="S1")},
            transitions={"t1": Transition(source_state="S0", target_state="S1")},
        )
        assert model.inputs["en"].initial_value is True