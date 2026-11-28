"""How far the plan's results hold from one seed to another, each on one scenario set.

In published terms this is the in-sample stability of the tree's results, read in paired
differences on each replication's own scenario set (Kaut and Wallace, 2007; Mak, Morton and
Wood, 1999).

Session 4 quater recomputed every result on one seed and measured the noise of the expected
cost over five. Three of its readings rest on comparisons that this noise does not judge,
and this module answers each of them on one scenario set per seed.

*The basis of a price.* The two oracles do not cost a plan on the same days. The programme
(:mod:`microgrid_expansion.model`) dispatches each node's 64 representative days, medoids of
a year rolled to sunrise and kept in calendar order, each weighted by the size of its own
cluster in the node's year; and it chains the state of charge across the 64 days once each,
the end of one day opening the next whatever the weight of either, from the opening state at
the first hour to a free end. The controller (:mod:`.tree_oracle`) runs the node's whole
year, every hour once, the state of charge carried through it from the same opening to a
free end. So the price of the controller over the plan, the controller's cost of its plan
against the programme's cost of its own, mixes the dispatch with the basis. Here each plan is
costed on two bases, node by node, the plant held, which is exact because a plan held at
every node leaves no decision linking two nodes:

* ``programme`` -- the node's 64 days at its own weights, the programme's own basis; for the
  programme's plan it reproduces the programme's objective, which checks the decomposition;
* ``whole_year`` -- the node's whole year under the same anticipative dispatch, the
  controller's basis.

The steps between them telescope, so the price as stored splits exactly into what the plant
moves on the programme's basis, what the compression to 64 days moves, and what the
controller costs over the anticipative dispatch on the same year.

Until point 36 of the design's section 14 was corrected the programme charged every node's
days at the root's weights, and a third basis stood between these two, the 64 days at each
node's own weights; the stored studies of that time keep it under ``own_weights``, and
:func:`held_cost` reads a plan on the corrected programme to compare with them.

*The value of the stochastic solution (VSS), paired.* The tree is drawn once per seed and costed with its root
free and held at the plants seed 0 was held at, so the difference is one of two readings of
the same scenario set.

*The expected value of partial perfect information on the regime (EVPPI).* Seed 0's tree is cut at the root into the subtree of each
regime, its probability renormalised. Under the programme the probability-weighted cost of
the three subtrees lies below the tree's by construction, each subtree being the tree with
the root's non-anticipativity across regimes lifted.

*The out-of-sample stability of the root* (Kaut and Wallace, 2007, section 5; point 45 of the
design's section 14). The in-sample spread of the root across seeds does not say whether it
matters; holding each root a summary stores on each tree of another does. ``tree
--hold-roots`` fixes the root, re-optimises the recourse by the programme and reads the cost
under the controller after the descent, as ``--fixed`` does, every root on one tree seeing the
same tree (common random numbers), so that the roots are compared on each tree in paired
differences against the tree's own root, held by the same procedure.

Nothing here writes over a stored summary: the results go to ``summary_seeds_*.json``, and
the roots held out of their sample to the summary ``--out`` names.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import math
import pickle
import tempfile
import time
from pathlib import Path

import numpy as np

from ..config import ModelConfig
from ..model import build_model
from ..model.investment_constraints import installed_base
from ..paths import RESULTS_DIR
from ..run import _NodeInstance
from ..scenarios import sample_scenario_paths, space_from_settings
from ..settings import ProjectSettings, reference_plant
from ..solve import solve, solve_tree
from ..timedomain import reduce_to_rep_days
from ..timedomain.rep_days import RepDays
from ..tree import build_tree
from ..tree.tree_model import ScenarioTree
from .tree_value import (CAPACITIES, GREW_BY, TRAJECTORY_WEIGHTS, _head, _settings_with,
                         cost_tree)

#: Days the whole year is asked for in: more than a year holds, which returns the year itself.
WHOLE_YEAR = 400

#: The two bases a plan is costed on, in the order the price is decomposed.
BASES = ("programme", "whole_year")


# --------------------------------------------------------------------------------------
# The project and the draw


def project(site: str, brownfield: bool,
            weights: tuple[float, float, float] = TRAJECTORY_WEIGHTS["thirds"]
            ) -> ProjectSettings:
    """The shipped project at one village, on bare ground or with its plant, as ``run`` sets it."""
    settings = _settings_with(weights)
    settings.site = site
    if brownfield:
        settings.stand(reference_plant(site))
        if settings.installed.is_empty:
            raise SystemExit(f"no plant is on record at {site}")
    settings.validate()
    return settings


def configuration(site: str, seed: int, settings: ProjectSettings, solver: str,
                  n_rep_days: int, n_mc_paths: int, fuel_line: str | None = None,
                  regime_sampling: str | None = None,
                  regime_features: str | None = None,
                  regime_reduction: str | None = None,
                  regime_axis_weights: tuple[float, float, float] | None = None,
                  regime_branch_paths: str | None = None) -> ModelConfig:
    """The tree's configuration, agreeing with the project on what both carry.

    Weights left out under the reduction from the definition are the default's, the
    author's (point 44); under ``sampled`` none is carried, as none is read.
    """
    defaults = ModelConfig()
    reduction = regime_reduction or defaults.regime_reduction
    if regime_axis_weights is None and reduction == "definition":
        regime_axis_weights = defaults.regime_axis_weights
    cfg = ModelConfig(site=site, solver=solver, n_rep_days=n_rep_days,
                      n_mc_paths=n_mc_paths, seed=seed,
                      stage_years=defaults.stage_years, branching=defaults.branching,
                      horizon_years=settings.economics.horizon_years,
                      discount_rate=settings.economics.discount_rate,
                      fuel_line=fuel_line or defaults.fuel_line,
                      regime_sampling=regime_sampling or defaults.regime_sampling,
                      regime_features=regime_features or defaults.regime_features,
                      regime_reduction=reduction,
                      regime_axis_weights=(tuple(float(w) for w in regime_axis_weights)
                                           if regime_axis_weights is not None else None),
                      regime_branch_paths=regime_branch_paths or defaults.regime_branch_paths)
    cfg.validate()
    return cfg


def draw(cfg: ModelConfig, settings: ProjectSettings, keep: Path | None = None
         ) -> tuple[ScenarioTree, dict[int, RepDays], float]:
    """The tree and its representative days, from a kept copy when one is there."""
    if keep is not None and keep.exists():
        with keep.open("rb") as handle:
            tree, rep = pickle.load(handle)
        return tree, rep, 0.0
    started = time.perf_counter()
    tree = build_tree(sample_scenario_paths(cfg, space_from_settings(settings), settings),
                      cfg)
    tree.check_probabilities()
    rep = {n: reduce_to_rep_days(_NodeInstance(tree.node_data[n], settings), cfg.n_rep_days)
           for n in tree.nodes}
    seconds = time.perf_counter() - started
    if keep is not None:
        keep.parent.mkdir(parents=True, exist_ok=True)
        with keep.open("wb") as handle:
            pickle.dump((tree, rep), handle)
    return tree, rep, seconds


def regimes_of(tree: ScenarioTree) -> list[dict]:
    """The regimes the root branches into: the future each holds and its mass."""
    root = min(tree.nodes)
    out = []
    for child in tree.children[root]:
        data = tree.node_data[child]
        out.append({"node": int(child), "mass": round(float(tree.prob[child]), 4),
                    "connection": data.connection, "growth": data.trajectory,
                    "cost": data.cost_scenario})
    return out


# --------------------------------------------------------------------------------------
# What a plan does along the tree


def _plan_dict(plan) -> dict[str, float]:
    return {part: float(getattr(plan, part, 0.0)) for part in CAPACITIES}


def plans_json(plans: dict) -> dict[str, dict[str, float]]:
    return {str(int(node)): _plan_dict(plan) for node, plan in sorted(plans.items())}


def by_milestone(plans: dict, tree: ScenarioTree, cfg: ModelConfig,
                 base: tuple[float, ...]) -> dict:
    """What the plant adds at year 0, and at each later milestone on which share of the mass.

    A future (a leaf) extends at a milestone when its node there holds more than its parent
    on some capacity. The node's probability is the mass of the futures below it, so the
    share of the mass that extends at a milestone is the sum over the extending nodes of
    that milestone. The expected addition is weighted by the node's probability, the largest
    is the largest at one node.
    """
    years = tuple(cfg.stage_years)
    root = min(tree.nodes)
    standing = dict(zip(("pv_kw", "battery_kwh", "inverter_kw", "generator_kw", "pv_ac_kw"),
                        base))
    out: dict = {"year_0_added": {part: round(float(getattr(plans[root], part, 0.0))
                                              - standing.get(part, 0.0), 4)
                                  for part in CAPACITIES}}

    leaves_below: dict[int, int] = {}
    for leaf in tree.leaves:
        for node in tree.ancestors(leaf):
            leaves_below[node] = leaves_below.get(node, 0) + 1

    extends: dict[int, bool] = {}
    added: dict[int, dict[str, float]] = {}
    for node in tree.nodes:
        parent = tree.parent[node]
        if parent is None:
            continue
        added[node] = {part: float(getattr(plans[node], part, 0.0))
                       - float(getattr(plans[parent], part, 0.0)) for part in CAPACITIES}
        extends[node] = any(value > GREW_BY for value in added[node].values())

    milestones = {}
    for stage in range(1, len(years)):
        nodes = [n for n in tree.nodes if tree.stage[n] == stage and tree.invests_at(n)]
        growing = [n for n in nodes if extends[n]]
        milestones[str(years[stage])] = {
            "futures": int(sum(leaves_below[n] for n in growing)),
            "mass": round(float(sum(tree.prob[n] for n in growing)), 4),
            "expected_added": {part: round(float(sum(tree.prob[n] * added[n][part]
                                                     for n in nodes)), 3)
                               for part in CAPACITIES},
            "largest_added": {part: round(max((added[n][part] for n in nodes),
                                              default=0.0), 3) for part in CAPACITIES},
        }
    out["milestones"] = milestones

    never = [leaf for leaf in tree.leaves
             if not any(extends.get(n, False) for n in tree.ancestors(leaf)
                        if tree.stage[n] >= 1)]
    out["never"] = {"futures": len(never),
                    "mass": round(float(sum(tree.prob[leaf] for leaf in never)), 4)}
    out["futures"] = len(tree.leaves)
    return out


def node_table(tree: ScenarioTree, cfg: ModelConfig, plans: dict) -> list[dict]:
    """Every node of a tree with the plant each oracle's plan stands on there.

    The plant is cumulative, the standing plant included, as the stored tree summaries give
    it; ``automaton`` is the controller's plan (the descent from the programme's), and
    ``programme`` the programme's own. ``year`` is the node's milestone.
    """
    years = tuple(cfg.stage_years)
    rows = []
    for node in sorted(tree.nodes):
        parent = tree.parent[node]
        rows.append({
            "node": int(node), "stage": int(tree.stage[node]),
            "year": int(years[tree.stage[node]]),
            "parent": None if parent is None else int(parent),
            "probability": float(tree.prob[node]),
            "invests": bool(tree.invests_at(node)), "operates": bool(tree.operates(node)),
            "automaton": _plan_dict(plans["automaton"][node]),
            "programme": _plan_dict(plans["programme"][node]),
        })
    return rows


def _size(plant: dict) -> tuple[float, ...]:
    """How one plant is ordered against another: by its array, then its storage, then the rest."""
    return (_array(plant), float(plant["battery_kwh"]), float(plant["inverter_kw"]),
            float(plant["generator_kw"]))


def plants_by_year(rows: list[dict], oracle: str) -> dict:
    """The year-0 plant, and the smallest and largest plant of the last milestone."""
    root = next(r for r in rows if r["parent"] is None)
    last = max(r["year"] for r in rows)
    final = [r for r in rows if r["year"] == last]
    smallest = min(final, key=lambda r: _size(r[oracle]))
    largest = max(final, key=lambda r: _size(r[oracle]))
    return {
        "year_0": root[oracle],
        "last_year": last,
        "last_year_smallest": {"node": smallest["node"],
                               "probability": smallest["probability"], **smallest[oracle]},
        "last_year_largest": {"node": largest["node"],
                              "probability": largest["probability"], **largest[oracle]},
        "last_year_range": {part: [min(float(r[oracle][part]) for r in final),
                                   max(float(r[oracle][part]) for r in final)]
                            for part in CAPACITIES},
    }


# --------------------------------------------------------------------------------------
# One plan on two bases, and a plan held on the whole tree


def _module_counts(plans: dict, tree: ScenarioTree, cfg: ModelConfig,
                   base: tuple[float, ...]) -> tuple[dict[int, dict[str, int]], bool]:
    """Each node's plant as modules over the standing plant, and whether a part was rounded.

    The modules count what the plan adds over the plant standing. A plant the descent
    reached by raising the converter to what the array needs stands on whole converters
    rather than on the standing plant plus modules; such a part is rounded up to the next
    module and the rounding is reported, never hidden. Counted on the cumulative plant, so
    that a node's additions over its parent are the difference of two counts and no rounding
    is carried twice down a path.
    """
    counts: dict[int, dict[str, int]] = {}
    rounded = False
    for node in tree.nodes:
        here = {}
        for module, part, unit, standing in (
                ("b_pv", "pv_kw", cfg.pv_unit_kw, base[0]),
                ("b_batt", "battery_kwh", cfg.batt_unit_kwh, base[1]),
                ("b_inv", "inverter_kw", cfg.inv_unit_kw, base[2]),
                ("b_pv_ac", "pv_ac_kw", cfg.pv_unit_kw, base[4])):
            count = (float(getattr(plans[node], part, 0.0)) - standing) / unit
            whole = int(round(count))
            if abs(count - whole) > 1e-6:
                whole, rounded = int(math.ceil(count - 1e-6)), True
            here[module] = max(whole, 0)
        counts[int(node)] = here
    return counts, rounded


def hold_plan(programme, plans: dict, tree: ScenarioTree, cfg: ModelConfig,
              settings: ProjectSettings) -> bool:
    """Hold every node of a built programme at a plan; ``True`` when a part was rounded up.

    A node's modules are what its plant holds over its parent's (over the standing plant at
    the root); its generating set is the plan's rating there.
    """
    base = installed_base(getattr(settings, "installed", None))
    counts, rounded = _module_counts(plans, tree, cfg, base)
    v, m = programme.variables, programme.model
    ratings = list(cfg.gen_catalog_kw)
    for node in tree.nodes:
        parent = tree.parent[node]
        for module, count in counts[int(node)].items():
            below = 0 if parent is None else counts[int(parent)][module]
            m.add_constraints(v[module].sel(node=int(node)) == count - below,
                              name=f"hold_{module}_{int(node)}")
        rating_kw = float(plans[node].generator_kw)
        rating = min(range(len(ratings)), key=lambda k: abs(ratings[k] - rating_kw))
        if abs(ratings[rating] - rating_kw) > 1e-6:
            rounded = True
        m.add_constraints(v["z_ge"].sel(node=int(node), gsize=rating) == 1,
                          name=f"hold_generator_{int(node)}")
    return rounded


def held_cost(plans: dict, tree: ScenarioTree, rep: dict[int, RepDays], cfg: ModelConfig,
              settings: ProjectSettings, architecture: str) -> dict:
    """The programme's expected cost of a plan held at every node of the whole tree.

    One programme over the tree, every investment fixed, so only the dispatch is left to the
    solver; each node's days at its own weights, as the programme now charges them. It is
    the sum over the nodes of what :func:`bases_of` costs each alone on the programme's
    basis, and the corrected programme's reading of a plan stored before the correction.
    """
    started = time.perf_counter()
    programme = build_model(tree, rep, cfg, architecture=architecture, settings=settings)
    rounded = hold_plan(programme, plans, tree, cfg, settings)
    solved = solve_tree(programme, settings, cfg)
    # A cost read off a solve that stopped above its tolerance is an upper bound on the
    # cost, not the cost; there is no plan to accept here, only a figure, so it is refused.
    solved.refuse_if_stopped(what="a plan held over its tree")
    if not math.isfinite(solved.objective):
        raise RuntimeError("a held plan has no dispatch on its tree")
    return {"expected_usd": float(solved.objective), "bound_usd": float(solved.bound),
            "solve": solved.record(),
            "rounded": rounded, "seconds": round(time.perf_counter() - started, 1)}


def _single(data: dict) -> ScenarioTree:
    """A node made a tree of its own: one year, certain and undiscounted."""
    return ScenarioTree(nodes=[0], stage={0: 0}, parent={0: None}, children={0: []},
                        prob={0: 1.0}, disc={0: 1.0}, n_years={0: 1}, leaves=[0],
                        node_data={0: data["node_data"]},
                        discount_rate=data["discount_rate"], tree_mode="fan")


def node_cost(plan, data: dict, days: RepDays, cfg: ModelConfig,
              settings: ProjectSettings, architecture: str) -> tuple[float, bool]:
    """A node's year under anticipative dispatch, its plant held: capital and operation.

    The node is made a tree of its own, one year, certain and undiscounted, so the value is
    its annual cost at its own prices; the days given decide the basis.
    """
    single = _single(data)
    programme = build_model(single, {0: days}, cfg, architecture=architecture,
                            settings=settings)
    rounded = hold_plan(programme, {0: plan}, single, cfg, settings)
    solved = solve(programme, settings, solver=cfg.solver, Threads=4)
    solved.refuse_if_stopped(what="a plant held over its own year")
    if not math.isfinite(solved.objective):
        raise RuntimeError("a held plant has no dispatch on its own year")
    return float(solved.objective), rounded


def bases_of(plans: dict, tree: ScenarioTree, rep: dict[int, RepDays], cfg: ModelConfig,
             settings: ProjectSettings, architecture: str, verbose: bool = True) -> dict:
    """The plan's expected cost on each of the two bases, and node by node."""
    totals = {basis: 0.0 for basis in BASES}
    per_node: dict[str, dict] = {}
    rounded_any = False
    started = time.perf_counter()
    for node in tree.nodes:
        if not tree.operates(node):
            continue
        weight = float(tree.prob[node]) * float(tree.disc[node]) * float(tree.n_years[node])
        data = {"node_data": tree.node_data[node], "discount_rate": tree.discount_rate}
        whole = reduce_to_rep_days(_NodeInstance(tree.node_data[node], settings),
                                   WHOLE_YEAR)
        days = {"programme": rep[node], "whole_year": whole}
        here = {}
        for basis in BASES:
            value, rounded = node_cost(plans[node], data, days[basis], cfg, settings,
                                       architecture)
            rounded_any = rounded_any or rounded
            here[basis] = value
            totals[basis] += weight * value
        here["weight"] = weight
        per_node[str(int(node))] = {k: round(v, 4) for k, v in here.items()}
    if verbose:
        print(f"    bases: " + ", ".join(f"{b} {totals[b]:,.0f} $" for b in BASES)
              + f" ({time.perf_counter() - started:.0f} s)", flush=True)
    return {"expected_usd": totals, "per_node": per_node, "rounded": rounded_any,
            "seconds": round(time.perf_counter() - started, 1)}


