"""Errors against a coulomb-count reference. No smoothing, no dropped samples."""

from __future__ import annotations

import numpy as np


def rmse(estimate: np.ndarray, truth: np.ndarray) -> float:
    error = np.asarray(estimate, dtype=float) - np.asarray(truth, dtype=float)
    return float(np.sqrt(np.mean(np.square(error))))


def max_abs_error(estimate: np.ndarray, truth: np.ndarray) -> float:
    error = np.asarray(estimate, dtype=float) - np.asarray(truth, dtype=float)
    return float(np.max(np.abs(error)))


def convergence_time_s(
    time_s: np.ndarray,
    estimate: np.ndarray,
    truth: np.ndarray,
    tolerance: float = 0.02,
    hold_s: float = 20.0,
) -> float | None:
    """First time |error| stays inside ``tolerance`` for ``hold_s`` seconds.

    None means it never held. The definition is part of the write-up: 2% of
    SoC, held for 20 s, not a number from the paper.
    """
    time_s = np.asarray(time_s, dtype=float)
    error = np.abs(np.asarray(estimate, dtype=float) - np.asarray(truth, dtype=float))
    inside = error <= tolerance
    for index in range(time_s.size):
        if not inside[index]:
            continue
        horizon = time_s[index] + hold_s
        window = inside[(time_s >= time_s[index]) & (time_s <= horizon)]
        if window.size and bool(np.all(window)):
            return float(time_s[index])
    return None
