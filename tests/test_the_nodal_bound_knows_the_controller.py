"""The nodal relaxation under the controller, and the root box it is asked about.

The first-stage search bounds a box of year-0 plants by the programme, an information
relaxation that stays the price of the controller below every cost it bounds. The nodal
relaxation is the other bound a tree offers: relax the accumulation of capacity below the
root, keep only the box's lower corner as a floor, and every node becomes a year certified
under the controller. These tests hold its three conditions -- each node's term is the
tree's own, every term is certified rather than found, nothing but capacity passes between
nodes -- and the two properties asked of it: it never exceeds the controller's cost of a
plan rooted in the box, and without active accumulation it is the sum of the nodes' optima.
"""
from __future__ import annotations

import itertools

import numpy as np
import pytest

from microgrid_expansion.exact.nodal_bound import (
    Units, build_nodal_bound, candidate_plants, floor_and_capital, fuel_slope,
    night_energies, node_cost, node_year, thresholds_from_plan)
from microgrid_expansion.exact.simulator import BatteryModel, Capacities, Controller
from microgrid_expansion.settings import default_settings
from microgrid_expansion.tree import build_tree
from test_persistent_tree import _ensemble, _persistent


def _coarse_settings():
    """Modules four to ten times their real size, so that a year's grid is a few hundred plants."""
    settings = default_settings()
    settings.photovoltaic.unit_kw = 2.0
    settings.battery.unit_kwh = 20.0
    settings.inverter.unit_kw = 5.0
    return settings


@pytest.fixture(scope="module")
def small():
    from microgrid_expansion.exact.tree_certify import certify_tree
    from microgrid_expansion.model import build_model
    from microgrid_expansion.post import extract_solution
    from microgrid_expansion.run import _NodeInstance
    from microgrid_expansion.solve import solve
    from microgrid_expansion.timedomain import reduce_to_rep_days

    settings = _coarse_settings()
    # The programme counts its modules from the configuration: the same coarse ones, or its
    # plans would fall between the points of the grid the bound is computed on.
    cfg = _persistent(stage_years=(0, 5), pv_unit_kw=2.0, batt_unit_kwh=20.0,
                      inv_unit_kw=5.0)
    tree = build_tree(_ensemble(n=30, stage_years=(0, 5), connections=("census",),
                                costs=("central",)), cfg)
    rep = {n: reduce_to_rep_days(_NodeInstance(tree.node_data[n], settings), 2)
           for n in tree.nodes}
    programme = build_model(tree, rep, cfg, architecture="mixed", settings=settings)
    solved = solve(programme, settings, solver=cfg.solver)
    plan = certify_tree(extract_solution(programme, cfg, settings), tree, rep, solved.bound,
                        architecture="mixed", settings=settings, max_rounds=3,
                        scales=(2, 1), verbose=False, workers=4)
    nodal = build_nodal_bound(tree, settings, "mixed",
                              thresholds_from_plan(tree, plan.traces, 0.05),
                              workers=4, verbose=False, cfg=cfg)
    return cfg, settings, tree, rep, plan, nodal


def _controller(settings):
    return Controller(reserve_multiplier=settings.controller.reserve_multiplier,
                      lookahead_hours=settings.controller.lookahead_hours,
                      generator_setpoint=settings.controller.generator_setpoint)


def _derived(t, b, i, g, units: Units) -> Capacities:
    field, inverter = t * units.pv_kw, i * units.inv_kw
    dc = min(field, units.ratio_dc * inverter)
    return Capacities(pv_kw=dc, battery_kwh=b * units.batt_kwh, inverter_kw=inverter,
                      generator_kw=units.ratings[g], pv_ac_kw=field - dc,
                      architecture="mixed")


# ------------------------------------------------------------------ the node's own floor
def test_a_dark_run_is_summed_across_the_turn_of_the_year() -> None:
    pv = np.array([0, 1, 1, 0, 0, 1, 0, 0], dtype=float)
    demand = np.arange(1, 9, dtype=float)
    # Runs: hours 3-4 (4 + 5) and hours 6, 7, 0 joined across the turn (7 + 8 + 1).
    assert sorted(night_energies(demand, pv)) == [9.0, 16.0]


def test_no_output_of_a_set_burns_less_than_its_slope() -> None:
    from microgrid_expansion.exact.simulator import GeneratorModel

    settings = default_settings()
    for spec in settings.generators:
        price = settings.economics.diesel_price_usd_l
        slope = fuel_slope(spec, price)
        model = GeneratorModel.from_spec(spec, price)
        output = np.linspace(0.001, 1.0, 2000) * spec.rating_kw
        assert np.all(model.fuel_litres(output, spec.rating_kw) >= slope * output - 1e-12)