def standing_plant_usd(tree: ScenarioTree, settings: ProjectSettings,
                       architecture: str) -> float:
    """What the standing plant still owes over the tree, as the tree's report charges it."""
    from .lower_bound import Economics

    if settings.installed.is_empty:
        return 0.0
    per_year = Economics.from_settings(settings,
                                       architecture=architecture).existing_plant_usd_yr
    return float(sum(tree.prob[n] * tree.disc[n] * tree.n_years[n] * per_year
                     for n in tree.nodes))


def decompose(outcome: dict, bases: dict, standing: float) -> dict:
    """The price as stored, split into the steps between the two oracles' bases.

    ``C`` is the controller's cost, ``P`` the programme's basis (each node's 64 days at its
    own weights) and ``F`` the whole year, all for the controller's plan unless said; ``P*``
    is the programme's objective, its best plan, and ``P_d`` its dual bound, what the price
    is measured against since session 4 quattuordecies (part F3; the objective where an
    outcome stored no bound). The four steps sum to the price exactly, the last being the
    solver's tolerance, ``P* - P_d``.
    """
    controller = bases["controller_plan"]["expected_usd"]
    programme_plan = bases["programme_plan"]["expected_usd"]
    c = float(outcome["automaton"]["expected_usd"])
    p_star = float(outcome["programme"]["expected_usd"])
    p_bound = float(outcome["programme"].get("bound_usd", p_star))
    denominator = max(p_bound + standing, 1.0)
    # Signed so that the four add up to C - P_d: the solver's tolerance, the plant, then the
    # basis back towards the controller's year.
    signed = {
        "solver_tolerance": p_star - p_bound,
        "plant_on_programme_basis": controller["programme"] - p_star,
        "compression_to_64_days": controller["whole_year"] - controller["programme"],
        "controller_over_anticipative_whole_year": c - controller["whole_year"],
    }
    stored = c - p_bound
    return {
        "denominator_usd": denominator,
        "standing_plant_usd": standing,
        "price_stored_usd": stored,
        "price_stored_pct": 100.0 * stored / denominator,
        "price_on_programme_basis_usd": controller["programme"] - p_bound,
        "price_on_programme_basis_pct":
            100.0 * (controller["programme"] - p_bound) / denominator,
        "programme_bound_usd": p_bound,
        "programme_objective_usd": p_star,
        "price_on_whole_year_usd": c - controller["whole_year"],
        "price_on_whole_year_pct":
            100.0 * (c - controller["whole_year"]) / max(controller["whole_year"]
                                                         + standing, 1.0),
        "programme_plan_on_whole_year_usd": programme_plan["whole_year"],
        "controller_on_programme_plan_usd":
            float(outcome["automaton"].get("cost_of_programme_plan_usd", float("nan"))),
        "check_programme_basis_reproduces_objective_usd":
            programme_plan["programme"] - p_star,
        "steps_usd": signed,
        "steps_pct": {k: 100.0 * v / denominator for k, v in signed.items()},
        "steps_sum_minus_stored_usd": sum(signed.values()) - stored,
    }


