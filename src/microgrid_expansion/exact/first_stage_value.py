"""What the year-0 plant is worth when an extension costs: the experiment on the first stage.

Under the defaults of session 4 septendecies the year-4 plant held at the root costs within
0.10 % of the tree's plan under the strategy, while a plan frozen at year 0 costs 14 to 31 %
more. The question put is whether the first stage weighs so little because of how the model
charges capital. Three options answer it, each off by default (``model.one_time``):

* A1, a fixed cost ``K`` paid by every node that adds capacity (``--fixed-cost``);
* A2, capital paid when bought, replaced at the end of its life and credited its linear
  residual value at the horizon, instead of the annuity of what a node holds at its prices
  (``--lump-sum``);
* A3, the regime revealed at year 10 rather than year 5: the first milestone's nodes, one a
  regime, take one decision (``--reveal-year 10``).

On one seed's tree, under the strategy and under the programme's cost-optimal dispatch, the
module costs the tree's plan; the year-4 plant held at the root, its extensions re-optimised;
the mean-value plant, the root of the mean-value problem under the same options, held at the
root; and the frozen plan of the central regime (``frozen_plan.frozen_central``), held at
every node. From them it derives the value of the stochastic solution against each held
plant, the roots, how many extensions a path makes and when the first falls, and the
criterion written before the runs (``CRITERION_PCT``).

Every part writes its record as it ends and is not computed again::

    python -m microgrid_expansion.exact.first_stage_value --site Samionta --option a1 \\
        --fixed-cost 2117 --keep results/logs_4septendecies/tree_samionta_seed0.pkl \\
        --accept-stopped-solve
"""
from __future__ import annotations

import argparse
import copy
import gc
import json
import time
from pathlib import Path

from ..config import ModelConfig
from ..paths import RESULTS_DIR

ARCHITECTURE = "mixed"
PARTS = ("tree", "year4", "mean_value", "held_mean_value", "frozen")
CAPACITIES = ("pv_kw", "pv_ac_kw", "battery_kwh", "inverter_kw", "generator_kw")

#: The criterion, written before the runs: the first stage weighs under an option when the
#: year-4 plant held at the root costs more than 1 % above the tree's plan under the
#: strategy, beyond the spread of the same difference over the five seeds of session 4
#: septendecies, whose largest absolute value was 0.10 % (-0.098 to +0.096 %).
CRITERION_PCT = 1.0
SEED_SPREAD_PCT = 0.10


def summary_path(site: str, option: str) -> Path:
    return RESULTS_DIR / f"summary_first_stage_value_{site.lower()}_experiment_{option}.json"


def certificate_path(site: str) -> Path:
    from .frozen_plan import certificate_path as path

    return path(site)


def with_options(settings, fixed_cost: float, lump_sum: bool):
    settings = copy.deepcopy(settings)
    settings.economics.extension_fixed_cost_usd = float(fixed_cost)
    settings.economics.capital_charging = "lump_sum" if lump_sum else "annuity"
    settings.validate()
    return settings


def options_record(settings, reveal_year) -> dict:
    return {"extension_fixed_cost_usd": float(settings.economics.extension_fixed_cost_usd),
            "capital_charging": settings.economics.capital_charging,
            "reveal_year": None if reveal_year is None else int(reveal_year)}


# ---------------------------------------------------------------------- what a plan does
def extensions(plans: dict, tree) -> dict:
    """How many times a path extends after the root, in expectation and at most."""
    from ..model.one_time import GREW_BY

    grows = {}
    for node in tree.nodes:
        parent = tree.parent[node]
        if parent is None or not tree.invests_at(node):
            grows[node] = False
            continue
        grows[node] = any(float(getattr(plans[node], p, 0.0))
                          > float(getattr(plans[parent], p, 0.0)) + GREW_BY
                          for p in CAPACITIES)
    counts = {leaf: sum(1 for n in tree.ancestors(leaf) if grows[n]) for leaf in tree.leaves}
    expected = sum(float(tree.prob[leaf]) * k for leaf, k in counts.items())
    return {"expected_per_path": round(expected, 4), "most_on_a_path": max(counts.values()),
            "fewest_on_a_path": min(counts.values()),
            "extending_nodes": sum(1 for v in grows.values() if v)}


