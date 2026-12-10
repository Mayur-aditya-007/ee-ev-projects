# 01 — Battery monitoring system

A small-pack monitor for a 2S or 3S 18650 string: cell voltage, current, temperature, latched faults, a series relay, an SoC estimate, and JSON over Wi-Fi into a local dashboard.

## Goal, and why it is worth showing

BMS and battery-firmware teams want to see that you can name OV, UV, OC, and OT, that you know coulomb counting drifts, and that you default the output **off** when a sensor is missing. This project is that loop on a pack small enough to build on a desk.

It is a monitor plus one software-controlled cutoff. It is not a charger, not a cell balancer, and not a safety-certified protector. Say that when you show it.

## Block diagram

```mermaid
flowchart LR
  cells[2S or 3S cells]
  fuse[Fuse]
  shunt[INA219 shunt]
  relay[Series relay]
  load[Load]
  cells --> fuse --> shunt --> relay --> load
  shunt -->|I2C| mcu[ESP32]
  cells -->|dividers| mcu
  ntc[NTC] --> mcu
  mcu -->|GPIO| relay
  mcu -->|Wi-Fi JSON| dash[Dashboard on a laptop]
```

The ESP32 ground is pack negative. The relay contact is in the positive lead. The coil is driven as active-low, which matches common relay modules. Boot and any fault leave the contact open.

## Bill of materials

Prices are **approximate INR, a rough estimate for late 2026, for budgeting only.** Check a current listing before you buy.

| Qty | Part | Example | Approx. INR |
| --- | --- | --- | --- |
| 1 | ESP32 DevKit V1, 30-pin | ESP32-WROOM-32 | 350–450 |
| 1 | INA219 breakout | 0.1 Ω shunt, I2C `0x40` | 120–180 |
| 2 or 3 | 18650 cells | Protected cells | 100–180 each |
| 1 | Cell holder | 2S or 3S | 60–120 |
| 1 | Fuse and holder | 5 A, in the positive lead | 30 |
| 1 | Relay module | 5 V coil, 10 A contact, active-low input | 70–120 |
| 1 | NTC | 10 kΩ, Beta 3950 | 15–30 |
| 1 | NTC divider resistor | 10 kΩ 1% to 3.3 V | 2 |
| 2 | Cell-1 divider | 10 kΩ top, 15 kΩ bottom, 1% | 4 |
| 2 | Pack divider | 39 kΩ top, 10 kΩ bottom, 1% | 4 |
| 2 | ADC filter caps | 100 nF, optional, at the ADC nodes | 2 |
| 1 | Clear button | Momentary, to GND | 5 |
| 1 | Breadboard and jumpers | — | 150–250 |

Rough total without a bench supply: about **₹1,200–2,200**, depending on cell count. A DS18B20 (about ₹50–100) can replace the NTC later; the firmware as flashed reads the NTC, not 1-Wire.

Set `PACK_CAPACITY_AH` in `firmware/include/bms_config.h` to the nameplate of the cells you bought. That number is an input to the SoC math, not a measured capacity, until you log a full discharge.

## Wiring and pinout

ESP32 GND ties to pack negative. Do this only when you understand the ground: the laptop USB ground becomes pack negative too.

| Function | ESP32 | Notes |
| --- | --- | --- |
| I2C SDA | GPIO21 | INA219 SDA |
| I2C SCL | GPIO22 | INA219 SCL |
| Cell 1 tap | GPIO34 | 10 kΩ from the mid-tap to the pin, 15 kΩ from the pin to GND |
| Pack + | GPIO35 | 39 kΩ from pack+ to the pin, 10 kΩ from the pin to GND |
| Cell1+cell2 tap | GPIO33 | 3S only (`PACK_S=3`). Same 39 kΩ / 10 kΩ divider. Up to 8.4 V on that node. |
| NTC | GPIO32 | 3.3 V — 10 kΩ — GPIO32 — NTC — GND |
| Relay IN | GPIO26 | Active-low module. Add a pull-up to 3.3 V so the coil stays off while the ESP32 boots. |
| Clear button | GPIO27 | To GND, internal pull-up |
| Status LED | GPIO2 | On when the relay is commanded closed. Strap pin: LED only, never the cutoff. |

INA219: `VCC` 3.3 V, GND common, `VIN+` toward the cell positive, `VIN-` toward the relay and the load. Discharge current then reads positive. `firmware/src/ina219.cpp` uses shunt voltage / 0.1 Ω rather than the chip's current register.

2S cell voltages are `cell1 = V(GPIO34)` and `cell2 = Vpack − cell1`. Replace the resistor macros with the values you measure on a DMM. The ratio in code is `(Rtop + Rbot) / Rbot`.

## What the firmware does

Thresholds, shared with `bms/faults.py` and checked by pytest:

| Limit | Value | Effect |
| --- | --- | --- |
| Cell OV | 4.20 V | Latched cutoff |
| Cell UV | 3.00 V | Latched cutoff |
| Discharge current | 5.0 A | Latched cutoff |
| Charge current | −2.5 A (into the pack) | Latched cutoff |
| Temperature | 60 °C | Latched cutoff |
| Cell delta | 0.10 V | Warning only (`IMBALANCE`) |

