"""A price between two oracles is read on one basis, and the steps between bases add up.

The programme costs a plan on each node's representative days, each at the node's own
weights; the controller on each node's whole year. ``exact.seed_spread`` costs one plan on
two bases, node by node with the plant held, and splits the stored price into the steps
between them. That is only worth reporting if the split is exact and its two ends are the
oracles themselves, so this holds:

* the programme's basis, rebuilt node by node at each node's own weights, gives back the
  programme's own objective for its own plan, which is what makes the node-by-node
  decomposition a reading of the programme rather than of something like it; so does the
  whole tree held at that plan;
* the three steps sum to the stored price, to the cent;
* on the whole year, the controller never costs a plant less than the anticipative
  dispatch of the same plant does: the second is a relaxation of the first on the same hours.

And of the tree cut into its regimes: the regimes partition the tree, and under the
programme knowing the regime cannot cost more than not knowing it, to the solver's gap.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from microgrid_expansion.config import ModelConfig
from microgrid_expansion.exact import seed_spread
from microgrid_expansion.exact.tree_value import CAPACITIES

#: Two milestones, twenty paths, four days: the smallest tree with regimes below its root.
TINY = dict(stage_years=(0, 5), branching=(1, 2), n_mc_paths=20, n_rep_days=4,
            # Twenty paths cannot hold all 27 regimes, which the reduction from their
            # definition (the default since session 4 quindecies) needs; what is held here
            # is the basis of a price, on a tree reduced on its paths.
            regime_reduction="sampled")


@pytest.fixture(scope="module")
def studied():
    settings = seed_spread.project("Samionta", brownfield=False)
    cfg = ModelConfig(site="Samionta", solver=settings.solver.name, seed=0, **TINY,
                      horizon_years=settings.economics.horizon_years,
                      discount_rate=settings.economics.discount_rate)
    cfg.validate()
    store: dict = {}
    seed_spread.study("Samionta", 0, False, cfg, settings, basis=True, regimes=True,
                      record=lambda key, value: store.__setitem__(key, value))
    tree, rep, _ = seed_spread.draw(cfg, settings)
    return store, tree, cfg, rep, settings


def test_the_programme_basis_gives_back_the_programme_objective(studied) -> None:
    store, tree, cfg, rep, settings = studied
    objective = store["free"]["programme"]["expected_usd"]
    rebuilt = store["bases"]["programme_plan"]["expected_usd"]["programme"]
    assert rebuilt == pytest.approx(objective, rel=1e-6), (
        "the programme's plan, held at every node and costed node by node at each node's "
        "own weights, does not cost what the programme said it costs; the decomposition "
        "would then measure something other than the programme")
    plans = {int(n): SimpleNamespace(**plant)
             for n, plant in store["free"]["programme"]["plans"].items()}
    held = seed_spread.held_cost(plans, tree, rep, cfg, settings,
                                 store["free"]["architecture"])
    assert held["expected_usd"] == pytest.approx(objective, rel=1e-6), (
        "the whole tree held at the programme's own plan costs other than the programme's "
        "optimum")


def test_the_steps_between_bases_add_up_to_the_stored_price(studied) -> None:
    store, *_ = studied
    decomposition = store["bases"]["decomposition"]
    assert decomposition["steps_sum_minus_stored_usd"] == pytest.approx(0.0, abs=1e-6)
    # Against the programme's dual bound where the tree stored one (session 4 quattuordecies,
    # part F3), the solver's tolerance being a step of its own; the price stored then was
    # read on the programme's objective, which that step separates.
    programme = store["free"]["programme"]
    bound = programme.get("bound_usd", programme["expected_usd"])
    assert decomposition["price_stored_usd"] == pytest.approx(
        store["free"]["automaton"]["expected_usd"] - bound, rel=1e-9)
    assert (decomposition["price_stored_usd"] - decomposition["steps_usd"]["solver_tolerance"]
            == pytest.approx(store["free"]["automaton"]["expected_usd"]
                             - programme["expected_usd"], rel=1e-9))


def test_on_one_year_the_controller_never_beats_the_anticipative_dispatch(studied) -> None:
    store, *_ = studied
    decomposition = store["bases"]["decomposition"]
    assert decomposition["price_on_whole_year_usd"] >= -1e-6 * abs(
        store["free"]["automaton"]["expected_usd"]), (
        "the controller cost its plant less than the anticipative dispatch of the same "
        "plant on the same hours, which a relaxation cannot allow")
    whole = store["bases"]["programme_plan"]["expected_usd"]["whole_year"]
    assert decomposition["controller_on_programme_plan_usd"] >= whole * (1 - 1e-6)


def test_the_regimes_partition_the_tree_and_knowing_one_cannot_cost_more(studied) -> None:
    store, tree, *_ = studied
    cut = {k: v for k, v in store.items() if k.startswith("regime_")}
    root = min(tree.nodes)
    assert len(cut) == len(tree.children[root])
    assert sum(v["mass"] for v in cut.values()) == pytest.approx(1.0, abs=1e-9)
    # Every node but the root lies in exactly one regime, and the root in all of them.
    assert sum(v["nodes"] - 1 for v in cut.values()) == len(tree.nodes) - 1
    weighted = sum(v["mass"] * v["programme"]["expected_usd"] for v in cut.values())
    whole = store["free"]["programme"]["expected_usd"]
    assert weighted <= whole * (1 + 1e-3), (
        "under the programme the regimes known cost more than the tree, beyond the "
        "solver's gap; each subtree is the tree with one constraint lifted")


def test_a_milestone_counts_the_futures_below_the_nodes_that_grow(studied) -> None:
    _, tree, cfg, *_ = studied
    flat = {n: SimpleNamespace(**{part: 10.0 for part in CAPACITIES}) for n in tree.nodes}
    base = (0.0,) * 5
    nothing = seed_spread.by_milestone(flat, tree, cfg, base)
    assert nothing["never"]["mass"] == pytest.approx(1.0)
    assert all(m["mass"] == 0.0 for m in nothing["milestones"].values())

    grower = next(n for n in tree.nodes if tree.stage[n] == 1 and tree.invests_at(n))
    grown = dict(flat)
    for node in seed_spread._descendants(tree, grower):
        grown[node] = SimpleNamespace(**{**vars(flat[node]), "battery_kwh": 15.0})
    once = seed_spread.by_milestone(grown, tree, cfg, base)
    year = str(cfg.stage_years[1])
    assert once["milestones"][year]["mass"] == pytest.approx(tree.prob[grower], abs=1e-4)
    assert once["never"]["mass"] == pytest.approx(1.0 - tree.prob[grower], abs=1e-4)
    assert once["milestones"][year]["largest_added"]["battery_kwh"] == pytest.approx(5.0)