def test_capital_and_floor_never_exceed_what_the_controller_charges(small) -> None:
    _, settings, tree, _, _, _ = small
    units, battery = Units.of(settings), BatteryModel.from_spec(settings.battery)
    controller = _controller(settings)
    rng = np.random.default_rng(3)
    for node in [n for n in tree.nodes if tree.operates(n)][:3]:
        year = node_year(tree, node, settings, "mixed")
        for _ in range(25):
            t, b, i, g = (int(rng.integers(0, 40)), int(rng.integers(0, 12)),
                          int(rng.integers(1, 12)), int(rng.integers(0, 3)))
            if t * units.pv_kw > (units.ratio_dc + units.ratio_ac) * i * units.inv_kw:
                continue
            capital, floor = floor_and_capital(year, np.array([t]), np.array([b]),
                                               np.array([i]), np.array([g]), units, battery)
            cost = node_cost(tree.node_data[node], _derived(t, b, i, g, units), settings,
                             "mixed", controller)
            assert capital[0] + floor[0] <= cost + 1e-6


def test_every_plant_left_out_costs_at_least_the_threshold(small) -> None:
    """The threshold bounds every plant not simulated, inside the grid and beyond it."""
    _, settings, tree, _, _, nodal = small
    units, battery = Units.of(settings), BatteryModel.from_spec(settings.battery)
    term = nodal.terms[0]
    year = node_year(tree, term.node, settings, "mixed")
    kept, _ = candidate_plants(year, term.threshold, units, battery)
    kept = {tuple(row) for row in kept.tolist()}
    for t, b, i, g in itertools.product(range(0, 80, 3), range(0, 30, 2), range(0, 40, 3),
                                        range(3)):
        if (t, b, i, g) in kept:
            continue
        if t * units.pv_kw > (units.ratio_dc + units.ratio_ac) * i * units.inv_kw:
            continue
        capital, floor = floor_and_capital(year, np.array([t]), np.array([b]),
                                           np.array([i]), np.array([g]), units, battery)
        assert capital[0] + floor[0] >= term.threshold - 1e-9


# ------------------------------------------------------------------ the three conditions
def test_a_node_is_charged_exactly_its_term_of_the_objective(small) -> None:
    """The subproblem is the tree's own term, through the tree's own oracle."""
    from microgrid_expansion.exact.tree_oracle import evaluate_plan

    _, settings, tree, rep, plan, _ = small
    total, traces = evaluate_plan(plan.plans, tree, rep, "mixed", settings)
    controller = _controller(settings)
    rebuilt = 0.0
    for node in tree.nodes:
        if not tree.operates(node):
            continue
        cost = node_cost(tree.node_data[node], plan.plans[node], settings, "mixed",
                         controller)
        assert cost == pytest.approx(traces[node]["annual_cost_usd"], rel=1e-12)
        rebuilt += tree.prob[node] * tree.disc[node] * tree.n_years[node] * cost
    assert rebuilt == pytest.approx(total, rel=1e-12)


def test_nothing_but_capacity_passes_from_a_node_to_its_children(small) -> None:
    """Change a parent's plant and its child's cost does not move."""
    from dataclasses import replace

    from microgrid_expansion.exact.tree_oracle import evaluate_plan

    _, settings, tree, rep, plan, _ = small
    _, before = evaluate_plan(plan.plans, tree, rep, "mixed", settings)
    child = next(n for n in tree.nodes if tree.stage[n] == 1)
    parent = tree.parent[child]
    altered = dict(plan.plans)
    altered[parent] = replace(altered[parent], battery_kwh=altered[parent].battery_kwh + 20.0)
    _, after = evaluate_plan(altered, tree, rep, "mixed", settings)
    assert after[child]["annual_cost_usd"] == before[child]["annual_cost_usd"]


