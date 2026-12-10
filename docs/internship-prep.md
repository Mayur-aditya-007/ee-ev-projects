# Internship prep

Use this while the four projects are being built, and again in March 2027 when applications go out. The point of the portfolio is to talk through circuits and firmware you have actually had on the bench. Fill the blanks with numbers from your notes. If a measurement is not done, say so. A blank beats a guessed millivolt.

Roles this set of projects lines up with: BMS / battery-firmware intern, motor-control or inverter intern, DC-DC and onboard-charger intern, embedded firmware on an EV electronics team.

## Skills worth being able to explain on a whiteboard

- A buck converter: where the switch, diode or low-side FET, inductor, and capacitors go, and which loop has the high di/dt.
- Duty cycle in CCM for a sync buck and for an async buck with a diode drop. What CCM means, and the check ΔIL < 2·Iout.
- A PI loop: what P does, what I does, and what happens if the integrator keeps winding while the duty cycle is already at the rail.
- Why a current loop is faster than a speed loop, in one sentence and a sketch.
- Six-step commutation versus a dq current loop. You do not have to pretend the ESP32 sketch is FOC. The dq model is in `04-bldc-motor-control/bldc/foc.py`. The firmware is hall six-step or an ESC pulse.
- CAN: two wires, dominant and recessive, why arbitration needs a dominant zero, why both ends of the bus have 120 Ω.
- A DBC scale: raw integer, factor, offset, and the byte order you used (Intel / little-endian in `dbc/ev.dbc`).
- BMS limits: cell OV, UV, charge and discharge OC, OT. Why coulomb counting drifts and why an OCV reading is only trusted at rest.
- What your cutoff can and cannot do. One GPIO and one relay is not a redundant hardware protector.

The Python scripts are the same studies a group might ask for in MATLAB or Simulink (averaged buck, switched buck, six-step, dq speed loop). If an interviewer wants Simulink specifically, offer to rebuild one block diagram there. Do not claim a Simulink file that is not in the repo.

## Interview topics

### Converter topologies

A buck only steps down. In continuous conduction an ideal synchronous buck has `Vout = D · Vin`. With an async diode, volt-second balance gives `Vout = D · Vin − (1 − D) · Vf`, so `D = (Vout + Vf) / (Vin + Vf)`. That is what `buck/design.py` implements. The inductor equation used here is `L = (Vin − Vout) · D / (fsw · ΔIL)`, and the capacitor estimate is `C = ΔIL / (8 · fsw · ΔVcap)` after the ESR term `ΔIL · ESR` is subtracted from the ripple budget.

A boost steps up and has a right-half-plane zero in CCM, so its voltage loop is slower to compensate than a buck. A buck-boost (or a 4-switch buck-boost) is what you reach for when the battery can sit on either side of the output rail. You do not need to have built those. You do need to not call the project 03 circuit a boost.

Synchronous rectification replaces the diode drop with `I²·Rds` and needs dead time so the two FETs never make a shoot-through path. The ESP32 sketch in project 03 emits one duty command. It does not generate complementary gate signals. Say that out loud if someone asks.

Losses you can sketch: high-side conduction `D·I²·Rds`, diode `(1−D)·I·Vf` or low-side `I²·Rds`, a rough switching term `½·Vin·I·(tr+tf)·fsw`, inductor `I²·DCR`. `estimate_losses()` is that split. It is not an efficiency measurement. The measurement procedure is in the buck README, and the table there stays `TBD after build` until you fill it.

### Control basics

On the buck, the outer (and only) loop is voltage. Error is `Vref − Vout`. Duty is `Kp·e + Ki·∫e`. If the output is already at 0 or at `DUTY_MAX`, the firmware stops integrating so a saturated start does not wind the integrator up. The simulation uses the same idea.

On the motor, speed error becomes a duty command (six-step) or an `iq` reference (the dq model). The dq model then runs a faster current PI with `vd/vq` decoupling terms `ωe·L·iq` and `ωe·λ`. Current bandwidth above speed bandwidth is the usual split. You can point at `bldc/foc.py` and say the firmware has not grown a current loop yet.

Expect the question "how did you tune it?". Honest answer for the starter: the simulation gains are chosen so the teaching model settles in the pytest window; the firmware gains are conservative starting values (`KP`, `KI` in the headers) and get replaced after a step response on the bench. Quote the measured overshoot and settling time once you have them.

### CAN

CANH and CANL are a differential pair. A dominant bit (logical 0) wins over a recessive bit (logical 1), which is how non-destructive arbitration works: the lowest identifier keeps talking. Standard frames in this repo are 11-bit, 500 kbit/s, the rate set by `TWAI_TIMING_CONFIG_500KBITS()`.

Termination is 120 Ω at each physical end of the bus, between CANH and CANL. Two nodes: one resistor at each transceiver. If a USB-CAN adapter is a third stub in the middle, do not add a third 120 Ω. A missing terminator and a missing ACK look similar at first (error frames, then bus-off). The firmware calls `twai_initiate_recovery()` if the controller reports bus-off, and prints that. `CAN_NO_ACK` exists only so one board can be scoped before the second node exists. Turn it off for the real pair.

