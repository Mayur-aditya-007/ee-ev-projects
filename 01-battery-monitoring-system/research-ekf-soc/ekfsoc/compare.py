"""Run coulomb counting and the EKF on the same noisy current and voltage.

The clean current is the reference, coulomb-counted from the known initial
SoC. The estimators see that current plus a bias and Gaussian noise, and the
voltage plus Gaussian noise. Defaults are a stand-in for an INA219-class
sense path (+20 mA bias, 10 mA and 5 mV noise). Replace them with a measured
noise figure before calling the study a sensor result.

Printed RMSE on ``--synthetic`` is a self-check of this code. It is not a
CALCE result and it is not a result from Plett's paper. The README table
stays TBD until those files have been run.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ekfsoc.calce import PROFILE_NAMES, load_profile
from ekfsoc.coulomb import CoulombCounter
from ekfsoc.ekf import SocEKF, Tuning
from ekfsoc.metrics import convergence_time_s, max_abs_error, rmse
from ekfsoc.model import CellParams
from ekfsoc.ocv import OcvCurve, lfp_like_ocv, teaching_ocv


@dataclass(frozen=True)
class CaseResult:
    name: str
    source: str
    time_s: np.ndarray
    soc_true: np.ndarray
    soc_ekf: np.ndarray
    soc_cc: np.ndarray
    sigma_z: np.ndarray
    voltage_meas: np.ndarray
    voltage_hat: np.ndarray
    rmse_ekf: float
    rmse_cc: float
    max_ekf: float
    max_cc: float
    t_conv_ekf_s: float | None
    cc_end_error: float


def degrade(
    current_a: np.ndarray,
    voltage_v: np.ndarray,
    rng: np.random.Generator,
    bias_a: float = 0.020,
    sigma_i: float = 0.010,
    sigma_v: float = 0.005,
) -> tuple[np.ndarray, np.ndarray]:
    noisy_i = current_a + bias_a + rng.normal(0.0, sigma_i, size=current_a.shape)
    noisy_v = voltage_v + rng.normal(0.0, sigma_v, size=voltage_v.shape)
    return noisy_i, noisy_v


def run_case(
    name: str = "dst",
    source: str = "synthetic",
    data_dir: Path | None = None,
    z_true0: float = 1.0,
    z_hat0: float = 0.70,
    duration_s: float = 600.0,
    seed: int = 0,
    bias_a: float = 0.020,
    sigma_i: float = 0.010,
    sigma_v: float = 0.005,
    params: CellParams | None = None,
    ocv: OcvCurve | None = None,
    tuning: Tuning | None = None,
) -> CaseResult:
    params = params or CellParams()
    ocv = ocv or teaching_ocv()
    profile = load_profile(
        name,
        source=source,
        data_dir=data_dir,
        duration_s=duration_s,
        params=params,
        ocv=ocv,
        z0=z_true0,
    )
    if profile.soc_true is None:
        # Lab current, known start. This is the reference the plan describes.
        truth = _open_loop_soc(profile.time_s, profile.current_a, params, z_true0)
    else:
        truth = profile.soc_true
    rng = np.random.default_rng(seed)
    noisy_i, noisy_v = degrade(
        profile.current_a,
        profile.voltage_v,
        rng,
        bias_a=bias_a,
        sigma_i=sigma_i,
        sigma_v=sigma_v,
    )
    ekf = SocEKF(ocv, params, z0=z_hat0, tuning=tuning)
    counter = CoulombCounter(z_hat0, params.q_as, params.eta)
    soc_ekf = np.empty(profile.time_s.size)
    sigma = np.empty(profile.time_s.size)
    v_hat = np.empty(profile.time_s.size)
    soc_cc = np.empty(profile.time_s.size)
    for k in range(profile.time_s.size):
        dt = 0.0 if k == 0 else float(profile.time_s[k] - profile.time_s[k - 1])
        # Both estimators integrate the previous sample's current across dt.
        i_prev = 0.0 if k == 0 else float(noisy_i[k - 1])
        step = ekf.step(float(noisy_i[k]), float(noisy_v[k]), dt)
        soc_ekf[k] = step.soc
        sigma[k] = step.sigma_z
        v_hat[k] = step.v_hat
        soc_cc[k] = counter.step(i_prev, dt)
    return CaseResult(
        name=name,
        source=profile.source,
        time_s=profile.time_s,
        soc_true=truth,
        soc_ekf=soc_ekf,
        soc_cc=soc_cc,
        sigma_z=sigma,
        voltage_meas=noisy_v,
        voltage_hat=v_hat,
        rmse_ekf=rmse(soc_ekf, truth),
        rmse_cc=rmse(soc_cc, truth),
        max_ekf=max_abs_error(soc_ekf, truth),
        max_cc=max_abs_error(soc_cc, truth),
        t_conv_ekf_s=convergence_time_s(profile.time_s, soc_ekf, truth),
        cc_end_error=float(soc_cc[-1] - truth[-1]),
    )


def run_suite(
    profiles: tuple[str, ...] = ("dst", "us06", "fuds"),
    **kwargs: object,
) -> list[CaseResult]:
    return [run_case(name, **kwargs) for name in profiles]  # type: ignore[arg-type]


def save_plots(results: list[CaseResult], directory: Path) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    # One SoC / error / voltage figure per profile, plus one RMSE bar chart.
    for result in results:
        minutes = result.time_s / 60.0
        fig, ax = plt.subplots(figsize=(8, 4))
        ax.plot(minutes, result.soc_true, color="#111111", label="reference coulomb count")
        ax.plot(minutes, result.soc_ekf, color="#0f6e6e", label="EKF")
        ax.fill_between(
            minutes,
            result.soc_ekf - 3.0 * result.sigma_z,
            result.soc_ekf + 3.0 * result.sigma_z,
            color="#0f6e6e",
            alpha=0.2,
            label="EKF 3σ",
        )
        ax.plot(minutes, result.soc_cc, color="#b86e00", label="coulomb count, biased current")
        ax.set_xlabel("Time (min)")
        ax.set_ylabel("SoC")
        ax.set_title(f"{result.name} ({result.source}) — not a paper result")
        ax.grid(True, alpha=0.3)
        ax.legend(loc="best")
        fig.tight_layout()
        path = directory / f"{result.name}_soc.png"
        fig.savefig(path, dpi=120)
        plt.close(fig)
        written.append(path)

        fig, ax = plt.subplots(figsize=(8, 4))
        ax.plot(minutes, result.soc_ekf - result.soc_true, color="#0f6e6e", label="EKF")
        ax.plot(minutes, result.soc_cc - result.soc_true, color="#b86e00", label="coulomb count")
        ax.axhline(0.02, color="#888888", linewidth=0.8)
        ax.axhline(-0.02, color="#888888", linewidth=0.8)
        ax.set_xlabel("Time (min)")
        ax.set_ylabel("SoC error")
        ax.set_title(f"{result.name} error ({result.source})")
        ax.grid(True, alpha=0.3)
        ax.legend(loc="best")
        fig.tight_layout()
        path = directory / f"{result.name}_error.png"
        fig.savefig(path, dpi=120)
        plt.close(fig)
        written.append(path)

        fig, ax = plt.subplots(figsize=(8, 4))
        ax.plot(minutes, result.voltage_meas, color="#888888", linewidth=0.8, label="noisy voltage")
        ax.plot(minutes, result.voltage_hat, color="#0f6e6e", label="EKF predicted voltage")
        ax.set_xlabel("Time (min)")
        ax.set_ylabel("Voltage (V)")
        ax.set_title(f"{result.name} voltage ({result.source})")
        ax.grid(True, alpha=0.3)
        ax.legend(loc="best")
        fig.tight_layout()
        path = directory / f"{result.name}_voltage.png"
        fig.savefig(path, dpi=120)
        plt.close(fig)
        written.append(path)

    fig, ax = plt.subplots(figsize=(6, 4))
    labels = [result.name for result in results]
    x = np.arange(len(labels))
    ekf_rmse = [result.rmse_ekf for result in results]
    cc_rmse = [result.rmse_cc for result in results]
    ax.bar(x - 0.18, ekf_rmse, width=0.36, label="EKF", color="#0f6e6e")
    ax.bar(x + 0.18, cc_rmse, width=0.36, label="CC", color="#b86e00")
    ax.set_xticks(x, labels)
    ax.set_ylabel("SoC RMSE")
    ax.set_title(f"RMSE by profile ({results[0].source})")
    ax.grid(True, axis="y", alpha=0.3)
    ax.legend(loc="best")
    fig.tight_layout()
    path = directory / "rmse_bars.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    written.append(path)
    return written


def _open_loop_soc(
    time_s: np.ndarray,
    current_a: np.ndarray,
    params: CellParams,
    z0: float,
) -> np.ndarray:
    counter = CoulombCounter(z0, params.q_as, params.eta)
    soc = np.empty(time_s.size)
    for k in range(time_s.size):
        dt = 0.0 if k == 0 else float(time_s[k] - time_s[k - 1])
        i_prev = 0.0 if k == 0 else float(current_a[k - 1])
        soc[k] = counter.step(i_prev, dt)
    return soc


def _print_case(result: CaseResult) -> None:
    conv = "none" if result.t_conv_ekf_s is None else f"{result.t_conv_ekf_s:.1f} s"
    print(
        f"{result.name:6}  source={result.source:9}  "
        f"RMSE EKF={result.rmse_ekf:.4f}  CC={result.rmse_cc:.4f}  "
        f"max |e| EKF={result.max_ekf:.4f}  CC={result.max_cc:.4f}  "
        f"EKF 2% hold={conv}  CC end error={result.cc_end_error:.4f}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare EKF and coulomb counting")
    parser.add_argument("--source", choices=("synthetic", "calce"), default="synthetic")
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument(
        "--profiles",
        nargs="+",
        default=["dst", "us06", "fuds"],
        choices=PROFILE_NAMES,
    )
    parser.add_argument("--duration", type=float, default=600.0)
    parser.add_argument("--ocv", choices=("teaching", "lfp"), default="teaching")
    parser.add_argument("--plot", type=Path, default=Path("results"))
    parser.add_argument("--z0-hat", type=float, default=0.70)
    args = parser.parse_args(argv)
    ocv = teaching_ocv() if args.ocv == "teaching" else lfp_like_ocv()
    print("Synthetic or local-file self-check. Do not paste these numbers into a CV.")
    print("CALCE RMSE and the paper's figures are TBD until you run the downloaded tests.")
    results = run_suite(
        tuple(args.profiles),
        source=args.source,
        data_dir=args.data_dir,
        duration_s=args.duration,
        z_hat0=args.z0_hat,
        ocv=ocv,
    )
    for result in results:
        _print_case(result)
    paths = save_plots(results, args.plot)
    print(f"wrote {len(paths)} figures under {args.plot}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
