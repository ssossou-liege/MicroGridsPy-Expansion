"""The split of the field between the two buses, tested on the six certificates of year 4.

The certificate of one year and the nodal bound both count the field as a whole and derive
its split: the battery's bus filled to what the hybrid inverter's trackers admit
(``dc_ac_ratio_max`` times its rating), the rest on the load's bus behind string inverters
(``certify.Lattice.capacities``). That removes a dimension, and it is a rule, not a theorem
(point 40 of section 14 of the design). This module tests it where the manuscript reads the
certificates: the bench village at year 4, Samionta and Gbowele, under low, central and high
connection.

For each certificate the whole lattice is simulated under the controller, so that the ten
cheapest plants after the certified one are known exactly rather than guessed; then every
layout of each of those eleven fields in whole modules that the two converters admit is
simulated too. The rule fails at a plant where some layout costs less than the rule's split.

The rule's split is not always in whole modules: when the ceiling falls between two modules,
a quarter of a kilowatt-peak above the last whole one on a 12.5 kW inverter, the rule puts
the fraction on the battery's bus. Where the rule holds, its value is therefore a lower
bound on every layout of the same field, and the certified plant's cheapest whole layout
bounds the buildable optimum from above: both are reported.

Run with::

    python -m microgrid_expansion.exact.split_rule
"""
from __future__ import annotations

import itertools
import time
from pathlib import Path

import numpy as np

from .design_loss import RebuiltYear, _plant, rebuild_certificate
from .simulator import Capacities

#: The certificates of year 4 the manuscript keeps marked, by village and connection.
SITES = ("samionta", "gbowele")
CONNECTIONS = ("low", "central", "high")


def certificate_path(site: str, connection: str, directory: Path | None = None,
                     suffix: str = "") -> Path:
    """The stored certificate of the bench village at year 4 under ``connection``.

    ``suffix`` is the one ``certify --suffix`` appended to its name.
    """
    from ..paths import RESULTS_DIR

    directory = RESULTS_DIR if directory is None else directory
    return directory / (f"summary_certification_{site}_central_mixed_m48_voll1_c{connection}"
                        f"{suffix}.json")


def lattice_of(rebuilt: RebuiltYear):
    """The certificate's lattice, built by the line its command builds it with."""
    from .certify import Lattice

    return Lattice.around(rebuilt.instance, rebuilt.settings)


def lattice_plants(lattice) -> list[Capacities]:
    """Every wirable plant of the lattice, its field split by the rule.

    In the order and under the admission the certificate's enumeration uses, so that the
    count is the certificate's ``lattice_size``.
    """
    return [lattice.capacities(p, b, i, g)
            for p, b, i, g in itertools.product(
                range(lattice.n_pv[0], lattice.n_pv[1] + 1),
                range(lattice.n_batt[0], lattice.n_batt[1] + 1),
                range(lattice.n_inv[0], lattice.n_inv[1] + 1),
                lattice.generator_ratings)
            if lattice.admits(p, i)]


def layouts(plant: Capacities, unit_kw: float, ratio_dc: float,
            ratio_ac: float) -> list[Capacities]:
    """Every split of the plant's field into whole modules that both converters admit."""
    field = plant.pv_kw + plant.pv_ac_kw
    modules = int(round(field / unit_kw))
    out = []
    for k in range(modules + 1):
        dc = k * unit_kw
        ac = round(field - dc, 9)
        if (dc <= ratio_dc * plant.inverter_kw + 1e-9
                and ac <= ratio_ac * plant.inverter_kw + 1e-9):
            out.append(Capacities(pv_kw=dc, battery_kwh=plant.battery_kwh,
                                  inverter_kw=plant.inverter_kw,
                                  generator_kw=plant.generator_kw, pv_ac_kw=ac,
                                  architecture=plant.architecture))
    return out


