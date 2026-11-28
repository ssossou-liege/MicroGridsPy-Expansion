"""Session 4 quattuordecies: the pack at the first of its cycles and its calendar life, the
inverters' own consumption on, the ages of the standing plants from their trials, the cost of
a service, the price against the dual bound, and the controller's need to the full battery.

What these hold: the defaults the author decided on 26 November 2026, the calendar life
brought from fifteen years to ten on 27 November 2026 (session 4 septendecies), every
property below read at the default's life ``L``; the annuity at the
shorter of the two lives, convex, with the calendar's floor and the tangents below it; a
standing pack first replaced at the first of its remaining calendar years and its remaining
throughput, and the two minorants of part B3 below it, the relaxation below every strategy
with it; the inverters' draw by make, the same load in the relaxation; the ages counted from
the trials and the past at the log's rate; a service at 120.18 $; the price measured against
the dual bound wherever an integer programme gives one, the decomposition carrying the
solver's tolerance; and the need to the full battery, which is ``R(t)`` where the first
surplus fills the battery and sees past a surplus hour that does not.
"""
from __future__ import annotations

import dataclasses
import json
import shutil

import numpy as np
import pytest

from microgrid_expansion.exact.simulator import (
    NEED_UNTIL, BatteryModel, Capacities, Controller, GeneratorModel, simulate)
from microgrid_expansion.paths import RESULTS_DIR
from microgrid_expansion.settings import (
    BatterySpec, InstalledPlant, Vintage, crf_years, default_settings, reference_plant)
from test_layer2_oracles import _instance_from, synthetic_instance

RATE = 0.08
#: The pack's calendar life, the default's: 10 years since session 4 septendecies.
L = float(BatterySpec().lifetime_years)
REFERENCE_RULE = Controller(strategy="reserve_load_following")
LOGS = RESULTS_DIR / "logs_4quattuordecies"


# ------------------------------------------------------------------ the defaults
def test_the_defaults_the_author_decided_on_26_november():
    settings = default_settings()
    assert settings.battery.replacement == "calendar_or_cycles"
    assert settings.battery.lifetime_years == 10
    assert settings.battery.throughput_per_kwh == pytest.approx(5400.0)
    assert settings.coupling.inverter_self_consumption_kw_per_kw == pytest.approx(0.00656)
    assert settings.coupling.standing_inverter_draw == (0.0, 0.0)
    for spec in settings.generators:
        assert 500.0 * spec.maintenance_usd_per_running_hour == pytest.approx(120.18, abs=0.005)
    # The criterion of part G2 kept the need to the first surplus.
    assert Controller(strategy="controller_full_power").need_until == "first_surplus"
    assert settings.controller.need_until == "first_surplus"
    assert set(NEED_UNTIL) == {"first_surplus", "battery_full"}


def test_the_criterion_of_part_g2_kept_the_need_to_the_first_surplus():
    """Applied again to its stored rows: the new definition would have had to lower B late's
    cost by persistence by more than 5 $/yr."""
    stored = json.loads((LOGS / "g3_need_to_full.json").read_text())
    rows = stored["rows"]
    change = (rows["persistence_battery_full"]["total_usd_yr"]
              - rows["persistence_first_surplus"]["total_usd_yr"])
    assert (change < -5.0) is stored["criterion"]["new_definition_becomes_default"] is False
    assert (LOGS / "g2_criterion.md").exists()


# ------------------------------------------------------------------ part B1: the annuity
def test_the_annuity_is_at_the_shorter_of_the_two_lives_and_convex():
    spec = BatterySpec()
    k = spec.throughput_per_kwh
    for capacity in (20.0, 125.0):
        for life in (40.0, 22.0, 15.0, 12.0, L, 8.0, 6.0):
            discharge = k * capacity / life
            assert spec.annuity_factor(RATE, capacity, discharge) == pytest.approx(
                crf_years(RATE, min(L, life)))
            assert spec.annuity_factor(RATE, capacity, discharge) == pytest.approx(
                max(crf_years(RATE, L), crf_years(RATE, life)))
    # Convex in the replacements a year: the greater of a constant and a convex function.
    u = np.linspace(1e-3, 1.0, 400)
    f = np.array([max(crf_years(RATE, L), crf_years(RATE, 1.0 / x)) for x in u])
    assert (np.diff(f, 2) >= -1e-12).all()
    assert spec.minimum_annuity_factor(RATE) == pytest.approx(crf_years(RATE, L))


