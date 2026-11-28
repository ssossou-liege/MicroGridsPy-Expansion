"""The strategies of session 4 duodecies, the pack replaced at its cycles, the set's upkeep per hour.

What the inverters installed at Samionta do on their own thresholds, and what the controller
under design would do at full power, are two strategies beside the reference rule. These
tests hold what the certificate needs of them: the reference rule unchanged to the cent, every
new trajectory inside the feasible set, the thresholds and the solar lock obeyed, a
persistence forecast that reads only the past, a fraction of an hour burnt at the power the
set delivers, and -- under the new bases -- the relaxation below the cost of every strategy.
"""
from __future__ import annotations

import json

import numpy as np
import pytest

from microgrid_expansion.exact.simulator import (
    BatteryModel, Capacities, Controller, GeneratorModel, forecast_need, simulate)
from microgrid_expansion.paths import RESULTS_DIR
from microgrid_expansion.settings import BatterySpec, crf_years, default_settings
from test_layer2_oracles import _instance_from, synthetic_instance

#: The reference rule every result before session 4 terdecies was computed under; the default
#: strategy is now the inverters' (``Controller()``).
REFERENCE_RULE = Controller(strategy="reserve_load_following")
#: The stored results of the reference rule, archived when the inverters' strategy became the
#: default (session 4 terdecies).
ARCHIVE = RESULTS_DIR / "superseded" / "2026-11-26_before_inverter_strategy"
REFERENCE_CERTIFICATE = ARCHIVE / "summary_certification_samionta_central_mixed_m48_voll1_ccentral.json"

STRATEGIES = {
    "A_operator": Controller(strategy="inverter_thresholds", generator_charge_kw=2.0),
    "A_full_power": Controller(strategy="inverter_thresholds", generator_charge_kw=None),
    "B_late": Controller(strategy="controller_full_power", start_rule="late"),
    "B_early": Controller(strategy="controller_full_power", start_rule="early"),
    "B_persistence": Controller(strategy="controller_full_power", forecast="persistence"),
    "B_persistence_1d": Controller(strategy="controller_full_power", forecast="persistence",
                                   persistence_days=1),
    "A_min_run": Controller(strategy="inverter_thresholds", min_run_hours=1.0),
    "B_min_run": Controller(strategy="controller_full_power", min_run_hours=0.5),
}

#: A plant that needs its set every night of the synthetic month.
PLANT = Capacities(pv_kw=6.0, battery_kwh=15.0, inverter_kw=8.0, generator_kw=6.0)


def _run(controller, days=30, plant=PLANT):
    demand, yield_, temperature = synthetic_instance(days=days, households=250.0)
    # A cloudy week, so that a persistence forecast is wrong somewhere.
    yield_ = yield_.copy()
    yield_[24 * 10:24 * 17] *= 0.35
    return (simulate(demand, yield_, temperature, plant, BatteryModel(), GeneratorModel(),
                     controller), demand, yield_ * plant.pv_total_kw, temperature)


@pytest.mark.parametrize("name", list(STRATEGIES))
def test_every_trajectory_lies_in_the_feasible_set(name):
    """At most one of charge and discharge an hour, the set between its minimum load and
    its rating times its running time, the pack between its trips."""
    dispatch, demand, pv, temperature = _run(STRATEGIES[name])
    checks = dispatch.feasibility(BatteryModel(), GeneratorModel(),
                                  BatteryModel().usable_fraction(temperature))
    assert all(checks.values()), {k: v for k, v in checks.items() if not v}
    assert dispatch.running_hours > 0.0
    assert dispatch.generator_starts.sum() > 0


@pytest.mark.parametrize("name", list(STRATEGIES))
def test_the_energy_balance_closes_at_every_hour(name):
    dispatch, demand, pv, _ = _run(STRATEGIES[name])
    gen_to_load = dispatch.generator_kw - dispatch.generator_charge_kw
    # what reaches the load: the array, the battery, the set's share, or nothing; the load
    # being the customers' and the inverters' own draw, on by default since session 4
    # quattuordecies
    draw = default_settings().coupling.inverter_draw_kw(PLANT.inverter_kw)
    assert draw > 0.0
    served = dispatch.pv_to_load_kw + dispatch.discharge_kw + dispatch.unserved_kw
    spare = gen_to_load - (demand + draw - served)
    assert (spare >= -1e-6).all()          # the set's power beyond the load is curtailed
    assert np.allclose(np.minimum(dispatch.curtailed_kw - np.clip(spare, 0, None), 0), 0,
                       atol=1e-6)


