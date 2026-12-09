"""Load a CALCE A123 trace, or build a synthetic one.

The public files live at https://calce.umd.edu/battery-data under "A123 Battery".
This module does not download them. Point ``data_dir`` at a local folder after
you have saved the zip yourself. Nothing in that folder belongs in git.

CALCE / Arbin exports usually take charge current as positive. The model here
takes discharge current as positive, so the default is to flip the sign.

Synthetic profiles are named dst, us06, fuds, and ocv so the same call sites
work before the files exist. They are not those drive cycles. They are current
shapes with those names, run through the 1-RC model.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ekfsoc.model import CellParams, simulate_ecm
from ekfsoc.ocv import OcvCurve, teaching_ocv

CALCE_PAGE = "https://calce.umd.edu/battery-data"
PROFILE_NAMES = ("dst", "us06", "fuds", "ocv")

_TIME = ("test_time(s)", "test_time", "time(s)", "time", "t")
_CURRENT = ("current(a)", "current", "i")
_VOLTAGE = ("voltage(v)", "voltage", "v")
_TEMP = ("temperature(c)", "temperature", "temp", "aux_temperature_1(c)")


@dataclass(frozen=True)
class Profile:
    """One current/voltage trace. ``soc_true`` is None until a reference exists."""

    name: str
    time_s: np.ndarray
    current_a: np.ndarray
    voltage_v: np.ndarray
    source: str
    soc_true: np.ndarray | None = None
    temperature_c: np.ndarray | None = None

    def __post_init__(self) -> None:
        n = self.time_s.size
        if self.current_a.size != n or self.voltage_v.size != n:
            raise ValueError("time, current, and voltage must have the same length")


def synthetic_profile(
    name: str = "dst",
    duration_s: float = 600.0,
    dt_s: float = 1.0,
    params: CellParams | None = None,
    ocv: OcvCurve | None = None,
    z0: float = 1.0,
) -> Profile:
    if name not in PROFILE_NAMES:
        raise ValueError(f"profile must be one of {PROFILE_NAMES}")
    params = params or CellParams()
    ocv = ocv or teaching_ocv()
    time_s = np.arange(0.0, duration_s, dt_s)
    current = _synthetic_current(name, time_s)
    sim = simulate_ecm(time_s, current, ocv, params, z0=z0)
    return Profile(
        name=name,
        time_s=time_s,
        current_a=current,
        voltage_v=sim["voltage"],
        source="synthetic",
        soc_true=sim["soc"],
    )


def load_calce_file(path: Path, charge_positive: bool = True) -> Profile:
    """Read one csv or xlsx export. Discharge-positive current is returned."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        header, rows = _read_csv(path)
    elif suffix in {".xlsx", ".xlsm"}:
        header, rows = _read_xlsx(path)
    else:
        raise ValueError(f"unsupported CALCE file type {suffix}; use csv or xlsx")
    columns = _map_columns(header)
    time_s = rows[:, columns["time"]]
    current = rows[:, columns["current"]]
    voltage = rows[:, columns["voltage"]]
    if charge_positive:
        current = -current
    temperature = None
    if "temp" in columns:
        temperature = rows[:, columns["temp"]]
    order = np.argsort(time_s)
    return Profile(
        name=path.stem,
        time_s=time_s[order],
        current_a=current[order],
        voltage_v=voltage[order],
        source="calce",
        temperature_c=None if temperature is None else temperature[order],
    )


def find_calce_file(data_dir: Path, profile: str) -> Path:
    """Pick a file whose name contains dst, us06, fuds, or ocv."""
    if profile not in PROFILE_NAMES:
        raise ValueError(f"profile must be one of {PROFILE_NAMES}")
    data_dir = Path(data_dir)
    if not data_dir.is_dir():
        raise FileNotFoundError(
            f"No CALCE folder at {data_dir}. Download the A123 set from {CALCE_PAGE} "
            "and pass that directory. This repo does not store the files."
        )
    matches = [
        path
        for path in data_dir.rglob("*")
        if path.is_file()
        and path.suffix.lower() in {".csv", ".xlsx", ".xlsm"}
        and profile in path.name.lower()
    ]
    if not matches:
        raise FileNotFoundError(
            f"No {profile} file under {data_dir}. The A123 DST, US06, FUDS, and "
            f"low-current OCV tests are listed at {CALCE_PAGE}. Keep them outside git."
        )
    return sorted(matches)[0]


