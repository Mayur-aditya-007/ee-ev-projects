#pragma once

// Thresholds below are the same numbers as bms/faults.py.
// Positive current is discharge (current leaving the pack).

static constexpr float CELL_OV_V = 4.20f;
static constexpr float CELL_UV_V = 3.00f;
static constexpr float DISCHARGE_OC_A = 5.0f;
static constexpr float CHARGE_OC_A = 2.5f;
static constexpr float OT_C = 60.0f;
static constexpr float IMBALANCE_WARN_V = 0.10f;

// Nameplate of the cells you install. The SoC math uses this; it is not a
// measured capacity until you log a full discharge yourself.
#ifndef PACK_CAPACITY_AH
#define PACK_CAPACITY_AH 2.5f
#endif

// 2: one mid-tap. 3: mid-tap plus the cell1+cell2 tap on GPIO33.
#ifndef PACK_S
#define PACK_S 2
#endif

// Divider from the sensed node down to pack negative (ESP32 GND).
// Vadc = Vnode * Rbot / (Rtop + Rbot). Replace with the resistors you measure.
static constexpr float CELL_R_TOP = 10000.0f;
static constexpr float CELL_R_BOT = 15000.0f;
static constexpr float PACK_R_TOP = 39000.0f;
static constexpr float PACK_R_BOT = 10000.0f;

// INA219 breakout shunt. The common module is 0.1 ohm, +/-320 mV → about +/-3.2 A.
#ifndef INA219_SHUNT_OHM
#define INA219_SHUNT_OHM 0.1f
#endif

// 10k NTC to GND, 10k to 3.3 V, Beta 3950, 10k at 25 C. Replace if you buy another NTC.
static constexpr float NTC_R_FIXED = 10000.0f;
static constexpr float NTC_R0 = 10000.0f;
static constexpr float NTC_BETA = 3950.0f;
static constexpr float NTC_T0_K = 298.15f;

// Common relay modules are active-low. GPIO HIGH leaves the coil off.
#ifndef RELAY_ACTIVE_LOW
#define RELAY_ACTIVE_LOW 1
#endif
#ifndef RELAY_PIN
#define RELAY_PIN 26
#endif

// Set to 1 for the first flash: readings print, the relay is forced off.
#ifndef BRINGUP_RELAX_SENSORS
#define BRINGUP_RELAX_SENSORS 0
#endif

static constexpr int PIN_CELL1 = 34;
static constexpr int PIN_CELL12 = 33;  // 3S only: voltage of cell1+cell2
static constexpr int PIN_PACK = 35;
static constexpr int PIN_NTC = 32;
static constexpr int PIN_CLEAR = 27;  // active-low button to GND
static constexpr int PIN_LED = 2;

static constexpr int I2C_SDA = 21;
static constexpr int I2C_SCL = 22;
