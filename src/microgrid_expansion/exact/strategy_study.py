"""The dispatch strategies of session 4 duodecies, read at a fixed plant.

At one plant -- by default the certified plant of the reference case, Samionta in the plan's
year 4 under central connection -- every strategy is simulated over the certified year and
read line by line: fuel, running hours, starts, the set's mean loading, its energy and the
share of it that goes into the battery, energy not served, energy curtailed, equivalent
cycles, the pack's life and the operating cost; once with the pack replaced at its cycles
and the set's upkeep per running hour, once on the bases every earlier result was computed
on, so that the two changes are read apart from the strategy. The relaxation at the same
plant is read beside them.

Two readings follow Barley and Winn (1996, section 7): the energy the set put into the battery
that is still there at the first hour of photovoltaic surplus, and the part of it the sun then
makes useless, curtailing what the battery could have taken instead; and the starts in the two
hours before the surplus, the dawn starts a fixed threshold makes and a forecast should not.

``minorant`` checks Proposition 1 under the new bases on a grid of plants around the reference
plant: at every plant, the relaxation does not exceed the cost under any strategy.

    python -m microgrid_expansion.exact.strategy_study table
    python -m microgrid_expansion.exact.strategy_study minorant
"""
from __future__ import annotations

import copy
import itertools
import json
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np

from ..paths import RESULTS_DIR
from ..settings import default_settings
from .simulator import BatteryModel, Capacities, Controller, GeneratorModel, simulate

#: The reference case: the certified plant of Samionta, year 4, central connection.
REFERENCE = "summary_certification_samionta_central_mixed_m48_voll1_ccentral.json"

#: The strategies compared at a fixed plant (part D1). The charge power the inverters accept
#: from the set at Samionta, 6.6 kW at the battery's terminals, is read on its log (part A2).
OPERATOR_CHARGE_KW = 6.6


def strategies(charge_kw: float = OPERATOR_CHARGE_KW) -> dict[str, Controller]:
    """Every strategy of the comparison, by the name the tables use.

    The controller's entries take its defaults: since session 4 terdecies the peak in the
    need and half an hour of least run (``Controller.need_counts_peak``,
    ``MIN_RUN_DEFAULT_H``), at a margin of 1.0; two of them run the need to the full battery
    instead of the first surplus, an option since session 4 quattuordecies.
    """
    return {
        "reference_rule": Controller(strategy="reserve_load_following"),
        "A_operator": Controller(strategy="inverter_thresholds",
                                 generator_charge_kw=charge_kw),
        "A_full_power": Controller(strategy="inverter_thresholds", generator_charge_kw=None),
        "B_late_perfect": Controller(strategy="controller_full_power", start_rule="late"),
        "B_early_perfect": Controller(strategy="controller_full_power", start_rule="early"),
        "B_late_persistence": Controller(strategy="controller_full_power", start_rule="late",
                                         forecast="persistence"),
        "B_early_persistence": Controller(strategy="controller_full_power",
                                          start_rule="early", forecast="persistence"),
        "B_late_persistence_1d": Controller(strategy="controller_full_power",
                                            start_rule="late", forecast="persistence",
                                            persistence_days=1),
        # The need to the full battery, an option (session 4 quattuordecies, part G).
        "B_late_perfect_need_to_full": Controller(strategy="controller_full_power",
                                                  start_rule="late",
                                                  need_until="battery_full"),
        "B_late_persistence_need_to_full": Controller(strategy="controller_full_power",
                                                      start_rule="late",
                                                      forecast="persistence",
                                                      need_until="battery_full"),
    }


def on_bases(settings, replacement: str, maintenance: str, calendar_years: int | None = None):
    """A copy of the project on one replacement basis and one upkeep basis, and the pack's
    calendar life where it is named."""
    project = copy.deepcopy(settings)
    project.battery.replacement = replacement
    if calendar_years is not None:
        project.battery.lifetime_years = int(calendar_years)
    for spec in project.generators:
        spec.maintenance = maintenance
    return project


