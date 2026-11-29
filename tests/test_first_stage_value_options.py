"""The experiment on the weight of the first stage: three options, each off by default.

What these hold:

* with both economic options off nothing changes: no variable is added to the programme and
  the simulation charges what it charged (``model.one_time``);
* capital paid when bought (A2) coincides with the annuity at constant prices when the
  horizon is a whole number of every life, under the simulation and under the programme, and
  costs more than it when prices fall, the annuity re-pricing what was bought early;
* the fixed cost (A1) is paid once by every node that adds capacity, the same in the
  programme and in the simulation, and a large one stops the programme extending;
* the programme and the simulation charge the same one-time payments for a plan that extends
  and upgrades its set;
* the regime revealed at year 10 (A3) ties the first milestone's nodes into one decision,
  which the programme and the descent both keep.
"""
from __future__ import annotations

import copy

import numpy as np
import pytest

from microgrid_expansion.config import ModelConfig
from microgrid_expansion.model import one_time
from microgrid_expansion.settings import EconomicSettings, default_settings
from test_layer2_oracles import synthetic_instance

RATE = 0.08
#: A small persistent tree drawn from the scenario space, as the frozen plan's tests draw it.
SMALL = dict(seed=0, stage_years=(0, 5, 10), branching=(1, 2, 2), n_mc_paths=200,
             n_rep_days=2)


# ------------------------------------------------------------------ a tree made by hand
def _costs(factor: float) -> dict:
    return {"scenario": "central", "fuel_price": 1.29, "capex_pv": 151.2 * factor,
            "capex_batt": 111.7 * factor, "capex_ge": 180.9 * factor,
            "capex_inv": 116.7 * factor, "capex_conv_ac": 82.3 * factor}


def _hand_tree(prices_fall: bool = False):
    """A fan of three milestones, two branches at each, every span five years: 15 years."""
    from microgrid_expansion.tree.tree_model import NodeData, ScenarioTree

    # About fourteen kilowatts at the evening peak, for which the plans below are sized.
    demand, yield_, temperature = synthetic_instance(days=365, households=1000.0)
    parent = {0: None, 1: 0, 2: 0, 3: 1, 4: 1, 5: 2, 6: 2}
    stage = {0: 0, 1: 1, 2: 1, 3: 2, 4: 2, 5: 2, 6: 2}
    prob = {0: 1.0, 1: 0.5, 2: 0.5, 3: 0.25, 4: 0.25, 5: 0.25, 6: 0.25}
    growth = {0: 1.0, 1: 1.15, 2: 1.3, 3: 1.25, 4: 1.4, 5: 1.45, 6: 1.6}
    fall = (1.0, 0.85, 0.7) if prices_fall else (1.0, 1.0, 1.0)
    tree = ScenarioTree(discount_rate=RATE, tree_mode="fan")
    for n in range(7):
        tree.nodes.append(n)
        tree.stage[n] = stage[n]
        tree.parent[n] = parent[n]
        tree.children[n] = [c for c, p in parent.items() if p == n]
        tree.prob[n] = prob[n]
        tree.disc[n] = (1.0 + RATE) ** (-5 * stage[n])
        tree.n_years[n] = 5
        tree.node_data[n] = NodeData(demand=demand * growth[n], pv_unit=yield_,
                                     t_amb=temperature, costs=_costs(fall[stage[n]]),
                                     resource="ssp2", policy=0.0)
    tree.leaves = [3, 4, 5, 6]
    tree.check_probabilities()
    return tree


def _whole_lives(settings):
    """Lives that divide the hand tree's fifteen years: nothing is left at the horizon."""
    settings = copy.deepcopy(settings)
    settings.economics.horizon_years = 15
    settings.photovoltaic.lifetime_years = 15
    settings.coupling.lifetime_years = 15
    settings.inverter.lifetime_years = 5
    settings.battery.lifetime_years = 5
    for g in settings.generators:
        g.lifetime_years = 15
    settings.validate()
    return settings


def _with(settings, fixed: float = 0.0, lump: bool = False):
    settings = copy.deepcopy(settings)
    settings.economics.extension_fixed_cost_usd = fixed
    settings.economics.capital_charging = "lump_sum" if lump else "annuity"
    settings.validate()
    return settings


def _plan(**parts):
    from microgrid_expansion.post.extract import NodePlan

    return NodePlan(node=0, **parts)


def _root_only():
    root = dict(pv_kw=19.5, pv_ac_kw=6.0, battery_kwh=40.0, inverter_kw=15.0,
                generator_kw=8.0)
    return {n: _plan(**root) for n in range(7)}


def _extending():
    """A plan that extends at node 1 and upgrades its set at node 4."""
    from dataclasses import replace

    plans = _root_only()
    bigger = dict(pv_kw=26.0, pv_ac_kw=9.0, battery_kwh=55.0, inverter_kw=20.0,
                  generator_kw=8.0)
    for n in (1, 3, 4):
        plans[n] = _plan(**bigger)
    plans[4] = replace(plans[4], generator_kw=12.0)
    return plans


