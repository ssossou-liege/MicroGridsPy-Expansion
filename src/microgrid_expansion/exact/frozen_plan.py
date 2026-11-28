"""What the tree adds over a plan decided once for all: three plans on one tree.

Session 4 septendecies, part D. A committee asks what the tree brings against a plan decided
at year 0 and followed whatever happens. On the tree of one seed, under the project's
strategy and under the programme's cost-optimal dispatch, three plans are costed:

1. *the tree's plan*: the programme's plan (cost-optimal dispatch) and the descent's from it
   (the strategy), as every tree study reads them (``tree_value.cost_tree``);
2. *the frozen plan of the central regime*: the multi-stage plan of the central regime alone
   (connection, growth and cost central, the branch the reduction keeps at their centre),
   decided at year 0 for every milestone and applied as it is in every scenario, with no
   adaptation after year 0. It is the regime's subtree (``seed_spread.regime_subtree``) with
   every investing node of one milestone tied to one decision (``build_model(tied=...)``,
   the machinery of the multi-horizon reading), so that the plan is one plant per milestone,
   optimal in expectation over the central regime's own climate and variability; under the
   strategy, the descent from it with the same ties (``certify_tree(tied=...)``). Each plan
   is then held at every node of the whole tree at its milestone;
3. *the year-4 plant held everywhere*: the certificate of one year's plant (under the
   strategy, its ``design``; under the programme, its ``design_opt``, the year's optimum
   under cost-optimal dispatch), held at every node, never extended.

Under the programme a held plan is costed by one programme over the whole tree with every
investment fixed (``seed_spread.held_cost``); under the strategy by simulating every node
(``tree_oracle.evaluate_plan``). Plan 1 is a lower bound on what any plan costs under the
programme, to the solver's tolerance; under the strategy every value is an upper bound and the
differences are estimates.

Every part writes its record as it ends, and a part already written is not computed again::

    python -m microgrid_expansion.exact.frozen_plan --site Samionta --seed 0 \\
        --keep results/logs_4septendecies/tree_samionta_seed0.pkl --accept-stopped-solve
"""
from __future__ import annotations

import argparse
import gc
import json
import math
import time
from pathlib import Path

from ..config import ModelConfig
from ..paths import RESULTS_DIR
from ..tree.tree_model import ScenarioTree

ARCHITECTURE = "mixed"
PARTS = ("tree", "frozen", "held")
CAPACITIES = ("pv_kw", "pv_ac_kw", "battery_kwh", "inverter_kw", "generator_kw")


def summary_path(site: str) -> Path:
    return RESULTS_DIR / f"summary_frozen_plan_{site.lower()}.json"


def certificate_path(site: str) -> Path:
    """The certificate of one year whose plant plan 3 holds: the reference case of the site."""
    return RESULTS_DIR / (f"summary_certification_{site.lower()}_central_mixed_m48_voll1"
                          "_ccentral.json")


def central_branch(tree: ScenarioTree) -> int:
    """The regime below the root whose connection, growth and cost are all central."""
    root = min(tree.nodes)
    found = [c for c in tree.children[root]
             if (tree.node_data[c].connection, tree.node_data[c].trajectory,
                 tree.node_data[c].cost_scenario) == ("central", "central", "central")]
    if len(found) != 1:
        raise ValueError(f"the tree holds {len(found)} central regimes below its root, not one")
    return int(found[0])


def stage_groups(tree: ScenarioTree) -> list[list[int]]:
    """Every investing node of one milestone, the root apart, as one group to tie.

    Wider than the multi-horizon reading's groups (``tree.multi_horizon.tied_members``),
    which also separate the nodes the grid has reached: a frozen plan is one plant per
    milestone, whatever happens.
    """
    root = min(tree.nodes)
    by_stage: dict[int, list[int]] = {}
    for node in tree.nodes:
        if node != root and tree.invests_at(node):
            by_stage.setdefault(int(tree.stage[node]), []).append(int(node))
    return [sorted(nodes) for _, nodes in sorted(by_stage.items()) if len(nodes) > 1]


def _plant(plan) -> dict[str, float]:
    return {part: float(getattr(plan, part, 0.0)) for part in CAPACITIES}