#: The bases of the comparison, as (the pack's replacement, the set's upkeep, the pack's
#: calendar life): ``new``, the pack at its cycles and the upkeep per hour (session 4
#: duodecies, author, 25 November 2026); ``old``, every result before it, the shorter of the
#: two lives at 16 years and the upkeep on the capital; ``service_floor``, the pack at its
#: cycles and the set serviced at the first of 500 hours and a year (session 4 terdecies's
#: defaults); ``calendar_ceiling``, the shorter of the two lives at 15 years and the yearly
#: service (the defaults of sessions 4 quattuordecies and 4 quindecies, author, 26 November
#: 2026); ``calendar_ten``, the same at 10 years (the defaults since session 4
#: septendecies, author, 27 November 2026).
ALL_BASES = {"new": ("cycles", "running_hours", 16),
             "old": ("calendar_or_cycles", "capital", 16),
             "service_floor": ("cycles", "running_hours_or_year", 16),
             "calendar_ceiling": ("calendar_or_cycles", "running_hours_or_year", 15),
             "calendar_ten": ("calendar_or_cycles", "running_hours_or_year", 10)}
#: What ``table`` reads: the defaults and every result's before session 4 duodecies.
BASES = {"current": ALL_BASES["calendar_ten"], "old": ALL_BASES["old"]}


# ------------------------------------------------------------------ what the set leaves
def dawn_readings(dispatch, demand_kw: np.ndarray, pv_kw: np.ndarray,
                  charge_efficiency: float) -> dict:
    """The set's energy in the battery at each first hour of surplus, and the dawn starts.

    The battery's content is split between what the set put in and the rest, mixed: each
    hour the set's share falls with the battery's own losses and discharge in proportion,
    and rises by what the set stores (``Dispatch.generator_charge_kw`` times the charge
    efficiency). At the first hour of each period of photovoltaic surplus (the array above
    the load, as the reserve counts it) the set's share is read; what of it the sun then
    makes useless is the smaller of it and the array energy curtailed before the next
    period's first hour.
    """
    soc = np.asarray(dispatch.soc_kwh, dtype=float)
    n = demand_kw.size
    gen_in = (np.zeros(n) if dispatch.generator_charge_kw is None
              else np.asarray(dispatch.generator_charge_kw, dtype=float))
    pv_charge = np.asarray(dispatch.charge_kw, dtype=float) - gen_in
    pv_curtailed = np.clip(pv_kw - dispatch.pv_to_load_kw - pv_charge, 0.0, None)
    surplus = pv_kw > demand_kw
    first = surplus & ~np.r_[False, surplus[:-1]]
    from_set = np.zeros(n + 1)
    for h in range(n):
        retained = soc[h + 1] - charge_efficiency * float(dispatch.charge_kw[h])
        keep = min(max(retained, 0.0) / soc[h], 1.0) if soc[h] > 1e-9 else 0.0
        from_set[h + 1] = from_set[h] * keep + charge_efficiency * gen_in[h]
    events = np.flatnonzero(first)
    stored = from_set[events]
    useless = []
    for k, h in enumerate(events):
        end = events[k + 1] if k + 1 < events.size else n
        useless.append(min(stored[k], float(pv_curtailed[h:end].sum())))
    starts = (np.zeros(n, dtype=bool) if dispatch.generator_starts is None
              else np.asarray(dispatch.generator_starts, dtype=bool))
    # The next first hour of surplus after each hour.
    next_first = np.full(n, n)
    upcoming = n
    for h in range(n - 1, -1, -1):
        if first[h]:
            upcoming = h
        next_first[h] = upcoming
    lead = next_first - np.arange(n)
    dawn = starts & (lead >= 1) & (lead <= 2)
    # Restarts: starts beyond the first within one stretch between two surplus periods.
    stretch = np.cumsum(first)
    per_stretch = np.bincount(stretch[starts], minlength=int(stretch.max()) + 1)
    restarts = int(np.clip(per_stretch - 1, 0, None).sum())
    return {"set_energy_in_battery_at_surplus_kwh": float(stored.sum()),
            "set_energy_made_useless_by_sun_kwh": float(np.sum(useless)),
            "surplus_periods": int(events.size),
            "starts_in_two_hours_before_surplus": int(dawn.sum()),
            "restarts_within_a_night": restarts}


