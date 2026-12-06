from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple, Union
from embetwin.core.models import TraceEntry


class TraceRecorder:
    """Records and manages execution traces from the simulation.

    Each trace entry captures the simulation state at a specific point in time,
    including the event, current state, inputs, outputs, and variables.

    Supports JSON serialization of traces.
    """

    def __init__(self):
        self._entries: List[TraceEntry] = []

    def record(self, entry: TraceEntry) -> None:
        """Record a trace entry.

        Args:
            entry: The trace entry to record
        """
        self._entries.append(entry)

    def record_entry(
        self,
        time: float,
        event: str,
        state: Optional[str],
        inputs: Dict[str, Any],
        outputs: Dict[str, Any],
        variables: Dict[str, Any],
        transition: Optional[str] = None,
        description: str = "",
    ) -> None:
        """Record a trace entry with the given details.

        Args:
            time: Simulation timestamp
            event: Event identifier
            state: Current state
            inputs: Input values
            outputs: Output values
            variables: Internal variable values
            transition: Transition information (optional)
            description: Human-readable description
        """
        entry = TraceEntry(
            time=time,
            event=event,
            state=state,
            inputs=inputs,
            outputs=outputs,
            variables=variables,
            transition=transition,
            description=description,
        )
        self._entries.append(entry)

    def get_entries(self) -> List[TraceEntry]:
        """Get all recorded trace entries.

        Returns:
            List of TraceEntry objects
        """
        return self._entries

    def get_timeline(self) -> List[Dict[str, Any]]:
        """Get all trace entries as dictionaries (for JSON export).

        Returns:
            List of dictionaries suitable for JSON serialization
        """
        return [entry.to_dict() for entry in self._entries]

    def filter_by_event(self, event_name: str) -> List[TraceEntry]:
        """Filter trace entries by event name.

        Args:
            event_name: Name of the event to filter by

        Returns:
            List of trace entries matching the event name
        """
        return [e for e in self._entries if e.event == event_name]

    def filter_by_time_range(
        self, start_time: float, end_time: float
    ) -> List[TraceEntry]:
        """Filter trace entries by time range.

        Args:
            start_time: Start of time range (inclusive)
            end_time: End of time range (inclusive)

        Returns:
            List of trace entries within the time range
        """
        return [
            e for e in self._entries
            if start_time <= e.time <= end_time
        ]

    def to_json(self) -> str:
        """Export traces as JSON string.

        Returns:
            JSON-serialized trace data
        """
        import json
        return json.dumps([entry.to_dict() for entry in self._entries], indent=2)

    def to_file(self, filepath: str) -> None:
        """Export traces to a JSON file.

        Args:
            filepath: Path to write the JSON file
        """
        import json
        with open(filepath, "w") as f:
            json.dump([entry.to_dict() for entry in self._entries], f, indent=2)


# Pre-configured trace recorder for the simulation engine
_engine_trace_recorder: Optional[TraceRecorder] = None


def set_engine_trace_recorder(recorder: TraceRecorder) -> None:
    """Set the trace recorder for the simulation engine.

    Args:
        recorder: The TraceRecorder instance to use
    """
    global _engine_trace_recorder
    _engine_trace_recorder = recorder


def get_engine_trace_recorder() -> Optional[TraceRecorder]:
    """Get the current engine trace recorder.

    Returns:
        The current TraceRecorder instance, or None
    """
    return _engine_trace_recorder