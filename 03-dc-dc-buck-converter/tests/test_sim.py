from pathlib import Path

import numpy as np
import pytest
from buck.design import BuckSpec, design_buck
from buck.simulate import save_plot, simulate_averaged, simulate_switching


def test_open_loop_averaged_settles_at_d_times_vin():
    result = simulate_averaged(
        vin=12.0,
        duty=5.0 / 12.0,
        closed_loop=False,
        t_end=0.006,
        dt=1e-6,
        rload=2.5,
    )
    tail = result["vout"][-1000:]
    assert tail.mean() == pytest.approx(5.0, abs=0.15)
    assert np.all(result["duty"] == pytest.approx(5.0 / 12.0))


def test_closed_loop_holds_five_volts():
    result = simulate_averaged(closed_loop=True, vout_target=5.0, t_end=0.02, dt=1e-6)
    tail = result["vout"][-1000:]
    assert tail.mean() == pytest.approx(5.0, abs=0.05)
    assert result["duty"][-1] == pytest.approx(5.0 / 12.0, abs=0.02)


def test_switching_async_mean_is_near_the_design_target():
    spec = BuckSpec(vin=12, vout=5, iout=2, fsw=100e3, vf=0.4)
    design = design_buck(spec)
    result = simulate_switching(
        vin=12,
        duty=design.duty,
        fsw=100e3,
        vf=0.4,
        rload=2.5,
        t_end=0.003,
        dt=2e-7,
    )
    tail = result["vout"][int(0.7 * len(result["vout"])) :]
    assert tail.mean() == pytest.approx(5.0, abs=0.35)
    assert tail.std() < 0.15


def test_plot_writes_a_png(tmp_path: Path):
    result = simulate_averaged(t_end=0.002, dt=2e-6, closed_loop=True)
    path = tmp_path / "buck.png"
    save_plot(result, path, "test plot")
    assert path.stat().st_size > 1000
