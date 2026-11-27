"""The fan within a regime informs no later draw, and the tree can be read multi-horizon.

Below a persistent root only the climate and the year-to-year variability branch. If every
node of one regime and one milestone hangs the same children below it, the branch taken
says nothing about what follows, and the investment of that regime at that milestone can be
taken once, before the year's climate is known (Kaut et al., 2014). These tests hold the
check, the strategic nodes it implies, and the tied programme and descent built on them.
"""
from __future__ import annotations

import numpy as np
import pytest

from microgrid_expansion.config import ModelConfig
from microgrid_expansion.tree import build_tree
from microgrid_expansion.tree.multi_horizon import (
    fan_report, strategic_groups, tied_members)
from test_persistent_tree import _ensemble


def _config(**fields) -> ModelConfig:
    fields.setdefault("regime_fan", (1, 1, 2, 2))
    # The synthetic ensemble carries no exact regime probability, which the reduction from
    # the definition (the default since session 4 quindecies) reads.
    fields.setdefault("regime_reduction", "sampled")
    return ModelConfig(stage_years=(0, 5, 10, 15), branching=(1, 2, 2, 2),
                       tree_mode="persistent", n_rep_days=2, **fields)


@pytest.fixture(scope="module")
def fanned():
    from microgrid_expansion.run import _NodeInstance
    from microgrid_expansion.settings import default_settings
    from microgrid_expansion.timedomain import reduce_to_rep_days

    settings = default_settings()
    cfg = _config()
    tree = build_tree(_ensemble(n=90, stage_years=(0, 5, 10, 15)), cfg)
    rep = {n: reduce_to_rep_days(_NodeInstance(tree.node_data[n], settings), 2)
           for n in tree.nodes}
    return cfg, settings, tree, rep


def test_every_parent_of_a_regime_and_milestone_hangs_the_same_children(fanned) -> None:
    _, _, tree, _ = fanned
    report = fan_report(tree)
    assert report.independent, report.violations
    regimes = len(tree.children[0])
    # The root, then one strategic node per regime at each milestone after year 0.
    assert report.strategic_nodes == 1 + regimes * 3
    assert len(set(strategic_groups(tree).values())) == regimes * 3


def test_the_check_holds_where_the_grid_may_arrive() -> None:
    """The grid splits the children of an unconnected node; its state is part of the key."""
    tree = build_tree(_ensemble(n=150, stage_years=(0, 5, 10, 15), grid_hazard=0.3),
                      _config())
    assert fan_report(tree).independent


def test_a_child_that_depends_on_its_parent_is_caught(fanned) -> None:
    """A fan whose branch informed the next would not be operational uncertainty."""
    import copy

    _, _, tree, _ = fanned
    altered = copy.deepcopy(tree)
    parents = [n for n in altered.nodes if altered.stage[n] == 2]
    child = altered.children[parents[1]][0]
    data = altered.node_data[child]
    altered.node_data[child] = type(data)(**{**data.__dict__,
                                             "demand": np.asarray(data.demand) * 1.1})
    report = fan_report(altered)
    assert not report.independent
    assert any(v["stage"] == 2 for v in report.violations)


def test_tying_the_fan_can_only_raise_the_programme_and_holds_the_ties(fanned) -> None:
    """A decision taken before the year is known is worth at most one taken after it."""
    from microgrid_expansion.model import build_model
    from microgrid_expansion.post import extract_solution
    from microgrid_expansion.solve import solve

    cfg, settings, tree, rep = fanned
    tied = tied_members(tree)
    assert tied and any(len({tree.parent[n] for n in group}) > 1 for group in tied), \
        "no group ties nodes of different parents, so the test would not test the fan"
    free = solve(build_model(tree, rep, cfg, architecture="dc", settings=settings),
                 settings, solver=cfg.solver)
    programme = build_model(tree, rep, cfg, architecture="dc", settings=settings, tied=tied)
    bound = solve(programme, settings, solver=cfg.solver)
    assert bound.objective >= free.objective - 1e-6 * abs(free.objective)
    plans = extract_solution(programme, cfg, settings)
    for group in tied:
        first = plans[group[0]]
        for other in group[1:]:
            for field in ("pv_kw", "pv_ac_kw", "battery_kwh", "inverter_kw", "generator_kw"):
                assert getattr(plans[other], field) == pytest.approx(getattr(first, field))


def test_nothing_is_tied_by_default(fanned) -> None:
    from microgrid_expansion.model import build_model

    cfg, settings, tree, rep = fanned
    names = build_model(tree, rep, cfg, architecture="dc", settings=settings) \
        .model.constraints
    assert not any(str(name).startswith("tied_") for name in names)


def test_the_tied_descent_moves_a_group_as_one(fanned) -> None:
    from microgrid_expansion.exact.tree_certify import certify_tree
    from microgrid_expansion.model import build_model
    from microgrid_expansion.post import extract_solution
    from microgrid_expansion.solve import solve

    cfg, settings, tree, rep = fanned
    tied = tied_members(tree)
    programme = build_model(tree, rep, cfg, architecture="dc", settings=settings, tied=tied)
    solved = solve(programme, settings, solver=cfg.solver)
    certificate = certify_tree(extract_solution(programme, cfg, settings), tree, rep,
                               solved.bound, architecture="dc", settings=settings,
                               max_rounds=2, scales=(2, 1), verbose=False, tied=tied,
                               workers=2)
    for group in tied:
        first = certificate.plans[group[0]]
        for other in group[1:]:
            assert certificate.plans[other].pv_kw == pytest.approx(first.pv_kw)
            assert certificate.plans[other].battery_kwh == pytest.approx(first.battery_kwh)
            assert certificate.plans[other].generator_kw == pytest.approx(first.generator_kw)
