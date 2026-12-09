"""1-RC Thevenin cell: a simplified form of Plett's ESC model.

Plett's Part 2 enhanced self-correcting model has a state of charge, one or
more filter states, and a hysteresis state. This version keeps a single RC
branch and drops hysteresis.

Discrete update, discharge current positive, sample i_{k-1} advancing the
state to time k:

    z[k]     = z[k-1] - eta * dt * i[k-1] / Q
    i_R1[k]  = a * i_R1[k-1] + (1 - a) * i[k-1]
    a        = exp(-dt / (R1 * C1))
    v[k]     = OCV(z[k]) - R1 * i_R1[k] - R0 * i[k]

Q is capacity in ampere-seconds. eta is coulombic efficiency, about 1.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares

from ekfsoc.ocv import OcvCurve


@dataclass(frozen=True)
class CellParams:
    """Ohm, ohm, farad, ampere-seconds, coulombic efficiency."""

    r0: float = 0.010
    r1: float = 0.015
    c1: float = 2000.0
    q_as: float = 2.3 * 3600.0
    eta: float = 1.0

    @property
    def tau_s(self) -> float:
        return self.r1 * self.c1


def _as_float_array(values: np.ndarray) -> np.ndarray:
    array = np.asarray(values, dtype=float)
    if array.ndim != 1:
        raise ValueError("time and current must be 1-D")
    return array


def simulate_ecm(
    time_s: np.ndarray,
    current_a: np.ndarray,
    ocv: OcvCurve,
    params: CellParams,
    z0: float = 1.0,
    i_r1_0: float = 0.0,
) -> dict[str, np.ndarray]:
    """Open-loop simulation. ``current_a`` is discharge-positive.

    State at sample k depends on the current at sample k-1. Terminal voltage
    at sample k uses the current at sample k. Sample 0 is the initial state.
    """
    time_s = _as_float_array(time_s)
    current_a = _as_float_array(current_a)
    if time_s.shape != current_a.shape:
        raise ValueError("time and current must have the same length")
    z = float(z0)
    i_r1 = float(i_r1_0)
    soc = np.empty(time_s.size)
    i_rc = np.empty(time_s.size)
    voltage = np.empty(time_s.size)
    for k, i_k in enumerate(current_a):
        if k > 0:
            dt = float(time_s[k] - time_s[k - 1])
            a = _pole(dt, params)
            z = z - params.eta * dt * float(current_a[k - 1]) / params.q_as
            i_r1 = a * i_r1 + (1.0 - a) * float(current_a[k - 1])
        soc[k] = z
        i_rc[k] = i_r1
        voltage[k] = ocv.ocv(z) - params.r1 * i_r1 - params.r0 * float(i_k)
    return {"soc": soc, "i_r1": i_rc, "voltage": voltage}


def _pole(dt: float, params: CellParams) -> float:
    if dt < 0:
        raise ValueError("dt must be >= 0")
    if dt == 0.0:
        return 1.0
    return float(np.exp(-dt / params.tau_s))


def capacity_as_from_discharge(time_s: np.ndarray, current_a: np.ndarray) -> float:
    """Ampere-seconds removed by a discharge-positive current trace.

    Use a single low-current discharge from full to empty. The integral is then
    the capacity the model should use. A mixed charge/discharge trace is not a
    capacity measurement.
    """
    time_s = _as_float_array(time_s)
    current_a = _as_float_array(current_a)
    if hasattr(np, "trapezoid"):
        return float(np.trapezoid(current_a, time_s))
    return float(np.trapz(current_a, time_s))  # noqa: NPY201


def fit_rc(
    time_s: np.ndarray,
    current_a: np.ndarray,
    voltage_v: np.ndarray,
    ocv: OcvCurve,
    q_as: float,
    eta: float = 1.0,
    z0: float = 1.0,
    x0: tuple[float, float, float] = (0.02, 0.02, 1000.0),
) -> tuple[CellParams, float]:
    """Fit R0, R1, C1 by nonlinear least squares on terminal voltage.

    Returns the fitted parameters and the voltage RMSE in volts. On CALCE data
    that RMSE is the number to write down. On synthetic data it only checks
    that the fitter can see the model it just simulated.
    """
    time_s = _as_float_array(time_s)
    current_a = _as_float_array(current_a)
    voltage_v = _as_float_array(voltage_v)

    def residual(theta: np.ndarray) -> np.ndarray:
        params = CellParams(
            r0=float(theta[0]),
            r1=float(theta[1]),
            c1=float(theta[2]),
            q_as=q_as,
            eta=eta,
        )
        predicted = simulate_ecm(time_s, current_a, ocv, params, z0=z0)["voltage"]
        return predicted - voltage_v

    result = least_squares(
        residual,
        np.array(x0, dtype=float),
        bounds=([1e-5, 1e-5, 1.0], [1.0, 1.0, 1.0e6]),
        xtol=1e-12,
        ftol=1e-12,
        max_nfev=60,
    )
    fitted = CellParams(
        r0=float(result.x[0]),
        r1=float(result.x[1]),
        c1=float(result.x[2]),
        q_as=q_as,
        eta=eta,
    )
    rmse = float(np.sqrt(np.mean(np.square(result.fun))))
    return fitted, rmse
