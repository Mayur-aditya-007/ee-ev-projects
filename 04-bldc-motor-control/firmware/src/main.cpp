#include <Arduino.h>
#include <string.h>

#include "motor_config.h"

#if CONTROL_MODE_ESC

namespace {
int pulse_us = 1000;
bool arm_window_done = false;
bool pot_has_been_low = false;
bool use_serial = false;
uint32_t boot_ms = 0;
char line[24];
size_t line_len = 0;

void write_pulse(int pulse) {
    if (pulse < 1000) pulse = 1000;
    if (pulse > 2000) pulse = 2000;
    pulse_us = pulse;
    const uint32_t counts = static_cast<uint32_t>(pulse_us) * 65535u / 20000u;
    ledcWrite(0, counts);
}
}  // namespace

void setup() {
    Serial.begin(115200);
    analogReadResolution(12);
    analogSetPinAttenuation(PIN_POT, ADC_11db);
    ledcSetup(0, 50, 16);
    ledcAttachPin(PIN_ESC, 0);
    write_pulse(1000);
    boot_ms = millis();
    Serial.println("ESC pulse — holding 1000 us while the ESC arms");
    Serial.println("propeller off, motor clamped, supply current-limited");
    Serial.println("command: us <1000-2000>");
}

void loop() {
    const uint32_t now = millis();
    if (!arm_window_done && now - boot_ms > 3000) {
        arm_window_done = true;
        Serial.println("arm window elapsed; output stays at 1000 us until the pot is low");
    }

    while (Serial.available()) {
        const char c = static_cast<char>(Serial.read());
        if (c == '\n' || c == '\r') {
            line[line_len] = '\0';
            if (strncmp(line, "us ", 3) == 0 && arm_window_done) {
                use_serial = true;
                write_pulse(atoi(line + 3));
                Serial.printf("pulse %d us\n", pulse_us);
            } else if (strcmp(line, "pot") == 0) {
                use_serial = false;
                Serial.println("following the potentiometer");
            } else if (line_len > 0) {
                Serial.println("commands: us <1000-2000> after the arm window, pot");
            }
            line_len = 0;
        } else if (line_len + 1 < sizeof(line)) {
            line[line_len++] = c;
        }
    }

    const int pot_mv = analogReadMilliVolts(PIN_POT);
    if (pot_mv < 300) pot_has_been_low = true;
    // A mid-scale pot must not start the motor. Serial `us` holds the pulse
    // until the user sends `pot`.
    if (!use_serial) {
        if (arm_window_done && pot_has_been_low) {
            const int mapped = 1000 + static_cast<int>((pot_mv / 3300.0f) * 1000.0f);
            write_pulse(mapped);
        } else {
            write_pulse(1000);
        }
    }

    static uint32_t last_print = 0;
    if (now - last_print >= 200) {
        last_print = now;
        Serial.printf("{\"pulse_us\":%d,\"pot_mV\":%d,\"armed\":%s}\n", pulse_us, pot_mv,
                      (arm_window_done && pot_has_been_low) ? "true" : "false");
    }
}

#else

namespace {
// bit0 = H1, bit1 = H2, bit2 = H3. 1 = high side PWM, 0 = low side on, -1 = off.
// Sequence 1-3-2-6-4-5. If the shaft runs backward, swap two motor phases.
constexpr int8_t kSteps[8][3] = {
    {0, 0, 0},
    {1, 0, -1},
    {-1, 1, 0},
    {1, -1, 0},
    {-1, 0, 1},
    {0, -1, 1},
    {0, 1, -1},
    {0, 0, 0},
};

constexpr int kEn[3] = {PIN_EN_A, PIN_EN_B, PIN_EN_C};
constexpr int kIn[3] = {PIN_IN_A, PIN_IN_B, PIN_IN_C};

volatile uint32_t period_us = 0;
volatile uint32_t last_edge_us = 0;

bool closed_loop = true;
float duty = 0.0f;
float rpm_ref = 0.0f;
float integ = 0.0f;
uint32_t last_ms = 0;
char line[24];
size_t line_len = 0;

void IRAM_ATTR on_hall_edge() {
    const uint32_t now = micros();
    const uint32_t dt = now - last_edge_us;
    if (dt > 80) {
        period_us = dt;
        last_edge_us = now;
    }
}

uint8_t read_halls() {
    uint8_t bits = 0;
    if (digitalRead(PIN_H1)) bits |= 0x1;
    if (digitalRead(PIN_H2)) bits |= 0x2;
    if (digitalRead(PIN_H3)) bits |= 0x4;
    return bits;
}

void write_leg(int index, int8_t state, int pwm_counts) {
    const int full = (1 << PWM_BITS) - 1;
    if (state > 0) {
        digitalWrite(kIn[index], HIGH);
        ledcWrite(index, pwm_counts);
    } else if (state == 0) {
        digitalWrite(kIn[index], LOW);
        ledcWrite(index, full);
    } else {
        digitalWrite(kIn[index], LOW);
        ledcWrite(index, 0);
    }
}

void apply(uint8_t hall, float duty_cmd) {
    const int full = (1 << PWM_BITS) - 1;
    const int counts = static_cast<int>(duty_cmd * static_cast<float>(full));
    if (hall == 0 || hall == 7) {
        for (int i = 0; i < 3; ++i) write_leg(i, -1, 0);
        return;
    }
    for (int i = 0; i < 3; ++i) write_leg(i, kSteps[hall][i], counts);
}

float read_rpm() {
    const uint32_t per = period_us;
    const uint32_t edge = last_edge_us;
    if (per == 0 || micros() - edge > 200000) return 0.0f;
    return 10000000.0f / (static_cast<float>(per) * static_cast<float>(POLE_PAIRS));
}
}  // namespace

