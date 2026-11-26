"""Session 4 terdecies: the inverters' strategy as the reference, the controller completed,
a standing pack at its cycles, the set serviced at the first of its hours and a year, and
the inverters' own consumption, built and off.

What these hold: the defaults the author decided on 25 November 2026; the energy the battery
owes beyond the set's rating in the controller's need, and the late start it moves; half an
hour of least run under the controller; the margin its criterion kept; a standing pack charged
on what remains of its throughput, and the relaxation still below every strategy with it,
charging it as a new pack (the exact annuity not being convex); the yearly floor of the set's
service, and the relaxation below it; the inverters' own draw, nil by default and the same
load in the relaxation; and a price decomposition whose steps add up to the price, under any
strategy and on either basis.
"""
from __future__ import annotations

import dataclasses
import json

import numpy as np
import pytest

from microgrid_expansion.exact.simulator import (
    MIN_RUN_DEFAULT_H, BatteryModel, Capacities, Controller, GeneratorModel,
    forecast_need, forecast_peak_need, simulate)
from microgrid_expansion.paths import RESULTS_DIR
from microgrid_expansion.settings import (
    BatterySpec, GeneratorSpec, InstalledPlant, Vintage, crf_years, default_settings)
from test_layer2_oracles import _instance_from, synthetic_instance

REFERENCE_RULE = Controller(strategy="reserve_load_following")
LOGS = RESULTS_DIR / "logs_4terdecies"


# ------------------------------------------------------------------ the defaults (part G1)
def test_the_defaults_are_the_inverters_strategy_and_the_service():
    """The defaults of session 4 terdecies that session 4 quattuordecies kept; the pack's
    basis and the inverters' draw it changed are held in
    ``test_the_pack_ends_at_its_cycles_or_fifteen_years.py``."""
    settings = default_settings()
    controller = Controller.from_settings(settings.controller)
    assert controller.strategy == "inverter_thresholds"
    assert (controller.start_soc, controller.stop_soc) == (0.10, 0.20)
    assert controller.generator_charge_kw == 6.6
    assert controller == Controller()
    assert all(g.maintenance == "running_hours_or_year" for g in settings.generators)
    assert all(g.maintenance_floor_hours_per_year() == 500.0 for g in settings.generators)
    # The reference rule stays an option, and the controller keeps its own defaults.
    assert REFERENCE_RULE.min_run_hours == 0.0
    b = Controller(strategy="controller_full_power")
    assert b.min_run_hours == 0.5 and b.need_counts_peak and b.reserve_multiplier == 1.0
    assert MIN_RUN_DEFAULT_H["inverter_thresholds"] == 0.0


# ------------------------------------------------------------------ part B1: the peak
#: A set too small for the evening peak of the synthetic village (3.5 kW against 2 kW).
SMALL_SET = Capacities(pv_kw=6.0, battery_kwh=15.0, inverter_kw=8.0, generator_kw=2.0)


def _small(controller, days=30):
    demand, yield_, temperature = synthetic_instance(days=days, households=250.0)
    yield_ = yield_.copy()
    yield_[24 * 10:24 * 17] *= 0.35
    return (simulate(demand, yield_, temperature, SMALL_SET, BatteryModel(),
                     GeneratorModel(), controller),
            demand, yield_ * SMALL_SET.pv_total_kw)


def test_the_energy_beyond_the_sets_rating_never_exceeds_the_need():
    demand, yield_, _ = synthetic_instance(days=10, households=250.0)
    pv = yield_ * 6.0
    for forecast in ("perfect", "persistence"):
        c = Controller(strategy="controller_full_power", forecast=forecast)
        need, _ = forecast_need(demand, pv, c)
        peak = forecast_peak_need(demand, pv, c, 2.0)
        assert (peak <= need + 1e-9).all()
        assert peak.max() > 0.0
        assert (forecast_peak_need(demand, pv, c, 100.0) == 0.0).all()


def test_the_peak_need_reads_only_the_past_under_persistence():
    demand, yield_, _ = synthetic_instance(days=20, households=250.0)
    pv = yield_ * 6.0
    c = Controller(strategy="controller_full_power", forecast="persistence")
    now = forecast_peak_need(demand, pv, c, 2.0)
    t = 24 * 12 + 3
    later = demand.copy()
    later[t - 9:] *= 3.0
    assert forecast_peak_need(later, pv, c, 2.0)[t] == pytest.approx(now[t])