# ------------------------------------------------------------------ the two properties
def _monotone_plans(tree, units, root_box, rng, count):
    """Random plans on the split lattice, accumulating along every path, rooted in a box."""
    root = min(tree.nodes)
    for _ in range(count):
        t = int(rng.integers(root_box.field_range[0], root_box.field_range[1] + 1))
        b = int(rng.integers(root_box.n_batt[0], root_box.n_batt[1] + 1))
        i = int(rng.integers(root_box.n_inv[0], root_box.n_inv[1] + 1))
        g = units.ratings.index(float(rng.choice(root_box.generator_ratings)))
        i = max(i, int(np.ceil(t * units.pv_kw / ((units.ratio_dc + units.ratio_ac)
                                                  * units.inv_kw))))
        coords = {root: (t, b, i, g)}
        for node in tree.nodes:
            if node == root:
                continue
            pt, pb, pi, pg = coords[tree.parent[node]]
            if tree.invests_at(node):
                nt = pt + int(rng.integers(0, 6))
                ni = max(pi + int(rng.integers(0, 3)),
                         int(np.ceil(nt * units.pv_kw / ((units.ratio_dc + units.ratio_ac)
                                                         * units.inv_kw))))
                coords[node] = (nt, pb + int(rng.integers(0, 3)), ni,
                                min(pg + int(rng.integers(0, 2)), len(units.ratings) - 1))
            else:
                coords[node] = (pt, pb, pi, pg)
        yield {n: _derived(*c, units) for n, c in coords.items()}


def test_the_bound_never_exceeds_the_cost_of_a_plan_rooted_in_the_box(small) -> None:
    from microgrid_expansion.exact.certify import Lattice
    from microgrid_expansion.exact.first_stage import RootBox
    from microgrid_expansion.exact.tree_oracle import evaluate_plan
    from microgrid_expansion.run import _NodeInstance

    _, settings, tree, rep, _, nodal = small
    units = Units.of(settings)
    lattice = Lattice.around(_NodeInstance(tree.node_data[0], settings), settings,
                             architecture="mixed")
    whole = RootBox.around(lattice, by_field=True)
    boxes = [whole, *whole.split()]
    boxes += [*boxes[1].split(), *boxes[2].split()]
    rng = np.random.default_rng(11)
    for box in boxes:
        bound = nodal.of(box)
        for plans in _monotone_plans(tree, units, box, rng, 12):
            cost, _ = evaluate_plan(plans, tree, rep, "mixed", settings)
            assert bound <= cost + 1e-6, (box, bound, cost)


def test_without_active_accumulation_the_bound_is_the_sum_of_node_optima(small) -> None:
    """Over the whole lattice no floor binds: each node is at its own certified optimum.

    And where those optima happen to accumulate along every path, the plan they make is
    feasible and costs exactly the bound: the relaxation lost nothing.
    """
    from microgrid_expansion.exact.certify import Lattice
    from microgrid_expansion.exact.first_stage import RootBox
    from microgrid_expansion.exact.tree_oracle import evaluate_plan
    from microgrid_expansion.run import _NodeInstance

    _, settings, tree, rep, _, nodal = small
    units = Units.of(settings)
    lattice = Lattice.around(_NodeInstance(tree.node_data[0], settings), settings,
                             architecture="mixed")
    whole = RootBox.around(lattice, by_field=True)
    sum_of_optima = (min(float(nodal.root.values.min()), nodal.root.ceiling)
                     + sum(t.weight * min(float(t.values.min()), t.threshold)
                           for t in nodal.terms))
    assert nodal.of(whole) == pytest.approx(sum_of_optima, rel=1e-12)

    root = min(tree.nodes)
    at = {root: tuple(nodal.root.coords[int(np.argmin(nodal.root.values))])}
    at.update({n: at[root] for n in nodal.root.nodes})
    at.update({t.node: tuple(t.coords[0]) for t in nodal.terms})
    accumulates = all(np.all(np.asarray(at[n]) >= np.asarray(at[tree.parent[n]]))
                      for n in tree.nodes if tree.parent[n] is not None)
    assert accumulates, "the optima of this instance do not accumulate; choose another"
    cost, _ = evaluate_plan({n: _derived(*c, units) for n, c in at.items()}, tree, rep,
                            "mixed", settings)
    assert cost == pytest.approx(nodal.of(whole), rel=1e-9)


