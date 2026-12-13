"""Power-meter helpers for Wallbox Power Boost / Eco-Smart data.

This module is deliberately Home-Assistant-free so the parsing and energy
accounting rules can be unit-tested directly. The charger exposes the attached
power meter through BAPI method ``r_dca``. Live validation on a single-phase
Pulsar Plus established that ``p*`` is signed active power in watts:
positive means import from the grid and negative means export to the grid.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any, Callable

PHASE_KEYS = ("l1", "l2", "l3")
METER_ABSENT_ERROR_CODE = 4
DEFAULT_MAX_INTEGRATION_GAP_S = 60.0


def _number(value: Any) -> float | None:
    """Return a finite numeric value, rejecting bools/text/NaN/infinity."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _error_details(response: dict[str, Any]) -> tuple[int | None, str | None]:
    """Extract a BAPI error code/message from known response shapes."""
    error = response.get("error")
    if isinstance(error, dict):
        code = error.get("code")
        message = error.get("message")
    else:
        code = response.get("code")
        message = response.get("message")

    try:
        code_int = int(code) if code is not None else None
    except (TypeError, ValueError):
        code_int = None
    return code_int, str(message) if message is not None else None


@dataclass(frozen=True)
class MeterSample:
    """One normalized power-meter sample."""

    powers_w: tuple[float | None, float | None, float | None]
    currents_a: tuple[float | None, float | None, float | None]
    voltages_v: tuple[float | None, float | None, float | None]
    lifetime_energy_wh: float | None
    active_phases: tuple[str, ...]
    raw: dict[str, Any]

    @property
    def net_power_w(self) -> float | None:
        """Signed net grid power; positive import, negative export."""
        values = [value for value in self.powers_w if value is not None]
        if not values:
            return None
        return sum(values)

    @property
    def import_power_w(self) -> float | None:
        """Positive-only grid import power."""
        net = self.net_power_w
        return max(net, 0.0) if net is not None else None

    @property
    def export_power_w(self) -> float | None:
        """Positive-only grid export power."""
        net = self.net_power_w
        return max(-net, 0.0) if net is not None else None

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-like representation for coordinator data."""
        return {
            "net_power_w": self.net_power_w,
            "import_power_w": self.import_power_w,
            "export_power_w": self.export_power_w,
            "lifetime_energy_wh": self.lifetime_energy_wh,
            "power_w": dict(zip(PHASE_KEYS, self.powers_w, strict=True)),
            "current_a": dict(zip(PHASE_KEYS, self.currents_a, strict=True)),
            "voltage_v": dict(zip(PHASE_KEYS, self.voltages_v, strict=True)),
            "active_phases": list(self.active_phases),
            "raw": dict(self.raw),
        }


@dataclass(frozen=True)
class MeterParseResult:
    """Result of parsing one ``r_dca`` response."""

    sample: MeterSample | None = None
    absent: bool = False
    error_code: int | None = None
    error_message: str | None = None

    @property
    def ok(self) -> bool:
        """Whether a usable meter sample was decoded."""
        return self.sample is not None


def parse_meter_response(response: Any) -> MeterParseResult:
    """Parse one BAPI ``r_dca`` response.

    A missing meter is normally reported as BAPI error code 4. Malformed or
    empty responses are invalid but are not treated as proof that the meter is
    absent, because they can also result from a marginal BLE link or firmware
    variation.
    """
    if response is None:
        return MeterParseResult(error_message="no response")
    if not isinstance(response, dict):
        return MeterParseResult(error_message="response is not an object")

    error_code, error_message = _error_details(response)
    if error_code is not None or "error" in response:
        return MeterParseResult(
            absent=error_code == METER_ABSENT_ERROR_CODE,
            error_code=error_code,
            error_message=error_message,
        )

    powers = tuple(_number(response.get(f"p{idx}")) for idx in range(1, 4))
    currents_da = tuple(_number(response.get(f"c{idx}")) for idx in range(1, 4))
    voltages = tuple(_number(response.get(f"v{idx}")) for idx in range(1, 4))
    lifetime_wh = _number(response.get("e"))

    if not any(
        value is not None
        for value in (*powers, *currents_da, *voltages, lifetime_wh)
    ):
        return MeterParseResult(error_message="no recognizable meter fields")

    # Currents are reported in deci-amps. Their sign can be misleading around
    # zero net power, so they are retained only as diagnostic measurements.
    currents = tuple(
        value / 10.0 if value is not None else None for value in currents_da
    )

    active: list[str] = []
    for idx, phase in enumerate(PHASE_KEYS):
        voltage = voltages[idx]
        power = powers[idx]
        current = currents[idx]
        if voltage is not None and abs(voltage) >= 20.0:
            active.append(phase)
        elif power is not None and abs(power) > 0.5:
            active.append(phase)
        elif current is not None and abs(current) > 0.05:
            active.append(phase)

    return MeterParseResult(
        sample=MeterSample(
            powers_w=powers,  # type: ignore[arg-type]
            currents_a=currents,  # type: ignore[arg-type]
            voltages_v=voltages,  # type: ignore[arg-type]
            lifetime_energy_wh=lifetime_wh,
            active_phases=tuple(active),
            raw=dict(response),
        )
    )


def split_power_interval(
    start_power_w: float, end_power_w: float, elapsed_s: float
) -> tuple[float, float]:
    """Integrate one power interval into import/export Wh.

    Power is linearly interpolated between the two samples. If the interpolated
    power crosses zero inside the interval, the crossing time is calculated and
    the two triangular areas are assigned to the correct direction.
    """
    if elapsed_s <= 0:
        return 0.0, 0.0
    if not all(math.isfinite(value) for value in (start_power_w, end_power_w)):
        return 0.0, 0.0

    if start_power_w >= 0 and end_power_w >= 0:
        return (start_power_w + end_power_w) / 2.0 * elapsed_s / 3600.0, 0.0
    if start_power_w <= 0 and end_power_w <= 0:
        return 0.0, -(start_power_w + end_power_w) / 2.0 * elapsed_s / 3600.0

    # Exactly one endpoint is positive and the other negative. The fraction of
    # the interval on the start-power side of the zero crossing is proportional
    # to the start magnitude over the total endpoint magnitude.
    total_magnitude = abs(start_power_w) + abs(end_power_w)
    if total_magnitude == 0:
        return 0.0, 0.0
    start_side_s = elapsed_s * abs(start_power_w) / total_magnitude
    end_side_s = elapsed_s - start_side_s
    start_area_wh = abs(start_power_w) * start_side_s / 2.0 / 3600.0
    end_area_wh = abs(end_power_w) * end_side_s / 2.0 / 3600.0

    import_wh = 0.0
    export_wh = 0.0
    if start_power_w > 0:
        import_wh += start_area_wh
    else:
        export_wh += start_area_wh
    if end_power_w > 0:
        import_wh += end_area_wh
    else:
        export_wh += end_area_wh
    return import_wh, export_wh


class DirectionalEnergyAccumulator:
    """Persistent cumulative import/export energy accumulator.

    The accumulator intentionally does not carry a power sample across a long
    measurement gap. Doing so would invent energy consumption/generation for a
    period in which the meter was not observable.
    """

    def __init__(
        self,
        max_gap_s: float = DEFAULT_MAX_INTEGRATION_GAP_S,
        time_source: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_gap_s = float(max_gap_s)
        self._time_source = time_source
        self.import_wh = 0.0
        self.export_wh = 0.0
        self.intervals_integrated = 0
        self.intervals_discarded = 0
        self._last_power_w: float | None = None
        self._last_timestamp: float | None = None
        self._dirty = False

    @property
    def dirty(self) -> bool:
        """Whether counters changed since they were last marked clean."""
        return self._dirty

    def mark_clean(self) -> None:
        """Mark the current counter state as persisted."""
        self._dirty = False

    def restore(self, import_wh: Any, export_wh: Any) -> bool:
        """Restore counter values. Returns True when both values were valid."""
        import_value = _number(import_wh)
        export_value = _number(export_wh)
        if (
            import_value is None
            or export_value is None
            or import_value < 0
            or export_value < 0
        ):
            return False
        self.import_wh = import_value
        self.export_wh = export_value
        self._last_power_w = None
        self._last_timestamp = None
        self._dirty = False
        return True

    def as_dict(self) -> dict[str, float]:
        """Return the state that needs to be persisted."""
        return {
            "import_wh": self.import_wh,
            "export_wh": self.export_wh,
        }

    def process(self, power_w: Any, timestamp: float | None = None) -> bool:
        """Process one signed net-power sample.

        Returns True when the sample became part of the accumulation baseline.
        The first sample after startup, restore, or a long gap establishes a new
        baseline but contributes no energy by itself.
        """
        power = _number(power_w)
        if power is None:
            return False
        now = self._time_source() if timestamp is None else float(timestamp)

        if self._last_power_w is None or self._last_timestamp is None:
            self._last_power_w = power
            self._last_timestamp = now
            return True

        elapsed = now - self._last_timestamp
        if elapsed <= 0:
            # Non-monotonic or duplicate timestamps are not energy-bearing;
            # refresh the baseline so the next valid sample is usable.
            self._last_power_w = power
            self._last_timestamp = now
            return True

        if elapsed > self.max_gap_s:
            self.intervals_discarded += 1
        else:
            import_wh, export_wh = split_power_interval(
                self._last_power_w, power, elapsed
            )
            if import_wh or export_wh:
                self.import_wh += import_wh
                self.export_wh += export_wh
                self._dirty = True
            self.intervals_integrated += 1

        self._last_power_w = power
        self._last_timestamp = now
        return True
