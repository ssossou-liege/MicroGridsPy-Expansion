"""The trees reduce their regimes from their definition, the connection first (point 44).

Decided by the author on 26 November 2026 and the default since session 4 quindecies: the 27
regimes are reduced from their definition (``regime_reduction = "definition"``), the
connection weighing most and the two other axes alike (``regime_axis_weights = (3, 1, 1)``),
each branch holding its medoid regime's paths (``regime_branch_paths = "medoid"``). What
this holds:

* the defaults are the decision, and a command that names no weights takes them;
* a small tree drawn by the sampler under the defaults keeps the low, central and high
  connection at the centre of the two other axes, 1/3 each, and its programme and the
  controller run on it (part B2);
* the tree's plan is priced under the controller (B late, persistence) without solving the
  programme again, against the same bound, from the same programme plan (part B3);
* ``run`` and the seed study record that price, and the records are written as JSON;
* ``sampled`` still rebuilds the trees stored before.
"""
from __future__ import annotations

import json
from dataclasses import replace

import numpy as np
import pytest

from microgrid_expansion.config import ModelConfig
from microgrid_expansion.settings import default_settings

#: A tree the sampler draws in a few seconds: two milestones, 200 paths (all 27 regimes
#: occur on seed 0), two representative days.
SMALL = dict(seed=0, stage_years=(0, 5), branching=(1, 2), n_mc_paths=200, n_rep_days=2)


def test_the_defaults_are_the_authors_decision() -> None:
    from microgrid_expansion.exact.seed_spread import configuration, project

    defaults = ModelConfig()
    assert defaults.regime_reduction == "definition"
    assert tuple(defaults.regime_axis_weights) == (3.0, 1.0, 1.0)
    assert defaults.regime_branch_paths == "medoid"
    assert defaults.regime_sampling == "monte_carlo"
    defaults.validate()
    settings = project("Samionta", False)
    # A command that names no weights takes the author's; one that asks for the reduction
    # of the stored trees carries none.
    cfg = configuration("Samionta", 0, settings, "highs", 64, 1000)
    assert cfg.regime_reduction == "definition"
    assert tuple(cfg.regime_axis_weights) == (3.0, 1.0, 1.0)
    old = configuration("Samionta", 0, settings, "highs", 64, 1000,
                        regime_reduction="sampled")
    assert old.regime_reduction == "sampled" and old.regime_axis_weights is None
    # The definition without weights stays refused: the axis is never left to chance.
    with pytest.raises(ValueError, match="author"):
        ModelConfig(regime_axis_weights=None).validate()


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
    paths = sample_scenario_paths(cfg, space_from_settings(settings), settings)
    tree = build_tree(paths, cfg)
    tree.check_probabilities()
    rep = {n: reduce_to_rep_days(_NodeInstance(tree.node_data[n], settings), cfg.n_rep_days)
           for n in tree.nodes}
    programme = build_model(tree, rep, cfg, architecture="mixed", settings=settings)
    solved = solve_tree(programme, settings, cfg)
    plans = extract_solution(programme, cfg, settings)
    return settings, cfg, paths, tree, rep, solved, plans


def _branches(tree) -> list[tuple]:
    root = min(tree.nodes)
    return sorted((tree.node_data[c].connection, tree.node_data[c].trajectory,
                   tree.node_data[c].cost_scenario, round(float(tree.prob[c]), 12))
                  for c in tree.children[root])


def test_a_small_tree_under_the_defaults_keeps_the_three_connections(small) -> None:
    _, _, _, tree, _, _, _ = small
    assert _branches(tree) == sorted([(c, "central", "central", round(1 / 3, 12))
                                      for c in ("low", "central", "high")])
    assert tree.distortion["regime_reduction"] == {
        "by": "definition", "axis_weights": [3.0, 1.0, 1.0], "branch_paths": "medoid"}
    assert [len(b["regimes"]) for b in tree.distortion["regime_branches"]] == [9, 9, 9]
    assert tree.distortion["persistence_violations"] == 0


def test_the_programme_and_the_controller_run_on_it(small) -> None:
    """Part B2: the programme solves, and the descent under the project's strategy prices
    its plan against the programme's dual bound."""
    from microgrid_expansion.exact.tree_certify import certify_tree

    settings, _, _, tree, rep, solved, plans = small
    assert np.isfinite(solved.bound) and solved.bound <= solved.objective + 1e-6
    certificate = certify_tree(plans, tree, rep, solved.bound, architecture="mixed",
                               settings=settings, max_rounds=1, scales=(1,), verbose=False)
    assert np.isfinite(certificate.z_rule)
    assert certificate.z_rule >= solved.bound - 1e-6
    assert certificate.z_rule <= certificate.improved_from + 1e-6