def _record(outcome: dict, tree, settings, cfg) -> dict:
    """The stored figures of a costed tree, both oracles, with what each plan does."""
    from ..model import one_time
    from .seed_spread import by_milestone, plans_json

    base = (0.0,) * 5
    plans = outcome["plans"]
    out = {"architecture": outcome["architecture"]}
    for oracle, key in (("programme", "programme"), ("automaton", "automaton")):
        record = dict(outcome[oracle])
        record["plans"] = plans_json(plans[key])
        record["milestones"] = by_milestone(plans[key], tree, cfg, base)
        record["extensions"] = extensions(plans[key], tree)
        record["one_time_usd"] = (one_time.plan_cost(plans[key], tree, settings,
                                                      ARCHITECTURE)
                                  if one_time.active(settings) else
                                  {"fixed": 0.0, "lump_sum": 0.0, "total": 0.0})
        out[oracle] = record
    out["automaton"]["cost_of_programme_plan_usd"] = plans[
        "automaton_cost_of_programme_plan_usd"]
    return out


# ---------------------------------------------------------------------- the parts
def mean_value(site: str, seed: int, settings, args) -> dict:
    """The mean-value problem under the same options: every axis at its centre.

    Drawn and costed as ``tree_value``'s ``mean_value`` case is, on the project of the
    village and with its options; the plant held at the root is its programme's root, as
    ``seed_spread.held_plants`` reads it.
    """
    from ..run import _NodeInstance
    from ..scenarios import sample_scenario_paths
    from ..timedomain import reduce_to_rep_days
    from ..tree import build_tree
    from .seed_spread import configuration
    from .tree_value import TRAJECTORY_WEIGHTS, _mean_value_space, cost_tree

    settings = copy.deepcopy(settings)
    slow, central, fast = TRAJECTORY_WEIGHTS["central_known"]
    settings.trajectory_weights.slow = slow
    settings.trajectory_weights.central = central
    settings.trajectory_weights.fast = fast
    settings.validate()
    cfg = configuration(site, seed, settings, args.solver, args.rep_days, args.mc_paths)
    started = time.perf_counter()
    tree = build_tree(sample_scenario_paths(cfg, _mean_value_space(settings), settings), cfg)
    tree.check_probabilities()
    rep = {n: reduce_to_rep_days(_NodeInstance(tree.node_data[n], settings), cfg.n_rep_days)
           for n in tree.nodes}
    outcome = cost_tree(tree, rep, cfg, settings, name="the mean-value problem",
                        accept_stopped=args.accept_stopped_solve)
    record = _record(outcome, tree, settings, cfg)
    record.update({"nodes": len(tree.nodes), "leaves": len(tree.leaves),
                   "seconds": round(time.perf_counter() - started, 1)})
    return record


def frozen(tree, rep, cfg, settings, accept_stopped: bool) -> dict:
    """The central regime's frozen plan, then each version held at every node of the tree."""
    from .frozen_plan import frozen_central, spread, under_programme, under_strategy

    started = time.perf_counter()
    record = frozen_central(tree, rep, cfg, settings, accept_stopped=accept_stopped)
    programme = spread({int(k): v for k, v in record["programme"]["by_stage"].items()}, tree)
    strategy = spread({int(k): v for k, v in record["strategy"]["by_stage"].items()}, tree)
    record["held"] = {
        "programme_plan_under_programme": under_programme(programme, tree, rep, cfg,
                                                          settings),
        "strategy_plan_under_strategy": under_strategy(strategy, tree, rep, settings),
        "programme_plan_under_strategy": under_strategy(programme, tree, rep, settings),
    }
    record["held"]["extensions_under_strategy"] = extensions(strategy, tree)
    record["seconds_total"] = round(time.perf_counter() - started, 1)
    gc.collect()
    return record


