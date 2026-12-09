#include <Arduino.h>
#include <math.h>
#include <string.h>

#include "buck_config.h"

namespace {
enum class Mode { kOpen, kLoop };

Mode mode = Mode::kOpen;
float duty = 0.0f;
float vref = V_DEFAULT;
float integ = 0.0f;
bool ov_latched = false;
uint32_t last_ms = 0;
uint32_t last_print = 0;
char line[32];
size_t line_len = 0;

int duty_counts(float value) {
    const int full = (1 << PWM_BITS) - 1;
    if (value < 0.0f) value = 0.0f;
    if (value > 1.0f) value = 1.0f;
    return static_cast<int>(value * static_cast<float>(full) + 0.5f);
}

void apply_duty(float value) {
    if (ov_latched) value = 0.0f;
    if (value < 0.0f) value = 0.0f;
    if (value > DUTY_MAX) value = DUTY_MAX;
    duty = value;
    ledcWrite(0, duty_counts(duty));
}

float read_vout() {
    return analogReadMilliVolts(PIN_VOUT) / 1000.0f * VDIV_RATIO;
}

void handle_line(char *text) {
    if (strcmp(text, "loop") == 0) {
        mode = Mode::kLoop;
        integ = duty / KI;
        Serial.println("closed loop");
        return;
    }
    if (strcmp(text, "open") == 0) {
        mode = Mode::kOpen;
        Serial.println("open loop");
        return;
    }
    if (strcmp(text, "clear") == 0) {
        if (read_vout() < V_TRIP) {
            ov_latched = false;
            Serial.println("overvoltage latch cleared");
        } else {
            Serial.println("clear refused: output still above the trip");
        }
        return;
    }
    if (text[0] == 'd' && text[1] == ' ') {
        mode = Mode::kOpen;
        const float percent = atof(text + 2);
        apply_duty(percent / 100.0f);
        Serial.printf("open-loop duty %.1f %%\n", duty * 100.0f);
        return;
    }
    if (text[0] == 'v' && text[1] == ' ') {
        vref = atof(text + 2);
        Serial.printf("setpoint %.3f V\n", vref);
        return;
    }
    Serial.println("commands: d <percent>, loop, open, v <volts>, clear");
}
}  // namespace

void setup() {
    Serial.begin(115200);
    analogReadResolution(12);
    analogSetPinAttenuation(PIN_VOUT, ADC_11db);
    ledcSetup(0, PWM_HZ, PWM_BITS);
    ledcAttachPin(PIN_PWM, 0);
    apply_duty(0.0f);
    Serial.println("buck PWM — duty is 0 until you command it");
    Serial.println("GPIO18 is a gate-driver input, not a power FET gate");
    Serial.printf("default setpoint %.2f V, trip %.2f V, divider ratio %.3f\n", vref, V_TRIP,
                  VDIV_RATIO);
    Serial.println("commands: d <percent>, loop, open, v <volts>, clear");
}

void loop() {
    const uint32_t now = millis();
    float dt = 0.0f;
    if (last_ms != 0) dt = (now - last_ms) / 1000.0f;
    if (dt > 0.05f) dt = 0.05f;
    last_ms = now;

    const float vout = read_vout();
    if (vout > V_TRIP) ov_latched = true;

    if (!ov_latched && mode == Mode::kLoop && dt > 0.0f) {
        const float error = vref - vout;
        const float tentative = KP * error + KI * integ;
        if (tentative > 0.0f && tentative < DUTY_MAX) integ += error * dt;
        apply_duty(KP * error + KI * integ);
    } else {
        apply_duty(ov_latched ? 0.0f : duty);
    }

    while (Serial.available()) {
        const char c = static_cast<char>(Serial.read());
        if (c == '\n' || c == '\r') {
            line[line_len] = '\0';
            if (line_len > 0) handle_line(line);
            line_len = 0;
        } else if (line_len + 1 < sizeof(line)) {
            line[line_len++] = c;
        }
    }

    if (now - last_print >= 200) {
        last_print = now;
        Serial.printf(
            "{\"vout\":%.3f,\"adc_mV\":%d,\"duty\":%.3f,\"mode\":\"%s\",\"setpoint\":%.3f,"
            "\"ov\":%s}\n",
            vout, analogReadMilliVolts(PIN_VOUT), duty, mode == Mode::kLoop ? "loop" : "open", vref,
            ov_latched ? "true" : "false");
    }
}