# --------------------------------------------------------------------------------------
# The tree cut into its regimes


def _descendants(tree: ScenarioTree, node: int) -> list[int]:
    order, queue = [], [node]
    while queue:
        current = queue.pop(0)
        order.append(current)
        queue.extend(tree.children[current])
    return order


def regime_subtree(tree: ScenarioTree, rep: dict[int, RepDays], child: int
                   ) -> tuple[ScenarioTree, dict[int, RepDays], float]:
    """The root and one regime below it, as a tree whose regime is certain.

    The probabilities below the regime are divided by its mass, so the subtree's leaves sum
    to one. Every node keeps its own representative days and their weights.
    """
    root = min(tree.nodes)
    if tree.parent[child] != root:
        raise ValueError(f"node {child} is not a regime below the root")
    mass = float(tree.prob[child])
    kept = [root] + _descendants(tree, child)
    new = {old: k for k, old in enumerate(kept)}
    sub = ScenarioTree(
        nodes=list(range(len(kept))),
        stage={new[n]: tree.stage[n] for n in kept},
        parent={new[n]: (new[tree.parent[n]] if tree.parent[n] is not None else None)
                for n in kept},
        children={new[n]: [new[c] for c in tree.children[n] if c in new] for n in kept},
        prob={new[n]: (1.0 if n == root else float(tree.prob[n]) / mass) for n in kept},
        disc={new[n]: tree.disc[n] for n in kept},
        n_years={new[n]: tree.n_years[n] for n in kept},
        leaves=[new[n] for n in tree.leaves if n in new],
        node_data={new[n]: tree.node_data[n] for n in kept},
        reduction_error=dict(tree.reduction_error),
        discount_rate=tree.discount_rate,
        tree_mode=tree.tree_mode,
        invests={new[n]: False for n in kept if not tree.invests_at(n)},
    )
    sub.check_probabilities()
    return sub, {new[n]: rep[n] for n in kept}, mass


# --------------------------------------------------------------------------------------
# One study of one tree


def _outcome_json(outcome: dict, tree: ScenarioTree, cfg: ModelConfig,
                  base: tuple[float, ...]) -> dict:
    """The stored figures of an outcome, with both oracles' plans and milestones."""
    plans = outcome["plans"]
    out = {k: v for k, v in outcome.items() if k != "plans"}
    out["programme"] = {**out["programme"],
                        "plans": plans_json(plans["programme"]),
                        "milestones": by_milestone(plans["programme"], tree, cfg, base)}
    out["automaton"] = {**out["automaton"],
                        "plans": plans_json(plans["automaton"]),
                        "milestones": by_milestone(plans["automaton"], tree, cfg, base),
                        "cost_of_programme_plan_usd":
                            plans["automaton_cost_of_programme_plan_usd"]}
    # The plan under another strategy, from the same programme (session 4 quindecies, B3).
    for label, other in plans.get("under", {}).items():
        out["under"][label] = {**out["under"][label], "plans": plans_json(other),
                               "milestones": by_milestone(other, tree, cfg, base)}
    return out


def study(site: str, seed: int, brownfield: bool, cfg: ModelConfig,
          settings: ProjectSettings, basis: bool = False,
          fixed: dict[str, dict] | None = None, regimes: bool = False,
          keep: Path | None = None, record=None, accept_stopped: bool = False,
          also_under: dict[str, ProjectSettings] | None = None) -> dict:
    """One seed's tree: free, on two bases if asked, held at given roots, cut by regime.

    ``also_under`` prices the free tree's plan under other strategies as well, from the same
    programme (``tree_value.cost_tree``); the held roots and the regimes are read under the
    project's strategy alone.

    ``record(key, value)`` is called after each part so that a long job leaves what it has
    finished on disk. A part whose programme stopped above its tolerance is recorded as
    ``refused_<part>``, with the solve and its bound, before the study stops, unless
    ``accept_stopped`` lets the descent start from it.
    """
    from ..solve import StoppedSolve

    record = record or (lambda key, value: None)

    def costed(part: str, *args, **kwargs) -> dict:
        try:
            return cost_tree(*args, accept_stopped=accept_stopped, **kwargs)
        except StoppedSolve as stopped:
            record(f"refused_{part}", stopped.solution.record())
            raise
    base = installed_base(getattr(settings, "installed", None))
    tree, rep, built = draw(cfg, settings, keep)
    print(f"  {site}{' with its plant' if brownfield else ''}, seed {seed}: "
          f"{len(tree.nodes)} nodes, {len(tree.leaves)} leaves, drawn in {built:.0f} s",
          flush=True)
    head = {"site": site, "seed": seed, "brownfield": brownfield,
            "nodes": len(tree.nodes), "leaves": len(tree.leaves),
            "regimes": regimes_of(tree), "seconds_building": round(built, 1),
            "distortion": getattr(tree, "distortion", None)}
    record("tree", head)

    started = time.perf_counter()
    outcome = costed("free", tree, rep, cfg, settings, name=f"seed {seed}",
                     also_under=also_under)
    free = _outcome_json(outcome, tree, cfg, base)
    free["seconds"] = round(time.perf_counter() - started, 1)
    standing = standing_plant_usd(tree, settings, outcome["architecture"])
    free["standing_plant_usd"] = standing
    record("free", free)
    record("nodes", node_table(tree, cfg, outcome["plans"]))

    if basis:
        started = time.perf_counter()
        bases = {"programme_plan": bases_of(outcome["plans"]["programme"], tree, rep, cfg,
                                            settings, outcome["architecture"]),
                 "controller_plan": bases_of(outcome["plans"]["automaton"], tree, rep, cfg,
                                             settings, outcome["architecture"])}
        bases["decomposition"] = decompose(free, bases, standing)
        bases["seconds"] = round(time.perf_counter() - started, 1)
        record("bases", bases)

    for name, plant in (fixed or {}).items():
        started = time.perf_counter()
        held = costed(f"fixed_{name}", tree, rep, cfg, settings, fixed_root=plant,
                      name=name)
        stored = _outcome_json(held, tree, cfg, base)
        stored["fixed_root"] = plant
        stored["seconds"] = round(time.perf_counter() - started, 1)
        record(f"fixed_{name}", stored)

    if regimes:
        root = min(tree.nodes)
        for child in tree.children[root]:
            started = time.perf_counter()
            sub, sub_rep, mass = regime_subtree(tree, rep, child)
            held = costed(f"regime_{child}", sub, sub_rep, cfg, settings,
                          name=f"regime {child}")
            stored = _outcome_json(held, sub, cfg, base)
            data = tree.node_data[child]
            stored.update({"regime_node": int(child), "mass": mass,
                           "connection": data.connection, "growth": data.trajectory,
                           "cost": data.cost_scenario, "nodes": len(sub.nodes),
                           "seconds": round(time.perf_counter() - started, 1)})
            record(f"regime_{child}", stored)
    return head


