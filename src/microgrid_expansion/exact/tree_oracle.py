"""The upper oracle over a scenario tree: the controller, run node by node.

Layer L3 established that the rule-based controller has no formulation a solver can absorb —
it is an algorithm, and the distance between it and an anticipative programme is the very
quantity this study measures. The tree changes the accounting but not that fact: what a plan
costs under the deployed controller is a probability-weighted sum of simulations, one per
node, each over the representative days that node stands for.

Nothing here optimises. It evaluates a plan, which is what an upper oracle does.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..settings import ProjectSettings, default_settings
from ..timedomain.rep_days import RepDays
from ..tree.tree_model import ScenarioTree
from .simulator import BatteryModel, Capacities, Controller, GeneratorModel, simulate

HOURS_PER_DAY = 24


@dataclass
class NodeTrace:
    """What the controller did at one node, and what it cost over a year there."""

    annual_cost_usd: float
    served_kwh: float
    unserved_kwh: float
    generator_kwh: float
    fuel_litres: float
    feasible: bool


def simulate_node(plan, year: dict, costs: dict, settings: ProjectSettings,
                  architecture: str, controller: Controller) -> NodeTrace:
    """Run the controller over a node's whole operating year, uncompressed."""
    battery = BatteryModel.from_spec(settings.battery)
    unit = min(settings.generators,
               key=lambda g: abs(g.rating_kw - plan.generator_kw))
    generator = GeneratorModel.from_spec(unit, costs["fuel_price"])
    capacities = Capacities(pv_kw=plan.pv_kw, battery_kwh=plan.battery_kwh,
                            inverter_kw=plan.inverter_kw,
                            generator_kw=plan.generator_kw,
                            pv_ac_kw=getattr(plan, "pv_ac_kw", 0.0),
                            architecture=architecture)

    coupling = settings.coupling
    if architecture == "mixed":
        admissible = capacities.admissible(coupling.dc_ac_ratio_max,
                                           coupling.ac_ratio_max)
    else:
        ratio = (coupling.dc_ac_ratio_max if architecture == "dc"
                 else coupling.ac_ratio_max)
        admissible = capacities.admissible(ratio)
    if not admissible:
        return NodeTrace(float("inf"), 0.0, 0.0, 0.0, 0.0, False)

    # The connection this node has, if the line has reached it by this milestone. Built from
    # the site's own outage regime, and only where the scenario says the grid is there.
    link = None
    if getattr(year, "get", None) and year.get("grid_connected") and settings.grid.connected:
        from ..resource.grid_availability import outage_pattern
        from .simulator import GridLink
        link = GridLink(
            available=outage_pattern(year["demand"].size, settings.grid.availability,
                                     settings.grid.mean_outage_hours, seed=0),
            capacity_kw=settings.grid.capacity_kw,
            import_usd_kwh=settings.grid.import_usd_kwh,
            export_usd_kwh=settings.grid.export_usd_kwh,
            exports=settings.grid.export_usd_kwh > 0.0)

    # Storage wear is not an operating cost here either: the pack is recovered over its
    # service life in the capital term, and charging both bought it twice. The programme
    # this is compared against drops the same term, so the ordering between them holds.
    voll = settings.economics.value_of_lost_load_usd_kwh
    trace = _simulate_year(year["demand"], year["yield"], year["t_amb"],
                           capacities, battery, generator, controller, grid=link,
                           coupling=coupling)
    operating = (trace["fuel"] * costs["fuel_price"]
                 + trace["unserved"] * voll
                 + trace.get("grid_import", 0.0) * settings.grid.import_usd_kwh
                 - trace.get("grid_export", 0.0) * settings.grid.export_usd_kwh)
    # The set's upkeep per hour it runs, where the project charges it so (zero otherwise),
    # and at least the year's floor where it is serviced at the first of its hours and a
    # year (session 4 terdecies, part D).
    operating += generator.maintenance_usd_per_running_hour * generator.upkeep_hours(
        trace["running_hours"], 8760.0, installed=plan.generator_kw > 0.0)
    fuel = trace["fuel"]
    served = trace["demand"] - trace["unserved"]
    unserved = trace["unserved"]
    thermal = trace["generator"]

    from ..model import one_time
    from ..model.economics import annualised_unit_costs
    paid_when_bought = one_time.lump_sum(settings)
    a_pv, a_batt, a_inv, a_gen, a_pv_ac = (
        one_time.om_unit_costs if paid_when_bought else annualised_unit_costs)(
            costs, architecture, settings)
    # The pack is charged at the life this node's year gives it, on either basis:
    # ``annualised_unit_costs`` holds its floor, the discount rate or the calendar's annuity,
    # for the bounds built on it, and the node's own discharge sets the rest (under the
    # shorter of the two lives, when its cycles end it before its calendar does). Where
    # capital is paid when bought (option A2) the lump sums hold the calendar's floor, and
    # only what the node's discharge adds above it is charged here.
    if plan.battery_kwh > 0.0:
        rate = settings.economics.discount_rate
        floor = settings.battery.minimum_annuity_factor(rate) if paid_when_bought else 0.0
        a_batt = float(costs["capex_batt"]) * (
            settings.battery.annuity_factor(rate, plan.battery_kwh, trace["discharge"])
            - floor + settings.battery.om_rate)
    # What the plan buys, not what the plant is. The array, the storage, the conversion
    # and the generating set already standing were bought years ago and are not bought
    # again; what they still owe is a constant, charged where the plan's value is read
    # rather than per node. On bare ground the base is zero and this is the expression it
    # replaces, to the last digit.
    from ..model.investment_constraints import installed_base
    installed = getattr(settings, "installed", None)
    base = installed_base(installed)
    capital = (a_pv * max(plan.pv_kw - base[0], 0.0)
               + a_pv_ac * max(capacities.pv_ac_kw - base[4], 0.0)
               + a_batt * max(plan.battery_kwh - base[1], 0.0)
               + a_inv * max(plan.inverter_kw - base[2], 0.0)
               + a_gen * max(plan.generator_kw - base[3], 0.0))
    # A pack already standing: the constant charged where the plan's value is read holds its
    # floor (``Economics.existing_plant_usd_yr``: its upkeep, and under the shorter of the
    # two lives the calendar's deferral), and what remains of its life at this node's
    # discharge adds the rest here, at this node's price (session 4 terdecies, part C; under
    # the shorter of the two lives, session 4 quattuordecies, part B2). Its age is the plan's
    # first milestone's.
    if installed is not None and installed.vintages("battery") and plan.battery_kwh > 0.0:
        rate = settings.economics.discount_rate
        spec = settings.battery
        capital += float(costs["capex_batt"]) * sum(
            vintage.capacity * (
                spec.standing_annuity_factor(
                    rate, plan.battery_kwh, trace["discharge"], vintage.capacity,
                    installed.age_years(vintage), vintage.logged_discharge_kwh,
                    vintage.logged_years)
                - spec.standing_floor_factor(rate, installed.age_years(vintage)))
            for vintage in installed.vintages("battery"))
    return NodeTrace(annual_cost_usd=capital + operating, served_kwh=served,
                     unserved_kwh=unserved, generator_kwh=thermal, fuel_litres=fuel,
                     feasible=True)


