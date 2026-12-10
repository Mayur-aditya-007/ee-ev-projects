import ctypes
import subprocess
from pathlib import Path

import numpy as np
import pytest
from ekfsoc.calce import synthetic_profile
from ekfsoc.compare import degrade
from ekfsoc.ekf import SocEKF, Tuning
from ekfsoc.model import CellParams
from ekfsoc.ocv import teaching_ocv

ROOT = Path(__file__).resolve().parents[1]
CPP = ROOT / "firmware" / "ekf_step.cpp"
HEADER = ROOT / "firmware" / "ekf_step.h"


def test_cpp_step_matches_python(tmp_path: Path):
    library = tmp_path / "ekf_step.so"
    subprocess.run(
        ["g++", "-shared", "-fPIC", "-O2", "-I", str(HEADER.parent), str(CPP), "-o", str(library)],
        check=True,
    )
    lib = ctypes.CDLL(str(library))

    # Field order matches EkfSoc in ekf_step.h. Padding after the int matches g++.
    class EkfSoc(ctypes.Structure):
        _fields_ = [
            ("z", ctypes.c_double),
            ("i_r1", ctypes.c_double),
            ("p00", ctypes.c_double),
            ("p01", ctypes.c_double),
            ("p10", ctypes.c_double),
            ("p11", ctypes.c_double),
            ("prev_i", ctypes.c_double),
            ("started", ctypes.c_int),
            ("r0", ctypes.c_double),
            ("r1", ctypes.c_double),
            ("c1", ctypes.c_double),
            ("q_as", ctypes.c_double),
            ("eta", ctypes.c_double),
            ("var_w_z", ctypes.c_double),
            ("var_w_ir", ctypes.c_double),
            ("var_v", ctypes.c_double),
            ("ocv_z", ctypes.POINTER(ctypes.c_double)),
            ("ocv_v", ctypes.POINTER(ctypes.c_double)),
            ("n_ocv", ctypes.c_int),
        ]

    lib.ekf_soc_init.argtypes = [
        ctypes.POINTER(EkfSoc),
        ctypes.c_double,
        ctypes.c_double,
        ctypes.c_double,
        ctypes.c_double,
        ctypes.c_double,
        ctypes.c_double,
        ctypes.c_double,
        ctypes.c_double,
        ctypes.c_double,
        ctypes.c_double,
        ctypes.c_double,
        ctypes.c_double,
        ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(ctypes.c_double),
        ctypes.c_int,
    ]
    lib.ekf_soc_step.argtypes = [
        ctypes.POINTER(EkfSoc),
        ctypes.c_double,
        ctypes.c_double,
        ctypes.c_double,
        ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(ctypes.c_double),
    ]

    ocv = teaching_ocv()
    params = CellParams()
    tuning = Tuning()
    profile = synthetic_profile("dst", duration_s=80.0, params=params, ocv=ocv)
    noisy_i, noisy_v = degrade(
        profile.current_a, profile.voltage_v, np.random.default_rng(0), bias_a=0.02
    )
    z_points = np.ascontiguousarray(ocv.soc, dtype=np.float64)
    v_points = np.ascontiguousarray(ocv.voltage, dtype=np.float64)
    state = EkfSoc()
    lib.ekf_soc_init(
        ctypes.byref(state),
        0.7,
        0.0,
        params.r0,
        params.r1,
        params.c1,
        params.q_as,
        params.eta,
        tuning.sigma_z0,
        tuning.sigma_ir0,
        tuning.sigma_w_z,
        tuning.sigma_w_ir,
        tuning.sigma_v,
        z_points.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        v_points.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        z_points.size,
    )
    py = SocEKF(ocv, params, z0=0.7, tuning=tuning)
    soc_c = ctypes.c_double()
    sigma_c = ctypes.c_double()
    vhat_c = ctypes.c_double()
    for k in range(profile.time_s.size):
        dt = 0.0 if k == 0 else float(profile.time_s[k] - profile.time_s[k - 1])
        lib.ekf_soc_step(
            ctypes.byref(state),
            float(noisy_i[k]),
            float(noisy_v[k]),
            dt,
            ctypes.byref(soc_c),
            ctypes.byref(sigma_c),
            ctypes.byref(vhat_c),
        )
        py_step = py.step(float(noisy_i[k]), float(noisy_v[k]), dt)
        assert soc_c.value == pytest.approx(py_step.soc, abs=1e-9, rel=1e-9)
        assert sigma_c.value == pytest.approx(py_step.sigma_z, abs=1e-9, rel=1e-9)
        assert vhat_c.value == pytest.approx(py_step.v_hat, abs=1e-9, rel=1e-9)