def check_certificate(rebuilt: RebuiltYear, evaluator, cheapest: int = 10) -> dict:
    """The rule against every whole-module layout at the certified plant and its runners-up.

    ``evaluator`` costs a batch of plants under the certificate's controller
    (``certify._Evaluator.map``).
    """
    started = time.time()
    lattice = lattice_of(rebuilt)
    plants = lattice_plants(lattice)
    values = np.asarray(evaluator(plants), dtype=float)
    order = np.argsort(values, kind="stable")[: cheapest + 1]
    stored = rebuilt.stored
    certified = plants[int(order[0])]
    coupling = rebuilt.settings.coupling
    unit = rebuilt.units["pv_kw"]

    chosen = [plants[int(k)] for k in order]
    every = [layouts(p, unit, coupling.dc_ac_ratio_max, coupling.ac_ratio_max) for p in chosen]
    flat = [layout for group in every for layout in group]
    costs = iter(evaluator(flat))

    rows, failures = [], 0
    for rank, (plant, group) in enumerate(zip(chosen, every)):
        rule_value = float(values[int(order[rank])])
        layout_values = [next(costs) for _ in group]
        best = int(np.argmin(layout_values))
        on_ceiling = max(group, key=lambda c: c.pv_kw)
        ceiling_value = layout_values[group.index(on_ceiling)]
        failed = layout_values[best] < rule_value - 1e-6
        failures += int(failed)
        rows.append({
            "rank": rank,
            "plant": _plant(plant),
            "rule_usd_yr": rule_value,
            "rule_split_in_whole_modules": bool(
                abs(plant.pv_kw / unit - round(plant.pv_kw / unit)) < 1e-9),
            "layouts": len(group),
            "best_layout": _plant(group[best]),
            "best_layout_usd_yr": layout_values[best],
            "best_minus_rule_usd_yr": layout_values[best] - rule_value,
            "battery_bus_filled_in_whole_modules_usd_yr": ceiling_value,
            "best_is_battery_bus_filled": group[best].pv_kw == on_ceiling.pv_kw,
            "worst_layout_usd_yr": max(layout_values),
            "fails": bool(failed),
        })
    certified_row = rows[0]
    return {
        "certificate": rebuilt.path.name,
        "site": stored["site"],
        "connection": stored["connection"].get("trajectory"),
        "lattice_size": len(plants),
        "stored_lattice_size": stored["lattice_size"],
        "certified_plant": _plant(certified),
        "stored_design": stored["design"],
        "certified_usd_yr": certified_row["rule_usd_yr"],
        "stored_z_rule_usd_yr": stored["z_rule_usd_yr"],
        "rebuilt_minus_stored_usd_yr": certified_row["rule_usd_yr"] - stored["z_rule_usd_yr"],
        "plants_checked": len(rows),
        "layouts_simulated": len(flat),
        "failures": failures,
        "buildable_optimum_between_usd_yr": [certified_row["rule_usd_yr"],
                                             certified_row["best_layout_usd_yr"]],
        "plants": rows,
        "seconds": round(time.time() - started, 1),
    }


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json

    from ..paths import RESULTS_DIR
    from .certify import _Evaluator
    from .tree_value import _head

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--sites", nargs="+", default=list(SITES), choices=SITES)
    parser.add_argument("--connections", nargs="+", default=list(CONNECTIONS),
                        choices=CONNECTIONS)
    parser.add_argument("--cheapest", type=int, default=10,
                        help="plants after the certified one whose layouts are tested")
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--out", type=Path,
                        default=RESULTS_DIR / "summary_split_rule_year4.json")
    args = parser.parse_args(argv)

    record = {"commit": _head(), "cheapest": args.cheapest, "certificates": {}}
    for site, connection in itertools.product(args.sites, args.connections):
        rebuilt = rebuild_certificate(certificate_path(site, connection))
        with _Evaluator(rebuilt.payload, workers=args.workers) as evaluator:
            result = check_certificate(rebuilt, evaluator.map, cheapest=args.cheapest)
        record["certificates"][f"{site}_{connection}"] = result
        print(f"  {site} {connection}: lattice {result['lattice_size']:,}, "
              f"certified {result['certified_usd_yr']:,.2f} $/yr "
              f"(stored {result['stored_z_rule_usd_yr']:,.2f}), "
              f"{result['plants_checked']} plants, {result['layouts_simulated']} layouts, "
              f"{result['failures']} failures, buildable optimum within "
              f"{result['buildable_optimum_between_usd_yr'][1] - result['certified_usd_yr']:,.2f}"
              f" $/yr ({result['seconds']:.0f} s)", flush=True)
    record["failures"] = sum(r["failures"] for r in record["certificates"].values())
    record["plants_checked"] = sum(r["plants_checked"] for r in record["certificates"].values())
    record["layouts_simulated"] = sum(r["layouts_simulated"]
                                      for r in record["certificates"].values())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(record, indent=2))
    print(f"written {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
