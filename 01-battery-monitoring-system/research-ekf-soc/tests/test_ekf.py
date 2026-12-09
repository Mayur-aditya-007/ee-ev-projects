import numpy as np
import pytest
from ekfsoc.compare import run_case, run_suite, save_plots
from ekfsoc.ekf import SocEKF
from ekfsoc.model import CellParams
from ekfsoc.ocv import teaching_ocv


def test_positive_voltage_residual_increases_soc():
    ocv = teaching_ocv()
    params = CellParams()
    ekf = SocEKF(ocv, params, z0=0.6)
    v_hat = ocv.ocv(0.6)  # zero current, zero RC state
    step = ekf.step(current_a=0.0, voltage_v=v_hat + 0.05, dt_s=0.0)
    assert step.soc > 0.6
    assert step.sigma_z > 0.0
    assert step.bound_3sigma == pytest.approx(3.0 * step.sigma_z)


def test_ekf_beats_biased_coulomb_count_from_a_wrong_start():
    result = run_case("dst", duration_s=400.0, seed=1, z_true0=1.0, z_hat0=0.70)
    assert result.rmse_cc > 0.15
    assert result.rmse_ekf < 0.05
    assert result.rmse_ekf < result.rmse_cc
    assert result.t_conv_ekf_s is not None
    assert result.t_conv_ekf_s < 120.0


def test_suite_and_plots(tmp_path):
    results = run_suite(("dst", "us06", "fuds"), duration_s=180.0, seed=2)
    assert [item.name for item in results] == ["dst", "us06", "fuds"]
    assert all(item.source == "synthetic" for item in results)
    paths = save_plots(results, tmp_path)
    assert (tmp_path / "rmse_bars.png").stat().st_size > 1000
    assert len(paths) == 10
    assert np.all(np.isfinite(results[0].soc_ekf))
