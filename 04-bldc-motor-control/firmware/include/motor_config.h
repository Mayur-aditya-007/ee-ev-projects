#pragma once

// Halls. External 10k to 3.3 V if the sensors are open-collector.
// If the hall board is powered from 5 V, divide the outputs before they
// touch these pins. ESP32 inputs are not 5 V tolerant.
static constexpr int PIN_H1 = 16;
static constexpr int PIN_H2 = 17;
static constexpr int PIN_H3 = 4;

// L6234-style: ENx is the PWM/enable for a leg, INx is the direction.
// High phase: IN=1, EN=PWM. Low phase: IN=0, EN=100%. Open phase: EN=0.
static constexpr int PIN_EN_A = 18;
static constexpr int PIN_IN_A = 19;
static constexpr int PIN_EN_B = 25;
static constexpr int PIN_IN_B = 26;
static constexpr int PIN_EN_C = 32;
static constexpr int PIN_IN_C = 33;

// Hobby-ESC pulse pin, used by the esc environment only.
static constexpr int PIN_ESC = 18;
static constexpr int PIN_POT = 34;

// Count magnet pairs on the motor you buy. A wrong value scales the rpm reading.
#ifndef POLE_PAIRS
#define POLE_PAIRS 7
#endif

static constexpr int PWM_HZ = 20000;
static constexpr int PWM_BITS = 10;
static constexpr float KP = 0.0004f;
static constexpr float KI = 0.004f;
static constexpr float DUTY_MAX = 0.85f;
static constexpr float START_DUTY_MAX = 0.25f;
