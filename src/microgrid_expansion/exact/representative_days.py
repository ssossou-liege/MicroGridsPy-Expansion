"""How many representative days the bound needs: the reference year on k days and on the year.

Session 4 septendecies, part C. The tree's programme charges every node on 64 representative
days, and the compression to them weighs 1.2 to 3.0 points of the tree's price under the
inverters' strategy (session 4 quindecies). This measures it on the one year where the bound
can also be solved whole: the reference case of one year (the bench village of Samionta, year
4, central growth and connection). The certificate's bound -- the cost-optimal programme over
the lattice, the capacities integer multiples of their modules and the catalogue a selection
(``certify._best_cost_optimal``) -- is solved on k days and on the whole year, the days built
as the tree builds a node's (``timedomain.reduce_to_rep_days``: k-medoids, sunrise to
sunrise, each day weighted by its cluster's days, the store chained from one day to the next,
opened at its initial state and left free at the end). For each k it records the optimum and
its plant, and the cost on the k days of the whole year's optimal plant, its dispatch left to
the programme: the gap of the optimum and the gap at an equal plant.

One k a process, so that a process's peak memory is that k's::

    python -m microgrid_expansion.exact.representative_days --days year
    python -m microgrid_expansion.exact.representative_days --days 8
    ...
    python -m microgrid_expansion.exact.representative_days --derive

The whole year comes first: every k reads its plant. ``--derive`` reads the rows, applies the
rule written before the computation (``results/logs_4septendecies/c_rule.md``) and, given the
tree summaries on 32 and 64 days, compares them. Nothing here changes ``n_rep_days``.
"""
from __future__ import annotations

import argparse
import json
import resource
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from ..paths import RESULTS_DIR

#: The steps of the study, in days; ``year`` is the whole year.
DAYS = (8, 16, 32, 64, 128)
WHOLE_YEAR = "year"
SUMMARY = RESULTS_DIR / "summary_representative_days_samionta_year4.json"
#: The rule written before the computation (c_rule.md): both gaps within 0.5 %, each within
#: 0.25 point of the next step's, the plant within one module of the year's on every part.
RULE = {"gap_pct": 0.5, "step_pct": 0.25,
        "modules": {"pv_total_kw": 0.5, "battery_kwh": 5.0, "inverter_kw": 2.5}}
PARTS = ("pv_kw", "pv_ac_kw", "battery_kwh", "inverter_kw", "generator_kw")


def reference_year(site: str = "Samionta") -> SimpleNamespace:
    """The reference year and the certificate's oracle parts, as the certificate builds them.

    The same lines as ``seed_spread.bench_year_compression``: the project's defaults on bare
    ground, the node year of the tree's root, the connection and growth of the certificate.
    """
    from ..config import ModelConfig
    from ..demand.connection import plan as connection_plan
    from ..instances import build_site_year
    from ..resource.yield_model import module_from
    from ..settings import default_settings
    from ..sites import get_site
    from .certify import (Lattice, _grid_link, certified_year, growth_trajectory,
                          oracle_parts)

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
    lattice = Lattice.around(instance, settings)
    economics, battery, generator, _, _ = oracle_parts(settings, lattice.architecture)
    return SimpleNamespace(site=site, settings=settings, instance=instance, lattice=lattice,
                           economics=economics, battery=battery, generator=generator,
                           grid=_grid_link(instance, settings), trajectory=trajectory,
                           plan_year=plan_year, village_age=village_age)


def compressed(year: SimpleNamespace, days: int | str):
    """The year on ``days`` representative days, as the programme sees it, and its weights.

    ``year`` returns the year itself, every hour weighing one; ``reduce_to_rep_days`` would
    return the same year at weight one for as many days as the year holds.
    """
    from ..timedomain import reduce_to_rep_days

    instance = year.instance
    scale = 8760.0 / instance.demand_kw.size
    if days == WHOLE_YEAR:
        return instance, np.full(instance.demand_kw.size, scale), None
    rep = reduce_to_rep_days(instance, int(days))
    flat = rep.flat()
    view = SimpleNamespace(demand_kw=flat["demand_kw"], specific_yield=flat["specific_yield"],
                           usable_fraction=flat["usable_fraction"],
                           self_discharge=flat["self_discharge"])
    return view, flat["weights"] * scale, rep