def test_the_cuts_are_the_calendar_floor_and_tangents_below_the_annuity():
    spec = BatterySpec()
    cuts = spec.annuity_cut_factors(RATE)
    assert cuts[0] == (pytest.approx(crf_years(RATE, L)), 0.0)
    k = spec.throughput_per_kwh
    for capacity in (10.0, 95.0, 400.0):
        for life in np.geomspace(0.8, 200.0, 80):
            discharge = k * capacity / life
            exact = capacity * spec.annuity_factor(RATE, capacity, discharge)
            assert max(a * capacity + b * discharge for a, b in cuts) <= exact * (1 + 1e-12)
    # Tight above the calendar life, on its floor, at it and below it, where the cycles
    # end the pack.
    for life in (L + 2.0, L, 8.0, 6.0):
        discharge = k * 100.0 / life
        exact = 100.0 * crf_years(RATE, min(L, life))
        assert max(a * 100.0 + b * discharge for a, b in cuts) == pytest.approx(exact,
                                                                              rel=1e-9)


# ------------------------------------------------------------------ part B2: a standing pack
def test_a_standing_pack_is_first_replaced_at_the_first_of_its_two_terms():
    spec = BatterySpec()
    k, bank, batch = spec.throughput_per_kwh, 95.0, 55.0
    # Light use: the calendar binds, and its factor is the calendar's deferral.
    light = 95.0 * 200.0
    assert spec.standing_annuity_factor(RATE, bank, light, batch, 3.0) == pytest.approx(
        crf_years(RATE, L) / (1 + RATE) ** (L - 3.0))
    first = spec.standing_first_replacement(bank, light, batch, 3.0)
    assert first["set_by"] == "calendar" and first["first_replacement_years"] == L - 3.0
    # Heavy use: the throughput binds, and later replacements fall at the cycles' life.
    heavy = 95.0 * 700.0
    life = k * bank / heavy
    share = heavy * batch / bank
    remaining = (k * batch - 3.0 * share) / share
    assert remaining < L - 3.0 and life < L
    assert spec.standing_annuity_factor(RATE, bank, heavy, batch, 3.0) == pytest.approx(
        crf_years(RATE, life) / (1 + RATE) ** remaining)
    assert spec.standing_first_replacement(bank, heavy, batch, 3.0)["set_by"] == "throughput"
    # A bank that delivers nothing is replaced at its calendar life; one past it, now.
    assert spec.standing_annuity_factor(RATE, bank, 0.0, batch, 3.0) == pytest.approx(
        spec.standing_floor_factor(RATE, 3.0))
    assert spec.standing_annuity_factor(RATE, bank, light, batch, 20.0) == pytest.approx(
        crf_years(RATE, L))
    # It never costs less than its floor, and costs more the more it is used.
    uses = [spec.standing_annuity_factor(RATE, bank, d, batch, 3.0)
            for d in np.linspace(1000.0, 95.0 * 900.0, 25)]
    assert min(uses) >= spec.standing_floor_factor(RATE, 3.0) - 1e-12
    assert (np.diff(uses) >= -1e-12).all()


def test_the_past_of_a_logged_pack_counts_at_the_logs_rate():
    spec = BatterySpec()
    bank, batch, discharge = 95.0, 55.0, 25000.0
    first = spec.standing_first_replacement(bank, discharge, batch, 3.0, 11466.7, 0.704)
    assert first["past_discharge_kwh"] == pytest.approx(11466.7 + (3.0 - 0.704)
                                                        * 11466.7 / 0.704)
    # Without a log the age counts at the model's own cycles, as in session 4 terdecies.
    bare = spec.standing_first_replacement(bank, discharge, batch, 3.0)
    assert bare["past_discharge_kwh"] == pytest.approx(3.0 * discharge * batch / bank)