# --------------------------------------------------------------------------------------
# Roots held out of their sample (point 45 of the design's section 14)


def _same_plant(a: dict, b: dict, tolerance: float = 1e-9) -> bool:
    return all(abs(float(a.get(part, 0.0)) - float(b.get(part, 0.0))) <= tolerance
               for part in CAPACITIES)


def stored_roots(sources: list[tuple[str, Path, list[int]]]) -> dict[str, dict]:
    """The controller's roots that seed summaries store, each distinct root once.

    ``sources`` holds a label, a summary and the seeds whose free tree's root is read: the
    controller's, after the descent, which is the root a plan would build. A root is named
    ``<label>_<seed>``. A root stored by several seeds is held once, under the first seed's
    name, and ``stands_for`` lists every name it stands for, so that a matrix of roots
    against trees holds no root twice.
    """
    roots: dict[str, dict] = {}
    for label, path, seeds in sources:
        stored = json.loads(Path(path).read_text())
        for seed in seeds:
            row = stored["seeds"][str(int(seed))]
            plant = {part: float(row["free"]["automaton"]["root"].get(part, 0.0))
                     for part in CAPACITIES}
            name = f"{label}_{int(seed)}"
            origin = {"summary": Path(path).name, "seed": int(seed)}
            same = next((k for k, r in roots.items() if _same_plant(r["plant"], plant)),
                        None)
            if same is not None:
                roots[same]["stands_for"].append(name)
                roots[same]["from"].append(origin)
                continue
            roots[name] = {"plant": plant, "stands_for": [name], "from": [origin]}
    return roots


def tree_configuration(stored: dict, seed: int, solver: str | None = None,
                       settings: ProjectSettings | None = None) -> ModelConfig:
    """The configuration a seed summary's trees were drawn and solved under.

    Read from the summary's ``config``; a summary written before ``regime_features``
    existed was reduced on all the channels, the only description of the time. Refused when
    the summary's calendar, fan or branching is not the one the configuration builds,
    since the tree drawn would then not be the tree stored.
    """
    config = stored["config"]
    settings = settings or project(stored.get("site", "Samionta"),
                                   bool(stored.get("brownfield", False)))
    cfg = configuration(stored.get("site", "Samionta"), seed, settings,
                        solver or config["solver"], int(config["n_rep_days"]),
                        int(config["n_mc_paths"]), fuel_line=config.get("fuel_line"),
                        regime_sampling=config.get("regime_sampling"),
                        regime_features=config.get("regime_features", "all"),
                        regime_reduction=config.get("regime_reduction", "sampled"),
                        regime_axis_weights=config.get("regime_axis_weights"),
                        regime_branch_paths=config.get("regime_branch_paths", "medoid"))
    for key, mine in (("stage_years", list(cfg.stage_years)),
                      ("branching", list(cfg.branching)), ("fan", list(cfg.fan())),
                      ("regime_branches", cfg.regime_branches)):
        if key in config and config[key] != mine:
            raise SystemExit(f"the summary's trees were drawn with {key} {config[key]}, "
                             f"and this configuration draws {mine}")
    return cfg


def check_tree(tree: ScenarioTree, stored_row: dict) -> None:
    """Refuse a redrawn tree that is not the tree a summary stores for that seed.

    The regimes below the root, their masses and futures, the distortion of the reduction
    and every node's probability must come back as stored: a root held on another tree
    than the one it is compared on would be compared across scenario sets.
    """
    head = stored_row.get("tree", {})
    mine = regimes_of(tree)
    if head.get("regimes") is not None and mine != head["regimes"]:
        raise SystemExit(f"the tree drawn keeps the regimes {mine}, the summary stores "
                         f"{head['regimes']}")
    distortion = head.get("distortion")
    drawn = getattr(tree, "distortion", None)
    if distortion is not None and drawn is not None:
        for key, value in distortion.items():
            other = drawn.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if other is None or not math.isclose(float(value), float(other),
                                                     rel_tol=1e-9, abs_tol=1e-12):
                    raise SystemExit(f"the tree drawn has distortion {key} {other}, the "
                                     f"summary stores {value}")
    for row in stored_row.get("nodes", []) or []:
        node = int(row["node"])
        if node not in tree.prob or not math.isclose(float(tree.prob[node]),
                                                     float(row["probability"]),
                                                     rel_tol=1e-9, abs_tol=1e-12):
            raise SystemExit(f"node {node} of the tree drawn does not carry the stored "
                             "probability")


def hold_roots(site: str, seed: int, brownfield: bool, cfg: ModelConfig,
               settings: ProjectSettings, roots: dict[str, dict],
               keep: Path | None = None, record=None, done: frozenset[str] = frozenset(),
               stored_row: dict | None = None, accept_stopped: bool = False) -> list[str]:
    """Each root held on one seed's tree, as ``--fixed`` holds a plant (point 45).

    The root is fixed, the recourse is re-optimised by the programme (``cost_tree`` with
    ``fixed_root``, at the tree's own tolerance), and the cost under the controller is read
    after the descent with the root pinned, as for a free tree. Every root held here sees
    the same tree, drawn once: the same paths, the same regimes and the same representative
    days, so that two roots are compared on common random numbers. The tree is checked
    against ``stored_row``, the summary's record of that seed, before anything is solved.

    ``done`` names the parts already recorded (``held_<root>``), which are skipped; a root
    whose programme stopped above its tolerance is recorded as ``refused_<root>`` and the
    next root is held. Returns the roots held.
    """
    import gc

    from ..solve import StoppedSolve

    record = record or (lambda key, value: None)
    todo = [name for name in roots if f"held_{name}" not in done]
    if not todo:
        return []
    base = installed_base(getattr(settings, "installed", None))
    tree, rep, built = draw(cfg, settings, keep)
    if stored_row is not None:
        check_tree(tree, stored_row)
    print(f"  {site}, seed {seed}: {len(tree.nodes)} nodes, {len(tree.leaves)} leaves, "
          f"drawn in {built:.0f} s; {len(todo)} roots to hold", flush=True)
    record("tree", {"site": site, "seed": seed, "brownfield": brownfield,
                    "nodes": len(tree.nodes), "leaves": len(tree.leaves),
                    "regimes": regimes_of(tree), "seconds_building": round(built, 1),
                    "distortion": getattr(tree, "distortion", None),
                    "checked_against_stored": stored_row is not None})
    held_now = []
    for name in todo:
        started = time.perf_counter()
        plant = roots[name]["plant"]
        try:
            held = cost_tree(tree, rep, cfg, settings, fixed_root=plant, name=name,
                             accept_stopped=accept_stopped)
        except StoppedSolve as stopped:
            record(f"refused_{name}", stopped.solution.record())
            print(f"    {name}: refused, {stopped}", flush=True)
            continue
        stored = _outcome_json(held, tree, cfg, base)
        stored["fixed_root"] = plant
        stored["stands_for"] = list(roots[name]["stands_for"])
        stored["seconds"] = round(time.perf_counter() - started, 1)
        record(f"held_{name}", stored)
        held_now.append(name)
        del held, stored
        gc.collect()
    return held_now


