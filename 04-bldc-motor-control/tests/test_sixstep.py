import math
from pathlib import Path

import numpy as np
import pytest
from bldc.sixstep import phase_shapes, save_plot, simulate_sixstep, trap_unit


def test_back_emf_is_balanced_and_bounded():
    assert trap_unit(0.0) == pytest.approx(0.0)
    assert trap_unit(math.pi / 2.0) == pytest.approx(1.0)
    for step in range(72):
        theta = step * math.pi / 36.0
        fa, fb, fc = phase_shapes(theta)
        assert fa + fb + fc == pytest.approx(0.0, abs=1e-9)
        for value in (fa, fb, fc):
            # Removing the zero sequence pushes a flat top from 1 to 4/3.
            assert abs(value) <= (4.0 / 3.0) + 1e-9


def test_speed_loop_reaches_the_reference():
    ref = 250.0
    result = simulate_sixstep(omega_ref=ref, t_end=0.4, dt=2e-5)
    tail = result["omega"][-800:]
    assert tail.mean() == pytest.approx(ref, rel=0.12)
    assert result["omega"][0] < 50.0
    # Phase currents of a floating-neutral model sum to ~0.
    total = result["ia"] + result["ib"] + result["ic"]
    assert np.max(np.abs(total)) == pytest.approx(0.0, abs=1e-6)


def test_plot_writes_a_png(tmp_path: Path):
    result = simulate_sixstep(t_end=0.05, dt=5e-5)
    path = tmp_path / "sixstep.png"
    save_plot(result, path)
    assert path.stat().st_size > 1000
