from pathlib import Path

from bms.soc import OCV_BLEND_TAU_S, OCV_TABLE_SOC, StateOfCharge, soc_from_ocv

FIRMWARE_SOC = Path(__file__).resolve().parents[1] / "firmware" / "src" / "soc.cpp"


def test_ocv_endpoints_and_midpoint():
    assert soc_from_ocv(2.5) == 0.0
    assert soc_from_ocv(3.0) == 0.0
    assert soc_from_ocv(4.2) == 100.0
    assert soc_from_ocv(4.5) == 100.0
    # Halfway between 3.70 V / 35% and 3.75 V / 50%.
    assert soc_from_ocv(3.725) == 42.5


def test_discharge_coulomb_count():
    soc = StateOfCharge(capacity_ah=1.0)
    # Rest at a full-cell voltage seeds 100%.
    assert soc.update(current_a=0.0, dt_s=0.0, cell_v=4.20) == 100.0
    # 1 A for 360 s removes 0.1 Ah from a 1 Ah cell → 90%.
    assert soc.update(current_a=1.0, dt_s=360.0, cell_v=3.90) == 90.0


def test_unknown_until_rest():
    soc = StateOfCharge(capacity_ah=2.0)
    assert soc.update(current_a=1.0, dt_s=1.0, cell_v=3.80) is None


def test_rest_blend_moves_toward_ocv():
    soc = StateOfCharge(capacity_ah=2.0)
    soc.update(current_a=0.0, dt_s=0.0, cell_v=4.20)
    # One time-constant of rest at the empty-cell voltage.
    updated = soc.update(current_a=0.0, dt_s=OCV_BLEND_TAU_S, cell_v=3.00)
    assert updated == 0.0


def test_soc_clamps_at_zero():
    soc = StateOfCharge(capacity_ah=1.0)
    soc.update(0.0, 0.0, 3.70)
    assert soc.update(current_a=5.0, dt_s=3600.0, cell_v=3.20) == 0.0


def test_firmware_table_matches_python():
    text = FIRMWARE_SOC.read_text(encoding="utf-8")
    for volts, percent in OCV_TABLE_SOC:
        assert f"{volts:.2f}f" in text
        assert f"{percent:.1f}f" in text
