# 04 — BLDC motor control

Two host models and two firmware images.

The host side is a six-step speed loop (trapezoidal back-EMF, one conducting pair, PI duty) and a simpler dq / FOC-style speed loop (PI speed → `iq`, PI current, `Te = 1.5 · pole_pairs · λ · iq`). Both use a **teaching motor**, not a measured 2212. Parameters live in `bldc/sixstep.py` and `bldc/foc.py`. Replace `R`, `Ke` or `λ`, and `J` when you have measured them.

The firmware is either:

- `sixstep` — hall sensors and an L6234-class driver (enable + direction per phase), PI speed, or
- `esc` — a 1000–2000 µs pulse for a hobby ESC.

The ESP32 sketch is not field-oriented control. If you talk about FOC, point at `bldc/foc.py` and say the bench firmware is six-step.

## Goal, and why it is worth showing

Motor-control teams want commutation, a sensor, and a speed loop you can draw. Six-step with halls is the honest first build. The dq model shows you know what the next loop is (current in the rotating frame, `id = 0` on a surface magnet machine) without pretending the devkit already does SVM.

## Block diagram

```mermaid
flowchart LR
  halls[Hall sensors]
  mcu[ESP32]
  drv[L6234 or DRV8302-class driver]
  motor[Sensored BLDC]
  esc[Hobby ESC]
  halls --> mcu
  mcu -->|EN and IN| drv --> motor
  mcu -->|optional 50 Hz pulse| esc --> motor
```

Build the ESC path first if that is the hardware you have. It does not need halls. The six-step path needs a sensored motor. A sensorless hobby motor will not run on the `sixstep` image.

## Models

```bash
cd 04-bldc-motor-control
pip install -r requirements.txt
python -m bldc.sixstep --omega-ref 250
python -m bldc.foc --omega-ref 200
```

Plots land in `plots/sixstep.png` and `plots/foc.png` (gitignored). Titles say simulation. pytest checks that the six-step run finishes near 250 rad/s and the dq run near 200 rad/s, on this teaching parameter set. That is a property of the model, not a bench result.

Phase back-EMF is a 120°-flat trapezoid with the zero sequence removed, so the three phases sum to zero the way a star winding does. Commutation in the model energises the highest phase and returns through the lowest. The firmware uses a hall lookup instead, because the board does not know electrical angle until the halls are aligned. If the shaft turns the wrong way, swap two motor phases and write down which pair.

Teaching-motor six-step parameters (not a datasheet): phase R 0.5 Ω, phase L 200 µH, `Ke` 0.01 V per rad/s of mechanical speed, J 5e-5 kg·m², 4 pole pairs, 12 V. The dq model uses R 0.4 Ω, L 0.5 mH, λ 0.005 Wb, 4 pole pairs.

How to replace them later, from the motor you bought:

- Phase resistance: DMM between two phases, divide by 2 for a star connection. Record the number.
- Back-EMF: spin at a known speed, measure line-line peak, convert to the constant your model uses. `TBD after build`.

## Bill of materials

**Approximate INR, rough estimate, late 2026, for budgeting only.** You do not need both drivers on day one. ESC first, six-step when the sensored motor and the driver are in hand.

| Qty | Part | Example | Approx. INR |
| --- | --- | --- | --- |
| 1 | ESP32 DevKit | ESP32-WROOM-32 | 400 |
| 1 | Sensored BLDC | Hall outputs you can level-shift to 3.3 V | 800–1,500 |
| 1 | Hobby ESC | 30 A class, for the `esc` image | 600–900 |
| 1 | Three-phase driver | L6234 breakout, or a DRV8302-class module, for `sixstep` | 250–900 |
| 1 | Supply | 12 V, a few amps, current limit | 700–1,200 if you do not already have one |
| 1 | Fuse | 5 A in the motor supply | 20 |
| — | Hall interface | 10 kΩ pull-ups to 3.3 V, or a divider if the halls are 5 V push-pull | 10 |

A sensorless motor plus an ESC is the smaller buy (ESP32, ESC, motor, supply). Add the sensored motor and the L6234/DRV board only for the six-step week.

## Wiring and pinout

### Six-step (`pio run -e sixstep`)

| Function | ESP32 | Goes to |
| --- | --- | --- |
| Hall 1 | GPIO16 | Hall, 3.3 V logic. Internal pull-up is on. Add an external 10 kΩ if the wire is long. |
| Hall 2 | GPIO17 | Same |
| Hall 3 | GPIO4 | Same |
| Phase A enable | GPIO18 | L6234 EN1, PWM when A is the high side, solid on when A is the low side, off when A floats |
| Phase A direction | GPIO19 | L6234 IN1 |
| Phase B enable | GPIO25 | EN2 |
| Phase B direction | GPIO26 | IN2 |
| Phase C enable | GPIO32 | EN3 |
| Phase C direction | GPIO33 | IN3 |

Hall code is bit0 = H1, bit1 = H2, bit2 = H3. The step table in `firmware/src/main.cpp` is a conventional 1-3-2-6-4-5 map (`A+B−`, `A+C−`, `B+C−`, `B+A−`, `C+A−`, `C+B−`). Codes 0 and 7 turn every enable off.

