"""Each node's representative days are charged at that node's own weights.

The formulation weights day ``t`` of node ``n`` by ``W_{n,t}``, the number of days of the
node's own year its cluster holds. The programme once charged every node's days at the
weights of the root's days (point 36 in section 14 of
``docs/design/progressive_connection_and_persistence.md``): a node's days of highest demand,
the medoids of its smallest clusters, then stood for as many days as an average day of the
root's. On a tree whose three nodes weight their days very differently, this holds:

* the programme's objective at a plan held at every node is the sum, node by node, of what
  each node costs alone at its own weights, and not at the root's;
* where nothing is shed, the energy the programme serves at a node is that node's demand at
  its own weights;
* on a one-node tree the node's own weights are the first node's, so the objective is the
  one the programme gave before the correction, while on the three-node tree it is not;
* the coordinates carry every node's own weights, and a tree whose nodes were reduced to
  different numbers of days is refused rather than read on the first node's.

The tree is assembled by hand, so nothing here depends on a pool or on the defaults' tree.
"""
from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import numpy as np
import pytest

from microgrid_expansion.config import ModelConfig
from microgrid_expansion.exact import seed_spread
from microgrid_expansion.model import build as model_build
from microgrid_expansion.model import build_model
from microgrid_expansion.model.coords import build_coords
from microgrid_expansion.settings import default_settings
from microgrid_expansion.solve import solve
from microgrid_expansion.timedomain.rep_days import RepDays
from microgrid_expansion.tree.tree_model import NodeData, ScenarioTree

HOURS = np.arange(24)
#: A village's day, kW: a base load and an evening peak at 19 h, large enough against the
#: plan below that the set runs and the operation weighs beside the capital.
SHAPE = 3.0 * (1.0 + 1.5 * np.exp(-0.5 * ((HOURS - 19) / 2.0) ** 2))
#: The array's day, kW per kWp, from 6 h to 18 h.
SUN = np.clip(np.sin(np.pi * (HOURS - 6) / 12.0), 0.0, None)

COSTS = {"capex_pv": 650.0, "capex_batt": 280.0, "capex_inv": 300.0, "capex_ge": 450.0,
         "capex_conv_ac": 120.0, "fuel_price": 1.1}

#: Per node: the days' weights, their demand against ``SHAPE`` and their sun against
#: ``SUN``. The heaviest day of one node is the lightest of another, as the clusters of
#: a year that grows and a year that does not.
DAYS = {
    0: ((200.0, 100.0, 65.0), (0.8, 1.0, 1.6), (1.0, 0.6, 0.3)),
    1: ((40.0, 120.0, 205.0), (1.0, 1.3, 2.2), (1.0, 0.7, 0.4)),
    2: ((330.0, 30.0, 5.0), (0.9, 1.2, 2.0), (0.9, 0.5, 0.2)),
}


def _days(weights, scale, sun) -> RepDays:
    k = len(weights)
    return RepDays(weight=np.asarray(weights, dtype=float),
                   demand=np.vstack([s * SHAPE for s in scale]),
                   specific_yield=np.vstack([c * SUN for c in sun]),
                   t_amb_c=np.full((k, 24), 25.0), usable_fraction=np.ones((k, 24)),
                   self_discharge=np.full((k, 24), 1e-4), medoid_days=np.arange(k),
                   labels=np.zeros(int(sum(weights)), dtype=int))


def _node() -> NodeData:
    year = np.zeros(8760)
    return NodeData(demand=year, pv_unit=year, t_amb=year, costs=dict(COSTS),
                    resource="ssp2", policy=0.0)


def _tree(nodes=(0, 1, 2)) -> tuple[ScenarioTree, dict[int, RepDays]]:
    nodes = list(nodes)
    if nodes == [0]:
        tree = ScenarioTree(nodes=[0], stage={0: 0}, parent={0: None}, children={0: []},
                            prob={0: 1.0}, disc={0: 1.0}, n_years={0: 1}, leaves=[0],
                            node_data={0: _node()}, tree_mode="fan")
    else:
        tree = ScenarioTree(nodes=nodes, stage={0: 0, 1: 1, 2: 1},
                            parent={0: None, 1: 0, 2: 0}, children={0: [1, 2], 1: [], 2: []},
                            prob={0: 1.0, 1: 0.6, 2: 0.4}, disc={0: 1.0, 1: 0.62, 2: 0.62},
                            n_years={0: 5, 1: 15, 2: 15}, leaves=[1, 2],
                            node_data={n: _node() for n in nodes}, tree_mode="fan")
    return tree, {n: _days(*DAYS[n]) for n in nodes}


def _plant(pv, pv_ac, battery, inverter, generator) -> SimpleNamespace:
    return SimpleNamespace(pv_kw=pv, pv_ac_kw=pv_ac, battery_kwh=battery,
                           inverter_kw=inverter, generator_kw=generator)


#: A plan on the lattice: the root's plant, extended on node 1 and held on node 2.
PLANS = {0: _plant(6.0, 2.0, 20.0, 5.0, 8.0), 1: _plant(9.0, 3.0, 30.0, 7.5, 8.0),
         2: _plant(6.0, 2.0, 20.0, 5.0, 8.0)}


@pytest.fixture(scope="module")
def settings():
    return default_settings()


