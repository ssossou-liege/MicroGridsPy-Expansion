"""End-to-end orchestrator: sample, reduce, build, solve, evaluate, report.

Run with::

    python -m microgrid_expansion.run --site Samionta

The pipeline mirrors the formulation and the method layer L3 established. A Monte-Carlo
ensemble is drawn over the four uncertainty families and reduced into a scenario tree; each
node's operating year is compressed into representative days; the deterministic-equivalent
programme gives the *lower* oracle — what a plan would cost under perfectly anticipative
dispatch — and the controller, simulated node by node, gives the *upper* one. The difference
between them is the price of the controller, now an expectation over futures rather than a
number for one year.

Both coupling architectures are carried through and the cheaper is reported, as at layer L3:
the two constrain the same variables differently, so a single programme cannot hold both.
"""
from __future__ import annotations

import argparse
import time
from dataclasses import replace
from pathlib import Path

from .config import ModelConfig
from .exact.tree_certify import certify_tree
from .exact.tree_oracle import evaluate_plan
from .model import build_model
from .paths import RESULTS_DIR
from .post import extract_solution, expected_npc_lcoe, node_kpis
from .post.report import write_report
from .scenarios import sample_scenario_paths, space_from_settings
from .settings import ProjectSettings, default_settings, reference_plant
from .solve import solve_tree
from .timedomain import reduce_to_rep_days
from .tree import build_tree


class _NodeInstance:
    """Adapter presenting a node's arrays the way the time-domain reduction expects."""

    def __init__(self, data, settings):
        from .resource.yield_model import battery_self_discharge, battery_usable_fraction
        self.demand_kw = data.demand
        self.specific_yield = data.pv_unit
        self.t_amb_c = data.t_amb
        chemistry = settings.battery.chemistry
        self.usable_fraction = battery_usable_fraction(data.t_amb, chemistry)
        self.self_discharge = battery_self_discharge(data.t_amb, chemistry)


