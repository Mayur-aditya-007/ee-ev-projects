"""Coulomb counting blended with an open-circuit-voltage lookup.

The ESP32 copy lives in ``firmware/src/soc.cpp``. Keep the table, the rest
current, and the blend time constant the same in both places.

The voltage table is a representative NMC/NCA 18650 shape so the firmware has
something sensible on day one. Replace it with the curve from the cell
datasheet (or a discharge log of the cells you actually buy) before quoting
SoC to anyone.
"""

from __future__ import annotations

# (cell voltage in volts, state of charge in percent). Strictly increasing.
OCV_TABLE_SOC: tuple[tuple[float, float], ...] = (
    (3.00, 0.0),
    (3.40, 5.0),
    (3.50, 10.0),
    (3.60, 20.0),
    (3.70, 35.0),
    (3.75, 50.0),
    (3.80, 60.0),
    (3.90, 75.0),
    (4.00, 85.0),
    (4.10, 95.0),
    (4.20, 100.0),
)

# Below this |current|, the pack is treated as resting and SoC is blended
# toward the OCV estimate. Positive current is discharge (out of the pack).
REST_CURRENT_A = 0.05
# Time constant of the rest blend. Independent of how often update() is called.
OCV_BLEND_TAU_S = 30.0


def soc_from_ocv(cell_v: float) -> float:
    """Interpolate the representative OCV curve. Clamped to 0..100 %."""
    table = OCV_TABLE_SOC
    if cell_v <= table[0][0]:
        return table[0][1]
    if cell_v >= table[-1][0]:
        return table[-1][1]
    for (v0, s0), (v1, s1) in zip(table, table[1:]):
        if v0 <= cell_v <= v1:
            frac = (cell_v - v0) / (v1 - v0)
            return s0 + frac * (s1 - s0)
    return table[-1][1]


class StateOfCharge:
    """Ampere-hour counter with a slow OCV correction at rest.

    ``soc`` stays ``None`` until the pack is observed at rest, so a boot under
    load does not invent a number.
    """

    def __init__(self, capacity_ah: float) -> None:
        if capacity_ah <= 0:
            raise ValueError("capacity_ah must be positive")
        self.capacity_ah = capacity_ah
        self.soc: float | None = None

    def update(self, current_a: float, dt_s: float, cell_v: float) -> float | None:
        if dt_s < 0:
            raise ValueError("dt_s must be >= 0")
        at_rest = abs(current_a) <= REST_CURRENT_A
        ocv_soc = soc_from_ocv(cell_v)
        if self.soc is None:
            if at_rest:
                self.soc = ocv_soc
            return self.soc

        delta = -current_a * dt_s / (self.capacity_ah * 3600.0) * 100.0
        self.soc = _clamp(self.soc + delta, 0.0, 100.0)
        if at_rest and dt_s > 0:
            alpha = min(1.0, dt_s / OCV_BLEND_TAU_S)
            self.soc = (1.0 - alpha) * self.soc + alpha * ocv_soc
        return self.soc


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))