void setup() {
    Serial.begin(115200);
    pinMode(PIN_H1, INPUT_PULLUP);
    pinMode(PIN_H2, INPUT_PULLUP);
    pinMode(PIN_H3, INPUT_PULLUP);
    pinMode(PIN_IN_A, OUTPUT);
    pinMode(PIN_IN_B, OUTPUT);
    pinMode(PIN_IN_C, OUTPUT);
    for (int i = 0; i < 3; ++i) {
        ledcSetup(i, PWM_HZ, PWM_BITS);
        ledcAttachPin(kEn[i], i);
        ledcWrite(i, 0);
        digitalWrite(kIn[i], LOW);
    }
    attachInterrupt(digitalPinToInterrupt(PIN_H1), on_hall_edge, CHANGE);
    attachInterrupt(digitalPinToInterrupt(PIN_H2), on_hall_edge, CHANGE);
    attachInterrupt(digitalPinToInterrupt(PIN_H3), on_hall_edge, CHANGE);
    Serial.println("six-step — duty stays 0 until you set a speed");
    Serial.println("commands: rpm <setpoint>, d <0-1 duty, open loop>, loop");
    Serial.printf("pole pairs %d (set POLE_PAIRS to the motor you bought)\n", POLE_PAIRS);
    Serial.println("driver enable pins, not bare MOSFET gates");
}

void loop() {
    const uint32_t now = millis();
    float dt = 0.0f;
    if (last_ms != 0) dt = (now - last_ms) / 1000.0f;
    if (dt > 0.05f) dt = 0.05f;
    last_ms = now;

    const float rpm = read_rpm();
    const uint8_t hall = read_halls();

    if (closed_loop && dt > 0.0f && hall != 0 && hall != 7) {
        const float cap = (rpm < 300.0f) ? START_DUTY_MAX : DUTY_MAX;
        const float error = rpm_ref - rpm;
        const float tentative = KP * error + KI * integ;
        if (tentative > 0.0f && tentative < cap) integ += error * dt;
        if (integ > 400.0f) integ = 400.0f;
        if (integ < 0.0f) integ = 0.0f;
        duty = KP * error + KI * integ;
        if (duty < 0.0f) duty = 0.0f;
        if (duty > cap) duty = cap;
    }
    apply(hall, duty);

    while (Serial.available()) {
        const char c = static_cast<char>(Serial.read());
        if (c == '\n' || c == '\r') {
            line[line_len] = '\0';
            if (strncmp(line, "rpm ", 4) == 0) {
                closed_loop = true;
                rpm_ref = atof(line + 4);
                Serial.printf("speed setpoint %.0f rpm\n", rpm_ref);
            } else if (line[0] == 'd' && line[1] == ' ') {
                closed_loop = false;
                duty = atof(line + 2);
                if (duty < 0.0f) duty = 0.0f;
                if (duty > START_DUTY_MAX) duty = START_DUTY_MAX;
                Serial.printf("open-loop duty %.2f (capped at %.2f)\n", duty, START_DUTY_MAX);
            } else if (strcmp(line, "loop") == 0) {
                closed_loop = true;
                Serial.println("PI speed loop");
            } else if (line_len > 0) {
                Serial.println("commands: rpm <setpoint>, d <duty>, loop");
            }
            line_len = 0;
        } else if (line_len + 1 < sizeof(line)) {
            line[line_len++] = c;
        }
    }

    static uint32_t last_print = 0;
    if (now - last_print >= 200) {
        last_print = now;
        Serial.printf("{\"rpm\":%.0f,\"ref\":%.0f,\"duty\":%.3f,\"hall\":%u,\"mode\":\"%s\"}\n", rpm,
                      rpm_ref, duty, hall, closed_loop ? "pi" : "open");
    }
}

#endif
