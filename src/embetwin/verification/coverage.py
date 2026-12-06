"""
Verification Framework - Coverage Metrics

Calculates structural, behavioral, requirements, and evidence coverage.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple, Union

from embetwin.core.models import SystemModel, State, Transition, Timer, InputSignal, OutputSignal
from embetwin.verification.scenario_models import (
    TestScenario,
    ScenarioResult,
    VerificationReport,
    TestResultStatus,
)


class CoverageMetrics:
    """
    Calculates verification coverage metrics.

    At minimum calculates:
    - Structural coverage: inputs, outputs, states, transitions, events, timers
    - Behavioral coverage: guard conditions, boundary conditions, reset, error paths, recovery, temporal
    - Requirements coverage: tested, passed, failed, inconclusive, not tested
    - Evidence coverage: explicit facts, inferred facts, assumptions, unknown behavior
    """

    def __init__(self, model: SystemModel):
        self.model = model

    def calculate_structural_coverage(
        self,
        scenario_results: List[ScenarioResult],
        trace_entries_by_scenario: Dict[str, List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Calculate structural coverage metrics."""
        trace_entries_by_scenario = trace_entries_by_scenario or {}

        # State coverage
        all_states = set(self.model.states.keys())
        covered_states: Set[str] = set()

        # Transition coverage
        all_transitions = set(self.model.transitions.keys())
        covered_transitions: Set[str] = set()

        # Input coverage
        all_inputs = set(self.model.inputs.keys())
        covered_inputs: Set[str] = set()

        # Output coverage
        all_outputs = set(self.model.outputs.keys())
        covered_outputs: Set[str] = set()

        # Timer coverage
        all_timers = set(self.model.timers.keys())
        covered_timers: Set[str] = set()

        # Event coverage
        all_events = set(self.model.events.keys())
        covered_events: Set[str] = set()

        # Analyze traces for coverage
        for scenario_id, entries in trace_entries_by_scenario.items():
            for entry in entries:
                state = entry.get("state")
                if state and state in all_states:
                    covered_states.add(state)

                transition = entry.get("transition")
                if transition and "->" in transition:
                    parts = transition.split("->")
                    if len(parts) == 2:
                        covered_transitions.add(f"{parts[0].strip()}->{parts[1].strip()}")

                inputs = entry.get("inputs", {})
                for inp in inputs:
                    if inp in all_inputs:
                        covered_inputs.add(inp)

                outputs = entry.get("outputs", {})
                for out in outputs:
                    if out in all_outputs:
                        covered_outputs.add(out)

        return {
            "states": {
                "covered": len(covered_states),
                "total": len(all_states),
                "percentage": round(len(covered_states) / len(all_states) * 100, 2) if all_states else 0.0,
                "covered_states": sorted(covered_states),
                "missing_states": sorted(all_states - covered_states),
            },
            "transitions": {
                "covered": len(covered_transitions),
                "total": len(all_transitions),
                "percentage": round(len(covered_transitions) / len(all_transitions) * 100, 2) if all_transitions else 0.0,
                "covered_transitions": sorted(covered_transitions),
                "missing_transitions": sorted(all_transitions - covered_transitions),
            },
            "inputs": {
                "covered": len(covered_inputs),
                "total": len(all_inputs),
                "percentage": round(len(covered_inputs) / len(all_inputs) * 100, 2) if all_inputs else 0.0,
                "covered_inputs": sorted(covered_inputs),
                "missing_inputs": sorted(all_inputs - covered_inputs),
            },
            "outputs": {
                "covered": len(covered_outputs),
                "total": len(all_outputs),
                "percentage": round(len(covered_outputs) / len(all_outputs) * 100, 2) if all_outputs else 0.0,
                "covered_outputs": sorted(covered_outputs),
                "missing_outputs": sorted(all_outputs - covered_outputs),
            },
            "timers": {
                "covered": len(covered_timers),
                "total": len(all_timers),
                "percentage": round(len(covered_timers) / len(all_timers) * 100, 2) if all_timers else 0.0,
                "covered_timers": sorted(covered_timers),
                "missing_timers": sorted(all_timers - covered_timers),
            },
            "events": {
                "covered": len(covered_events),
                "total": len(all_events),
                "percentage": round(len(covered_events) / len(all_events) * 100, 2) if all_events else 0.0,
                "covered_events": sorted(covered_events),
                "missing_events": sorted(all_events - covered_events),
            },
        }

    def calculate_behavioral_coverage(
        self,
        scenario_results: List[ScenarioResult],
    ) -> Dict[str, Any]:
        """Calculate behavioral coverage metrics."""
        # Categorize scenarios by category
        categories: Dict[str, List[ScenarioResult]] = {}
        for result in scenario_results:
            # We need to get the category from the scenario - but ScenarioResult doesn't have it
            # We'll use tags instead
            pass

        # Guard condition coverage
        all_guards: Set[str] = set()
        covered_guards: Set[str] = set()
        for t_name, transition in self.model.transitions.items():
            if transition.guard_condition:
                all_guards.add(transition.guard_condition)

        # Boundary condition coverage - check if boundary scenarios exist
        boundary_scenarios = [s for s in scenario_results if "boundary" in s.scenario_id.lower()]
        boundary_covered = len(boundary_scenarios) > 0

        # Reset coverage
        reset_scenarios = [s for s in scenario_results if "reset" in s.scenario_id.lower()]
        reset_covered = len(reset_scenarios) > 0

        # Error path coverage
        error_scenarios = [s for s in scenario_results if "error" in s.scenario_id.lower() or "ERROR" in s.scenario_id]
        error_covered = len(error_scenarios) > 0

        # Recovery path coverage
        recovery_scenarios = [s for s in scenario_results if "recovery" in s.scenario_id.lower()]
        recovery_covered = len(recovery_scenarios) > 0

        # Temporal condition coverage
        temporal_scenarios = [s for s in scenario_results if "temporal" in s.scenario_id.lower()]
        temporal_covered = len(temporal_scenarios) > 0

        return {
            "guard_conditions": {
                "covered": len(covered_guards),
                "total": len(all_guards),
                "percentage": round(len(covered_guards) / len(all_guards) * 100, 2) if all_guards else 0.0,
            },
            "boundary_conditions": {
                "covered": 1 if boundary_covered else 0,
                "total": 1 if all_guards else 0,
                "percentage": 100.0 if boundary_covered else (0.0 if all_guards else 0.0),
            },
            "reset": {
                "covered": 1 if reset_covered else 0,
                "total": 1,
                "percentage": 100.0 if reset_covered else 0.0,
            },
            "error_paths": {
                "covered": 1 if error_covered else 0,
                "total": 1,
                "percentage": 100.0 if error_covered else 0.0,
            },
            "recovery_paths": {
                "covered": 1 if recovery_covered else 0,
                "total": 1,
                "percentage": 100.0 if recovery_covered else 0.0,
            },
            "temporal_conditions": {
                "covered": 1 if temporal_covered else 0,
                "total": 1,
                "percentage": 100.0 if temporal_covered else 0.0,
            },
        }

    def calculate_requirements_coverage(
        self,
        scenario_results: List[ScenarioResult],
    ) -> Dict[str, Any]:
        """Calculate requirements coverage metrics."""
        total_requirements = 0
        passed_requirements = 0
        failed_requirements = 0
        inconclusive_requirements = 0
        not_tested_requirements = 0

        # Count assertions across all scenarios
        for result in scenario_results:
            total_requirements += result.assertion_count
            passed_requirements += result.passed_count
            failed_requirements += result.failed_count
            inconclusive_requirements += result.inconclusive_count

        not_tested_requirements = total_requirements - passed_requirements - failed_requirements - inconclusive_requirements

        return {
            "total": total_requirements,
            "passed": passed_requirements,
            "failed": failed_requirements,
            "inconclusive": inconclusive_requirements,
            "not_tested": not_tested_requirements,
            "pass_rate": round(passed_requirements / total_requirements * 100, 2) if total_requirements > 0 else 0.0,
            "fail_rate": round(failed_requirements / total_requirements * 100, 2) if total_requirements > 0 else 0.0,
        }

    def calculate_evidence_coverage(
        self,
        scenario_results: List[ScenarioResult],
    ) -> Dict[str, Any]:
        """Calculate evidence coverage metrics."""
        explicit_facts_exercised: Set[str] = set()
        inferred_facts_exercised: Set[str] = set()
        assumptions_tested: Set[str] = set()
        unknown_behavior: Set[str] = set()
        conflicts: List[str] = []

        for result in scenario_results:
            for assertion_result in result.assertions:
                for ev_id in assertion_result.evidence_ids:
                    if "explicit" in ev_id.lower():
                        explicit_facts_exercised.add(ev_id)
                    elif "inferred" in ev_id.lower():
                        inferred_facts_exercised.add(ev_id)
                    elif "assumption" in ev_id.lower():
                        assumptions_tested.add(ev_id)
                    elif "unknown" in ev_id.lower():
                        unknown_behavior.add(ev_id)

                if assertion_result.failure_classification:
                    conflicts.append(
                        f"{assertion_result.assertion_id}: {assertion_result.failure_classification.value}"
                    )

        return {
            "explicit_facts_exercised": {
                "count": len(explicit_facts_exercised),
                "ids": sorted(explicit_facts_exercised),
            },
            "inferred_facts_exercised": {
                "count": len(inferred_facts_exercised),
                "ids": sorted(inferred_facts_exercised),
            },
            "assumptions_tested": {
                "count": len(assumptions_tested),
                "ids": sorted(assumptions_tested),
            },
            "unknown_behavior_unverified": {
                "count": len(unknown_behavior),
                "ids": sorted(unknown_behavior),
            },
            "conflicts_preventing_verification": {
                "count": len(conflicts),
                "details": conflicts,
            },
        }

    def calculate_all(
        self,
        scenario_results: List[ScenarioResult],
        trace_entries_by_scenario: Dict[str, List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Calculate all coverage metrics."""
        return {
            "structural_coverage": self.calculate_structural_coverage(
                scenario_results, trace_entries_by_scenario
            ),
            "behavioral_coverage": self.calculate_behavioral_coverage(scenario_results),
            "requirements": self.calculate_requirements_coverage(scenario_results),
            "evidence": self.calculate_evidence_coverage(scenario_results),
        }


def calculate_coverage(
    model: SystemModel,
    scenario_results: List[ScenarioResult],
    trace_entries_by_scenario: Dict[str, List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Convenience function to calculate all coverage metrics."""
    metrics = CoverageMetrics(model)
    return metrics.calculate_all(scenario_results, trace_entries_by_scenario)