def by_stage(plans: dict, tree: ScenarioTree) -> dict[int, dict[str, float]]:
    """A frozen plan's plant at each milestone; refused if two nodes of one milestone differ."""
    out: dict[int, dict[str, float]] = {}
    for node in sorted(tree.nodes):
        stage = int(tree.stage[node])
        plant = _plant(plans[node])
        if stage in out:
            if any(abs(out[stage][k] - plant[k]) > 1e-6 for k in CAPACITIES):
                raise ValueError(f"the plan is not frozen: node {node} holds {plant} at "
                                 f"milestone {stage}, another node {out[stage]}")
        else:
            out[stage] = plant
    return out


def spread(stage_plants: dict[int, dict[str, float]], tree: ScenarioTree) -> dict:
    """Every node of a tree holding the plant its milestone's: a frozen plan applied as is."""
    from ..post.extract import NodePlan

    return {node: NodePlan(node=int(node), **stage_plants[int(tree.stage[node])])
            for node in tree.nodes}


def everywhere(plant: dict[str, float], tree: ScenarioTree) -> dict:
    """One plant at every node: built at year 0, never extended."""
    from ..post.extract import NodePlan

    return {node: NodePlan(node=int(node),
                           **{k: float(plant.get(k, 0.0)) for k in CAPACITIES})
            for node in tree.nodes}


def on_modules(plant: dict[str, float], settings) -> dict[str, float]:
    """A plant on the programme's grid of modules, its field total kept.

    A certificate derives its split, filling the battery's bus to its ceiling, which need not
    fall on a module (29.25 kWp behind 22.5 kW); the programme counts each bus in modules.
    The battery's bus is rounded down to a module, still within its ceiling, and the rest of
    the field goes to the load's bus, whose total stays a whole number of modules.
    """
    unit = settings.photovoltaic.unit_kw
    total = plant["pv_kw"] + plant.get("pv_ac_kw", 0.0)
    dc = math.floor(plant["pv_kw"] / unit + 1e-9) * unit
    return {**plant, "pv_kw": dc, "pv_ac_kw": total - dc}


def _branch_costs(tree: ScenarioTree, traces: dict) -> dict[str, dict]:
    """Under the strategy: each regime's expected cost and unserved share, conditional on it."""
    root = min(tree.nodes)
    out = {}
    for child in tree.children[root]:
        data = tree.node_data[child]
        name = f"{data.connection[0]}{data.trajectory[0]}{data.cost_scenario[0]}"
        nodes, queue = [], [child]
        while queue:
            n = queue.pop()
            nodes.append(n)
            queue.extend(tree.children[n])
        mass = float(tree.prob[child])
        weight = {n: float(tree.prob[n] * tree.disc[n] * tree.n_years[n]) for n in nodes}
        cost = sum(weight[n] * traces[n]["annual_cost_usd"] for n in nodes) / mass
        unserved = sum(weight[n] * traces[n]["unserved_kwh"] for n in nodes)
        demand = sum(weight[n] * (traces[n]["unserved_kwh"] + traces[n]["served_kwh"])
                     for n in nodes)
        out[name] = {"node": int(child), "mass": mass, "expected_usd": cost,
                     "unserved_pct": 100.0 * unserved / demand if demand else 0.0}
    return out


def under_strategy(plans: dict, tree: ScenarioTree, rep: dict, settings) -> dict:
    from .tree_oracle import evaluate_plan

    started = time.perf_counter()
    total, traces = evaluate_plan(plans, tree, rep, ARCHITECTURE, settings)
    if not math.isfinite(total):
        return {"expected_usd": None, "feasible": False}
    weight = {n: float(tree.prob[n] * tree.disc[n] * tree.n_years[n]) for n in traces}
    unserved = sum(weight[n] * traces[n]["unserved_kwh"] for n in traces)
    demand = sum(weight[n] * (traces[n]["unserved_kwh"] + traces[n]["served_kwh"])
                 for n in traces)
    fuel = sum(weight[n] * traces[n]["fuel_litres"] for n in traces)
    return {"expected_usd": float(total), "feasible": True,
            "unserved_pct": 100.0 * unserved / demand if demand else 0.0,
            "discounted_fuel_litres": fuel, "by_regime": _branch_costs(tree, traces),
            "seconds": round(time.perf_counter() - started, 1)}


def under_programme(plans: dict, tree: ScenarioTree, rep: dict, cfg: ModelConfig,
                    settings) -> dict:
    from .seed_spread import held_cost

    record = held_cost(plans, tree, rep, cfg, settings, ARCHITECTURE)
    gc.collect()
    return record


def _milestones(stage_plants: dict[int, dict], cfg: ModelConfig) -> dict[str, dict]:
    return {str(cfg.stage_years[stage]): plant for stage, plant in sorted(stage_plants.items())}


