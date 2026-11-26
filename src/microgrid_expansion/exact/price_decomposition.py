"""The price of the controller on the six certificates of year 4, term by term.

The certificate of one year reports the price of the controller as the gap between the
certified plant under the controller, ``z_rule``, and the perfect pilot's optimum over the
lattice, ``z_opt``: the information relaxation, the anticipative dispatch with its
commitment relaxed and its fuel on a line below the catalogue's curves. The manuscript sees
the price fall as the village grows, from 8 to 9 % at the low plateau to 5.6 to 6.3 % at the
high one, and offers an explanation it does not prove: the set stays at 8 kW and runs at
lower load in the small village (point 42 of section 14 of the design). This module
decomposes the price so that the explanation can be weighed.

Four costs are read on the certificate's own year, by the lines that certified it:

    A        the certified plant under the controller (``certify._evaluate_rule``);
    B_own    the same plant under the perfect pilot, on the installed set's own fuel line;
    B_cat    the same plant under the perfect pilot on the line below the whole catalogue,
             the commitment scaled to its largest set, as the certificates stored before
             session 4 decies costed it;
    C        the perfect pilot's own plant (``design_opt``) under the certificate's
             relaxation, which is ``z_opt``.

and the price splits into three steps that add up to it exactly:

    dispatch     A - B_own     the controller against anticipative dispatch, plant held;
    fuel line    B_own - B_rel  what the relaxation's fuel line takes off the set's own;
    plant        B_rel - C     what re-sizing for the perfect pilot saves it;
    tolerance    C - z         the perfect pilot's plant solved alone against the value
                               ``z`` the price is measured against, the programme's dual
                               bound since session 4 quattuordecies (its best solution
                               before): the solver's tolerance;

``B_rel`` being the certified plant under the certificate's relaxation: ``B_cat`` for a
certificate on the catalogue's line, ``B_own`` for one on the sets' own lines (the default
since session 4 decies), whose fuel-line step is then nil by construction.

Each cost is split into the same lines: the annuity of each component, the storage's at its
floor and apart from it its wear; the set's upkeep; the standing plant and the fixed terms;
fuel at the installed set's full-load consumption, fuel beyond it (the part-load surcharge
under a strategy, a credit under a relaxation whose line lies below the curve), energy not
served, and the grid. The model has no separate no-load term: its set has an efficiency
curve, so the part-load surcharge is where a no-load consumption would appear.

Since session 4 terdecies it holds under any strategy and on either basis, the certificate
being rebuilt under the strategy and the bases it was computed under
(``certify.apply_strategy_record``). The storage's floor is the least annuity any use gives
it (``Economics.annualised``): its calendar annuity when the pack is replaced at the shorter
of its two lives, the discount rate when it is replaced at its cycles; its wear is what the
life its use gives it adds above that floor, under a strategy from the strategy's discharge,
under the relaxation the greatest of its tangent cuts. The set's upkeep is its own line,
per running hour (and at least the year's floor of hours where it is serviced at the first of
its hours and a year), under the relaxation on its commitment; on the capital basis it stays
in the set's annuity and the line is nil. The dispatch step is the strategy's, whichever it
is, against the perfect pilot on the same plant.

Run with::

    python -m microgrid_expansion.exact.price_decomposition
"""
from __future__ import annotations

import itertools
import time
from pathlib import Path

import numpy as np

from .design_loss import RebuiltYear, _capacities, _plant, rebuild_certificate
from .simulator import Capacities, simulate
from .split_rule import CONNECTIONS, SITES, certificate_path

#: The lines every cost is split into, in the order they are printed. ``solver_tolerance``
#: is nil in every cost but the value the price is measured against (``decompose``).
LINES = ("pv_battery_bus", "pv_load_bus", "battery", "battery_wear", "inverter", "generator",
         "generator_upkeep", "standing_and_fixed", "fuel_at_full_load",
         "fuel_beyond_full_load", "unserved", "grid", "solver_tolerance")


def _full_load_l_kwh(unit, rating_kw: float) -> float:
    """Litres a kilowatt-hour at the set's rating: its best point on a convex curve's end."""
    return float(unit.fuel_litres(rating_kw, rating_kw)) / rating_kw if rating_kw > 0 else 0.0


