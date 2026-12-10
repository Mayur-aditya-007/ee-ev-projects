#include <Arduino.h>
#include <HTTPClient.h>
#include <WiFi.h>
#include <math.h>
#include <string.h>

#include "bms_config.h"
#include "ina219.h"
#include "soc.h"

#if __has_include("secrets.h")
#include "secrets.h"
#endif

#ifndef WIFI_SSID
#define WIFI_SSID "YOUR_SSID"
#endif
#ifndef WIFI_PASS
#define WIFI_PASS "YOUR_PASSWORD"
#endif
#ifndef TELEMETRY_URL
#define TELEMETRY_URL "http://192.168.1.20:8000/api/telemetry"
#endif

namespace {
Ina219 ina;
SocState soc;
uint8_t latched_faults = 0;
bool output_enabled = false;
uint32_t last_sample_ms = 0;
uint32_t last_print_ms = 0;
uint32_t last_post_ms = 0;
uint32_t last_wifi_ms = 0;
char serial_line[32];
size_t serial_len = 0;

const bool kWifiWanted = strcmp(WIFI_SSID, "YOUR_SSID") != 0;

float divider_volts(int pin, float r_top, float r_bot) {
    const float vadc = analogReadMilliVolts(pin) / 1000.0f;
    return vadc * (r_top + r_bot) / r_bot;
}

float ntc_celsius(int pin) {
    const float vadc = analogReadMilliVolts(pin) / 1000.0f;
    // Open or shorted divider — caller treats NaN as a missing sensor.
    if (vadc < 0.05f || vadc > 3.20f) return NAN;
    const float r_ntc = NTC_R_FIXED * vadc / (3.30f - vadc);
    const float inv_t = (1.0f / NTC_T0_K) + logf(r_ntc / NTC_R0) / NTC_BETA;
    return (1.0f / inv_t) - 273.15f;
}

void relay_set(bool enable) {
    bool high = enable;
    if (RELAY_ACTIVE_LOW) high = !enable;
    digitalWrite(RELAY_PIN, high ? HIGH : LOW);
    digitalWrite(PIN_LED, enable ? HIGH : LOW);
    output_enabled = enable;
}

int append_flag(char *dst, size_t cap, int used, const char *name, bool *first) {
    if (used < 0 || static_cast<size_t>(used) >= cap) return used;
    const int wrote = snprintf(
        dst + used, cap - static_cast<size_t>(used), "%s\"%s\"", *first ? "" : ",", name);
    if (wrote < 0) return wrote;
    *first = false;
    return used + wrote;
}

void flags_json(char *dst, size_t cap, uint8_t mask) {
    bool first = true;
    int used = 0;
    dst[0] = '\0';
    if (mask & 0x01) used = append_flag(dst, cap, used, "OV", &first);
    if (mask & 0x02) used = append_flag(dst, cap, used, "UV", &first);
    if (mask & 0x04) used = append_flag(dst, cap, used, "OC", &first);
    if (mask & 0x08) used = append_flag(dst, cap, used, "OT", &first);
    if (used < 0) dst[0] = '\0';
}

void warnings_json(char *dst, size_t cap, bool imbalance, bool sensor) {
    bool first = true;
    int used = 0;
    dst[0] = '\0';
    if (imbalance) used = append_flag(dst, cap, used, "IMBALANCE", &first);
    if (sensor) used = append_flag(dst, cap, used, "SENSOR", &first);
    if (BRINGUP_RELAX_SENSORS) used = append_flag(dst, cap, used, "BRINGUP", &first);
    if (used < 0) dst[0] = '\0';
}

void number_or_null(char *dst, size_t cap, bool valid, float value, int decimals) {
    if (!valid) {
        snprintf(dst, cap, "null");
        return;
    }
    snprintf(dst, cap, "%.*f", decimals, value);
}

void try_clear_latch(uint8_t live_faults, bool sensors_valid) {
    if (live_faults == 0 && sensors_valid) {
        latched_faults = 0;
        Serial.println("fault latch cleared");
    } else {
        Serial.println("clear refused: a fault is still present or a sensor is missing");
    }
}

void handle_serial(uint8_t live_faults, bool sensors_valid) {
    while (Serial.available()) {
        const char c = static_cast<char>(Serial.read());
        if (c == '\n' || c == '\r') {
            serial_line[serial_len] = '\0';
            if (strcmp(serial_line, "clear") == 0) {
                try_clear_latch(live_faults, sensors_valid);
            }
            serial_len = 0;
        } else if (serial_len + 1 < sizeof(serial_line)) {
            serial_line[serial_len++] = c;
        }
    }
    // Button is optional. A held button must not clear a live fault.
    static bool button_was_down = false;
    const bool down = digitalRead(PIN_CLEAR) == LOW;
    if (down && !button_was_down) try_clear_latch(live_faults, sensors_valid);
    button_was_down = down;
}

void post_payload(const char *payload) {
    if (!kWifiWanted || WiFi.status() != WL_CONNECTED) return;
    HTTPClient http;
    http.setTimeout(200);
    if (!http.begin(TELEMETRY_URL)) return;
    http.addHeader("Content-Type", "application/json");
    const int code = http.POST(reinterpret_cast<uint8_t *>(const_cast<char *>(payload)), strlen(payload));
    Serial.printf("telemetry http %d\n", code);
    http.end();
}
}  // namespace

