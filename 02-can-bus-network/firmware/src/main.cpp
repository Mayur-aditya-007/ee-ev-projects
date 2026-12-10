#include <Arduino.h>
#include <driver/twai.h>
#include <math.h>

#include "can_signals.h"

// CTX/TXD of the SN65HVD230 -> GPIO21, CRX/RXD -> GPIO22.
#ifndef CAN_TX_PIN
#define CAN_TX_PIN GPIO_NUM_21
#endif
#ifndef CAN_RX_PIN
#define CAN_RX_PIN GPIO_NUM_22
#endif

// A single node with no second ACK will go bus-off in NORMAL mode.
// Define CAN_NO_ACK=1 only while scoping one board on its own.
#ifndef CAN_NO_ACK
#define CAN_NO_ACK 0
#endif

namespace {
// Reference payloads. Tests in tests/test_decode.py lock these bytes to the DBC.
constexpr uint8_t kExpectVcu[8] = {0xA9, 0x01, 0x08, 0x07, 0x32, 0x00, 0x00, 0x00};
constexpr uint8_t kExpectBms[8] = {0x16, 0x03, 0x7D, 0x00, 0x1D, 0x01, 0x78, 0x04};

bool self_check() {
    uint8_t vcu[8];
    uint8_t bms[8];
    pack_vcu(vcu, 42.5f, 1800, 25.0f);
    pack_bms(bms, 7.90f, 1.25f, 28.5f, 60.0f, 0x04);
    return memcmp(vcu, kExpectVcu, 8) == 0 && memcmp(bms, kExpectBms, 8) == 0;
}

bool install_twai() {
    const twai_mode_t mode = CAN_NO_ACK ? TWAI_MODE_NO_ACK : TWAI_MODE_NORMAL;
    twai_general_config_t general = TWAI_GENERAL_CONFIG_DEFAULT(CAN_TX_PIN, CAN_RX_PIN, mode);
    twai_timing_config_t timing = TWAI_TIMING_CONFIG_500KBITS();
    twai_filter_config_t filter = TWAI_FILTER_CONFIG_ACCEPT_ALL();
    if (twai_driver_install(&general, &timing, &filter) != ESP_OK) return false;
    return twai_start() == ESP_OK;
}

bool transmit(uint32_t id, const uint8_t *data) {
    twai_message_t message = {};
    message.identifier = id;
    message.data_length_code = 8;
    message.flags = TWAI_MSG_FLAG_NONE;
    memcpy(message.data, data, 8);
    return twai_transmit(&message, pdMS_TO_TICKS(10)) == ESP_OK;
}

void print_frame(const twai_message_t &message) {
    Serial.printf("CAN,0x%03X", message.identifier);
    for (int i = 0; i < message.data_length_code; ++i) {
        Serial.printf(",%02X", message.data[i]);
    }
    Serial.println();
}

void drain_rx() {
    twai_message_t message;
    while (twai_receive(&message, 0) == ESP_OK) {
        print_frame(message);
    }
}

void recover_if_needed() {
    twai_status_info_t status;
    if (twai_get_status_info(&status) != ESP_OK) return;
    if (status.state == TWAI_STATE_BUS_OFF) {
        twai_initiate_recovery();
        Serial.println("CAN bus-off, recovery started");
    }
}

#if NODE_ROLE_VCU
void send_vcu(uint32_t now_ms) {
    // Synthetic ramp so the second node has a frame to receive before a real
    // speed sensor exists. Replace this block with sensor reads later.
    const float t = now_ms / 1000.0f;
    const float speed = fmodf(t * 4.0f, 80.0f);
    const float throttle = 15.0f + 10.0f * sinf(t);
    uint8_t data[8];
    pack_vcu(data, speed, static_cast<int>(speed * 50.0f), throttle);
    if (!transmit(CAN_ID_VCU, data)) Serial.println("VCU transmit failed");
}
#endif

#if NODE_ROLE_BMS
void send_bms(uint32_t now_ms) {
    // Synthetic pack numbers, same disclaimer as the VCU ramp.
    const float t = now_ms / 1000.0f;
    const float pack_v = 52.0f + 0.4f * sinf(t * 0.3f);
    const float current = 8.0f * sinf(t * 0.5f);
    const float temp = 32.0f + sinf(t * 0.1f);
    uint8_t data[8];
    pack_bms(data, pack_v, current, temp, 70.0f, 0x00);
    if (!transmit(CAN_ID_BMS, data)) Serial.println("BMS transmit failed");
}
#endif
}  // namespace

void setup() {
    Serial.begin(115200);
    delay(200);
    Serial.println();
#if NODE_ROLE_VCU
    Serial.println("CAN node VCU — sends 0x200, receives 0x100");
#elif NODE_ROLE_BMS
    Serial.println("CAN node BMS — sends 0x100, receives 0x200");
#else
#error "Build with -D NODE_ROLE_VCU=1 or -D NODE_ROLE_BMS=1"
#endif
    Serial.printf("bitrate %d kbit/s, TX GPIO %d, RX GPIO %d\n", CAN_BITRATE_KBIT, CAN_TX_PIN,
                  CAN_RX_PIN);
    Serial.println(self_check() ? "pack self-check ok" : "pack self-check FAILED");
    Serial.println(install_twai() ? "TWAI started" : "TWAI failed to start");
    Serial.println("frames below use CAN,0xID,BYTE,... for the Python logger");
}

void loop() {
    const uint32_t now = millis();
    recover_if_needed();
    drain_rx();

#if NODE_ROLE_VCU
    static uint32_t last_tx = 0;
    if (now - last_tx >= 100) {
        last_tx = now;
        send_vcu(now);
    }
#endif
#if NODE_ROLE_BMS
    static uint32_t last_tx = 0;
    if (now - last_tx >= 200) {
        last_tx = now;
        send_bms(now);
    }
#endif
}
