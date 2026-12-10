# 03 — DC-DC buck converter

A 12 V to 5 V, about 2 A, step-down converter: the sizing equations, an averaged model with a PI voltage loop, a switched async simulation, an LTspice netlist, an ESP32 PWM sketch, and a KiCad skeleton plus the schematic notes to finish before any PCB is ordered.

All voltages in the Python output and in LTspice are **simulations or hand calculations**. The measurement table at the bottom is empty on purpose.

## Goal, and why it is worth showing

Power-electronics screens start from a buck: duty cycle, CCM, the inductor current triangle, and where the heat goes. This folder is that design at a current a bench supply can live with, plus a voltage loop you can explain without claiming a finished product.

The ESP32 pin is a **logic PWM for a gate driver**. It is not a MOSFET gate drive. The sketch also does not make a complementary low-side signal or dead time. If you build the synchronous version, the driver has to do that.

## Block diagram

```mermaid
flowchart LR
  vin[12 V bench supply]
  fuse[Fuse]
  hs[High-side switch]
  sw[Switch node]
  d1[Schottky to GND]
  l1[Inductor]
  cout[Cout]
  load[Load]
  fb[10k / 10k]
  mcu[ESP32 PWM and ADC]
  vin --> fuse --> hs --> sw
  sw --> d1
  sw --> l1 --> cout --> load
  cout --> fb --> mcu
  mcu -->|one duty command| hs
```

Async is the default (diode). Synchronous replaces the diode with a low-side FET and a driver that inserts dead time. Set `--topology sync` in the calculator for that case. Do not turn both FETs on from this firmware.

## Equations

Ideal sync, CCM: `D = Vout / Vin`.

Async, diode drop `Vf`: `D = (Vout + Vf) / (Vin + Vf)`, from `Vout = D·Vin − (1−D)·Vf`.

`L = (Vin − Vout) · D / (fsw · ΔIL)` with `ΔIL` set to 30 % of `Iout` by default, which is inside CCM (`ΔIL < 2·Iout`).

Capacitor: ESR uses `ΔIL · ESR` of the ripple budget; the rest is `C = ΔIL / (8 · fsw · ΔVcap)`.

Default study point: 12 V → 5 V, 2 A, 100 kHz, `Vf = 0.4 V`, 50 mV ripple budget, 10 mΩ ESR.

| Result | Value | What it is |
| --- | --- | --- |
| Duty, async | 5.4 / 12.4 ≈ 0.435 | Equation |
| Inductor | ≈ 50.8 µH | Equation. The netlist uses a stock 47 µH. |
| Capacitor | ≈ 17 µF | Equation. The netlist uses 100 µF, which only reduces ripple. |
| Peak inductor current | 2.3 A | `Iout + ΔIL/2` |

`estimate_losses()` adds a first-pass split (FET `I²R`, diode, a rough switching term, DCR, capacitor ESR). The printout says it is an analytical estimate. It is not a measured efficiency.

```bash
cd 03-dc-dc-buck-converter
pip install -r requirements.txt
python -m buck.design
python -m buck.simulate
```

`buck.simulate` writes `plots/buck_averaged.png` and `plots/buck_switching.png`. Those figures are the models, regenerated locally, and they are gitignored. Label them as simulation if you put them in a slide.

LTspice: open `ltspice/buck_12v_5v_async.cir` (or the `.asc`, which carries the same directives) and run the transient. Probe `V(out)` and `I(L1)`. That plot is also a simulation.

## Bill of materials

**Approximate INR, rough estimate, late 2026, for budgeting only.** A full copy with notes is `hardware/BOM.csv`.

| Qty | Part | Example | Approx. INR |
| --- | --- | --- | --- |
| 1 | ESP32 DevKit | ESP32-WROOM-32 | 400 |
| 1 | Gate driver, or a 5 V buck module you only sense | IR2101-class, or a module | 150 |
| 1 | N-MOSFET | 30 V logic-level, if you build the discrete stage | 25 |
| 1 | Schottky | SS54, 5 A, 40 V | 15 |
| 1 | Inductor | 47 µH, saturation above 2.3 A, 5 A is comfortable | 80 |
| 2 | Output capacitors | 100 µF, 25 V, low ESR, plus 100 nF ceramic | 25 |
| 1 | Input capacitor | 100 µF, 25 V, next to the switch | 15 |
| 2 | Feedback | 10 kΩ 1% and 10 kΩ 1% | 4 |
| 1 | Fuse | 3 A, in the 12 V lead | 20 |
| 1 | Dummy load | 2.5 Ω, 15 W or more (10 W at 5 V, 2 A) | 60 |
| 1 | Bench supply | 12 V, 3 A, current limit. Skip if you already have one | 0–1200 |

Rough total excluding a supply you already own: about **₹800–1,200**. Do not power this starter from mains. The input is a current-limited 12 V bench rail.

## Wiring and pinout

| Function | ESP32 | Circuit |
| --- | --- | --- |
| PWM | GPIO18 | Gate-driver input. 20 kHz, 10-bit LEDC. Not a FET gate. |
| Vout sense | GPIO34 | 10 kΩ from Vout to the pin, 10 kΩ from the pin to GND. 5 V → 2.5 V. |