void setup() {
    Serial.begin(115200);
    pinMode(RELAY_PIN, OUTPUT);
    pinMode(PIN_LED, OUTPUT);
    pinMode(PIN_CLEAR, INPUT_PULLUP);
    // Coil off before any sensor work. Add a hardware pull-up on an active-low
    // module so the contact stays open while the ESP32 is still booting.
    relay_set(false);

    analogReadResolution(12);
    analogSetPinAttenuation(PIN_CELL1, ADC_11db);
    analogSetPinAttenuation(PIN_PACK, ADC_11db);
    analogSetPinAttenuation(PIN_NTC, ADC_11db);
#if PACK_S == 3
    analogSetPinAttenuation(PIN_CELL12, ADC_11db);
#endif

    soc_init(&soc, PACK_CAPACITY_AH);
    const bool ina_up = ina.begin(0x40, I2C_SDA, I2C_SCL, INA219_SHUNT_OHM);

    Serial.println();
    Serial.println("pack monitor — relay is off until readings are inside the limits");
    Serial.printf("limits OV %.2f V  UV %.2f V  OC +%.1f / -%.1f A  OT %.0f C\n",
                  CELL_OV_V, CELL_UV_V, DISCHARGE_OC_A, CHARGE_OC_A, OT_C);
    Serial.printf("INA219 %s, WiFi %s\n", ina_up ? "answered" : "not found",
                  kWifiWanted ? "enabled" : "skipped (secrets.h not set)");
    if (BRINGUP_RELAX_SENSORS) {
        Serial.println("BRINGUP_RELAX_SENSORS=1: relay stays off");
    }

    if (kWifiWanted) {
        WiFi.mode(WIFI_STA);
        WiFi.begin(WIFI_SSID, WIFI_PASS);
        const uint32_t start = millis();
        while (WiFi.status() != WL_CONNECTED && millis() - start < 8000) {
            delay(200);
            Serial.print(".");
        }
        Serial.println();
        if (WiFi.status() == WL_CONNECTED) {
            Serial.print("IP ");
            Serial.println(WiFi.localIP());
        } else {
            Serial.println("WiFi not connected; serial log only");
        }
    }
}