The DBC is the contract. `tests/test_decode.py` encodes a reference frame with cantools and checks that `firmware/src/main.cpp` still contains those bytes. The boot line `pack self-check ok` means the C packer reproduced them. Fault bits are the same as the pack monitor: bit0 OV, bit1 UV, bit2 OC, bit3 OT.

Signals on the two nodes start as synthetic ramps so the bus can be brought up before a wheel-speed sensor exists. Call them synthetic. When you replace a ramp with a real sensor, change the comment and the README.

### BMS concepts

Series cells need a voltage per cell, not only a pack voltage. The 2S starter measures the mid-tap and the pack, and subtracts. That subtraction is only as good as the divider calibration. A 3S build uses GPIO33 for the cell1+cell2 tap (`PACK_S=3`).

Thresholds in `bms/faults.py` and `firmware/include/bms_config.h` match, and a test fails if the header drifts: OV 4.20 V/cell, UV 3.00 V/cell, discharge OC 5.0 A, charge OC 2.5 A, OT 60 °C. Imbalance of 0.10 V is a warning, not a cutoff, so you can still characterise a mismatched pair. A production pack may open on a much larger delta. That threshold is a later experiment.

Positive current leaves the pack (discharge). The INA219 is read as shunt voltage / 0.1 Ω, high-side, so a load on the far side of the shunt reads positive. If the sign is backwards on the bench, the shunt is flipped; say that, and fix the wiring rather than hiding it in software until you understand it.

SoC is ampere-hour counting from a rest OCV seed. While `|I| ≤ 50 mA`, the estimate blends toward the OCV table with a 30 s time constant. Under load at boot, SoC stays unknown (`null` on the wire) instead of starting at a made-up 50 %. The OCV table is a representative NMC/NCA shape. Replace it with your cell's datasheet or with a discharge log before you quote SoC to anyone.

The relay opens on a latched fault and on a missing sensor. `clear` over serial, or the button, only works when the live sample is back inside the limits. `BRINGUP_RELAX_SENSORS=1` prints readings and forces the relay off, so the first flash cannot close into a wiring mistake.

Cell balancing, contactor economizers, isolation monitoring, and charge control are out of scope. This board is not a charger. Charge the cells with a proper charger, on a non-flammable surface, and do not leave them unattended.

## Resume bullets

Write these only after the matching measurement exists. Keep the unit you actually recorded.

Pack monitor:

- Monitored a ___S 18650 pack on an ESP32 (INA219 high-side current, resistive cell taps, 10 kΩ NTC) and opened a series relay on latched OV/UV/OC/OT. After calibration, cell voltage agreed with a DMM to ___ mV and current to ___ mA (TBD after build).
- Estimated SoC by coulomb counting with a rest OCV correction (30 s blend). On a logged discharge of ___ Ah the counter finished at ___ % versus a rest OCV of ___ % (TBD after build).

CAN:

- Brought up a two-node 500 kbit/s CAN bus (ESP32 TWAI + SN65HVD230) with a DBC for pack and vehicle frames, and a Python logger using python-can and cantools. Reference frame `0x200 / 42.5 km/h` packs to the bytes checked in CI. On the bench, bus load and error counters were ___ (TBD after build).

Buck:

- Sized a 12 V to 5 V, 2 A async buck (duty, L, C from the CCM equations) and ran an LTspice transient plus a Python averaged model with a PI voltage loop. Measured efficiency at ___ A was ___ % versus an analytical estimate of ___ % (TBD after build). Measured output ripple was ___ mV (TBD after build).

BLDC:

- Simulated six-step and a dq speed loop for a teaching motor, then ran hall-sensor six-step on an ESP32 into a ___ driver. Closed-loop step from ___ rpm to ___ rpm settled in ___ s with ___ % overshoot (TBD after build).

Drop any bullet whose blank is still empty. A shorter resume that matches your notebook is the one to send.

## What to leave out

- Any efficiency, ripple, SoC error, or rpm figure that did not come from your instrument.
- "Designed a BMS" if the only cutoff is this firmware and a relay module. "Built a pack monitor with a software cutoff" is the accurate line.
- "Implemented FOC" for the ESP32 sketch. The sketch is six-step or an ESC pulse. FOC is the Python dq model.
- A KiCad fabrication claim. `03-dc-dc-buck-converter/hardware/kicad/` is a skeleton. The schematic notes are the circuit. The board is real when you have finished it and ordered it.

## March 2027

Week 12 (1–7 March) is for the write-up: one plot or scope shot per project, the measurement table updated, a two-minute video of the live serial log or the dashboard. Send applications through the rest of March to teams that do BMS, traction or auxiliary motor control, DC-DC, and embedded firmware. Link this repo. In the mail, point at one project and one thing you measured, and say what is still `TBD` if they ask for the rest.