# ---------------------------------------------------------------------- derived
def _pct(value, base):
    return None if value is None or base is None else 100.0 * (value - base) / base


def derive(stored: dict) -> dict:
    """The plans side by side against the tree's, under each dispatch, and the verdict."""
    tree = stored["tree"]
    rows = {}
    for oracle, frozen_key in (("programme", "programme_plan_under_programme"),
                               ("automaton", "strategy_plan_under_strategy")):
        base = tree[oracle]["expected_usd"]
        values = {"tree": base,
                  "year4_held": (stored.get("year4") or {}).get(oracle, {}).get(
                      "expected_usd"),
                  "mean_value_held": (stored.get("held_mean_value") or {}).get(
                      oracle, {}).get("expected_usd"),
                  "frozen_central": ((stored.get("frozen") or {}).get("held") or {}).get(
                      frozen_key, {}).get("expected_usd")}
        rows[oracle] = {name: {"expected_usd": v,
                               "over_tree_usd": None if v is None else v - base,
                               "over_tree_pct": _pct(v, base)}
                        for name, v in values.items()}
        rows[oracle]["roots"] = {
            "tree": tree[oracle]["root"],
            "year4_held": (stored.get("year4") or {}).get(oracle, {}).get("root"),
            "mean_value": ((stored.get("mean_value") or {}).get("programme") or {}).get(
                "root")}
        rows[oracle]["extensions"] = tree[oracle].get("extensions")
        rows[oracle]["first_extension"] = tree[oracle].get("first_extension")
        rows[oracle]["one_time_usd"] = tree[oracle].get("one_time_usd")
    held = rows["automaton"]["year4_held"]["over_tree_pct"]
    threshold = CRITERION_PCT + SEED_SPREAD_PCT
    rows["criterion"] = {
        "rule": ("the first stage weighs when the year-4 plant held at the root costs, under "
                 f"the strategy, more than {CRITERION_PCT:g} % above the tree's plan beyond "
                 f"the seeds' spread of {SEED_SPREAD_PCT:g} %, so above {threshold:.2f} %"),
        "threshold_pct": threshold,
        "year4_held_over_tree_pct": held,
        "weighs": None if held is None else bool(held > threshold)}
    return rows


# ---------------------------------------------------------------------- the command
def _update(path: Path, key: str, value) -> None:
    stored = json.loads(path.read_text()) if path.exists() else {}
    stored[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(stored, indent=2))
    print(f"  written {key} to {path}", flush=True)


