"""A root is held on a tree it was not found on, and the tree's programme has its own gap.

The out-of-sample reading of the root (point 45 of section 14 of the design; Kaut and
Wallace 2007, section 5) holds each root a seed study stores on each tree of another, its
recourse re-optimised by the programme and its cost under the controller read after the
descent. Two roots compared on one tree are compared on common random numbers (Mak, Morton
and Wood 1999) only if both see that tree. So this holds:

* two identical runs give the same result, the tree drawn twice included;
* a tree's own root held on its own tree gives back its free cost under the controller, to
  what the descent leaves between a root found free and the same root pinned;
* a root two seeds store is held once, under both names;
* a redrawn tree that is not the tree the summary stores is refused before anything is
  solved;
* the matrix is read in paired differences against the diagonal, and a root that beats the
  tree's own on its own tree is reported, the descent being a heuristic.

And of the tree's tolerance (point 43, decided on 25 November 2026): the tree's programme is
solved to 0.1 % on the sets' own lines, at the project's tolerance on the catalogue's line,
a gap a caller states wins, and the record states the tolerance it was solved to.
"""
from __future__ import annotations

import json
from dataclasses import replace

import pytest

from microgrid_expansion.config import ModelConfig
from microgrid_expansion.exact import seed_spread
from microgrid_expansion.solve import tree_solver_options

#: Two milestones, twenty paths, four days: the smallest tree with regimes below its root.
TINY = dict(stage_years=(0, 5), branching=(1, 2), n_mc_paths=20, n_rep_days=4,
            # Twenty paths cannot hold all 27 regimes, which the reduction from their
            # definition (the default since session 4 quindecies) needs; what is held here
            # is the root, on a tree reduced on its paths.
            regime_reduction="sampled")


@pytest.fixture(scope="module")
def free_tree():
    settings = seed_spread.project("Samionta", brownfield=False)
    cfg = ModelConfig(site="Samionta", solver=settings.solver.name, seed=0, **TINY,
                      horizon_years=settings.economics.horizon_years,
                      discount_rate=settings.economics.discount_rate)
    cfg.validate()
    store: dict = {}
    seed_spread.study("Samionta", 0, False, cfg, settings,
                      record=lambda key, value: store.__setitem__(key, value))
    return store, cfg, settings


def _held(cfg, settings, roots, stored_row=None) -> dict:
    store: dict = {}
    seed_spread.hold_roots("Samionta", 0, False, cfg, settings, roots,
                           record=lambda key, value: store.__setitem__(key, value),
                           stored_row=stored_row)
    return store


def _own_root(store) -> dict:
    return {"own_0": {"plant": dict(store["free"]["automaton"]["root"]),
                      "stands_for": ["own_0"],
                      "from": [{"summary": "free.json", "seed": 0}]}}


def test_two_identical_runs_give_the_same_result(free_tree) -> None:
    store, cfg, settings = free_tree
    roots = _own_root(store)
    first = _held(cfg, settings, roots, stored_row=store)
    second = _held(cfg, settings, roots, stored_row=store)
    a, b = first["held_own_0"], second["held_own_0"]
    assert a["automaton"]["expected_usd"] == b["automaton"]["expected_usd"]
    assert a["programme"]["expected_usd"] == pytest.approx(b["programme"]["expected_usd"],
                                                            rel=1e-9)
    assert a["automaton"]["plans"] == b["automaton"]["plans"]
    assert first["tree"]["regimes"] == second["tree"]["regimes"] == store["tree"]["regimes"]


def test_a_tree_s_own_root_held_on_it_gives_back_its_free_cost(free_tree) -> None:
    """The gap is what the descent leaves; on this tree it is measured, and small."""
    store, cfg, settings = free_tree
    held = _held(cfg, settings, _own_root(store), stored_row=store)["held_own_0"]
    free = store["free"]["automaton"]["expected_usd"]
    gap = held["automaton"]["expected_usd"] - free
    assert held["automaton"]["root"] == store["free"]["automaton"]["root"], (
        "the root held moved under the descent; it is pinned")
    assert abs(gap) <= 5e-3 * free, (
        f"the tree's own root, held on its tree, costs {gap:,.2f} $ from its free cost "
        "under the controller, more than the descent can leave between the two")
    # The programme over the held root cannot cost less than the free programme's bound.
    assert held["programme"]["expected_usd"] >= store["free"]["programme"]["bound_usd"] - 1e-6


def test_a_root_two_seeds_store_is_held_once(tmp_path) -> None:
    plant = {"pv_kw": 26.0, "pv_ac_kw": 20.0, "battery_kwh": 120.0, "inverter_kw": 20.0,
             "generator_kw": 8.0}
    other = {**plant, "battery_kwh": 125.0}
    summary = {"seeds": {str(s): {"free": {"automaton": {"root": p}}}
                         for s, p in ((0, other), (1, plant), (3, plant))}}
    path = tmp_path / "summary_seeds_x.json"
    path.write_text(json.dumps(summary))
    roots = seed_spread.stored_roots([("arm", path, [0, 1, 3])])
    assert sorted(roots) == ["arm_0", "arm_1"]
    assert roots["arm_1"]["stands_for"] == ["arm_1", "arm_3"]
    assert [o["seed"] for o in roots["arm_1"]["from"]] == [1, 3]