A missing INA219, an open NTC, or a pack reading under 0.2 V forces the relay open and raises `SENSOR`. Those do not latch, so plugging the sensor in is enough. A real OV/UV/OC/OT **does** latch. `clear` on serial, or the button, is ignored until the live sample is back inside the limits.

SoC (`firmware/src/soc.cpp`, same table and 30 s blend as `bms/soc.py`) stays `null` until the pack is seen at rest (`|I| ≤ 50 mA`), then blends toward the OCV curve whenever it rests again. The curve is a representative NMC/NCA shape. Swap in your cell's table before quoting SoC.

A separate study, [`research-ekf-soc/`](research-ekf-soc/), is an implementation of Plett's 2004 EKF on a 1-RC model (his enhanced self-correcting model with one filter pole and no hysteresis). The online estimator in this firmware is still the coulomb counter above. The EKF is not in the flashed loop yet.

JSON on serial about twice a second, and HTTP POST about once a second when Wi-Fi is up:

```json
{"device_ms":1200,"pack_v":7.620,"cells":[3.810,3.810],"current_a":0.420,"temp_c":31.5,"soc":64.0,"faults":[],"warnings":[],"cutoff":false}
```

`cutoff: true` means the relay is commanded open.

## Build and flash

Install [PlatformIO](https://platformio.org/). The project pins `espressif32@6.9.0` (Arduino 2.x). The first build downloads the toolchain.

```bash
cd 01-battery-monitoring-system/firmware
pio run
pio run -t upload
pio device monitor
```

Wi-Fi is optional. Copy `include/secrets.h.example` to `include/secrets.h` (gitignored) and set the SSID, password, and the laptop URL. Without that file the firmware logs JSON on serial only.

First flash, before any cell is connected, add this to `platformio.ini` under `build_flags`:

```ini
-D BRINGUP_RELAX_SENSORS=1
```

That build prints readings and **keeps the relay off**. Remove the flag only after the voltages match a DMM.

Dashboard, from this folder:

```bash
pip install -r dashboard/requirements.txt
python -m uvicorn dashboard.app:app --host 0.0.0.0 --port 8000
```

Open `http://<laptop-ip>:8000`. The page is empty until a POST arrives. Point `TELEMETRY_URL` at `http://<laptop-ip>:8000/api/telemetry`. The ESP32 and the laptop have to be on the same LAN.

From the repo root, `pytest` covers the SoC math, the fault rules (including a check that the C header still has the same numbers), and the dashboard API.

## Test plan

Do the threshold tests with a **current-limited bench supply into the divider**, pack disconnected, before any cell is in the holder.

| Check | How | Pass | Result |
| --- | --- | --- | --- |
| Relay off with no sensors | Flash the strict build, USB only | Contact open, serial shows `SENSOR` | TBD after build |
| Cell voltage vs DMM | Supply or cell, both meters | Record the residual | TBD after build. Target is "small enough that you trust OV" |
| Current sign and scale | Known resistor on the far side of the shunt | Discharge reads positive; record the error | TBD after build |
| OV trip | Raise the divider input through 4.20 V per cell | Relay opens and stays open | TBD after build. Record the voltage where it opened |
| UV trip | Lower the input through 3.00 V | Relay opens and latches | TBD after build |
| OC trip | Only if the supply is current-limited and the wiring is fused | Relay opens at the configured amps | TBD after build |
| Clear | Bring the input back inside the limits, send `clear` | Relay closes only then | TBD after build |
| Telemetry | Dashboard open, firmware posting | A new row about once a second | TBD after build |
| SoC | Rest reading, then a timed discharge into a known load | Compare coulomb count to OCV after another rest | TBD after build |

## Safety

- Do the OV/UV checks on a bench supply. Do not use a cell as the thing you deliberately over-voltage.
- One series fuse, in the positive lead, before you connect cells.
- Work on a metal tray or other non-flammable surface. Do not leave cells charging, or this board running on cells, unattended.
- Charge with a charger meant for that series count. This firmware does not charge anything.
- Protected cells are the right default. If you use unprotected cells, the fuse and the voltage limits are the only hardware backstops, and the relay is still a single software path.
- ESP32 ground is pack negative. Do not also tie pack negative to a different supply ground through a non-isolated charger while USB is plugged in, until you have checked both grounds.
- A shorted 18650 can vent. Have a plan to disconnect, and do not pick up a hot cell.
- The 5 A and 2.5 A limits are starter numbers for a small pack and a 0.1 Ω INA219 (about ±3.2 A full scale). If your load never reaches 5 A, lower `DISCHARGE_OC_A` to something your shunt can actually see, and write down what you chose.

## What to show a recruiter

1. Serial log: limits banner, `INA219 answered` or `not found`, then live JSON.
2. The dashboard with the pack connected and the charts moving. Say the page only stores what the ESP32 posted.
3. A clip of the relay opening when the divider input crosses the OV threshold, and the voltage you measured at the trip (`TBD after build` until that clip exists).
4. One discharge log: time, current, SoC from the firmware, and a rest OCV afterwards. The error between those two is the number in the resume bullet. Until the log exists, do not invent it.
5. The fault table above, and the sentence: imbalance warns, missing sensors force the output off, real faults latch.

Simulation is not required for this project. The plots are the dashboard, from real posts, after the build.