def controller_terms(rebuilt: RebuiltYear, plant: Capacities) -> dict:
    """The strategy's annual cost of a plant, line by line, and what its set did."""
    from .certify import _evaluate_rule, _generator_for

    (instance, economics, battery, generator, controller, annualised, grid, coupling,
     catalogue) = rebuilt.payload
    unit = _generator_for(plant.generator_kw, generator, catalogue)
    dispatch = simulate(instance.demand_kw, instance.specific_yield, instance.t_amb_c,
                        plant, battery, unit, controller, grid=grid, coupling=coupling)
    n = instance.demand_kw.size
    scale = 8760.0 / n
    throughput = float(dispatch.discharge_kw.sum()) * scale
    add_pv, add_batt, add_inv, add_gen, add_pv_ac = economics.added_capacity(plant)
    # The pack's floor, the least annuity any use gives it, and the annuity on the life the
    # strategy's own discharge gives it; the difference is its wear.
    floor = annualised[1]
    on_its_life = economics.battery_annualised(plant.battery_kwh, throughput)
    price = unit.fuel_price_usd_l
    generator_kwh = float(dispatch.generator_kw.sum()) * scale
    fuel_usd = float(dispatch.fuel_litres.sum()) * price * scale
    full = generator_kwh * _full_load_l_kwh(unit, plant.generator_kw) * price
    unserved_kwh = float(dispatch.unserved_kw.sum()) * scale
    operating = dispatch.operating_cost(unit, voll_usd_kwh=economics.voll_usd_kwh) * scale
    hours = dispatch.running_hours * scale
    upkeep = unit.maintenance_usd_per_running_hour * unit.upkeep_hours(
        dispatch.running_hours, n, installed=plant.generator_kw > 0.0) * scale
    lines = {
        "pv_battery_bus": annualised[0] * add_pv,
        "pv_load_bus": (annualised[0] + economics.string_inverter_annualised()) * add_pv_ac,
        "battery": floor * add_batt,
        "battery_wear": (on_its_life - floor) * add_batt,
        "inverter": annualised[2] * add_inv,
        "generator": annualised[3] * add_gen,
        "generator_upkeep": upkeep,
        "standing_and_fixed": (economics.existing_plant_usd_yr_at(plant.battery_kwh,
                                                                  throughput)
                               + economics.grid_connection_usd_yr
                               + economics.infrastructure_usd_yr),
        "fuel_at_full_load": full,
        "fuel_beyond_full_load": fuel_usd - full,
        "unserved": unserved_kwh * economics.voll_usd_kwh,
    }
    lines["grid"] = operating - fuel_usd - lines["unserved"] - upkeep
    lines["solver_tolerance"] = 0.0
    total = float(sum(lines.values()))
    certified = _evaluate_rule(instance, plant, economics, battery, generator, controller,
                               annualised, grid, coupling, catalogue)
    return {
        "strategy": controller.label,
        "total_usd_yr": total,
        "evaluate_rule_usd_yr": float(certified),
        "lines_usd_yr": lines,
        "generator_kwh": generator_kwh,
        "fuel_litres": float(dispatch.fuel_litres.sum()) * scale,
        "fuel_l_kwh": (float(dispatch.fuel_litres.sum()) * scale / generator_kwh
                       if generator_kwh > 0 else 0.0),
        "full_load_l_kwh": _full_load_l_kwh(unit, plant.generator_kw),
        "generator_hours": hours,
        "generator_mean_load_fraction": (generator_kwh / (hours * plant.generator_kw)
                                         if hours > 0 and plant.generator_kw > 0 else 0.0),
        "unserved_kwh": unserved_kwh,
        "discharge_kwh": throughput,
    }


