"""Coulomb-counting baseline.

The same state-of-charge update as the 1-RC model, with no voltage correction.
A wrong initial SoC stays wrong, and a current-sensor bias integrates into a
ramp. That is the comparison the EKF has to beat.
"""

from __future__ import annotations


class CoulombCounter:
    def __init__(self, z0: float, q_as: float, eta: float = 1.0) -> None:
        if q_as <= 0:
            raise ValueError("q_as must be positive")
        self.z = float(z0)
        self.q_as = float(q_as)
        self.eta = float(eta)

    def step(self, current_a: float, dt_s: float) -> float:
        """Advance across one sample interval.

        ``current_a`` is the current during that interval. The model uses i[k-1]
        to reach z[k], so pass the previous sample and the elapsed dt. The first
        sample has dt = 0 and does not move.
        """
        if dt_s < 0:
            raise ValueError("dt_s must be >= 0")
        self.z -= self.eta * dt_s * current_a / self.q_as
        self.z = min(1.0, max(0.0, self.z))
        return self.z
