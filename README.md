# Mayur Aditya Rawat — electrical / EV electronics

Third-year Electrical Engineering student in India. This repo is the working portfolio for core EE and EV-electronics internships: battery monitoring, CAN, DC-DC conversion, and BLDC control.

The code in each folder is a starter I can buy parts for and build. Simulations and host tools run today. Firmware is written for an ESP32 devkit and is built in CI. **Bench measurements are not in this repo yet.** Anywhere a number would be a lab result, it says `TBD after build`. Analytical estimates are labeled as estimates.

## Projects

| Folder | What it is | Shows | Status |
| --- | --- | --- | --- |
| [`01-battery-monitoring-system`](01-battery-monitoring-system/) | ESP32 pack monitor: cell voltage, INA219 current, NTC, latched OV/UV/OC/OT, relay cutoff, coulomb-count + OCV SoC, Wi-Fi JSON into a small dashboard. [`research-ekf-soc/`](01-battery-monitoring-system/research-ekf-soc/) implements Plett's 2004 EKF on a 1-RC model. | Embedded C++, I2C, ADC, protection logic, SoC, EKF | Starter ready. Hardware not built. CALCE results TBD. |
| [`02-can-bus-network`](02-can-bus-network/) | Two ESP32 TWAI nodes, a DBC file, and a Python logger (`python-can` + `cantools`) with a virtual-bus demo | CAN, DBC, tooling | Starter ready. Hardware not built. |
| [`03-dc-dc-buck-converter`](03-dc-dc-buck-converter/) | Design calculator, averaged and switched simulation, LTspice netlist, closed-loop PWM sketch, KiCad skeleton, efficiency procedure | Power electronics, control, PCB start | Starter ready. Hardware not built. |
| [`04-bldc-motor-control`](04-bldc-motor-control/) | Six-step and dq speed simulations, plus firmware for hall six-step (L6234-class) or a hobby ESC pulse | Motor control, commutation, PI | Starter ready. Hardware not built. |

Checklist, same shape on every project until the bench work exists:

- [x] Host code runs and is covered by pytest
- [x] Firmware project builds for ESP32
- [ ] Parts ordered
- [ ] Hardware built
- [ ] Measurements written into the project README
- [ ] Short demo video

## Skills these projects are for

| Skill | Where it shows up |
| --- | --- |
| Embedded C/C++ (Arduino / ESP32, ADC, I2C, PWM, GPIO) | 01, 02, 03, 04 |
| CAN and DBC | 02, and the same fault bits as 01 |
| Power electronics (buck, ripple, CCM, loss split) | 03 |
| Feedback control (PI, anti-windup, inner/outer loops) | 03 firmware and simulation, 04 |
| Motor control (six-step, a dq/FOC average model) | 04 |
| BMS ideas (limits, coulomb counting, OCV, cutoff, EKF SoC) | 01, including [`research-ekf-soc`](01-battery-monitoring-system/research-ekf-soc/), and 02 |
| Python as the stand-in for a MATLAB/Simulink study | 03, 04 |
| PCB (KiCad skeleton, BOM, schematic notes) | 03 |

The Python models are the studies I can re-draw in Simulink later if a team wants that tool. I will not describe a Simulink model I have not built.

Interview notes and resume lines with blanks for measured numbers: [`docs/internship-prep.md`](docs/internship-prep.md).

## 12-week roadmap

14 December 2026 through 7 March 2027. The week of 9 December is for reading this repo and ordering parts that take time (cells, CAN transceivers, a sensored motor, a bench supply). Applications go out in March, with measured numbers filled in where the build is done and `TBD` left where it is not.

| Week | Dates | Focus |
| --- | --- | --- |
| 1 | 14–20 Dec 2026 | Li-ion safety, the OCV table, INA219 datasheet. Order the pack-monitor parts. Flash project 01 and read serial with nothing but USB connected (relay must stay off). |
| 2 | 21–27 Dec 2026 | Dividers and the INA219 on a bench supply, not on cells yet. Calibrate `VDIV` against a DMM. Record the residual, even if it is ugly. |
| 3 | 28 Dec 2026 – 3 Jan 2027 | NTC, fault latch, relay. Trip OV from a current-limited supply into the divider. Then a 2S pack, dashboard on the laptop, one real discharge log for SoC. |
| 4 | 4–10 Jan 2027 | CAN physical layer and `dbc/ev.dbc`. Run `python -m canlog.logger --mode virtual` until decode is boring. |
| 5 | 11–17 Jan 2027 | Two ESP32 boards, two SN65HVD230 modules, 120 Ω at each end. Both serial monitors show `pack self-check ok` and `CAN,0x...` lines. |
| 6 | 18–24 Jan 2027 | USB-CAN or the serial bridge into the Python logger. Save a short candump-style log. Write down any ID or scale that was wrong. |
| 7 | 25–31 Jan 2027 | Buck equations, `python -m buck.design`, LTspice transient of `ltspice/buck_12v_5v_async.cir`. Screenshot the simulation and label it as simulation. |
| 8 | 1–7 Feb 2027 | 12 V current-limited bench only. Open-loop duty from the ESP32. Scope switch node and Vout. Fill the ripple row or leave it `TBD`. |
| 9 | 8–14 Feb 2027 | Closed-loop `loop` command, then the efficiency table at two or three loads. Compare with the analytical estimate and say which one is measured. |
| 10 | 15–21 Feb 2027 | BLDC notes, `python -m bldc.sixstep` and `python -m bldc.foc`. If the ESC has arrived, arm it with the propeller off and a 1000 µs pulse. |
| 11 | 22–28 Feb 2027 | Sensored six-step. Confirm hall codes, direction, and a PI speed step. Record rpm from the firmware next to a tachometer or a marked shaft. `TBD` if the tachometer reading is not done. |
| 12 | 1–7 Mar 2027 | One page per project a recruiter can skim: block diagram, one plot, one scope or serial photo, the measurement table. Resume bullets only where a number is real. |

Through March 2027: apply to internships in BMS, motor control, DC-DC / onboard chargers, and embedded firmware on EV programmes. The prep guide lists what to be ready to talk about.

## Run everything that does not need a board

Python 3.11 or newer:

```bash
pip install -r requirements-dev.txt
ruff check .
pytest
```

Regenerate simulation figures (these are simulations, not lab results):

```bash
cd 03-dc-dc-buck-converter && python -m buck.design && python -m buck.simulate
cd ../04-bldc-motor-control && python -m bldc.sixstep && python -m bldc.foc
cd ../02-can-bus-network && python -m canlog.logger --mode virtual --duration 2
```

Firmware (first run downloads the ESP32 toolchain; PlatformIO pins `espressif32@6.9.0`):

```bash
pio run -d 01-battery-monitoring-system/firmware
pio run -d 02-can-bus-network/firmware
pio run -d 03-dc-dc-buck-converter/firmware
pio run -d 04-bldc-motor-control/firmware
```

GitHub Actions runs the same lint, pytest, and four firmware builds.

## Safety, once, for the whole repo

Li-ion cells can vent and burn. A 12 V bench supply can still dump a lot of current into a short. A BLDC propeller is a cutting tool. Each project README has the limits for that build. The firmware cutoff on the pack monitor is one software path. It is not a certified protector, and this repo does not implement a charger.

## License

[MIT](LICENSE), Mayur Aditya Rawat, 2026.