# ------------------------------------------------------------------ part B3: the minorant
def _bank_exact(spec, added, discharge, vintages):
    """The exact annuity of a bank per dollar: the added pack and each standing batch."""
    bank = added + sum(v[0] for v in vintages)
    out = added * spec.annuity_factor(RATE, bank, discharge)
    for capacity, age, logged, years in vintages:
        out += capacity * spec.standing_annuity_factor(RATE, bank, discharge, capacity, age,
                                                       logged, years)
    return out


@pytest.mark.parametrize("vintages", [
    [(55.0, 3.0, 11466.7, 0.704), (40.0, 0.0, 0.0, 0.0)],
    [(40.0, 2.0, 7713.3, 0.507)],
    [(20.0, 9.0, 60000.0, 1.0)],
])
def test_both_minorants_lie_below_the_standing_bank(vintages):
    """Part B3: (i) the bank as a new pack less r B_s, by the tangent cuts; (ii) the added
    pack at the calendar's floor and each batch at its own floor. Each lies below the exact
    annuity at every capacity added and every discharge, and so does their greater."""
    spec = BatterySpec()
    cuts = spec.annuity_cut_factors(RATE)
    standing = sum(v[0] for v in vintages)
    floor = crf_years(RATE, L)
    for added in (0.0, 10.0, 60.0, 200.0):
        for discharge in (0.0, 2000.0, 15000.0, 40000.0, 120000.0):
            bank = added + standing
            exact = _bank_exact(spec, added, discharge, vintages)
            as_new = max(x * bank + y * discharge for x, y in cuts) - RATE * standing
            calendar = floor * added + sum(c * spec.standing_floor_factor(RATE, a)
                                           for c, a, _, _ in vintages)
            assert as_new <= exact + 1e-9, (added, discharge)
            assert calendar <= exact + 1e-9, (added, discharge)
    # The calendar's floor is the tighter wherever a batch has aged.
    aged = [v for v in vintages if v[1] > 0]
    for capacity, age, _, _ in aged:
        assert spec.standing_floor_factor(RATE, age) > floor - RATE


def test_the_relaxation_carries_the_greater_of_the_two_minorants():
    """The relaxation's charge of a standing pack: its cuts lowered by the batches' floors
    above the as-new floor, the floors in the constant."""
    from microgrid_expansion.exact.lower_bound import Economics

    settings = default_settings()
    settings.stand(reference_plant("Samionta"))
    economics = Economics.from_settings(settings)
    price = settings.battery.cost_usd_kwh
    floor = crf_years(RATE, L)
    expected = price * (55.0 * (floor / 1.08 ** (L - 3.0) - (floor - RATE))
                        + 40.0 * (floor / 1.08 ** L - (floor - RATE)))
    assert economics.standing_wear_offset() == pytest.approx(expected)
    assert economics.existing_annualised()[1] == pytest.approx(
        price * (55.0 * (floor / 1.08 ** (L - 3.0) + settings.battery.om_rate)
                 + 40.0 * (floor / 1.08 ** L + settings.battery.om_rate)))
    # Nil under the cycles alone, where both floors are.
    settings.battery.replacement = "cycles"
    assert Economics.from_settings(settings).standing_wear_offset() == 0.0


def _plant_with_a_pack(spent_kwh: float = 3000.0, quattro: bool = False) -> InstalledPlant:
    inverter = Vintage(7.5, 2024, self_consumption_kw_per_kw=0.0075 if quattro else None)
    return InstalledPlant(base_year=2026, pv=(Vintage(4.0, 2023),),
                          battery=(Vintage(20.0, 2023, logged_discharge_kwh=spent_kwh,
                                           logged_years=0.5),),
                          inverter=(inverter,), generator=(Vintage(8.0, 2024),))


@pytest.mark.parametrize("basis", ["calendar_ten", "calendar_ceiling", "service_floor",
                                   "old"])