def lattice_optimum(year: SimpleNamespace, view, weights) -> dict:
    """The certificate's bound on these hours: the best plant of the lattice, cost-optimal.

    Solved as ``certify._best_cost_optimal`` solves it, the capacities integer multiples of
    their modules, the catalogue a selection, each set on its own line.
    """
    from .certify import _Box, _field_bounds
    from .lower_bound import CapacityBox, cost_optimal_dispatch

    lattice = year.lattice
    whole = CapacityBox(
        battery_kwh=(lattice.n_batt[0] * lattice.batt_unit_kwh,
                     lattice.n_batt[1] * lattice.batt_unit_kwh),
        inverter_kw=(lattice.n_inv[0] * lattice.inv_unit_kw,
                     lattice.n_inv[1] * lattice.inv_unit_kw),
        generator_kw=(min(lattice.generator_ratings), max(lattice.generator_ratings)),
        **_field_bounds(lattice, _Box(-np.inf, lattice.n_pv, lattice.n_batt, lattice.n_inv,
                                      lattice.generator_ratings, lattice.n_pv_ac)),
        architecture=lattice.architecture)
    started = time.perf_counter()
    solved = cost_optimal_dispatch(
        view, whole, year.economics, year.battery, year.generator, relax_commitment=True,
        weights=weights, terminal="free",
        initial_soc_fraction=year.battery.initial_soc_fraction,
        integer_units=(lattice.pv_unit_kw, lattice.batt_unit_kwh, lattice.inv_unit_kw),
        generator_ratings=lattice.generator_ratings, grid=year.grid,
        coupling=lattice.coupling)
    c = solved.capacities
    bound = float(solved.bound)
    return {"value_usd_yr": float(solved.value),
            "bound_usd_yr": bound if np.isfinite(bound) else float(solved.value),
            "mip_gap": None if solved.mip_gap != solved.mip_gap else float(solved.mip_gap),
            "status": solved.status, "termination": solved.termination or None,
            "plant": {"pv_kw": float(c.pv_kw), "pv_ac_kw": float(c.pv_ac_kw),
                      "battery_kwh": float(c.battery_kwh),
                      "inverter_kw": float(c.inverter_kw),
                      "generator_kw": float(c.generator_kw)},
            "seconds": round(time.perf_counter() - started, 1)}


def plant_cost(year: SimpleNamespace, plant: dict, view, weights) -> float:
    """A plant held on these hours, its dispatch cost-optimal: capital and operation."""
    from .lower_bound import CapacityBox, cost_optimal_dispatch
    from .simulator import Capacities

    capacities = Capacities(pv_kw=plant["pv_kw"], battery_kwh=plant["battery_kwh"],
                            inverter_kw=plant["inverter_kw"],
                            generator_kw=plant["generator_kw"],
                            pv_ac_kw=plant.get("pv_ac_kw", 0.0), architecture="mixed")
    return float(cost_optimal_dispatch(
        view, CapacityBox.at(capacities), year.economics, year.battery, year.generator,
        relax_commitment=True, weights=weights, terminal="free",
        initial_soc_fraction=year.battery.initial_soc_fraction, grid=year.grid,
        coupling=year.settings.coupling).value)


def _peak_gib() -> float:
    """This process's peak resident memory so far [GiB] (Linux counts it in KiB)."""
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0 ** 2


