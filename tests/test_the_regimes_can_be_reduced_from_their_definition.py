"""The regimes can be reduced from their definition, the same on every seed (point 44).

Session 4 decies found that every tree reduces the 27 regimes to three branches on the means
of its own sampled paths, so that a seed redraws which three regimes the tree holds (16
distinct sets in twenty seeds), and that the resource channel, noise between regimes, decides
it as much as the energy does. A reduction whose features are the regimes' levels on each axis,
times a weight per axis, at their exact masses, reads nothing drawn. What this holds:

* it keeps the same regimes at the same masses on twenty seeds;
* with the connection first, it keeps the low, central and high connection, each at the
  centre of the two other axes and of mass 9/27; with the cost first, the three regimes the
  arm with fixed regimes of session 4 decies kept (central connection and growth, the three
  cost futures);
* weights that do not decide which axis the branches carry are refused, and so is the
  option without weights, the axis being the author's choice;
* a branch holds its medoid regime's paths, or, asked, every regime's of its cluster at its
  exact mass;
* the default is the author's decision of 26 November 2026, the connection first, and
  ``sampled`` reduces as every tree stored before session 4 quindecies was reduced.
"""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from microgrid_expansion.config import ModelConfig
from microgrid_expansion.scenarios import mc_sampler
from microgrid_expansion.scenarios.uncertainty_space import space_from_settings
from microgrid_expansion.settings import default_settings
from microgrid_expansion.tree import reduce as _reduce

CONNECTION_FIRST = (3.0, 1.0, 1.0)
COST_FIRST = (1.0, 1.0, 3.0)


@pytest.fixture(scope="module")
def space():
    return space_from_settings(default_settings())


def _paths(space, seed: int, layer: str = "monte_carlo", n: int = 1000) -> list:
    """The regimes the sampler draws for a seed, on light paths: no demand is simulated."""
    support = dict(mc_sampler.regime_support(space))
    raw = mc_sampler.sample_paths(ModelConfig(n_mc_paths=n, seed=seed, regime_sampling=layer),
                                  space)
    out = []
    for i, path in enumerate(raw):
        draws = [SimpleNamespace(connection=s.get("connection", "census"),
                                 trajectory=s["trajectory"], cost_scenario=s["cost_scenario"])
                 for s in path]
        regime = (draws[0].connection, draws[0].trajectory, draws[0].cost_scenario)
        out.append(SimpleNamespace(path_id=i, draws=draws,
                                   regime_probability=support[regime]))
    return out


def _kept(paths, weights, branches: int = 3):
    table = _reduce.definition_table(paths, weights)
    reduction = _reduce.reduce_regimes(table, branches)
    _reduce.check_decided(table, reduction, weights)
    return ([table.regimes[m] for m in reduction.representatives],
            [float(w) for w in reduction.weights])


@pytest.mark.parametrize("weights", [CONNECTION_FIRST, COST_FIRST])
def test_the_same_regimes_and_masses_on_twenty_seeds(space, weights) -> None:
    first = _kept(_paths(space, 0), weights)
    for seed in range(1, 20):
        regimes, masses = _kept(_paths(space, seed), weights)
        assert regimes == first[0], f"seed {seed} keeps other regimes"
        assert masses == pytest.approx(first[1], abs=1e-12)
    # The stratified layer reduces to the same, its masses being exact as well.
    assert _kept(_paths(space, 0, layer="stratified"), weights)[0] == first[0]


def test_with_the_connection_first_the_three_connections_at_the_centre(space) -> None:
    regimes, masses = _kept(_paths(space, 0), CONNECTION_FIRST)
    assert sorted(regimes) == sorted([("low", "central", "central"),
                                      ("central", "central", "central"),
                                      ("high", "central", "central")])
    assert masses == pytest.approx([9 / 27] * 3, abs=1e-12)


def test_with_the_cost_first_the_regimes_of_the_arm_with_fixed_regimes(space) -> None:
    regimes, masses = _kept(_paths(space, 0), COST_FIRST)
    assert sorted(regimes) == sorted([("central", "central", "low"),
                                      ("central", "central", "central"),
                                      ("central", "central", "high")])
    assert masses == pytest.approx([9 / 27] * 3, abs=1e-12)


@pytest.mark.parametrize("weights", [(1.0, 1.0, 1.0), (2.0, 2.0, 1.0), (2.0, 1.0, 2.0)])
def test_weights_that_do_not_decide_the_axis_are_refused(space, weights) -> None:
    with pytest.raises(ValueError, match="do not decide"):
        _kept(_paths(space, 0), weights)


def test_the_axis_is_the_authors_and_never_left_out() -> None:
    """Since session 4 quindecies the default is the author's decision (the connection
    first); the reduction from the definition without weights stays refused."""
    assert ModelConfig().regime_axis_weights == CONNECTION_FIRST
    with pytest.raises(ValueError, match="author"):
        ModelConfig(regime_reduction="definition", regime_axis_weights=None).validate()
    with pytest.raises(ValueError):
        ModelConfig(regime_reduction="definition", regime_axis_weights=(0.0, 0.0, 0.0)
                    ).validate()
    with pytest.raises(ValueError):
        ModelConfig(regime_reduction="sampled", regime_branch_paths="cluster").validate()
    ModelConfig(regime_reduction="definition", regime_axis_weights=CONNECTION_FIRST,
                regime_branch_paths="cluster").validate()


