import csv
from pathlib import Path

import pytest
from ekfsoc.calce import CALCE_PAGE, find_calce_file, load_calce_file, load_profile


def test_synthetic_mode_needs_no_download():
    profile = load_profile("us06", source="synthetic", duration_s=30.0)
    assert profile.source == "synthetic"
    assert profile.soc_true is not None
    assert profile.time_s.size == 30
    assert "battery-data" in CALCE_PAGE


def test_missing_calce_files_point_at_the_download_page(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="calce.umd.edu/battery-data"):
        find_calce_file(tmp_path / "not-a-folder", "dst")
    with pytest.raises(FileNotFoundError, match="calce.umd.edu/battery-data"):
        find_calce_file(tmp_path, "fuds")


def test_csv_flips_charge_positive_current(tmp_path: Path):
    path = tmp_path / "DST_25C.csv"
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Test_Time(s)", "Current(A)", "Voltage(V)", "Temperature(C)"])
        writer.writerow([0.0, -1.5, 3.30, 25.0])
        writer.writerow([1.0, -1.5, 3.29, 25.1])
    loaded = load_calce_file(path, charge_positive=True)
    assert loaded.current_a[0] == pytest.approx(1.5)
    assert loaded.voltage_v[1] == pytest.approx(3.29)
    assert loaded.temperature_c is not None
    assert loaded.source == "calce"
    assert find_calce_file(tmp_path, "dst") == path


def test_xlsx_sheet_is_found_and_sorted(tmp_path: Path):
    openpyxl = pytest.importorskip("openpyxl")
    path = tmp_path / "US06_25C.xlsx"
    book = openpyxl.Workbook()
    book.active.title = "readme"
    book.active["A1"] = "this sheet is not the log"
    sheet = book.create_sheet("Channel")
    sheet.append(["Test_Time(s)", "Current(A)", "Voltage(V)"])
    sheet.append([2.0, -0.4, 3.25])
    sheet.append([0.0, -0.2, 3.26])
    book.save(path)
    loaded = load_calce_file(path)
    assert loaded.time_s.tolist() == [0.0, 2.0]
    assert loaded.current_a[0] == pytest.approx(0.2)
    assert find_calce_file(tmp_path, "us06") == path
