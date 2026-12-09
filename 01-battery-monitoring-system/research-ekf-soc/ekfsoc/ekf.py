"""Extended Kalman filter for the 1-RC SoC model.

The time and measurement updates follow the layout of Table 1 in Plett,
Part 3 (J. Power Sources, 2004), for this reduced state. Process noise and
sensor noise are tuning knobs for the synthetic study. They are not the
covariances from the paper.

State x = [z, i_R1]. Input current is discharge-positive.

    x̂⁻_k = f(x̂⁺_{k-1}, i_{k-1})
    Σ⁻_k = A Σ⁺_{k-1} Aᵀ + Σ_w
    L_k  = Σ⁻ Cᵀ (C Σ⁻ Cᵀ + Σ_v)⁻¹
    x̂⁺   = x̂⁻ + L (v − g(x̂⁻, i_k))
    Σ⁺   = (I − L C) Σ⁻

A = [[1, 0], [0, a]], C = [dOCV/dz, −R1], both evaluated along the trajectory
(a depends on dt; dOCV/dz is evaluated at the predicted SoC). z is clamped to
[0, 1] after each update so the table lookup stays on the curve. The reported
band is 3 √Σ_zz, Plett's dynamic error bound for this scalar.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ekfsoc.model import CellParams
from ekfsoc.ocv import OcvCurve


@dataclass(frozen=True)
class Tuning:
    """Standard deviations, not variances. Σ uses the squares."""

    sigma_z0: float = 0.25
    sigma_ir0: float = 0.1
    sigma_w_z: float = 1e-4
    sigma_w_ir: float = 1e-2
    sigma_v: float = 5e-3


@dataclass(frozen=True)
class StepResult:
    soc: float
    sigma_z: float
    v_hat: float
    innovation: float

    @property
    def bound_3sigma(self) -> float:
        return 3.0 * self.sigma_z


class SocEKF:
    def __init__(
        self,
        ocv: OcvCurve,
        params: CellParams,
        z0: float,
        tuning: Tuning | None = None,
        i_r1_0: float = 0.0,
    ) -> None:
        self.ocv = ocv
        self.params = params
        self.tuning = tuning or Tuning()
        self.x = np.array([float(z0), float(i_r1_0)], dtype=float)
        t = self.tuning
        self.p = np.diag([t.sigma_z0**2, t.sigma_ir0**2]).astype(float)
        self._prev_i = 0.0
        self._started = False

    def predict(self, current_prev_a: float, dt_s: float) -> None:
        if dt_s < 0:
            raise ValueError("dt_s must be >= 0")
        if dt_s == 0.0:
            return
        a = float(np.exp(-dt_s / self.params.tau_s))
        z, i_r1 = self.x
        z = z - self.params.eta * dt_s * current_prev_a / self.params.q_as
        i_r1 = a * i_r1 + (1.0 - a) * current_prev_a
        self.x = np.array([_clamp(z), i_r1])
        state = np.array([[1.0, 0.0], [0.0, a]])
        process = np.diag([self.tuning.sigma_w_z**2, self.tuning.sigma_w_ir**2])
        self.p = state @ self.p @ state.T + process

    def update(self, voltage_v: float, current_a: float) -> StepResult:
        z, i_r1 = self.x
        slope = self.ocv.docv_dz(z)
        v_hat = self.ocv.ocv(z) - self.params.r1 * i_r1 - self.params.r0 * current_a
        c = np.array([[slope, -self.params.r1]])
        innov_var = float((c @ self.p @ c.T).item() + self.tuning.sigma_v**2)
        gain = (self.p @ c.T) / innov_var  # 2×1
        innovation = float(voltage_v - v_hat)
        self.x = self.x + gain.ravel() * innovation
        self.x[0] = _clamp(float(self.x[0]))
        eye = np.eye(2)
        self.p = (eye - gain @ c) @ self.p
        self.p = 0.5 * (self.p + self.p.T)
        return StepResult(
            soc=float(self.x[0]),
            sigma_z=float(np.sqrt(max(self.p[0, 0], 0.0))),
            v_hat=v_hat,
            innovation=innovation,
        )

    def step(self, current_a: float, voltage_v: float, dt_s: float) -> StepResult:
        """One sample. The first call only does the measurement update.

        Later calls time-update with the previous current across ``dt_s``, then
        measure with this sample's current and voltage.
        """
        if self._started:
            self.predict(self._prev_i, dt_s)
        result = self.update(voltage_v, current_a)
        self._prev_i = float(current_a)
        self._started = True
        return result


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return min(high, max(low, value))