ESP32 pins are **not 5 V tolerant**. If the hall board is powered from 5 V, divide each output (for example 10 kΩ / 20 kΩ, or a level shifter) before it touches GPIO16/17/4.

`POLE_PAIRS` defaults to 7, a common 2212 count (14 magnets). Count the pairs on your motor or read the listing and change the `#define`. A wrong value scales the rpm reading. It does not change commutation.

The driver must provide dead time. This sketch does not. Do not point the EN/IN pins at bare MOSFET gates.

Boot duty is 0. The motor stays still until a command:

| Command | Effect |
| --- | --- |
| `rpm 1500` | PI speed loop, setpoint 1500 rpm |
| `d 0.15` | Open loop, duty capped at 0.25 so a first spin is gentle |
| `loop` | Back to the PI |

Below 300 rpm the PI duty cap is 0.25. Above that it may rise to 0.85. Serial prints rpm, setpoint, duty, hall code, and mode.

Speed comes from the time between hall edges: `rpm = 1e7 / (period_us · pole_pairs)`, i.e. six edges per electrical revolution. No edge for 200 ms reads as 0 rpm.

### ESC (`pio run -e esc`)

| Function | ESP32 | Goes to |
| --- | --- | --- |
| Servo pulse | GPIO18 | ESC signal input. 50 Hz, 1000–2000 µs. |
| Potentiometer | GPIO34 | Wiper of a pot between 3.3 V and GND. Optional. |

For the first 3 seconds the pulse is 1000 µs so a normal hobby ESC can arm. After that, the pot is ignored until the ADC has been seen under about 300 mV, so a mid-scale pot cannot start the motor as soon as arming ends. `us 1200` holds a fixed pulse. `pot` returns to the potentiometer.

Propeller off for every ESC test. The ESC's manual is the source of its arming pulse; 1000 µs is the usual idle, and some firmwares want a different endpoint. If the ESC does not arm, read its manual and change the idle pulse. Do not guess a higher pulse to "make it go".

## Build and flash

```bash
cd 04-bldc-motor-control/firmware
pio run                      # both images
pio run -e esc -t upload     # or -e sixstep
pio device monitor
```

Platform is `espressif32@6.9.0`, so `ledcSetup` / `ledcAttachPin` match Arduino-ESP32 2.x. A newer core renamed that API; stay on this pin until you plan to rewrite the PWM lines.

## Test plan

| Check | How | Pass | Result |
| --- | --- | --- | --- |
| Back-EMF set | `pytest` | Three phases sum to 0, each within 4/3 | Runs in CI |
| Six-step model | `pytest` | Speed finishes near the 250 rad/s reference | Runs in CI. Teaching motor. |
| dq model | `pytest` | Speed finishes near 200 rad/s, `id` near 0 | Runs in CI. Not the firmware. |
| ESC idle | Pulse pin on a scope, propeller off | About 1000 µs for the first 3 s | TBD after build |
| ESC throttle lockout | Pot at mid-scale during arm | Pulse stays 1000 µs until the pot has been low | TBD after build |
| Hall codes | Spin the shaft by hand, `sixstep` image, duty 0 | Serial hall field visits six codes and skips 0 and 7 | TBD after build |
| Direction | `d 0.1`, propeller off, shaft marked | Note CW or CCW; swap two phases if you wanted the other way | TBD after build |
| Speed loop | `rpm` step, plus a tachometer or a counted mark | Firmware rpm versus the external measurement | TBD after build |

## Safety

- Propeller off, or no propeller installed, until a low-duty spin in a clear area is boring. A 2212 at a few thousand rpm will cut.
- Current-limit the supply and fuse it. A wrong commutation state is a DC short through two phases for as long as the duty is high. The open-loop cap of 0.25 is not a hardware current limit.
- Clamp the motor. The reaction torque on a small motor is enough to walk it off a desk.
- Do not rewire phases while the bridge is enabled. Duty 0, supply off, then move wires.
- Halls at 5 V will damage the ESP32. Check the hall supply before the first connection.
- The L6234 or DRV board has a current and voltage rating. Stay inside it. A 12 V, few-amp bench supply into a 30 A ESC is a reasonable first setup; a low-impedance battery into a too-small driver is not.
- Stand off the plane of the propeller even after you think the firmware is idle. Confirm the pulse on a scope before the motor is connected.

## What to show a recruiter

1. The two simulation plots, titled as simulations of a teaching motor, and the parameter list.
2. A 30-second explanation of the six-step table and what you do if the direction is wrong.
3. Scope or logic-analyser shot of the three enable lines while the shaft turns, plus the hall code from serial. `TBD after build` until you have it.
4. One speed step: setpoint, firmware rpm, and an external measurement. The overshoot and settling time are the resume numbers. Leave them blank until then.
5. If you only finished the ESC path, show that, and say the six-step driver is the next board. Do not call the ESC pulse "FOC" or "six-step".
