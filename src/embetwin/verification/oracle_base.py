"""
Verification Framework - Oracle Base Classes

Independent verification oracles that do NOT reuse the simulator's
transition logic. Each oracle classification identifies the source
of expected results.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple, Union
from datetime import datetime, timezone
from pydantic import BaseModel

from embetwin.verification.scenario_models import (
    ExpectedAssertion,
    OracleType,
    TestResultStatus,
    VerificationResult,
    FailureClassification,
)


class OracleResult(BaseModel):
    """Result from an independent oracle evaluation."""

    assertion_id: str
    oracle_type: OracleType
    expected_value: Any
    confidence: float = 1.0  # 0.0 to 1.0
    source_reference: Optional[str] = None
    evaluation_timestamp: str = ""
    notes: str = ""

    def __init__(self, **data):
        super().__init__(**data)
        if not self.evaluation_timestamp:
            self.evaluation_timestamp = datetime.now(timezone.utc).isoformat()


class OracleBase(ABC):
    """
    Base class for independent verification oracles.

    Oracles must NOT reuse the simulator's transition logic.
    They provide independent expected results for verification assertions.
    """

    def __init__(self, oracle_id: str, oracle_type: OracleType):
        self.oracle_id = oracle_id
        self.oracle_type = oracle_type
        self._evaluation_count = 0

    @abstractmethod
    def evaluate(self, assertion: ExpectedAssertion, context: Dict[str, Any]) -> OracleResult:
        """
        Evaluate an assertion against this oracle.

        Args:
            assertion: The assertion to evaluate
            context: Context including model, traces, reference data, etc.

        Returns:
            OracleResult with the expected value from this independent source
        """
        pass

    def can_handle(self, assertion: ExpectedAssertion) -> bool:
        """Check if this oracle can handle the given assertion type."""
        return assertion.oracle_type == self.oracle_type

    def get_stats(self) -> Dict[str, Any]:
        """Get oracle evaluation statistics."""
        return {
            "oracle_id": self.oracle_id,
            "oracle_type": self.oracle_type.value,
            "evaluation_count": self._evaluation_count,
        }


class RequirementOracle(OracleBase):
    """
    Oracle based on explicit requirement specifications.

    Expected values come from requirement documents, not from the simulator.
    """

    def __init__(self, oracle_id: str = "requirement_oracle_001"):
        super().__init__(oracle_id, OracleType.REQUIREMENT_ORACLE)
        self._requirements: Dict[str, Any] = {}

    def load_requirement(self, requirement_id: str, expected_value: Any, source: str = "") -> None:
        """Load a requirement-based expected value."""
        self._requirements[requirement_id] = {
            "expected_value": expected_value,
            "source": source,
        }

    def evaluate(self, assertion: ExpectedAssertion, context: Dict[str, Any]) -> OracleResult:
        self._evaluation_count += 1

        # Look up expected value from requirements
        req_data = self._requirements.get(assertion.assertion_id)
        if req_data:
            expected = req_data["expected_value"]
            source = req_data["source"]
        else:
            # Fall back to assertion's expected_value field
            expected = assertion.expected_value
            source = "assertion_field"

        return OracleResult(
            assertion_id=assertion.assertion_id,
            oracle_type=self.oracle_type,
            expected_value=expected,
            source_reference=source,
            confidence=1.0,
            notes="Requirement-based expected value",
        )


class ReferenceModelOracle(OracleBase):
    """
    Oracle based on an independent reference model implementation.

    The reference model must be implemented separately from the simulator
    and should not share transition logic.
    """

    def __init__(self, oracle_id: str = "reference_model_001", reference_impl=None):
        super().__init__(oracle_id, OracleType.REFERENCE_MODEL)
        self._reference_impl = reference_impl
        self._reference_states: Dict[str, Any] = {}

    def set_reference_impl(self, impl) -> None:
        """Set the independent reference implementation."""
        self._reference_impl = impl

    def update_reference_state(self, state_key: str, state_value: Any) -> None:
        """Update the reference model's internal state."""
        self._reference_states[state_key] = state_value

    def evaluate(self, assertion: ExpectedAssertion, context: Dict[str, Any]) -> OracleResult:
        self._evaluation_count += 1

        # Use the reference implementation if available
        expected = assertion.expected_value
        source = "assertion_field"
        confidence = 0.8

        if self._reference_impl is not None:
            # Call reference implementation to get expected value
            try:
                if hasattr(self._reference_impl, "get_expected"):
                    expected = self._reference_impl.get_expected(assertion, context)
                    source = "reference_impl"
                    confidence = 0.95
                elif hasattr(self._reference_impl, "get_state"):
                    ref_state = self._reference_impl.get_state()
                    expected = ref_state.get(assertion.target, assertion.expected_value)
                    source = "reference_impl.get_state()"
                    confidence = 0.9
            except Exception:
                pass

        return OracleResult(
            assertion_id=assertion.assertion_id,
            oracle_type=self.oracle_type,
            expected_value=expected,
            source_reference=source,
            confidence=confidence,
            notes="Independent reference model expected value",
        )