def run(cfg: ModelConfig, out_dir: Path = RESULTS_DIR, verbose: bool = True,
        settings: "ProjectSettings | None" = None, accept_stopped: bool = False,
        also_under: "dict[str, ProjectSettings] | None" = None) -> dict:
    """Execute the pipeline and return the certified plan with its indicators.

    A programme whose solve stopped above its tolerance is not descended from unless
    ``accept_stopped`` says so (``StoppedSolve`` names its bound); the summary records the
    solver's status and the gap it reached either way.

    ``also_under`` names other strategies, each a copy of the project, under which the
    programme's plan is descended from again, against the same bound, the programme not
    solved again (``tree_value.price_under``; session 4 quindecies, part B3); the summary
    records each under ``expected["under"]``.

    The village is named twice -- the configuration carries it because the tree is drawn
    before a settings object exists, and the project declares it because it *is* the
    project -- and the two may not disagree. Nothing on this path reads ``settings.site``
    today, which is why the disagreement was harmless and why it would not have stayed so:
    the customers to connect, and therefore the balance of plant, are read from the
    project's site.
    """
    cfg.validate()
    settings = default_settings() if settings is None else settings
    if settings.site != cfg.site:
        raise ValueError(
            f"the configuration is for {cfg.site!r} and the project describes "
            f"{settings.site!r}; one village per run, named once")

    # Over the uncertainty the settings describe, as the interface does. Left to the
    # library's defaults the two paths answered the same project differently.
    paths = sample_scenario_paths(cfg, space_from_settings(settings), settings)
    tree = build_tree(paths, cfg)
    tree.check_probabilities()
    if verbose:
        print(f"tree: {tree.tree_mode}, node year {cfg.node_year}, {len(tree.nodes)} nodes, "
              f"{len(tree.leaves)} leaves, distortion per stage "
              + ", ".join(f"{y}:{e:.3f}" for y, e in tree.reduction_error.items())
              + f", {tree.distortion.get('persistence_violations')} paths not persistent",
              flush=True)

    rep = {n: reduce_to_rep_days(_NodeInstance(tree.node_data[n], settings),
                                 cfg.n_rep_days) for n in tree.nodes}

    outcomes = []
    for architecture in settings.coupling.architectures():
        programme = build_model(tree, rep, cfg, architecture=architecture,
                                settings=settings)
        solved = solve_tree(programme, settings, cfg)
        solved.refuse_if_stopped(accept_stopped,
                                 what=f"the tree programme under coupling {architecture}")
        if solved.objective == float("inf"):
            if verbose:
                print(f"  couplage {architecture} : aucun plan admissible", flush=True)
            continue
        if verbose:
            print(f"  couplage {architecture} : borne {solved.objective:,.0f} $ "
                  f"({solved.seconds:.0f} s)", flush=True)
        # The programme's plan is optimal for a dispatch nobody will run. Descend from it
        # towards the plan the controller itself prefers, or the gap reported would be the
        # cost of having sized for the wrong operator rather than the price of myopia.
        # The price is measured against the programme's dual bound, never above its
        # minimum, and not against its best plan, up to the tolerance above it (session 4
        # quattuordecies, part F3); the plan the descent starts from is the best plan.
        programme_plans = extract_solution(programme, cfg, settings)
        certificate = certify_tree(programme_plans, tree, rep,
                                   solved.bound, architecture=architecture,
                                   settings=settings, verbose=verbose)
        under = {}
        for label, other in (also_under or {}).items():
            from .exact.tree_value import price_under

            at = time.perf_counter()
            under[label], _ = price_under(programme_plans, certificate.plans, tree, rep,
                                          cfg, solved.bound, architecture, other)
            under[label]["seconds"] = round(time.perf_counter() - at, 1)
            if verbose:
                print(f"    under {label}: {under[label]['expected_usd']:,.0f} $ "
                      f"({under[label]['seconds']:.0f} s)", flush=True)
        outcomes.append((certificate.z_rule, solved.bound, architecture,
                         certificate.plans, certificate.traces, certificate, solved, under))

    if not outcomes:
        raise RuntimeError("no coupling architecture admits a feasible plan")

    upper, lower, architecture, plans, traces, certificate, solved, under = min(
        outcomes, key=lambda o: o[0])
    kpis = [node_kpis(plans, n, tree, traces) for n in tree.nodes]
    # What the plant already standing owes each year is the same under every plan, so
    # neither oracle carries it; the certificate charges it, and so does what the plan
    # reports. Left out, Samionta's plant, which needs nothing added, reported a levelised
    # cost of a hundredth of a cent and a price of the controller read against its fuel.
    from .exact.lower_bound import Economics

    standing = Economics.from_settings(settings,
                                       architecture=architecture).existing_plant_usd_yr
    expected = expected_npc_lcoe(plans, tree, traces,
                                 discount_rate=settings.economics.discount_rate,
                                 standing_plant_usd_yr=standing)
    # Against what the plan costs under the better dispatch, the standing plant included,
    # as the single certified year reads it (``certify._price_relative``).
    charged = lower + expected.get("standing_plant_usd", 0.0)
    expected.update({
        "architecture": architecture,
        "expected_rule_cost_usd": upper,
        # The programme's best plan, and the dual bound the price is measured against
        # (session 4 quattuordecies, part F3; before, against the best plan).
        "expected_optimal_cost_usd": float(solved.objective),
        "price_against": "dual_bound",
        "price_of_heuristic_usd": upper - lower,
        "price_of_heuristic_pct": 100.0 * (upper - lower) / max(charged, 1.0),
        "search_evaluations": certificate.evaluations,
        "cost_of_the_programme_plan_usd": certificate.improved_from,
        # Whether ``expected_optimal_cost_usd`` is the programme's optimum or a plan its
        # solve stopped at: the status alone does not say (point 39).
        "programme_bound_usd": solved.bound,
        "programme_solve": solved.record(),
        "strategy": _strategy_label(settings),
        # The strategy and the bases the plan was costed on, as a certificate records them:
        # the pack's calendar life among them (session 4 septendecies).
        "bases": _bases(settings),
    })
    if under:
        # The same bound and the same denominator as the project's strategy: the price
        # under each other strategy is read as this one is.
        expected["under"] = {
            label: {**record,
                    "price_of_heuristic_usd": record["expected_usd"] - lower,
                    "price_of_heuristic_pct":
                        100.0 * (record["expected_usd"] - lower) / max(charged, 1.0)}
            for label, record in under.items()}
    # An extension of the standing plant is a different plan from one on bare ground, and
    # under the same name it would be written over the other.
    stem = f"summary_tree_{cfg.site.lower()}"
    if not settings.installed.is_empty:
        stem += "_brownfield"
    written = write_report(plans, kpis, expected, tree, out_dir, stem=stem,
                           node_year=cfg.node_year)
    if verbose:
        root = plans[0]
        array = f"{root.pv_kw:.1f} kW"
        if getattr(root, "pv_ac_kw", 0.0) > 0:
            array += f" + {root.pv_ac_kw:.1f} kW on the load bus"
        print(f"\nfirst-stage plan: PV {array} | "
              f"battery {root.battery_kwh:.0f} kWh | conversion {root.inverter_kw:.1f} kW | "
              f"generator {root.generator_kw:.0f} kW   (coupling {architecture})")
        print(f"price of the controller: {expected['price_of_heuristic_usd']:,.0f} $ "
              f"({expected['price_of_heuristic_pct']:.1f} %)")
        print(f"expected levelised cost: {expected['expected_lcoe_usd_kwh']:.4f} $/kWh")
        print(f"written {written}")
    return {"expected": expected, "plans": plans, "tree": tree, "report": written}


