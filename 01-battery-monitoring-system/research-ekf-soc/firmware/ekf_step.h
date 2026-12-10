#pragma once

// One EKF step for the 1-RC SoC model. Same update as ekfsoc/ekf.py.
// Not wired into the pack-monitor sketch. Replay against Python and the
// ESP32 timing measurement are still open; see the research README.

#ifdef __cplusplus
extern "C" {
#endif

typedef struct EkfSoc {
    double z;
    double i_r1;
    double p00, p01, p10, p11;
    double prev_i;
    int started;
    double r0, r1, c1, q_as, eta;
    double var_w_z, var_w_ir, var_v;
    const double *ocv_z;
    const double *ocv_v;
    int n_ocv;
} EkfSoc;

void ekf_soc_init(EkfSoc *state, double z0, double i_r1_0, double r0, double r1, double c1,
                  double q_as, double eta, double sigma_z0, double sigma_ir0, double sigma_w_z,
                  double sigma_w_ir, double sigma_v, const double *ocv_z, const double *ocv_v,
                  int n_ocv);

// Writes SoC, its standard deviation, and the predicted terminal voltage.
void ekf_soc_step(EkfSoc *state, double current_a, double voltage_v, double dt_s, double *soc,
                  double *sigma_z, double *v_hat);

#ifdef __cplusplus
}
#endif