def main(argv: list[str] | None = None) -> int:
    from .certify import strategy_record
    from .seed_spread import configuration, draw, project, regimes_of
    from .tree_value import _head, cost_tree
    from ..model.one_time import reveal_ties

    defaults = ModelConfig()
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--site", default="Samionta")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--option", required=True,
                        help="the label of the option set, used in the file's name")
    parser.add_argument("--fixed-cost", type=float, default=0.0,
                        help="A1: the fixed cost of an extension, in dollars (0: off)")
    parser.add_argument("--lump-sum", action="store_true",
                        help="A2: capital paid when bought, replaced and credited at the end")
    parser.add_argument("--reveal-year", type=int, default=None,
                        help="A3: the year the regime is revealed (10; default: the tree's)")
    parser.add_argument("--mean-value-from", type=Path, default=None,
                        help="a summary of this module whose mean-value plant to hold, "
                             "for an option the mean-value problem does not see (A3)")
    parser.add_argument("--frozen-from", type=Path, default=None,
                        help="a summary of this module whose frozen plan to copy, for an "
                             "option the central regime alone does not see (A3)")
    parser.add_argument("--certificate", type=Path, default=None)
    parser.add_argument("--keep", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--parts", nargs="+", default=list(PARTS), choices=PARTS)
    parser.add_argument("--rep-days", type=int, default=defaults.n_rep_days)
    parser.add_argument("--mc-paths", type=int, default=defaults.n_mc_paths)
    parser.add_argument("--solver", default=defaults.solver)
    parser.add_argument("--accept-stopped-solve", action="store_true")
    parser.add_argument("--derive-only", action="store_true")
    args = parser.parse_args(argv)

    out = args.out or summary_path(args.site, args.option)
    if args.derive_only:
        _update(out, "derived", derive(json.loads(out.read_text())))
        return 0
    settings = with_options(project(args.site, False), args.fixed_cost, args.lump_sum)
    cfg = configuration(args.site, args.seed, settings, args.solver, args.rep_days,
                        args.mc_paths)
    tree, rep, built = draw(cfg, settings, args.keep)
    ties = reveal_ties(tree, cfg, args.reveal_year)
    certificate = args.certificate or certificate_path(args.site)
    stored = json.loads(out.read_text()) if out.exists() else {}
    head = {"site": args.site, "seed": args.seed, "option": args.option, "commit": _head(),
            "options": options_record(settings, args.reveal_year),
            "tied_groups": ties, "nodes": len(tree.nodes), "leaves": len(tree.leaves),
            "regimes": regimes_of(tree), "certificate": certificate.name,
            "config": {"n_mc_paths": cfg.n_mc_paths, "n_rep_days": cfg.n_rep_days,
                       "stage_years": list(cfg.stage_years), "solver": cfg.solver,
                       "regime_reduction": cfg.regime_reduction},
            "bases": json.loads(json.dumps(strategy_record(settings)))}
    if stored.get("head") and stored["head"].get("options") != head["options"]:
        raise SystemExit(f"{out} holds another option set; give another --out")
    _update(out, "head", head)
    print(f"{args.site}, seed {args.seed}, option {args.option} {head['options']}: "
          f"{len(tree.nodes)} nodes, {len(tree.leaves)} leaves, ties {ties}", flush=True)

    def costed(name: str, fixed_root=None) -> dict:
        started = time.perf_counter()
        outcome = cost_tree(tree, rep, cfg, settings, fixed_root=fixed_root, name=name,
                            accept_stopped=args.accept_stopped_solve, tied=ties or None)
        record = _record(outcome, tree, settings, cfg)
        if fixed_root is not None:
            record["fixed_root"] = fixed_root
        record["seconds"] = round(time.perf_counter() - started, 1)
        del outcome
        gc.collect()
        return record

    if "tree" in args.parts and "tree" not in stored:
        _update(out, "tree", costed("the tree"))
    if "year4" in args.parts and "year4" not in stored:
        design = json.loads(certificate.read_text())["design"]
        plant = {part: float(design.get(part, 0.0)) for part in CAPACITIES}
        _update(out, "year4", costed("the year-4 plant held", plant))
    stored = json.loads(out.read_text())
    if "mean_value" in args.parts and "mean_value" not in stored:
        if args.mean_value_from is not None:
            source = json.loads(args.mean_value_from.read_text())["mean_value"]
            _update(out, "mean_value", {**source, "copied_from": args.mean_value_from.name})
        else:
            _update(out, "mean_value", mean_value(args.site, args.seed, settings, args))
    stored = json.loads(out.read_text())
    if ("held_mean_value" in args.parts and "held_mean_value" not in stored
            and "mean_value" in stored):
        plant = {part: float(stored["mean_value"]["programme"]["root"].get(part, 0.0))
                 for part in CAPACITIES}
        _update(out, "held_mean_value", costed("the mean-value plant held", plant))
    if "frozen" in args.parts and "frozen" not in stored:
        if args.frozen_from is not None:
            source = json.loads(args.frozen_from.read_text())["frozen"]
            _update(out, "frozen", {**source, "copied_from": args.frozen_from.name})
        else:
            _update(out, "frozen", frozen(tree, rep, cfg, settings,
                                          args.accept_stopped_solve))
    stored = json.loads(out.read_text())
    if "tree" in stored:
        _update(out, "derived", derive(stored))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
