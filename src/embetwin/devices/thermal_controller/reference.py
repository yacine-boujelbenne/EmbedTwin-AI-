"""Reference implementation of the Thermal Controller.

This is an independent oracle that implements the thermal controller
behavior without reusing the simulation engine's transition logic.
It serves as the ground truth for verification tests.
"""

from __future__ import annotations


class ThermalControllerOracle:
    """Independent reference implementation of the thermal controller.

    Implements the exact same functional behavior as the model but
    with self-contained logic that does not depend on the simulation engine.
    """

    # States
    DISABLED = "DISABLED"
    IDLE = "IDLE"
    COOLING = "COOLING"
    ALARM = "ALARM"

    def __init__(self):
        # Reset to initial state
        self.reset()

    def reset(self) -> None:
        """Reset the oracle to its documented initial state."""
        self._state = self.DISABLED
        self._fan = False
        self._alarm = False
        self._temperature = 25.0
        self._fan_state = False
        self._alarm_state = False
        self._enabled = False

    @property
    def state(self) -> str:
        """Current state of the thermal controller."""
        return self._state

    @property
    def fan(self) -> bool:
        """Fan output."""
        return self._fan

    @property
    def alarm(self) -> bool:
        """Alarm output."""
        return self._alarm

    def set_temperature(self, temperature: float) -> None:
        """Set the ambient temperature.

        Args:
            temperature: Temperature in Celsius. Must be in range [-50, 100].
        """
        if temperature < -50.0 or temperature > 100.0:
            raise ValueError(f"Temperature {temperature} out of range [-50, 100]")
        self._temperature = temperature
        self._process_behavior()

    def set_enabled(self, enabled: bool) -> None:
        """Enable or disable the system.

        Args:
            enabled: True to enable, False to disable
        """
        self._enabled = enabled
        self._process_behavior()

    def set_reset(self, reset_flag: bool) -> None:
        """Set the reset flag.

        Args:
            reset_flag: True to reset, False otherwise
        """
        if reset_flag:
            self.reset()

    def _process_behavior(self) -> None:
        """Process the thermal controller behavioral logic.

        Implements the genuine hysteresis and state machine behavior.
        """
        # When disabled: Fan OFF, Alarm OFF, State DISABLED
        if not self._enabled:
            self._state = self.DISABLED
            self._fan = False
            self._alarm = False
            self._fan_state = False
            self._alarm_state = False
            return

        # When enabled - apply hysteresis and state machine logic
        temp = self._temperature

        # Hysteresis for fan control
        # Fan activates at >= 30°C
        # Fan deactivates at <= 27°C
        # Between 27°C and 30°C, preserve previous fan state

        if temp >= 30.0:
            # Activate fan
            self._fan = True
            self._fan_state = True
        elif temp <= 27.0:
            # Deactivate fan
            self._fan = False
            self._fan_state = False
        # Between 27 and 30: preserve previous fan state (hysteresis)

        # Alarm activation at >= 40°C
        if temp >= 40.0:
            self._alarm = True
            self._alarm_state = True
        elif temp < 40.0:
            # Deactivate alarm when temperature drops below 40°C
            # (hysteresis: only deactivate when below 40, not 30)
            self._alarm = False
            self._alarm_state = False

        # Determine overall state
        if self._alarm:
            self._state = self.ALARM
        elif self._fan:
            self._state = self.COOLING
        else:
            self._state = self.IDLE

    def get_state(self) -> dict:
        """Get the current state of the oracle.

        Returns:
            Dictionary with all current values
        """
        return {
            "state": self._state,
            "fan": self._fan,
            "alarm": self._alarm,
            "temperature": self._temperature,
            "fan_state": self._fan_state,
            "alarm_state": self._alarm_state,
            "enabled": self._enabled,
        }


# Convenience function for quick testing
def create_oracle() -> ThermalControllerOracle:
    """Create a new thermal controller oracle instance."""
    return ThermalControllerOracle()