def derive_out_of_sample(stored: dict, trees_of: dict | None = None) -> dict:
    """The matrix of roots against trees, read in paired differences on each tree.

    On each tree, each root's cost under the controller minus that of the tree's own root,
    held by the same procedure (the diagonal), in dollars and per cent, beside the gap the
    programme of each cell stopped at; for each root its mean over the trees with its
    Student interval (Kaut and Wallace 2007, section 5; Mak, Morton and Wood 1999); the
    cells where a root beats the tree's own; and, when the trees' summary is given, the
    diagonal against the free tree it stores, which is what the descent leaves between a
    root found free and the same root held.
    """
    roots = stored.get("roots", {})
    source = stored.get("trees_of")
    own = {}
    for name, root in roots.items():
        for origin in root["from"]:
            if origin["summary"] == source:
                own[str(origin["seed"])] = name
    table: dict = {}
    beats = []
    for seed, row in sorted(stored.get("seeds", {}).items(), key=lambda kv: int(kv[0])):
        cells = {k[len("held_"):]: v for k, v in row.items() if k.startswith("held_")}
        mine = own.get(seed)
        reference = cells.get(mine)
        here = {"own_root": mine, "regimes": row.get("tree", {}).get("regimes"),
                "cells": {}}
        for name, cell in cells.items():
            solve = cell["programme"].get("solve", {})
            a = float(cell["automaton"]["expected_usd"])
            entry = {"automaton_usd": a,
                     "programme_usd": float(cell["programme"]["expected_usd"]),
                     "programme_bound_usd": float(cell["programme"]["bound_usd"]),
                     "programme_gap": solve.get("mip_gap"),
                     "programme_gap_usd": (float(cell["programme"]["expected_usd"])
                                           - float(cell["programme"]["bound_usd"])),
                     "programme_tolerance": solve.get("tolerance"),
                     "above_tolerance": solve.get("above_tolerance"),
                     "automaton_root": cell["automaton"]["root"]}
            if reference is not None:
                ref = float(reference["automaton"]["expected_usd"])
                entry["minus_own_usd"] = a - ref
                entry["minus_own_pct"] = 100.0 * (a - ref) / ref
                entry["programme_minus_own_usd"] = (
                    float(cell["programme"]["expected_usd"])
                    - float(reference["programme"]["expected_usd"]))
                if name != mine and a < ref:
                    beats.append({"tree": int(seed), "root": name,
                                  "by_usd": ref - a, "by_pct": 100.0 * (ref - a) / ref})
            here["cells"][name] = entry
        if trees_of is not None and reference is not None:
            free = trees_of.get("seeds", {}).get(seed, {}).get("free")
            if free is not None:
                f = float(free["automaton"]["expected_usd"])
                held_cost_ = float(reference["automaton"]["expected_usd"])
                here["diagonal_against_free"] = {
                    "free_automaton_usd": f, "held_automaton_usd": held_cost_,
                    "held_minus_free_usd": held_cost_ - f,
                    "held_minus_free_pct": 100.0 * (held_cost_ - f) / f,
                    "free_programme_usd": float(free["programme"]["expected_usd"]),
                    "held_programme_usd": float(reference["programme"]["expected_usd"]),
                    "same_root_after_descent": _same_plant(free["automaton"]["root"],
                                                           reference["automaton"]["root"])}
        table[seed] = here
    per_root = {}
    for name in roots:
        usd = [t["cells"][name]["minus_own_usd"] for t in table.values()
               if name in t["cells"] and "minus_own_usd" in t["cells"][name]]
        pct = [t["cells"][name]["minus_own_pct"] for t in table.values()
               if name in t["cells"] and "minus_own_pct" in t["cells"][name]]
        cost = [t["cells"][name]["automaton_usd"] for t in table.values()
                if name in t["cells"]]
        per_root[name] = {"plant": roots[name]["plant"], "array_kw": _array(roots[name]["plant"]),
                          "minus_own_usd": spread(usd), "minus_own_pct": spread(pct),
                          "automaton_usd": spread(cost)}
    # Each root against the root of lowest mean cost, tree by tree on the trees both were held
    # on: the paired comparison of two fixed roots on common trees (Mak, Morton and Wood 1999),
    # where the difference to the tree's own root compares against a root that moves with the
    # tree.
    means = {name: r["automaton_usd"]["mean"] for name, r in per_root.items()
             if r["automaton_usd"]}
    lowest = min(means, key=means.get) if means else None
    if lowest is not None:
        for name in per_root:
            pairs = [(t["cells"][name]["automaton_usd"], t["cells"][lowest]["automaton_usd"])
                     for t in table.values() if name in t["cells"] and lowest in t["cells"]]
            per_root[name]["minus_lowest_mean_usd"] = spread([a - b for a, b in pairs])
            per_root[name]["minus_lowest_mean_pct"] = spread([100.0 * (a - b) / b
                                                              for a, b in pairs])
    return {"by_tree": table, "by_root": per_root, "beats_own_root": beats,
            "lowest_mean_root": lowest}


# --------------------------------------------------------------------------------------
# The bench's single year: what the compression to 64 days alone moves


def bench_year_compression(site: str = "Samionta", n_rep_days: int = 64,
                           certificate: Path | None = None) -> dict:
    """The certified plant of the bench year on 64 representative days and on the year.

    The same anticipative dispatch, the one the certificate's bound solves
    (``lower_bound.cost_optimal_dispatch``), its plant held, run once on the whole year and
    once on the year's 64 representative days, rolled to sunrise and weighted by their
    clusters as the programme reduces a node's year. A single year has one reduction, so
    the root's weights are its own and only the compression is left between the two.
    """
    from types import SimpleNamespace

    from ..demand.connection import plan as connection_plan
    from ..instances import build_site_year
    from ..resource.yield_model import module_from
    from ..settings import default_settings
    from ..sites import get_site
    from .certify import (Lattice, _grid_capital_usd_yr, _grid_link, _infrastructure_usd_yr,
                          certified_year, growth_trajectory)
    from .lower_bound import CapacityBox, Economics, cost_optimal_dispatch
    from .simulator import BatteryModel, Capacities, GeneratorModel

    settings = default_settings()
    settings.site = site
    connection = connection_plan(get_site(site), settings, brownfield=False)
    schedule = connection.schedule(settings.connection.trajectory)
    trajectory = growth_trajectory(site, connection, None)
    year0_age = (connection.year0_age if connection.year0_age is not None
                 else settings.maturity_months)
    plan_year, village_age = certified_year(year0_age, ModelConfig.node_year,
                                            settings.economics.horizon_years)
    instance = build_site_year(
        site, 2025, trajectory=trajectory, maturity_months=village_age,
        network_loss_fraction=settings.infrastructure.network_loss_fraction,
        module=module_from(settings.photovoltaic), chemistry=settings.battery.chemistry,
        connection=schedule, productive_scale=settings.productive_intensity_scale)

    certificate = certificate or (
        RESULTS_DIR / f"summary_certification_{site.lower()}_{trajectory}_mixed"
                      f"_m{village_age}_voll"
                      f"{settings.economics.value_of_lost_load_usd_kwh:g}"
                      f"_c{settings.connection.trajectory}.json")
    stored = json.loads(certificate.read_text())

    lattice = Lattice.around(instance, settings)
    economics = Economics.from_settings(
        settings, architecture=lattice.architecture,
        min_service_fraction=settings.economics.min_service_fraction,
        grid_connection_usd_yr=_grid_capital_usd_yr(settings),
        grid_import_usd_kwh=settings.grid.import_usd_kwh if settings.grid.connected else 0.0,
        grid_export_usd_kwh=settings.grid.export_usd_kwh if settings.grid.connected else 0.0,
        infrastructure_usd_yr=_infrastructure_usd_yr(settings),
        battery_spec=settings.battery)
    battery = BatteryModel.from_spec(settings.battery)
    biggest = max(settings.generators, key=lambda g: g.rating_kw)
    generator = GeneratorModel.from_spec(biggest, settings.economics.diesel_price_usd_l)
    grid = _grid_link(instance, settings)

    rep = reduce_to_rep_days(instance, n_rep_days)
    flat = rep.flat()
    compressed = SimpleNamespace(demand_kw=flat["demand_kw"],
                                 specific_yield=flat["specific_yield"],
                                 usable_fraction=flat["usable_fraction"],
                                 self_discharge=flat["self_discharge"])
    scale = 8760.0 / instance.demand_kw.size

    def cost(plant: dict, year, weights) -> float:
        capacities = Capacities(pv_kw=plant["pv_kw"], battery_kwh=plant["battery_kwh"],
                                inverter_kw=plant["inverter_kw"],
                                generator_kw=plant["generator_kw"],
                                pv_ac_kw=plant.get("pv_ac_kw", 0.0),
                                architecture="mixed")
        return float(cost_optimal_dispatch(
            year, CapacityBox.at(capacities), economics, battery, generator,
            relax_commitment=True, weights=weights, terminal="free",
            initial_soc_fraction=battery.initial_soc_fraction, grid=grid,
            coupling=settings.coupling).value)

    def lattice_optimum(year, weights) -> dict:
        """The certificate's bound: the best plant of the lattice under the same dispatch.

        Solved as ``certify._best_cost_optimal`` solves it, the catalogue handed over as a
        selection and each set on its own line (the catalogue's line below every set before
        session 4 decies); at a plant held, the line is that plant's own unit's.
        """
        from .certify import _Box, _field_bounds

        whole = CapacityBox(
            battery_kwh=(lattice.n_batt[0] * lattice.batt_unit_kwh,
                         lattice.n_batt[1] * lattice.batt_unit_kwh),
            inverter_kw=(lattice.n_inv[0] * lattice.inv_unit_kw,
                         lattice.n_inv[1] * lattice.inv_unit_kw),
            generator_kw=(min(lattice.generator_ratings), max(lattice.generator_ratings)),
            **_field_bounds(lattice, _Box(-np.inf, lattice.n_pv, lattice.n_batt,
                                          lattice.n_inv, lattice.generator_ratings,
                                          lattice.n_pv_ac)),
            architecture=lattice.architecture)
        solved = cost_optimal_dispatch(
            year, whole, economics, battery, generator, relax_commitment=True,
            weights=weights, terminal="free",
            initial_soc_fraction=battery.initial_soc_fraction,
            integer_units=(lattice.pv_unit_kw, lattice.batt_unit_kwh, lattice.inv_unit_kw),
            generator_ratings=lattice.generator_ratings, grid=grid,
            coupling=lattice.coupling)
        c = solved.capacities
        return {"value_usd_yr": float(solved.value),
                "plant": {"pv_kw": float(c.pv_kw), "pv_ac_kw": float(c.pv_ac_kw),
                          "battery_kwh": float(c.battery_kwh),
                          "inverter_kw": float(c.inverter_kw),
                          "generator_kw": float(c.generator_kw)}}

    out = {"site": site, "plan_year": plan_year, "village_age_months": village_age,
           "trajectory": trajectory, "n_rep_days": n_rep_days,
           "certificate": certificate.name,
           "z_rule_usd_yr": stored["z_rule_usd_yr"], "z_opt_usd_yr": stored["z_opt_usd_yr"],
           "energy_year_kwh": float(instance.demand_kw.sum()),
           "energy_64_days_kwh": float((rep.demand.sum(axis=1) * rep.weight).sum()) * scale,
           "plants": {}}
    for name, plant in (("certified", stored["design"]),
                        ("cost_optimal", stored["design_opt"])):
        whole = cost(plant, instance, np.full(instance.demand_kw.size, scale))
        days = cost(plant, compressed, flat["weights"] * scale)
        out["plants"][name] = {"plant": plant, "whole_year_usd_yr": whole,
                               "days_64_usd_yr": days,
                               "compression_usd_yr": days - whole,
                               "compression_pct": 100.0 * (days - whole) / whole}
    certified = out["plants"]["certified"]
    certified["controller_whole_year_usd_yr"] = stored["z_rule_usd_yr"]
    certified["controller_over_64_days_pct"] = (
        100.0 * (stored["z_rule_usd_yr"] - certified["days_64_usd_yr"])
        / certified["days_64_usd_yr"])
    certified["controller_over_whole_year_pct"] = (
        100.0 * (stored["z_rule_usd_yr"] - certified["whole_year_usd_yr"])
        / certified["whole_year_usd_yr"])
    whole = lattice_optimum(instance, np.full(instance.demand_kw.size, scale))
    days = lattice_optimum(compressed, flat["weights"] * scale)
    out["lattice_optimum"] = {
        "whole_year": whole, "days_64": days,
        "compression_pct": 100.0 * (days["value_usd_yr"] - whole["value_usd_yr"])
        / whole["value_usd_yr"],
        "whole_year_minus_certificate_z_opt_usd_yr":
            whole["value_usd_yr"] - stored["z_opt_usd_yr"]}
    return out


