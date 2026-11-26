"""What sizing for a perfect pilot costs a plant the controller will run.

The anticipative dispatch is the information-relaxation bound of the certificate: its value
minorises the controller's cost at every plant, and the gap between the two optima is the
price of the controller. A shorter route to a plan would size under that relaxation and then
correct the plant by simulating the controller. Two quantities decide whether the shortcut
is worth taking, and the certificate of one year holds everything needed to measure both:

    design loss     C_ctrl(x_PP) - C_ctrl(x*), the controller's cost of the plant the
                    perfect pilot prefers, against the certified optimum;
    adjusted loss   C_ctrl(descent from x_PP) - C_ctrl(x*), what remains once that plant
                    has been corrected by a simulation-evaluated coordinate descent.

Both are costed by the certificate's own oracle, through the same function, on the same
year, so that they are differences on one basis and not readings of two models. The
descent is the primal heuristic of the tree (``tree_certify.certify_tree``) applied to one
year: coarse to fine, every one-coordinate move scored, the improving ones composed, the
converter raised to admit the array it is given.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Sequence

from .simulator import Capacities

#: The four quantities sold in modules; the generating set is one rating of a catalogue.
MODULAR = ("pv_kw", "pv_ac_kw", "battery_kwh", "inverter_kw")


@dataclass
class Descent:
    """Where a descent ended, from where, and what it cost to get there."""

    start: Capacities
    start_value: float
    design: Capacities
    value: float
    evaluations: int
    rounds: int


def admit(design: Capacities, ratio_dc: float, ratio_ac: float,
          inverter_unit_kw: float) -> Capacities:
    """Raise the converter, by whole units, until it admits both parts of the array.

    The certified optima sit on the admission ceiling, so a single module of array more is
    inadmissible and a single unit of converter more buys nothing: the improving move is the
    pair, which a search moving one coordinate at a time cannot see. Repairing every move
    turns it into the pair it was reaching for. A plant already admitted is returned as is.
    """
    needed = design.pv_kw / ratio_dc
    if ratio_ac > 0:
        needed = max(needed, design.pv_ac_kw / ratio_ac)
    if needed <= design.inverter_kw + 1e-9:
        return design
    return replace(design, inverter_kw=math.ceil(needed / inverter_unit_kw - 1e-9)
                   * inverter_unit_kw)


def _stepped(design: Capacities, field: str, direction: int, step: float,
             ratings: Sequence[float]) -> Capacities:
    """One coordinate moved in the unit it is sold in; the set to the next rating."""
    if field == "generator_kw":
        here = min(range(len(ratings)), key=lambda k: abs(ratings[k] - design.generator_kw))
        there = min(max(here + direction, 0), len(ratings) - 1)
        return replace(design, generator_kw=float(ratings[there]))
    value = round(max(getattr(design, field) + direction * step, 0.0), 9)
    return replace(design, **{field: value})


def descend(start: Capacities, evaluate: Callable[[list[Capacities]], list[float]],
            units: dict[str, float], ratings: Sequence[float], ratio_dc: float,
            ratio_ac: float, scales: Sequence[int] = (8, 4, 2, 1),
            max_rounds: int = 12) -> Descent:
    """Coordinate descent from ``start`` under the controller, as the tree's descent runs.

    ``evaluate`` costs a batch of plants and is the only oracle the descent consults; a
    plant it calls infinite is not taken. Each round scores every one-coordinate move at
    the current scale, composes the improving ones, one per coordinate and best first, and
    keeps the composition if it beats the best single move. A scale that stops paying is
    halved. The value returned is never above the start's: every plant reached was costed.
    """
    ratings = tuple(sorted(float(r) for r in ratings))
    fields = MODULAR + ("generator_kw",)
    inverter_unit = units["inverter_kw"]

    def moved(design: Capacities, moves: list[tuple[str, int]], scale: int) -> Capacities:
        for field, direction in moves:
            design = _stepped(design, field, direction,
                              units.get(field, 0.0) * scale, ratings)
        return admit(design, ratio_dc, ratio_ac, inverter_unit)

    best = start
    best_value = evaluate([start])[0]
    start_value, evaluations, rounds = best_value, 1, 0
    for scale in sorted(set(int(s) for s in scales), reverse=True):
        for _ in range(max_rounds):
            grid = [(f, d) for f in fields for d in (+1, -1)]
            candidates = [moved(best, [m], scale) for m in grid]
            values = evaluate(candidates)
            evaluations += len(candidates)
            rounds += 1
            improving = sorted((v, k) for k, v in enumerate(values)
                               if v < best_value - 1e-9)
            if not improving:
                break
            taken, seen = [], set()
            for _, k in improving:
                field, _direction = grid[k]
                if field in seen:
                    continue
                seen.add(field)
                taken.append(grid[k])
            composed = moved(best, taken, scale)
            composed_value = evaluate([composed])[0]
            evaluations += 1
            if composed_value < improving[0][0]:
                best, best_value = composed, composed_value
            else:
                best, best_value = candidates[improving[0][1]], improving[0][0]
    return Descent(start=start, start_value=start_value, design=best, value=best_value,
                   evaluations=evaluations, rounds=rounds)


def design_loss(certified: Capacities, cost_optimal: Capacities,
                evaluate: Callable[[list[Capacities]], list[float]],
                units: dict[str, float], ratings: Sequence[float], ratio_dc: float,
                ratio_ac: float, scales: Sequence[int] = (8, 4, 2, 1)) -> dict:
    """The two losses, in dollars a year and in per cent of the certified optimum's cost.

    Also descends from the certified plant itself. Nothing on the certificate's lattice
    can beat it, so a descent that does so has left the lattice -- through the split of the
    array between the two buses, which the lattice derives rather than searches -- and the
    figure says how much the derivation leaves on the table.
    """
    certified_value, opt_value = evaluate([certified, cost_optimal])
    adjusted = descend(cost_optimal, evaluate, units, ratings, ratio_dc, ratio_ac,
                       scales=scales)
    check = descend(certified, evaluate, units, ratings, ratio_dc, ratio_ac,
                    scales=scales)

    def pct(value: float) -> float:
        return 100.0 * value / certified_value

    design = opt_value - certified_value
    after = adjusted.value - certified_value
    return {
        "certified_usd_yr": certified_value,
        "cost_optimal_usd_yr": opt_value,
        "design_loss_usd_yr": design, "design_loss_pct": pct(design),
        "adjusted_usd_yr": adjusted.value,
        "adjusted_loss_usd_yr": after, "adjusted_loss_pct": pct(after),
        "adjusted_design": _plant(adjusted.design),
        "descent_evaluations": adjusted.evaluations, "descent_rounds": adjusted.rounds,
        "descent_from_certified_usd_yr": check.value,
        "descent_from_certified_design": _plant(check.design),
        "descent_from_certified_gain_usd_yr": certified_value - check.value,
    }


def _plant(design: Capacities) -> dict:
    return {"pv_kw": design.pv_kw, "pv_ac_kw": design.pv_ac_kw,
            "battery_kwh": design.battery_kwh, "inverter_kw": design.inverter_kw,
            "generator_kw": design.generator_kw}


def _capacities(plant: dict) -> Capacities:
    return Capacities(pv_kw=float(plant["pv_kw"]), battery_kwh=float(plant["battery_kwh"]),
                      inverter_kw=float(plant["inverter_kw"]),
                      generator_kw=float(plant["generator_kw"]),
                      pv_ac_kw=float(plant.get("pv_ac_kw", 0.0)), architecture="mixed")


@dataclass
class RebuiltYear:
    """A stored certificate of one year, its year rebuilt by the lines that certified it.

    ``payload`` is what the certificate's evaluator takes, in its order: the year, the
    economics, the battery, the generator, the controller, the annuities, the grid, the
    coupling and the generator catalogue.
    """

    path: Path
    stored: dict
    settings: object
    built: object
    payload: tuple
    units: dict
    ratings: list

    @property
    def instance(self):
        return self.built.instance


def rebuild_certificate(path: Path) -> RebuiltYear:
    """Rebuild the year a stored certificate of one year certified, and its oracle.

    Refused for a village with its plant, and refused when the rebuilt year is not at the
    age the certificate records: a difference read off another year means nothing.
    """
    import json

    from ..settings import default_settings
    from .certify import (_generator_catalogue, _grid_link, apply_strategy_record,
                          certified_instance, oracle_parts)

    stored = json.loads(Path(path).read_text())
    if stored.get("brownfield"):
        raise SystemExit("a brownfield certificate is not handled here")
    # Under the strategy and the bases it was computed under, not the defaults of the day.
    settings = apply_strategy_record(default_settings(), stored)
    settings.economics.value_of_lost_load_usd_kwh = float(stored["voll_usd_kwh"])
    settings.infrastructure.network_loss_fraction = float(stored["network_loss_fraction"])
    connection = stored["connection"]
    if connection.get("trajectory"):
        settings.connection.trajectory = connection["trajectory"]
    settings.validate()
    built = certified_instance(stored["site"], settings, year=int(stored["year"]),
                               trajectory=stored["trajectory"],
                               node_year=connection["node_year"])
    if built.village_age != int(stored["maturity_months"]):
        raise SystemExit(f"rebuilt a year at {built.village_age} months, the certificate "
                         f"is at {stored['maturity_months']}")
    economics, battery, generator, controller, annualised = oracle_parts(settings, "mixed")
    payload = (built.instance, economics, battery, generator, controller, annualised,
               _grid_link(built.instance, settings), settings.coupling,
               _generator_catalogue(settings.generators,
                                    settings.economics.diesel_price_usd_l))
    units = {"pv_kw": settings.photovoltaic.unit_kw, "pv_ac_kw": settings.photovoltaic.unit_kw,
             "battery_kwh": settings.battery.unit_kwh, "inverter_kw": settings.inverter.unit_kw}
    return RebuiltYear(path=Path(path), stored=stored, settings=settings, built=built,
                       payload=payload, units=units,
                       ratings=[g.rating_kw for g in settings.generators])


def main(argv: list[str] | None = None) -> int:
    """Measure the design loss of the perfect pilot on a stored certificate of one year."""
    import argparse
    import json

    from ..paths import RESULTS_DIR
    from .certify import _Evaluator

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--certificate", type=Path,
                        default=RESULTS_DIR / ("summary_certification_samionta_central_"
                                               "mixed_m48_voll1_ccentral.json"),
                        help="the stored certificate whose two plants are compared")
    parser.add_argument("--out", type=Path,
                        default=RESULTS_DIR / "summary_design_loss_samionta.json")
    parser.add_argument("--workers", type=int, default=None)
    args = parser.parse_args(argv)

    started = time.time()
    rebuilt = rebuild_certificate(args.certificate)
    stored, settings, built = rebuilt.stored, rebuilt.settings, rebuilt.built
    connection = stored["connection"]
    payload, units, ratings = rebuilt.payload, rebuilt.units, rebuilt.ratings
    certified = _capacities(stored["design"])
    cost_optimal = _capacities(stored["design_opt"])
    with _Evaluator(payload, workers=args.workers) as evaluator:
        record = design_loss(certified, cost_optimal, evaluator.map, units, ratings,
                             settings.coupling.dc_ac_ratio_max, settings.coupling.ac_ratio_max)

    # The year rebuilt must be the year certified, or the differences mean nothing.
    drift = record["certified_usd_yr"] - float(stored["z_rule_usd_yr"])
    record = {
        "site": stored["site"], "certificate": args.certificate.name,
        "plan_year": connection["plan_year"], "village_age_months": built.village_age,
        "connection_trajectory": connection.get("trajectory"),
        "certified_design": stored["design"], "cost_optimal_design": stored["design_opt"],
        "stored_z_rule_usd_yr": stored["z_rule_usd_yr"],
        "stored_z_opt_usd_yr": stored["z_opt_usd_yr"],
        "stored_price_rel_pct": stored["price_rel_pct"],
        "rebuilt_minus_stored_usd_yr": drift,
        **record,
        "seconds": time.time() - started,
    }
    print(f"  certified plant      : {record['certified_usd_yr']:,.2f} $/yr "
          f"(stored {stored['z_rule_usd_yr']:,.2f})")
    print(f"  perfect pilot's plant: {record['cost_optimal_usd_yr']:,.2f} $/yr, design loss "
          f"{record['design_loss_usd_yr']:,.0f} $/yr ({record['design_loss_pct']:.2f} %)")
    print(f"  after the descent    : {record['adjusted_usd_yr']:,.2f} $/yr, adjusted loss "
          f"{record['adjusted_loss_usd_yr']:,.0f} $/yr ({record['adjusted_loss_pct']:.2f} %)"
          f" at {record['adjusted_design']}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(record, indent=2))
    print(f"written {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
