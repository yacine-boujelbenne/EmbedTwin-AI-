"""
Orchestration - Checkpoints

Checkpointing for the workflow state to enable recovery and auditing.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
import json
import os

from embetwin.orchestration.state import WorkflowState


class CheckpointManager:
    """
    Manages workflow checkpoints for recovery and auditing.

    Checkpoints are saved at each major workflow step to allow
    recovery from failures and to provide an audit trail.
    """

    def __init__(self, checkpoint_dir: str = "artifacts/checkpoints"):
        self.checkpoint_dir = checkpoint_dir
        os.makedirs(checkpoint_dir, exist_ok=True)

    def save_checkpoint(self, state: WorkflowState, step_name: str) -> str:
        """Save a workflow checkpoint."""
        checkpoint = {
            "run_id": state.run_id,
            "step": step_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "workflow_status": state.status.value,
            "current_step": state.current_step,
            "state_snapshot": state.model_dump(),
        }

        checkpoint_id = f"{state.run_id}_{step_name}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        checkpoint_path = os.path.join(self.checkpoint_dir, f"{checkpoint_id}.json")

        with open(checkpoint_path, "w") as f:
            json.dump(checkpoint, f, indent=2, default=str)

        return checkpoint_path

    def load_checkpoint(self, checkpoint_path: str) -> Optional[WorkflowState]:
        """Load a workflow checkpoint."""
        try:
            with open(checkpoint_path, "r") as f:
                data = json.load(f)
            return WorkflowState(**data["state_snapshot"])
        except Exception:
            return None

    def list_checkpoints(self, run_id: str = None) -> List[Dict[str, Any]]:
        """List all checkpoints, optionally filtered by run ID."""
        checkpoints = []
        for cp_file in os.listdir(self.checkpoint_dir):
            if cp_file.endswith(".json"):
                with open(os.path.join(self.checkpoint_dir, cp_file), "r") as f:
                    data = json.load(f)
                if run_id is None or data.get("run_id") == run_id:
                    checkpoints.append({
                        "checkpoint_id": data.get("run_id") + "_" + data.get("step"),
                        "run_id": data.get("run_id"),
                        "step": data.get("step"),
                        "timestamp": data.get("timestamp"),
                        "status": data.get("workflow_status"),
                    })
        return sorted(checkpoints, key=lambda x: x.get("timestamp", ""))

    def get_latest_checkpoint(self, run_id: str) -> Optional[Dict[str, Any]]:
        """Get the latest checkpoint for a run."""
        checkpoints = self.list_checkpoints(run_id)
        return checkpoints[-1] if checkpoints else None


def create_checkpoint_manager(checkpoint_dir: str = None) -> CheckpointManager:
    """Create a checkpoint manager."""
    if checkpoint_dir is None:
        checkpoint_dir = os.path.join("artifacts", "checkpoints")
    return CheckpointManager(checkpoint_dir)