def load_profile(
    name: str = "dst",
    source: str = "synthetic",
    data_dir: Path | None = None,
    **synthetic_kwargs: object,
) -> Profile:
    if source == "synthetic":
        return synthetic_profile(name, **synthetic_kwargs)  # type: ignore[arg-type]
    if source == "calce":
        if data_dir is None:
            raise FileNotFoundError(
                f"Pass data_dir to the local CALCE A123 download ({CALCE_PAGE})."
            )
        return load_calce_file(find_calce_file(Path(data_dir), name))
    raise ValueError("source must be 'synthetic' or 'calce'")


def _synthetic_current(name: str, time_s: np.ndarray) -> np.ndarray:
    if name == "ocv":
        return np.full(time_s.shape, 0.1)
    if name == "dst":
        phase = np.mod(time_s, 60.0)
        current = np.zeros(time_s.shape)
        current = np.where(phase < 20.0, 2.0, current)
        current = np.where((phase >= 20.0) & (phase < 30.0), 0.3, current)
        current = np.where((phase >= 30.0) & (phase < 40.0), -1.0, current)
        return current
    if name == "us06":
        return 1.5 * np.sin(2.0 * np.pi * time_s / 25.0) + 1.2
    return 0.8 * np.sin(2.0 * np.pi * time_s / 80.0) + 0.6


def _map_columns(header: list[str]) -> dict[str, int]:
    normalized = [_norm(name) for name in header]
    found = {
        "time": _first(normalized, _TIME),
        "current": _first(normalized, _CURRENT),
        "voltage": _first(normalized, _VOLTAGE),
    }
    missing = [key for key, index in found.items() if index is None]
    if missing:
        raise ValueError(f"header is missing {missing}; saw {header}")
    temp = _first(normalized, _TEMP)
    if temp is not None:
        found["temp"] = temp
    return {key: int(index) for key, index in found.items() if index is not None}


def _norm(name: str) -> str:
    return "".join(name.strip().lower().split())


def _first(header: list[str], candidates: tuple[str, ...]) -> int | None:
    for candidate in candidates:
        if candidate in header:
            return header.index(candidate)
    return None


def _read_csv(path: Path) -> tuple[list[str], np.ndarray]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        rows = []
        for row in reader:
            if not row or all(not cell.strip() for cell in row):
                continue
            rows.append([float(cell) for cell in row])
    if not rows:
        raise ValueError(f"{path} has a header and no data rows")
    return header, np.asarray(rows, dtype=float)


def _read_xlsx(path: Path) -> tuple[list[str], np.ndarray]:
    try:
        import openpyxl
    except ImportError as exc:
        raise ImportError("reading xlsx needs openpyxl; csv works without it") from exc
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in book.worksheets:
            grid = list(sheet.iter_rows(values_only=True))
            parsed = _grid_to_rows(grid)
            if parsed is not None:
                return parsed
    finally:
        book.close()
    raise ValueError(f"no sheet in {path} has time, current, and voltage columns")


def _grid_to_rows(grid: list[tuple]) -> tuple[list[str], np.ndarray] | None:
    if not grid:
        return None
    header_index = None
    for index, row in enumerate(grid[:15]):
        names = ["" if cell is None else str(cell) for cell in row]
        try:
            _map_columns(names)
        except ValueError:
            continue
        header_index = index
        header = names
        break
    if header_index is None:
        return None
    rows = []
    width = len(header)
    for row in grid[header_index + 1 :]:
        cells = list(row[:width])
        if all(cell is None or str(cell).strip() == "" for cell in cells):
            continue
        try:
            rows.append([float(cell) for cell in cells])
        except (TypeError, ValueError):
            continue
    if not rows:
        return None
    return header, np.asarray(rows, dtype=float)
