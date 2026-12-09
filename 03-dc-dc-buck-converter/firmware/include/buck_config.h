#pragma once

// 12 V -> 5 V teaching converter. PWM is a logic signal for a gate driver.
// Do not connect GPIO18 to a MOSFET gate with only a resistor.

static constexpr int PIN_PWM = 18;
static constexpr int PIN_VOUT = 34;
static constexpr int PWM_HZ = 20000;
static constexpr int PWM_BITS = 10;

// 10k from Vout to the ADC node, 10k from the node to GND → multiply ADC by 2.
// Replace with V_dmm / V_adc after you measure both.
static constexpr float VDIV_RATIO = 2.0f;

static constexpr float V_DEFAULT = 5.0f;
static constexpr float V_TRIP = 6.5f;
static constexpr float DUTY_MAX = 0.90f;
static constexpr float KP = 0.08f;
static constexpr float KI = 40.0f;
