#include "soc.h"

#include <math.h>

namespace {
constexpr float kRestCurrentA = 0.05f;
constexpr float kBlendTauS = 30.0f;

float clampf(float value, float low, float high) {
    if (value < low) return low;
    if (value > high) return high;
    return value;
}
}  // namespace

// Representative NMC/NCA curve, volts then percent. Not a measurement of a
// particular cell — swap in the datasheet table when you have one.
float soc_from_ocv(float cell_v) {
    static const float table[][2] = {
        {3.00f, 0.0f},
        {3.40f, 5.0f},
        {3.50f, 10.0f},
        {3.60f, 20.0f},
        {3.70f, 35.0f},
        {3.75f, 50.0f},
        {3.80f, 60.0f},
        {3.90f, 75.0f},
        {4.00f, 85.0f},
        {4.10f, 95.0f},
        {4.20f, 100.0f},
    };
    constexpr int n = sizeof(table) / sizeof(table[0]);
    if (cell_v <= table[0][0]) return table[0][1];
    if (cell_v >= table[n - 1][0]) return table[n - 1][1];
    for (int i = 0; i < n - 1; ++i) {
        const float v0 = table[i][0];
        const float s0 = table[i][1];
        const float v1 = table[i + 1][0];
        const float s1 = table[i + 1][1];
        if (cell_v <= v1) {
            const float frac = (cell_v - v0) / (v1 - v0);
            return s0 + frac * (s1 - s0);
        }
    }
    return table[n - 1][1];
}

void soc_init(SocState *state, float capacity_ah) {
    state->capacity_ah = capacity_ah;
    state->soc = 0.0f;
    state->valid = false;
}

bool soc_update(SocState *state, float current_a, float dt_s, float cell_v) {
    const bool at_rest = fabsf(current_a) <= kRestCurrentA;
    const float ocv_soc = soc_from_ocv(cell_v);
    if (!state->valid) {
        if (at_rest) {
            state->soc = ocv_soc;
            state->valid = true;
        }
        return state->valid;
    }
    if (dt_s > 0.0f && state->capacity_ah > 0.0f) {
        const float delta = -current_a * dt_s / (state->capacity_ah * 3600.0f) * 100.0f;
        state->soc = clampf(state->soc + delta, 0.0f, 100.0f);
        if (at_rest) {
            float alpha = dt_s / kBlendTauS;
            if (alpha > 1.0f) alpha = 1.0f;
            state->soc = (1.0f - alpha) * state->soc + alpha * ocv_soc;
        }
    }
    return true;
}
