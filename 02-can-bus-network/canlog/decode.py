"""DBC load, encode/decode, and the serial-bridge line format.

Frame layout (Intel, little-endian), also packed by firmware/src/main.cpp:

- ``VCU_Vehicle`` id 0x200: speed uint16 0.1 km/h, rpm uint16, throttle uint8 0.5 %.
- ``BMS_Status`` id 0x100: voltage uint16 0.01 V, current int16 0.01 A,
  temperature int16 0.1 °C, SoC uint8 0.5 %, fault bits in the last byte.
"""

from __future__ import annotations

from pathlib import Path

import cantools

DEFAULT_DBC = Path(__file__).resolve().parents[1] / "dbc" / "ev.dbc"

# Same bit positions as bms/faults.py FAULT_BITS.
FAULT_BITS = {0: "OV", 1: "UV", 2: "OC", 3: "OT"}


def load_db(path: Path | None = None) -> cantools.database.Database:
    return cantools.database.load_file(str(path or DEFAULT_DBC))


def _plain(value: object) -> object:
    raw = getattr(value, "value", None)
    if raw is not None and raw is not value:
        return _plain(raw)
    return value


def encode_frame(db: cantools.database.Database, name: str, signals: dict) -> tuple[int, bytes]:
    message = db.get_message_by_name(name)
    payload = bytes(message.encode(signals))
    return message.frame_id, payload


def decode_frame(db: cantools.database.Database, arbitration_id: int, data: bytes) -> dict | None:
    try:
        message = db.get_message_by_frame_id(arbitration_id)
    except KeyError:
        return None
    decoded = {_plain_key(key): _plain(value) for key, value in message.decode(bytes(data)).items()}
    if "FaultFlags" in decoded:
        flags = int(decoded["FaultFlags"])
        decoded["Faults"] = [name for bit, name in FAULT_BITS.items() if flags & (1 << bit)]
    return {"name": message.name, "id": arbitration_id, "signals": decoded}


def _plain_key(key: object) -> str:
    return str(key)


def parse_serial_line(line: str) -> tuple[int, bytes] | None:
    """Parse ``CAN,0x200,A9,01,08,07,32,00,00,00`` from the firmware bridge."""
    text = line.strip()
    if not text.startswith("CAN,"):
        return None
    parts = text.split(",")
    if len(parts) < 3:
        return None
    try:
        arbitration_id = int(parts[1], 16)
        data = bytes(int(part, 16) for part in parts[2:])
    except ValueError:
        return None
    return arbitration_id, data
