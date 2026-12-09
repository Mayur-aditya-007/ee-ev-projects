#include "ina219.h"

#include <Wire.h>

namespace {
constexpr uint8_t kRegConfig = 0x00;
constexpr uint8_t kRegShunt = 0x01;
constexpr uint8_t kRegBus = 0x02;
// 32 V range, PGA /8 (320 mV), 12-bit samples, continuous shunt+bus.
constexpr uint16_t kConfig = 0x399F;
}  // namespace

bool Ina219::begin(uint8_t address, int sda, int scl, float shunt_ohm) {
    address_ = address;
    shunt_ohm_ = shunt_ohm;
    Wire.begin(sda, scl);
    Wire.setClock(100000);
    return write16(kRegConfig, kConfig);
}

bool Ina219::write16(uint8_t reg, uint16_t value) {
    Wire.beginTransmission(address_);
    Wire.write(reg);
    Wire.write(static_cast<uint8_t>(value >> 8));
    Wire.write(static_cast<uint8_t>(value & 0xFF));
    return Wire.endTransmission() == 0;
}

bool Ina219::read16(uint8_t reg, uint16_t *value) {
    Wire.beginTransmission(address_);
    Wire.write(reg);
    if (Wire.endTransmission(false) != 0) return false;
    if (Wire.requestFrom(static_cast<int>(address_), 2) != 2) return false;
    const uint16_t hi = Wire.read();
    const uint16_t lo = Wire.read();
    *value = static_cast<uint16_t>((hi << 8) | lo);
    return true;
}

bool Ina219::read(float *amps, float *bus_v) {
    uint16_t raw_shunt = 0;
    uint16_t raw_bus = 0;
    if (!read16(kRegShunt, &raw_shunt) || !read16(kRegBus, &raw_bus)) return false;
    const int16_t shunt = static_cast<int16_t>(raw_shunt);
    // Shunt register LSB is 10 µV.
    *amps = (static_cast<float>(shunt) * 10e-6f) / shunt_ohm_;
    // Bus register: bits 15..3, 4 mV LSB. Bit 0 is overflow, bit 1 is ready.
    *bus_v = static_cast<float>(raw_bus >> 3) * 0.004f;
    return true;
}
