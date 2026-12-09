#include "ekf_step.h"

#include <math.h>

namespace {

double clamp01(double value) {
    if (value < 0.0) return 0.0;
    if (value > 1.0) return 1.0;
    return value;
}

double ocv_of(const EkfSoc *state, double z) {
    const double *soc = state->ocv_z;
    const double *voltage = state->ocv_v;
    const int n = state->n_ocv;
    if (z <= soc[0]) return voltage[0];
    if (z >= soc[n - 1]) return voltage[n - 1];
    int index = 0;
    while (index < n - 2 && soc[index + 1] < z) ++index;
    const double dz = soc[index + 1] - soc[index];
    const double frac = (z - soc[index]) / dz;
    return voltage[index] + frac * (voltage[index + 1] - voltage[index]);
}

double docv_dz(const EkfSoc *state, double z) {
    // Same segment as numpy searchsorted(..., side="right") - 1.
    const double *soc = state->ocv_z;
    const double *voltage = state->ocv_v;
    const int n = state->n_ocv;
    if (z < soc[0]) z = soc[0];
    if (z > soc[n - 1]) z = soc[n - 1];
    int index = 0;
    while (index < n - 1 && soc[index] <= z) ++index;
    index -= 1;
    if (index < 0) index = 0;
    if (index > n - 2) index = n - 2;
    return (voltage[index + 1] - voltage[index]) / (soc[index + 1] - soc[index]);
}

}  // namespace

void ekf_soc_init(EkfSoc *state, double z0, double i_r1_0, double r0, double r1, double c1,
                  double q_as, double eta, double sigma_z0, double sigma_ir0, double sigma_w_z,
                  double sigma_w_ir, double sigma_v, const double *ocv_z, const double *ocv_v,
                  int n_ocv) {
    state->z = z0;
    state->i_r1 = i_r1_0;
    state->p00 = sigma_z0 * sigma_z0;
    state->p01 = 0.0;
    state->p10 = 0.0;
    state->p11 = sigma_ir0 * sigma_ir0;
    state->prev_i = 0.0;
    state->started = 0;
    state->r0 = r0;
    state->r1 = r1;
    state->c1 = c1;
    state->q_as = q_as;
    state->eta = eta;
    state->var_w_z = sigma_w_z * sigma_w_z;
    state->var_w_ir = sigma_w_ir * sigma_w_ir;
    state->var_v = sigma_v * sigma_v;
    state->ocv_z = ocv_z;
    state->ocv_v = ocv_v;
    state->n_ocv = n_ocv;
}

void ekf_soc_step(EkfSoc *state, double current_a, double voltage_v, double dt_s, double *soc,
                  double *sigma_z, double *v_hat) {
    if (state->started && dt_s > 0.0) {
        const double a = exp(-dt_s / (state->r1 * state->c1));
        state->z = clamp01(state->z - state->eta * dt_s * state->prev_i / state->q_as);
        state->i_r1 = a * state->i_r1 + (1.0 - a) * state->prev_i;
        // A = [[1, 0], [0, a]], so only the i_R1 row of P scales.
        state->p01 *= a;
        state->p10 *= a;
        state->p11 = a * a * state->p11 + state->var_w_ir;
        state->p00 += state->var_w_z;
    }

    const double slope = docv_dz(state, state->z);
    const double predicted =
        ocv_of(state, state->z) - state->r1 * state->i_r1 - state->r0 * current_a;
    const double c0 = slope;
    const double c1 = -state->r1;
    const double innov_var =
        c0 * (state->p00 * c0 + state->p01 * c1) + c1 * (state->p10 * c0 + state->p11 * c1) +
        state->var_v;
    const double g0 = (state->p00 * c0 + state->p01 * c1) / innov_var;
    const double g1 = (state->p10 * c0 + state->p11 * c1) / innov_var;
    const double innovation = voltage_v - predicted;
    state->z = clamp01(state->z + g0 * innovation);
    state->i_r1 += g1 * innovation;

    // (I - L C) P, then symmetrize. L is [g0, g1].
    const double m00 = 1.0 - g0 * c0;
    const double m01 = -g0 * c1;
    const double m10 = -g1 * c0;
    const double m11 = 1.0 - g1 * c1;
    const double n00 = m00 * state->p00 + m01 * state->p10;
    const double n01 = m00 * state->p01 + m01 * state->p11;
    const double n10 = m10 * state->p00 + m11 * state->p10;
    const double n11 = m10 * state->p01 + m11 * state->p11;
    state->p00 = n00;
    state->p11 = n11;
    state->p01 = 0.5 * (n01 + n10);
    state->p10 = state->p01;

    state->prev_i = current_a;
    state->started = 1;
    *soc = state->z;
    *sigma_z = sqrt(state->p00 > 0.0 ? state->p00 : 0.0);
    *v_hat = predicted;
}
