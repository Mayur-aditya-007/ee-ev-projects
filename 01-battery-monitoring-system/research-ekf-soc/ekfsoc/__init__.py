"""EKF state-of-charge study: an implementation of Plett's filter on a 1-RC model.

This is an implementation of the method, not a reproduction of the 2004 paper's
numerical results. Those used a LiPB HEV pack. This code is exercised on a
synthetic cell until CALCE A123 files are downloaded locally.
"""

from ekfsoc.coulomb import CoulombCounter
from ekfsoc.ekf import SocEKF, Tuning
from ekfsoc.model import CellParams, OcvCurve, simulate_ecm
from ekfsoc.ocv import lfp_like_ocv, teaching_ocv

__all__ = [
    "CellParams",
    "CoulombCounter",
    "OcvCurve",
    "SocEKF",
    "Tuning",
    "lfp_like_ocv",
    "simulate_ecm",
    "teaching_ocv",
]
