#pragma once

#include <stdint.h>
#include <string.h>

// Intel (little-endian) layout shared with dbc/ev.dbc and canlog/decode.py.
// 500 kbit/s, 11-bit identifiers.

static constexpr uint32_t CAN_ID_BMS = 0x100;
static constexpr uint32_t CAN_ID_VCU = 0x200;
static constexpr int CAN_BITRATE_KBIT = 500;

inline void write_le_u16(uint8_t *dest, int value) {
    dest[0] = static_cast<uint8_t>(value & 0xFF);
    dest[1] = static_cast<uint8_t>((value >> 8) & 0xFF);
}

inline void pack_vcu(uint8_t *dest, float speed_kmh, int rpm, float throttle_pct) {
    memset(dest, 0, 8);
    const int speed_raw = static_cast<int>(speed_kmh / 0.1f + 0.5f);
    const int throttle_raw = static_cast<int>(throttle_pct / 0.5f + 0.5f);
    write_le_u16(dest, speed_raw);
    write_le_u16(dest + 2, rpm);
    dest[4] = static_cast<uint8_t>(throttle_raw);
}

inline void pack_bms(uint8_t *dest, float pack_v, float current_a, float temp_c, float soc_pct,
                     uint8_t fault_flags) {
    memset(dest, 0, 8);
    const int voltage_raw = static_cast<int>(pack_v / 0.01f + (pack_v >= 0 ? 0.5f : -0.5f));
    const int current_raw = static_cast<int>(current_a / 0.01f + (current_a >= 0 ? 0.5f : -0.5f));
    const int temp_raw = static_cast<int>(temp_c / 0.1f + (temp_c >= 0 ? 0.5f : -0.5f));
    const int soc_raw = static_cast<int>(soc_pct / 0.5f + 0.5f);
    write_le_u16(dest, voltage_raw);
    write_le_u16(dest + 2, current_raw);
    write_le_u16(dest + 4, temp_raw);
    dest[6] = static_cast<uint8_t>(soc_raw);
    dest[7] = fault_flags;
}
