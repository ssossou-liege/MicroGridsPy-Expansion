"""A plan is read after a solve only once the solve says it closed.

linopy reports the status ``ok`` for a mixed-integer solve stopped on its time limit as for
one closed to its tolerance, so reading the status alone, as every caller once did, handed
the descent whatever incumbent the solver stood on when the clock ran out: a 49-node
programme stopped at 3 600 s with an incumbent ten times its bound would have started the
descent from a plan of 651 324 $ (section 14 of the design, point 39). What this holds:

* the driver says why a solve stopped and what gap it reached, beside the status, and does
  so for the limits linopy mistranslates;
* a solve stopped before its first incumbent bounds nothing it has not proven: its bound is
  its dual bound, never the infinity of an infeasible box;
* a plan whose solve stopped above its declared tolerance is refused as the descent's start
  unless the caller says otherwise, by ``run``, the tree costing behind ``tree_value`` and
  ``seed_spread``, and the first-stage search; the bound is kept, and the summary records
  the solve either way.
"""
from __future__ import annotations

import json
from dataclasses import replace

import numpy as np
import pytest

from microgrid_expansion.config import ModelConfig
from microgrid_expansion.solve import Solution, StoppedSolve, solve


class _Programme:
    """The driver solves anything that carries a linopy model under ``model``."""

    def __init__(self, model):
        self.model = model


def _knapsack(n: int = 300, rows: int = 40, seed: int = 3):
    """A multi-dimensional knapsack hard enough not to close at its first incumbent."""
    import linopy
    import xarray as xr

    rng = np.random.default_rng(seed)
    model = linopy.Model()
    items = np.arange(n)
    x = model.add_variables(binary=True, coords=[items], name="x")
    weights = rng.integers(10, 100, (rows, n))
    values = rng.integers(10, 100, n)
    for r in range(rows):
        model.add_constraints((xr.DataArray(weights[r], coords=[items]) * x).sum()
                              <= weights[r].sum() / 3, name=f"c{r}")
    model.add_objective(-(xr.DataArray(values, coords=[items]) * x).sum())
    return _Programme(model)


# ------------------------------------------------------------------ the driver
def test_the_status_alone_does_not_say_a_solve_stopped() -> None:
    """Stopped at its first improving plan, the solve still reports ``ok``."""
    solved = solve(_knapsack(), solver="highs", mip_max_improving_sols=1)
    assert "ok" in solved.status, "the premise: linopy calls a stopped solve ok"
    assert solved.stopped and solved.termination == "terminated_by_limit"
    assert solved.has_plan and solved.mip_gap > solved.declared_tolerance
    assert solved.above_tolerance
    assert solved.record()["above_tolerance"] is True


def test_gurobi_s_own_code_is_read_where_linopy_calls_a_limit_optimal() -> None:
    """linopy files Gurobi's solution limit under ``optimal``; the driver does not."""
    pytest.importorskip("gurobipy")
    try:
        solved = solve(_knapsack(), solver="gurobi", SolutionLimit=1)
    except Exception as exc:                               # noqa: BLE001 - no licence here
        pytest.skip(f"gurobi cannot solve here: {exc}")
    assert solved.termination == "terminated_by_limit"
    assert solved.above_tolerance, "a solve stopped at its first plan passed as closed"


def test_a_closed_solve_is_within_its_tolerance() -> None:
    solved = solve(_knapsack(n=40, rows=4), solver="highs")
    assert solved.termination == "optimal" and not solved.stopped
    assert not solved.above_tolerance
    assert solved.mip_gap <= solved.declared_tolerance * (1 + 1e-9) + 1e-9
    record = solved.record()
    assert set(record) >= {"status", "termination", "mip_gap", "tolerance", "seconds",
                           "objective_usd", "bound_usd", "above_tolerance"}
    json.dumps(record)                                      # a summary can hold it
    assert solved.refuse_if_stopped() is solved


def test_the_tolerance_recorded_is_the_one_the_solve_was_handed() -> None:
    """A study that passes its own gap is judged against that gap, not the project's."""
    solved = solve(_knapsack(n=40, rows=4), solver="highs", mip_rel_gap=0.05)
    assert solved.tolerance == pytest.approx(0.05)
    within = Solution(status="ok", objective=100.0, seconds=1.0, dual_bound=97.0,
                      termination="time_limit", tolerance=0.05)
    assert not within.above_tolerance, (
        "a solve stopped on its limit just as it reached its tolerance was refused")
    beyond = replace(within, tolerance=1e-4)
    assert beyond.above_tolerance