def one_step(days: int | str, summary: Path = SUMMARY, site: str = "Samionta") -> dict:
    """One row: the optimum on ``days`` and, past the whole year, its plant held there."""
    from ..timedomain.rep_days import reduction_error

    started = time.perf_counter()
    year = reference_year(site)
    view, weights, rep = compressed(year, days)
    row = {"days": days, "hours": int(view.demand_kw.size),
           "optimum": lattice_optimum(year, view, weights)}
    if rep is not None:
        row["reduction_error"] = {k: float(v) for k, v in
                                  reduction_error(year.instance, rep).items()}
    stored = json.loads(summary.read_text()) if summary.exists() else {}
    whole = (stored.get("rows") or {}).get(WHOLE_YEAR)
    if days == WHOLE_YEAR:
        row["year_plant_cost_usd_yr"] = plant_cost(year, row["optimum"]["plant"], view,
                                                   weights)
    elif whole is not None:
        row["year_plant_cost_usd_yr"] = plant_cost(year, whole["optimum"]["plant"], view,
                                                   weights)
    row["seconds"] = round(time.perf_counter() - started, 1)
    row["peak_gib"] = round(_peak_gib(), 2)
    head = {"site": site, "plan_year": year.plan_year,
            "village_age_months": year.village_age, "trajectory": year.trajectory,
            "connection": year.settings.connection.trajectory,
            "battery_lifetime_years": int(year.settings.battery.lifetime_years),
            "lattice_size": year.lattice.size, "rule": RULE}
    stored.update(head)
    stored.setdefault("rows", {})[str(days)] = row
    summary.parent.mkdir(parents=True, exist_ok=True)
    summary.write_text(json.dumps(stored, indent=2))
    return row


def _gap(value: float, reference: float) -> float:
    return 100.0 * (value - reference) / reference


def _within_a_module(plant: dict, reference: dict) -> bool:
    field = (plant["pv_kw"] + plant["pv_ac_kw"]) - (reference["pv_kw"] + reference["pv_ac_kw"])
    return (abs(field) <= RULE["modules"]["pv_total_kw"] + 1e-9
            and abs(plant["battery_kwh"] - reference["battery_kwh"])
            <= RULE["modules"]["battery_kwh"] + 1e-9
            and abs(plant["inverter_kw"] - reference["inverter_kw"])
            <= RULE["modules"]["inverter_kw"] + 1e-9
            and abs(plant["generator_kw"] - reference["generator_kw"]) < 1e-9)


def derive(stored: dict) -> dict:
    """The two gaps at every step, the rule applied, and the step it retains."""
    rows = stored["rows"]
    whole = rows[WHOLE_YEAR]
    z_year = whole["optimum"]["bound_usd_yr"]
    c_year = whole["year_plant_cost_usd_yr"]
    out = {"year_optimum_usd_yr": z_year, "year_plant_cost_usd_yr": c_year,
           "year_plant": whole["optimum"]["plant"],
           "year_plant_cost_minus_optimum_usd_yr": c_year - z_year, "steps": {}}
    gaps = {}
    for days in DAYS:
        row = rows.get(str(days))
        if row is None or "year_plant_cost_usd_yr" not in row:
            continue
        gaps[days] = (_gap(row["optimum"]["bound_usd_yr"], z_year),
                      _gap(row["year_plant_cost_usd_yr"], c_year))
    retained = None
    for k, days in enumerate(DAYS):
        if days not in gaps:
            continue
        optimum, equal = gaps[days]
        following = DAYS[k + 1] if k + 1 < len(DAYS) else None
        nxt = gaps.get(following, (0.0, 0.0)) if following else (0.0, 0.0)
        plant = rows[str(days)]["optimum"]["plant"]
        holds = {"optimum_within": abs(optimum) <= RULE["gap_pct"],
                 "equal_plant_within": abs(equal) <= RULE["gap_pct"],
                 "stable_to_next": (following is None or following in gaps)
                 and abs(optimum - nxt[0]) <= RULE["step_pct"]
                 and abs(equal - nxt[1]) <= RULE["step_pct"],
                 "plant_within_a_module": _within_a_module(plant, whole["optimum"]["plant"])}
        rule = holds["optimum_within"] and holds["equal_plant_within"] and holds[
            "stable_to_next"]
        out["steps"][str(days)] = {
            "optimum_usd_yr": rows[str(days)]["optimum"]["bound_usd_yr"],
            "plant": plant, "optimum_gap_pct": optimum, "equal_plant_gap_pct": equal,
            "next": following or WHOLE_YEAR, **holds, "rule_holds": rule,
            "seconds": rows[str(days)]["seconds"], "peak_gib": rows[str(days)]["peak_gib"]}
        if rule and retained is None:
            retained = days
    out["retained_by_rule"] = retained
    return out


