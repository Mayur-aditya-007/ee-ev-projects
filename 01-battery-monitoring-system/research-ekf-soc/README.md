# EKF state-of-charge — implementing Plett (2004)

This folder is an **implementation** of the extended Kalman filter from Gregory L. Plett's BMS papers, on a reduced cell model, tied to the ESP32 pack monitor next door. It is not a reproduction of the paper's results. Plett identified a LiPB cell in an HEV pack. The public data this study is aimed at is an A123 LiFePO4 cell, and those files are not in the repo. Every number that would come from that data, or from the ESP32, is `TBD`.

## Papers

- G. L. Plett, "Extended Kalman filtering for battery management systems of LiPB-based HEV battery packs: Part 3. State and parameter estimation," *Journal of Power Sources*, vol. 134, no. 2, pp. 277–292, 2004. DOI: [10.1016/j.jpowsour.2004.02.033](https://doi.org/10.1016/j.jpowsour.2004.02.033). Archived author copy: [2004jps3](https://web.archive.org/web/20221208184018/http://mocha-java.uccs.edu/dossier/RESEARCH/2004jps3-.pdf).
- Part 2, the cell models: DOI [10.1016/j.jpowsour.2004.02.032](https://doi.org/10.1016/j.jpowsour.2004.02.032). Archived author copy: [2004jps2](https://web.archive.org/web/20261124132127/http://mocha-java.uccs.edu/dossier/RESEARCH/2004jps2-.pdf).
- Part 1 is background, DOI [10.1016/j.jpowsour.2004.02.031](https://doi.org/10.1016/j.jpowsour.2004.02.031).

Table 1 of Part 3 is the filter. Table 2 of Part 3 points at the Part 2 models. The code follows that layout for a smaller state.

## Model

A **1-RC Thevenin circuit**. That is a simplified form of Plett's enhanced self-correcting model: one filter pole, no hysteresis state. State `x = [z, i_R1]` (SoC and the current in the RC branch). Discharge current is positive. `Q` is capacity in ampere-seconds, `η` is coulombic efficiency.

```
z[k]    = z[k-1] − η Δt i[k-1] / Q
i_R1[k] = a i_R1[k-1] + (1 − a) i[k-1]
a       = exp(−Δt / (R1 C1))
v[k]    = OCV(z[k]) − R1 i_R1[k] − R0 i[k]
```

`OCV(z)` is a piecewise-linear table, with `dOCV/dz` the slope of the segment the filter is in. `teaching_ocv()` is a made-up curve with a real slope, so the unit tests have a voltage signal. `lfp_like_ocv()` is a sketch of an LFP plateau. Neither is a fit. A123 LiFePO4 is flat through the middle of SoC, so a voltage residual there is small next to sensor noise. That is a property of the chemistry, and it will show up once the CALCE OCV test is averaged. It is not something to hide by picking a steeper curve and calling it the cell.

On a downloaded low-current OCV test, `average_ocv_curves` averages charge and discharge onto one grid (hysteresis is left out, on purpose). `capacity_as_from_discharge` integrates a full low-current discharge. `fit_rc` runs `scipy.optimize.least_squares` on `R0`, `R1`, `C1`.

## Filter

`SocEKF.predict` / `update` / `step` in `ekfsoc/ekf.py`:

```
A = [[1, 0], [0, a]]
C = [dOCV/dz, −R1]
x̂⁻ = f(x̂⁺, i_prev)
Σ⁻ = A Σ⁺ Aᵀ + Σ_w
L  = Σ⁻ Cᵀ (C Σ⁻ Cᵀ + Σ_v)⁻¹
x̂⁺ = x̂⁻ + L (v − g(x̂⁻, i))
Σ⁺ = (I − L C) Σ⁻
```

`z` is clamped to `[0, 1]`. The logged band is `3 √Σ_zz`.

Default tuning (`Tuning`) is for the synthetic self-check, not a value copied from the paper:

| Symbol | Standard deviation | Role |
| --- | --- | --- |
| `sigma_z0` | 0.25 | Prior SoC, wide because the start is deliberately wrong |
| `sigma_ir0` | 0.1 A | Prior RC current |
| `sigma_w_z` | 1e-4 per step | Process noise on SoC |
| `sigma_w_ir` | 1e-2 A per step | Process noise on `i_R1` |
| `sigma_v` | 5 mV | Voltage measurement |

The coulomb counter in `ekfsoc/coulomb.py` is the same SoC update with no voltage correction.

## Data

Main set, when you download it: CALCE A123 LiFePO4, University of Maryland, [calce.umd.edu/battery-data](https://calce.umd.edu/battery-data) (section "A123 Battery"). Plan: fit on DST at 25 °C, test on US06 and FUDS at 25 °C, and later 0 °C and 40 °C. A second chemistry, if this one is finished, is the NASA PCoE Li-ion set: [data.nasa.gov](https://data.nasa.gov/dataset/li-ion-battery-aging-datasets) and the [PCoE index](https://www.nasa.gov/intelligent-systems-division/discovery-and-systems-health/pcoe/pcoe-data-set-repository/).

Put the files in a local directory and keep them out of git. The loader reads csv and xlsx (openpyxl). It looks for `Test_Time(s)`, `Current(A)`, and `Voltage(V)`, and it flips the sign because those exports treat charge as positive.

```bash
cd 01-battery-monitoring-system/research-ekf-soc
pip install -r requirements.txt
python -m ekfsoc.compare --source synthetic --plot results
python -m ekfsoc.compare --source calce --data-dir /path/to/a123 --plot results
```

`--source synthetic` does not download anything. The current shapes are only named dst / us06 / fuds so the call site matches the real tests. The figures under `results/` are gitignored. The lines the script prints are a self-check. Do not paste them into a CV.

Sensor degradation on the way into both estimators, until a measured INA219 figure replaces it: **+20 mA** current bias, **10 mA** current noise, **5 mV** voltage noise. The reference SoC is coulomb counting on the clean current from a known start (1.0 on the synthetic cell; a full charge on a CALCE dynamic test).

## Results

Fill this from CALCE, not from `--source synthetic`.

| Case | Model voltage RMSE | SoC RMSE, EKF | SoC RMSE, CC | max \|error\|, EKF | max \|error\|, CC | EKF time to stay within 2% for 20 s | CC end error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DST, 25 °C | TBD | TBD | TBD | TBD | TBD | TBD | TBD |
| US06, 25 °C | TBD | TBD | TBD | TBD | TBD | TBD | TBD |
| FUDS, 25 °C | TBD | TBD | TBD | TBD | TBD | TBD | TBD |
| 0 °C / 40 °C | TBD | TBD | TBD | TBD | TBD | TBD | TBD |

Plots to add once those runs exist, in `results/`: reference vs EKF SoC with the 3σ band, error of both methods, measured vs predicted voltage, RMSE bars by cycle.

ESP32, after the C++ step is replayed from a host log:

- max \|Python − ESP32\| SoC: TBD
- execution time per step (`esp_timer_get_time`): TBD

`firmware/ekf_step.cpp` is the 2×2 step (scalar innovation, no matrix library). pytest compiles it and checks it against `SocEKF` on a synthetic trace. It is not linked into `../firmware` yet. Hardware-in-the-loop replay and a live cell are later. A live-cell RMSE needs its own reference (a full charge, then a discharge of known capacity). Without that, the dashboard trace is qualitative and does not get a number.

CV line, only after the table is filled:

> Implemented Plett's (2004) EKF SoC estimator on CALCE A123 drive-cycle data; SoC RMSE [x] vs [y] for coulomb counting; ported to ESP32 at [z] µs/step.

## Run the tests

From the repo root, after `pip install -r requirements-dev.txt`:

```bash
pytest 01-battery-monitoring-system/research-ekf-soc/tests
```

That covers the difference equation, the OCV slope, an RC fit on a noiseless synthetic trace, the CALCE csv/xlsx reader (including the charge-positive sign flip), a missing-folder error that points at the CALCE page, the EKF against a biased coulomb counter, the plots, and the C++ step.

## Checklist

- [x] 1-RC model, EKF, coulomb counter, comparison script, synthetic mode
- [x] CALCE file loader (csv and xlsx), no dataset committed
- [x] C++ step checked against Python on a synthetic trace
- [ ] Download CALCE A123 OCV and DST/US06/FUDS at 25 °C
- [ ] OCV(z) and Q from that low-current test
- [ ] R0, R1, C1 fit, model voltage RMSE written in the table
- [ ] Noise study metrics filled from those files
- [ ] ESP32 replay, timing, and only then a live cell