def readings(dispatch, demand_kw, pv_kw, plant: Capacities, battery_spec,
             charge_efficiency: float) -> dict:
    """What the set and the pack did over the year (part D1's lines)."""
    gen = np.asarray(dispatch.generator_kw, dtype=float)
    hours = dispatch.running_hours
    gen_kwh = float(gen.sum())
    to_battery = (0.0 if dispatch.generator_charge_kw is None
                  else float(np.asarray(dispatch.generator_charge_kw).sum()))
    discharged = float(dispatch.discharge_kw.sum())
    usable = plant.battery_kwh * (battery_spec.soc_max - battery_spec.soc_min)
    out = {"fuel_litres": float(dispatch.fuel_litres.sum()),
           "running_hours": hours,
           "starts": int(np.asarray(dispatch.generator_starts).sum()),
           "mean_load_fraction": (gen_kwh / (hours * plant.generator_kw)
                                  if hours > 0 and plant.generator_kw > 0 else 0.0),
           "generator_kwh": gen_kwh,
           "generator_to_battery_kwh": to_battery,
           "generator_to_battery_share": to_battery / gen_kwh if gen_kwh > 0 else 0.0,
           "unserved_kwh": float(dispatch.unserved_kw.sum()),
           "curtailed_kwh": float(dispatch.curtailed_kw.sum()),
           "discharge_kwh": discharged,
           "equivalent_cycles": discharged / usable if usable > 0 else 0.0,
           "battery_life_cycles_years": battery_spec.cycle_limited_years(plant.battery_kwh,
                                                                         discharged),
           "simultaneous_charge_discharge_hours": int(
               (np.minimum(dispatch.charge_kw, dispatch.discharge_kw) > 1e-6).sum())}
    out.update(dawn_readings(dispatch, demand_kw, pv_kw, charge_efficiency))
    return out


# ------------------------------------------------------------------ costs at a plant
def costs_at(instance, plant: Capacities, settings, controller: Controller) -> dict:
    """The strategy's annual cost at a plant on one project's bases, line by line."""
    from .certify import _evaluate_rule, _generator_catalogue, _generator_for, oracle_parts

    project = copy.deepcopy(settings)
    economics, battery, generator, _, annualised = oracle_parts(project, plant.architecture)
    catalogue = _generator_catalogue(project.generators,
                                     project.economics.diesel_price_usd_l)
    unit = _generator_for(plant.generator_kw, generator, catalogue)
    dispatch = simulate(instance.demand_kw, instance.specific_yield, instance.t_amb_c, plant,
                        battery, unit, controller, coupling=project.coupling)
    scale = 8760.0 / instance.demand_kw.size
    total = _evaluate_rule(instance, plant, economics, battery, generator, controller,
                           annualised, None, project.coupling, catalogue)
    fuel = float(dispatch.fuel_litres.sum()) * unit.fuel_price_usd_l * scale
    unserved = float(dispatch.unserved_kw.sum()) * economics.voll_usd_kwh * scale
    upkeep = unit.maintenance_usd_per_running_hour * unit.upkeep_hours(
        dispatch.running_hours, instance.demand_kw.size,
        installed=plant.generator_kw > 0.0) * scale
    discharged = float(dispatch.discharge_kw.sum()) * scale
    life = project.battery.effective_lifetime_years(plant.battery_kwh, discharged)
    return {"total_usd_yr": float(total),
            "operating_usd_yr": fuel + unserved + upkeep,
            "fuel_usd_yr": fuel, "unserved_usd_yr": unserved,
            "set_upkeep_per_hour_usd_yr": upkeep,
            "set_upkeep_on_capital_usd_yr": (economics.om_rates[3] * economics.generator_usd_kw
                                             * plant.generator_kw),
            "battery_capital_usd_yr": economics.battery_annualised(plant.battery_kwh,
                                                                   discharged)
            * plant.battery_kwh,
            "standing_plant_usd_yr": economics.existing_plant_usd_yr_at(plant.battery_kwh,
                                                                        discharged),
            "standing_plant_floor_usd_yr": economics.existing_plant_usd_yr,
            "battery_life_years": life}, dispatch