def frozen_central(tree: ScenarioTree, rep: dict, cfg: ModelConfig, settings,
                   accept_stopped: bool = False, verbose: bool = True) -> dict:
    """The central regime's frozen plan, under the programme and under the strategy."""
    from ..model import build_model
    from ..post import extract_solution
    from ..solve import solve_tree
    from .seed_spread import regime_subtree
    from .tree_certify import certify_tree

    child = central_branch(tree)
    sub, sub_rep, mass = regime_subtree(tree, rep, child)
    groups = stage_groups(sub)
    started = time.perf_counter()
    programme = build_model(sub, sub_rep, cfg, architecture=ARCHITECTURE, settings=settings,
                            tied=groups)
    solved = solve_tree(programme, settings, cfg)
    solved.refuse_if_stopped(accept_stopped, what="the central regime's frozen programme")
    if not math.isfinite(solved.objective):
        raise RuntimeError("the central regime admits no frozen plan")
    plans = extract_solution(programme, cfg, settings)
    del programme
    gc.collect()
    programme_seconds = time.perf_counter() - started
    frozen_programme = by_stage(plans, sub)

    started = time.perf_counter()
    descent = certify_tree(plans, sub, sub_rep, solved.bound, architecture=ARCHITECTURE,
                           settings=settings, tied=groups, verbose=verbose)
    frozen_strategy = by_stage(descent.plans, sub)
    return {
        "central_regime_node": child, "mass": mass, "subtree_nodes": len(sub.nodes),
        "tied_groups": [len(g) for g in groups],
        "programme": {"expected_usd_on_central_regime": float(solved.objective),
                      "bound_usd": float(solved.bound), "solve": solved.record(),
                      "by_milestone": _milestones(frozen_programme, cfg),
                      "by_stage": {str(k): v for k, v in frozen_programme.items()},
                      "seconds": round(programme_seconds, 1)},
        "strategy": {"expected_usd_on_central_regime": float(descent.z_rule),
                     "from_programme_plan_usd": float(descent.improved_from),
                     "evaluations": descent.evaluations,
                     "by_milestone": _milestones(frozen_strategy, cfg),
                     "by_stage": {str(k): v for k, v in frozen_strategy.items()},
                     "seconds": round(time.perf_counter() - started, 1)},
    }


def _update(path: Path, key: str, value) -> None:
    stored = json.loads(path.read_text()) if path.exists() else {}
    stored[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(stored, indent=2))
    print(f"  written {key} to {path}", flush=True)


def derive(stored: dict) -> dict:
    """The three plans side by side, each against the tree's, under both dispatches."""
    tree = stored["tree"]
    held = stored["held"]
    rows = {"programme": {"tree": tree["programme"]["expected_usd"]},
            "strategy": {"tree": tree["automaton"]["expected_usd"],
                         "tree_programme_plan": tree["automaton_cost_of_programme_plan_usd"]}}
    rows["programme"]["frozen_central"] = held["frozen_central_programme"]["programme"][
        "expected_usd"]
    rows["programme"]["year4_held"] = held["year4_design_opt"]["programme"]["expected_usd"]
    rows["programme"]["year4_held_strategy_plant"] = held["year4_design"]["programme"][
        "expected_usd"]
    rows["strategy"]["frozen_central"] = held["frozen_central_strategy"]["strategy"][
        "expected_usd"]
    rows["strategy"]["frozen_central_programme_plan"] = held["frozen_central_programme"][
        "strategy"]["expected_usd"]
    rows["strategy"]["year4_held"] = held["year4_design"]["strategy"]["expected_usd"]
    rows["strategy"]["year4_held_programme_plant"] = held["year4_design_opt"]["strategy"][
        "expected_usd"]
    out = {}
    for dispatch, values in rows.items():
        base = values["tree"]
        out[dispatch] = {name: {"expected_usd": v,
                                "over_tree_usd": None if v is None else v - base,
                                "over_tree_pct": None if v is None
                                else 100.0 * (v - base) / base}
                         for name, v in values.items()}
    out["programme_bound_usd"] = tree["programme"]["bound_usd"]
    return out


