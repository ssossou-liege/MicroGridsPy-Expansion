"""Compare the tree of forty-nine nodes with its multi-horizon reading, on one draw.

The fan within a regime is the climate and the year-to-year variability. If it informs no
later draw and if nothing but capacity passes from a node to its children -- both checked
on the tree by ``tree.multi_horizon.fan_report`` -- then the investment of one regime at one
milestone can be taken once, before the year's climate is known, and operated under every
year of the fan (Kaut et al., 2014). The forty-nine nodes keep their operating years; the
decisions fall to thirteen strategic nodes.

The two readings differ in what a decision knows: on the tree of nodes a milestone's plant
is chosen knowing the climate of the year it will run, on the multi-horizon tree it is not.
The second is the more honest model, and its value can only be higher. What is measured
here is by how much, under the programme and under the controller, together with whether
the year-0 plant moves and what each costs to compute. Nothing is changed by default.
"""
from __future__ import annotations

import gc
import json
import time
from pathlib import Path


def _plant(plan) -> dict:
    return {"pv_kw": float(plan.pv_kw), "pv_ac_kw": float(getattr(plan, "pv_ac_kw", 0.0)),
            "battery_kwh": float(plan.battery_kwh), "inverter_kw": float(plan.inverter_kw),
            "generator_kw": float(plan.generator_kw)}


def solve_reading(tree, rep, cfg, settings, architecture: str, tied=None,
                  verbose: bool = True, accept_stopped: bool = False) -> dict:
    """Solve the programme and descend under the controller, tied or not, and time both."""
    from ..model import build_model
    from ..post import extract_solution
    from ..solve import solve
    from .tree_certify import certify_tree
    from .tree_oracle import evaluate_plan

    started = time.time()
    programme = build_model(tree, rep, cfg, architecture=architecture, settings=settings,
                            tied=tied)
    built = time.time() - started
    solved = solve(programme, settings, solver=cfg.solver)
    solved.refuse_if_stopped(accept_stopped, what="the programme of this reading")
    if solved.objective == float("inf"):
        raise RuntimeError("the programme has no feasible plan")
    plans = extract_solution(programme, cfg, settings)
    columns = int(programme.model.nvars)
    rows = int(programme.model.ncons)
    del programme
    gc.collect()
    as_planned, _ = evaluate_plan(plans, tree, rep, architecture, settings)

    at = time.time()
    certificate = certify_tree(plans, tree, rep, solved.bound, architecture=architecture,
                               settings=settings, verbose=verbose, tied=tied)
    descent = time.time() - at
    root = min(tree.nodes)
    return {
        "tied_groups": len(tied or ()),
        "columns": columns, "rows": rows,
        # The status and the gap say whether the objective is the programme's optimum or a
        # solve stopped on its time limit: a plan read from the second is not the first.
        "programme": {"objective_usd": solved.objective, "bound_usd": solved.bound,
                      "status": str(solved.status), "mip_gap": solved.mip_gap,
                      "solve": solved.record(),
                      "root": _plant(plans[root])},
        "programme_plan_under_controller_usd": as_planned,
        "controller": {"z_rule_usd": certificate.z_rule,
                       "root": _plant(certificate.plans[root]),
                       "evaluations": certificate.evaluations},
        "seconds": {"building": round(built, 1), "solving": round(solved.seconds, 1),
                    "descent": round(descent, 1),
                    "total": round(time.time() - started, 1)},
        "plans": {int(n): _plant(certificate.plans[n]) for n in tree.nodes},
    }


def compare(tree49: dict, multi: dict, tolerance_pct: float = 0.5) -> dict:
    """The equivalence criterion: the same year-0 plant, and costs within the tolerance."""
    def pct(a: float, b: float) -> float:
        return 100.0 * (b - a) / a

    programme = pct(tree49["programme"]["objective_usd"], multi["programme"]["objective_usd"])
    controller = pct(tree49["controller"]["z_rule_usd"], multi["controller"]["z_rule_usd"])
    same_root_programme = tree49["programme"]["root"] == multi["programme"]["root"]
    same_root_controller = tree49["controller"]["root"] == multi["controller"]["root"]
    return {
        "tolerance_pct": tolerance_pct,
        "programme_cost_change_pct": programme,
        "controller_cost_change_pct": controller,
        "same_root_under_programme": same_root_programme,
        "same_root_under_controller": same_root_controller,
        "equivalent": bool(same_root_programme and same_root_controller
                           and abs(programme) < tolerance_pct
                           and abs(controller) < tolerance_pct),
    }


