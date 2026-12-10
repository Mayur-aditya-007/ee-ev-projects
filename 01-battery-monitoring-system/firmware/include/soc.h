#pragma once

// Coulomb count + rest OCV blend. Same table and time constant as bms/soc.py.

struct SocState {
    float capacity_ah;
    float soc;
    bool valid;
};

void soc_init(SocState *state, float capacity_ah);
float soc_from_ocv(float cell_v);
// Returns false while SoC is still unknown (loaded at boot, no rest sample yet).
bool soc_update(SocState *state, float current_a, float dt_s, float cell_v);