@pytest.mark.parametrize("quattro", [False, True])
def test_the_relaxation_stays_below_every_strategy_with_a_standing_pack(basis, quattro):
    from microgrid_expansion.exact.strategy_study import (
        ALL_BASES, costs_at, on_bases, relaxation_at, strategies)

    demand, yield_, temperature = synthetic_instance(days=14, households=250.0)
    instance = _instance_from(demand, yield_, temperature)
    settings = default_settings().stand(_plant_with_a_pack(quattro=quattro))
    project = on_bases(settings, *ALL_BASES[basis])
    for plant in (Capacities(pv_kw=4.0, battery_kwh=20.0, inverter_kw=7.5, generator_kw=8.0),
                  Capacities(pv_kw=8.0, battery_kwh=35.0, inverter_kw=10.0,
                             generator_kw=8.0)):
        relaxed = relaxation_at(instance, plant, project)["total_usd_yr"]
        for name, controller in {**strategies(), "reference": REFERENCE_RULE}.items():
            cost, _ = costs_at(instance, plant, project, controller)
            assert relaxed <= cost["total_usd_yr"] + 1e-6, (basis, name, plant)
            assert cost["standing_plant_usd_yr"] >= cost[
                "standing_plant_floor_usd_yr"] - 1e-9


# ------------------------------------------------------------------ part C: the draw
def test_the_draw_follows_the_inverters_make():
    """Every inverter the model buys is the hybrid inverter priced as Deye's, under every
    architecture; Gbowele's standing Quattro carry their own value."""
    settings = default_settings()
    assert settings.coupling.inverter_draw_kw(22.5) == pytest.approx(0.00656 * 22.5)
    samionta = default_settings().stand(reference_plant("Samionta"))
    assert samionta.coupling.standing_inverter_draw == (0.0, 0.0)
    gbowele = default_settings().stand(reference_plant("Gbowele"))
    assert gbowele.coupling.standing_inverter_draw == (24.0, pytest.approx(0.180))
    assert gbowele.coupling.inverter_draw_kw(24.0) == pytest.approx(0.180)
    assert gbowele.coupling.inverter_draw_kw(29.0) == pytest.approx(0.180 + 0.00656 * 5.0)
    assert gbowele.coupling.inverter_draw_constant_kw == pytest.approx(0.180 - 0.00656 * 24)


def test_the_standing_draw_is_the_same_load_in_the_simulation_and_the_relaxation():
    from microgrid_expansion.exact.strategy_study import costs_at, relaxation_at, strategies

    demand, yield_, temperature = synthetic_instance(days=14, households=250.0)
    instance = _instance_from(demand, yield_, temperature)
    settings = default_settings().stand(_plant_with_a_pack(quattro=True))
    plant = Capacities(pv_kw=8.0, battery_kwh=30.0, inverter_kw=10.0, generator_kw=8.0)
    draw = settings.coupling.inverter_draw_kw(plant.inverter_kw)
    assert draw == pytest.approx(0.0075 * 7.5 + 0.00656 * 2.5)
    relaxed = relaxation_at(instance, plant, settings)["total_usd_yr"]
    for name, controller in {**strategies(), "reference": REFERENCE_RULE}.items():
        cost, dispatch = costs_at(instance, plant, settings, controller)
        assert dispatch.self_consumption_kwh == pytest.approx(draw * demand.size)
        assert relaxed <= cost["total_usd_yr"] + 1e-6, name


def test_the_record_carries_the_draw_and_reads_it_back():
    from microgrid_expansion.exact.certify import apply_strategy_record, strategy_record

    settings = default_settings().stand(reference_plant("Gbowele"))
    record = json.loads(json.dumps(strategy_record(settings)))
    assert record["standing_inverter_draw"] == [24.0, pytest.approx(0.18)]
    assert record["battery_lifetime_years"] == 10
    back = apply_strategy_record(default_settings(), record)
    assert back.coupling.standing_inverter_draw == (24.0, pytest.approx(0.18))
    # A record of session 4 terdecies: no draw, a calendar life of 16 years (read under the
    # cycles, which ignore it).
    old = apply_strategy_record(default_settings(), {
        "strategy": "inverter_thresholds_10_20_6.6kW", "battery_replacement": "cycles"})
    assert old.coupling.inverter_self_consumption_kw_per_kw == 0.0
    assert old.coupling.standing_inverter_draw == (0.0, 0.0)
    assert old.battery.lifetime_years == 16