def main(argv: list[str] | None = None) -> int:
    """Test whether the fan is operational and, if so, solve both readings of the tree."""
    import argparse

    from ..config import ModelConfig
    from ..paths import RESULTS_DIR
    from ..settings import default_settings
    from ..tree.multi_horizon import fan_report, tied_members
    from .first_stage import tree_and_days
    from .tree_value import _head

    defaults = ModelConfig()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", default="Samionta")
    parser.add_argument("--seed", type=int, default=defaults.seed)
    parser.add_argument("--solver", default=defaults.solver)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--tree-file", type=Path, default=None,
                        help="read the tree from this file if it exists, or write it there")
    parser.add_argument("--only", choices=["tree_49", "multi_horizon"], default=None,
                        help="solve one reading again and merge it into the record at "
                             "--out, keeping the other; the reading replaced is kept "
                             "under 'superseded_attempts'")
    parser.add_argument("--accept-stopped-solve", action="store_true",
                        help="descend from a programme's plan even when its solve stopped "
                             "above its tolerance; the record keeps the solve either way")
    args = parser.parse_args(argv)

    settings = default_settings()
    settings.site = args.site
    architecture = settings.coupling.architectures()[0]
    cfg = ModelConfig(site=args.site, seed=args.seed, solver=args.solver,
                      horizon_years=settings.economics.horizon_years,
                      discount_rate=settings.economics.discount_rate)
    cfg.validate()
    out = args.out or (RESULTS_DIR / f"summary_multi_horizon_{args.site.lower()}"
                                     f"_seed{args.seed}.json")

    started = time.time()
    tree, rep = tree_and_days(cfg, settings, args.tree_file)
    tree_seconds = time.time() - started
    report = fan_report(tree)
    print(f"{args.site} seed {args.seed}: {len(tree.nodes)} nodes, fan independent "
          f"{report.independent} over {report.groups_checked} groups of parents, "
          f"{report.strategic_nodes} strategic nodes ({tree_seconds:.0f} s)", flush=True)
    record = {
        "site": args.site, "seed": args.seed, "commit": _head(),
        "architecture": architecture, "solver": cfg.solver,
        "tree": {"nodes": len(tree.nodes), "leaves": len(tree.leaves),
                 "operating_nodes": report.operating_nodes,
                 "strategic_nodes": report.strategic_nodes,
                 "regime_fan": list(cfg.fan()), "n_rep_days": cfg.n_rep_days,
                 "seconds": round(tree_seconds, 1)},
        "fan": {"independent": report.independent,
                "groups_of_parents_checked": report.groups_checked,
                "violations": report.violations,
                "state_passed_to_children": "capacity and generating set only"},
    }
    if args.only is not None:
        stored = json.loads(out.read_text())
        attempts = stored.get("superseded_attempts", [])
        attempts.append({"reading": args.only, **{k: v for k, v in stored[args.only].items()
                                                   if k != "plans"}})
        record.update({k: v for k, v in stored.items() if k in ("tree_49", "multi_horizon")})
        record["superseded_attempts"] = attempts
    if report.independent:
        tied = tied_members(tree)
        if args.only in (None, "tree_49"):
            record["tree_49"] = solve_reading(tree, rep, cfg, settings, architecture,
                                              accept_stopped=args.accept_stopped_solve)
        print(f"  49 nodes: programme {record['tree_49']['programme']['objective_usd']:,.0f} $"
              f", controller {record['tree_49']['controller']['z_rule_usd']:,.0f} $",
              flush=True)
        if args.only in (None, "multi_horizon"):
            record["multi_horizon"] = solve_reading(tree, rep, cfg, settings, architecture,
                                                    tied=tied,
                                                    accept_stopped=args.accept_stopped_solve)
        print(f"  multi-horizon: programme "
              f"{record['multi_horizon']['programme']['objective_usd']:,.0f} $, controller "
              f"{record['multi_horizon']['controller']['z_rule_usd']:,.0f} $", flush=True)
        record["comparison"] = compare(record["tree_49"], record["multi_horizon"])
        print(f"  {record['comparison']}", flush=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2))
    print(f"written {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
