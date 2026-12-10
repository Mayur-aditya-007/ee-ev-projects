"""Teaching models for six-step BLDC and a simplified FOC speed loop."""

from bldc.foc import PmsmParams, simulate_foc
from bldc.sixstep import MotorParams, phase_shapes, simulate_sixstep, trap_unit

__all__ = [
    "MotorParams",
    "PmsmParams",
    "phase_shapes",
    "simulate_foc",
    "simulate_sixstep",
    "trap_unit",
]