# ------------------------------------------------------------------ the root box
def test_the_whole_box_holds_plants_with_array_on_the_load_bus() -> None:
    """Over the whole field the box confines nothing, so the programme over it is the free one.

    Read as the battery's bus alone, the whole box confined the root to an empty load's
    bus, and its programme could only be dearer than the free one.
    """
    from microgrid_expansion.config import ModelConfig
    from microgrid_expansion.exact.certify import Lattice
    from microgrid_expansion.exact.first_stage import RootBox
    from microgrid_expansion.model import build_model
    from microgrid_expansion.run import _NodeInstance
    from microgrid_expansion.scenarios import sample_scenario_paths, space_from_settings
    from microgrid_expansion.solve import solve
    from microgrid_expansion.timedomain import reduce_to_rep_days

    cfg = ModelConfig(stage_years=(0, 5), branching=(1, 2), n_mc_paths=20, n_rep_days=2,
                      tree_mode="fan", node_year="first", centre_features=False,
                      maturity_months=12)
    settings = default_settings()
    settings.connection.mode = "census"
    tree = build_tree(sample_scenario_paths(cfg, space_from_settings(settings), settings),
                      cfg)
    rep = {n: reduce_to_rep_days(_NodeInstance(tree.node_data[n], settings), 2)
           for n in tree.nodes}
    lattice = Lattice.around(_NodeInstance(tree.node_data[0], settings), settings,
                             architecture="mixed")
    free = solve(build_model(tree, rep, cfg, architecture="mixed", settings=settings),
                 settings, solver=cfg.solver)
    by_field = solve(build_model(tree, rep, cfg, architecture="mixed", settings=settings,
                                 root_box=RootBox.around(lattice, by_field=True)),
                     settings, solver=cfg.solver)
    battery_bus_only = solve(build_model(tree, rep, cfg, architecture="mixed",
                                         settings=settings,
                                         root_box=RootBox.around(lattice)),
                             settings, solver=cfg.solver)
    assert by_field.objective == pytest.approx(free.objective, rel=1e-4)
    assert battery_bus_only.objective >= free.objective - 1e-6 * free.objective


def test_a_box_over_the_field_splits_into_boxes_over_the_field() -> None:
    from microgrid_expansion.exact.first_stage import RootBox

    box = RootBox(n_pv=(0, 40), n_batt=(0, 5), n_inv=(1, 4), n_pv_ac=(0, 40),
                  generator_ratings=(8.0, 12.0), n_field=(0, 40))
    left, right = box.split()
    assert left.n_field[1] < right.n_field[0]
    assert left.n_points + right.n_points == box.n_points
    for _ in range(40):
        if box.is_singleton:
            break
        box = box.split()[1]
    assert box.is_singleton
    assert box.modules["b_pv"] == (0, box.n_field[1])


def test_a_grid_in_other_modules_than_the_programme_is_refused(small) -> None:
    """Plans counted in finer modules would fall between the points the bound minimises over."""
    cfg, settings, tree, _, plan, _ = small
    from dataclasses import replace

    finer = replace(cfg, pv_unit_kw=0.5)
    with pytest.raises(ValueError, match="nodal grid"):
        build_nodal_bound(tree, settings, "mixed",
                          thresholds_from_plan(tree, plan.traces, 0.05), workers=2,
                          verbose=False, cfg=finer)


def test_the_split_rule_is_checked_against_every_layout(small) -> None:
    """The check lays the field out every admissible way, the certificate's among them."""
    from microgrid_expansion.exact.nodal_bound import check_split_rule

    _, settings, tree, _, _, nodal = small
    report = check_split_rule(tree, nodal, settings, "mixed", per_node=3, workers=2)
    assert report["plants_checked"] > 0
    assert report["layouts_simulated"] >= report["plants_checked"]
    assert report["failures"] == len([e for e in report["examples"]]) or report["failures"] > 10
    assert report["worst_gap_usd_yr"] >= 0.0


def test_priced_accumulation_bounds_no_higher_than_any_plan(small) -> None:
    """Multipliers on the accumulation raise the bound, never above a plan's cost."""
    from microgrid_expansion.exact.certify import Lattice
    from microgrid_expansion.exact.first_stage import RootBox
    from microgrid_expansion.exact.nodal_bound import lagrangian_bound
    from microgrid_expansion.exact.tree_oracle import evaluate_plan
    from microgrid_expansion.run import _NodeInstance

    _, settings, tree, rep, plan, nodal = small
    lattice = Lattice.around(_NodeInstance(tree.node_data[0], settings), settings,
                             architecture="mixed")
    whole = RootBox.around(lattice, by_field=True)
    result = lagrangian_bound(nodal, tree, settings, "mixed", whole, plan.z_rule,
                              iterations=25)
    assert result.zero_multipliers == pytest.approx(nodal.of(whole), rel=1e-9)
    assert result.bound >= result.zero_multipliers - 1e-9
    assert result.bound <= plan.z_rule + 1e-6
    units = Units.of(settings)
    rng = np.random.default_rng(5)
    for plans in _monotone_plans(tree, units, whole, rng, 20):
        cost, _ = evaluate_plan(plans, tree, rep, "mixed", settings)
        assert result.bound <= cost + 1e-6