def test_the_plan_is_priced_under_the_controller_without_a_second_solve(small,
                                                                        monkeypatch) -> None:
    """Part B3: the same programme plan and bound, the descent and the simulation alone."""
    import microgrid_expansion.solve as solve_module
    from microgrid_expansion.exact import tree_value
    from microgrid_expansion.exact.certify import CONTROLLER_B, under_controller_b
    from microgrid_expansion.exact.simulator import Controller
    from microgrid_expansion.exact.tree_certify import certify_tree
    from microgrid_expansion.exact.tree_oracle import evaluate_plan

    settings, cfg, _, tree, rep, solved, plans = small
    under = under_controller_b(settings)
    # The copy is the controller of the twelve certificates under B; the project is left.
    assert under.controller.strategy == CONTROLLER_B["strategy"] == "controller_full_power"
    assert (under.controller.start_rule, under.controller.forecast) == ("late",
                                                                        "persistence")
    assert settings.controller.strategy == "inverter_thresholds"
    certificate = certify_tree(plans, tree, rep, solved.bound, architecture="mixed",
                               settings=settings, max_rounds=1, scales=(1,), verbose=False)

    def refuse(*args, **kwargs):
        raise AssertionError("the programme was solved again")
    monkeypatch.setattr(solve_module, "solve_tree", refuse)
    monkeypatch.setattr(solve_module, "solve", refuse)
    record, b_plans = tree_value.price_under(plans, certificate.plans, tree, rep, cfg,
                                             solved.bound, "mixed", under)
    assert record["strategy"] == Controller.from_settings(under.controller).label
    assert record["bound_usd"] == solved.bound
    assert record["expected_usd"] >= solved.bound - 1e-6
    assert record["expected_usd"] <= record["cost_of_programme_plan_usd"] + 1e-6
    again, _ = evaluate_plan(b_plans, tree, rep, "mixed", under)
    assert again == pytest.approx(record["expected_usd"], rel=1e-12)
    held, _ = evaluate_plan(certificate.plans, tree, rep, "mixed", under)
    assert record["cost_of_project_strategy_plan_usd"] == pytest.approx(held, rel=1e-12)
    json.dumps(record)


def test_the_seed_study_records_the_price_under_the_controller(small) -> None:
    from microgrid_expansion.exact import seed_spread
    from microgrid_expansion.exact.certify import CONTROLLER_B_NAME
    from microgrid_expansion.exact.tree_value import cost_tree

    settings, cfg, _, tree, rep, _, _ = small
    outcome = cost_tree(tree, rep, cfg, settings, verbose=False,
                        also_under=seed_spread._also_under(settings, True))
    stored = seed_spread._outcome_json(outcome, tree, cfg, (0.0,) * 5)
    b = stored["under"][CONTROLLER_B_NAME]
    assert b["bound_usd"] == stored["programme"]["bound_usd"]
    assert b["expected_usd"] >= stored["programme"]["bound_usd"] - 1e-6
    assert set(b["plans"]) == {str(n) for n in tree.nodes} and b["milestones"]
    json.dumps(stored)
    # Without the option, nothing more is recorded than before.
    plain = cost_tree(tree, rep, cfg, settings, verbose=False)
    assert "under" not in plain and "under" not in plain["plans"]


def test_run_records_the_price_under_the_controller(tmp_path) -> None:
    from microgrid_expansion.exact.certify import CONTROLLER_B_NAME, under_controller_b
    from microgrid_expansion.run import run

    settings = default_settings()
    cfg = ModelConfig(site=settings.site, **SMALL)
    out = run(cfg, out_dir=tmp_path, verbose=False, settings=settings,
              also_under={CONTROLLER_B_NAME: under_controller_b(settings)})
    expected = json.loads(out["report"].read_text())["expected"]
    b = expected["under"][CONTROLLER_B_NAME]
    bound = expected["programme_bound_usd"]
    assert b["bound_usd"] == pytest.approx(bound)
    assert b["price_of_heuristic_usd"] == pytest.approx(b["expected_usd"] - bound)
    assert expected["price_of_heuristic_usd"] == pytest.approx(
        expected["expected_rule_cost_usd"] - bound)
    # Read against the same denominator as the project's strategy.
    ratio = b["price_of_heuristic_pct"] / max(b["price_of_heuristic_usd"], 1e-9)
    if expected["price_of_heuristic_usd"] > 1e-6:
        assert ratio == pytest.approx(expected["price_of_heuristic_pct"]
                                      / expected["price_of_heuristic_usd"])
    assert expected["strategy"].startswith("inverter_thresholds")


def test_sampled_still_rebuilds_the_stored_trees(small) -> None:
    from microgrid_expansion.tree import build_tree

    _, cfg, paths, _, _, _, _ = small
    sampled = build_tree(paths, replace(cfg, regime_reduction="sampled",
                                        regime_axis_weights=None))
    assert "regime_branches" not in sampled.distortion
    assert "regime_reduction" not in sampled.distortion