def test_the_inverters_start_at_the_low_threshold_and_stop_at_the_high_one():
    controller = STRATEGIES["A_operator"]
    dispatch, demand, pv, _ = _run(controller)
    soc = dispatch.soc_kwh / PLANT.battery_kwh
    on = dispatch.generator_on_h > 1e-9
    starts = np.flatnonzero(dispatch.generator_starts)
    # The battery would have crossed the start threshold within the starting hour.
    deficit = np.clip(demand - pv, 0.0, None)
    crossing = soc[starts] - deficit[starts] / 0.975 / PLANT.battery_kwh
    assert (crossing < controller.start_soc + 1e-3).all()
    # A run that ends within an hour ends at the stop threshold at most, the battery having
    # served the rest of the hour.
    stops = np.flatnonzero(on & (dispatch.generator_on_h < 0.999))
    assert (soc[stops + 1] <= controller.stop_soc + 1e-6).all()
    # Between a stop and the next start, no hour of running.
    assert dispatch.generator_starts.sum() >= 2


def test_the_controller_never_starts_in_an_hour_the_array_covers_the_load():
    # Without a least run, which would hold a set started just before the surplus.
    dispatch, demand, pv, _ = _run(Controller(strategy="controller_full_power",
                                              start_rule="early", min_run_hours=0.0))
    covered = pv >= demand
    assert not (dispatch.generator_starts & covered).any()
    # A running set stops at the first such hour, unless a least run holds it.
    assert (dispatch.generator_on_h[covered] <= 1e-9).all()


def test_the_late_start_waits_for_the_low_threshold():
    # The peak in the need may start the set above the threshold (session 4 terdecies); here
    # the threshold alone, as in session 4 duodecies.
    early, demand, pv, _ = _run(Controller(strategy="controller_full_power", start_rule="early",
                                           need_counts_peak=False))
    late, _, _, _ = _run(Controller(strategy="controller_full_power", need_counts_peak=False))
    soc = late.soc_kwh / PLANT.battery_kwh
    starts = np.flatnonzero(late.generator_starts)
    deficit = np.clip(demand - pv, 0.0, None)
    assert (soc[starts] - deficit[starts] / 0.975 / PLANT.battery_kwh < 0.10 + 1e-3).all()
    # The early start sends more of the set's energy straight to the load.
    early_direct = early.generator_kw.sum() - early.generator_charge_kw.sum()
    late_direct = late.generator_kw.sum() - late.generator_charge_kw.sum()
    assert early_direct >= late_direct - 1e-6


def test_a_least_run_lasts_at_least_its_hours():
    dispatch, _, _, _ = _run(STRATEGIES["A_min_run"])
    on = dispatch.generator_on_h
    running = on > 1e-9
    runs, current = [], 0.0
    for h in range(on.size):
        if running[h]:
            current += on[h]
        if running[h] and (h + 1 == on.size or not running[h + 1]):
            runs.append(current)
            current = 0.0
    # Net running time can fall short of the real one by the round trip the netting avoids.
    assert min(runs) >= 1.0 * 0.95 - 1e-6


def test_the_persistence_forecast_reads_only_the_past():
    demand, yield_, _ = synthetic_instance(days=20, households=250.0)
    pv = yield_ * 6.0
    controller = Controller(strategy="controller_full_power", forecast="persistence")
    now, _ = forecast_need(demand, pv, controller)
    t = 24 * 12 + 3
    later = demand.copy()
    later[t - 9:] *= 3.0        # the reserve of hour t - 24 reads up to t - 24 + 14
    moved, _ = forecast_need(later, pv, controller)
    assert moved[t] == pytest.approx(now[t])
    perfect, _ = forecast_need(later, pv, Controller(strategy="controller_full_power"))
    assert perfect[t] != pytest.approx(now[t])