def test_the_night_balance_at_gbowele_is_stored_with_its_verdict():
    stored = json.loads((LOGS / "c2_gbowele_night_balance.json").read_text())
    assert stored["night_hours"] > 500
    # The consumption is the Quattro's own output, at the plant's output.
    assert stored["consumption_equals_quattro_output_w"]["share_of_consumption"] < 0.01
    assert stored["criterion"]["median_more_than_a_factor_two"] is False
    assert (LOGS / "c2_criterion.md").exists()


# ------------------------------------------------------------------ part D: the ages
def test_the_ages_count_from_the_trials():
    samionta, gbowele = reference_plant("Samionta"), reference_plant("Gbowele")
    first = {t: samionta.vintages(t)[0] for t in ("pv", "battery", "inverter", "generator")}
    assert [first[t].commissioned_year for t in first] == [2023] * 4
    assert (first["pv"].capacity, first["battery"].capacity, first["inverter"].capacity,
            first["generator"].capacity) == (17.48, 55.0, 36.0, 16.0)
    assert samionta.age_years(first["battery"]) == 3.0
    assert all(v.commissioned_year == 2024 for t in ("pv", "battery", "inverter", "generator")
               for v in gbowele.vintages(t))
    assert gbowele.age_years(gbowele.vintages("battery")[0]) == 2.0


# ------------------------------------------------------------------ part E: the service
def test_a_service_costs_its_parts_and_its_share_of_the_labour():
    spec = default_settings().generators[0]
    assert spec.maintenance_usd_per_running_hour == pytest.approx(
        (64750.0 + 16490.0 / 2.0) / 607.4 / 500.0)
    assert spec.maintenance_usd_per_running_hour == pytest.approx(0.2404, abs=5e-5)
    for parts, usd, per_hour in ((38250.0, 76.55, 0.1531), (91250.0, 163.80, 0.3276)):
        service = (parts + 8245.0) / 607.4
        assert service == pytest.approx(usd, abs=0.005)
        assert service / 500.0 == pytest.approx(per_hour, abs=5e-5)


# ------------------------------------------------------------------ part F: the dual bound
def test_the_price_of_a_certificate_is_measured_against_the_dual_bound():
    from microgrid_expansion.exact.split_rule import certificate_path

    for site in ("samionta", "gbowele"):
        for connection in ("low", "central", "high"):
            stored = json.loads(certificate_path(site, connection).read_text())
            assert stored["price_against"] == "dual_bound"
            bound = stored["z_opt_dual_bound_usd_yr"]
            assert stored["z_opt_usd_yr"] == bound
            assert bound <= stored["z_opt_incumbent_usd_yr"] + 1e-9
            assert stored["z_opt_gap_usd_yr"] == pytest.approx(
                stored["z_opt_incumbent_usd_yr"] - bound)
            assert stored["price_abs_usd_yr"] == pytest.approx(stored["z_rule_usd_yr"] - bound)


