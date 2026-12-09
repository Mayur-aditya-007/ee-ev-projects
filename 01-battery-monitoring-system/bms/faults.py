"""Fault rules for the small-pack monitor.

Cutoff faults are OV, UV, OC, and OT. Cell imbalance is a warning: the starter
keeps the output on so a slightly mismatched pair can still be characterised.
A production protector would be allowed to open on a much larger delta; that
threshold is a later experiment, not a hard-coded claim.

Bit positions match the CAN ``FaultFlags`` signal in ``02-can-bus-network``.
"""

from __future__ import annotations

from dataclasses import dataclass

# Keep these literals identical to firmware/include/bms_config.h.
DEFAULT_CELL_OV_V = 4.20
DEFAULT_CELL_UV_V = 3.00
DEFAULT_DISCHARGE_OC_A = 5.0
DEFAULT_CHARGE_OC_A = 2.5
DEFAULT_OT_C = 60.0
DEFAULT_IMBALANCE_WARN_V = 0.10

FAULT_BITS = {"OV": 0, "UV": 1, "OC": 2, "OT": 3}


@dataclass(frozen=True)
class Limits:
    cell_ov_v: float = DEFAULT_CELL_OV_V
    cell_uv_v: float = DEFAULT_CELL_UV_V
    discharge_oc_a: float = DEFAULT_DISCHARGE_OC_A
    charge_oc_a: float = DEFAULT_CHARGE_OC_A
    ot_c: float = DEFAULT_OT_C
    imbalance_warn_v: float = DEFAULT_IMBALANCE_WARN_V


@dataclass(frozen=True)
class FaultReport:
    faults: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def cutoff(self) -> bool:
        return len(self.faults) > 0

    def bitmask(self) -> int:
        mask = 0
        for name in self.faults:
            bit = FAULT_BITS.get(name)
            if bit is not None:
                mask |= 1 << bit
        return mask


def evaluate(
    cells_v: list[float],
    current_a: float,
    temp_c: float,
    limits: Limits | None = None,
) -> FaultReport:
    """Evaluate one sample.

    ``current_a`` is positive when current leaves the pack (discharge).
    ``cells_v`` holds one voltage per series cell. Pass only cells that were
    actually measured; a missing sensor is the firmware's job and should force
    the relay off before this function is asked to judge the pack.
    """
    if not cells_v:
        raise ValueError("cells_v must contain at least one cell")
    limits = limits or Limits()
    faults: list[str] = []
    warnings: list[str] = []

    if any(v >= limits.cell_ov_v for v in cells_v):
        faults.append("OV")
    if any(v <= limits.cell_uv_v for v in cells_v):
        faults.append("UV")
    if current_a >= limits.discharge_oc_a or current_a <= -limits.charge_oc_a:
        faults.append("OC")
    if temp_c >= limits.ot_c:
        faults.append("OT")
    if max(cells_v) - min(cells_v) >= limits.imbalance_warn_v:
        warnings.append("IMBALANCE")

    return FaultReport(faults=tuple(faults), warnings=tuple(warnings))
