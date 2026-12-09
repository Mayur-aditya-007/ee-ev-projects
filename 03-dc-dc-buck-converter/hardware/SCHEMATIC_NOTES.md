# Schematic notes — 12 V to 5 V async buck

This is the circuit to finish in KiCad before any board is ordered. The files in `kicad/` are an empty project with that title, not a routed board.

## Power stage

```
12 V ---- fuse ----+---- Q1 drain
                    |         |
                 Cin 100 uF   Q1 source ----+---- L1 47 uH ----+---- Vout 5 V
                    |                       |                  |
                   GND                     D1 anode           Cout 100 uF
                                            |                  |
                                           GND                GND
                                           
                                           D1 cathode at the switch node
```

- Q1 is the high-side switch. A logic GPIO cannot be its gate driver. Use a high-side or bootstrapped driver, or start from a buck module and only hang the ESP32 on the feedback divider.
- D1 cathode at the switch node, anode at GND (async freewheel).
- Put Cin next to Q1 and D1. That loop is where the high di/dt lives.
- Feedback: 10 k from Vout to the ADC node, 10 k from the ADC node to GND. ESP32 GND is the converter GND.
- A 100 nF ceramic in parallel with Cout, and another across the ADC node, keeps the scope picture and the ADC quieter.

## Synchronous option

Replace D1 with a low-side N-MOSFET and a driver that inserts dead time. Set the calculator to `--topology sync`. Do not turn both FETs on together; the firmware in this repo does not generate complementary gate signals or dead time. It produces one duty command.

## What the skeleton KiCad project is for

Open `kicad/buck.kicad_pro`, draw the symbols from this note, then lay out the board. Until that drawing exists, build on a breadboard or on copper-clad with a short switch loop. Record measured ripple and efficiency in the project README table; leave the cells as `TBD after build` until then.
