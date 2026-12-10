import math

import numpy as np
import pytest
from ekfsoc.model import CellParams, capacity_as_from_discharge, fit_rc, simulate_ecm
from ekfsoc.ocv import average_ocv_curves, lfp_like_ocv, teaching_ocv


def test_one_step_matches_the_difference_equation():
    ocv = teaching_ocv()
    params = CellParams(r0=0.01, r1=0.02, c1=100.0, q_as=3600.0, eta=1.0)
    time = np.array([0.0, 1.0])
    current = np.array([1.0, 0.5])
    out = simulate_ecm(time, current, ocv, params, z0=0.8, i_r1_0=0.1)
    a = math.exp(-1.0 / (0.02 * 100.0))
    z = 0.8 - 1.0 * 1.0 / 3600.0
    i_r1 = a * 0.1 + (1.0 - a) * 1.0
    assert out["soc"][0] == pytest.approx(0.8)
    assert out["soc"][1] == pytest.approx(z)
    assert out["i_r1"][1] == pytest.approx(i_r1)
    assert out["voltage"][1] == pytest.approx(ocv.ocv(z) - 0.02 * i_r1 - 0.01 * 0.5)


def test_ocv_slope_and_lfp_plateau():
    curve = teaching_ocv()
    assert curve.ocv(0.5) == pytest.approx(3.775)
    assert curve.docv_dz(0.5) == pytest.approx((3.85 - 3.70) / 0.2)
    lfp = lfp_like_ocv()
    assert lfp.docv_dz(0.5) < 0.1


def test_average_of_charge_and_discharge():
    soc = np.array([0.0, 1.0])
    averaged = average_ocv_curves(soc, np.array([3.0, 4.0]), soc, np.array([2.8, 3.8]))
    assert averaged.ocv(0.5) == pytest.approx(3.4)


def test_capacity_integral_and_rc_fit_on_a_noiseless_trace():
    time = np.linspace(0.0, 100.0, 101)
    current = np.full_like(time, 1.5)
    assert capacity_as_from_discharge(time, current) == pytest.approx(150.0)
    truth = CellParams(r0=0.012, r1=0.02, c1=1500.0, q_as=8000.0)
    ocv = teaching_ocv()
    voltage = simulate_ecm(time, current, ocv, truth, z0=0.9)["voltage"]
    fitted, rmse = fit_rc(time, current, voltage, ocv, q_as=truth.q_as, z0=0.9)
    assert rmse < 1e-4
    assert fitted.r0 == pytest.approx(truth.r0, rel=0.05)
    assert fitted.r1 > 0.0 and fitted.c1 > 0.0