`VDIV_RATIO` in `firmware/include/buck_config.h` is 2.0 for that divider. After you measure, set it to `V_dmm / V_adc`.

The power stage itself is drawn in `hardware/SCHEMATIC_NOTES.md`. Short loop: input cap, switch, diode. ESP32 ground is converter ground.

`hardware/kicad/` is an empty KiCad 8 project (sheet, board outline, title). Finish the schematic from the notes before you think about a PCB order. If KiCad asks to repair the board file, let it; the notes are the circuit.

## Build and flash

```bash
cd 03-dc-dc-buck-converter/firmware
pio run
pio run -t upload
pio device monitor
```

The sketch boots at **duty 0**, open loop. Nothing switches until you type a command.

| Command | Effect |
| --- | --- |
| `d 20` | Open loop, 20 % duty |
| `loop` | PI to the setpoint, starting from the current duty |
| `open` | Back to open loop, holding duty |
| `v 5.0` | Change the setpoint |
| `clear` | Clear the over-voltage latch if Vout is back under 6.5 V |

Above 6.5 V the duty is forced to 0 and latched. Serial prints `vout`, the raw ADC millivolts, duty, mode, and the latch, five times a second. Treat `vout` as uncalibrated until `VDIV_RATIO` has been checked against a DMM.

## Efficiency measurement

Do this only after open-loop Vout is stable and the fuse is in.

1. Current-limit the 12 V supply to a bit above the expected input current (about 1 A for 10 W out at a generous loss).
2. Measure `Vin` and `Iin` with a DMM, not only the supply's display.
3. Measure `Vout`. Measure `Iout` with a series ammeter, or measure the load resistance on a DMM and use `Iout = Vout / R`.
4. `η = (Vout · Iout) / (Vin · Iin)`.
5. Repeat at the loads you have. The 2.5 Ω resistor is the 2 A point and it dissipates 10 W. It gets hot. Give it air and a way to disconnect.
6. Write the analytical estimate from `python -m buck.design` next to the measured column, and keep the words "estimate" and "measured" on the right numbers.

| Load | Vin | Iin | Vout | Iout | η measured | η estimate | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | TBD after build | from `buck.design` | |
| | | | | | TBD after build | | |

Ripple: scope Vout, AC coupled, across the output cap, short ground spring. Record peak-to-peak. `TBD after build`.

## Test plan

| Check | How | Pass | Result |
| --- | --- | --- | --- |
| Calculator | `pytest` | Duty, L, and C match the hand numbers | Runs in CI |
| Averaged open loop | `pytest` | Tail sits on `D·Vin` | Runs in CI |
| Averaged PI | `pytest` | Tail within 50 mV of 5 V in the model | Runs in CI. This is not the board. |
| Switched async model | `pytest` | Mean near 5 V | Runs in CI |
| LTspice | Run the `.cir` | `V(out)` near 5 V in the plot | Your screenshot, still a simulation |
| Boot | Serial open, no `d` command | Duty prints 0, switch node quiet | TBD after build |
| Open loop | `d 40` on a 12 V input, dummy load | Vout in the region the duty predicts; record it | TBD after build |
| Calibration | DMM versus `adc_mV · ratio` | Update `VDIV_RATIO`, record the residual | TBD after build |
| Closed loop | `loop`, setpoint 5 V | Record overshoot and where it settles | TBD after build |
| OV latch | Only if you can do it without exceeding capacitor ratings | Duty goes to 0 above 6.5 V | TBD after build |
| Efficiency and ripple | Procedure above | Table filled | TBD after build |

## Safety

- Input is a current-limited 12 V bench supply. No mains wiring in this starter.
- Fuse the 12 V lead. A shorted FET or a backwards diode is a DC short.
- The dummy load dissipates `Vout² / R`. 10 W will burn a finger and can scorch a breadboard. Mount the resistor so the heat has somewhere to go.
- Do not probe with one hand on the switch node and the other on a ground that is not the converter ground.
- A car battery is a much stiffer 12 V source than a bench supply. If you ever move this circuit there, fuse it at the battery and do not do it until the bench version has survived a short-circuit test of the fuse. That move is out of scope for the first build.
- GPIO18 into a FET gate, with no driver, is how you get a half-on MOSFET and a hot package. Use a driver, or sense an existing module and do not re-implement the power stage until the driver is real.
- Input and output capacitors need a voltage rating above the rail they see, with margin. 25 V parts on a 12 V / 5 V circuit are the suggestion in the BOM, not a measured surge rating.

## What to show a recruiter

1. The calculator printout and one sentence on why the async duty is not 5/12.
2. The averaged-model plot and the LTspice plot, each titled as simulation.
3. A scope shot of the switch node and of Vout ripple, with the measured millivolts written on it (`TBD after build` until then).
4. The efficiency table with measured and estimated columns kept distinct.
5. The firmware serial log of a setpoint step, and the note that this PWM is one duty command into a driver, not a full synchronous gate-drive scheme.
6. The KiCad sheet only if you have actually drawn it. The skeleton alone is a starting point, not a board you ordered.