def main(argv: list[str] | None = None) -> int:
    from .seed_spread import configuration, draw, project, regimes_of
    from .tree_value import cost_tree

    defaults = ModelConfig()
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--site", default="Samionta")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--certificate", type=Path, default=None,
                        help="the certificate of one year whose plant plan 3 holds (default: "
                             "the site's reference case, central growth and connection)")
    parser.add_argument("--keep", type=Path, default=None,
                        help="a file to keep the drawn tree in, and to read it back from")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--parts", nargs="+", default=list(PARTS), choices=PARTS)
    parser.add_argument("--rep-days", type=int, default=defaults.n_rep_days)
    parser.add_argument("--mc-paths", type=int, default=defaults.n_mc_paths)
    parser.add_argument("--solver", default=defaults.solver)
    parser.add_argument("--accept-stopped-solve", action="store_true")
    args = parser.parse_args(argv)

    from .certify import strategy_record
    from .tree_value import _head

    out = args.out or summary_path(args.site)
    certificate = args.certificate or certificate_path(args.site)
    settings = project(args.site, False)
    cfg = configuration(args.site, args.seed, settings, args.solver, args.rep_days,
                        args.mc_paths)
    tree, rep, built = draw(cfg, settings, args.keep)
    stored = json.loads(out.read_text()) if out.exists() else {}
    head = {"site": args.site, "seed": args.seed, "commit": _head(),
            "nodes": len(tree.nodes), "leaves": len(tree.leaves),
            "regimes": regimes_of(tree), "certificate": certificate.name,
            "config": {"n_mc_paths": cfg.n_mc_paths, "n_rep_days": cfg.n_rep_days,
                       "stage_years": list(cfg.stage_years), "solver": cfg.solver,
                       "regime_reduction": cfg.regime_reduction},
            "bases": strategy_record(settings)}
    if stored.get("head") and stored["head"].get("nodes") != head["nodes"]:
        raise SystemExit(f"{out} holds another tree; give another --out")
    _update(out, "head", head)
    print(f"{args.site}, seed {args.seed}: {len(tree.nodes)} nodes, {len(tree.leaves)} "
          f"leaves, drawn in {built:.0f} s", flush=True)

    if "tree" in args.parts and "tree" not in stored:
        started = time.perf_counter()
        outcome = cost_tree(tree, rep, cfg, settings, name=f"seed {args.seed}",
                            accept_stopped=args.accept_stopped_solve)
        record = {k: outcome[k] for k in ("architecture", "programme", "automaton")}
        record["automaton_cost_of_programme_plan_usd"] = outcome["plans"][
            "automaton_cost_of_programme_plan_usd"]
        record["seconds"] = round(time.perf_counter() - started, 1)
        del outcome
        gc.collect()
        _update(out, "tree", record)

    if "frozen" in args.parts and "frozen" not in stored:
        _update(out, "frozen", frozen_central(tree, rep, cfg, settings,
                                              accept_stopped=args.accept_stopped_solve))

    if "held" in args.parts:
        stored = json.loads(out.read_text())
        frozen = stored["frozen"]
        year = json.loads(certificate.read_text())
        plans = {
            "frozen_central_programme": spread(
                {int(k): v for k, v in frozen["programme"]["by_stage"].items()}, tree),
            "frozen_central_strategy": spread(
                {int(k): v for k, v in frozen["strategy"]["by_stage"].items()}, tree),
            "year4_design": everywhere(year["design"], tree),
            "year4_design_opt": everywhere(year["design_opt"], tree)}
        # What each is costed under: the strategy for every plan; the programme for each but
        # the frozen plan found under the strategy, which the programme's own frozen plan
        # stands for there.
        wanted = {"frozen_central_programme": ("programme", "strategy"),
                  "frozen_central_strategy": ("strategy",),
                  "year4_design": ("programme", "strategy"),
                  "year4_design_opt": ("programme", "strategy")}
        for name, oracles in wanted.items():
            held = (stored.get("held") or {}).get(name, {})
            for oracle in oracles:
                if oracle in held:
                    continue
                print(f"  {name} under the {oracle}", flush=True)
                if oracle == "strategy":
                    held[oracle] = under_strategy(plans[name], tree, rep, settings)
                else:
                    modules = plans[name]
                    if name.startswith("year4"):
                        plant = on_modules(year["design" if name == "year4_design"
                                                else "design_opt"], settings)
                        modules = everywhere(plant, tree)
                        held["programme_plant"] = plant
                    held[oracle] = under_programme(modules, tree, rep, cfg, settings)
                stored.setdefault("held", {})[name] = held
                _update(out, "held", stored["held"])
        stored = json.loads(out.read_text())
        if "tree" in stored:
            _update(out, "derived", derive(stored))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
