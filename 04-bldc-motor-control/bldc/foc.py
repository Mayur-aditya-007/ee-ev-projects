"""Simplified PMSM speed loop in the dq frame.

This is the MATLAB/Simulink-style average model: PI speed → iq reference,
PI current with back-EMF decoupling, then the torque equation
Te = 1.5 * pole_pairs * lambda * iq. There is no PWM or SVM here. It shows
the control structure; the firmware in this folder is six-step, not FOC.
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class PmsmParams:
    r: float = 0.4
    inductance: float = 0.5e-3
    lambda_pm: float = 0.005
    pole_pairs: int = 4
    inertia: float = 5e-5
    friction: float = 1e-4
    vdc: float = 12.0


def _clamp_vector(vd: float, vq: float, limit: float) -> tuple[float, float]:
    mag = math.hypot(vd, vq)
    if mag <= limit or mag == 0.0:
        return vd, vq
    scale = limit / mag
    return vd * scale, vq * scale


def simulate_foc(
    omega_ref: float = 200.0,
    load_nm: float = 0.005,
    t_end: float = 0.4,
    dt: float = 2e-5,
    params: PmsmParams | None = None,
    kp_w: float = 0.08,
    ki_w: float = 1.2,
    kp_i: float = 0.5,
    ki_i: float = 400.0,
    iq_max: float = 3.0,
) -> dict[str, np.ndarray]:
    motor = params or PmsmParams()
    steps = int(t_end / dt)
    t = np.zeros(steps)
    omega = np.zeros(steps)
    iq_trace = np.zeros(steps)
    id_trace = np.zeros(steps)
    torque = np.zeros(steps)
    v_limit = motor.vdc / math.sqrt(3.0)

    w = 0.0
    id_ = 0.0
    iq = 0.0
    integ_w = 0.0
    integ_d = 0.0
    integ_q = 0.0
    for n in range(steps):
        speed_error = omega_ref - w
        iq_unlim = kp_w * speed_error + ki_w * integ_w
        if abs(iq_unlim) < iq_max:
            integ_w += speed_error * dt
        iq_ref = float(np.clip(kp_w * speed_error + ki_w * integ_w, -iq_max, iq_max))
        id_ref = 0.0

        we = motor.pole_pairs * w
        vd_ff = -we * motor.inductance * iq
        vq_ff = we * motor.inductance * id_ + we * motor.lambda_pm
        err_d = id_ref - id_
        err_q = iq_ref - iq
        vd_pi = kp_i * err_d + ki_i * integ_d
        vq_pi = kp_i * err_q + ki_i * integ_q
        vd, vq = _clamp_vector(vd_pi + vd_ff, vq_pi + vq_ff, v_limit)
        # Integrate only when the voltage vector is inside the limit.
        if math.hypot(vd_pi + vd_ff, vq_pi + vq_ff) <= v_limit:
            integ_d += err_d * dt
            integ_q += err_q * dt

        did = (vd - motor.r * id_ + we * motor.inductance * iq) / motor.inductance
        diq = (
            vq - motor.r * iq - we * motor.inductance * id_ - we * motor.lambda_pm
        ) / motor.inductance
        id_ += did * dt
        iq += diq * dt
        te = 1.5 * motor.pole_pairs * motor.lambda_pm * iq
        w += (te - motor.friction * w - load_nm) / motor.inertia * dt

        t[n] = n * dt
        omega[n] = w
        iq_trace[n] = iq
        id_trace[n] = id_
        torque[n] = te

    return {"t": t, "omega": omega, "iq": iq_trace, "id": id_trace, "torque": torque}


def save_plot(result: dict[str, np.ndarray], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 1, figsize=(8, 5), sharex=True)
    axes[0].plot(result["t"], result["omega"], color="#0f6e6e")
    axes[0].set_ylabel("Speed (rad/s)")
    axes[0].set_title("dq speed loop (simulation, not firmware)")
    axes[0].grid(True, alpha=0.3)
    axes[1].plot(result["t"], result["id"], label="id")
    axes[1].plot(result["t"], result["iq"], label="iq")
    axes[1].set_ylabel("Current (A)")
    axes[1].set_xlabel("Time (s)")
    axes[1].legend(loc="upper right")
    axes[1].grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Simulate a simplified FOC speed loop")
    parser.add_argument("--plot", type=Path, default=Path("plots/foc.png"))
    parser.add_argument("--omega-ref", type=float, default=200.0)
    args = parser.parse_args(argv)
    result = simulate_foc(omega_ref=args.omega_ref)
    tail = result["omega"][-500:]
    print(f"tail mean speed {tail.mean():.2f} rad/s (ref {args.omega_ref:.2f})")
    save_plot(result, args.plot)
    print(f"wrote {args.plot}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
