"""Buck design equations and averaged / switched simulations."""

from buck.design import BuckDesign, BuckSpec, design_buck, estimate_losses
from buck.simulate import simulate_averaged, simulate_switching

__all__ = [
    "BuckDesign",
    "BuckSpec",
    "design_buck",
    "estimate_losses",
    "simulate_averaged",
    "simulate_switching",
]