def test_a_regime_with_no_path_is_refused(space) -> None:
    paths = [p for p in _paths(space, 0)
             if (p.draws[0].connection, p.draws[0].trajectory) != ("low", "slow")]
    with pytest.raises(ValueError, match="no path"):
        _reduce.definition_table(paths, CONNECTION_FIRST)


def test_a_weighted_stage_reduction_follows_its_weights() -> None:
    """A branch of a whole cluster weighs its paths; unweighted, every path counts alike."""
    from microgrid_expansion.timedomain.kmedoids import kmedoids

    rng = np.random.default_rng(0)
    features = np.vstack([rng.normal(0, 0.1, (10, 2)), rng.normal(5, 0.1, (10, 2))])
    even = kmedoids(features, 1)
    heavy = kmedoids(features, 1, weights=np.r_[np.full(10, 1.0), np.full(10, 100.0)])
    assert even.medoids[0] != heavy.medoids[0] and heavy.medoids[0] >= 10


# ------------------------------------------------------------------ whole trees
TINY = dict(stage_years=(0, 5), branching=(1, 2), n_mc_paths=27, n_rep_days=2,
            regime_sampling="stratified")


@pytest.fixture(scope="module")
def ensemble():
    from microgrid_expansion.scenarios import sample_scenario_paths

    settings = default_settings()
    cfg = ModelConfig(seed=0, **TINY)
    return cfg, sample_scenario_paths(cfg, space_from_settings(settings), settings)


def _branches(tree) -> list[tuple]:
    root = min(tree.nodes)
    return sorted((tree.node_data[c].connection, tree.node_data[c].trajectory,
                   tree.node_data[c].cost_scenario, round(float(tree.prob[c]), 12))
                  for c in tree.children[root])


def test_the_paths_carry_their_regime_s_exact_probability(ensemble) -> None:
    _, paths = ensemble
    assert all(p.regime_probability == pytest.approx(1 / 27, abs=1e-12) for p in paths)


def test_a_tree_from_the_definition_holds_its_medoid_regimes(ensemble) -> None:
    from microgrid_expansion.tree import build_tree

    cfg, paths = ensemble
    tree = build_tree(paths, replace(cfg, regime_reduction="definition",
                                     regime_axis_weights=CONNECTION_FIRST))
    assert _branches(tree) == sorted([(c, "central", "central", round(9 / 27, 12))
                                      for c in ("low", "central", "high")])
    branches = tree.distortion["regime_branches"]
    assert [len(b["regimes"]) for b in branches] == [9, 9, 9]
    # Below each branch, the medoid regime's paths alone.
    for leaf in tree.leaves:
        regimes = {_reduce.node_regime(tree.node_data[n]) for n in tree.ancestors(leaf)
                   if tree.parent[n] is not None}
        assert len(regimes) == 1
    assert tree.distortion["persistence_violations"] == 0


def test_a_branch_can_hold_its_whole_cluster(ensemble) -> None:
    from microgrid_expansion.tree import build_tree

    cfg, paths = ensemble
    tree = build_tree(paths, replace(cfg, regime_reduction="definition",
                                     regime_axis_weights=CONNECTION_FIRST,
                                     regime_branch_paths="cluster"))
    tree.check_probabilities()
    branches = tree.distortion["regime_branches"]
    assert [b["paths"] for b in branches] == [9, 9, 9]
    assert [b["mass"] for b in branches] == pytest.approx([9 / 27] * 3, abs=1e-12)
    # Every node below a branch keeps the branch's connection, and may carry any growth and
    # cost of its cluster.
    root = min(tree.nodes)
    for child in tree.children[root]:
        connection = tree.node_data[child].connection
        below = [n for n in tree.nodes if child in tree.ancestors(n)]
        assert {tree.node_data[n].connection for n in below} == {connection}


def test_the_default_is_the_connection_first_and_sampled_rebuilds_the_stored(ensemble
                                                                             ) -> None:
    """The default builds the tree the author's decision asks for (session 4 quindecies);
    ``sampled`` builds the trees stored before, which the default no longer does."""
    from microgrid_expansion.tree import build_tree

    cfg, paths = ensemble
    default = build_tree(paths, replace(cfg, regime_reduction=ModelConfig.regime_reduction,
                                        regime_axis_weights=ModelConfig.regime_axis_weights,
                                        regime_branch_paths=ModelConfig.regime_branch_paths))
    asked = build_tree(paths, replace(cfg, regime_reduction="definition",
                                      regime_axis_weights=CONNECTION_FIRST,
                                      regime_branch_paths="medoid"))
    assert _branches(default) == _branches(asked)
    assert default.prob == asked.prob
    for n in default.nodes:
        assert np.array_equal(default.node_data[n].demand, asked.node_data[n].demand)
    sampled = build_tree(paths, replace(cfg, regime_reduction="sampled",
                                        regime_axis_weights=None))
    assert "regime_branches" not in sampled.distortion
    assert _branches(sampled) != _branches(default)