def relaxation_at(instance, plant: Capacities, settings) -> dict:
    """The relaxation (Proposition 1) at one plant on one project's bases."""
    from .certify import _grid_link, oracle_parts
    from .lower_bound import CapacityBox, cost_optimal_dispatch

    economics, battery, generator, _, _ = oracle_parts(settings, plant.architecture)
    scale = 8760.0 / instance.demand_kw.size
    solved = cost_optimal_dispatch(
        instance, CapacityBox.at(plant), economics, battery, generator,
        relax_commitment=True, weights=np.full(instance.demand_kw.size, scale),
        terminal="free", initial_soc_fraction=battery.initial_soc_fraction,
        grid=_grid_link(instance, settings), coupling=settings.coupling, detail=True,
        generator_ratings=(plant.generator_kw,))
    parts = solved.parts
    return {"total_usd_yr": float(solved.value), "bound_usd_yr": float(solved.bound),
            "fuel_litres": parts["fuel_litres"], "generator_kwh": parts["generator_kwh"],
            "unserved_kwh": parts["unserved_kwh"], "discharge_kwh": parts["discharge_kwh"],
            "battery_wear_usd_yr": parts["battery_wear_usd"],
            "set_upkeep_usd_yr": parts["maintenance_usd"],
            "termination": solved.termination}


def reference_case(certificate: Path | None = None, under_defaults: bool = False):
    """The certified year and plant of a stored certificate (the reference case by default).

    Under the strategy and the bases the certificate records, or with ``under_defaults``
    under the project's defaults (its plant and year only read off the certificate), as the
    table and the grid of session 4 quattuordecies read the plant of session 4 duodecies.
    """
    from .certify import certified_instance

    from ..settings import reference_plant
    from .certify import apply_strategy_record

    path = RESULTS_DIR / REFERENCE if certificate is None else Path(certificate)
    record = json.loads(path.read_text())
    # A village with its plant: the standing plant is the project's, and the year is the one
    # its own record gives (``certify --brownfield``). Put in first, so that the record then
    # says which draw its inverters were charged.
    settings = default_settings()
    brownfield = bool(record.get("brownfield"))
    if brownfield:
        settings.stand(reference_plant(record["site"]))
    # The project under the strategy and the bases the certificate was computed under; the
    # tables and the grid name their own strategies and bases over it.
    if not under_defaults:
        settings = apply_strategy_record(settings, record)
    if record["connection"]["trajectory"]:
        settings.connection.trajectory = record["connection"]["trajectory"]
    settings.economics.value_of_lost_load_usd_kwh = record["voll_usd_kwh"]
    built = certified_instance(record["site"], settings, year=record["year"],
                               trajectory=record["trajectory"], brownfield=brownfield)
    if built.village_age != int(record["maturity_months"]):
        raise SystemExit(f"rebuilt a year at {built.village_age} months, the certificate is "
                         f"at {record['maturity_months']}")
    instance = built.instance
    d = record["design"]
    plant = Capacities(pv_kw=d["pv_kw"], battery_kwh=d["battery_kwh"],
                       inverter_kw=d["inverter_kw"], generator_kw=d["generator_kw"],
                       pv_ac_kw=d["pv_ac_kw"], architecture="mixed")
    return record, settings, instance, plant