def test_the_need_is_never_the_next_nights_reserve():
    """In a surplus hour the need is zero; in the morning it covers the hours to the surplus."""
    demand, yield_, _ = synthetic_instance(days=4, households=250.0)
    pv = yield_ * 6.0
    need, _ = forecast_need(demand, pv, Controller(strategy="controller_full_power"))
    assert (need[pv > demand] == 0.0).all()
    dawn = 24 + 5
    assert need[dawn] <= np.clip(demand - pv, 0, None)[dawn:dawn + 6].sum() + 1e-9


def test_a_fraction_of_an_hour_burns_at_the_power_delivered():
    unit = GeneratorModel()
    whole = unit.fuel_litres(np.array([8.0]), 16.0)
    half = unit.fuel_litres(np.array([4.0]), 16.0, running_hours=np.array([0.5]))
    assert half[0] == pytest.approx(0.5 * whole[0])
    # an hour at half the power is not the same as half an hour at the full power
    assert unit.fuel_litres(np.array([4.0]), 16.0)[0] > half[0] * 0.999


def test_the_reference_rule_reproduces_the_stored_certificate_to_the_cent():
    """The rule every result before this session was computed under, unchanged."""
    from microgrid_expansion.exact.strategy_study import costs_at, reference_case

    record, settings, instance, plant = reference_case(REFERENCE_CERTIFICATE)
    cost, dispatch = costs_at(instance, plant, settings, REFERENCE_RULE)
    assert cost["total_usd_yr"] == pytest.approx(record["z_rule_usd_yr"], abs=0.005)
    assert dispatch.generator_on_h is None


def test_the_reference_rule_can_charge_and_discharge_in_one_hour():
    """Part B4: measured, and left as it is in the rule (the relaxation does not forbid it)."""
    from microgrid_expansion.exact.strategy_study import reference_case

    _, settings, instance, plant = reference_case(REFERENCE_CERTIFICATE)
    unit = min(settings.generators, key=lambda g: abs(g.rating_kw - plant.generator_kw))
    dispatch = simulate(instance.demand_kw, instance.specific_yield, instance.t_amb_c, plant,
                        BatteryModel.from_spec(settings.battery),
                        GeneratorModel.from_spec(unit, 1.29), REFERENCE_RULE,
                        coupling=settings.coupling)
    both = np.minimum(dispatch.charge_kw, dispatch.discharge_kw) > 1e-6
    assert both.sum() == 22
    assert (dispatch.generator_kw[both] > 0).all()


# ------------------------------------------------------------------ the pack's cycles
def test_a_pack_replaced_at_its_cycles_has_no_calendar_ceiling():
    spec = BatterySpec(replacement="cycles")
    usable = 100.0 * (spec.soc_max - spec.soc_min)
    assert spec.effective_lifetime_years(100.0, 200 * usable) == pytest.approx(30.0)
    assert spec.effective_lifetime_years(100.0, 0.0) == float("inf")
    assert spec.annuity_factor(0.08, 100.0, 0.0) == pytest.approx(0.08)
    # The shorter of the two lives, the default since session 4 quattuordecies: 15 years,
    # then 10 since session 4 septendecies.
    old = BatterySpec(replacement="calendar_or_cycles")
    assert old.effective_lifetime_years(100.0, 200 * usable) == 10.0


def test_the_annuity_is_convex_and_every_cut_lies_below_it():
    spec = BatterySpec(replacement="cycles")
    rate = 0.08
    cuts = spec.annuity_cuts(rate)
    k = spec.throughput_per_kwh
    for capacity in (10.0, 125.0, 400.0):
        for life in np.geomspace(0.8, 200.0, 60):
            discharge = k * capacity / life
            exact = spec.cost_usd_kwh * capacity * crf_years(rate, life)
            assert max(a * capacity + b * discharge for a, b in cuts) <= exact * (1 + 1e-12)
    # tight at the lives the cuts are taken at
    life = 20.0
    discharge = k * 125.0 / life
    exact = spec.cost_usd_kwh * 125.0 * crf_years(rate, life)
    assert max(a * 125.0 + b * discharge for a, b in cuts) == pytest.approx(exact, rel=1e-9)
    # convex in the replacements per year
    u = np.linspace(1e-3, 1.0, 400)
    f = np.array([crf_years(rate, 1 / x) for x in u])
    assert (np.diff(f, 2) >= -1e-12).all()