def _rep(tree, settings):
    from microgrid_expansion.run import _NodeInstance
    from microgrid_expansion.timedomain import reduce_to_rep_days

    return {n: reduce_to_rep_days(_NodeInstance(tree.node_data[n], settings), 2)
            for n in tree.nodes}


def _hand_cfg(settings):
    cfg = ModelConfig(stage_years=(0, 5, 10), branching=(1, 2, 2), n_rep_days=2,
                      horizon_years=settings.economics.horizon_years, discount_rate=RATE,
                      tree_mode="fan")
    cfg.validate()
    return cfg


def _simulated(plans, tree, settings) -> float:
    from microgrid_expansion.exact.tree_oracle import evaluate_plan

    total, _ = evaluate_plan(plans, tree, None, "mixed", settings)
    return total


def _held(plans, tree, settings) -> float:
    from microgrid_expansion.exact.seed_spread import held_cost

    return held_cost(plans, tree, _rep(tree, settings), _hand_cfg(settings), settings,
                     "mixed")["expected_usd"]


# ------------------------------------------------------------------ off by default
def test_the_options_are_off_by_default():
    economics = EconomicSettings()
    assert economics.extension_fixed_cost_usd == 0.0
    assert economics.capital_charging == "annuity"
    assert not one_time.active(default_settings())
    with pytest.raises(ValueError):
        _with(default_settings(), fixed=-1.0)
    bad = default_settings()
    bad.economics.capital_charging = "rent"
    with pytest.raises(ValueError):
        bad.validate()


def test_nothing_is_added_to_the_programme_when_the_options_are_off():
    from microgrid_expansion.model import build_model

    settings = _whole_lives(default_settings())
    tree = _hand_tree()
    rep = _rep(tree, settings)
    plain = build_model(tree, rep, _hand_cfg(settings), architecture="mixed",
                        settings=settings)
    names = set(plain.model.variables)
    assert not any(n.startswith(("extends", "gen_bought", "gen_renewed", "gen_credit"))
                   for n in names)
    on = build_model(tree, rep, _hand_cfg(settings), architecture="mixed",
                     settings=_with(settings, fixed=500.0, lump=True))
    assert "extends" in set(on.model.variables) and "gen_bought_0" in set(on.model.variables)


def test_the_simulation_charges_what_it_charged_when_the_options_are_off():
    from microgrid_expansion.exact.simulator import Controller
    from microgrid_expansion.exact.tree_oracle import simulate_node

    settings = _whole_lives(default_settings())
    tree = _hand_tree(prices_fall=True)
    plans = _extending()
    controller = Controller.from_settings(settings.controller)
    by_node = 0.0
    for n in tree.nodes:
        data = tree.node_data[n]
        year = {"demand": data.demand, "yield": data.pv_unit, "t_amb": data.t_amb}
        trace = simulate_node(plans[n], year, data.costs, settings, "mixed", controller)
        by_node += tree.prob[n] * tree.disc[n] * tree.n_years[n] * trace.annual_cost_usd
    assert _simulated(plans, tree, settings) == pytest.approx(by_node, rel=1e-12)


# ------------------------------------------------------------------ A2, paid when bought
def test_the_two_charges_coincide_at_constant_prices_on_whole_lives():
    settings = _whole_lives(default_settings())
    tree = _hand_tree(prices_fall=False)
    plans = _root_only()
    annuity = _simulated(plans, tree, settings)
    lump = _simulated(plans, tree, _with(settings, lump=True))
    assert lump == pytest.approx(annuity, rel=1e-10)
    # The same under the programme, the plan held.
    held_annuity = _held(plans, tree, settings)
    held_lump = _held(plans, tree, _with(settings, lump=True))
    assert held_lump == pytest.approx(held_annuity, rel=1e-6)


def test_the_worked_example_of_one_asset():
    """One dollar of a ten-year asset over twenty years at constant prices, by hand."""
    rate, life = RATE, 10.0
    crf = rate / (1.0 - (1.0 + rate) ** -life)
    exact_annuity = crf * one_time.annuity_factor(rate, 20)
    purchases = 1.0 + (1.0 + rate) ** -life
    assert exact_annuity == pytest.approx(purchases, rel=1e-12)
    # The tree counts each five-year span at its first year's discount, 5 / a(r, 5) times
    # the exact value of a flow, and a payment made once by the same factor.
    spans = sum(5.0 * (1.0 + rate) ** (-5 * k) for k in range(4))
    scale = 5.0 / one_time.annuity_factor(rate, 5)
    assert crf * spans == pytest.approx(scale * purchases, rel=1e-12)
    assert scale == pytest.approx(1.2522, abs=1e-4)


def test_paid_when_bought_costs_more_when_prices_fall():
    settings = _whole_lives(default_settings())
    tree = _hand_tree(prices_fall=True)
    plans = _root_only()
    assert _simulated(plans, tree, _with(settings, lump=True)) > _simulated(plans, tree,
                                                                            settings)