def _bases(settings) -> dict:
    """The strategy, the pack's replacement and life and the set's upkeep, as JSON."""
    import json

    from .exact.certify import strategy_record

    return json.loads(json.dumps(strategy_record(settings)))


def _strategy_label(settings) -> str:
    """The name of the strategy the plan was descended under, as the certificates write it."""
    from .exact.simulator import Controller

    return Controller.from_settings(settings.controller).label


def _configuration(args) -> tuple[ModelConfig, "ProjectSettings"]:
    """The project and the tree configuration for one command line, agreeing on everything.

    Assembled in one place so that it can be tested without running the pipeline. Three
    figures were carried twice and reconciled nowhere: the village, the horizon and the
    discount rate. The project is the source of all three, and the configuration holds the
    copies the tree needs before a settings object exists.
    """
    project = getattr(args, "project", None)
    settings = default_settings() if project is None else ProjectSettings.load(project)
    settings.site = args.site
    if getattr(args, "brownfield", False):
        settings.stand(reference_plant(args.site))
        if settings.installed.is_empty:
            raise SystemExit(f"no plant is on record at {args.site}; a brownfield plan "
                             "needs the capacities already standing and the years they "
                             "went in")
    cfg = ModelConfig(site=settings.site, solver=args.solver, n_rep_days=args.rep_days,
                      n_mc_paths=args.mc_paths, seed=args.seed,
                      stage_years=tuple(args.stage_years),
                      branching=tuple(args.branching),
                      horizon_years=settings.economics.horizon_years,
                      discount_rate=settings.economics.discount_rate,
                      network_loss_fraction=args.network_loss,
                      tree_mode=getattr(args, "tree_mode", ModelConfig.tree_mode),
                      node_year=getattr(args, "node_year", ModelConfig.node_year))
    cfg.validate()
    return cfg, settings


def main(argv: list[str] | None = None) -> int:
    # Taken from the configuration rather than repeated here. Repeated, they drifted: the
    # command line kept three stages branching two ways, seven nodes, while the
    # configuration had moved to five stages and forty-six, so running the module with no
    # arguments quietly built a different tree from the one the library builds — and wrote
    # it over the stored results under the same name.
    defaults = ModelConfig()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", default="Samionta")
    parser.add_argument("--solver", default=defaults.solver,
                        choices=["highs", "gurobi"])
    parser.add_argument("--rep-days", type=int, default=defaults.n_rep_days,
                        help="days per node in the programme; 365 or more is the whole "
                             "year, under which the two oracles are directly comparable")
    parser.add_argument("--mc-paths", type=int, default=defaults.n_mc_paths)
    parser.add_argument("--stage-years", type=int, nargs="+",
                        default=list(defaults.stage_years))
    parser.add_argument("--branching", type=int, nargs="+",
                        default=list(defaults.branching))
    parser.add_argument("--seed", type=int, default=defaults.seed)
    parser.add_argument("--network-loss", type=float,
                        default=defaults.network_loss_fraction,
                        help="share of the energy injected that the distribution network "
                             "consumes; it decides the demand every node is sized for")
    parser.add_argument("--tree-mode", default=defaults.tree_mode,
                        choices=["fan", "persistent"],
                        help="nest the stage medoids as a fan, or branch over regimes and "
                             "hold each one along its paths")
    parser.add_argument("--node-year", default=defaults.node_year,
                        choices=["first", "last"],
                        help="the year of its span whose demand a node carries")
    parser.add_argument("--out", type=Path, default=RESULTS_DIR,
                        help="directory the summary is written to")
    parser.add_argument("--brownfield", action="store_true",
                        help="plan the extension of the plant already standing at the "
                             "site, from its own record, rather than a plant on bare "
                             "ground; the summary's name says so")
    parser.add_argument("--project", type=Path, default=None,
                        help="a project's parameters (YAML, as the settings module writes "
                             "them) in place of the shipped ones; what it omits stays at "
                             "its default")
    parser.add_argument("--accept-stopped-solve", action="store_true",
                        help="descend from the programme's plan even when its solve stopped "
                             "above its tolerance; the summary records that it did")
    parser.add_argument("--also-under-controller", action="store_true",
                        help="price the plan under the controller as well (B late, "
                             "persistence), from the same programme and against the same "
                             "bound, under expected['under']")
    args = parser.parse_args(argv)

    cfg, settings = _configuration(args)
    also_under = None
    if args.also_under_controller:
        from .exact.certify import CONTROLLER_B_NAME, under_controller_b

        also_under = {CONTROLLER_B_NAME: under_controller_b(settings)}
    run(cfg, out_dir=args.out, settings=settings, accept_stopped=args.accept_stopped_solve,
        also_under=also_under)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