def test_the_peak_in_the_need_starts_the_late_set_above_the_low_threshold():
    without, demand, pv = _small(Controller(strategy="controller_full_power",
                                            need_counts_peak=False, min_run_hours=0.0))
    with_peak, _, _ = _small(Controller(strategy="controller_full_power",
                                        min_run_hours=0.0))
    assert with_peak.unserved_kw.sum() <= without.unserved_kw.sum() + 1e-9
    soc = with_peak.soc_kwh / SMALL_SET.battery_kwh
    deficit = np.clip(demand - pv, 0.0, None)
    starts = np.flatnonzero(with_peak.generator_starts)
    above = soc[starts] - deficit[starts] / 0.975 / SMALL_SET.battery_kwh > 0.10 + 1e-3
    assert above.any(), "no start above the low threshold: the peak moved nothing"
    checks = with_peak.feasibility(BatteryModel(), GeneratorModel(),
                                   BatteryModel().usable_fraction(
                                       synthetic_instance(days=30, households=250.0)[2]))
    assert all(checks.values())


def test_the_controller_of_session_4_duodecies_is_rebuilt_without_the_peak():
    c = Controller(strategy="controller_full_power", forecast="persistence",
                   need_counts_peak=False, min_run_hours=0.0)
    assert c.label == "controller_full_power_late_persistence7d_need_without_peak"


# ------------------------------------------------------------------ part B2: the least run
def test_the_controllers_least_run_is_half_an_hour_by_default():
    dispatch, _, _ = _small(Controller(strategy="controller_full_power"))
    on = dispatch.generator_on_h
    running = on > 1e-9
    runs, current = [], 0.0
    for h in range(on.size):
        if running[h]:
            current += on[h]
        if running[h] and (h + 1 == on.size or not running[h + 1]):
            runs.append(current)
            current = 0.0
    assert runs and min(runs) >= 0.5 * 0.95 - 1e-6
    with pytest.raises(ValueError):
        Controller(strategy="reserve_load_following", min_run_hours=0.5)


# ------------------------------------------------------------------ part B3: the margin
def test_the_margin_kept_is_the_one_its_criterion_gives():
    """The criterion of b3_criterion.md, written before the comparison, applied again to its
    stored rows: the cheapest margin, or a smaller one within 5 $/yr of it."""
    stored = json.loads((LOGS / "b3_margin.json").read_text())
    costs = {float(k): v["total_usd_yr"] for k, v in stored["rows"].items()}
    cheapest = min(costs, key=costs.get)
    kept = min(m for m in costs if m <= cheapest and costs[m] - costs[cheapest] < 5.0)
    assert kept == stored["kept_margin"] == Controller(
        strategy="controller_full_power").reserve_multiplier
    assert (LOGS / "b3_criterion.md").exists()


# ------------------------------------------------------------------ part C: a standing pack
def _plant_with_a_pack(spent_kwh: float = 3000.0) -> InstalledPlant:
    return InstalledPlant(base_year=2026, pv=(Vintage(4.0, 2024),),
                          battery=(Vintage(20.0, 2024, logged_discharge_kwh=spent_kwh,
                                           logged_years=0.5),),
                          inverter=(Vintage(7.5, 2024),), generator=(Vintage(8.0, 2024),))


def test_a_standing_pack_is_charged_on_what_remains_of_its_throughput():
    spec, rate = BatterySpec(replacement="cycles"), 0.08
    k = spec.throughput_per_kwh
    bank, discharge, batch = 50.0, 50.0 * 250.0, 20.0
    life = k * bank / discharge
    # Nothing spent: its first replacement falls a whole life away.
    assert spec.standing_annuity_factor(rate, bank, discharge, batch, 0.0) == pytest.approx(
        crf_years(rate, life) / (1 + rate) ** life)
    # All spent: replaced now, the annuity of a new pack.
    assert spec.standing_annuity_factor(rate, bank, discharge, batch, 0.0,
                                        k * batch) == pytest.approx(crf_years(rate, life))
    # Its age at the model's cycles beyond the years its log covers: the calendar's form.
    assert spec.standing_annuity_factor(rate, bank, discharge, batch, 3.0) == pytest.approx(
        crf_years(rate, life) / (1 + rate) ** (life - 3.0))
    # The more it has delivered, the more it costs; a bank that delivers nothing, nothing.
    spent = [spec.standing_annuity_factor(rate, bank, discharge, batch, 0.0, x)
             for x in np.linspace(0.0, k * batch, 12)]
    assert (np.diff(spent) > 0).all()
    assert spec.standing_annuity_factor(rate, bank, 0.0, batch, 2.0) == 0.0


