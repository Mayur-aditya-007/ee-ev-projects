"""Log and decode CAN traffic.

``--mode virtual`` runs a synthetic two-node conversation inside python-can's
in-process bus, so the tool can be demonstrated with no adapter and no ESP32.
SocketCAN and the serial bridge are the hardware paths.
"""

from __future__ import annotations

import argparse
import threading
import time
import uuid
from pathlib import Path

import can

from canlog.decode import decode_frame, encode_frame, load_db, parse_serial_line

VCU_PERIOD_S = 0.02
BMS_PERIOD_S = 0.1


def _close(bus: can.BusABC) -> None:
    shutdown = getattr(bus, "shutdown", None)
    if callable(shutdown):
        shutdown()
    else:
        bus.stop()


def _send(bus: can.BusABC, db, name: str, signals: dict) -> None:
    arbitration_id, data = encode_frame(db, name, signals)
    bus.send(can.Message(arbitration_id=arbitration_id, data=data, is_extended_id=False))


def synthetic_signals(elapsed_s: float) -> tuple[dict, dict]:
    """Ramps used only by the virtual demo. Not bench measurements."""
    speed = min(60.0, elapsed_s * 30.0)
    vcu = {
        "VehicleSpeed": speed,
        "MotorRPM": speed * 40.0,
        "ThrottlePct": min(80.0, 10.0 + elapsed_s * 15.0),
    }
    bms = {
        "PackVoltage": 52.0,
        "PackCurrent": 10.0,
        "PackTemp": 30.0,
        "SOC": 70.0,
        "FaultFlags": 0,
    }
    return vcu, bms


def run_virtual(
    duration_s: float = 2.0,
    channel: str | None = None,
    dbc: Path | None = None,
) -> list[dict]:
    """Exchange synthetic frames on a python-can virtual bus and decode them."""
    channel = channel or f"ee-ev-{uuid.uuid4().hex}"
    db = load_db(dbc)
    tx = can.Bus(interface="virtual", channel=channel)
    rx = can.Bus(interface="virtual", channel=channel)
    stop = threading.Event()
    records: list[dict] = []

    def simulate() -> None:
        started = time.monotonic()
        next_vcu = 0.0
        next_bms = 0.0
        while not stop.is_set():
            now = time.monotonic() - started
            vcu, bms = synthetic_signals(now)
            if now >= next_vcu:
                _send(tx, db, "VCU_Vehicle", vcu)
                next_vcu += VCU_PERIOD_S
            if now >= next_bms:
                _send(tx, db, "BMS_Status", bms)
                next_bms += BMS_PERIOD_S
            time.sleep(0.005)

    worker = threading.Thread(target=simulate, daemon=True)
    worker.start()
    try:
        deadline = time.monotonic() + duration_s
        while time.monotonic() < deadline:
            msg = rx.recv(timeout=0.05)
            if msg is None:
                continue
            decoded = decode_frame(db, msg.arbitration_id, bytes(msg.data))
            if decoded is not None:
                records.append(decoded)
    finally:
        stop.set()
        worker.join(timeout=1.0)
        _close(tx)
        _close(rx)
    return records


def format_record(record: dict) -> str:
    signals = " ".join(f"{key}={value}" for key, value in record["signals"].items())
    return f"0x{record['id']:03X} {record['name']} {signals}"


def log_bus(bus: can.BusABC, duration_s: float, dbc: Path | None = None) -> list[dict]:
    db = load_db(dbc)
    records: list[dict] = []
    deadline = time.monotonic() + duration_s
    while time.monotonic() < deadline:
        msg = bus.recv(timeout=0.2)
        if msg is None:
            continue
        decoded = decode_frame(db, msg.arbitration_id, bytes(msg.data))
        if decoded is None:
            print(f"0x{msg.arbitration_id:03X} (no DBC message) {bytes(msg.data).hex()}")
            continue
        records.append(decoded)
        print(format_record(decoded))
    return records


def log_serial(port: str, baud: int, duration_s: float, dbc: Path | None = None) -> list[dict]:
    import serial

    db = load_db(dbc)
    records: list[dict] = []
    deadline = time.monotonic() + duration_s
    with serial.Serial(port, baud, timeout=0.2) as ser:
        while time.monotonic() < deadline:
            raw = ser.readline().decode("utf-8", errors="replace")
            parsed = parse_serial_line(raw)
            if parsed is None:
                if raw.strip():
                    print(raw.rstrip())
                continue
            arbitration_id, data = parsed
            decoded = decode_frame(db, arbitration_id, data)
            if decoded is None:
                print(f"undecoded {raw.strip()}")
                continue
            records.append(decoded)
            print(format_record(decoded))
    return records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Decode EV CAN frames from dbc/ev.dbc")
    parser.add_argument("--mode", choices=("virtual", "socketcan", "serial"), default="virtual")
    parser.add_argument("--channel", default="can0", help="SocketCAN interface, e.g. can0 or vcan0")
    parser.add_argument("--serial-port", default="/dev/ttyUSB0")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--duration", type=float, default=2.0)
    parser.add_argument("--bitrate", type=int, default=500000)
    parser.add_argument("--dbc", type=Path, default=None)
    args = parser.parse_args(argv)

    if args.mode == "virtual":
        print("virtual demo — synthetic signals, no hardware")
        records = run_virtual(duration_s=args.duration, dbc=args.dbc)
        for record in records:
            print(format_record(record))
        print(f"{len(records)} frames decoded")
        return 0

    if args.mode == "socketcan":
        bus = can.Bus(interface="socketcan", channel=args.channel, bitrate=args.bitrate)
        try:
            log_bus(bus, args.duration, dbc=args.dbc)
        finally:
            _close(bus)
        return 0

    log_serial(args.serial_port, args.baud, args.duration, dbc=args.dbc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
