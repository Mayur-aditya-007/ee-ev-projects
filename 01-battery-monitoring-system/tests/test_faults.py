from pathlib import Path

from bms.faults import (
    DEFAULT_CELL_OV_V,
    DEFAULT_CELL_UV_V,
    DEFAULT_CHARGE_OC_A,
    DEFAULT_DISCHARGE_OC_A,
    DEFAULT_IMBALANCE_WARN_V,
    DEFAULT_OT_C,
    Limits,
    evaluate,
)

HEADER = Path(__file__).resolve().parents[1] / "firmware" / "include" / "bms_config.h"


def test_healthy_pack_stays_closed():
    report = evaluate([3.85, 3.84], current_a=1.0, temp_c=30.0)
    assert report.faults == ()
    assert report.warnings == ()
    assert report.cutoff is False
    assert report.bitmask() == 0


def test_thresholds_are_inclusive():
    assert evaluate([DEFAULT_CELL_OV_V, 3.8], 0.0, 25.0).faults == ("OV",)
    assert "OV" not in evaluate([DEFAULT_CELL_OV_V - 0.01, 3.8], 0.0, 25.0).faults
    assert evaluate([DEFAULT_CELL_UV_V, 3.8], 0.0, 25.0).faults == ("UV",)
    assert evaluate([3.7, 3.7], DEFAULT_DISCHARGE_OC_A, 25.0).faults == ("OC",)
    assert evaluate([3.7, 3.7], -DEFAULT_CHARGE_OC_A, 25.0).faults == ("OC",)
    assert evaluate([3.7, 3.7], 0.0, DEFAULT_OT_C).faults == ("OT",)


def test_imbalance_warns_without_cutoff():
    report = evaluate([3.70, 3.70 + DEFAULT_IMBALANCE_WARN_V], 0.2, 25.0)
    assert report.faults == ()
    assert report.warnings == ("IMBALANCE",)
    assert report.cutoff is False


def test_bitmask_matches_can_flag_layout():
    report = evaluate([4.25, 2.90], current_a=6.0, temp_c=70.0)
    # OV bit0, UV bit1, OC bit2, OT bit3.
    assert report.bitmask() == 0b1111


def test_custom_limits():
    tight = Limits(cell_ov_v=4.0, ot_c=40.0)
    report = evaluate([4.0], current_a=0.0, temp_c=40.0, limits=tight)
    assert report.faults == ("OV", "OT")


def test_header_carries_the_same_numbers():
    text = HEADER.read_text(encoding="utf-8")
    assert "4.20f" in text
    assert "3.00f" in text
    assert "5.0f" in text
    assert "2.5f" in text
    assert "60.0f" in text
    assert "0.10f" in text