def compare_trees(paths: dict[int, Path], times: dict[int, Path] | None = None) -> dict:
    """The tree of one seed on two numbers of days: its bound, its plans, its price, its cost."""
    out = {}
    for days, path in paths.items():
        stored = json.loads(Path(path).read_text())
        expected = stored["expected"]
        # ``root_plan`` is the plan the summary reports, the descent's under the strategy;
        # the programme's own plan is not stored in a tree summary.
        row = {"programme_bound_usd": expected["programme_bound_usd"],
               "programme_objective_usd": expected["expected_optimal_cost_usd"],
               "controller_usd": expected["expected_rule_cost_usd"],
               "controller_root": stored.get("root_plan"),
               "price_pct": expected["price_of_heuristic_pct"],
               "programme_seconds": (expected.get("programme_solve") or {}).get("seconds")}
        if times and days in times and Path(times[days]).exists():
            text = Path(times[days]).read_text()
            for line in text.splitlines():
                if "Maximum resident set size" in line:
                    row["peak_gib"] = round(int(line.split()[-1]) / 1024.0 ** 2, 2)
                if "Elapsed (wall clock)" in line:
                    clock = line.split()[-1].split(":")
                    seconds = 0.0
                    for part in clock:
                        seconds = seconds * 60.0 + float(part)
                    row["wall_seconds"] = seconds
        out[str(days)] = row
    if len(out) == 2:
        a, b = sorted(paths)
        out["bound_gap_pct"] = _gap(out[str(a)]["programme_bound_usd"],
                                    out[str(b)]["programme_bound_usd"])
        out["controller_gap_pct"] = _gap(out[str(a)]["controller_usd"],
                                         out[str(b)]["controller_usd"])
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--days", default=None,
                        help="the days to solve the bound on, or 'year' for the whole year")
    parser.add_argument("--derive", action="store_true",
                        help="derive the gaps and apply the rule from the rows written")
    parser.add_argument("--tree", nargs=2, action="append", default=[],
                        metavar=("DAYS", "SUMMARY"),
                        help="with --derive: a tree summary of seed 0 on that many days")
    parser.add_argument("--tree-time", nargs=2, action="append", default=[],
                        metavar=("DAYS", "TIME"),
                        help="with --derive: GNU time's report of that tree's run")
    parser.add_argument("--site", default="Samionta")
    parser.add_argument("--out", type=Path, default=SUMMARY)
    args = parser.parse_args(argv)
    if args.derive:
        stored = json.loads(args.out.read_text())
        stored["derived"] = derive(stored)
        if args.tree:
            stored["tree_seed0"] = compare_trees(
                {int(d): Path(p) for d, p in args.tree},
                {int(d): Path(p) for d, p in args.tree_time})
        args.out.write_text(json.dumps(stored, indent=2))
        print(json.dumps(stored["derived"], indent=2))
        return 0
    if args.days is None:
        parser.error("--days or --derive")
    days = args.days if args.days == WHOLE_YEAR else int(args.days)
    row = one_step(days, args.out, args.site)
    print(json.dumps(row, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