def test_the_decomposition_carries_the_solvers_tolerance(tmp_path):
    """The steps add up to the price as the certificate states it: on the reference
    certificate, and on a copy whose bound lies a dollar lower, which the solver's tolerance
    then carries alone."""
    from microgrid_expansion.exact.design_loss import rebuild_certificate
    from microgrid_expansion.exact.price_decomposition import decompose
    from microgrid_expansion.exact.split_rule import certificate_path

    source = certificate_path("samionta", "central")
    result = decompose(rebuild_certificate(source))
    assert result["price_usd_yr"] == pytest.approx(result["stored_price_abs_usd_yr"],
                                                   abs=0.005)
    assert sum(result["steps_usd_yr"].values()) == pytest.approx(result["price_usd_yr"],
                                                                 abs=0.005)
    stored = json.loads(source.read_text())
    stored["z_opt_usd_yr"] -= 1.0
    stored["price_abs_usd_yr"] += 1.0
    copy = tmp_path / source.name
    copy.write_text(json.dumps(stored))
    lowered = decompose(rebuild_certificate(copy))
    assert lowered["steps_usd_yr"]["solver_tolerance"] == pytest.approx(
        result["steps_usd_yr"]["solver_tolerance"] + 1.0, abs=1e-6)
    for step in ("dispatch", "fuel_line", "plant"):
        assert lowered["steps_usd_yr"][step] == pytest.approx(result["steps_usd_yr"][step],
                                                              abs=1e-6)
    assert sum(lowered["steps_usd_yr"].values()) == pytest.approx(
        lowered["stored_price_abs_usd_yr"], abs=0.005)


def test_the_price_of_a_tree_is_measured_against_its_programmes_dual_bound():
    """The tree's decomposition: the solver's tolerance is its own step, and the four add up
    to the controller's cost less the bound (part F3)."""
    from microgrid_expansion.exact.seed_spread import decompose

    outcome = {"automaton": {"expected_usd": 1000.0},
               "programme": {"expected_usd": 940.0, "bound_usd": 939.0}}
    bases = {"controller_plan": {"expected_usd": {"programme": 950.0, "whole_year": 965.0}},
             "programme_plan": {"expected_usd": {"programme": 940.0, "whole_year": 955.0}}}
    d = decompose(outcome, bases, standing=0.0)
    assert d["price_stored_usd"] == pytest.approx(61.0)
    assert d["steps_usd"]["solver_tolerance"] == pytest.approx(1.0)
    assert sum(d["steps_usd"].values()) == pytest.approx(61.0)
    assert d["denominator_usd"] == pytest.approx(939.0)
    # An outcome stored without a bound is read on its objective, as before.
    old = decompose({"automaton": outcome["automaton"],
                     "programme": {"expected_usd": 940.0}}, bases, standing=0.0)
    assert old["price_stored_usd"] == pytest.approx(60.0)


def test_a_small_tree_prices_its_controller_against_the_dual_bound():
    from microgrid_expansion.exact.tree_certify import certify_tree
    from microgrid_expansion.model import build_model
    from microgrid_expansion.post import extract_solution
    from microgrid_expansion.run import _NodeInstance
    from microgrid_expansion.solve import solve
    from microgrid_expansion.timedomain import reduce_to_rep_days
    from microgrid_expansion.tree import build_tree
    from test_persistent_tree import _ensemble, _persistent

    settings = default_settings()
    cfg = _persistent(stage_years=(0, 5))
    tree = build_tree(_ensemble(n=20, stage_years=(0, 5), connections=("census",),
                                costs=("central",)), cfg)
    rep = {n: reduce_to_rep_days(_NodeInstance(tree.node_data[n], settings), 2)
           for n in tree.nodes}
    programme = build_model(tree, rep, cfg, architecture="mixed", settings=settings)
    solved = solve(programme, settings, solver=cfg.solver)
    assert np.isfinite(solved.bound) and solved.bound <= solved.objective + 1e-6
    plans = extract_solution(programme, cfg, settings)
    certificate = certify_tree(plans, tree, rep, solved.bound, architecture="mixed",
                               settings=settings, max_rounds=1, scales=(1,), verbose=False)
    assert certificate.price_abs == pytest.approx(certificate.z_rule - solved.bound)
    assert certificate.price_abs >= certificate.z_rule - solved.objective - 1e-6