def test_a_solve_stopped_before_any_plan_discards_nothing() -> None:
    """No incumbent is not infeasibility: the bound is the dual's, or nothing."""
    solved = solve(_knapsack(), solver="highs", time_limit=0.0, presolve="off",
                   mip_heuristic_effort=0.0)
    assert solved.stopped and not solved.has_plan
    assert solved.bound < float("inf"), (
        "a solve that ran out of time before its first plan bounded its box at infinity, "
        "which discards every plant in it")
    assert solved.above_tolerance
    with pytest.raises(StoppedSolve):
        solved.refuse_if_stopped(accept_stopped=True)

    infeasible = Solution(status="warning", objective=float("inf"), seconds=0.1,
                          termination="infeasible")
    assert infeasible.bound == float("inf") and not infeasible.above_tolerance
    assert infeasible.refuse_if_stopped() is infeasible

    unbounded_dual = Solution(status="ok", objective=float("inf"), seconds=0.1,
                              termination="time_limit", dual_bound=42.0)
    assert unbounded_dual.bound == pytest.approx(42.0)


def test_a_stopped_plan_is_refused_unless_accepted_and_its_bound_is_named() -> None:
    stopped = Solution(status="ok", objective=651_324.0, seconds=3600.0,
                       dual_bound=58_398.0, termination="time_limit", tolerance=1e-4,
                       time_limit_s=3600.0)
    with pytest.raises(StoppedSolve) as raised:
        stopped.refuse_if_stopped(what="the 49-node programme")
    assert "58,398" in str(raised.value) and "--accept-stopped-solve" in str(raised.value)
    assert raised.value.solution is stopped
    assert stopped.refuse_if_stopped(accept_stopped=True) is stopped
    assert stopped.bound == pytest.approx(58_398.0)


# ------------------------------------------------------------------ the readers
@pytest.fixture(scope="module")
def tiny():
    """Three nodes and two representative days, as the first-stage tests draw them."""
    from microgrid_expansion.exact.certify import Lattice
    from microgrid_expansion.run import _NodeInstance
    from microgrid_expansion.scenarios import sample_scenario_paths, space_from_settings
    from microgrid_expansion.settings import default_settings
    from microgrid_expansion.timedomain import reduce_to_rep_days
    from microgrid_expansion.tree import build_tree

    cfg = ModelConfig(stage_years=(0, 5), branching=(1, 2), n_mc_paths=20, n_rep_days=2,
                      tree_mode="fan", node_year="first", centre_features=False,
                      maturity_months=12)
    settings = default_settings()
    settings.connection.mode = "census"
    tree = build_tree(sample_scenario_paths(cfg, space_from_settings(settings), settings),
                      cfg)
    rep = {n: reduce_to_rep_days(_NodeInstance(tree.node_data[n], settings), cfg.n_rep_days)
           for n in tree.nodes}
    lattice = Lattice.around(_NodeInstance(tree.node_data[0], settings), settings,
                             architecture="dc")
    return cfg, settings, tree, rep, lattice


def _stopping(real):
    """The real solve, reported as stopped on its time limit at half its objective."""
    def stopped(programme, settings=None, **overrides):
        solved = real(programme, settings, **overrides)
        return replace(solved, dual_bound=0.5 * solved.objective,
                       termination="time_limit")
    return stopped


def test_the_tree_costing_refuses_a_stopped_plan_and_records_an_accepted_one(
        tiny, monkeypatch) -> None:
    """``cost_tree`` stands behind ``tree_value`` and ``seed_spread``."""
    from microgrid_expansion.exact import tree_value

    cfg, settings, tree, rep, _ = tiny
    closed = tree_value.cost_tree(tree, rep, cfg, settings, verbose=False)
    assert closed["programme"]["solve"]["above_tolerance"] is False

    # The tree's programme is solved through ``solve_tree``, which calls the driver's solve.
    from microgrid_expansion.solve import driver as the_driver
    monkeypatch.setattr(the_driver, "solve", _stopping(the_driver.solve))
    with pytest.raises(StoppedSolve):
        tree_value.cost_tree(tree, rep, cfg, settings, verbose=False)
    accepted = tree_value.cost_tree(tree, rep, cfg, settings, verbose=False,
                                    accept_stopped=True)
    record = accepted["programme"]["solve"]
    assert record["above_tolerance"] is True and record["termination"] == "time_limit"
    assert accepted["programme"]["bound_usd"] == pytest.approx(
        0.5 * accepted["programme"]["expected_usd"])


def test_a_seed_study_records_the_part_it_refused(tiny, monkeypatch) -> None:
    from microgrid_expansion.exact import seed_spread

    cfg, settings, tree, rep, _ = tiny
    stopped = Solution(status="ok", objective=2.0, seconds=1.0, dual_bound=1.0,
                       termination="time_limit")

    def refuse(*args, **kwargs):
        raise StoppedSolve(stopped, "the programme")

    monkeypatch.setattr(seed_spread, "draw", lambda *a, **k: (tree, rep, 0.0))
    monkeypatch.setattr(seed_spread, "cost_tree", refuse)
    store: dict = {}
    with pytest.raises(StoppedSolve):
        seed_spread.study("Samionta", 0, False, cfg, settings,
                          record=lambda key, value: store.__setitem__(key, value))
    assert store["refused_free"]["above_tolerance"] is True
    assert store["refused_free"]["bound_usd"] == pytest.approx(1.0)