# --------------------------------------------------------------------------------------
# What the seeds say together


def spread(values: list[float]) -> dict | None:
    """Mean, sample standard deviation and range of one figure over the seeds.

    With two seeds or more, the 95 % Student interval of the mean as well, which is what
    the manuscript quotes: its half-width is ``t`` at ``n - 1`` degrees of freedom times
    the standard error, 2.776 times it on five seeds and 2.093 times it on twenty.
    """
    values = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not values:
        return None
    mean = sum(values) / len(values)
    sd = (math.sqrt(sum((v - mean) ** 2 for v in values) / (len(values) - 1))
          if len(values) > 1 else 0.0)
    out = {"n": len(values), "mean": mean, "sd": sd, "min": min(values),
           "max": max(values)}
    if len(values) > 1:
        from scipy.stats import t as student

        quantile = float(student.ppf(0.975, len(values) - 1))
        half = quantile * sd / math.sqrt(len(values))
        out.update({"t_95": quantile, "ci95_half_width": half,
                    "ci95": [mean - half, mean + half]})
    return out


def _array(root: dict) -> float:
    return float(root["pv_kw"]) + float(root.get("pv_ac_kw", 0.0))


def _seed_rows(stored: dict) -> dict[int, dict]:
    return {int(s): v for s, v in sorted(stored.get("seeds", {}).items(),
                                         key=lambda kv: int(kv[0]))}


def derive_seeds(stored: dict, value_of_tree: dict | None = None,
                 stored_tree: dict | None = None) -> dict:
    """The tables of one summary, per seed, with their mean and spread.

    ``value_of_tree`` is session 4 quater's summary, read for seed 0's held roots where this
    summary does not hold them; ``stored_tree`` a stored tree summary (``summary_tree_*``),
    read for seed 0's plans of a village with its plant where this summary does not hold
    them.
    """
    rows = _seed_rows(stored)
    out: dict = {"seeds": sorted(rows)}

    # The price of the controller over the plan, on each basis.
    price = {}
    for seed, row in rows.items():
        bases = row.get("bases")
        if not bases:
            continue
        d = bases["decomposition"]
        price[str(seed)] = {k: d[k] for k in (
            "price_stored_pct", "price_on_programme_basis_pct", "price_on_whole_year_pct",
            "price_stored_usd", "price_on_programme_basis_usd", "price_on_whole_year_usd",
            "steps_pct", "steps_usd", "check_programme_basis_reproduces_objective_usd")}
        price[str(seed)]["controller_plan"] = bases["controller_plan"]["expected_usd"]
        price[str(seed)]["programme_plan"] = bases["programme_plan"]["expected_usd"]
        price[str(seed)]["controller_on_programme_plan_usd"] = d[
            "controller_on_programme_plan_usd"]
        whole = bases["programme_plan"]["expected_usd"]["whole_year"]
        price[str(seed)]["controller_at_programme_plant_on_whole_year_pct"] = (
            100.0 * (d["controller_on_programme_plan_usd"] - whole)
            / max(whole + d["standing_plant_usd"], 1.0))
    if price:
        out["price"] = {"by_seed": price, "spread": {
            key: spread([p[key] for p in price.values()])
            for key in ("price_stored_pct", "price_on_programme_basis_pct",
                        "price_on_whole_year_pct",
                        "controller_at_programme_plant_on_whole_year_pct")}}
        out["price"]["spread"].update({
            f"step_{key}": spread([p["steps_pct"][key] for p in price.values()])
            for key in next(iter(price.values()))["steps_pct"]})

    # The tree on each seed: root, expected cost, the share that extends at each milestone.
    trees = {}
    for seed, row in rows.items():
        free = row.get("free")
        if free is None:
            continue
        here = {}
        for oracle in ("programme", "automaton"):
            block = free[oracle]
            here[oracle] = {"expected_usd": block["expected_usd"], "root": block["root"],
                            "array_kw": _array(block["root"]),
                            "year_0_added": block["milestones"]["year_0_added"],
                            "milestones": {y: {"futures": m["futures"], "mass": m["mass"],
                                               "expected_added": m["expected_added"],
                                               "largest_added": m["largest_added"]}
                                           for y, m in block["milestones"]["milestones"]
                                           .items()},
                            "never": block["milestones"]["never"]}
        # Against the programme's dual bound where the tree stored one (session 4
        # quattuordecies, part F3), its best plan otherwise.
        anchor = float(free["programme"].get("bound_usd", free["programme"]["expected_usd"]))
        here["price_pct"] = (100.0 * (free["automaton"]["expected_usd"] - anchor)
                             / max(anchor + free.get("standing_plant_usd", 0.0), 1.0))
        here["regimes"] = row.get("tree", {}).get("regimes")
        if row.get("nodes"):
            for oracle in ("programme", "automaton"):
                here[oracle]["plants"] = plants_by_year(row["nodes"], oracle)
        trees[str(seed)] = here
    if stored_tree is not None and "0" not in trees:
        trees["0"] = _from_stored_tree(stored_tree, stored)
    if trees:
        out["trees"] = {"by_seed": trees}
        sp = {}
        for oracle in ("programme", "automaton"):
            full = [t[oracle] for t in trees.values() if "root" in t[oracle]]
            sp[oracle] = {
                "expected_usd": spread([t[oracle]["expected_usd"] for t in trees.values()]),
                "array_kw": spread([t["array_kw"] for t in full]),
                "battery_kwh": spread([t["root"]["battery_kwh"] for t in full]),
                "inverter_kw": spread([t["root"]["inverter_kw"] for t in full]),
                "generator_kw": spread([t["root"]["generator_kw"] for t in full]),
                "added_array_kw": spread([t["year_0_added"]["pv_kw"]
                                          + t["year_0_added"]["pv_ac_kw"] for t in full]),
                "added_battery_kwh": spread([t["year_0_added"]["battery_kwh"]
                                             for t in full]),
                "never_mass": spread([t["never"]["mass"] for t in full]),
                "mass_by_milestone": {
                    y: spread([t["milestones"][y]["mass"] for t in full])
                    for y in (full[0]["milestones"] if full else {})},
            }
        sp["price_pct"] = spread([t["price_pct"] for t in trees.values()
                                  if t.get("price_pct") is not None])
        out["trees"]["spread"] = sp

    # The value of the stochastic solution (VSS), paired on each seed's own scenario set.
    vss = {}
    for seed, row in rows.items():
        free = row.get("free")
        if free is None:
            continue
        held = {k[len("fixed_"):]: v for k, v in row.items() if k.startswith("fixed_")}
        if not held and seed == 0 and value_of_tree is not None:
            cases = value_of_tree["cases"]
            held = {"certified_central": cases["fixed_certified_central"],
                    "mean_value": cases["fixed_mean_value"]}
        here = {}
        for name, case in held.items():
            here[name] = {}
            for oracle in ("programme", "automaton"):
                rp = float(free[oracle]["expected_usd"])
                eev = float(case[oracle]["expected_usd"])
                here[name][oracle] = {"RP": rp, "EEV": eev, "VSS_usd": eev - rp,
                                      "VSS_pct": 100.0 * (eev - rp) / rp}
        if here:
            vss[str(seed)] = here
    if vss:
        names = sorted({n for v in vss.values() for n in v})
        out["value_of_tree"] = {"by_seed": vss, "spread": {
            name: {oracle: spread([v[name][oracle]["VSS_pct"] for v in vss.values()
                                   if name in v])
                   for oracle in ("programme", "automaton")} for name in names}}

    # The EVPPI on the regime, on the trees cut at their root.
    knowing = {}
    for seed, row in rows.items():
        cut = {k: v for k, v in row.items() if k.startswith("regime_")}
        free = row.get("free")
        if not cut or free is None:
            continue
        here = {"regimes": {}}
        for key, sub in sorted(cut.items()):
            here["regimes"][key] = {
                "mass": sub["mass"], "connection": sub["connection"],
                "growth": sub["growth"], "cost": sub["cost"],
                "programme": {"expected_usd": sub["programme"]["expected_usd"],
                              "root": sub["programme"]["root"]},
                "automaton": {"expected_usd": sub["automaton"]["expected_usd"],
                              "root": sub["automaton"]["root"]}}
        for oracle in ("programme", "automaton"):
            weighted = sum(s["mass"] * s[oracle]["expected_usd"] for s in cut.values())
            rp = float(free[oracle]["expected_usd"])
            here[oracle] = {"RP": rp, "regimes_known": weighted,
                            "value_usd": rp - weighted,
                            "value_pct": 100.0 * (rp - weighted) / rp,
                            "ordering_holds": weighted <= rp + 1e-6}
        knowing[str(seed)] = here
    if knowing:
        out["value_of_knowing_the_regime"] = knowing
    return out