def test_a_vintage_left_at_the_horizon_is_credited_its_linear_share():
    settings = _with(_whole_lives(default_settings()), lump=True)
    tree = _hand_tree()
    shape = one_time.TreeShape.from_tree(tree, settings)
    # A fifteen-year array bought at year 5 has five years of fifteen left at year 15.
    weight = one_time.vintage_weight(shape, 1, "capex_pv", 15.0)
    d = lambda y: (1.0 + RATE) ** -y                                      # noqa: E731
    scale = 5.0 / one_time.annuity_factor(RATE, 5)
    expected = scale * 151.2 * (0.5 * d(5) - 0.5 * (5.0 / 15.0) * d(15))
    assert weight == pytest.approx(expected, rel=1e-12)


# ------------------------------------------------------------------ A1, the fixed cost
def test_the_fixed_cost_is_paid_by_every_node_that_adds():
    settings = _whole_lives(default_settings())
    tree = _hand_tree()
    plans = _extending()
    K = 1000.0
    scale = 5.0 / one_time.annuity_factor(RATE, 5)
    # The root, node 1 (year 5, half the mass) and node 4, whose set is bigger than node 1's.
    expected = K * scale * (1.0 + 0.5 * (1 + RATE) ** -5 + 0.25 * (1 + RATE) ** -10)
    simulated = _simulated(plans, tree, _with(settings, fixed=K)) - _simulated(plans, tree,
                                                                               settings)
    assert simulated == pytest.approx(expected, rel=1e-10)
    programme = _held(plans, tree, _with(settings, fixed=K)) - _held(plans, tree, settings)
    assert programme == pytest.approx(expected, rel=1e-4)


def test_the_programme_and_the_simulation_charge_the_same_lump_sums():
    settings = default_settings()
    settings.economics.horizon_years = 15
    settings.validate()
    tree = _hand_tree(prices_fall=True)
    plans = _extending()
    both = _with(settings, fixed=750.0, lump=True)
    simulated = _simulated(plans, tree, both) - _simulated(plans, tree, settings)
    programme = _held(plans, tree, both) - _held(plans, tree, settings)
    assert programme == pytest.approx(simulated, abs=1e-4 * _held(plans, tree, settings))
    parts = one_time.plan_cost(plans, tree, both, "mixed")
    assert parts["fixed"] > 0.0 and parts["lump_sum"] > 0.0


# ------------------------------------------------------------------ the small drawn tree
@pytest.fixture(scope="module")
def small():
    from microgrid_expansion.run import _NodeInstance
    from microgrid_expansion.scenarios import sample_scenario_paths, space_from_settings
    from microgrid_expansion.timedomain import reduce_to_rep_days
    from microgrid_expansion.tree import build_tree

    settings = default_settings()
    cfg = ModelConfig(**SMALL)
    cfg.validate()
    tree = build_tree(sample_scenario_paths(cfg, space_from_settings(settings), settings),
                      cfg)
    rep = {n: reduce_to_rep_days(_NodeInstance(tree.node_data[n], settings), cfg.n_rep_days)
           for n in tree.nodes}
    return settings, cfg, tree, rep


def test_a_large_fixed_cost_stops_the_programme_extending(small):
    from microgrid_expansion.exact.first_stage_value import extensions
    from microgrid_expansion.model import build_model
    from microgrid_expansion.post import extract_solution
    from microgrid_expansion.solve import solve_tree

    settings, cfg, tree, rep = small
    found = {}
    for K in (0.0, 1.0e6):
        priced = _with(settings, fixed=K)
        programme = build_model(tree, rep, cfg, architecture="mixed", settings=priced)
        solve_tree(programme, priced, cfg)
        one_time.assert_bounds_slack(programme)
        found[K] = extensions(extract_solution(programme, cfg, priced), tree)
    assert found[1.0e6]["extending_nodes"] == 0
    assert found[1.0e6]["extending_nodes"] <= found[0.0]["extending_nodes"]


def test_the_regime_revealed_at_year_ten_ties_the_first_milestone(small):
    from microgrid_expansion.exact.tree_value import cost_tree

    settings, cfg, tree, rep = small
    assert one_time.reveal_ties(tree, cfg, None) == []
    assert one_time.reveal_ties(tree, cfg, 5) == []
    with pytest.raises(NotImplementedError):
        one_time.reveal_ties(tree, cfg, 15)
    ties = one_time.reveal_ties(tree, cfg, 10)
    assert len(ties) == 1
    group = ties[0]
    assert len(group) == len(tree.children[min(tree.nodes)])
    assert {tree.stage[n] for n in group} == {1}
    outcome = cost_tree(tree, rep, cfg, settings, verbose=False, tied=ties)
    for oracle in ("programme", "automaton"):
        plans = outcome["plans"][oracle]
        first = plans[group[0]]
        for n in group[1:]:
            for part in ("pv_kw", "pv_ac_kw", "battery_kwh", "inverter_kw", "generator_kw"):
                assert getattr(plans[n], part) == pytest.approx(getattr(first, part))