def test_run_records_the_solve_and_writes_nothing_it_refused(tmp_path, monkeypatch) -> None:
    from microgrid_expansion import run as pipeline
    from microgrid_expansion.settings import default_settings

    cfg = ModelConfig(stage_years=(0, 5), branching=(1, 2), n_mc_paths=20, n_rep_days=2,
                      tree_mode="fan", node_year="first", centre_features=False,
                      maturity_months=12)
    settings = default_settings()
    settings.connection.mode = "census"
    written = pipeline.run(cfg, out_dir=tmp_path / "closed", verbose=False,
                           settings=settings)
    expected = written["expected"]
    assert expected["programme_solve"]["above_tolerance"] is False
    assert expected["programme_bound_usd"] <= expected["expected_optimal_cost_usd"] + 1e-6
    stored = json.loads((tmp_path / "closed" / "summary_tree_samionta.json").read_text())
    assert stored["expected"]["programme_solve"]["termination"] == "optimal"

    from microgrid_expansion.solve import driver as the_driver
    monkeypatch.setattr(the_driver, "solve", _stopping(the_driver.solve))
    with pytest.raises(StoppedSolve):
        pipeline.run(cfg, out_dir=tmp_path / "stopped", verbose=False, settings=settings)
    assert not (tmp_path / "stopped").exists(), "a refused plan was written as a result"


def test_a_single_plant_whose_solve_stopped_is_carried_open_not_descended(
        tiny, monkeypatch) -> None:
    """The first stage keeps the bound of a stopped box and does not descend from its plan."""
    from microgrid_expansion.exact import first_stage
    from microgrid_expansion.solve import driver as the_driver

    cfg, settings, tree, rep, lattice = tiny
    # One plant of the lattice, as the whole box: the first box popped is a single plant.
    one = first_stage.RootBox(n_pv=(8, 8), n_batt=(2, 2), n_inv=(2, 2), n_pv_ac=(0, 0),
                              generator_ratings=(float(min(lattice.generator_ratings)),))
    monkeypatch.setattr(first_stage.RootBox, "around",
                        classmethod(lambda cls, lattice, by_field=False: one))
    monkeypatch.setattr(the_driver, "solve", _stopping(the_driver.solve))
    import microgrid_expansion.solve as package
    monkeypatch.setattr(package, "solve", the_driver.solve)

    nothing = {"pv_kw": 0.0, "pv_ac_kw": 0.0, "battery_kwh": 0.0, "inverter_kw": 0.0,
               "generator_kw": 0.0}
    carried = first_stage.certify_first_stage(tree, rep, cfg, {}, 1e12, architecture="dc",
                                              settings=settings, max_programmes=2,
                                              verbose=False, incumbent_root=nothing)
    assert carried.descents == 0, "a stopped solve's plan was handed to the descent"
    assert carried.unresolved == 1 and not carried.proven
    box = carried.boxes[0]
    assert box["refused_as_start"] and box["solve"]["above_tolerance"]
    assert carried.lower_bound == pytest.approx(box["programme"])

    accepted = first_stage.certify_first_stage(tree, rep, cfg, {}, 1e12, architecture="dc",
                                               settings=settings, max_programmes=2,
                                               verbose=False, incumbent_root=nothing,
                                               accept_stopped=True)
    assert accepted.descents == 1


def test_the_relaxation_of_one_year_says_how_it_stopped() -> None:
    """The perfect pilot's plant of a certificate is a plan read after a solve too."""
    from microgrid_expansion.exact.certify import Lattice, _best_cost_optimal, oracle_parts
    from microgrid_expansion.instances import SiteYear
    from microgrid_expansion.settings import default_settings

    settings = default_settings()
    hours = np.arange(24 * 4)
    sun = np.clip(np.sin((hours % 24 - 6) / 12 * np.pi), 0.0, None) * 0.8
    year = SiteYear(site="test", year=2026, demand_kw=np.full(hours.size, 3.0),
                    specific_yield=sun, t_amb_c=np.full(hours.size, 27.0),
                    usable_fraction=np.ones(hours.size),
                    self_discharge=np.zeros(hours.size), trajectory="central",
                    maturity_months=48, seed=0)
    lattice = Lattice(pv_unit_kw=0.5, batt_unit_kwh=5.0, inv_unit_kw=2.5,
                      generator_ratings=(8.0,), n_pv=(0, 20), n_batt=(0, 6), n_inv=(1, 4),
                      architecture="mixed")
    economics, battery, generator, _, annualised = oracle_parts(settings, "mixed")
    design, value, bound, record = _best_cost_optimal(year, lattice, None, economics,
                                                      battery, generator, annualised,
                                                      solver="highs")
    assert np.isfinite(value) and design is not None
    # The price is measured against the dual bound, never above the best solution
    # (session 4 quattuordecies, part F).
    assert bound <= value + 1e-9 and record["dual_bound_usd_yr"] == bound
    assert record["termination"] == "optimal" and record["above_tolerance"] is False
    assert record["mip_gap"] is None or record["mip_gap"] <= 1e-4 + 1e-9
