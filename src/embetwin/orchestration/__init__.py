"""
Orchestration Package

Provides workflow orchestration for the complete simulation and
verification pipeline:

Technical Information → Behavioral Model → G1 Approval →
Simulation Engineering → Verification → G2 Approval →
Release Audit → G3 Approval → Released Simulation Package
"""

from embetwin.orchestration.state import (
    WorkflowState,
    NodeResult,
    WorkflowStatus,
    ApprovalStatus,
)
from embetwin.orchestration.nodes import (
    node_load_model,
    node_verify_g1_approval,
    node_compatibility_analysis,
    node_generate_configuration,
    node_compile_simulation,
    node_generate_verification_plan,
    node_generate_test_scenarios,
    node_execute_simulations,
    node_run_verification,
    compute_model_hash,
)

__all__ = [
    "WorkflowState",
    "NodeResult",
    "WorkflowStatus",
    "ApprovalStatus",
    "node_load_model",
    "node_verify_g1_approval",
    "node_compatibility_analysis",
    "node_generate_configuration",
    "node_compile_simulation",
    "node_generate_verification_plan",
    "node_generate_test_scenarios",
    "node_execute_simulations",
    "node_run_verification",
    "compute_model_hash",
]