def test_a_tree_that_is_not_the_stored_one_is_refused(free_tree) -> None:
    store, cfg, settings = free_tree
    tree, _, _ = seed_spread.draw(cfg, settings)
    seed_spread.check_tree(tree, store)
    shifted = json.loads(json.dumps(store["tree"]))
    shifted["regimes"][0]["mass"] = round(shifted["regimes"][0]["mass"] + 0.01, 4)
    with pytest.raises(SystemExit):
        seed_spread.check_tree(tree, {"tree": shifted})
    nodes = json.loads(json.dumps(store["nodes"]))
    nodes[-1]["probability"] *= 1.5
    with pytest.raises(SystemExit):
        seed_spread.check_tree(tree, {"tree": store["tree"], "nodes": nodes})


def _cell(automaton: float, programme: float, gap: float = 1e-4) -> dict:
    return {"automaton": {"expected_usd": automaton, "root": {}},
            "programme": {"expected_usd": programme, "bound_usd": programme * (1 - gap),
                          "solve": {"mip_gap": gap, "tolerance": 1e-3,
                                    "above_tolerance": False}}}


def test_the_matrix_is_read_against_its_diagonal() -> None:
    plant = {"pv_kw": 1.0, "pv_ac_kw": 0.0, "battery_kwh": 0.0, "inverter_kw": 1.0,
             "generator_kw": 8.0}
    roots = {"s_0": {"plant": plant, "stands_for": ["s_0"],
                     "from": [{"summary": "t.json", "seed": 0}]},
             "s_1": {"plant": {**plant, "pv_kw": 2.0}, "stands_for": ["s_1"],
                     "from": [{"summary": "t.json", "seed": 1}]}}
    stored = {"trees_of": "t.json", "roots": roots, "seeds": {
        "0": {"held_s_0": _cell(100.0, 90.0), "held_s_1": _cell(103.0, 92.0)},
        "1": {"held_s_0": _cell(98.0, 88.0), "held_s_1": _cell(100.0, 91.0)}}}
    trees_of = {"seeds": {"0": {"free": {"automaton": {"expected_usd": 100.5, "root": plant},
                                         "programme": {"expected_usd": 90.0}}}}}
    derived = seed_spread.derive_out_of_sample(stored, trees_of)
    tree0 = derived["by_tree"]["0"]
    assert tree0["own_root"] == "s_0" and tree0["cells"]["s_0"]["minus_own_usd"] == 0.0
    assert tree0["cells"]["s_1"]["minus_own_usd"] == pytest.approx(3.0)
    assert tree0["cells"]["s_1"]["minus_own_pct"] == pytest.approx(3.0)
    assert tree0["diagonal_against_free"]["held_minus_free_usd"] == pytest.approx(-0.5)
    # Root 0 beats root 1 on root 1's own tree, by 2 $.
    assert derived["beats_own_root"] == [{"tree": 1, "root": "s_0", "by_usd": 2.0,
                                          "by_pct": 2.0}]
    by_root = derived["by_root"]["s_1"]["minus_own_usd"]
    assert by_root["n"] == 2 and by_root["mean"] == pytest.approx(1.5)
    # Paired against the root of lowest mean cost, on the same trees: root 0 (99 $ against
    # 101.5 $), which root 1 exceeds by 3 $ and 2 $.
    assert derived["lowest_mean_root"] == "s_0"
    paired = derived["by_root"]["s_1"]["minus_lowest_mean_usd"]
    assert paired["n"] == 2 and paired["mean"] == pytest.approx(2.5)
    assert derived["by_root"]["s_0"]["minus_lowest_mean_usd"]["mean"] == 0.0


# ------------------------------------------------------------------ the tree's tolerance
def test_the_tree_s_programme_is_handed_its_own_tolerance() -> None:
    own = ModelConfig()
    assert own.fuel_line == "own" and own.tree_gap() == pytest.approx(1e-3)
    assert tree_solver_options(own, "gurobi") == {"MIPGap": 1e-3}
    assert tree_solver_options(own, "highs") == {"mip_rel_gap": 1e-3}
    # A gap the caller states wins over the default.
    assert tree_solver_options(own, "gurobi", {"MIPGap": 1e-4}) == {"MIPGap": 1e-4}
    # On the catalogue's line, the project's tolerance, at which the stored trees were solved.
    catalogue = replace(own, fuel_line="catalogue")
    assert catalogue.tree_gap() is None and tree_solver_options(catalogue, "gurobi") == {}
    with pytest.raises(ValueError):
        replace(own, tree_mip_gap=0.0).validate()


def test_a_tree_s_record_states_the_tolerance_it_was_solved_to(free_tree) -> None:
    store, cfg, settings = free_tree
    solve = store["free"]["programme"]["solve"]
    assert solve["tolerance"] == pytest.approx(1e-3)
    assert solve["mip_gap"] is None or solve["mip_gap"] <= 1e-3 * (1 + 1e-9)

    from microgrid_expansion.exact.tree_value import cost_tree

    catalogue = replace(cfg, fuel_line="catalogue")
    tree, rep, _ = seed_spread.draw(catalogue, settings)
    outcome = cost_tree(tree, rep, catalogue, settings, verbose=False)
    assert outcome["programme"]["solve"]["tolerance"] == pytest.approx(
        settings.solver.mip_gap)
