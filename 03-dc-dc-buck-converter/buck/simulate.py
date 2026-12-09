"""Averaged and switched buck models.

The averaged model is the one the tests rely on: ideal synchronous buck,
Vout = D * Vin in the steady state, plus an optional PI voltage loop.

The switched model adds an ideal diode (async) or a short during the off
interval (sync) and is what ``--plot`` draws. Both are simulations.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from buck.design import BuckSpec, design_buck


def simulate_averaged(
    vin: float = 12.0,
    vout_target: float = 5.0,
    inductance: float = 47e-6,
    capacitance: float = 100e-6,
    rload: float = 2.5,
    t_end: float = 0.008,
    dt: float = 1e-6,
    closed_loop: bool = False,
    duty: float | None = None,
    kp: float = 0.08,
    ki: float = 40.0,
) -> dict[str, np.ndarray]:
    steps = int(t_end / dt)
    t = np.zeros(steps)
    vout = np.zeros(steps)
    il = np.zeros(steps)
    duty_trace = np.zeros(steps)
    if duty is None:
        duty = vout_target / vin
    integ = 0.0
    v = 0.0
    i = 0.0
    for n in range(steps):
        if closed_loop:
            error = vout_target - v
            # Freeze the integrator while the duty command is against the rail.
            tentative = kp * error + ki * integ
            if 0.02 < tentative < 0.95:
                integ += error * dt
            duty_n = float(np.clip(kp * error + ki * integ, 0.02, 0.95))
        else:
            duty_n = duty
        di = (duty_n * vin - v) / inductance
        dv = (i - v / rload) / capacitance
        i += di * dt
        v += dv * dt
        t[n] = n * dt
        vout[n] = v
        il[n] = i
        duty_trace[n] = duty_n
    return {"t": t, "vout": vout, "il": il, "duty": duty_trace}


def simulate_switching(
    vin: float = 12.0,
    duty: float = 5.4 / 12.4,
    inductance: float = 47e-6,
    capacitance: float = 100e-6,
    rload: float = 2.5,
    fsw: float = 100e3,
    vf: float = 0.4,
    sync: bool = False,
    t_end: float = 0.004,
    dt: float = 1e-7,
) -> dict[str, np.ndarray]:
    steps = int(t_end / dt)
    period = 1.0 / fsw
    t = np.zeros(steps)
    vout = np.zeros(steps)
    il = np.zeros(steps)
    v = 0.0
    i = 0.0
    for n in range(steps):
        time = n * dt
        on = (time % period) < duty * period
        if on:
            vl = vin - v
        elif sync:
            vl = -v
        elif i > 0:
            vl = -vf - v
        else:
            i = 0.0
            vl = 0.0
        i += (vl / inductance) * dt
        if not sync and i < 0:
            i = 0.0
        v += ((i - v / rload) / capacitance) * dt
        if v < 0:
            v = 0.0
        t[n] = time
        vout[n] = v
        il[n] = i
    return {"t": t, "vout": vout, "il": il, "duty": np.full(steps, duty)}


def save_plot(result: dict[str, np.ndarray], path: Path, title: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 1, figsize=(8, 5), sharex=True)
    axes[0].plot(result["t"] * 1e3, result["vout"], color="#0f6e6e")
    axes[0].set_ylabel("Vout (V)")
    axes[0].set_title(title)
    axes[0].grid(True, alpha=0.3)
    axes[1].plot(result["t"] * 1e3, result["il"], color="#b86e00")
    axes[1].set_ylabel("Inductor current (A)")
    axes[1].set_xlabel("Time (ms)")
    axes[1].grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Simulate the 12 V to 5 V teaching buck")
    parser.add_argument("--plot", type=Path, default=Path("plots/buck_averaged.png"))
    parser.add_argument("--switching-plot", type=Path, default=Path("plots/buck_switching.png"))
    args = parser.parse_args(argv)

    spec = BuckSpec(vin=12, vout=5, iout=2, fsw=100e3)
    design = design_buck(spec)
    averaged = simulate_averaged(
        vin=spec.vin,
        vout_target=spec.vout,
        inductance=47e-6,
        capacitance=100e-6,
        rload=spec.vout / spec.iout,
        closed_loop=True,
        t_end=0.01,
    )
    switched = simulate_switching(
        vin=spec.vin,
        duty=design.duty,
        inductance=47e-6,
        capacitance=100e-6,
        rload=spec.vout / spec.iout,
        fsw=spec.fsw,
        vf=spec.vf,
        t_end=0.004,
    )
    save_plot(averaged, args.plot, "Averaged model, PI to 5 V (simulation)")
    save_plot(switched, args.switching_plot, "Switched async buck (simulation)")
    tail = averaged["vout"][-500:]
    print(f"averaged tail mean {tail.mean():.3f} V")
    print(f"wrote {args.plot} and {args.switching_plot}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
