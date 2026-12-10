# 02 — CAN bus network

Two nodes on one 500 kbit/s bus. One ESP32 sends a vehicle frame (speed, motor rpm, throttle). The other sends a pack frame (voltage, current, temperature, SoC, fault bits) and each side prints what it receives. A DBC file describes both frames. A Python tool decodes them from a virtual bus, from SocketCAN, or from the firmware's serial bridge.

Until a real sensor is wired, the numbers inside the frames are **synthetic ramps**. The boot log says so. Do not present them as a vehicle measurement.

The fault bits are the same map as the pack monitor in project 01: bit0 OV, bit1 UV, bit2 OC, bit3 OT.

## Goal, and why it is worth showing

Almost every EV intern screen asks what CAN arbitration is and what a DBC scale means. This project is a bus you built, a frame you can pack by hand, and a decoder that fails CI if the C code and the DBC drift apart.

## Block diagram

```mermaid
flowchart LR
  vcu[ESP32 VCU node]
  bms[ESP32 BMS node]
  ta[SN65HVD230]
  tb[SN65HVD230]
  bus[CANH / CANL]
  usb[USB-CAN or serial bridge]
  pc[Python logger]
  vcu --> ta --> bus
  bms --> tb --> bus
  bus --- usb --> pc
```

120 Ω between CANH and CANL at each end of the pair. If the USB-CAN adapter sits in the middle as a stub, it does not get a third terminator.

## Frame layout

Intel (little-endian), 11-bit IDs, 8-byte payloads. Source of truth: `dbc/ev.dbc`.

| Frame | ID | Signals |
| --- | --- | --- |
| `BMS_Status` | `0x100` | PackVoltage uint16, 0.01 V. PackCurrent int16, 0.01 A. PackTemp int16, 0.1 °C. SOC uint8, 0.5 %. FaultFlags uint8. |
| `VCU_Vehicle` | `0x200` | VehicleSpeed uint16, 0.1 km/h. MotorRPM uint16, 1 rpm. ThrottlePct uint8, 0.5 %. |

Reference bytes, also checked at boot by `pack self-check ok` and in `tests/test_decode.py`:

- Speed 42.5 km/h, 1800 rpm, 25 % throttle → `A9 01 08 07 32 00 00 00`
- 7.90 V, 1.25 A, 28.5 °C, 60 % SoC, OC bit → `16 03 7D 00 1D 01 78 04`

## Bill of materials

**Approximate INR, rough estimate, late 2026, for budgeting only.**

| Qty | Part | Example | Approx. INR |
| --- | --- | --- | --- |
| 2 | ESP32 DevKit V1 | ESP32-WROOM-32 | 700–900 |
| 2 | 3.3 V CAN transceiver module | SN65HVD230 | 250–400 |
| 2 | Termination | 120 Ω | 2 |
| 1 | Twisted pair | A short length for CANH/CANL | 30–50 |
| 1 | USB-CAN adapter | candleLight / CANable-class, or an SLCAN dongle | 700–1,800 |

Rough total: about **₹1,200** without the adapter, about **₹2,000–3,000** with one. An MCP2515 module is not required. The ESP32's TWAI controller is the CAN controller; the SN65HVD230 is only the 3.3 V physical layer. A 5 V transceiver such as the MCP2551 is the wrong voltage for these pins.

The virtual-bus demo needs no parts.

## Wiring and pinout

Same map on both boards.

| Function | ESP32 | Transceiver pin |
| --- | --- | --- |
| CAN TX | GPIO21 | CTX / TXD |
| CAN RX | GPIO22 | CRX / RXD |
| 3.3 V | 3V3 | VCC |
| Ground | GND | GND |
| CANH | — | CANH, twisted with CANL |
| CANL | — | CANL |

Put one 120 Ω resistor across CANH and CANL at each node. Keep stubs short.

`firmware/platformio.ini` builds two images:

| Environment | Role | Transmits | Receives |
| --- | --- | --- | --- |
| `node_vcu` | Vehicle node | `0x200` every 100 ms | Prints every frame it gets |
| `node_bms` | Pack node | `0x100` every 200 ms | Prints every frame it gets |

## Build, flash, and the host tool

```bash
cd 02-can-bus-network/firmware
pio run
pio run -e node_vcu -t upload    # first board
pio run -e node_bms -t upload    # second board
pio device monitor
```

Serial lines the Python tool understands look like:

```text
CAN,0x200,A9,01,08,07,32,00,00,00
```

A single board with nothing else on the bus will miss ACKs and go bus-off in normal mode. The firmware starts recovery and prints that. For a one-board scope check only, add `-D CAN_NO_ACK=1` to that environment's `build_flags`, and remove it before the two-node demo.

Host decoder:

```bash
cd 02-can-bus-network
pip install -r requirements.txt
python -m canlog.logger --mode virtual --duration 2
```

That mode uses python-can's in-process virtual bus. No adapter, no ESP32. The printed signals are the synthetic demo.

Hardware modes:

```bash
# Adapter that shows up as SocketCAN. Bring the interface up first, 500 kbit/s.
python -m canlog.logger --mode socketcan --channel can0 --duration 10

# ESP32 USB serial, the CAN,0xID,BYTE lines.
python -m canlog.logger --mode serial --serial-port /dev/ttyUSB0 --baud 115200 --duration 10
```

SocketCAN setup is specific to the adapter. A typical candleLight device is `can0` after the kernel module is loaded. An SLCAN dongle needs `slcand` first. Those steps depend on the dongle you buy; the `--mode virtual` path is the one CI runs.

## Test plan

| Check | How | Pass | Result |
| --- | --- | --- | --- |
| DBC round-trip | `pytest` from the repo root | Reference bytes match cantools and the C array | Runs in CI |
| Virtual demo | `--mode virtual` | Both `VCU_Vehicle` and `BMS_Status` print | Runs without hardware |
| Self-check | Either node's serial | Line `pack self-check ok` | TBD after build |
| Two-node traffic | Both monitors open | Each side prints the other side's `CAN,0x...` line | TBD after build |
| Termination | Remove one 120 Ω | Errors increase or the bus goes bus-off; put it back | TBD after build. Write what you saw |
| Bit rate | Scope CANH−CANL, or the adapter's error counter | 500 kbit/s, error counter stays at 0 in the quiet case | TBD after build |
| Logger on real frames | `--mode socketcan` or `--mode serial` | Decoded speed/voltage match the serial raw bytes | TBD after build |

## Safety

This bus is 3.3 V logic and a bench pair, not a car's CAN. Do not tap a vehicle's CANH/CANL with these boards. A car bus is a shared controller network; a wrong frame or a missing terminator can disturb braking, steering, or charging messages, and the connectors are not ours to use.

On the bench, the transceivers still need a common ground between the two ESP32 boards. Power both from USB or from one 5 V rail whose ground is shared. Do not connect either board to a pack at the same time as you are still debugging the transceiver wiring; finish project 01's grounding notes first if the pack is involved.

## What to show a recruiter

1. `pack self-check ok` on both serial monitors, then live `CAN,0x200,...` and `CAN,0x100,...` lines crossing the bus.
2. The Python logger printing decoded names and engineering units from those lines, and the DBC next to it.
3. The reference frame worked by hand: 42.5 km/h → raw 425 → `A9 01`. That is the "I can read a DBC" moment.
4. A one-line note on termination and on dominant/recessive arbitration.
5. If the frames are still the firmware's sine/ramp, say "synthetic, for bring-up". Replace that sentence only when a real sensor is the source, and then quote the measured value as `TBD after build` until you have written it down.
