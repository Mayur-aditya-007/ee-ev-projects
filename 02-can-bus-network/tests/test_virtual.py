from canlog.logger import run_virtual


def test_virtual_bus_decodes_both_messages():
    records = run_virtual(duration_s=0.35)
    names = {record["name"] for record in records}
    assert "VCU_Vehicle" in names
    assert "BMS_Status" in names
    vcu = next(record for record in records if record["name"] == "VCU_Vehicle")
    assert vcu["signals"]["VehicleSpeed"] >= 0
    bms = next(record for record in records if record["name"] == "BMS_Status")
    assert bms["signals"]["PackVoltage"] == 52.0
    assert bms["signals"]["Faults"] == []
