"""Open-circuit voltage tables.

``teaching_ocv`` has a clear slope so the filter tests have a voltage signal.
``lfp_like_ocv`` is a sketched LiFePO4 shape (flat through the middle). Neither
table is a fit to CALCE or to Plett's cell. Replace ``teaching_ocv`` with
``average_ocv_curves`` applied to the CALCE low-current test before quoting a
model voltage error.
"""

from __future__ import annotations

import numpy as np


class OcvCurve:
    """Piecewise-linear OCV(z). z is state of charge in [0, 1]."""

    def __init__(self, soc: np.ndarray, voltage: np.ndarray) -> None:
        soc = np.asarray(soc, dtype=float)
        voltage = np.asarray(voltage, dtype=float)
        if soc.ndim != 1 or soc.shape != voltage.shape or soc.size < 2:
            raise ValueError("soc and voltage must be 1-D and the same length, at least 2")
        if np.any(np.diff(soc) <= 0):
            raise ValueError("soc breakpoints must be strictly increasing")
        self.soc = soc
        self.voltage = voltage

    def ocv(self, z: float) -> float:
        return float(np.interp(z, self.soc, self.voltage))

    def docv_dz(self, z: float) -> float:
        """Slope of the segment that contains z. End segments are reused outside the table."""
        z_clip = float(np.clip(z, self.soc[0], self.soc[-1]))
        index = int(np.searchsorted(self.soc, z_clip, side="right") - 1)
        index = min(max(index, 0), self.soc.size - 2)
        dz = self.soc[index + 1] - self.soc[index]
        return float((self.voltage[index + 1] - self.voltage[index]) / dz)


def teaching_ocv() -> OcvCurve:
    """Stand-in curve with enough slope for a filter self-check. Not a datasheet."""
    soc = np.array([0.0, 0.1, 0.2, 0.4, 0.6, 0.8, 0.9, 1.0])
    voltage = np.array([3.00, 3.40, 3.55, 3.70, 3.85, 4.00, 4.10, 4.20])
    return OcvCurve(soc, voltage)


def lfp_like_ocv() -> OcvCurve:
    """Sketch of an LFP plateau. Not identified from the A123 files."""
    soc = np.array([0.0, 0.05, 0.10, 0.20, 0.50, 0.80, 0.90, 0.95, 1.0])
    voltage = np.array([2.50, 3.00, 3.20, 3.28, 3.30, 3.32, 3.35, 3.42, 3.60])
    return OcvCurve(soc, voltage)


def average_ocv_curves(
    soc_charge: np.ndarray,
    v_charge: np.ndarray,
    soc_discharge: np.ndarray,
    v_discharge: np.ndarray,
    grid: np.ndarray | None = None,
) -> OcvCurve:
    """Average a charge curve and a discharge curve onto one SoC grid.

    Plett's OCV is this kind of average, so hysteresis is left out of the
    1-RC model on purpose. The grid defaults to 51 points from 0 to 1.
    """
    if grid is None:
        grid = np.linspace(0.0, 1.0, 51)
    grid = np.asarray(grid, dtype=float)
    v_c = np.interp(grid, soc_charge, v_charge)
    v_d = np.interp(grid, soc_discharge, v_discharge)
    return OcvCurve(grid, 0.5 * (v_c + v_d))
