"""Reference implementation of the Sensor Interface.

Independent oracle implementing the asynchronous conversion process
without reusing the simulation engine's logic.
"""

from __future__ import annotations


class SensorInterfaceOracle:
    """Independent reference implementation of the sensor interface.

    Implements the exact same functional behavior as the model but
    with self-contained logic that does not depend on the simulation engine.
    """

    # States
    IDLE = "IDLE"
    CONVERTING = "CONVERTING"
    DATA_READY = "DATA_READY"
    ERROR = "ERROR"

    # ADC parameters
    ADC_RESOLUTION = 12  # bits
    INPUT_RANGE_MIN = 0.0  # volts
    INPUT_RANGE_MAX = 3.3  # volts
    OUTPUT_RANGE_MIN = 0  # digital
    OUTPUT_RANGE_MAX = 4095  # digital

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        """Reset the oracle to its documented initial state."""
        self._state = self.IDLE
        self._busy = False
        self._data_ready = False
        self._digital_value = 0
        self._analog_value = 0.0
        self._conversion_in_progress = False
        self._conversion_requested = False

    @property
    def state(self) -> str:
        """Current state of the sensor interface."""
        return self._state

    @property
    def data_ready(self) -> bool:
        """Conversion result ready flag."""
        return self._data_ready

    @property
    def busy(self) -> bool:
        """Sensor busy status."""
        return self._busy

    @property
    def digital_value(self) -> int:
        """Converted digital value (0-4095)."""
        return self._digital_value

    def set_analog_value(self, voltage: float) -> None:
        """Set the analog input voltage.

        Args:
            voltage: Voltage in range [0, 3.3] volts
        """
        if voltage < self.INPUT_RANGE_MIN or voltage > self.INPUT_RANGE_MAX:
            # Outside valid range - transition to error state
            self._state = self.ERROR
            self._busy = False
            self._data_ready = False
            self._digital_value = 0
            return

        self._analog_value = voltage
        # If not busy, a new conversion can be started
        if not self._busy and self._state == self.IDLE:
            self._start_conversion_internal()

    def start_conversion(self) -> None:
        """Request a conversion (start_conversion input)."""
        if self._state == self.IDLE and not self._busy:
            self._start_conversion_internal()
        elif self._state == self.IDLE and self._busy:
            # Conversion requested while busy - queue the request
            self._conversion_requested = True
        # If converting or in error, ignore new request until current completes

    def _start_conversion_internal(self) -> None:
        """Internal method to start a conversion sequence."""
        self._busy = True
        self._data_ready = False
        self._state = self.CONVERTING
        # Schedule conversion completion after 5 virtual time units
        # In this synchronous oracle, we immediately advance
        self._perform_conversion()

    def _perform_conversion(self) -> None:
        """Perform the analog-to-digital conversion.

        Converts the analog input voltage to a 12-bit digital value.
        Uses documented rounding and saturation policy.
        """
        analog = self._analog_value

        # Saturation: clamp to input range
        if analog <= self.INPUT_RANGE_MIN:
            digital = self.OUTPUT_RANGE_MIN  # 0
        elif analog >= self.INPUT_RANGE_MAX:
            digital = self.OUTPUT_RANGE_MAX  # 4095
        else:
            # Convert: digital = round(analog * 4095 / 3.3)
            # 4095 / 3.3 = 1240.909...
            raw = analog * (self.OUTPUT_RANGE_MAX / (self.INPUT_RANGE_MAX - self.INPUT_RANGE_MIN))
            # Round to nearest integer
            digital = round(raw)
            # Clamp just in case
            digital = max(self.OUTPUT_RANGE_MIN, min(self.OUTPUT_RANGE_MAX, digital))

        self._digital_value = digital
        self._data_ready = True
        self._busy = False
        self._state = self.DATA_READY

        # Process queued conversion request
        if self._conversion_requested:
            self._conversion_requested = False
            self._start_conversion_internal()

    def set_reset(self, reset_flag: bool) -> None:
        """Set the reset flag.

        Args:
            reset_flag: True to reset, False otherwise
        """
        if reset_flag:
            self.reset()

    def get_state(self) -> dict:
        """Get the current state of the oracle.

        Returns:
            Dictionary with all current values
        """
        return {
            "state": self._state,
            "data_ready": self._data_ready,
            "busy": self._busy,
            "digital_value": self._digital_value,
            "analog_value": self._analog_value,
            "state_details": {
                "conversion_counter": 0,  # Not tracked in this simplified oracle
            },
        }


# Convenience function for quick testing
def create_oracle() -> SensorInterfaceOracle:
    """Create a new sensor interface oracle instance."""
    return SensorInterfaceOracle()