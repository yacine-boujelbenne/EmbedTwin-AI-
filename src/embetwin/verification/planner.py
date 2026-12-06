"""
Verification Framework - Planner

Creates structured verification plans from approved behavioral models.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set
from datetime import datetime, timezone

from embetwin.core.models import SystemModel, State, Transition, Timer, InputSignal, OutputSignal, InternalVariable
from embetwin.verification.scenario_models import (
    VerificationPlan,
    VerificationRequirement,
    TestScenario,
    ExpectedAssertion,
    OracleType,
    Criticality,
    AssertionType,
    TestResultStatus,
)


class VerificationPlanner:
    """
    Creates structured verification plans from approved behavioral models.

    Identifies required behaviors, inputs, outputs, state transitions,
    boundary conditions, timing requirements, reset behavior, error
    conditions, known assumptions, and unverified requirements.
    """

    def __init__(self, model: SystemModel):
        self.model = model
        self._requirement_counter = 0
        self._scenario_counter = 0

    def _next_requirement_id(self) -> str:
        self._requirement_counter += 1
        return f"REQ_{self._requirement_counter:04d}"

    def _next_scenario_id(self) -> str:
        self._scenario_counter += 1
        return f"SCEN_{self._scenario_counter:04d}"

    def create_plan(self, plan_id: Optional[str] = None) -> VerificationPlan:
        """Create a complete verification plan from the model."""
        if plan_id is None:
            plan_id = f"plan_{self.model.system_id}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"

        plan = VerificationPlan(
            plan_id=plan_id,
            model_id=self.model.system_id,
            model_version=self.model.version,
        )

        # Identify requirements from model elements
        self._add_input_requirements(plan)
        self._add_output_requirements(plan)
        self._add_state_requirements(plan)
        self._add_transition_requirements(plan)
        self._add_timer_requirements(plan)
        self._add_reset_requirements(plan)
        self._add_error_requirements(plan)

        # Generate scenarios from requirements
        self._generate_nominal_scenarios(plan)
        self._generate_boundary_scenarios(plan)
        self._generate_state_machine_scenarios(plan)
        self._generate_temporal_scenarios(plan)
        self._generate_input_validation_scenarios(plan)
        self._generate_error_recovery_scenarios(plan)
        self._generate_long_sequence_scenarios(plan)

        return plan

    # ------------------------------------------------------------------
    # Requirement Identification
    # ------------------------------------------------------------------

    def _add_input_requirements(self, plan: VerificationPlan) -> None:
        for name, signal in self.model.inputs.items():
            req = VerificationRequirement(
                requirement_id=self._next_requirement_id(),
                description=f"Input signal '{name}' accepts initial value of type {signal.data_type.name}",
                source_document="model_definition",
                evidence_ids=[f"input:{name}"],
            )
            plan.add_requirement(req)

    def _add_output_requirements(self, plan: VerificationPlan) -> None:
        for name, signal in self.model.outputs.items():
            req = VerificationRequirement(
                requirement_id=self._next_requirement_id(),
                description=f"Output signal '{name}' produces value of type {signal.data_type.name}",
                source_document="model_definition",
                evidence_ids=[f"output:{name}"],
            )
            plan.add_requirement(req)

    def _add_state_requirements(self, plan: VerificationPlan) -> None:
        for name, state in self.model.states.items():
            req = VerificationRequirement(
                requirement_id=self._next_requirement_id(),
                description=f"State '{name}' is reachable and has correct entry/exit behavior",
                source_document="model_definition",
                evidence_ids=[f"state:{name}"],
            )
            plan.add_requirement(req)

    def _add_transition_requirements(self, plan: VerificationPlan) -> None:
        for name, transition in self.model.transitions.items():
            req = VerificationRequirement(
                requirement_id=self._next_requirement_id(),
                description=f"Transition '{name}' from '{transition.source_state}' to '{transition.target_state}' fires when guard is satisfied",
                source_document="model_definition",
                evidence_ids=[f"transition:{name}"],
            )
            plan.add_requirement(req)

    def _add_timer_requirements(self, plan: VerificationPlan) -> None:
        for name, timer in self.model.timers.items():
            req = VerificationRequirement(
                requirement_id=self._next_requirement_id(),
                description=f"Timer '{name}' expires after {timer.duration} time units",
                source_document="model_definition",
                evidence_ids=[f"timer:{name}"],
            )
            plan.add_requirement(req)

    def _add_reset_requirements(self, plan: VerificationPlan) -> None:
        req = VerificationRequirement(
            requirement_id=self._next_requirement_id(),
            description="System resets to initial state when reset input is asserted",
            source_document="model_definition",
            evidence_ids=["input:reset"],
        )
        plan.add_requirement(req)

    def _add_error_requirements(self, plan: VerificationPlan) -> None:
        # Check for ERROR state
        if "ERROR" in self.model.states:
            req = VerificationRequirement(
                requirement_id=self._next_requirement_id(),
                description="System transitions to ERROR state on invalid conditions",
                source_document="model_definition",
                evidence_ids=["state:ERROR"],
            )
            plan.add_requirement(req)

    # ------------------------------------------------------------------
    # Scenario Generation
    # ------------------------------------------------------------------

    def _generate_nominal_scenarios(self, plan: VerificationPlan) -> None:
        """Generate nominal behavior scenarios."""
        scenario = TestScenario(
            scenario_id=self._next_scenario_id(),
            name="nominal_startup",
            description="System starts in initial state and remains stable",
            model_id=self.model.system_id,
            initial_inputs=dict(
                (k, v.initial_value) for k, v in self.model.inputs.items()
            ),
            initial_variables=dict(
                (k, v.initial_value) for k, v in self.model.variables.items()
            ),
            input_events=[],
            simulation_duration=10.0,
            category="nominal",
            priority=Criticality.CRITICAL,
            tags=["nominal", "startup"],
        )

        # Add assertions for initial state
        assertion = ExpectedAssertion(
            assertion_id=f"assert_{self._scenario_id_counter()}",
            assertion_type=AssertionType.STATE_EQUALS,
            target=self.model.initial_state,
            expected_condition=f"System is in initial state '{self.model.initial_state}'",
            expected_value=self.model.initial_state,
            oracle_type=OracleType.REQUIREMENT_ORACLE,
            criticality=Criticality.CRITICAL,
            description="System starts in configured initial state",
        )
        scenario.expected_assertions.append(assertion)
        plan.add_scenario(scenario)

        # Nominal operation scenario
        scenario2 = TestScenario(
            scenario_id=self._next_scenario_id(),
            name="nominal_operation",
            description="System operates normally with typical input values",
            model_id=self.model.system_id,
            initial_inputs=dict(
                (k, v.initial_value) for k, v in self.model.inputs.items()
            ),
            initial_variables=dict(
                (k, v.initial_value) for k, v in self.model.variables.items()
            ),
            input_events=[],
            simulation_duration=20.0,
            category="nominal",
            priority=Criticality.HIGH,
            tags=["nominal", "operation"],
        )
        plan.add_scenario(scenario2)

    def _generate_boundary_scenarios(self, plan: VerificationPlan) -> None:
        """Generate boundary testing scenarios for numerical conditions."""
        for name, signal in self.model.inputs.items():
            if signal.data_type.name in ("FLOAT", "INT"):
                # Below minimum
                if signal.minimum_value is not None:
                    boundary_val = signal.minimum_value - 1 if signal.data_type.name == "INT" else signal.minimum_value - 0.01
                    scenario = TestScenario(
                        scenario_id=self._next_scenario_id(),
                        name=f"boundary_{name}_below_min",
                        description=f"Input '{name}' below minimum value",
                        model_id=self.model.system_id,
                        initial_inputs={name: boundary_val},
                        initial_variables=dict(
                            (k, v.initial_value) for k, v in self.model.variables.items()
                        ),
                        input_events=[],
                        simulation_duration=5.0,
                        category="boundary",
                        priority=Criticality.HIGH,
                        tags=["boundary", "below_min", name],
                    )
                    assertion = ExpectedAssertion(
                        assertion_id=f"assert_{self._scenario_id_counter()}",
                        assertion_type=AssertionType.OUTPUT_IN_RANGE,
                        target=name,
                        expected_condition=f"System handles input below minimum gracefully",
                        expected_value=None,
                        oracle_type=OracleType.REQUIREMENT_ORACLE,
                        criticality=Criticality.HIGH,
                        description="System does not crash on below-minimum input",
                    )
                    scenario.expected_assertions.append(assertion)
                    plan.add_scenario(scenario)

                # At minimum
                scenario = TestScenario(
                    scenario_id=self._next_scenario_id(),
                    name=f"boundary_{name}_at_min",
                    description=f"Input '{name}' at minimum value",
                    model_id=self.model.system_id,
                    initial_inputs={name: signal.minimum_value},
                    initial_variables=dict(
                        (k, v.initial_value) for k, v in self.model.variables.items()
                    ),
                    input_events=[],
                    simulation_duration=5.0,
                    category="boundary",
                    priority=Criticality.HIGH,
                    tags=["boundary", "at_min", name],
                )
                assertion = ExpectedAssertion(
                    assertion_id=f"assert_{self._scenario_id_counter()}",
                    assertion_type=AssertionType.OUTPUT_IN_RANGE,
                    target=name,
                    expected_condition=f"System accepts input at minimum value",
                    expected_value=signal.minimum_value,
                    oracle_type=OracleType.REQUIREMENT_ORACLE,
                    criticality=Criticality.HIGH,
                    description="System accepts input at minimum boundary",
                )
                scenario.expected_assertions.append(assertion)
                plan.add_scenario(scenario)

                # Above maximum
                if signal.maximum_value is not None:
                    boundary_val = signal.maximum_value + 1 if signal.data_type.name == "INT" else signal.maximum_value + 0.01
                    scenario = TestScenario(
                        scenario_id=self._next_scenario_id(),
                        name=f"boundary_{name}_above_max",
                        description=f"Input '{name}' above maximum value",
                        model_id=self.model.system_id,
                        initial_inputs={name: boundary_val},
                        initial_variables=dict(
                            (k, v.initial_value) for k, v in self.model.variables.items()
                        ),
                        input_events=[],
                        simulation_duration=5.0,
                        category="boundary",
                        priority=Criticality.HIGH,
                        tags=["boundary", "above_max", name],
                    )
                    assertion = ExpectedAssertion(
                        assertion_id=f"assert_{self._scenario_id_counter()}",
                        assertion_type=AssertionType.OUTPUT_IN_RANGE,
                        target=name,
                        expected_condition=f"System handles input above maximum gracefully",
                        expected_value=None,
                        oracle_type=OracleType.REQUIREMENT_ORACLE,
                        criticality=Criticality.HIGH,
                        description="System does not crash on above-maximum input",
                    )
                    scenario.expected_assertions.append(assertion)
                    plan.add_scenario(scenario)

    def _generate_state_machine_scenarios(self, plan: VerificationPlan) -> None:
        """Generate state-machine testing scenarios."""
        # State coverage for each state
        for state_name in self.model.states:
            scenario = TestScenario(
                scenario_id=self._next_scenario_id(),
                name=f"state_coverage_{state_name}",
                description=f"Verify state '{state_name}' is reachable",
                model_id=self.model.system_id,
                initial_inputs=dict(
                    (k, v.initial_value) for k, v in self.model.inputs.items()
                ),
                initial_variables=dict(
                    (k, v.initial_value) for k, v in self.model.variables.items()
                ),
                input_events=[],
                simulation_duration=10.0,
                category="state_machine",
                priority=Criticality.HIGH,
                tags=["state_coverage", state_name],
            )
            assertion = ExpectedAssertion(
                assertion_id=f"assert_{self._scenario_id_counter()}",
                assertion_type=AssertionType.STATE_EQUALS,
                target=state_name,
                expected_condition=f"State '{state_name}' is reached during execution",
                expected_value=state_name,
                oracle_type=OracleType.REQUIREMENT_ORACLE,
                criticality=Criticality.HIGH,
                description=f"State '{state_name}' coverage",
            )
            scenario.expected_assertions.append(assertion)
            plan.add_scenario(scenario)

        # Transition coverage
        for t_name, transition in self.model.transitions.items():
            scenario = TestScenario(
                scenario_id=self._next_scenario_id(),
                name=f"transition_coverage_{t_name}",
                description=f"Verify transition '{t_name}' fires",
                model_id=self.model.system_id,
                initial_inputs=dict(
                    (k, v.initial_value) for k, v in self.model.inputs.items()
                ),
                initial_variables=dict(
                    (k, v.initial_value) for k, v in self.model.variables.items()
                ),
                input_events=[],
                simulation_duration=10.0,
                category="state_machine",
                priority=Criticality.HIGH,
                tags=["transition_coverage", t_name],
            )
            assertion = ExpectedAssertion(
                assertion_id=f"assert_{self._scenario_id_counter()}",
                assertion_type=AssertionType.TRANSITION_OCCURRED,
                target=t_name,
                expected_condition=f"Transition '{t_name}' from '{transition.source_state}' to '{transition.target_state}' occurs",
                expected_value=True,
                oracle_type=OracleType.REQUIREMENT_ORACLE,
                criticality=Criticality.HIGH,
                description=f"Transition '{t_name}' coverage",
            )
            scenario.expected_assertions.append(assertion)
            plan.add_scenario(scenario)

    def _generate_temporal_scenarios(self, plan: VerificationPlan) -> None:
        """Generate temporal testing scenarios for timers and events."""
        for name, timer in self.model.timers.items():
            scenario = TestScenario(
                scenario_id=self._next_scenario_id(),
                name=f"temporal_timer_{name}",
                description=f"Verify timer '{name}' expires after {timer.duration} time units",
                model_id=self.model.system_id,
                initial_inputs=dict(
                    (k, v.initial_value) for k, v in self.model.inputs.items()
                ),
                initial_variables=dict(
                    (k, v.initial_value) for k, v in self.model.variables.items()
                ),
                input_events=[],
                simulation_duration=timer.duration * 2,
                category="temporal",
                priority=Criticality.HIGH,
                tags=["temporal", "timer", name],
            )
            assertion = ExpectedAssertion(
                assertion_id=f"assert_{self._scenario_id_counter()}",
                assertion_type=AssertionType.EVENT_AT_TIME,
                target=name,
                expected_condition=f"Timer '{name}' expiration event occurs at approximately {timer.duration} time units",
                expected_value=timer.duration,
                tolerance=1.0,
                oracle_type=OracleType.REQUIREMENT_ORACLE,
                criticality=Criticality.HIGH,
                description=f"Timer '{name}' expiration timing",
            )
            scenario.expected_assertions.append(assertion)
            plan.add_scenario(scenario)

    def _generate_input_validation_scenarios(self, plan: VerificationPlan) -> None:
        """Generate input validation scenarios."""
        for name, signal in self.model.inputs.items():
            # Invalid data type
            scenario = TestScenario(
                scenario_id=self._next_scenario_id(),
                name=f"input_validation_{name}_invalid_type",
                description=f"Input '{name}' with invalid data type",
                model_id=self.model.system_id,
                initial_inputs={name: "invalid_type_value"},
                initial_variables=dict(
                    (k, v.initial_value) for k, v in self.model.variables.items()
                ),
                input_events=[],
                simulation_duration=5.0,
                category="input_validation",
                priority=Criticality.MEDIUM,
                tags=["input_validation", "invalid_type", name],
            )
            assertion = ExpectedAssertion(
                assertion_id=f"assert_{self._scenario_id_counter()}",
                assertion_type=AssertionType.OUTPUT_EQUALS,
                target=name,
                expected_condition="System handles invalid input type without crashing",
                expected_value=None,
                oracle_type=OracleType.REQUIREMENT_ORACLE,
                criticality=Criticality.MEDIUM,
                description="System rejects invalid input type gracefully",
            )
            scenario.expected_assertions.append(assertion)
            plan.add_scenario(scenario)

    def _generate_error_recovery_scenarios(self, plan: VerificationPlan) -> None:
        """Generate error and recovery testing scenarios."""
        # Reset scenario
        scenario = TestScenario(
            scenario_id=self._next_scenario_id(),
            name="error_recovery_reset",
            description="System recovers to initial state after reset",
            model_id=self.model.system_id,
            initial_inputs=dict(
                (k, v.initial_value) for k, v in self.model.inputs.items()
            ),
            initial_variables=dict(
                (k, v.initial_value) for k, v in self.model.variables.items()
            ),
            input_events=[
                {"signal": "reset", "value": True, "time": 5.0}
            ],
            simulation_duration=10.0,
            category="error_recovery",
            priority=Criticality.HIGH,
            tags=["error_recovery", "reset"],
        )
        assertion = ExpectedAssertion(
            assertion_id=f"assert_{self._scenario_id_counter()}",
            assertion_type=AssertionType.STATE_EQUALS,
            target=self.model.initial_state,
            expected_condition="System returns to initial state after reset",
            expected_value=self.model.initial_state,
            oracle_type=OracleType.REQUIREMENT_ORACLE,
            criticality=Criticality.HIGH,
            description="System recovers to initial state after reset",
        )
        scenario.expected_assertions.append(assertion)
        plan.add_scenario(scenario)

    def _generate_long_sequence_scenarios(self, plan: VerificationPlan) -> None:
        """Generate long-sequence testing scenarios."""
        scenario = TestScenario(
            scenario_id=self._next_scenario_id(),
            name="long_sequence_repeated_operations",
            description="System handles repeated operations without degradation",
            model_id=self.model.system_id,
            initial_inputs=dict(
                (k, v.initial_value) for k, v in self.model.inputs.items()
            ),
            initial_variables=dict(
                (k, v.initial_value) for k, v in self.model.variables.items()
            ),
            input_events=[],
            simulation_duration=50.0,
            category="long_sequence",
            priority=Criticality.MEDIUM,
            tags=["long_sequence", "repeated"],
        )
        assertion = ExpectedAssertion(
            assertion_id=f"assert_{self._scenario_id_counter()}",
            assertion_type=AssertionType.INVARIANT_HOLDS,
            target="system_stability",
            expected_condition="System remains stable during long execution",
            expected_value=True,
            oracle_type=OracleType.PROPERTY_ORACLE,
            criticality=Criticality.MEDIUM,
            description="System stability during long execution",
        )
        scenario.expected_assertions.append(assertion)
        plan.add_scenario(scenario)

    def _scenario_id_counter(self) -> int:
        """Helper for assertion IDs within scenarios."""
        # This is a simple counter - in practice would be more sophisticated
        return len([s for plan_scenarios in [] for s in plan_scenarios]) + 1


def create_verification_plan(model: SystemModel, plan_id: Optional[str] = None) -> VerificationPlan:
    """Convenience function to create a verification plan from a model."""
    planner = VerificationPlanner(model)
    return planner.create_plan(plan_id)