def pilot_terms(rebuilt: RebuiltYear, plant: Capacities, fuel_line: str = "own") -> dict:
    """The perfect pilot's annual cost of a plant held fixed, line by line.

    ``fuel_line`` is ``"own"``, the installed set's minorant with the commitment scaled to
    its rating, or ``"catalogue"``, the line below every set of the catalogue with the
    commitment scaled to the largest, which is how the certificates stored before session
    4 decies costed a plant when they minimised over the lattice.
    """
    from .certify import _generator_for
    from .lower_bound import CapacityBox, cost_optimal_dispatch

    (instance, economics, battery, generator, _controller, _annualised, grid, coupling,
     catalogue) = rebuilt.payload
    if fuel_line not in ("own", "catalogue"):
        raise ValueError(f"fuel_line is 'own' or 'catalogue', not {fuel_line!r}")
    ratings = rebuilt.ratings
    box = CapacityBox(pv_kw=(plant.pv_kw, plant.pv_kw),
                      battery_kwh=(plant.battery_kwh, plant.battery_kwh),
                      inverter_kw=(plant.inverter_kw, plant.inverter_kw),
                      generator_kw=(plant.generator_kw, plant.generator_kw),
                      pv_ac_kw=(plant.pv_ac_kw, plant.pv_ac_kw), architecture="mixed")
    n = instance.demand_kw.size
    solved = cost_optimal_dispatch(
        instance, box, economics, battery, generator, relax_commitment=True,
        weights=np.full(n, 8760.0 / n), solver=rebuilt.settings.solver.name,
        terminal="free", initial_soc_fraction=battery.initial_soc_fraction, grid=grid,
        coupling=coupling, detail=True, fuel_line=fuel_line,
        fuel_ratings=(min(ratings), max(ratings)) if fuel_line == "catalogue" else None)
    parts = solved.parts
    unit = _generator_for(plant.generator_kw, generator, catalogue)
    full = (parts["generator_kwh"] * _full_load_l_kwh(unit, plant.generator_kw)
            * economics.fuel_usd_l)
    lines = dict(parts["capital_usd_yr"])
    # The relaxation's own wear (the greatest of its tangent cuts, above the pack's floor,
    # when the pack is replaced at its cycles) and its upkeep (on its commitment).
    lines["battery_wear"] = parts["battery_wear_usd"]
    lines["generator_upkeep"] = parts["maintenance_usd"]
    lines.update({"fuel_at_full_load": full,
                  "fuel_beyond_full_load": parts["fuel_usd"] - full,
                  "unserved": parts["unserved_usd"], "grid": parts["grid_usd"],
                  "solver_tolerance": 0.0})
    return {
        "total_usd_yr": float(sum(lines.values())),
        "relaxation_usd_yr": float(solved.value),
        "lines_usd_yr": {k: lines[k] for k in LINES},
        "generator_kwh": parts["generator_kwh"],
        "fuel_litres": parts["fuel_litres"],
        "fuel_l_kwh": (parts["fuel_litres"] / parts["generator_kwh"]
                       if parts["generator_kwh"] > 0 else 0.0),
        "full_load_l_kwh": _full_load_l_kwh(unit, plant.generator_kw),
        "fuel_line": parts["fuel_line"],
        "unserved_kwh": parts["unserved_kwh"],
        "discharge_kwh": parts["discharge_kwh"],
        "termination": solved.termination,
    }


def _difference(upper: dict, lower: dict) -> dict:
    return {line: upper["lines_usd_yr"][line] - lower["lines_usd_yr"][line] for line in LINES}