# ------------------------------------------------------------------ part G: the need
def _square_days(days: int = 10, pv_kw: float = 100.0):
    """A load of 2 kW at night and 3 kW by day, an array of ``pv_kw`` from 8 h to 16 h: the
    first hour of surplus fills any small battery."""
    hours = np.arange(24 * days)
    hour = hours % 24
    demand = np.where((hour >= 8) & (hour < 18), 3.0, 2.0)
    yield_ = np.where((hour >= 8) & (hour < 16), 1.0, 0.0)
    temperature = np.full(hours.size, 27.0)
    plant = Capacities(pv_kw=pv_kw, battery_kwh=15.0, inverter_kw=80.0, generator_kw=1.5)
    return demand, yield_, temperature, plant


def test_the_need_to_the_full_battery_is_r_t_where_the_first_surplus_fills_it():
    demand, yield_, temperature, plant = _square_days()
    for margin in (1.0, 1.2):
        for rule in ("late", "early"):
            common = dict(strategy="controller_full_power", start_rule=rule,
                          lookahead_hours=24, reserve_multiplier=margin)
            a = simulate(demand, yield_, temperature, plant, BatteryModel(), GeneratorModel(),
                         Controller(**common))
            b = simulate(demand, yield_, temperature, plant, BatteryModel(), GeneratorModel(),
                         Controller(**common, need_until="battery_full"))
            assert a.generator_kw.sum() > 0.0
            assert np.allclose(a.generator_kw, b.generator_kw, atol=1e-9), (margin, rule)
            assert np.allclose(a.soc_kwh, b.soc_kwh, atol=1e-9)
            assert np.allclose(a.unserved_kw, b.unserved_kw, atol=1e-9)


def test_a_surplus_hour_that_does_not_fill_the_battery_no_longer_ends_the_need():
    """A dull day whose only surplus is one marginal hour at noon: the need to the first
    surplus sees nothing of the evening until that hour has passed, the need to the full
    battery sees it from the morning, and the set, too small for the evening peak alone,
    fills the battery in time."""
    days = 6
    hour = np.arange(24 * days) % 24
    demand = np.where((hour >= 8) & (hour < 18), 3.0, 1.0)
    demand = np.where((hour >= 18) & (hour < 22), 8.0, demand)
    dull = np.where((hour >= 8) & (hour < 16), 1.0, 0.0)
    dull[24 * 3:24 * 4] = 0.0
    dull[24 * 3 + 12] = 0.04                       # 4 kW against 3 kW of load at noon
    temperature = np.full(demand.size, 27.0)
    plant = Capacities(pv_kw=100.0, battery_kwh=40.0, inverter_kw=80.0, generator_kw=4.0)
    out = {}
    for until in NEED_UNTIL:
        out[until] = simulate(demand, dull, temperature, plant, BatteryModel(),
                              GeneratorModel(), Controller(strategy="controller_full_power",
                                                           need_until=until))
        assert all(out[until].feasibility(BatteryModel(), GeneratorModel(),
                                          BatteryModel().usable_fraction(temperature))
                   .values())
    evening = slice(24 * 3 + 13, 24 * 4)
    assert out["first_surplus"].unserved_kw[evening].sum() > 5.0
    assert (out["battery_full"].unserved_kw[evening].sum()
            < out["first_surplus"].unserved_kw[evening].sum() - 5.0)


def test_the_need_to_the_full_battery_reads_only_the_past_under_persistence():
    """Under persistence the hourly series the window reads at hour ``t`` are the means of
    the same hours on the days before, so a day ahead at most they read nothing from ``t``
    on; the window never reads further (``NEED_WINDOW_H``)."""
    from microgrid_expansion.exact.simulator import NEED_WINDOW_H, _forecast_hourly

    c = Controller(strategy="controller_full_power", forecast="persistence",
                   need_until="battery_full")
    rng = np.random.default_rng(0)
    series = rng.uniform(0.0, 5.0, 24 * 14)
    t = 24 * 9 + 20
    later = series.copy()
    later[t:] *= 3.0
    ahead = slice(t, t + NEED_WINDOW_H)
    assert np.array_equal(_forecast_hourly(series, c)[ahead], _forecast_hourly(later, c)[ahead])
    assert NEED_WINDOW_H == 24
    assert c.label.endswith("_need_to_full_minrun0.5h")