def table(certificate: Path | None = None, charge_kw: float = OPERATOR_CHARGE_KW,
          min_runs: tuple = (0.5, 1.0), under_defaults: bool = False) -> dict:
    """Part D1: every strategy at the reference plant, on the defaults and on the old bases,
    and the relaxation."""
    record, settings, instance, plant = reference_case(certificate, under_defaults)
    pv_kw = np.asarray(instance.specific_yield) * plant.pv_total_kw
    spec = settings.battery
    rows: dict = {}
    for name, controller in strategies(charge_kw).items():
        row = {"strategy": controller.label}
        for basis, bases in BASES.items():
            project = on_bases(settings, *bases)
            cost, dispatch = costs_at(instance, plant, project, controller)
            row[f"cost_{basis}"] = cost
        row["readings"] = readings(dispatch, instance.demand_kw, pv_kw, plant, spec,
                                   spec.charge_efficiency)
        unit = min(settings.generators, key=lambda g: abs(g.rating_kw - plant.generator_kw))
        row["feasible"] = all(dispatch.feasibility(
            BatteryModel.from_spec(spec), GeneratorModel.from_spec(unit, 1.29),
            instance.usable_fraction).values())
        rows[name] = row
    # The persistence forecast's better start rule, on the new bases.
    best = min(("B_late_persistence", "B_early_persistence"),
               key=lambda k: rows[k]["cost_current"]["total_usd_yr"])
    relaxation = {basis: relaxation_at(instance, plant, on_bases(settings, *bases))
                  for basis, bases in BASES.items()}
    # A least running time, at 0.5 and 1 h, under A at the operator's settings and B.
    best_perfect = min(("B_late_perfect", "B_early_perfect"),
                       key=lambda k: rows[k]["cost_current"]["total_usd_yr"])
    minimum_run: dict = {}
    for name in ("A_operator", best_perfect, best):
        base = strategies(charge_kw)[name]
        for hours in min_runs:
            controller = Controller(**{**asdict(base), "min_run_hours": hours})
            project = on_bases(settings, *BASES["current"])
            cost, dispatch = costs_at(instance, plant, project, controller)
            minimum_run[f"{name}_minrun{hours:g}h"] = {
                "strategy": controller.label, "cost_current": cost,
                "readings": readings(dispatch, instance.demand_kw, pv_kw, plant, spec,
                                     spec.charge_efficiency)}
    return {"certificate": record.get("site") + f" year {record['connection']['plan_year']}"
                           f" ({record['connection']['trajectory']} connection)",
            "plant": asdict(plant), "generator_charge_kw": charge_kw,
            "bases": {k: {"battery_replacement": v[0], "generator_maintenance": v[1],
                          "battery_lifetime_years": v[2]}
                      for k, v in BASES.items()},
            "set_upkeep_usd_per_running_hour": max(
                settings.generators, key=lambda g: g.rating_kw).maintenance_usd_per_running_hour,
            "under_defaults": under_defaults,
            "best_persistence_start_rule": best, "best_perfect_start_rule": best_perfect,
            "strategies": rows, "relaxation": relaxation, "minimum_run": minimum_run}


def _grid(record, settings, plant, steps):
    """The plants ``minorant`` checks around ``plant``.

    On bare ground the field, the storage and the inverter move by ``steps`` modules (half a
    kilowatt-peak, five kilowatt-hours, two and a half kilowatts) and every set of the
    catalogue is taken. With a plant standing nothing can go below it: each capacity rises
    from what stands by ``steps`` modules (non-negative), the field on the battery's bus
    only, the set the standing one, and the certified plant is added.
    """
    trials = []
    installed = settings.installed
    if record.get("brownfield"):
        base = Capacities(pv_kw=installed.capacity("pv"), battery_kwh=installed.capacity("battery"),
                          inverter_kw=installed.capacity("inverter"),
                          generator_kw=installed.capacity("generator"),
                          pv_ac_kw=installed.capacity("pv_ac"), architecture="mixed")
        for d_pv, d_batt, d_inv in itertools.product(steps, steps, steps):
            trials.append(Capacities(pv_kw=base.pv_kw + 0.5 * d_pv,
                                     battery_kwh=base.battery_kwh + 5 * d_batt,
                                     inverter_kw=base.inverter_kw + 2.5 * d_inv,
                                     generator_kw=base.generator_kw, pv_ac_kw=base.pv_ac_kw,
                                     architecture="mixed"))
        trials.append(plant)
    else:
        for d_pv, d_batt, d_inv in itertools.product(steps, steps, steps):
            for spec in settings.generators:
                field = plant.pv_total_kw + 0.5 * d_pv
                inverter = plant.inverter_kw + 2.5 * d_inv
                on_battery_bus = min(field, settings.coupling.dc_ac_ratio_max * inverter)
                trials.append(Capacities(pv_kw=on_battery_bus,
                                         battery_kwh=plant.battery_kwh + 5 * d_batt,
                                         inverter_kw=inverter, generator_kw=spec.rating_kw,
                                         pv_ac_kw=field - on_battery_bus,
                                         architecture="mixed"))
    return [t for t in trials if t.admissible(settings.coupling.dc_ac_ratio_max,
                                              settings.coupling.ac_ratio_max)]


