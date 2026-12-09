import pytest
from buck.design import BuckSpec, design_buck, estimate_losses


def _demo() -> BuckSpec:
    return BuckSpec(
        vin=12.0,
        vout=5.0,
        iout=2.0,
        fsw=100e3,
        il_ripple_frac=0.30,
        v_ripple=0.050,
        esr=0.010,
        vf=0.40,
        topology="async",
    )


def test_async_duty_and_passives_match_hand_calc():
    design = design_buck(_demo())
    # D = (5 + 0.4) / (12 + 0.4) = 5.4/12.4
    assert design.duty == pytest.approx(5.4 / 12.4)
    # L = (Vin - Vout) * D / (f * ΔIL), ΔIL = 0.6 A
    assert design.inductance_h == pytest.approx(5.080645161e-5, rel=1e-9)
    assert design.capacitance_f == pytest.approx(1.70454545e-5, rel=1e-6)
    assert design.il_ripple_a == pytest.approx(0.6)
    assert design.i_peak_a == pytest.approx(2.3)
    assert design.ccm is True
    assert design.v_ripple_esr == pytest.approx(0.006)


def test_sync_duty_is_vout_over_vin():
    spec = BuckSpec(vin=12, vout=5, iout=2, fsw=100e3, topology="sync", vf=0.4)
    assert design_buck(spec).duty == pytest.approx(5 / 12)


def test_rejects_boost_attempt_and_esr_budget():
    with pytest.raises(ValueError):
        design_buck(BuckSpec(vin=5, vout=12, iout=1, fsw=100e3))
    with pytest.raises(ValueError):
        design_buck(BuckSpec(vin=12, vout=5, iout=2, fsw=100e3, esr=1.0, v_ripple=0.05))


def test_loss_estimate_is_labeled_and_bounded():
    spec = _demo()
    losses = estimate_losses(spec, design_buck(spec))
    assert losses["note"] == "Analytical estimate, not a measurement."
    efficiency = float(losses["efficiency"])
    assert 0.5 < efficiency < 1.0
    assert float(losses["p_out_w"]) == pytest.approx(10.0)