def test_the_exact_standing_annuity_is_not_convex_so_the_bound_charges_it_as_new():
    """Part C3: the bank's annuity with a partly spent batch is not jointly convex in the
    capacity and the discharge (its Hessian has a negative determinant), so the tangent cuts
    do not bound it; charged as a pack that has delivered nothing it is, and that is below."""
    spec, rate = BatterySpec(replacement="cycles"), 0.08
    batch, logged = 20.0, 0.4 * 20.0 * spec.throughput_per_kwh

    def annuity(added, discharge, spent):
        bank = batch + added
        full = crf_years(rate, spec.throughput_per_kwh * bank / discharge)
        return added * full + batch * spec.standing_annuity_factor(
            rate, bank, discharge, batch, 0.0, spent)

    # A midpoint above the chord somewhere: not convex.
    pairs = [((x1, d1), (x2, d2)) for x1 in (0.0, 5.0, 40.0) for x2 in (10.0, 80.0)
             for d1 in (2000.0, 9000.0) for d2 in (6000.0, 40000.0)]
    gaps = [(annuity(*p, logged) + annuity(*q, logged)) / 2
            - annuity((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, logged) for p, q in pairs]
    assert min(gaps) < 0.0
    # As new it lies below, at every point, and the cuts lie below that.
    cuts = spec.annuity_cut_factors(rate)
    for added in (0.0, 10.0, 60.0):
        for discharge in (500.0, 5000.0, 30000.0):
            bank = batch + added
            as_new = annuity(added, discharge, 0.0)
            assert as_new <= annuity(added, discharge, logged) + 1e-12
            # the relaxation's charge: the cuts on the whole bank, less the floor's r B_v
            best = max(x * bank + y * discharge for x, y in cuts) - rate * batch
            assert best <= as_new + 1e-9


@pytest.mark.parametrize("basis", ["new", "old", "service_floor"])
def test_the_relaxation_stays_below_every_strategy_with_a_standing_pack(basis):
    from microgrid_expansion.exact.strategy_study import (
        ALL_BASES, costs_at, on_bases, relaxation_at, strategies)

    demand, yield_, temperature = synthetic_instance(days=14, households=250.0)
    instance = _instance_from(demand, yield_, temperature)
    settings = default_settings()
    settings.installed = _plant_with_a_pack()
    project = on_bases(settings, *ALL_BASES[basis])
    for plant in (Capacities(pv_kw=4.0, battery_kwh=20.0, inverter_kw=7.5, generator_kw=8.0),
                  Capacities(pv_kw=8.0, battery_kwh=35.0, inverter_kw=10.0,
                             generator_kw=8.0)):
        relaxed = relaxation_at(instance, plant, project)["total_usd_yr"]
        for name, controller in {**strategies(), "reference": REFERENCE_RULE}.items():
            cost, _ = costs_at(instance, plant, project, controller)
            assert relaxed <= cost["total_usd_yr"] + 1e-6, (basis, name, plant)
            if basis != "old":
                assert cost["standing_plant_usd_yr"] >= cost[
                    "standing_plant_floor_usd_yr"] - 1e-9


def test_the_two_villages_carry_a_dated_and_logged_pack():
    from microgrid_expansion.settings import reference_plant

    samionta, gbowele = reference_plant("Samionta"), reference_plant("Gbowele")
    first = samionta.vintages("battery")[0]
    # Counted from the trial of June 2023 since session 4 quattuordecies (part D).
    assert (first.capacity, first.commissioned_year) == (55.0, 2023)
    assert first.logged_discharge_kwh == pytest.approx(11466.7)
    assert gbowele.vintages("battery")[0].logged_discharge_kwh == pytest.approx(7713.3)
    stored = json.loads((LOGS / "c1_past_discharge.json").read_text())
    assert stored["Samionta"]["discharge_kwh"] == pytest.approx(first.logged_discharge_kwh,
                                                                abs=0.1)


# ------------------------------------------------------------------ part D: the service
def test_the_set_is_serviced_at_the_first_of_its_hours_and_a_year():
    spec = GeneratorSpec(rating_kw=8.0, fuel_l_per_h={0.5: 1.7, 0.75: 2.3, 1.0: 3.0},
                         maintenance="running_hours_or_year")
    assert spec.maintenance_floor_hours_per_year() == 500.0
    assert spec.annual_om_rate() == 0.0
    unit = GeneratorModel.from_spec(spec, 1.29)
    # A year of 120 h is charged one service; a year of 900 h, 1.8 services.
    assert unit.upkeep_hours(120.0, 8760) == 500.0
    assert unit.upkeep_hours(900.0, 8760) == 900.0
    assert unit.upkeep_hours(10.0, 8760, installed=False) == 0.0
    service = 500.0 * spec.maintenance_usd_per_running_hour
    # Parts and labour since session 4 quattuordecies (part E): 72 995 FCFA.
    assert service == pytest.approx(72995.0 / 607.4, rel=2e-3)
    # Pro rata to a shorter series, so that annualising gives the year's floor.
    assert unit.upkeep_hours(1.0, 24 * 14) == pytest.approx(500.0 * 24 * 14 / 8760)
    assert GeneratorSpec(rating_kw=8.0, fuel_l_per_h=spec.fuel_l_per_h,
                         maintenance="running_hours").maintenance_floor_hours_per_year() == 0


def test_the_relaxation_charges_the_yearly_service_floor_on_its_commitment():
    from microgrid_expansion.exact.strategy_study import (
        ALL_BASES, costs_at, on_bases, relaxation_at, strategies)

    demand, yield_, temperature = synthetic_instance(days=14, households=250.0)
    instance = _instance_from(demand, yield_, temperature)
    plant = Capacities(pv_kw=10.0, battery_kwh=40.0, inverter_kw=8.0, generator_kw=12.0)
    hourly = relaxation_at(instance, plant, on_bases(default_settings(), *ALL_BASES["new"]))
    floor = on_bases(default_settings(), *ALL_BASES["service_floor"])
    yearly = relaxation_at(instance, plant, floor)
    assert yearly["set_upkeep_usd_yr"] >= 500.0 * 0.2132 - 1e-6
    assert yearly["total_usd_yr"] >= hourly["total_usd_yr"] - 1e-6
    for name, controller in strategies().items():
        cost, _ = costs_at(instance, plant, floor, controller)
        assert cost["set_upkeep_per_hour_usd_yr"] >= 500.0 * 0.2132 - 1e-6
        assert yearly["total_usd_yr"] <= cost["total_usd_yr"] + 1e-6, name


# ------------------------------------------------------------------ part F: own consumption
def test_the_inverters_own_consumption_at_zero_moves_nothing():
    """At zero the draw rebuilds every trajectory before session 4 quattuordecies, which
    turned it on: the load is the customers', to the bit."""
    demand, yield_, temperature = synthetic_instance(days=10, households=250.0)
    plant = Capacities(pv_kw=6.0, battery_kwh=15.0, inverter_kw=8.0, generator_kw=6.0)
    zero = dataclasses.replace(default_settings().coupling,
                               inverter_self_consumption_kw_per_kw=0.0)
    for controller in (Controller(), REFERENCE_RULE,
                       Controller(strategy="controller_full_power")):
        a = simulate(demand, yield_, temperature, plant, BatteryModel(), GeneratorModel(),
                     controller, coupling=zero)
        b = simulate(demand - 0.0, yield_, temperature, plant, BatteryModel(),
                     GeneratorModel(), controller, coupling=zero)
        assert np.array_equal(a.generator_kw, b.generator_kw)
        assert np.array_equal(a.soc_kwh, b.soc_kwh) and a.self_consumption_kwh == 0.0
        on = simulate(demand, yield_, temperature, plant, BatteryModel(), GeneratorModel(),
                      controller, coupling=default_settings().coupling)
        assert on.self_consumption_kwh == pytest.approx(0.00656 * 8.0 * demand.size)


def test_the_inverters_own_consumption_is_the_same_load_in_the_relaxation():
    from microgrid_expansion.exact.strategy_study import (
        costs_at, relaxation_at, strategies)

    demand, yield_, temperature = synthetic_instance(days=14, households=250.0)
    instance = _instance_from(demand, yield_, temperature)
    plant = Capacities(pv_kw=8.0, battery_kwh=30.0, inverter_kw=8.0, generator_kw=8.0)
    settings = default_settings()
    without = relaxation_at(instance, plant, settings)["total_usd_yr"]
    settings.coupling = dataclasses.replace(settings.coupling,
                                            inverter_self_consumption_kw_per_kw=0.0066)
    relaxed = relaxation_at(instance, plant, settings)["total_usd_yr"]
    assert relaxed > without
    for name, controller in {**strategies(), "reference": REFERENCE_RULE}.items():
        cost, dispatch = costs_at(instance, plant, settings, controller)
        assert dispatch.self_consumption_kwh == pytest.approx(0.0066 * 8.0 * demand.size)
        assert relaxed <= cost["total_usd_yr"] + 1e-6, name
        # The trajectory covers the customers and the draw, hour by hour: what the set
        # sends beyond them is curtailed, never short of them.
        gen_to_load = dispatch.generator_kw - dispatch.generator_charge_kw
        served = dispatch.pv_to_load_kw + dispatch.discharge_kw + dispatch.unserved_kw
        assert (gen_to_load - (demand + 0.0066 * 8.0 - served) >= -1e-6).all(), name


# ------------------------------------------------------------------ part E: the decomposition
def test_the_decomposition_adds_up_to_the_price_under_the_new_defaults():
    """The steps add up to the price to the cent, and so do the reading's terms, on the
    reference certificate under the inverters' strategy and the new bases."""
    from microgrid_expansion.exact.design_loss import rebuild_certificate
    from microgrid_expansion.exact.price_decomposition import decompose
    from microgrid_expansion.exact.split_rule import certificate_path

    result = decompose(rebuild_certificate(certificate_path("samionta", "central")))
    assert result["strategy"].startswith("inverter_thresholds")
    # The default basis of the certificate's day: the shorter of the cycles and fifteen
    # years since session 4 quattuordecies.
    assert result["battery_replacement"] == default_settings().battery.replacement
    assert sum(result["steps_usd_yr"].values()) == pytest.approx(result["price_usd_yr"],
                                                                 abs=0.005)
    assert sum(result["reading_usd_yr"].values()) == pytest.approx(result["price_usd_yr"],
                                                                   abs=0.005)
    # The stored optimum comes from the lattice's programme, closed to its declared gap; the
    # pilot's plant re-solved alone may differ by as much, which the solver's tolerance
    # carries, so the price decomposed is the price stored (session 4 quattuordecies, F4).
    gap = json.loads(certificate_path("samionta", "central").read_text())[
        "design_opt_solve"]["mip_gap"]
    assert result["price_usd_yr"] == pytest.approx(result["stored_price_abs_usd_yr"],
                                                   abs=0.005)
    assert abs(result["steps_usd_yr"]["solver_tolerance"]) <= (
        gap * result["stored_z_opt_usd_yr"] + 0.005)
    assert result["costs"]["controller_at_certified"]["lines_usd_yr"][
        "generator_upkeep"] > 0.0


def test_the_rewritten_decomposition_remakes_the_stored_one_to_the_cent():
    """Under the reference rule and the old bases, on the certificate it was computed on,
    every line of every cost and every step comes back to the cent; the new line, the set's
    upkeep, is nil on the capital basis."""
    from microgrid_expansion.exact.design_loss import rebuild_certificate
    from microgrid_expansion.exact.price_decomposition import decompose

    archive = RESULTS_DIR / "superseded" / "2026-11-26_before_inverter_strategy"
    stored = json.loads((archive / "summary_price_decomposition_year4.json").read_text())
    before = stored["certificates"]["samionta_central"]
    result = decompose(rebuild_certificate(
        archive / "summary_certification_samionta_central_mixed_m48_voll1_ccentral.json"))
    assert result["strategy"] == "reserve_load_following"
    for name, cost in before["costs"].items():
        for line, value in cost["lines_usd_yr"].items():
            assert result["costs"][name]["lines_usd_yr"][line] == pytest.approx(
                value, abs=0.005), (name, line)
        assert result["costs"][name]["lines_usd_yr"]["generator_upkeep"] == 0.0
    for step, value in before["steps_usd_yr"].items():
        assert result["steps_usd_yr"][step] == pytest.approx(value, abs=0.005)
    # The decomposition stored then read the price off the pilot's plant solved alone; the
    # solver's tolerance, the new step (session 4 quattuordecies, F4), is what separates it
    # from the price the certificate states.
    assert (result["price_usd_yr"] - result["steps_usd_yr"]["solver_tolerance"]
            == pytest.approx(before["price_usd_yr"], abs=0.005))
    assert result["price_usd_yr"] == pytest.approx(before["stored_price_abs_usd_yr"],
                                                   abs=0.005)
