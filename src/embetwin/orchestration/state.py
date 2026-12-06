"""
Orchestration - Workflow State

Typed workflow state for the complete simulation and verification pipeline.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
from pydantic import BaseModel, Field
from enum import Enum


class WorkflowStatus(str, Enum):
    """Overall workflow status."""
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    WAITING_G2 = "WAITING_G2"
    WAITING_G3 = "WAITING_G3"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class ApprovalStatus(str, Enum):
    """Approval status for G1, G2, G3 gates."""
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class WorkflowState(BaseModel):
    """
    Typed workflow state for the complete pipeline:

    Technical Information → Behavioral Model → G1 Approval →
    Simulation Engineering → Verification → G2 Approval →
    Release Audit → G3 Approval → Released Simulation Package
    """

    # Run identification
    run_id: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    # Workflow status
    status: WorkflowStatus = WorkflowStatus.PENDING
    current_step: str = "load_model"

    # Model data
    model_data: Optional[Dict[str, Any]] = None
    model: Optional[Any] = None  # SystemModel
    model_hash: Optional[str] = None

    # G1 Approval
    g1_approval: Optional[Dict[str, Any]] = None
    g1_status: ApprovalStatus = ApprovalStatus.PENDING
    g1_approved_at: Optional[str] = None

    # Simulation engineering
    compatibility_report: Optional[Dict[str, Any]] = None
    simulation_configuration: Optional[Dict[str, Any]] = None
    compiled_simulation: Optional[Dict[str, Any]] = None
    execution_results: List[Dict[str, Any]] = Field(default_factory=list)
    traces: List[Dict[str, Any]] = Field(default_factory=list)
    manifests: List[Dict[str, Any]] = Field(default_factory=list)

    # Verification
    verification_plan: Optional[Dict[str, Any]] = None
    test_scenarios: List[Dict[str, Any]] = Field(default_factory=list)
    verification_results: List[Dict[str, Any]] = Field(default_factory=list)
    coverage_metrics: Optional[Dict[str, Any]] = None
    verification_report: Optional[Dict[str, Any]] = None
    verification_report_hash: Optional[str] = None

    # G2 Approval
    g2_status: ApprovalStatus = ApprovalStatus.PENDING
    g2_approved_at: Optional[str] = None
    g2_hash: Optional[str] = None
    g2_rejection_reason: Optional[str] = None

    # Release
    release_candidate: Optional[Dict[str, Any]] = None
    release_manifest: Optional[Dict[str, Any]] = None
    release_id: Optional[str] = None

    # G3 Approval
    g3_status: ApprovalStatus = ApprovalStatus.PENDING
    g3_approved_at: Optional[str] = None
    g3_hash: Optional[str] = None
    g3_rejection_reason: Optional[str] = None

    # Final state
    is_released: bool = False
    release_version: Optional[str] = None

    # Diagnostics and repair
    diagnoses: List[Dict[str, Any]] = Field(default_factory=list)
    repair_attempts: int = 0
    max_repair_attempts: int = 2

    # Errors and warnings
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)

    # Checkpoint history
    checkpoints: List[Dict[str, Any]] = Field(default_factory=list)

    def update_timestamp(self) -> None:
        """Update the updated_at timestamp."""
        self.updated_at = datetime.now(timezone.utc).isoformat()

    def add_checkpoint(self, step: str, data: Dict[str, Any] = None) -> None:
        """Add a workflow checkpoint."""
        self.checkpoints.append({
            "step": step,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": data or {},
        })
        self.update_timestamp()

    def can_proceed_to_g2(self) -> bool:
        """Check if workflow can proceed to G2 approval."""
        return (
            self.g1_status == ApprovalStatus.APPROVED
            and self.verification_report is not None
            and self.verification_report_hash is not None
        )

    def can_proceed_to_g3(self) -> bool:
        """Check if workflow can proceed to G3 approval."""
        return (
            self.g2_status == ApprovalStatus.APPROVED
            and self.release_candidate is not None
        )

    def is_complete(self) -> bool:
        """Check if workflow is complete (released)."""
        return self.is_released and self.g3_status == ApprovalStatus.APPROVED

    class Config:
        arbitrary_types_allowed = True


# ============================================================================
# Workflow Node Results
# ============================================================================

class NodeResult(BaseModel):
    """Result of a workflow node execution."""
    node_name: str
    success: bool
    data: Dict[str, Any] = Field(default_factory=dict)
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    next_step: Optional[str] = None
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())