"""Session 4 septendecies: the pack's calendar life at ten years, the plant standing costed
alone, the representative days measured, and a plan frozen at year 0.

What these hold:

* the calendar life is ten years (author, 27 November 2026), and the setting says when, who
  and why (part A1); Gbowele's Quattro keep 0.18 kW, their model now given (part A2);
* the plant standing is costed in whole modules with its field on both its buses, against
  the certificate's bound, without a search; with the option off the certificates' lattice is
  the one it was, to the bit (part A3);
* the price read against what the plan decides leaves the standing plant's fixed part out of
  the denominator, and only that (part B);
* the bound on k representative days is the certificate's programme on the tree's days, and
  on the whole year it is the year itself (part C);
* a frozen plan is one plant a milestone, held at every node of the tree; under the
  programme it costs no less than the tree's plan, its own regime's free plan no more than it
  (part D);
* the tree and seed summaries record the bases they were costed on.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from microgrid_expansion.config import ModelConfig
from microgrid_expansion.exact.simulator import Capacities
from microgrid_expansion.settings import BatterySpec, default_settings, reference_plant
from test_layer2_oracles import _instance_from, synthetic_instance

SRC = Path(__file__).resolve().parents[1] / "src" / "microgrid_expansion"
#: A small tree: three milestones, so that a regime's fan holds two nodes at the last, 200
#: paths (all 27 regimes on seed 0), two representative days.
SMALL = dict(seed=0, stage_years=(0, 5, 10), branching=(1, 2, 2), n_mc_paths=200,
             n_rep_days=2)


# ------------------------------------------------------------------ part A: the defaults
def test_the_pack_lasts_ten_years_and_says_why():
    settings = default_settings()
    assert settings.battery.lifetime_years == 10
    assert settings.battery.replacement == "calendar_or_cycles"
    assert BatterySpec().effective_lifetime_years(100.0, 1000.0) == 10.0
    text = (SRC / "settings.py").read_text()
    comment = text[text.index("#: The pack's calendar life"):text.index("lifetime_years: int = 10")]
    for words in ("27 November 2026", "author", "Figgener et al. 2024", "p. 1441",
                  "2.2 percentage points"):
        assert words in comment, words


def test_the_record_names_the_life_and_the_option_moves_it():
    import argparse

    from microgrid_expansion.exact.certify import (apply_strategy_arguments,
                                                   apply_strategy_record, strategy_record)

    settings = default_settings()
    assert strategy_record(settings)["battery_lifetime_years"] == 10
    apply_strategy_arguments(settings, argparse.Namespace(battery_calendar_years=15))
    assert settings.battery.lifetime_years == 15
    # A record of sessions 4 quattuordecies and 4 quindecies is read back at fifteen years.
    back = apply_strategy_record(default_settings(), strategy_record(settings))
    assert back.battery.lifetime_years == 15


def test_gbowele_quattro_keep_their_datasheet_draw():
    gbowele = default_settings().stand(reference_plant("Gbowele"))
    assert gbowele.coupling.standing_inverter_draw == (24.0, pytest.approx(0.18))
    text = (SRC / "settings.py").read_text()
    assert "Quattro 48/10000/140-2x100" in text and "27 November 2026" in text


# ------------------------------------------------------------------ part A3: the standing plant
def _gbowele_lattice(keep: bool):
    from microgrid_expansion.exact.certify import Lattice

    demand, yield_, temperature = synthetic_instance(days=14, households=250.0)
    instance = _instance_from(demand, yield_, temperature)
    settings = default_settings().stand(reference_plant("Gbowele"))
    return instance, settings, Lattice.around(instance, settings, keep_standing_buses=keep)


def test_the_standing_plant_keeps_its_two_buses_in_whole_modules():
    from microgrid_expansion.exact.certify import standing_design

    _, _, kept = _gbowele_lattice(True)
    corner = standing_design(kept)
    # 16.31 kWp on the chargers and 6.14 on the photovoltaic inverter, in 0.5 kWp modules;
    # 40 kWh; 24 kW of Quattro in 2.5 kW modules; the 16 kW set.
    assert (corner.pv_kw, corner.pv_ac_kw) == (16.0, 6.0)
    assert (corner.battery_kwh, corner.inverter_kw, corner.generator_kw) == (40.0, 22.5, 16.0)
    assert corner.architecture == "mixed"
    # The certificates' lattice puts the whole field on the battery's bus at its corner.
    _, _, derived = _gbowele_lattice(False)
    assert derived.ac_floor_kw == 0.0
    plain = standing_design(derived)
    assert (plain.pv_kw, plain.pv_ac_kw) == (22.0, 0.0)


def test_without_the_option_the_lattice_is_the_one_it_was():
    """The rule of the derived split, reproduced to the bit at every point when no field is
    kept on the load's bus; with one kept, the load's bus never falls below it."""
    _, _, derived = _gbowele_lattice(False)
    _, _, kept = _gbowele_lattice(True)
    for n_inv in range(derived.n_inv[0], derived.n_inv[1] + 1, 3):
        inverter = n_inv * derived.inv_unit_kw
        for n_pv in range(derived.n_pv[0], derived.n_pv[1] + 1, 7):
            field = n_pv * derived.pv_unit_kw
            plain = derived.capacities(n_pv, derived.n_batt[0], n_inv, 16.0)
            assert plain.pv_kw == min(field, derived.ratio_dc * inverter)
            assert plain.pv_ac_kw == field - min(field, derived.ratio_dc * inverter)
            held = kept.capacities(n_pv, kept.n_batt[0], n_inv, 16.0)
            assert held.pv_kw + held.pv_ac_kw == pytest.approx(field)
            assert held.pv_ac_kw >= min(6.0, field) - 1e-9
            assert held.pv_kw <= kept.ratio_dc * inverter + 1e-9


def test_the_standing_plant_is_costed_against_the_certificates_bound():
    from microgrid_expansion.exact.certify import (_evaluate_rule, _generator_catalogue,
                                                   _grid_link, evaluate_standing,
                                                   oracle_parts, price_on_decisions,
                                                   standing_design)

    instance, settings, lattice = _gbowele_lattice(True)
    certificate = evaluate_standing(instance, lattice, settings)
    parts = oracle_parts(settings, lattice.architecture)
    catalogue = _generator_catalogue(settings.generators,
                                     settings.economics.diesel_price_usd_l)
    direct = _evaluate_rule(instance, standing_design(lattice), *parts,
                            grid=_grid_link(instance, settings), coupling=settings.coupling,
                            generators=catalogue)
    assert certificate.z_rule == pytest.approx(direct)
    assert not certificate.proven and certificate.simulations == 1
    # The bound minorises the plant standing, whose split it leaves free.
    assert certificate.z_opt <= certificate.z_rule + 1e-6
    economics = parts[0]
    fixed, decided = price_on_decisions(certificate.z_rule, certificate.z_opt, economics)
    assert fixed == pytest.approx(economics.existing_plant_usd_yr) and fixed > 0.0
    assert decided == pytest.approx(100.0 * (certificate.z_rule - certificate.z_opt)
                                    / (certificate.z_opt - fixed))
    assert decided >= certificate.price_rel - 1e-9


def test_the_command_refuses_a_standing_plant_on_bare_ground():
    from microgrid_expansion.exact.certify import main

    with pytest.raises(SystemExit):
        main(["--site", "Samionta", "--evaluate-standing"])


# ------------------------------------------------------------------ part C: the days
def test_the_whole_year_is_the_year_itself():
    from types import SimpleNamespace

    from microgrid_expansion.exact.representative_days import WHOLE_YEAR, compressed

    demand, yield_, temperature = synthetic_instance(days=14, households=250.0)
    instance = _instance_from(demand, yield_, temperature)
    year = SimpleNamespace(instance=instance)
    view, weights, rep = compressed(year, WHOLE_YEAR)
    assert view is instance and rep is None
    assert np.allclose(weights, 8760.0 / instance.demand_kw.size)
    view, weights, rep = compressed(year, 4)
    assert view.demand_kw.size == 4 * 24 and rep.weight.sum() == pytest.approx(14.0)
    # The days weigh the year: the weights sum to 8 760 hours.
    assert weights.sum() == pytest.approx(8760.0)


def test_the_rule_retains_the_first_step_that_holds():
    from microgrid_expansion.exact.representative_days import derive

    plant = {"pv_kw": 26.0, "pv_ac_kw": 20.0, "battery_kwh": 130.0, "inverter_kw": 20.0,
             "generator_kw": 12.0}

    def row(bound, cost):
        return {"optimum": {"bound_usd_yr": bound, "plant": plant},
                "year_plant_cost_usd_yr": cost, "seconds": 1.0, "peak_gib": 1.0}
    stored = {"rows": {"year": row(1000.0, 1000.0), "8": row(1030.0, 1040.0),
                       "16": row(1008.0, 1004.0), "32": row(1003.0, 1002.0),
                       "64": row(1001.0, 1001.0), "128": row(1000.5, 1000.2)}}
    derived = derive(stored)
    # 16 days: both gaps within 0.5 % but 0.5 point from 32 days' on the optimum.
    assert not derived["steps"]["16"]["rule_holds"]
    assert derived["steps"]["32"]["rule_holds"]
    assert derived["retained_by_rule"] == 32


# ------------------------------------------------------------------ part D: a frozen plan
@pytest.fixture(scope="module")
def small():
    """A small tree under the defaults, its programme solved once."""
    from microgrid_expansion.model import build_model
    from microgrid_expansion.post import extract_solution
    from microgrid_expansion.run import _NodeInstance
    from microgrid_expansion.scenarios import sample_scenario_paths, space_from_settings
    from microgrid_expansion.solve import solve_tree
    from microgrid_expansion.timedomain import reduce_to_rep_days
    from microgrid_expansion.tree import build_tree

    settings = default_settings()
    cfg = ModelConfig(**SMALL)
    cfg.validate()
    tree = build_tree(sample_scenario_paths(cfg, space_from_settings(settings), settings),
                      cfg)
    rep = {n: reduce_to_rep_days(_NodeInstance(tree.node_data[n], settings), cfg.n_rep_days)
           for n in tree.nodes}
    programme = build_model(tree, rep, cfg, architecture="mixed", settings=settings)
    solved = solve_tree(programme, settings, cfg)
    plans = extract_solution(programme, cfg, settings)
    return settings, cfg, tree, rep, solved, plans


def test_the_groups_tie_every_investing_node_of_a_milestone(small):
    from microgrid_expansion.exact.frozen_plan import central_branch, stage_groups
    from microgrid_expansion.exact.seed_spread import regime_subtree

    _, _, tree, rep, _, _ = small
    child = central_branch(tree)
    data = tree.node_data[child]
    assert (data.connection, data.trajectory, data.cost_scenario) == ("central",) * 3
    sub, _, mass = regime_subtree(tree, rep, child)
    assert mass == pytest.approx(1 / 3)
    groups = stage_groups(sub)
    assert groups, "the small tree's fan gives the central regime two nodes at year 10"
    root = min(sub.nodes)
    for group in groups:
        assert root not in group
        assert len({sub.stage[n] for n in group}) == 1
        assert all(sub.invests_at(n) for n in group)


def test_a_frozen_plan_is_one_plant_a_milestone_and_costs_no_less_than_the_tree(small):
    from microgrid_expansion.exact.frozen_plan import (by_stage, everywhere, frozen_central,
                                                       on_modules, spread, under_programme,
                                                       under_strategy)
    from microgrid_expansion.exact.seed_spread import regime_subtree
    from microgrid_expansion.model import build_model
    from microgrid_expansion.solve import solve_tree

    settings, cfg, tree, rep, solved, plans = small
    frozen = frozen_central(tree, rep, cfg, settings, verbose=False)
    for oracle in ("programme", "strategy"):
        stages = {int(k): v for k, v in frozen[oracle]["by_stage"].items()}
        assert sorted(stages) == sorted({int(tree.stage[n]) for n in tree.nodes})
        held = spread(stages, tree)
        assert by_stage(held, tree) == stages
        # Monotone: a frozen plan never removes what an earlier milestone built.
        ordered = [stages[s] for s in sorted(stages)]
        for before, after in zip(ordered, ordered[1:]):
            assert all(after[k] >= before[k] - 1e-9 for k in before)
    # Its own regime's free plan costs no more than the frozen one, on the regime.
    sub, sub_rep, _ = regime_subtree(tree, rep, frozen["central_regime_node"])
    free = solve_tree(build_model(sub, sub_rep, cfg, architecture="mixed", settings=settings),
                      settings, cfg)
    tolerance = 2e-3 * abs(free.objective)
    assert (frozen["programme"]["expected_usd_on_central_regime"]
            >= free.bound - tolerance)
    # Held on the whole tree, the frozen plan costs no less than the tree's optimum.
    stages = {int(k): v for k, v in frozen["programme"]["by_stage"].items()}
    held = under_programme(spread(stages, tree), tree, rep, cfg, settings)
    assert held["expected_usd"] >= solved.bound - 2e-3 * abs(solved.objective)
    # A plant held everywhere is never extended, and is costed under both oracles.
    root = {k: getattr(plans[min(tree.nodes)], k)
            for k in ("pv_kw", "pv_ac_kw", "battery_kwh", "inverter_kw", "generator_kw")}
    once = everywhere(root, tree)
    assert len({tuple(vars(p)[k] for k in root) for p in once.values()}) == 1
    strategy = under_strategy(once, tree, rep, settings)
    assert strategy["feasible"] and strategy["expected_usd"] > 0.0
    assert set(strategy["by_regime"]) == {"lcc", "ccc", "hcc"}
    assert on_modules({"pv_kw": 29.25, "pv_ac_kw": 21.75, "battery_kwh": 130.0,
                       "inverter_kw": 22.5, "generator_kw": 12.0}, settings)[
        "pv_kw"] == 29.0


# ------------------------------------------------------------------ the bases recorded
def test_the_summaries_record_their_bases():
    from microgrid_expansion import run
    from microgrid_expansion.exact import seed_spread

    settings = default_settings()
    assert run._bases(settings)["battery_lifetime_years"] == 10
    assert json.loads(json.dumps(seed_spread._bases(settings))) == run._bases(settings)