def test_the_linear_wear_price_lies_below_the_annuity_too():
    """Barley and Winn's reading of the wear, 111.7 / (6000 x 0.9) $ per kWh delivered."""
    spec = BatterySpec(replacement="cycles")
    assert spec.degradation_usd_kwh() == pytest.approx(111.7 / 5400.0)
    for life in (5.0, 16.0, 22.0, 40.0):
        u = 1.0 / life
        assert crf_years(0.08, life) >= u


# ------------------------------------------------------------------ the set's upkeep
def test_the_sets_upkeep_is_charged_once():
    settings = default_settings()
    spec = settings.generators[-1]
    spec.maintenance = "capital"
    assert spec.annual_om_rate() == 0.080 and spec.running_hour_cost_usd() == 0.0
    spec.maintenance = "running_hours"
    assert spec.annual_om_rate() == 0.0
    # One service, parts and labour, over its 500 hours (session 4 quattuordecies, part E).
    assert spec.running_hour_cost_usd() == pytest.approx(72995 / 500 / (655.957 / 1.08),
                                                         rel=1e-3)
    from microgrid_expansion.exact.lower_bound import Economics

    for g in settings.generators:
        g.maintenance = "running_hours"
    economics = Economics.from_settings(settings)
    assert economics.om_rates[3] == 0.0
    assert economics.generator_maintenance_usd_h == pytest.approx(0.2404, abs=5e-5)


# ------------------------------------------------------------------ Proposition 1
@pytest.mark.parametrize("plant", [
    Capacities(pv_kw=6.0, battery_kwh=15.0, inverter_kw=8.0, generator_kw=8.0),
    Capacities(pv_kw=10.0, battery_kwh=40.0, inverter_kw=8.0, generator_kw=12.0),
])
def test_the_relaxation_stays_below_every_strategy_on_the_new_bases(plant):
    """On every basis, the pack at its cycles and the set's upkeep per hour among them (the
    cycles alone named): the wear cuts and the upkeep on the commitment keep the relaxation
    below the cost under each strategy."""
    from microgrid_expansion.exact.strategy_study import (
        ALL_BASES, costs_at, on_bases, relaxation_at)

    demand, yield_, temperature = synthetic_instance(days=14, households=250.0)
    instance = _instance_from(demand, yield_, temperature)
    assert ALL_BASES["new"][0] == "cycles"
    for basis, bases in ALL_BASES.items():
        project = on_bases(default_settings(), *bases)
        relaxed = relaxation_at(instance, plant, project)["total_usd_yr"]
        for name, controller in {**STRATEGIES, "reference": REFERENCE_RULE}.items():
            cost = costs_at(instance, plant, project, controller)[0]["total_usd_yr"]
            assert relaxed <= cost + 1e-6, (basis, name, relaxed, cost)


def test_a_certificate_names_its_strategy_and_its_bases(tmp_path):
    from microgrid_expansion.exact.certify import STRATEGY_RECORD_BEFORE, strategy_record

    settings = default_settings()
    assert strategy_record(settings)["strategy"] == "inverter_thresholds_10_20_6.6kW"
    assert strategy_record(settings)["generator_maintenance_floor_hours_per_year"] == 500.0
    settings.controller.strategy = "reserve_load_following"
    settings.battery.replacement = "calendar_or_cycles"
    settings.battery.lifetime_years = 16
    settings.coupling.inverter_self_consumption_kw_per_kw = 0.0
    for spec in settings.generators:
        spec.maintenance = "capital"
    assert {k: strategy_record(settings)[k] for k in STRATEGY_RECORD_BEFORE} \
        == STRATEGY_RECORD_BEFORE


def test_a_strategy_that_makes_no_sense_is_refused():
    with pytest.raises(ValueError):
        Controller(strategy="inverter_thresholds", start_soc=0.3, stop_soc=0.2)
    with pytest.raises(ValueError):
        Controller(strategy="reserve_load_following", min_run_hours=1.0)  # whole hours
    with pytest.raises(ValueError):
        Controller(strategy="nothing")
    with pytest.raises(ValueError):
        BatterySpec(replacement="never")