#: A representative day cannot carry the price of the controller, and the failure is not one
#: of resolution but of kind. Simulated in isolation the day truncates the night at
#: midnight: the controller's look-ahead runs off the end of the array and it under-provisions
#: the very night it exists to carry, which on the reference site inflated the price from
#: about five per cent to twelve. Repeating the day removes that artefact but introduces the
#: opposite one — the morrow becomes an exact copy of the day, so the controller's bounded
#: foresight is suddenly perfect and the price collapses to one per cent. The quantity being
#: measured *is* the unpredictability from one day to the next, and a representative day
#: erases it by construction.
#:
#: The upper oracle therefore runs the full operating year at every node. It can afford to:
#: a year of simulation costs about a millisecond of processor time, so a plan over a tree of fifty nodes
#: is evaluated in a couple of seconds, and the search spends thousands of them. Compression
#: is imposed on the programme, which cannot solve eight thousand hours at fifty nodes; it
#: is not imposed on the simulation, and imposing it there would compress away the answer.


def _simulate_year(demand, yield_, temperature, capacities, battery, generator,
                   controller, grid=None, coupling=None) -> dict:
    """Run the controller over a node's whole operating year."""
    dispatch = simulate(demand, yield_, temperature, capacities, battery, generator,
                        controller, grid=grid, coupling=coupling)
    return {
        "grid_import": (0.0 if dispatch.grid_import_kw is None
                        else float(dispatch.grid_import_kw.sum())),
        "grid_export": (0.0 if dispatch.grid_export_kw is None
                        else float(dispatch.grid_export_kw.sum())),
        "fuel": float(dispatch.fuel_litres.sum()),
        "discharge": float(dispatch.discharge_kw.sum()),
        "unserved": float(dispatch.unserved_kw.sum()),
        "generator": float(dispatch.generator_kw.sum()),
        "demand": float(np.asarray(demand, dtype=float).sum()),
        "running_hours": dispatch.running_hours,
    }


def evaluate_plan(plans: dict, tree: ScenarioTree, rep: dict[int, RepDays] | None = None,
                  architecture: str = "dc",
                  settings: ProjectSettings | None = None) -> tuple[float, dict]:
    """Expected discounted cost of a plan under the deployed controller.

    Returns the expectation and the per-node traces, the latter being what the indicators
    are computed from so that they describe the plant as it will be run.
    """
    settings = default_settings() if settings is None else settings
    controller = Controller.from_settings(settings.controller)

    total = 0.0
    traces: dict[int, dict] = {}
    for node in tree.nodes:
        data = tree.node_data[node]
        year = {"demand": data.demand, "yield": data.pv_unit, "t_amb": data.t_amb,
                "grid_connected": getattr(data, "grid_connected", False)}
        trace = simulate_node(plans[node], year, data.costs,
                              settings, architecture, controller)
        if not trace.feasible:
            return float("inf"), {}
        weight = tree.prob[node] * tree.disc[node] * tree.n_years[node]
        total += weight * trace.annual_cost_usd
        traces[node] = {
            "annual_cost_usd": trace.annual_cost_usd,
            "served_kwh": trace.served_kwh,
            "unserved_kwh": trace.unserved_kwh,
            "generator_kwh": trace.generator_kwh,
            "fuel_litres": trace.fuel_litres,
        }
    # The one-time payments of options A1 and A2 (``model.one_time``), which link the nodes
    # of a path and so are charged on the plan rather than node by node. Off by default.
    from ..model import one_time
    if one_time.active(settings):
        total += one_time.plan_cost(plans, tree, settings, architecture)["total"]
    return total, traces