def _from_stored_tree(stored_tree: dict, stored: dict) -> dict:
    """Seed 0 of a village with its plant, read from its stored tree summary.

    Only the controller's plans are stored there, so the programme's side carries its
    expected cost and nothing else.
    """
    from types import SimpleNamespace

    per_node = stored_tree["per_node"]
    nodes = [r["node"] for r in per_node]
    parent = {r["node"]: r["parent"] for r in per_node}
    children = {n: [m for m in nodes if parent[m] == n] for n in nodes}
    tree = ScenarioTree(nodes=nodes, stage={r["node"]: r["stage"] for r in per_node},
                        parent=parent, children=children,
                        prob={r["node"]: r["probability"] for r in per_node},
                        leaves=[n for n in nodes if not children[n]],
                        invests={r["node"]: False for r in per_node
                                 if r["stage"] == 0 and r["parent"] is not None})
    plans = {r["node"]: SimpleNamespace(**{k: float(r.get(k, 0.0)) for k in CAPACITIES})
             for r in per_node}
    base = installed_base(reference_plant(stored["site"]) if stored.get("brownfield")
                          else None)
    milestones = by_milestone(plans, tree, ModelConfig(), base)
    expected = stored_tree["expected"]
    root = {k: float(stored_tree["root_plan"][k]) for k in CAPACITIES}
    automaton = {"expected_usd": expected["expected_rule_cost_usd"], "root": root,
                 "array_kw": _array(root), "year_0_added": milestones["year_0_added"],
                 "milestones": milestones["milestones"], "never": milestones["never"]}
    programme = {"expected_usd": expected["expected_optimal_cost_usd"],
                 "plans_not_stored": True}
    if expected.get("price_against") == "dual_bound":
        programme["bound_usd"] = expected["programme_bound_usd"]
    return {"programme": programme,
            "automaton": automaton,
            "price_pct": expected["price_of_heuristic_pct"],
            "from": "stored tree summary, the controller's plans"}


# --------------------------------------------------------------------------------------
# Where the results go


def merge(target: Path, sources: list[Path]) -> dict:
    """Copy into ``target`` the seeds of ``sources`` it does not hold, and derive them all.

    What a study on more seeds needs when the first seeds are already stored under another
    name: the stored summary stays as it is, and the new one holds every seed, each copied
    seed noted with the file it came from, with the tables derived over all of them.
    """
    def change(stored: dict) -> None:
        seeds = stored.setdefault("seeds", {})
        copied = stored.setdefault("seeds_copied_from", {})
        for source in sources:
            for seed, row in json.loads(Path(source).read_text()).get("seeds", {}).items():
                if seed not in seeds:
                    seeds[seed] = row
                    copied[seed] = Path(source).name
        derived = derive_seeds(stored)
        # The EVPPI is kept seed by seed in the derived tables; its spread over the seeds is
        # written beside them, under its own key, so that a reader of the table by seed
        # finds what it always found.
        knowing = derived.get("value_of_knowing_the_regime")
        if knowing:
            derived["value_of_knowing_the_regime_spread"] = {
                oracle: spread([v[oracle]["value_pct"] for v in knowing.values()])
                for oracle in ("programme", "automaton")}
        stored["derived"] = derived
    _update(target, change)
    return json.loads(target.read_text())


def summary_path(site: str, brownfield: bool, directory: Path | None = None) -> Path:
    return (directory or RESULTS_DIR) / (f"summary_seeds_{site.lower()}"
                                         f"{'_brownfield' if brownfield else ''}.json")


def _update(path: Path, change) -> None:
    """Read, change and write a summary under a lock, two jobs writing the same file."""
    lock = Path(tempfile.gettempdir()) / f"{path.name}.lock"
    with lock.open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        stored = json.loads(path.read_text()) if path.exists() else {}
        change(stored)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(stored, indent=2), encoding="utf-8")
        fcntl.flock(handle, fcntl.LOCK_UN)


#: The bench year's certificate, whose plant is the first the root is held at.
BENCH_CERTIFICATE = "summary_certification_samionta_central_mixed_m48_voll1_ccentral.json"


def held_plants(source: Path | None = None,
                certificate: Path | None = None) -> dict[str, dict]:
    """The two plants the root is held at, read where the VSS study (``tree_value``) reads them.

    The bench year's certified plant, from its certificate, and the root of the mean-value
    problem's programme, from the VSS study's ``mean_value`` case: the plants its
    ``fixed_certified_central`` and ``fixed_mean_value`` cases hold, read at their sources
    so that the mean-value plant can be taken before those cases are run.
    """
    source = source or RESULTS_DIR / "summary_value_of_tree_samionta.json"
    certificate = certificate or RESULTS_DIR / BENCH_CERTIFICATE
    design = json.loads(certificate.read_text())["design"]
    mean = json.loads(source.read_text())["cases"]["mean_value"]["programme"]["root"]
    return {"certified_central": {part: float(design.get(part, 0.0)) for part in CAPACITIES},
            "mean_value": {part: float(mean.get(part, 0.0)) for part in CAPACITIES}}