class ApprovedTraceOracle(OracleBase):
    """
    Oracle based on approved example traces.

    Expected values come from previously approved simulation traces.
    """

    def __init__(self, oracle_id: str = "approved_trace_001"):
        super().__init__(oracle_id, OracleType.APPROVED_TRACE)
        self._approved_traces: Dict[str, List[Dict[str, Any]]] = {}

    def load_trace(self, trace_id: str, trace_entries: List[Dict[str, Any]]) -> None:
        """Load an approved trace."""
        self._approved_traces[trace_id] = trace_entries

    def evaluate(self, assertion: ExpectedAssertion, context: Dict[str, Any]) -> OracleResult:
        self._evaluation_count += 1

        # Search approved traces for matching assertion target
        expected = assertion.expected_value
        source = "assertion_field"
        confidence = 0.7

        trace_id = context.get("trace_id", "")
        if trace_id and trace_id in self._approved_traces:
            entries = self._approved_traces[trace_id]
            # Search for the target in trace entries
            for entry in entries:
                if assertion.target in entry.get("outputs", {}):
                    expected = entry["outputs"][assertion.target]
                    source = f"approved_trace:{trace_id}"
                    confidence = 0.9
                    break
                if entry.get("state") == assertion.target:
                    expected = True  # State was reached
                    source = f"approved_trace:{trace_id}"
                    confidence = 0.9
                    break

        return OracleResult(
            assertion_id=assertion.assertion_id,
            oracle_type=self.oracle_type,
            expected_value=expected,
            source_reference=source,
            confidence=confidence,
            notes="Approved trace expected value",
        )


class PropertyOracle(OracleBase):
    """
    Oracle based on property-based invariants.

    Expected values come from invariants that must always hold,
    not from specific output values.
    """

    def __init__(self, oracle_id: str = "property_oracle_001"):
        super().__init__(oracle_id, OracleType.PROPERTY_ORACLE)
        self._invariants: Dict[str, Any] = {}

    def register_invariant(self, invariant_id: str, check_fn, description: str = "") -> None:
        """Register a property invariant."""
        self._invariants[invariant_id] = {
            "check_fn": check_fn,
            "description": description,
        }

    def evaluate(self, assertion: ExpectedAssertion, context: Dict[str, Any]) -> OracleResult:
        self._evaluation_count += 1

        # Property oracles evaluate invariants, not specific values
        expected = True  # Invariant should hold
        source = "property_invariant"
        confidence = 0.85

        # Check if there's a registered invariant for this assertion
        inv_data = self._invariants.get(assertion.assertion_id)
        if inv_data:
            try:
                result = inv_data["check_fn"](context)
                expected = bool(result)
            except Exception:
                expected = False

        return OracleResult(
            assertion_id=assertion.assertion_id,
            oracle_type=self.oracle_type,
            expected_value=expected,
            source_reference=source,
            confidence=confidence,
            notes="Property-based invariant expected value",
        )


