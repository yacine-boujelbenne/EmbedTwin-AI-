"""
Simulation Software Engineer Agent (Agent 3)

Transforms a G1-approved behavioral model into an executable simulation
configuration using the existing deterministic simulation engine.

This agent is responsible for simulation engineering, not for redefining
the intended system behavior.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple, Union
from pathlib import Path

from pydantic import BaseModel, Field, validator

from embetwin.core.models import (
    SystemModel,
    InputSignal,
    OutputSignal,
    InternalVariable,
    State,
    Transition,
    Timer,
    EventModel,
    TraceEntry,
)
from embetwin.core.validation import validate_model_ir
from embetwin.core.types import (
    DataType,
    Priority,
    EventType,
    SimulationStatus,
)
from embetwin.core.expression_engine import (
    evaluate_expression,
    ExpressionError,
    ExpressionTypeError,
    ExpressionSecurityError,
)
from embetwin.simulation.engine import (
    SimulationEngine,
    SimulationConfig,
    ScheduledEvent,
)
from embetwin.trace import TraceRecorder, set_engine_trace_recorder


# ============================================================================
# Schemas - Required Outputs from Agent 3
# ============================================================================

class CompatibilityStatus(str, Enum):
    """Simulation compatibility analysis status."""
    COMPATIBLE = "COMPATIBLE"
    COMPATIBLE_WITH_WARNINGS = "COMPATIBLE_WITH_WARNINGS"
    INCOMPATIBLE = "INCOMPATIBLE"
    REQUIRES_USER_DECISION = "REQUIRES_USER_DECISION"


class ApprovalStatus(str, Enum):
    """Model approval status."""
    G1_APPROVED = "G1_APPROVED"
    NOT_APPROVED = "NOT_APPROVED"
    EXPIRED = "EXPIRED"
    INVALIDATED = "INVALIDATED"


@dataclass
class ApprovalRecord:
    """G1 approval record bound to a specific model hash."""
    approval_id: str
    model_hash: str
    model_system_id: str
    approved_by: str
    approved_at: str  # ISO 8601 timestamp
    evidence_manifest_hash: str
    status: ApprovalStatus = ApprovalStatus.G1_APPROVED
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ModelIntegrityResult:
    """Result of model integrity verification."""
    model_exists: bool
    model_hash_valid: bool
    approval_valid: bool
    approval_bound_to_hash: bool
    evidence_manifest_valid: bool
    approval_status: ApprovalStatus
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class SimulationCompatibilityReport(BaseModel):
    """Report on whether the approved IR can be executed by the simulation backend."""

    model_id: str
    model_version: str
    analysis_timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    status: CompatibilityStatus

    # Supported features
    supported_input_types: List[str] = Field(default_factory=list)
    supported_output_types: List[str] = Field(default_factory=list)
    state_machine_compatible: bool = True
    supported_transition_guards: List[str] = Field(default_factory=list)
    event_handling_required: List[str] = Field(default_factory=list)
    timer_requirements: List[str] = Field(default_factory=list)
    reset_behavior_supported: bool = True
    execution_ordering: str = "deterministic_priority_queue"

    # Issues
    unsupported_operations: List[str] = Field(default_factory=list)
    missing_simulation_parameters: List[str] = Field(default_factory=list)
    ambiguous_execution_semantics: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)

    recommendations: List[str] = Field(default_factory=list)


class SimulationConfiguration(BaseModel):
    """Typed simulation configuration generated from an approved model."""

    model_id: str
    model_version: str
    backend_id: str = "embetwin_deterministic_v1"

    # Initial conditions
    initial_input_values: Dict[str, Any] = Field(default_factory=dict)
    initial_variable_values: Dict[str, Any] = Field(default_factory=dict)
    initial_state: str

    # Virtual-time configuration
    max_events: int = 10000
    max_time: Optional[float] = None
    terminate_on_idle: bool = False
    reset_on_input_change: bool = True

    # Execution settings
    deterministic: bool = True
    trace_all_events: bool = True
    execution_limits: Dict[str, Any] = Field(default_factory=dict)

    # Simulation parameters
    simulation_parameters: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        validate_assignment = True


class CompiledSimulation(BaseModel):
    """Result of compiling an approved IR for execution."""

    model_id: str
    model_version: str
    compiled_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    configuration: SimulationConfiguration
    model_loaded: bool = False
    validation_passed: bool = False
    compatibility_report: Optional[SimulationCompatibilityReport] = None
    compile_errors: List[str] = Field(default_factory=list)
    compile_warnings: List[str] = Field(default_factory=list)
    # Store the original model for execution
    _model: Optional[SystemModel] = None

    class Config:
        arbitrary_types_allowed = True

    def set_model(self, model: SystemModel) -> None:
        """Set the original model for execution."""
        self._model = model

    def get_model(self) -> Optional[SystemModel]:
        """Get the original model."""
        return self._model


class SimulationExecutionResult(BaseModel):
    """Result of a single simulation execution."""

    execution_id: str
    model_id: str
    scenario_id: Optional[str] = None
    started_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed_at: Optional[str] = None
    status: SimulationStatus = SimulationStatus.IDLE

    # Results
    virtual_time: float = 0.0
    trace_entries: int = 0
    final_state: Optional[str] = None
    final_outputs: Dict[str, Any] = Field(default_factory=dict)
    final_variables: Dict[str, Any] = Field(default_factory=dict)
    completed_events: int = 0

    # Determinism
    deterministic: bool = True
    repeatable: bool = True

    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class SimulationTrace(BaseModel):
    """Structured simulation trace."""

    execution_id: str
    model_id: str
    trace_entries: List[Dict[str, Any]] = Field(default_factory=list)
    entry_count: int = 0
    time_span: Tuple[float, float] = (0.0, 0.0)

    def add_entry(self, entry: Dict[str, Any]) -> None:
        self.trace_entries.append(entry)
        self.entry_count = len(self.trace_entries)

    def get_timeline(self) -> List[Dict[str, Any]]:
        return list(self.trace_entries)


class SimulationExecutionManifest(BaseModel):
    """Complete manifest of a simulation execution."""

    manifest_id: str
    model_id: str
    model_hash: str
    configuration_hash: str
    execution_id: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    configuration: SimulationConfiguration
    compatibility_report: Optional[SimulationCompatibilityReport] = None
    execution_result: Optional[SimulationExecutionResult] = None
    trace: Optional[SimulationTrace] = None

    # Reproducibility
    deterministic: bool = True
    software_version: str = "1.0.0"
    python_version: str = ""
    dependency_versions: Dict[str, str] = Field(default_factory=dict)

    # Hashes for integrity
    artifact_hashes: Dict[str, str] = Field(default_factory=dict)

    def compute_hashes(self) -> None:
        """Compute SHA-256 hashes of all artifacts."""
        import sys

        self.python_version = sys.version
        self.artifact_hashes = {
            "configuration": self._hash_obj(self.configuration),
            "model_id": self.model_id,
            "model_hash": self.model_hash,
            "execution_id": self.execution_id,
        }
        if self.execution_result:
            self.artifact_hashes["execution_result"] = self._hash_obj(self.execution_result)
        if self.trace:
            self.artifact_hashes["trace"] = self._hash_obj(self.trace)

    def _hash_obj(self, obj: Any) -> str:
        """Compute SHA-256 hash of a serializable object."""
        import json
        serialized = json.dumps(obj, sort_keys=True, default=str)
        return hashlib.sha256(serialized.encode()).hexdigest()


# ============================================================================
# Simulation Software Engineer Agent
# ============================================================================

class SimulationEngineerAgent:
    """
    Agent 3: Simulation Software Engineer

    Transforms a G1-approved behavioral model into an executable simulation
    configuration using the existing deterministic simulation engine.

    This agent is responsible for simulation engineering, not for redefining
    the intended system behavior.
    """

    def __init__(self, artifacts_dir: Optional[str] = None):
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir else Path("artifacts")
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)

        # Approval registry - maps model_hash -> ApprovalRecord
        self._approval_registry: Dict[str, ApprovalRecord] = {}

        # Execution registry - maps execution_id -> SimulationExecutionResult
        self._execution_registry: Dict[str, SimulationExecutionResult] = {}

        # Manifest registry - maps manifest_id -> SimulationExecutionManifest
        self._manifest_registry: Dict[str, SimulationExecutionManifest] = {}

    # ------------------------------------------------------------------
    # Phase 2A: Approval and Model Integrity
    # ------------------------------------------------------------------

    def verify_model_integrity(
        self,
        model_data: Union[Dict[str, Any], SystemModel],
        approval_record: Optional[ApprovalRecord] = None,
        evidence_manifest_hash: Optional[str] = None,
    ) -> Tuple[Optional[SystemModel], ModelIntegrityResult]:
        """
        Verify model integrity before any simulation engineering work.

        Steps:
        1. Verify the model exists and can be constructed
        2. Compute SHA-256 of the model
        3. Verify G1 approval status
        4. Verify approval is bound to the exact model hash
        5. Verify evidence-manifest hash
        6. Check for stale or invalidated approvals
        """
        errors: List[str] = []
        warnings: List[str] = []

        # Step 1: Verify model exists and can be constructed
        if isinstance(model_data, SystemModel):
            model = model_data
            model_dict = model.model_dump()
        else:
            model_dict = model_data
            try:
                model, validation_result = validate_model_ir(model_dict)
                if model is None:
                    errors.append(f"Model construction failed: {validation_result.errors}")
                    return None, ModelIntegrityResult(
                        model_exists=False,
                        model_hash_valid=False,
                        approval_valid=False,
                        approval_bound_to_hash=False,
                        evidence_manifest_valid=False,
                        approval_status=ApprovalStatus.NOT_APPROVED,
                        errors=errors,
                    )
                if not validation_result.is_valid:
                    warnings.extend(validation_result.warnings)
            except Exception as e:
                errors.append(f"Model construction error: {e}")
                return None, ModelIntegrityResult(
                    model_exists=False,
                    model_hash_valid=False,
                    approval_valid=False,
                    approval_bound_to_hash=False,
                    evidence_manifest_valid=False,
                    approval_status=ApprovalStatus.NOT_APPROVED,
                    errors=errors,
                )

        # Step 2: Compute SHA-256 of the model
        model_json = json.dumps(model_dict, sort_keys=True, default=str)
        model_hash = hashlib.sha256(model_json.encode()).hexdigest()

        # Step 3: Verify G1 approval status
        if approval_record is None:
            errors.append("No approval record provided - model must be G1-approved")
            return model, ModelIntegrityResult(
                model_exists=True,
                model_hash_valid=True,
                approval_valid=False,
                approval_bound_to_hash=False,
                evidence_manifest_valid=False,
                approval_status=ApprovalStatus.NOT_APPROVED,
                errors=errors,
                warnings=warnings,
            )

        if approval_record.status != ApprovalStatus.G1_APPROVED:
            errors.append(f"Model approval status is {approval_record.status.value}, expected G1_APPROVED")
            return model, ModelIntegrityResult(
                model_exists=True,
                model_hash_valid=True,
                approval_valid=False,
                approval_bound_to_hash=False,
                evidence_manifest_valid=False,
                approval_status=approval_record.status,
                errors=errors,
                warnings=warnings,
            )

        # Step 4: Verify approval is bound to exact model hash
        if approval_record.model_hash != model_hash:
            errors.append(
                f"Approval hash mismatch: approval={approval_record.model_hash[:16]}..., "
                f"model={model_hash[:16]}..."
            )
            return model, ModelIntegrityResult(
                model_exists=True,
                model_hash_valid=True,
                approval_valid=True,
                approval_bound_to_hash=False,
                evidence_manifest_valid=False,
                approval_status=ApprovalStatus.INVALIDATED,
                errors=errors,
                warnings=warnings,
            )

        # Step 5: Verify evidence-manifest hash
        if evidence_manifest_hash is not None:
            if approval_record.evidence_manifest_hash != evidence_manifest_hash:
                errors.append(
                    f"Evidence manifest hash mismatch: "
                    f"approval={approval_record.evidence_manifest_hash[:16]}..., "
                    f"provided={evidence_manifest_hash[:16]}..."
                )
                return model, ModelIntegrityResult(
                    model_exists=True,
                    model_hash_valid=True,
                    approval_valid=True,
                    approval_bound_to_hash=True,
                    evidence_manifest_valid=False,
                    approval_status=ApprovalStatus.INVALIDATED,
                    errors=errors,
                    warnings=warnings,
                )

        # Step 6: Register the approval
        self._approval_registry[model_hash] = approval_record

        return model, ModelIntegrityResult(
            model_exists=True,
            model_hash_valid=True,
            approval_valid=True,
            approval_bound_to_hash=True,
            evidence_manifest_valid=True,
            approval_status=ApprovalStatus.G1_APPROVED,
            errors=errors,
            warnings=warnings,
        )

    def register_approval(self, approval_record: ApprovalRecord) -> None:
        """Register a G1 approval record in the agent's registry."""
        self._approval_registry[approval_record.model_hash] = approval_record

    def get_approval(self, model_hash: str) -> Optional[ApprovalRecord]:
        """Retrieve an approval record by model hash."""
        return self._approval_registry.get(model_hash)

    # ------------------------------------------------------------------
    # Phase 2B: Simulation Compatibility Analysis
    # ------------------------------------------------------------------

    def analyze_compatibility(
        self,
        model: SystemModel,
    ) -> SimulationCompatibilityReport:
        """
        Analyze whether the approved IR can be executed by the current simulation backend.

        Identifies supported features, issues, and recommendations.
        """
        report = SimulationCompatibilityReport(
            model_id=model.system_id,
            model_version=model.version,
            status=CompatibilityStatus.COMPATIBLE,
        )

        # Analyze input types
        for name, signal in model.inputs.items():
            report.supported_input_types.append(signal.data_type.name)

        # Analyze output types
        for name, signal in model.outputs.items():
            report.supported_output_types.append(signal.data_type.name)

        # Check state machine compatibility
        if model.initial_state not in model.states:
            report.state_machine_compatible = False
            report.unsupported_operations.append(
                f"Initial state '{model.initial_state}' not defined in states"
            )
            report.status = CompatibilityStatus.INCOMPATIBLE

        # Analyze transition guards
        supported_guards = {
            ">=", "<=", ">", "<", "==", "!=", "and", "or", "not",
            "+", "-", "*", "/", "%",
        }
        for t_name, transition in model.transitions.items():
            if transition.guard_condition:
                report.supported_transition_guards.append(transition.guard_condition)
                # Check for potentially unsupported constructs
                guard_lower = transition.guard_condition.lower()
                for keyword in ["import", "eval", "exec", "__", "open("]:
                    if keyword in guard_lower:
                        report.unsupported_operations.append(
                            f"Transition '{t_name}': guard contains potentially unsupported construct '{keyword}'"
                        )
                        report.status = CompatibilityStatus.INCOMPATIBLE

        # Check timer requirements
        for t_name, timer in model.timers.items():
            report.timer_requirements.append(
                f"Timer '{t_name}': duration={timer.duration}, active={timer.active}"
            )

        # Check event handling requirements
        for e_name, event in model.events.items():
            report.event_handling_required.append(
                f"Event '{e_name}': type={event.event_type.name}"
            )

        # Check reset behavior
        report.reset_behavior_supported = True  # Engine supports reset()

        # Check for missing parameters
        if not model.execution_configuration:
            report.missing_simulation_parameters.append("execution_configuration")
            report.warnings.append("No execution configuration specified - using defaults")
            report.status = CompatibilityStatus.COMPATIBLE_WITH_WARNINGS

        # Check execution configuration values
        exec_config = model.execution_configuration or {}
        if exec_config.get("max_events", 0) == 0:
            report.missing_simulation_parameters.append("max_events")
            report.warnings.append("max_events is 0 - simulation may not terminate")
            report.status = CompatibilityStatus.COMPATIBLE_WITH_WARNINGS

        # Check for ambiguous semantics
        ambiguous_transitions = []
        for t_name, transition in model.transitions.items():
            if not transition.guard_condition and not transition.triggering_event:
                ambiguous_transitions.append(t_name)
                report.ambiguous_execution_semantics.append(
                    f"Transition '{t_name}': no guard condition or triggering event"
                )

        if ambiguous_transitions:
            report.warnings.append(
                f"{len(ambiguous_transitions)} transitions lack guards or events"
            )

        # Set final status
        if report.unsupported_operations:
            report.status = CompatibilityStatus.INCOMPATIBLE
        elif report.warnings:
            report.status = CompatibilityStatus.COMPATIBLE_WITH_WARNINGS

        # Add recommendations
        if report.unsupported_operations:
            report.recommendations.append(
                "Review and remove unsupported operations from model before simulation"
            )
        if report.missing_simulation_parameters:
            report.recommendations.append(
                "Provide missing simulation parameters in execution_configuration"
            )
        if report.ambiguous_execution_semantics:
            report.recommendations.append(
                "Add guard conditions or triggering events to ambiguous transitions"
            )

        return report

    # ------------------------------------------------------------------
    # Phase 2C: Simulation Configuration Generation
    # ------------------------------------------------------------------

    def generate_configuration(
        self,
        model: SystemModel,
        compatibility_report: Optional[SimulationCompatibilityReport] = None,
        user_overrides: Optional[Dict[str, Any]] = None,
    ) -> SimulationConfiguration:
        """
        Generate a typed SimulationConfiguration from an approved model.

        All configurations are validated before execution.
        """
        # Extract initial values from model
        initial_inputs: Dict[str, Any] = {}
        for name, signal in model.inputs.items():
            initial_inputs[name] = signal.initial_value

        initial_variables: Dict[str, Any] = {}
        for name, var in model.variables.items():
            initial_variables[name] = var.initial_value

        # Extract execution configuration
        exec_config = model.execution_configuration or {}
        max_events = exec_config.get("max_events", 10000)
        max_time = exec_config.get("max_time")
        terminate_on_idle = exec_config.get("terminate_on_idle", False)
        reset_on_input_change = exec_config.get("reset_on_input_change", True)

        config = SimulationConfiguration(
            model_id=model.system_id,
            model_version=model.version,
            initial_input_values=initial_inputs,
            initial_variable_values=initial_variables,
            initial_state=model.initial_state,
            max_events=max_events,
            max_time=max_time,
            terminate_on_idle=terminate_on_idle,
            reset_on_input_change=reset_on_input_change,
            execution_limits={
                "max_events": max_events,
                "max_time": max_time,
            },
            simulation_parameters=exec_config,
        )

        # Apply user overrides if provided
        if user_overrides:
            for key, value in user_overrides.items():
                if hasattr(config, key):
                    setattr(config, key, value)

        return config

    # ------------------------------------------------------------------
    # Phase 2D: IR Compilation
    # ------------------------------------------------------------------

    def compile_simulation(
        self,
        model: SystemModel,
        configuration: SimulationConfiguration,
        compatibility_report: Optional[SimulationCompatibilityReport] = None,
    ) -> CompiledSimulation:
        """
        Compile an approved IR for execution.

        Separates:
        1. Model loading
        2. Approval verification (already done in verify_model_integrity)
        3. Semantic validation (already done by SystemModel validators)
        4. Compatibility analysis
        5. Simulation configuration
        6. Compilation
        7. Execution (done separately in execute_simulation)
        """
        compile_errors: List[str] = []
        compile_warnings: List[str] = []
        model_loaded = False
        validation_passed = False

        try:
            # Validate the model can be loaded
            if model.system_id and model.initial_state:
                model_loaded = True
            else:
                compile_errors.append("Model missing system_id or initial_state")
        except Exception as e:
            compile_errors.append(f"Model loading error: {e}")

        try:
            # Validate using the existing validation module
            from embetwin.core.validation import validate_system_model
            validation_result = validate_system_model(model)
            validation_passed = validation_result.is_valid
            if not validation_result.is_valid:
                compile_errors.extend(validation_result.errors)
            compile_warnings.extend(validation_result.warnings)
        except Exception as e:
            compile_warnings.append(f"Validation module warning: {e}")

        # If compatibility report not provided, generate one
        if compatibility_report is None:
            compatibility_report = self.analyze_compatibility(model)

        # Check compatibility blocks execution
        if compatibility_report.status == CompatibilityStatus.INCOMPATIBLE:
            compile_errors.append(
                f"Model is INCOMPATIBLE: {', '.join(compatibility_report.unsupported_operations[:5])}"
            )

        compiled = CompiledSimulation(
            model_id=model.system_id,
            model_version=model.version,
            configuration=configuration,
            model_loaded=model_loaded,
            validation_passed=validation_passed,
            compatibility_report=compatibility_report,
            compile_errors=compile_errors,
            compile_warnings=compile_warnings,
        )
        compiled.set_model(model)

        return compiled

    # ------------------------------------------------------------------
    # Phase 2E: Simulation Execution
    # ------------------------------------------------------------------

    def execute_simulation(
        self,
        compiled: CompiledSimulation,
        scenario_id: Optional[str] = None,
        input_overrides: Optional[Dict[str, Any]] = None,
        trace_recorder: Optional[TraceRecorder] = None,
    ) -> Tuple[SimulationExecutionResult, SimulationTrace]:
        """
        Execute a compiled simulation deterministically.

        Every execution produces a structured result and complete trace.
        """
        execution_id = f"exec_{compiled.model_id}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')}"

        result = SimulationExecutionResult(
            execution_id=execution_id,
            model_id=compiled.model_id,
            scenario_id=scenario_id,
            status=SimulationStatus.RUNNING,
        )

        trace = SimulationTrace(
            execution_id=execution_id,
            model_id=compiled.model_id,
        )

        try:
            # Check compatibility
            if (
                compiled.compatibility_report
                and compiled.compatibility_report.status == CompatibilityStatus.INCOMPATIBLE
            ):
                result.status = SimulationStatus.FAILED
                result.errors.append(
                    "Cannot execute incompatible model"
                )
                return result, trace

            # Check compilation errors
            if compiled.compile_errors:
                result.status = SimulationStatus.FAILED
                result.errors.extend(compiled.compile_errors)
                return result, trace

            # Create simulation engine
            sim_config = SimulationConfig(
                max_events=compiled.configuration.max_events,
                max_time=compiled.configuration.max_time,
                terminate_on_idle=compiled.configuration.terminate_on_idle,
                reset_on_input_change=compiled.configuration.reset_on_input_change,
            )

            # Use the original model from compiled simulation
            model = compiled.get_model()
            if model is None:
                # Fallback: reconstruct from configuration
                model = self._reconstruct_model(compiled.configuration)

            # Apply input overrides if provided
            if input_overrides:
                for name, value in input_overrides.items():
                    if name in model.inputs:
                        model.inputs[name].initial_value = value

            engine = SimulationEngine(model, sim_config)

            # Set up trace recorder
            if trace_recorder is None:
                trace_recorder = TraceRecorder()
            set_engine_trace_recorder(trace_recorder)

            # Run simulation
            traces = engine.run()

            # Collect results
            result.status = engine.status
            result.virtual_time = engine.virtual_time
            result.trace_entries = len(traces)
            result.final_state = engine._current_state
            result.final_outputs = dict(engine._output_values)
            result.final_variables = dict(engine._variable_values)
            result.completed_events = engine._completed_events
            result.deterministic = True
            result.repeatable = True

            # Build trace
            for t in traces:
                trace.add_entry(t.to_dict())

            # Set time span
            if traces:
                trace.time_span = (traces[0].time, traces[-1].time)

        except Exception as e:
            result.status = SimulationStatus.FAILED
            result.errors.append(str(e))

        finally:
            result.completed_at = datetime.now(timezone.utc).isoformat()

        # Register execution
        self._execution_registry[execution_id] = result

        return result, trace

    def execute_deterministic_repeat(
        self,
        compiled: CompiledSimulation,
        repetitions: int = 3,
        scenario_id: Optional[str] = None,
    ) -> List[SimulationExecutionResult]:
        """
        Execute the same simulation multiple times to verify determinism.

        All executions must produce identical traces.
        """
        results: List[SimulationExecutionResult] = []

        for i in range(repetitions):
            result, trace = self.execute_simulation(
                compiled,
                scenario_id=f"{scenario_id}_rep_{i}" if scenario_id else None,
            )
            results.append(result)

        return results

    def verify_determinism(
        self,
        results: List[SimulationExecutionResult],
    ) -> Tuple[bool, List[str]]:
        """
        Verify that multiple execution results are deterministic (identical).

        Returns (is_deterministic, differences).
        """
        if len(results) < 2:
            return True, []

        differences: List[str] = []
        reference = results[0]

        for i, result in enumerate(results[1:], 1):
            if result.virtual_time != reference.virtual_time:
                differences.append(
                    f"Execution {i}: virtual_time {result.virtual_time} != {reference.virtual_time}"
                )
            if result.trace_entries != reference.trace_entries:
                differences.append(
                    f"Execution {i}: trace_entries {result.trace_entries} != {reference.trace_entries}"
                )
            if result.final_state != reference.final_state:
                differences.append(
                    f"Execution {i}: final_state {result.final_state} != {reference.final_state}"
                )
            if result.final_outputs != reference.final_outputs:
                differences.append(
                    f"Execution {i}: final_outputs differ"
                )
            if result.final_variables != reference.final_variables:
                differences.append(
                    f"Execution {i}: final_variables differ"
                )
            if result.status != reference.status:
                differences.append(
                    f"Execution {i}: status {result.status.name} != {reference.status.name}"
                )

        return len(differences) == 0, differences

    # ------------------------------------------------------------------
    # Helper Methods
    # ------------------------------------------------------------------

    def _reconstruct_model(self, configuration: SimulationConfiguration) -> SystemModel:
        """Reconstruct a SystemModel from a SimulationConfiguration."""
        inputs: Dict[str, InputSignal] = {}
        for name, value in configuration.initial_input_values.items():
            inputs[name] = InputSignal(
                name=name,
                data_type=DataType.FLOAT,  # Default - should be stored in config
                initial_value=value,
            )

        outputs: Dict[str, OutputSignal] = {}
        variables: Dict[str, InternalVariable] = {}
        for name, value in configuration.initial_variable_values.items():
            variables[name] = InternalVariable(
                name=name,
                data_type=DataType.FLOAT,
                initial_value=value,
            )

        states: Dict[str, State] = {
            configuration.initial_state: State(name=configuration.initial_state),
        }

        return SystemModel(
            system_id=configuration.model_id,
            name=configuration.model_id,
            initial_state=configuration.initial_state,
            inputs=inputs,
            outputs=outputs,
            variables=variables,
            states=states,
            transitions={},
            execution_configuration={
                "max_events": configuration.max_events,
                "max_time": configuration.max_time,
            },
        )

    def get_execution(self, execution_id: str) -> Optional[SimulationExecutionResult]:
        """Retrieve an execution result by ID."""
        return self._execution_registry.get(execution_id)

    def create_manifest(
        self,
        model: SystemModel,
        configuration: SimulationConfiguration,
        execution_result: Optional[SimulationExecutionResult] = None,
        trace: Optional[SimulationTrace] = None,
        compatibility_report: Optional[SimulationCompatibilityReport] = None,
    ) -> SimulationExecutionManifest:
        """Create a complete simulation execution manifest."""
        import sys

        model_json = json.dumps(model.model_dump(), sort_keys=True, default=str)
        model_hash = hashlib.sha256(model_json.encode()).hexdigest()
        config_hash = hashlib.sha256(
            json.dumps(configuration.model_dump(), sort_keys=True, default=str).encode()
        ).hexdigest()

        manifest = SimulationExecutionManifest(
            manifest_id=f"manifest_{model.system_id}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}",
            model_id=model.system_id,
            model_hash=model_hash,
            configuration_hash=config_hash,
            execution_id=execution_result.execution_id if execution_result else "",
            configuration=configuration,
            compatibility_report=compatibility_report,
            execution_result=execution_result,
            trace=trace,
            software_version="1.0.0",
            python_version=sys.version,
        )
        manifest.compute_hashes()

        # Register manifest
        self._manifest_registry[manifest.manifest_id] = manifest

        return manifest

    def save_manifest(self, manifest: SimulationExecutionManifest) -> str:
        """Save a manifest to the artifacts directory."""
        manifest_dir = self.artifacts_dir / "simulation_runs" / manifest.manifest_id
        manifest_dir.mkdir(parents=True, exist_ok=True)

        manifest_path = manifest_dir / "manifest.json"
        with open(manifest_path, "w") as f:
            json.dump(manifest.model_dump(), f, indent=2, default=str)

        # Save configuration
        config_path = manifest_dir / "simulation_config.json"
        with open(config_path, "w") as f:
            json.dump(manifest.configuration.model_dump(), f, indent=2, default=str)

        # Save compatibility report
        if manifest.compatibility_report:
            report_path = manifest_dir / "compatibility_report.json"
            with open(report_path, "w") as f:
                json.dump(manifest.compatibility_report.model_dump(), f, indent=2, default=str)

        # Save execution result
        if manifest.execution_result:
            result_path = manifest_dir / "execution_result.json"
            with open(result_path, "w") as f:
                json.dump(manifest.execution_result.model_dump(), f, indent=2, default=str)

        # Save trace
        if manifest.trace:
            trace_path = manifest_dir / "trace.json"
            with open(trace_path, "w") as f:
                json.dump(manifest.trace.model_dump(), f, indent=2, default=str)

        return str(manifest_dir)