def minorant(certificate: Path | None = None, charge_kw: float = OPERATOR_CHARGE_KW,
             steps: tuple | None = None, verbose: bool = True,
             bases: tuple = tuple(ALL_BASES), under_defaults: bool = False) -> dict:
    """Proposition 1 on the bases named: at every plant of a grid around a certified plant,
    the relaxation does not exceed the cost under any strategy.

    Around the reference plant by default, the grid moving each capacity by ``steps``
    modules, (-2, 0, 2) on bare ground and every set of the catalogue: 81 plants less those
    the inverter does not admit, each checked against the eight strategies of
    ``strategies``. Around a village's standing plant (a brownfield certificate), from the
    standing plant upward by (0, 2, 4) modules, and the certified plant (``_grid``).
    ``bases`` names entries of ``ALL_BASES``.
    """
    record, settings, instance, plant = reference_case(certificate, under_defaults)
    if steps is None:
        steps = (0, 2, 4) if record.get("brownfield") else (-2, 0, 2)
    controllers = strategies(charge_kw)
    rows = []
    started = time.time()
    for trial in _grid(record, settings, plant, steps):
        for basis in bases:
            project = on_bases(settings, *ALL_BASES[basis])
            relaxed = relaxation_at(instance, trial, project)
            priced = {name: costs_at(instance, trial, project, c)[0]
                      for name, c in controllers.items()}
            costs = {name: v["total_usd_yr"] for name, v in priced.items()}
            least = min(costs, key=costs.get)
            rows.append({"plant": asdict(trial), "basis": basis,
                         "relaxation_usd_yr": relaxed["total_usd_yr"],
                         "strategies_usd_yr": costs, "cheapest_strategy": least,
                         "margin_usd_yr": costs[least] - relaxed["total_usd_yr"],
                         "standing_plant_usd_yr": priced[least]["standing_plant_usd_yr"],
                         "standing_plant_floor_usd_yr":
                             priced[least]["standing_plant_floor_usd_yr"],
                         "holds": relaxed["total_usd_yr"] <= costs[least] + 1e-6})
            if verbose:
                print(f"  {len(rows):4d} {basis} PV {trial.pv_total_kw:5.2f} B "
                      f"{trial.battery_kwh:5.0f} I {trial.inverter_kw:5.1f} G "
                      f"{trial.generator_kw:4.0f}: relaxation {relaxed['total_usd_yr']:9.2f} "
                      f"<= {least} {costs[least]:9.2f} "
                      f"({'holds' if rows[-1]['holds'] else 'FAILS'})", flush=True)
    return {"certificate": record.get("site") + (" with its plant" if record.get("brownfield")
                                                 else ""),
            "bases": {b: ALL_BASES[b] for b in bases}, "under_defaults": under_defaults,
            "plants_checked": len(rows) // len(bases), "rows": rows,
            "fails": sum(1 for r in rows if not r["holds"]),
            "least_margin_usd_yr": min(r["margin_usd_yr"] for r in rows),
            "seconds": time.time() - started}


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["table", "minorant"])
    parser.add_argument("--certificate", type=Path, default=None)
    parser.add_argument("--charge-kw", type=float, default=OPERATOR_CHARGE_KW)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--bases", nargs="+", default=list(ALL_BASES),
                        choices=list(ALL_BASES),
                        help="the bases the minorant is checked on (ALL_BASES), all of them "
                             "by default")
    parser.add_argument("--defaults", action="store_true",
                        help="read the certificate's plant and year only, under the "
                             "project's defaults rather than the strategy and bases it "
                             "records")
    args = parser.parse_args(argv)
    started = time.time()
    if args.what == "table":
        result = table(args.certificate, args.charge_kw, under_defaults=args.defaults)
        out = args.out or RESULTS_DIR / "summary_strategies_samionta_year4.json"
    else:
        result = minorant(args.certificate, args.charge_kw, bases=tuple(args.bases),
                          under_defaults=args.defaults)
        out = args.out or RESULTS_DIR / "summary_strategy_minorant_samionta_year4.json"
    import subprocess

    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                           capture_output=True, text=True).stdout.strip()
    # A result computed on code not yet committed says so, and on what it stands.
    result["code_commit"] = commit + ("+uncommitted" if dirty else "")
    result["seconds"] = time.time() - started
    Path(out).write_text(json.dumps(result, indent=2, default=float))
    print(f"written {out} ({time.time() - started:.0f} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
