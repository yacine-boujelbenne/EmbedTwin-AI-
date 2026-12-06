"""
Verification Framework - Oracle Registry and Reference Runner

Manages independent verification oracles and runs reference models.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pathlib import Path

from embetwin.verification.oracle_base import (
    OracleBase,
    OracleResult,
    OracleRegistry,
    RequirementOracle,
    ReferenceModelOracle,
    ApprovedTraceOracle,
    PropertyOracle,
    MetamorphicOracle,
    get_default_registry,
)
from embetwin.verification.scenario_models import (
    ExpectedAssertion,
    OracleType,
)


class ReferenceRunner:
    """
    Runs independent reference models to generate expected results.

    Reference models must be implemented separately from the simulator
    and must not share transition logic.
    """

    def __init__(self):
        self._reference_models: Dict[str, Any] = {}
        self._execution_history: List[Dict[str, Any]] = []

    def register_reference_model(
        self,
        model_id: str,
        model_impl: Any,
    ) -> None:
        """Register an independent reference model implementation."""
        self._reference_models[model_id] = model_impl

    def run_reference(
        self,
        model_id: str,
        inputs: Dict[str, Any],
        initial_state: Optional[str] = None,
        duration: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Run a reference model with given inputs.

        Returns the reference model's output state.
        """
        if model_id not in self._reference_models:
            raise ValueError(f"Reference model '{model_id}' not registered")

        impl = self._reference_models[model_id]

        # Record execution
        execution = {
            "model_id": model_id,
            "inputs": inputs,
            "initial_state": initial_state,
            "duration": duration,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        try:
            # Try common reference model interfaces
            if hasattr(impl, "run"):
                result = impl.run(inputs, initial_state, duration)
            elif hasattr(impl, "evaluate"):
                result = impl.evaluate(inputs, initial_state)
            elif hasattr(impl, "get_state"):
                result = impl.get_state()
            else:
                result = {"error": "No compatible interface found"}

            execution["result"] = result
            execution["status"] = "success"
        except Exception as e:
            execution["result"] = None
            execution["status"] = "error"
            execution["error"] = str(e)

        self._execution_history.append(execution)
        return execution.get("result", {})

    def get_execution_history(self) -> List[Dict[str, Any]]:
        """Get reference model execution history."""
        return list(self._execution_history)


def create_oracle_registry() -> OracleRegistry:
    """
    Create and populate a default oracle registry.

    Registers all standard oracle types with default instances.
    """
    registry = OracleRegistry()

    # Register default oracles
    registry.register(RequirementOracle("req_oracle_default"))
    registry.register(ReferenceModelOracle("ref_oracle_default"))
    registry.register(ApprovedTraceOracle("trace_oracle_default"))
    registry.register(PropertyOracle("prop_oracle_default"))
    registry.register(MetamorphicOracle("meta_oracle_default"))

    return registry


def load_approved_traces(traces_dir: str) -> Dict[str, List[Dict[str, Any]]]:
    """
    Load approved traces from a directory.

    Each trace file should contain JSON-serialized trace entries.
    """
    traces: Dict[str, List[Dict[str, Any]]] = {}
    traces_path = Path(traces_dir)

    if not traces_path.exists():
        return traces

    for trace_file in traces_path.glob("*.json"):
        try:
            with open(trace_file, "r") as f:
                data = json.load(f)
            trace_id = trace_file.stem
            if isinstance(data, list):
                traces[trace_id] = data
            elif isinstance(data, dict) and "entries" in data:
                traces[trace_id] = data["entries"]
        except Exception:
            continue

    return traces


# json import needed for load_approved_traces
import json