@pytest.fixture(scope="module")
def cfg(settings):
    return ModelConfig(site="Samionta", n_rep_days=3, stage_years=(0, 5), branching=(1, 2),
                       seed=0, solver=settings.solver.name,
                       horizon_years=settings.economics.horizon_years,
                       discount_rate=settings.economics.discount_rate)


def _architecture(settings) -> str:
    return settings.coupling.architectures()[0]


def _node_by_node(tree, rep, cfg, settings, weights_of) -> float:
    total = 0.0
    for node in tree.nodes:
        data = {"node_data": tree.node_data[node], "discount_rate": tree.discount_rate}
        days = dataclasses.replace(rep[node], weight=np.asarray(weights_of(node)))
        value, rounded = seed_spread.node_cost(PLANS[node], data, days, cfg, settings,
                                               _architecture(settings))
        assert not rounded, "the plan stands on the lattice and needs no rounding"
        total += float(tree.prob[node]) * float(tree.disc[node]) * float(tree.n_years[node]) \
            * value
    return total


def test_the_held_tree_costs_each_node_at_its_own_weights(cfg, settings) -> None:
    tree, rep = _tree()
    held = seed_spread.held_cost(PLANS, tree, rep, cfg, settings, _architecture(settings))
    own = _node_by_node(tree, rep, cfg, settings, lambda n: rep[n].weight)
    root = _node_by_node(tree, rep, cfg, settings, lambda n: rep[0].weight)
    assert held["expected_usd"] == pytest.approx(own, rel=1e-6), (
        "the programme's objective at a plan held at every node is not the sum of what each "
        "node costs alone at its own weights")
    assert abs(root - own) > 0.01 * own, (
        "the nodes' own weights and the root's give nearly the same cost, so this tree "
        "cannot tell them apart")


def test_where_nothing_is_shed_a_node_serves_its_own_weighted_demand(cfg) -> None:
    settings = default_settings()
    # Shedding priced far above the dearest kilowatt-hour the set can make, so the optimum
    # serves every hour and the served energy is the demand the programme counts.
    settings.economics.value_of_lost_load_usd_kwh = 50.0
    # The customers' demand alone: the inverters' own draw, on by default since session 4
    # quattuordecies, is a load beside it that this test does not count.
    settings.coupling.inverter_self_consumption_kw_per_kw = 0.0
    tree, rep = _tree()
    programme = build_model(tree, rep, cfg, architecture=_architecture(settings),
                            settings=settings)
    solved = solve(programme, settings, solver=cfg.solver)
    assert np.isfinite(solved.objective)
    v, c = programme.variables, programme.coords
    for node in tree.nodes:
        weight = c.hour_weight.sel(node=node, drop=True)
        served = sum(float((v[flow].solution.sel(node=node, drop=True) * weight).sum())
                     for flow in ("pv_load", "ac_load", "gen_load", "p_dis", "grid_load"))
        unserved = float((v["unserved"].solution.sel(node=node, drop=True) * weight).sum())
        own = float((rep[node].demand.sum(axis=1) * rep[node].weight).sum())
        at_root = float((rep[node].demand.sum(axis=1) * rep[0].weight).sum())
        assert unserved == pytest.approx(0.0, abs=1e-6 * own)
        assert served == pytest.approx(own, rel=1e-6), (
            f"node {node} serves {served:.1f} kWh where its days at its own weights hold "
            f"{own:.1f}")
        if node != 0:
            assert abs(at_root - own) > 0.05 * own


def _first_node_weights(build):
    """The coordinates as the programme built them before the correction."""
    def built(tree, rep, cfg):
        c = build(tree, rep, cfg)
        first = c.hour_weight.sel(node=int(c.node[0])).values
        return dataclasses.replace(c, hour_weight=c.hour_weight.copy(
            data=np.broadcast_to(first, c.hour_weight.shape).copy()))
    return built


def _held_objective(tree, rep, cfg, settings) -> float:
    plans = {n: PLANS[n] for n in tree.nodes}
    return seed_spread.held_cost(plans, tree, rep, cfg, settings,
                                 _architecture(settings))["expected_usd"]


def test_a_one_node_tree_costs_what_it_cost_before(cfg, settings, monkeypatch) -> None:
    single, single_rep = _tree(nodes=(0,))
    tree, rep = _tree()
    now = {"single": _held_objective(single, single_rep, cfg, settings),
           "tree": _held_objective(tree, rep, cfg, settings)}
    monkeypatch.setattr(model_build, "build_coords", _first_node_weights(build_coords))
    before = {"single": _held_objective(single, single_rep, cfg, settings),
              "tree": _held_objective(tree, rep, cfg, settings)}
    assert now["single"] == pytest.approx(before["single"], rel=1e-9), (
        "a one-node tree has only its own weights, and its objective moved")
    assert abs(now["tree"] - before["tree"]) > 0.01 * now["tree"], (
        "on a tree whose nodes weight their days differently the correction should move the "
        "objective")


def test_the_coordinates_carry_each_node_s_own_weights(cfg) -> None:
    tree, rep = _tree()
    c = build_coords(tree, rep, cfg)
    assert c.hour_weight.dims == ("node", "step")
    for node in tree.nodes:
        assert np.array_equal(c.hour_weight.sel(node=node).values,
                              np.repeat(rep[node].weight, 24))
    rep[2] = _days((300.0, 65.0), (1.0, 1.5), (1.0, 0.5))
    with pytest.raises(ValueError, match="same number of representative days"):
        build_coords(tree, rep, cfg)