# ------------------------------------------------------------------ the tree
def test_the_tree_runs_on_the_new_bases():
    """The programme charges the pack's wear and the set's upkeep node by node, and the
    controller's cost of its plan is read under the inverters' thresholds."""
    from microgrid_expansion.exact.tree_oracle import evaluate_plan
    from microgrid_expansion.model import build_model
    from microgrid_expansion.post import extract_solution
    from microgrid_expansion.run import _NodeInstance
    from microgrid_expansion.solve import solve
    from microgrid_expansion.timedomain import reduce_to_rep_days
    from microgrid_expansion.tree import build_tree
    from test_persistent_tree import _ensemble, _persistent

    # The defaults of session 4 terdecies: the inverters' strategy, the pack at its cycles
    # (named, the default being the shorter of the two lives since session 4
    # quattuordecies), the set serviced at the first of 500 hours and a year (part G4).
    settings = default_settings()
    settings.battery.replacement = "cycles"
    cfg = _persistent(stage_years=(0, 5))
    tree = build_tree(_ensemble(n=20, stage_years=(0, 5), connections=("census",),
                                costs=("central",)), cfg)
    rep = {n: reduce_to_rep_days(_NodeInstance(tree.node_data[n], settings), 2)
           for n in tree.nodes}
    programme = build_model(tree, rep, cfg, architecture="mixed", settings=settings)
    assert "battery_wear" in programme.model.variables
    solve(programme, settings, solver=cfg.solver)
    plans = extract_solution(programme, cfg, settings)
    value, traces = evaluate_plan(plans, tree, rep, "mixed", settings)
    assert np.isfinite(value) and value > 0.0
    assert "upkeep_floor_shortfall_" + str(tree.nodes[-1]) in programme.model.variables
    # The same plan on the old bases costs more: a shorter life and the upkeep on capital.
    old = default_settings()
    old.battery.replacement = "calendar_or_cycles"
    old.battery.lifetime_years = 16
    for spec in old.generators:
        spec.maintenance = "capital"
    before, _ = evaluate_plan(plans, tree, rep, "mixed", old)
    assert before > value


def test_the_tree_runs_with_a_pack_standing_under_the_new_defaults():
    """Part G4 with a standing plant: the programme charges the standing pack as a new one
    in its wear cuts, and the oracle charges it on what remains of its throughput, so the
    oracle's cost of a plan is not below what the floor alone would charge."""
    from microgrid_expansion.exact.lower_bound import Economics
    from microgrid_expansion.exact.tree_oracle import evaluate_plan
    from microgrid_expansion.model import build_model
    from microgrid_expansion.post import extract_solution
    from microgrid_expansion.run import _NodeInstance
    from microgrid_expansion.settings import InstalledPlant, Vintage
    from microgrid_expansion.solve import solve
    from microgrid_expansion.timedomain import reduce_to_rep_days
    from microgrid_expansion.tree import build_tree
    from test_persistent_tree import _ensemble, _persistent

    settings = default_settings()
    settings.battery.replacement = "cycles"          # the basis this test is about, named
    settings.installed = InstalledPlant(
        base_year=2026, pv=(Vintage(4.0, 2024),),
        battery=(Vintage(10.0, 2024, logged_discharge_kwh=2000.0, logged_years=0.5),),
        inverter=(Vintage(5.0, 2024),), generator=(Vintage(8.0, 2024),))
    cfg = _persistent(stage_years=(0, 5))
    tree = build_tree(_ensemble(n=20, stage_years=(0, 5), connections=("census",),
                                costs=("central",)), cfg)
    rep = {n: reduce_to_rep_days(_NodeInstance(tree.node_data[n], settings), 2)
           for n in tree.nodes}
    programme = build_model(tree, rep, cfg, architecture="mixed", settings=settings)
    solve(programme, settings, solver=cfg.solver)
    plans = extract_solution(programme, cfg, settings)
    value, _ = evaluate_plan(plans, tree, rep, "mixed", settings)
    assert np.isfinite(value) and value > 0.0
    # The standing plant's constant is its floor on the cycles basis: the pack's upkeep only.
    economics = Economics.from_settings(settings, battery_spec=settings.battery)
    floor = economics.existing_annualised()[1]
    assert floor == pytest.approx(10.0 * settings.battery.cost_usd_kwh
                                  * settings.battery.om_rate)
