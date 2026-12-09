from pathlib import Path

import numpy as np
import pytest
from bldc.foc import save_plot, simulate_foc


def test_speed_tracks_and_id_stays_near_zero():
    ref = 200.0
    result = simulate_foc(omega_ref=ref, t_end=0.45, dt=2e-5)
    tail = result["omega"][-800:]
    assert tail.mean() == pytest.approx(ref, rel=0.08)
    assert np.mean(np.abs(result["id"][-800:])) < 0.3
    # Steady torque covers friction plus the load.
    assert result["torque"][-1] > 0.0


def test_plot_writes_a_png(tmp_path: Path):
    result = simulate_foc(t_end=0.05, dt=5e-5)
    path = tmp_path / "foc.png"
    save_plot(result, path)
    assert path.stat().st_size > 1000