def main(argv: list[str] | None = None) -> int:
    defaults = ModelConfig()
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("question", choices=["tree", "bench-year", "summary", "merge"])
    parser.add_argument("--site", default="Samionta")
    parser.add_argument("--brownfield", action="store_true")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--basis", action="store_true",
                        help="cost both plans on the two bases")
    parser.add_argument("--fixed", action="store_true",
                        help="hold the root at the bench year's certified plant and at the "
                             "mean-value plant")
    parser.add_argument("--held-from", type=Path, default=None,
                        help="the VSS study's summary (tree_value) to read the mean-value plant "
                             "from (default: the one in results/)")
    parser.add_argument("--regimes", action="store_true",
                        help="cut the tree at the root into its regimes")
    parser.add_argument("--keep", type=Path, default=None,
                        help="a file to keep the drawn tree in, and to read it back from")
    parser.add_argument("--rep-days", type=int, default=defaults.n_rep_days)
    parser.add_argument("--mc-paths", type=int, default=defaults.n_mc_paths)
    parser.add_argument("--solver", default=defaults.solver)
    parser.add_argument("--fuel-line", default=defaults.fuel_line, choices=["own", "catalogue"],
                        help="how the programme costs a node's fuel: each set on its own "
                             "line, or every set on the catalogue's, as the trees stored "
                             "before session 4 decies were solved")
    parser.add_argument("--regime-sampling", default=defaults.regime_sampling,
                        choices=["monte_carlo", "stratified"],
                        help="draw the regimes path by path, as every stored tree was "
                             "drawn, or give each its share of the paths and its exact "
                             "probability")
    parser.add_argument("--regime-features", default=defaults.regime_features,
                        choices=["all", "without_climate"],
                        help="the channels the regimes are reduced on: all the stage "
                             "channels, or without the resource and the correlation, which "
                             "the regime does not set (a diagnostic)")
    parser.add_argument("--regime-reduction", default=defaults.regime_reduction,
                        choices=["sampled", "definition"],
                        help="reduce the regimes on the means of their sampled paths, as "
                             "every stored tree, or on their levels on each axis at their "
                             "exact masses, the same on every seed (needs "
                             "--regime-axis-weights)")
    parser.add_argument("--regime-axis-weights", type=float, nargs=3, default=None,
                        metavar=("CONNECTION", "GROWTH", "COST"),
                        help="under --regime-reduction definition: the weight of each axis; "
                             "the branches separate on the heaviest (point 44, the author's "
                             "choice)")
    parser.add_argument("--regime-branch-paths", default=defaults.regime_branch_paths,
                        choices=["medoid", "cluster"],
                        help="under --regime-reduction definition: a branch holds its "
                             "medoid regime's paths, or every regime's of its cluster at "
                             "its exact mass")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--results-dir", type=Path, default=None,
                        help="for summary: the directory holding the summaries to derive, "
                             "and the VSS study and tree summaries they read "
                             "(default: results/)")
    parser.add_argument("--accept-stopped-solve", action="store_true",
                        help="descend from a programme's plan even when its solve stopped "
                             "above its tolerance; each part records its solve either way")
    parser.add_argument("--sources", type=Path, nargs="+", default=[],
                        help="for merge: summaries whose seeds are copied into --out where "
                             "it does not already hold them, the sources left as they are")
    parser.add_argument("--hold-roots", action="append", default=[],
                        metavar="LABEL=SUMMARY:SEEDS",
                        help="for tree: hold on the seed's tree the controller's roots that "
                             "SUMMARY stores for SEEDS (comma-separated), each named "
                             "LABEL_SEED, a root stored twice held once; repeatable. The "
                             "free tree is then not solved (point 45: out-of-sample "
                             "stability)")
    parser.add_argument("--trees-of", type=Path, default=None,
                        help="with --hold-roots: the seed summary whose tree of --seed the "
                             "roots are held on; its configuration is read from it and the "
                             "tree drawn is checked against it")
    parser.add_argument("--hold-only", nargs="+", default=None,
                        help="with --hold-roots: hold these roots only (by name), so that "
                             "each programme can run in a process of its own")
    parser.add_argument("--also-under-controller", action="store_true",
                        help="for tree: price the free tree's plan under the controller as "
                             "well (B late, persistence), from the same programme and "
                             "against the same bound, under the free part's 'under'")
    args = parser.parse_args(argv)

    if args.question == "merge":
        if args.out is None:
            raise SystemExit("merge writes the summary named by --out")
        merge(args.out, args.sources)
        print(f"written {args.out}")
        return 0
    out = args.out or summary_path(args.site, args.brownfield)
    if args.question == "summary":
        directory = args.results_dir or RESULTS_DIR
        value_of_tree = directory / "summary_value_of_tree_samionta.json"
        for site, brownfield in (("Samionta", False), ("Samionta", True),
                                 ("Gbowele", False), ("Gbowele", True)):
            path = summary_path(site, brownfield, directory)
            if not path.exists():
                continue
            tree_file = directory / (f"summary_tree_{site.lower()}"
                                     f"{'_brownfield' if brownfield else ''}.json")

            # The held roots are the bench village's plants, read for its seed 0 alone.
            bench = site == "Samionta" and not brownfield

            def change(stored: dict, tree_file=tree_file, bench=bench) -> None:
                stored["derived"] = derive_seeds(
                    stored,
                    value_of_tree=(json.loads(value_of_tree.read_text())
                                   if value_of_tree.exists() and bench else None),
                    stored_tree=(json.loads(tree_file.read_text())
                                 if tree_file.exists() else None))
            _update(path, change)
            print(f"written {path}")
        return 0
    if args.question == "bench-year":
        result = bench_year_compression(args.site, args.rep_days)
        # The block states its own commit and fuel line: the summary it is written into
        # may hold trees computed at another commit, whose own the file's ``commit`` stays.
        result = {**result, "commit": _head(), "fuel_line": "own"}
        _update(out, lambda s: s.update({"bench_year": result}))
        print(json.dumps(result, indent=2))
        print(f"written {out}")
        return 0

    settings = project(args.site, args.brownfield)
    if args.hold_roots:
        return _main_hold_roots(args, settings, out)
    cfg = configuration(args.site, args.seed, settings, args.solver, args.rep_days,
                        args.mc_paths, fuel_line=args.fuel_line,
                        regime_sampling=args.regime_sampling,
                        regime_features=args.regime_features,
                        regime_reduction=args.regime_reduction,
                        regime_axis_weights=args.regime_axis_weights,
                        regime_branch_paths=args.regime_branch_paths)
    started = time.perf_counter()

    def record(key: str, value) -> None:
        def change(stored: dict) -> None:
            stored.setdefault("site", args.site)
            stored["brownfield"] = args.brownfield
            stored["commit"] = _head()
            stored["config"] = {"n_mc_paths": cfg.n_mc_paths, "n_rep_days": cfg.n_rep_days,
                                "stage_years": list(cfg.stage_years),
                                "branching": list(cfg.branching), "solver": cfg.solver,
                                "regime_branches": cfg.regime_branches,
                                "fan": list(cfg.fan()), "fuel_line": cfg.fuel_line,
                                "regime_sampling": cfg.regime_sampling,
                                "regime_features": cfg.regime_features,
                                **_regime_reduction_record(cfg),
                                "bases": _bases(settings)}
            seed = stored.setdefault("seeds", {}).setdefault(str(args.seed), {})
            seed[key] = value
            seed["seconds_total"] = round(time.perf_counter() - started, 1)
        _update(out, change)
        print(f"  written {key} to {out}", flush=True)

    study(args.site, args.seed, args.brownfield, cfg, settings, basis=args.basis,
          fixed=held_plants(args.held_from) if args.fixed else None, regimes=args.regimes,
          keep=args.keep, record=record, accept_stopped=args.accept_stopped_solve,
          also_under=_also_under(settings, args.also_under_controller))
    return 0


def _also_under(settings: ProjectSettings, controller: bool) -> dict | None:
    """The other strategies a tree's plan is priced under, by name: B, when asked."""
    if not controller:
        return None
    from .certify import CONTROLLER_B_NAME, under_controller_b

    return {CONTROLLER_B_NAME: under_controller_b(settings)}


def _bases(settings: ProjectSettings) -> dict:
    """The strategy and the bases a study was costed on, as a certificate records them: the
    pack's calendar life among them (session 4 septendecies)."""
    from .certify import strategy_record

    return json.loads(json.dumps(strategy_record(settings)))


def _regime_reduction_record(cfg: ModelConfig) -> dict:
    """How the regimes were reduced, recorded only when not as every stored tree was."""
    if cfg.regime_reduction == "sampled":
        return {}
    return {"regime_reduction": cfg.regime_reduction,
            "regime_axis_weights": list(cfg.regime_axis_weights),
            "regime_branch_paths": cfg.regime_branch_paths}


def _parse_hold(spec: str) -> tuple[str, Path, list[int]]:
    """``LABEL=SUMMARY:SEEDS`` read into its three parts."""
    try:
        label, rest = spec.split("=", 1)
        path, seeds = rest.rsplit(":", 1)
        return label, Path(path), [int(s) for s in seeds.split(",") if s.strip()]
    except ValueError as error:
        raise SystemExit(f"--hold-roots takes LABEL=SUMMARY:SEEDS, not {spec!r}") from error


def _main_hold_roots(args, settings: ProjectSettings, out: Path) -> int:
    """``seed_spread tree --hold-roots``: roots held on one seed's tree, cell by cell."""
    if args.trees_of is None:
        raise SystemExit("--hold-roots needs --trees-of, the summary whose tree is held on")
    trees_of = json.loads(args.trees_of.read_text())
    if str(args.seed) not in trees_of.get("seeds", {}):
        raise SystemExit(f"{args.trees_of.name} stores no tree of seed {args.seed}")
    roots = stored_roots([_parse_hold(spec) for spec in args.hold_roots])
    if args.hold_only:
        unknown = set(args.hold_only) - set(roots)
        if unknown:
            raise SystemExit(f"no root is named {sorted(unknown)}; the roots are "
                             f"{sorted(roots)}")
    chosen = {k: v for k, v in roots.items() if not args.hold_only or k in args.hold_only}
    cfg = tree_configuration(trees_of, args.seed, solver=args.solver, settings=settings)
    existing = json.loads(out.read_text()) if out.exists() else {}
    if existing.get("trees_of") not in (None, args.trees_of.name):
        raise SystemExit(f"{out.name} holds roots on the trees of {existing['trees_of']}")
    for name, root in existing.get("roots", {}).items():
        if name in roots and not _same_plant(root["plant"], roots[name]["plant"]):
            raise SystemExit(f"{out.name} holds a root {name} at another plant")
    done = frozenset(existing.get("seeds", {}).get(str(args.seed), {}))
    # What this process spent, added to what the seed's earlier processes recorded.
    clock = [time.perf_counter()]

    def record(key: str, value) -> None:
        def change(stored: dict) -> None:
            stored.setdefault("site", args.site)
            stored["brownfield"] = args.brownfield
            stored["commit"] = _head()
            stored["question"] = ("out-of-sample stability of the root: each root held on "
                                  "each tree, its recourse re-optimised by the programme "
                                  "and its cost under the controller read after the "
                                  "descent (point 45)")
            stored["trees_of"] = args.trees_of.name
            stored.setdefault("roots", {}).update(roots)
            stored["config"] = {"n_mc_paths": cfg.n_mc_paths, "n_rep_days": cfg.n_rep_days,
                                "stage_years": list(cfg.stage_years),
                                "branching": list(cfg.branching), "solver": cfg.solver,
                                "regime_branches": cfg.regime_branches,
                                "fan": list(cfg.fan()), "fuel_line": cfg.fuel_line,
                                "regime_sampling": cfg.regime_sampling,
                                "regime_features": cfg.regime_features,
                                **_regime_reduction_record(cfg),
                                "tree_mip_gap": cfg.tree_gap(),
                                "bases": _bases(settings)}
            seed = stored.setdefault("seeds", {}).setdefault(str(args.seed), {})
            seed[key] = value
            if key.startswith("held_"):
                seed.pop(f"refused_{key[len('held_'):]}", None)
            now = time.perf_counter()
            seed["seconds_total"] = round(seed.get("seconds_total", 0.0) + now - clock[0], 1)
            clock[0] = now
            stored["derived"] = derive_out_of_sample(stored, trees_of)
        _update(out, change)
        print(f"  written {key} to {out}", flush=True)

    held = hold_roots(args.site, args.seed, args.brownfield, cfg, settings, chosen,
                      keep=args.keep, record=record, done=done,
                      stored_row=trees_of["seeds"][str(args.seed)],
                      accept_stopped=args.accept_stopped_solve)
    print(f"held {held or 'nothing new'} on seed {args.seed}'s tree")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
