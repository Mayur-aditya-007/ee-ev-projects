#pragma once

#include <Arduino.h>

// Minimal INA219 reader. Current is shunt voltage / Rshunt, so it does not
// depend on the chip's calibration register. Bus voltage is the INA219's own
// high-side reading and is logged next to the ADC divider as a cross-check.
class Ina219 {
  public:
    bool begin(uint8_t address, int sda, int scl, float shunt_ohm);
    bool read(float *amps, float *bus_v);

  private:
    uint8_t address_ = 0x40;
    float shunt_ohm_ = 0.1f;
    bool write16(uint8_t reg, uint16_t value);
    bool read16(uint8_t reg, uint16_t *value);
};