void loop() {
    const uint32_t now = millis();
    float dt = 0.0f;
    if (last_sample_ms != 0) dt = (now - last_sample_ms) / 1000.0f;
    if (dt > 1.0f) dt = 1.0f;
    last_sample_ms = now;

    const float cell1 = divider_volts(PIN_CELL1, CELL_R_TOP, CELL_R_BOT);
    const float pack_v = divider_volts(PIN_PACK, PACK_R_TOP, PACK_R_BOT);
    float cell2 = 0.0f;
    float cell3 = 0.0f;
#if PACK_S == 3
    const float tap12 = divider_volts(PIN_CELL12, PACK_R_TOP, PACK_R_BOT);
    cell2 = tap12 - cell1;
    cell3 = pack_v - tap12;
#else
    cell2 = pack_v - cell1;
#endif

    float amps = 0.0f;
    float ina_bus = 0.0f;
    const bool ina_ok = ina.read(&amps, &ina_bus);
    const float temp_c = ntc_celsius(PIN_NTC);
    const bool temp_ok = !isnan(temp_c);
    const bool sensors_valid = ina_ok && temp_ok && pack_v > 0.20f;

    float cells[3] = {cell1, cell2, cell3};
    const int n_cells = PACK_S;
    float cell_min = cells[0];
    float cell_max = cells[0];
    float cell_sum = 0.0f;
    for (int i = 0; i < n_cells; ++i) {
        cell_min = min(cell_min, cells[i]);
        cell_max = max(cell_max, cells[i]);
        cell_sum += cells[i];
    }

    uint8_t live = 0;
    bool imbalance = false;
    if (sensors_valid) {
        if (cell_max >= CELL_OV_V) live |= 0x01;
        if (cell_min <= CELL_UV_V) live |= 0x02;
        if (amps >= DISCHARGE_OC_A || amps <= -CHARGE_OC_A) live |= 0x04;
        if (temp_c >= OT_C) live |= 0x08;
        imbalance = (cell_max - cell_min) >= IMBALANCE_WARN_V;
        latched_faults |= live;
        soc_update(&soc, amps, dt, cell_sum / static_cast<float>(n_cells));
    }

    bool enable = sensors_valid && latched_faults == 0;
    if (BRINGUP_RELAX_SENSORS) enable = false;
    relay_set(enable);

    handle_serial(live, sensors_valid);

    if (kWifiWanted && WiFi.status() != WL_CONNECTED && now - last_wifi_ms > 10000) {
        WiFi.reconnect();
        last_wifi_ms = now;
    }

    if (now - last_print_ms >= 500) {
        last_print_ms = now;
        char faults[48];
        char warnings[64];
        char cur[16];
        char temp[16];
        char soc_text[16];
        flags_json(faults, sizeof(faults), latched_faults);
        warnings_json(warnings, sizeof(warnings), imbalance, !sensors_valid);
        number_or_null(cur, sizeof(cur), ina_ok, amps, 3);
        number_or_null(temp, sizeof(temp), temp_ok, temp_c, 1);
        number_or_null(soc_text, sizeof(soc_text), soc.valid, soc.soc, 1);

        char payload[512];
        if (n_cells == 3) {
            snprintf(payload, sizeof(payload),
                     "{\"device_ms\":%lu,\"pack_v\":%.3f,\"cells\":[%.3f,%.3f,%.3f],"
                     "\"current_a\":%s,\"temp_c\":%s,\"soc\":%s,\"faults\":[%s],"
                     "\"warnings\":[%s],\"cutoff\":%s}",
                     static_cast<unsigned long>(now), pack_v, cell1, cell2, cell3, cur, temp,
                     soc_text, faults, warnings, enable ? "false" : "true");
        } else {
            snprintf(payload, sizeof(payload),
                     "{\"device_ms\":%lu,\"pack_v\":%.3f,\"cells\":[%.3f,%.3f],"
                     "\"current_a\":%s,\"temp_c\":%s,\"soc\":%s,\"faults\":[%s],"
                     "\"warnings\":[%s],\"cutoff\":%s}",
                     static_cast<unsigned long>(now), pack_v, cell1, cell2, cur, temp, soc_text,
                     faults, warnings, enable ? "false" : "true");
        }
        Serial.println(payload);
        Serial.printf("adc pack mV %d  ina bus %.3f V\n", analogReadMilliVolts(PIN_PACK),
                      ina_ok ? ina_bus : -1.0f);

        if (now - last_post_ms >= 1000) {
            last_post_ms = now;
            post_payload(payload);
        }
    }
}
