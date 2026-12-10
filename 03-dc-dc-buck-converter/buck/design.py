"""Component calculator for a step-down converter.

The equations assume continuous conduction. Ripple current is set as a
fraction of the DC load current, which keeps the design in CCM when that
fraction is below 2.

Async duty solves Vout = D*Vin - (1-D)*Vf.
Sync duty uses the ideal relation Vout = D*Vin (MOSFET drops are left to the
loss estimate).

Nothing here is a lab measurement. ``estimate_losses`` is an analytical split
of conduction and a very rough switching term.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass


@dataclass(frozen=True)
class BuckSpec:
    vin: float
    vout: float
    iout: float
    fsw: float
    il_ripple_frac: float = 0.30
    v_ripple: float = 0.050
    esr: float = 0.010
    vf: float = 0.40
    topology: str = "async"


@dataclass(frozen=True)
class BuckDesign:
    duty: float
    inductance_h: float
    capacitance_f: float
    il_ripple_a: float
    i_peak_a: float
    i_rms_a: float
    ccm: bool
    v_ripple_esr: float


def design_buck(spec: BuckSpec) -> BuckDesign:
    if spec.topology not in ("async", "sync"):
        raise ValueError("topology must be 'async' or 'sync'")
    if spec.vin <= spec.vout:
        raise ValueError("vin must be greater than vout")
    if min(spec.iout, spec.fsw, spec.il_ripple_frac, spec.v_ripple) <= 0:
        raise ValueError("current, frequency, and ripple targets must be positive")
    if spec.esr < 0 or spec.vf < 0:
        raise ValueError("esr and vf must be >= 0")

    if spec.topology == "async":
        duty = (spec.vout + spec.vf) / (spec.vin + spec.vf)
    else:
        duty = spec.vout / spec.vin
    if not 0.0 < duty < 1.0:
        raise ValueError("computed duty is outside (0, 1)")

    il_ripple = spec.il_ripple_frac * spec.iout
    inductance = (spec.vin - spec.vout) * duty / (spec.fsw * il_ripple)
    v_ripple_esr = il_ripple * spec.esr
    if v_ripple_esr >= spec.v_ripple:
        raise ValueError("ESR ripple already exceeds the voltage-ripple budget")
    v_cap = spec.v_ripple - v_ripple_esr
    capacitance = il_ripple / (8.0 * spec.fsw * v_cap)
    # Triangular ripple on top of the DC current.
    i_rms = (spec.iout**2 + (il_ripple**2) / 12.0) ** 0.5
    return BuckDesign(
        duty=duty,
        inductance_h=inductance,
        capacitance_f=capacitance,
        il_ripple_a=il_ripple,
        i_peak_a=spec.iout + il_ripple / 2.0,
        i_rms_a=i_rms,
        ccm=il_ripple < 2.0 * spec.iout,
        v_ripple_esr=v_ripple_esr,
    )


def estimate_losses(
    spec: BuckSpec,
    design: BuckDesign,
    rds_on: float = 0.03,
    tr_tf_s: float = 50e-9,
    l_dcr: float = 0.08,
) -> dict[str, float | str]:
    """First-pass loss split. Replace rds_on, DCR, and switching times with the parts you buy."""
    duty = design.duty
    current = spec.iout
    p_out = spec.vout * current
    p_high_side = duty * current * current * rds_on
    if spec.topology == "async":
        p_rectifier = (1.0 - duty) * current * spec.vf
    else:
        p_rectifier = (1.0 - duty) * current * current * rds_on
    p_switching = 0.5 * spec.vin * current * tr_tf_s * spec.fsw
    p_inductor = current * current * l_dcr
    p_cap = (design.il_ripple_a**2) / 12.0 * spec.esr
    p_loss = p_high_side + p_rectifier + p_switching + p_inductor + p_cap
    return {
        "p_out_w": p_out,
        "p_high_side_w": p_high_side,
        "p_rectifier_w": p_rectifier,
        "p_switching_w": p_switching,
        "p_inductor_w": p_inductor,
        "p_capacitor_w": p_cap,
        "p_loss_w": p_loss,
        "efficiency": p_out / (p_out + p_loss),
        "note": "Analytical estimate, not a measurement.",
    }


def _print_design(spec: BuckSpec) -> None:
    design = design_buck(spec)
    losses = estimate_losses(spec, design)
    print(f"topology          {spec.topology}")
    print(f"duty              {design.duty:.4f}")
    print(f"inductor          {design.inductance_h * 1e6:.2f} uH")
    print(f"capacitor         {design.capacitance_f * 1e6:.2f} uF")
    print(f"inductor ripple   {design.il_ripple_a:.3f} A peak-to-peak")
    print(f"peak current      {design.i_peak_a:.3f} A")
    print(f"CCM               {design.ccm}")
    print(f"efficiency est.   {float(losses['efficiency']) * 100:.1f} %  ({losses['note']})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Size an ideal buck stage")
    parser.add_argument("--vin", type=float, default=12.0)
    parser.add_argument("--vout", type=float, default=5.0)
    parser.add_argument("--iout", type=float, default=2.0)
    parser.add_argument("--fsw", type=float, default=100e3)
    parser.add_argument("--ripple-frac", type=float, default=0.30)
    parser.add_argument("--v-ripple", type=float, default=0.05)
    parser.add_argument("--esr", type=float, default=0.01)
    parser.add_argument("--vf", type=float, default=0.40)
    parser.add_argument("--topology", choices=("async", "sync"), default="async")
    args = parser.parse_args(argv)
    _print_design(
        BuckSpec(
            vin=args.vin,
            vout=args.vout,
            iout=args.iout,
            fsw=args.fsw,
            il_ripple_frac=args.ripple_frac,
            v_ripple=args.v_ripple,
            esr=args.esr,
            vf=args.vf,
            topology=args.topology,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