def decompose(rebuilt: RebuiltYear) -> dict:
    """The price of one certificate in three steps, each split into the same lines.

    The certificate's relaxation is read from its record: one stored before session 4
    decies carries no ``fuel_line`` and was computed on the catalogue's.
    """
    started = time.time()
    stored = rebuilt.stored
    line = stored.get("fuel_line", "catalogue")
    certified = _capacities(stored["design"])
    optimum = _capacities(stored["design_opt"])
    costs = {
        "controller_at_certified": controller_terms(rebuilt, certified),
        "pilot_at_certified_own_line": pilot_terms(rebuilt, certified, "own"),
        "pilot_at_certified_catalogue_line": pilot_terms(rebuilt, certified, "catalogue"),
        "pilot_at_its_optimum": pilot_terms(rebuilt, optimum, line),
    }
    a, b_own, b_cat, c = (costs[k] for k in ("controller_at_certified",
                                             "pilot_at_certified_own_line",
                                             "pilot_at_certified_catalogue_line",
                                             "pilot_at_its_optimum"))
    b_rel = b_cat if line == "catalogue" else b_own
    # The value the price is measured against: the programme's dual bound since session 4
    # quattuordecies, its best solution before (``z_opt_usd_yr`` either way). The perfect
    # pilot's plant solved alone, ``C``, lies between the two; what separates it from that
    # value is the solver's tolerance, its own step, so that the steps add up to the price
    # as the certificate states it (part F4). Positive against the dual bound, and negative,
    # by the 0.27 $/yr of the reference case, against a best solution.
    anchor_usd = float(stored["z_opt_usd_yr"])
    anchor = {"total_usd_yr": anchor_usd,
              "lines_usd_yr": {**c["lines_usd_yr"],
                               "solver_tolerance": anchor_usd - c["total_usd_yr"]}}
    costs["price_measured_against"] = {
        "what": stored.get("price_against", "incumbent"), **anchor}
    steps = {"dispatch": _difference(a, b_own), "fuel_line": _difference(b_own, b_rel),
             "plant": _difference(b_rel, c), "solver_tolerance": _difference(c, anchor)}
    # Outside the chain: the perfect pilot's plant on its own set's line. On a certificate
    # of the catalogue's line it brackets what the relaxation on the sets' own lines would
    # report: its optimum lies between z_opt and the cheaper of the two plants held on
    # their own lines. On a certificate of the own lines it is the optimum itself.
    c_own = pilot_terms(rebuilt, optimum, "own")
    costs["pilot_at_its_optimum_own_line"] = c_own
    totals = {name: float(sum(step.values())) for name, step in steps.items()}
    price = a["total_usd_yr"] - anchor_usd
    by_line = {line: sum(step[line] for step in steps.values()) for line in LINES}
    # The reading the manuscript's explanation is weighed against, in dollars and in points
    # of the price as the certificate states it (against the plant's cost under the
    # relaxation, the fixed terms left out). The terms add up to the price.
    dispatch = steps["dispatch"]
    reading = {
        "part_load_surcharge": a["lines_usd_yr"]["fuel_beyond_full_load"],
        "more_diesel_energy": dispatch["fuel_at_full_load"],
        "own_line_below_full_load": (dispatch["fuel_beyond_full_load"]
                                     - a["lines_usd_yr"]["fuel_beyond_full_load"]),
        "unserved": dispatch["unserved"],
        "storage_wear": dispatch["battery_wear"],
        "set_upkeep": dispatch["generator_upkeep"],
        "standing_and_fixed": dispatch["standing_and_fixed"],
        "grid": dispatch["grid"],
        "catalogue_fuel_line": totals["fuel_line"],
        "plant": totals["plant"],
        "solver_tolerance": totals["solver_tolerance"],
    }
    # Against what the price is measured against, as the certificate reads it, in its gap as
    # in its denominator.
    denominator = max(anchor_usd - c["lines_usd_yr"]["standing_and_fixed"], 1.0)
    from .certify import strategy_record

    return {
        "certificate": rebuilt.path.name,
        **strategy_record(rebuilt.settings),
        "fuel_line": line,
        "site": stored["site"],
        "connection": stored["connection"].get("trajectory"),
        "households_last_month": sum(stored["connection"]["connected_last_month"].values()),
        "certified_design": _plant(certified),
        "cost_optimal_design": _plant(optimum),
        "stored_z_rule_usd_yr": stored["z_rule_usd_yr"],
        "stored_z_opt_usd_yr": stored["z_opt_usd_yr"],
        "stored_price_against": stored.get("price_against", "incumbent"),
        "stored_price_abs_usd_yr": stored["price_abs_usd_yr"],
        "stored_price_rel_pct": stored["price_rel_pct"],
        "controller_minus_stored_z_rule_usd_yr": a["total_usd_yr"] - stored["z_rule_usd_yr"],
        "optimum_minus_stored_z_opt_usd_yr": c["total_usd_yr"] - stored["z_opt_usd_yr"],
        "costs": costs,
        "price_usd_yr": price,
        "steps_usd_yr": totals,
        "steps_by_line_usd_yr": steps,
        "price_by_line_usd_yr": by_line,
        "reading_usd_yr": reading,
        "reading_points_of_price": {k: 100.0 * v / denominator for k, v in reading.items()},
        "price_pct": 100.0 * price / denominator,
        "price_on_own_lines_pct_between": [
            100.0 * (a["total_usd_yr"] - min(b_own["total_usd_yr"], c_own["total_usd_yr"]))
            / denominator, 100.0 * price / denominator],
        "seconds": round(time.time() - started, 1),
    }


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json

    from ..paths import RESULTS_DIR
    from .tree_value import _head

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--sites", nargs="+", default=list(SITES), choices=SITES)
    parser.add_argument("--connections", nargs="+", default=list(CONNECTIONS),
                        choices=CONNECTIONS)
    parser.add_argument("--certificate-suffix", default="",
                        help="read the certificates stored under this suffix (certify "
                             "--suffix), and name the summary after it")
    parser.add_argument("--out", type=Path, default=None,
                        help="default: summary_price_decomposition_year4<suffix>.json")
    args = parser.parse_args(argv)
    if args.out is None:
        args.out = (RESULTS_DIR
                    / f"summary_price_decomposition_year4{args.certificate_suffix}.json")

    record = {"commit": _head(), "lines": list(LINES), "certificates": {}}
    for site, connection in itertools.product(args.sites, args.connections):
        result = decompose(rebuild_certificate(
            certificate_path(site, connection, suffix=args.certificate_suffix)))
        record["certificates"][f"{site}_{connection}"] = result
        steps = result["steps_usd_yr"]
        print(f"  {site} {connection}: price {result['price_usd_yr']:,.1f} $/yr "
              f"(stored {result['stored_price_abs_usd_yr']:,.1f}) = dispatch "
              f"{steps['dispatch']:,.1f} + fuel line {steps['fuel_line']:,.1f} + plant "
              f"{steps['plant']:,.1f} + solver tolerance {steps['solver_tolerance']:,.2f} "
              f"({result['seconds']:.0f} s)", flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(record, indent=2))
    print(f"written {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
