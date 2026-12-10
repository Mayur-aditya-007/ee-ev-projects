from pathlib import Path

from canlog.decode import decode_frame, encode_frame, load_db, parse_serial_line

FIRMWARE = Path(__file__).resolve().parents[1] / "firmware" / "src" / "main.cpp"


def test_vcu_reference_frame_matches_firmware_comment():
    db = load_db()
    arbitration_id, data = encode_frame(
        db,
        "VCU_Vehicle",
        {"VehicleSpeed": 42.5, "MotorRPM": 1800, "ThrottlePct": 25.0},
    )
    assert arbitration_id == 0x200
    assert data == bytes.fromhex("A9 01 08 07 32 00 00 00")
    text = FIRMWARE.read_text(encoding="utf-8")
    assert "0xA9, 0x01, 0x08, 0x07, 0x32, 0x00, 0x00, 0x00" in text


def test_bms_reference_frame_and_fault_bit():
    db = load_db()
    arbitration_id, data = encode_frame(
        db,
        "BMS_Status",
        {
            "PackVoltage": 7.90,
            "PackCurrent": 1.25,
            "PackTemp": 28.5,
            "SOC": 60.0,
            "FaultFlags": 0x04,
        },
    )
    assert arbitration_id == 0x100
    assert data == bytes.fromhex("16 03 7D 00 1D 01 78 04")
    decoded = decode_frame(db, arbitration_id, data)
    assert decoded is not None
    assert decoded["signals"]["PackVoltage"] == 7.90
    assert decoded["signals"]["PackCurrent"] == 1.25
    assert decoded["signals"]["Faults"] == ["OC"]
    text = FIRMWARE.read_text(encoding="utf-8")
    assert "0x16, 0x03, 0x7D, 0x00, 0x1D, 0x01, 0x78, 0x04" in text


def test_negative_current_roundtrip():
    db = load_db()
    arbitration_id, data = encode_frame(
        db,
        "BMS_Status",
        {
            "PackVoltage": 48.0,
            "PackCurrent": -1.25,
            "PackTemp": -10.0,
            "SOC": 0.0,
            "FaultFlags": 0,
        },
    )
    decoded = decode_frame(db, arbitration_id, data)
    assert decoded is not None
    assert decoded["signals"]["PackCurrent"] == -1.25
    assert decoded["signals"]["PackTemp"] == -10.0
    assert data[2:4] == bytes.fromhex("83 FF")


def test_parse_serial_line_and_unknown_frames():
    parsed = parse_serial_line("CAN,0x200,A9,01,08,07,32,00,00,00\n")
    assert parsed == (0x200, bytes.fromhex("A9 01 08 07 32 00 00 00"))
    assert parse_serial_line("not a frame") is None
    assert parse_serial_line("CAN,zz,01") is None
    db = load_db()
    assert decode_frame(db, 0x321, b"\x00" * 8) is None


def test_firmware_uses_same_ids_and_bitrate():
    text = FIRMWARE.read_text(encoding="utf-8")
    assert "0x100" in text
    assert "0x200" in text
    assert "500" in text
