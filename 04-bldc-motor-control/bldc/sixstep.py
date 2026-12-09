"""Six-step BLDC speed loop.

The electrical model is one conducting pair at a time. The phase with the
highest trapezoidal back-EMF is tied to the positive rail (through the duty
cycle), the phase with the lowest back-EMF is tied to the return, and the
third phase is open. That is the ideal hall alignment: real halls need the
same relationship, which is why the firmware table can be rotated if the
shaft turns the wrong way.

Parameters are a teaching motor, not a measurement of a particular 2212.
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np


def trap_unit(theta: float) -> float:
    """Unit back-EMF, zero crossing at theta = 0, flat ±1 for 120 degrees."""
    two_pi = 2.0 * math.pi
    x = math.fmod(theta, two_pi)
    if x < 0.0:
        x += two_pi
    half = math.pi / 6.0
    if x < half:
        return x / half
    if x < 5.0 * half:
        return 1.0
    if x < 7.0 * half:
        return 1.0 - (x - 5.0 * half) / half
    if x < 11.0 * half:
        return -1.0
    return -1.0 + (x - 11.0 * half) / half


@dataclass(frozen=True)
class MotorParams:
    r_phase: float = 0.5
    l_phase: float = 200e-6
    ke: float = 0.01
    inertia: float = 5e-5
    friction: float = 1e-4
    pole_pairs: int = 4
    vdc: float = 12.0


def phase_shapes(theta_e: float) -> tuple[float, float, float]:
    """Three trapezoids with the zero-sequence removed so they sum to 0.

    A raw 120°-flat trapezoid has a small common-mode piece. A star-connected
    winding cannot support that, so the phase-to-neutral back-EMF is the
    trapezoid minus the average of the three phases.
    """
    raw = (
        trap_unit(theta_e),
        trap_unit(theta_e - 2.0 * math.pi / 3.0),
        trap_unit(theta_e + 2.0 * math.pi / 3.0),
    )
    zero = (raw[0] + raw[1] + raw[2]) / 3.0
    return (raw[0] - zero, raw[1] - zero, raw[2] - zero)


def simulate_sixstep(
    omega_ref: float = 250.0,
    load_nm: float = 0.005,
    t_end: float = 0.35,
    dt: float = 2e-5,
    params: MotorParams | None = None,
    kp: float = 0.003,
    ki: float = 0.04,
    duty_max: float = 0.95,
) -> dict[str, np.ndarray]:
    motor = params or MotorParams()
    steps = int(t_end / dt)
    t = np.zeros(steps)
    omega = np.zeros(steps)
    torque = np.zeros(steps)
    duty_trace = np.zeros(steps)
    current = np.zeros(steps)
    ia = np.zeros(steps)
    ib = np.zeros(steps)
    ic = np.zeros(steps)
    theta = np.zeros(steps)

    w = 0.0
    i = 0.0
    theta_e = 0.2
    integ = 0.0
    for n in range(steps):
        error = omega_ref - w
        tentative = kp * error + ki * integ
        if 0.0 < tentative < duty_max:
            integ += error * dt
            integ = float(np.clip(integ, -200.0, 200.0))
        duty = float(np.clip(kp * error + ki * integ, 0.0, duty_max))

        fa, fb, fc = phase_shapes(theta_e)
        shape = (fa, fb, fc)
        hi = max(range(3), key=lambda idx: shape[idx])
        lo = min(range(3), key=lambda idx: shape[idx])
        currents = [0.0, 0.0, 0.0]
        if hi == lo:
            i = 0.0
            te = 0.0
        else:
            ea, eb, ec = (motor.ke * w * fa, motor.ke * w * fb, motor.ke * w * fc)
            v_applied = duty * motor.vdc
            e_diff = (ea, eb, ec)[hi] - (ea, eb, ec)[lo]
            di = (v_applied - e_diff - 2.0 * motor.r_phase * i) / (2.0 * motor.l_phase)
            i += di * dt
            currents[hi] = i
            currents[lo] = -i
            te = motor.ke * (fa * currents[0] + fb * currents[1] + fc * currents[2])
        w += (te - motor.friction * w - load_nm) / motor.inertia * dt
        theta_e += motor.pole_pairs * w * dt

        t[n] = n * dt
        omega[n] = w
        torque[n] = te
        duty_trace[n] = duty
        current[n] = i
        ia[n], ib[n], ic[n] = currents
        theta[n] = theta_e

    return {
        "t": t,
        "omega": omega,
        "torque": torque,
        "duty": duty_trace,
        "current": current,
        "ia": ia,
        "ib": ib,
        "ic": ic,
        "theta_e": theta,
    }


def save_plot(result: dict[str, np.ndarray], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(3, 1, figsize=(8, 7), sharex=True)
    axes[0].plot(result["t"], result["omega"], color="#0f6e6e")
    axes[0].set_ylabel("Speed (rad/s)")
    axes[0].set_title("Six-step speed loop (simulation, teaching motor)")
    axes[0].grid(True, alpha=0.3)
    axes[1].plot(result["t"], result["ia"], label="ia")
    axes[1].plot(result["t"], result["ib"], label="ib")
    axes[1].plot(result["t"], result["ic"], label="ic")
    axes[1].set_ylabel("Phase current (A)")
    axes[1].legend(loc="upper right")
    axes[1].grid(True, alpha=0.3)
    axes[2].plot(result["t"], result["duty"], color="#b86e00")
    axes[2].set_ylabel("Duty")
    axes[2].set_xlabel("Time (s)")
    axes[2].grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Simulate six-step BLDC speed control")
    parser.add_argument("--plot", type=Path, default=Path("plots/sixstep.png"))
    parser.add_argument("--omega-ref", type=float, default=250.0)
    parser.add_argument("--load", type=float, default=0.005)
    args = parser.parse_args(argv)
    result = simulate_sixstep(omega_ref=args.omega_ref, load_nm=args.load)
    tail = result["omega"][-500:]
    print(f"tail mean speed {tail.mean():.2f} rad/s (ref {args.omega_ref:.2f})")
    save_plot(result, args.plot)
    print(f"wrote {args.plot}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