class MetamorphicOracle(OracleBase):
    """
    Oracle based on metamorphic properties.

    Used when exact expected outputs are unavailable but relationships
    between inputs and outputs can be verified.
    """

    def __init__(self, oracle_id: str = "metamorphic_oracle_001"):
        super().__init__(oracle_id, OracleType.METAMORPHIC_ORACLE)
        self._properties: Dict[str, Any] = {}

    def register_property(self, property_id: str, check_fn, description: str = "") -> None:
        """Register a metamorphic property."""
        self._properties[property_id] = {
            "check_fn": check_fn,
            "description": description,
        }

    def evaluate(self, assertion: ExpectedAssertion, context: Dict[str, Any]) -> OracleResult:
        self._evaluation_count += 1

        expected = True  # Property should hold
        source = "metamorphic_property"
        confidence = 0.75

        prop_data = self._properties.get(assertion.assertion_id)
        if prop_data:
            try:
                result = prop_data["check_fn"](context)
                expected = bool(result)
            except Exception:
                expected = False

        return OracleResult(
            assertion_id=assertion.assertion_id,
            oracle_type=self.oracle_type,
            expected_value=expected,
            source_reference=source,
            confidence=confidence,
            notes="Metamorphic property expected value",
        )


class OracleRegistry:
    """
    Registry of independent verification oracles.

    Manages multiple oracle types and routes assertions to the
    appropriate oracle based on classification.
    """

    def __init__(self):
        self._oracles: Dict[str, OracleBase] = {}
        self._type_mapping: Dict[OracleType, List[str]] = {
            OracleType.REQUIREMENT_ORACLE: [],
            OracleType.REFERENCE_MODEL: [],
            OracleType.APPROVED_TRACE: [],
            OracleType.PROPERTY_ORACLE: [],
            OracleType.METAMORPHIC_ORACLE: [],
            OracleType.OBSERVATIONAL_ONLY: [],
        }

    def register(self, oracle: OracleBase) -> None:
        """Register an oracle in the registry."""
        self._oracles[oracle.oracle_id] = oracle
        self._type_mapping[oracle.oracle_type].append(oracle.oracle_id)

    def get_oracle(self, oracle_id: str) -> Optional[OracleBase]:
        """Get an oracle by ID."""
        return self._oracles.get(oracle_id)

    def get_oracles_by_type(self, oracle_type: OracleType) -> List[OracleBase]:
        """Get all oracles of a given type."""
        return [
            self._oracles[oid]
            for oid in self._type_mapping.get(oracle_type, [])
            if oid in self._oracles
        ]

    def evaluate_assertion(
        self,
        assertion: ExpectedAssertion,
        context: Dict[str, Any],
    ) -> Optional[OracleResult]:
        """
        Evaluate an assertion using the appropriate oracle.

        Returns None if no suitable oracle is found.
        """
        oracles = self.get_oracles_by_type(assertion.oracle_type)
        if not oracles:
            return None

        # Use the first matching oracle (could be extended to consensus)
        oracle = oracles[0]
        return oracle.evaluate(assertion, context)

    def get_stats(self) -> Dict[str, Any]:
        """Get registry statistics."""
        return {
            "total_oracles": len(self._oracles),
            "by_type": {
                ot.value: len(oids)
                for ot, oids in self._type_mapping.items()
            },
            "oracle_details": {
                oid: oracle.get_stats()
                for oid, oracle in self._oracles.items()
            },
        }


# ============================================================================
# Default Oracle Registry Instance
# ============================================================================

_default_registry: Optional[OracleRegistry] = None


def get_default_registry() -> OracleRegistry:
    """Get or create the default oracle registry."""
    global _default_registry
    if _default_registry is None:
        _default_registry = OracleRegistry()
        # Register default oracles
        _default_registry.register(RequirementOracle())
        _default_registry.register(ReferenceModelOracle())
        _default_registry.register(ApprovedTraceOracle())
        _default_registry.register(PropertyOracle())
        _default_registry.register(MetamorphicOracle())
    return _default_registry


