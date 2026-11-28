r"""Policy-constrained branch-and-bound over the full design lattice — the certified sizing.

Pairs a computable lower bound, the cost-optimal relaxation over a box of capacities, with
a computable upper bound, a forward simulation of the deployed controller at an integer
design. Boxes whose lower bound cannot beat the incumbent are discarded; the rest are split
and revisited. Since the lattice is finite the procedure terminates, and on termination the
incumbent is a certified global optimum of the sizing *for the controller that will actually
run the plant*.

**The bound converges to the cost-optimal optimum, not to the rule-based one.** As boxes
shrink, the bound of a singleton is exactly the cost-optimal value at that design, so the
smallest bound over the queue tends to :math:`z_A^\star` while the incumbent tends to
:math:`z_B^\star`. Their difference tends to the price of the controller, which is
strictly positive. Closing the residual gap is therefore *not* the termination criterion and
never can be: the procedure terminates when the queue empties, every design having been
either pruned by a bound or evaluated by a simulation. What the bound buys is not a vanishing
gap but the right to discard whole regions unexamined.

**The two oracles do not cost the same, and on real data the ratio is the reverse of what a
toy suggests.** Simulating the controller over a year costs about a millisecond of processor
time once the hourly loops are compiled; a relaxation costs thirty-five seconds of it, some
thirty-five thousand times more. The search is therefore designed to be
frugal in lower bounds and liberal in simulations: a coarse sweep of simulations first
establishes a strong incumbent, and the relaxation is spent only on proving that nothing
better remains. Ordering the work the other way round — the arrangement a costly simulation
oracle would call for — would multiply the runtime by an order of magnitude.
"""
from __future__ import annotations

import heapq
import itertools
import os
import time
from dataclasses import dataclass, field

import numpy as np

from .. import config
from ..instances import SiteYear, build_site_year
from ..resource.yield_model import module_from
from ..settings import ProjectSettings, default_settings, reference_plant
from .lower_bound import CapacityBox, Economics, cost_optimal_dispatch

#: Relaxations a narrowing typically spends: four axes, two ends each, a handful of rounds.
_NARROWING_RELAXATIONS = 36
#: Wall-clock seconds one of them takes on the wide boxes the narrowing works over.
_RELAXATION_SECONDS = 5.0
#: Designs timed to establish what one costs before deciding whether to narrow.
_CALIBRATION_DESIGNS = 4096
from .simulator import (BatteryModel, Capacities, Controller, GeneratorModel, GridLink,
                        simulate)


@dataclass(frozen=True)
class Lattice:
    """The finite set of admissible designs.

    The modular technologies are counted in units; the generator is one unit drawn from a
    catalogue. Lower bounds on the counts express an existing fleet, so a brownfield
    extension is the same lattice with its floor raised.
    """

    pv_unit_kw: float
    batt_unit_kwh: float
    inv_unit_kw: float
    generator_ratings: tuple[float, ...]
    n_pv: tuple[int, int]
    n_batt: tuple[int, int]
    n_inv: tuple[int, int]
    #: Modules placed on the load's bus, behind string inverters. Searched only when the
    #: split is not derived; otherwise it follows from the total field and the inverter.
    n_pv_ac: tuple[int, int] = (0, 0)
    #: Whether ``n_pv`` counts the whole field and the split is derived from it.
    #:
    #: The two parts of the field produce the same energy per kilowatt and differ in three
    #: respects: the part on the battery's bus costs less, having no string inverters to
    #: buy; it reaches storage without a second conversion; and it competes with the
    #: discharge for the hybrid inverter on its way to the load. The first two favour it
    #: unconditionally, and the third weighs only when the inverter is congested in
    #: daylight — which the measured trajectories are not: over the certified designs the
    #: flow peaks at 57 to 74 per cent of the plate during production hours and never
    #: reaches it, so the array on the battery's bus never disputes the passage with the
    #: discharge. Filling the battery's bus to its ceiling and placing the
    #: remainder on the load's bus is therefore the split the search would choose, and
    #: deriving it removes a dimension that multiplied the space by a thousand.
    #:
    #: The rule is validated against the undivided search rather than asserted.
    derive_split: bool = True
    #: Where the array joins the plant. One lattice describes one architecture: the two
    #: differ in what the hybrid inverter carries and in what conversion costs, so a design
    #: means something different under each and they cannot share a bound.
    architecture: str = "dc"
    #: The junction between the array and the plant, as the project declares it. It belongs
    #: on the lattice because its two ratios decide which points of the lattice exist at
    #: all: a certificate is a proof over a set, and those figures are the set's boundary.
    #: Resolved once here rather than read per box, the boxes being counted in thousands.
    coupling: object | None = None
    #: The generating sets the project catalogues, for the same reason: a design installs
    #: one of them and is costed with its own fuel curve, and the curves have to come from
    #: the project rather than from whichever one was certified first.
    generators: tuple | None = None
    #: The field on the load's bus that a derived split keeps there [kW], in whole modules.
    #: Zero, the default, is the rule above: the battery's bus filled to its ceiling, the
    #: remainder on the load's. A standing plant whose field is divided (Gbowele: 16.31 kWp
    #: on the solar chargers, 6.14 on a photovoltaic inverter) is not that rule's plant at
    #: its lower corner, which puts the whole field on the battery's bus and charges the
    #: modules it moves there as bought; held at its whole modules on the load's bus, the
    #: corner is the plant standing (session 4 septendecies, part A3). The relaxation leaves
    #: the split free either way (``_field_bounds``), so it bounds both rules.
    ac_floor_kw: float = 0.0

    def __post_init__(self) -> None:
        if self.coupling is None:
            object.__setattr__(self, "coupling", default_settings().coupling)
        if self.generators is None:
            object.__setattr__(self, "generators", tuple(default_settings().generators))

    @property
    def ratio_dc(self) -> float:
        """Field admitted per kilowatt of hybrid inverter by its integrated trackers."""
        return self.coupling.dc_ac_ratio_max

    @property
    def ratio_ac(self) -> float:
        """Field admitted on the load's bus per kilowatt of battery inverter."""
        return self.coupling.ac_ratio_max

    @property
    def ratio_max(self) -> float:
        """Field admitted per kilowatt of hybrid inverter by its integrated trackers."""
        return self.ratio_dc

    def admits(self, n_pv: int, n_inv: int, n_pv_ac: int = 0) -> bool:
        """Whether a field can be wired to ``n_inv`` of inverter.

        Each part is limited by its own converter, so neither count is free of the
        inverter's. Designs that fail this are not expensive, they are unbuildable, and
        enumerating them would certify an optimum over a set containing plants nobody can
        install. With the split derived, ``n_pv`` counts the whole field and the two
        ceilings add.
        """
        capacity = n_inv * self.inv_unit_kw
        if self.derive_split:
            ceiling = (self.ratio_dc + self.ratio_ac) * capacity
            return n_pv * self.pv_unit_kw <= ceiling + 1e-9
        return (n_pv * self.pv_unit_kw <= self.ratio_dc * capacity + 1e-9
                and n_pv_ac * self.pv_unit_kw <= self.ratio_ac * capacity + 1e-9)

    @property
    def size(self) -> int:
        if self.derive_split:
            pairs = sum(1
                        for n_inv in range(self.n_inv[0], self.n_inv[1] + 1)
                        for n_pv in range(self.n_pv[0], self.n_pv[1] + 1)
                        if self.admits(n_pv, n_inv))
        else:
            pairs = sum(1
                        for n_inv in range(self.n_inv[0], self.n_inv[1] + 1)
                        for n_pv in range(self.n_pv[0], self.n_pv[1] + 1)
                        for n_ac in range(self.n_pv_ac[0], self.n_pv_ac[1] + 1)
                        if self.admits(n_pv, n_inv, n_ac))
        return (pairs * (self.n_batt[1] - self.n_batt[0] + 1)
                * len(self.generator_ratings))

    def capacities(self, n_pv: int, n_batt: int, n_inv: int, gen: float,
                   n_pv_ac: int = 0) -> Capacities:
        inverter = n_inv * self.inv_unit_kw
        if self.derive_split:
            field = n_pv * self.pv_unit_kw
            if self.ac_floor_kw > 0.0:
                on_load_bus = max(field - self.ratio_dc * inverter,
                                  min(self.ac_floor_kw, field), 0.0)
                on_battery_bus = field - on_load_bus
            else:
                on_battery_bus = min(field, self.ratio_dc * inverter)
                on_load_bus = field - on_battery_bus
        else:
            on_battery_bus = n_pv * self.pv_unit_kw
            on_load_bus = n_pv_ac * self.pv_unit_kw
        return Capacities(pv_kw=on_battery_bus, battery_kwh=n_batt * self.batt_unit_kwh,
                          inverter_kw=inverter, generator_kw=gen,
                          pv_ac_kw=on_load_bus, architecture=self.architecture)

    @classmethod
    def around(cls, instance: SiteYear, settings: ProjectSettings | None = None,
               pv_headroom: float = 2.5, storage_days: float = 2.5,
               inverter_headroom: float = 2.0,
               architecture: str = "dc",
               keep_standing_buses: bool = False) -> "Lattice":
        """A lattice wide enough to contain the optimum for a given instance.

        Sized from the instance itself: enough photovoltaic capacity to cover several times
        the daily consumption, enough storage for a few days of it, and an inverter well
        above the peak. Too narrow a lattice would certify optimality over a set that
        excludes the optimum, which is worse than not certifying at all.

        ``keep_standing_buses`` keeps the standing field on the load's bus there, in whole
        modules (``ac_floor_kw``), so that the lattice's lower corner is the plant standing
        with its two buses; off by default, the certificates' lattice (session 4
        septendecies, part A3).
        """
        settings = default_settings() if settings is None else settings
        days = instance.demand_kw.size / 24.0
        daily_kwh = float(instance.demand_kw.sum()) / days
        yield_per_kw_day = float(instance.specific_yield.sum()) / days
        peak = float(instance.demand_kw.max())

        pv_max = int(np.ceil(daily_kwh / max(yield_per_kw_day, 1e-6)
                             * pv_headroom / settings.photovoltaic.unit_kw))
        batt_max = int(np.ceil(daily_kwh * storage_days / settings.battery.unit_kwh))
        # The inverter must cover the peak, but it must also admit the array: capping it at
        # a multiple of the peak alone would forbid the larger arrays by the back door,
        # and the lattice would exclude optima it was never asked to exclude.
        ratio = settings.coupling.dc_ac_ratio_max + settings.coupling.ac_ratio_max
        inv_for_peak = peak * inverter_headroom
        inv_for_array = pv_max * settings.photovoltaic.unit_kw / ratio
        inv_max = int(np.ceil(max(inv_for_peak, inv_for_array)
                              / settings.inverter.unit_kw))
        # The plant already standing is the floor of the search, not a cost adjustment. A
        # design below it is not a plan: nobody uninstalls a working array to follow one.
        # The floors round *down*, because a plate that is not a whole number of modules
        # cannot be represented and rounding up would hand the plan capacity nobody
        # installed -- half a kilowatt of array, or a whole kilowatt of conversion.
        plant = getattr(settings, "installed", None)
        pv_floor = batt_floor = inv_floor = 0
        gen_floor = ac_floor = 0.0
        if plant is not None and not plant.is_empty:
            # ``n_pv`` counts the whole field whenever the split is derived, which is the
            # default, so the floor is the array on both buses together.
            field_kw = plant.capacity("pv") + plant.capacity("pv_ac")
            pv_floor = int(field_kw / settings.photovoltaic.unit_kw + 1e-9)
            batt_floor = int(plant.capacity("battery") / settings.battery.unit_kwh + 1e-9)
            inv_floor = int(plant.capacity("inverter") / settings.inverter.unit_kw + 1e-9)
            gen_floor = plant.capacity("generator")
            if keep_standing_buses:
                ac_floor = (int(plant.capacity("pv_ac") / settings.photovoltaic.unit_kw
                                + 1e-9) * settings.photovoltaic.unit_kw)

        ratings = tuple(sorted(g.rating_kw for g in settings.generators
                               if g.rating_kw >= gen_floor - 1e-9))
        if not ratings:
            raise ValueError(
                f"the standing generating set is {gen_floor:g} kW and the project "
                "catalogues nothing that large; a plan cannot replace it with a smaller "
                "one, so either the catalogue or the declared plant is wrong")

        return cls(pv_unit_kw=settings.photovoltaic.unit_kw,
                   batt_unit_kwh=settings.battery.unit_kwh,
                   inv_unit_kw=settings.inverter.unit_kw,
                   generator_ratings=ratings,
                   n_pv=(pv_floor, max(pv_max, pv_floor)),
                   n_batt=(batt_floor, max(batt_max, batt_floor)),
                   n_inv=(max(1, inv_floor), max(inv_max, inv_floor)),
                   n_pv_ac=(0, 0), architecture=architecture,
                   coupling=settings.coupling,
                   generators=tuple(settings.generators),
                   ac_floor_kw=float(ac_floor))


@dataclass(order=True)
class _Box:
    """A sub-box of the lattice, ordered by its lower bound for best-first search."""

    bound: float
    pv: tuple[int, int] = field(compare=False)
    batt: tuple[int, int] = field(compare=False)
    inv: tuple[int, int] = field(compare=False)
    gens: tuple[float, ...] = field(compare=False)
    pv_ac: tuple[int, int] = field(default=(0, 0), compare=False)

    @property
    def n_points(self) -> int:
        """Lattice points inside the box, buildable or not.

        This is the box's extent, used to decide whether enumerating it is cheaper than
        bounding it. Coverage is counted with ``n_admissible`` instead: a box's unbuildable
        corners are not designs the certificate has to account for, and counting them among
        the discarded would claim to have covered a lattice larger than the one that exists.
        """
        return ((self.pv[1] - self.pv[0] + 1) * (self.batt[1] - self.batt[0] + 1)
                * (self.inv[1] - self.inv[0] + 1) * len(self.gens)
                * (self.pv_ac[1] - self.pv_ac[0] + 1))

    def n_admissible(self, lattice: "Lattice") -> int:
        """Buildable designs inside the box — what coverage must account for."""
        triples = sum(1
                      for n_inv in range(self.inv[0], self.inv[1] + 1)
                      for n_pv in range(self.pv[0], self.pv[1] + 1)
                      for n_ac in range(self.pv_ac[0], self.pv_ac[1] + 1)
                      if lattice.admits(n_pv, n_inv, n_ac))
        return triples * (self.batt[1] - self.batt[0] + 1) * len(self.gens)

    def widest(self) -> str:
        spans = {"pv": self.pv[1] - self.pv[0], "batt": self.batt[1] - self.batt[0],
                 "inv": self.inv[1] - self.inv[0], "gen": len(self.gens) - 1,
                 "pv_ac": self.pv_ac[1] - self.pv_ac[0]}
        return max(spans, key=spans.get)

    def is_singleton(self) -> bool:
        return self.n_points == 1


@dataclass
class Certificate:
    """A certified sizing and everything needed to judge it."""

    design: Capacities
    z_rule: float                 # certified optimum under the deployed controller
    lower_bound: float            # best bound over the unexplored lattice
    gap_abs: float
    gap_rel: float
    proven: bool
    design_opt: Capacities | None  # best design under cost-optimal dispatch
    #: What the price is measured against: the dual bound of the programme over the lattice
    #: (session 4 quattuordecies, part F), never above its minimum; its best solution, at
    #: ``design_opt``, is ``z_opt_incumbent``, at most the solver's tolerance above it.
    z_opt: float
    price_abs: float               # price of the controller
    price_rel: float
    lattice_size: int
    simulations: int
    relaxations: int
    boxes: int
    seconds: float
    pruned_points: int = 0
    enumerated_points: int = 0
    free_prunes: int = 0
    #: How the relaxation that gave ``design_opt`` stopped, and the gap it reached.
    design_opt_solve: dict | None = None
    #: How every relaxation of the certificate costed the set's fuel
    #: (``lower_bound.FUEL_LINES``): ``z_opt`` and the price of the controller depend on it.
    fuel_line: str = "own"
    #: The best solution of the programme over the lattice, ``design_opt``'s value under it.
    z_opt_incumbent: float | None = None

    @property
    def covered_points(self) -> int:
        """Designs accounted for: discarded by a bound or evaluated by a simulation."""
        return self.pruned_points + self.enumerated_points

    @property
    def pruned_fraction(self) -> float:
        """Share of the lattice never simulated, the bound having ruled it out."""
        return 100.0 * self.pruned_points / max(self.lattice_size, 1)

    def summary(self) -> str:
        d = self.design
        return (f"PV {d.pv_kw:.1f} kW DC + {d.pv_ac_kw:.1f} kW AC | "
                f"battery {d.battery_kwh:.0f} kWh | "
                f"inverter {d.inverter_kw:.1f} kW | generator {d.generator_kw:.0f} kW\n"
                f"z_B* = {self.z_rule:,.0f} $/yr   optimum proven: {self.proven}\n"
                f"gap to the cost-optimal bound: {self.gap_rel:.2f} % "
                f"(tends to the price of the controller, not to zero)")


#: Fuel models already built, by the catalogue and the price that decide them. A design is
#: evaluated millions of times and each evaluation needs the curve of the unit it installs,
#: so the models cannot be rebuilt per call. They also cannot be memoised on the fuel price
#: alone, which is what they were: the catalogue behind them was read from
#: ``default_settings()`` and then frozen by the cache, so the first project certified in a
#: session set the generating sets every later one was costed with. It tells in exactly the
#: dimension the search arbitrates over, a quarter more fuel per kilowatt-hour separating
#: the ends of this catalogue.
_GENERATOR_MODELS: dict = {}


def _generator_catalogue(generators, diesel_price: float) -> dict:
    """A fuel model per rating of *this* project's catalogue, built once per catalogue."""
    key = (round(float(diesel_price), 12),
           tuple((spec.rating_kw, spec.min_load_fraction,
                  tuple(sorted(spec.fuel_l_per_h.items())),
                  spec.running_hour_cost_usd(),
                  spec.maintenance_floor_hours_per_year())
                 for spec in generators))
    models = _GENERATOR_MODELS.get(key)
    if models is None:
        models = {spec.rating_kw: GeneratorModel.from_spec(spec, diesel_price)
                  for spec in generators}
        _GENERATOR_MODELS[key] = models
    return models


def _generator_for(rating_kw: float, fallback: GeneratorModel,
                   catalogue: dict | None = None) -> GeneratorModel:
    """The fuel model of the unit a design installs.

    The catalogue travels in the evaluator's payload, so that a worker process costs the
    project's own generating sets. Absent, the package defaults are read, which is right
    for a caller outside a certification and wrong inside one; every call site of the
    search passes it.
    """
    if catalogue is None:
        catalogue = _generator_catalogue(default_settings().generators,
                                         fallback.fuel_price_usd_l)
    if not catalogue:
        return fallback
    nearest = min(catalogue, key=lambda r: abs(r - rating_kw))
    return catalogue[nearest]



def _grid_link(instance, settings) -> "GridLink | None":
    """The connection the plant is sized against, or nothing.

    Built once per certification and handed to every simulation, so that all designs are
    judged against the same year of outages. Drawing a fresh pattern per design would let the
    search prefer whichever plant happened to meet the mildest one.
    """
    spec = getattr(settings, "grid", None)
    if spec is None or not spec.connected:
        return None
    from ..resource.grid_availability import outage_pattern

    return GridLink(
        available=outage_pattern(instance.demand_kw.size, spec.availability,
                                 spec.mean_outage_hours, seed=0),
        capacity_kw=spec.capacity_kw,
        import_usd_kwh=spec.import_usd_kwh,
        export_usd_kwh=spec.export_usd_kwh,
        exports=spec.export_usd_kwh > 0.0)


def _grid_capital_usd_yr(settings) -> float:
    """Annualised capital of the connection, over the inverter's own service life."""
    spec = getattr(settings, "grid", None)
    if spec is None or not spec.connected or not spec.connection_usd:
        return 0.0
    return spec.connection_usd * (
        config.crf(settings.economics.discount_rate, settings.economics.horizon_years)
        + settings.inverter.om_rate)


def customers_to_connect(settings) -> tuple[int, int]:
    """How many single- and three-phase customers the project has to connect.

    Households take one phase; the productive users -- the mill, the welder, the sawmill --
    take three, which is also why they are the ones that decide whether the plant is
    daytime-heavy. Where the developer has not said how many productive units to expect, the
    count falls to zero rather than to a guess: a connection cost invented here would be
    charged to the project as though someone had quoted it.

    The community buildings are counted too, each as one single-phase connection. A school
    takes a service drop, a board and a meter exactly as a household does, and leaving them
    out understated the connection capital of every village that has any -- in a module
    written because pricing the plant alone understates the project. What is left out is
    what has no customer at the end of it: the street lighting and the plant's own supply
    are served without anybody being connected.

    This is the one count, and both callers use it. Computed twice -- once here and once in
    the life-cycle cost -- the two read the site differently and agreed only by accident.
    """
    from ..sites import get_site

    try:
        site = get_site(settings.site)
    except (KeyError, FileNotFoundError, ValueError):
        # A site being described and not yet saved. Narrow on purpose: a misspelt name or a
        # store that will not parse is a fault to report, not a project costing nothing.
        return 0, 0
    households = int(sum(site.census.values()))
    community = sum(int(n) for n in (getattr(site, "community_mix", None) or {}).values())
    productive = int(getattr(site, "productive_units", 0) or 0)
    return households + community, productive


def _infrastructure_usd_yr(settings) -> float:
    """Annualised network, connections, civil works and development.

    Zero unless the developer has priced them, which is the honest default: the balance of
    plant is the half of a mini-grid that cannot be inferred from coordinates.
    """
    spec = getattr(settings, "infrastructure", None)
    if spec is None:
        return 0.0
    single, three = customers_to_connect(settings)
    return spec.annualised_usd_yr(single, three,
                                  discount_rate=settings.economics.discount_rate,
                                  horizon_years=settings.economics.horizon_years)


def _installed_capacities(economics) -> tuple:
    """What already stands, in the order the capital floor counts capacities."""
    return (economics.installed_capacity("pv") + economics.installed_capacity("pv_ac"),
            economics.installed_capacity("battery"),
            economics.installed_capacity("inverter"),
            economics.installed_capacity("generator"))


def _design_capital_usd_yr(capacities, economics, annualised=None,
                           battery_annualised=None, standing_usd_yr=None) -> float:
    """Annualised capital of one design: what it buys, plus what already stands.

    A village with a plant pays for the extension, not for the plant. What is standing was
    bought years ago and the project does not buy it again; what it still owes on it is its
    upkeep and the replacement its remaining life defers, and that is a constant every
    design carries -- so it shifts every cost by the same amount and leaves the ranking,
    and therefore the certificate, where it was. What moves the optimum is the floor the
    standing plant puts under the lattice.

    The storage is the one technology whose coefficient depends on the plan: a pack cycled
    hard is replaced before its calendar life is up. The added pack is charged on the life
    the plan's own cycling implies, and the standing pack on its calendar life, because the
    wear it has already taken is not in the model and charging it on this plan's duty would
    bill a pack bought in 2024 for a plan drawn in 2026. Under replacement at the cycles the
    standing pack is charged on what remains of its throughput (session 4 terdecies, part
    C), which the caller passes as ``standing_usd_yr`` from the design's own dispatch
    (``Economics.existing_plant_usd_yr_at``); left out, the standing plant's floor.
    """
    annualised = economics.annualised() if annualised is None else annualised
    if battery_annualised is None:
        battery_annualised = economics.battery_annualised()
    if standing_usd_yr is None:
        standing_usd_yr = economics.existing_plant_usd_yr
    add_pv, add_batt, add_inv, add_gen, add_pv_ac = economics.added_capacity(capacities)
    # Both parts of the field buy their modules; only the part on the load's bus buys the
    # string inverters that put it there. Charging the first coefficient to ``pv_kw`` alone
    # left the second part free, which understated every design that used it and let the
    # relaxation exceed a cost that had not been fully counted.
    return (annualised[0] * add_pv
            + economics.string_inverter_annualised() * add_pv_ac
            + annualised[0] * add_pv_ac
            + battery_annualised * add_batt
            + annualised[2] * add_inv
            + annualised[3] * add_gen
            + standing_usd_yr
            + economics.grid_connection_usd_yr
            + economics.infrastructure_usd_yr)


def _price_relative(z_rule: float, z_opt: float, economics) -> float:
    """The price of the controller, against what the plant costs under the better dispatch.

    It measures the controller, so it is read against the plant the controller runs: the
    capital of what the plan buys, the upkeep of what already stands, and the operation. The
    connection, the network, the civil works and the development are the same money under
    any dispatch and are not the plant, and leaving them in the denominator would let a
    developer shrink the apparent price of their controller by pricing their network -- on
    this project's own example site it fell from 6.1 to 3.5 per cent without a line of the
    controller changing. Netting them out keeps the figure a property of the plant.

    The standing plant stays in. It was netted out too, which left an extension that buys
    nothing with its fuel and its unserved energy alone in the denominator, a few dollars a
    year: Samionta's plant, which needs nothing added, reported 18 $/yr as 1 835 per cent.
    A ratio to a cost near zero says nothing about the controller; the plant it runs does.
    """
    constant = (getattr(economics, "grid_connection_usd_yr", 0.0)
                + getattr(economics, "infrastructure_usd_yr", 0.0))
    plant = max(z_opt - constant, 1.0)
    return 100.0 * (z_rule - z_opt) / plant


def _evaluate_rule(instance, capacities, economics, battery, generator, controller,
                   annualised, grid=None, coupling=None, generators=None) -> float:
    """Annualised total cost of one design under the deployed controller.

    A design whose array exceeds what its converter admits costs infinity, because it does
    not exist. The check belongs here rather than at each call site: it was written at three
    of them and omitted at the fourth — the centre of a box, which may straddle the ceiling
    even when the box does not lie wholly beyond it — and the search adopted an unbuildable
    incumbent of sixty kilowatts of array behind a twenty-two kilowatt inverter. Under
    direct-current coupling nothing else bounds the array, its conversion being bought with
    the inverter, so the ceiling is the only thing standing between the search and free
    photovoltaic capacity.

    ``coupling`` carries the two ceilings and the round-trip penalty, from the project the
    certification was asked about rather than from the package defaults.
    """
    if coupling is None:
        coupling = default_settings().coupling
    if not capacities.admissible(coupling.dc_ac_ratio_max, coupling.ac_ratio_max):
        return float("inf")
    # The design says which generating set is installed, and the fuel curve belongs to that
    # set. Evaluating every design with the largest unit's curve charged the small ones an
    # efficiency they do not have — a quarter more fuel per kilowatt-hour separates the ends
    # of this catalogue — and so favoured them in the search that chose between them.
    generator = _generator_for(capacities.generator_kw, generator, generators)
    dispatch = simulate(instance.demand_kw, instance.specific_yield, instance.t_amb_c,
                        capacities, battery, generator, controller, grid=grid,
                        coupling=coupling)
    # Both parts of the field buy their modules; only the part on the load's bus buys the
    # string inverters that put it there. Charging the first coefficient to ``pv_kw`` alone
    # left the second part free, which understated every design that used it and let the
    # relaxation exceed a cost that had not been fully counted.
    #
    # The storage is charged on the life that ends it, which needs the dispatch: a pack
    # cycled hard is replaced before its calendar life is up. The lower bound cannot know
    # this -- its dispatch is a decision, not a result -- so it charges the calendar life,
    # the longest and cheapest, and stays a bound.
    discharged = float(dispatch.discharge_kw.sum()) * (8760.0 / instance.demand_kw.size)
    battery_annualised = economics.battery_annualised(capacities.battery_kwh, discharged)
    capital = _design_capital_usd_yr(
        capacities, economics, annualised, battery_annualised,
        economics.existing_plant_usd_yr_at(capacities.battery_kwh, discharged))
    # A required service level bounds the search rather than describing its outcome. It
    # only ever removes designs, so the certificate stays a certificate -- over the smaller
    # set the requirement defines, which is the set the contract allows anyway.
    if economics.min_service_fraction is not None:
        demand = float(instance.demand_kw.sum())
        served = demand - float(dispatch.unserved_kw.sum())
        if demand > 0 and served / demand < economics.min_service_fraction - 1e-9:
            return float("inf")
    scale = 8760.0 / instance.demand_kw.size
    return dispatch.operating_cost(generator, voll_usd_kwh=economics.voll_usd_kwh) * scale + capital


# ------------------------------------------------------------------ parallel evaluation
#: A worker process's context, set once when the pool opens.
_WORKER: dict = {}


def _init_worker(instance, economics, battery, generator, controller, annualised,
                 grid=None, coupling=None, generators=None) -> None:
    _WORKER.update(instance=instance, economics=economics, battery=battery,
                   generator=generator, controller=controller, annualised=annualised,
                   grid=grid, coupling=coupling, generators=generators)


def _evaluate_in_worker(capacities: Capacities) -> float:
    return _evaluate_rule(_WORKER["instance"], capacities, _WORKER["economics"],
                          _WORKER["battery"], _WORKER["generator"],
                          _WORKER["controller"], _WORKER["annualised"],
                          _WORKER.get("grid"), _WORKER.get("coupling"),
                          _WORKER.get("generators"))


class _Evaluator:
    """Evaluates batches of designs, across processes when the batch repays the postage.

    Every bulk use of the simulation oracle is a minimum over independent points: the coarse
    sweep, the local refinement, and the enumeration of a box small enough that a relaxation
    would cost more than simulating it outright. None of them consults the incumbent while
    it runs, so evaluating them together and reducing afterwards returns exactly what the
    sequential loop returned, and the certificate is unchanged.

    The simulation is a scalar recursion over the hours of the year and holds the
    interpreter lock throughout, so threads would serialise; processes are the only way to
    use the other cores. A batch smaller than ``_MIN_BATCH`` is run in the caller, the
    round trip through the pool costing more than the simulations it would carry.
    """

    #: Below this many designs the pool costs more than it saves.
    _MIN_BATCH = 96

    @property
    def batch_size(self) -> int:
        """How many designs to cut from an ordered scan before reducing.

        Large enough to keep every worker fed, small enough that the incumbent is refreshed
        often and the capital bound keeps biting.
        """
        return max(self._MIN_BATCH, 64 * self._workers)

    def __init__(self, args: tuple, workers: int | None = None):
        self._args = args
        self._workers = workers if workers is not None else (os.cpu_count() or 1)
        self._pool = None

    def __enter__(self) -> "_Evaluator":
        if self._workers > 1:
            from concurrent.futures import ProcessPoolExecutor
            self._pool = ProcessPoolExecutor(max_workers=self._workers,
                                             initializer=_init_worker,
                                             initargs=self._args)
        return self

    def __exit__(self, *exc) -> None:
        if self._pool is not None:
            self._pool.shutdown(wait=True)
            self._pool = None

    def map(self, designs: list[Capacities]) -> list[float]:
        if not designs:
            return []
        if self._pool is None or len(designs) < self._MIN_BATCH:
            return [_evaluate_rule(self._args[0], d, *self._args[1:])
                    for d in designs]
        chunk = max(16, len(designs) // (self._workers * 4) + 1)
        return list(self._pool.map(_evaluate_in_worker, designs, chunksize=chunk))

    def best(self, designs: list[Capacities]) -> tuple[float, Capacities | None, int]:
        """The cheapest of ``designs``, its value, and how many were simulated."""
        values = self.map(designs)
        if not values:
            return float("inf"), None, 0
        k = min(range(len(values)), key=values.__getitem__)
        return values[k], designs[k], len(designs)


def coarse_incumbent(instance, lattice, economics, battery, generator, controller,
                     annualised, step: int = 4,
                     evaluator: "_Evaluator | None" = None) -> tuple[float, Capacities, int]:
    """Locate a near-optimal design with the cheap oracle alone, coarse to fine.

    A uniform sweep of a lattice this size would cost thousands of simulations; sweeping at
    a coarse spacing and then re-sweeping around the winner at successively finer spacings
    reaches the same neighbourhood for a fraction of them. Every simulation spent here is
    repaid many times over, since a good incumbent prunes boxes that would each otherwise
    demand a relaxation sixty times more expensive.
    """
    if evaluator is None:      # called outside a certification: evaluate in series
        evaluator = _Evaluator((instance, economics, battery, generator, controller,
                                annualised, None, lattice.coupling,
                                _generator_catalogue(lattice.generators,
                                                     generator.fuel_price_usd_l)),
                               workers=1)
    best, best_design, calls = float("inf"), None, 0
    centre = None
    spacing = max(step, 1)
    spacings = []
    while spacing >= 1:
        spacings.append(spacing)
        spacing //= 2

    for level, spacing in enumerate(spacings):
        if centre is None:
            pv_range = range(lattice.n_pv[0], lattice.n_pv[1] + 1, spacing)
            bt_range = range(lattice.n_batt[0], lattice.n_batt[1] + 1, spacing)
            iv_range = range(lattice.n_inv[0], lattice.n_inv[1] + 1, max(1, spacing // 2))
            ac_range = range(lattice.n_pv_ac[0], lattice.n_pv_ac[1] + 1, 2 * spacing)
        else:
            n_pv0, n_bt0, n_iv0, n_ac0 = centre
            reach = 2 * spacing
            pv_range = range(max(lattice.n_pv[0], n_pv0 - reach),
                             min(lattice.n_pv[1], n_pv0 + reach) + 1, spacing)
            bt_range = range(max(lattice.n_batt[0], n_bt0 - reach),
                             min(lattice.n_batt[1], n_bt0 + reach) + 1, spacing)
            iv_range = range(max(lattice.n_inv[0], n_iv0 - 1),
                             min(lattice.n_inv[1], n_iv0 + 1) + 1)
            ac_range = range(max(lattice.n_pv_ac[0], n_ac0 - reach),
                             min(lattice.n_pv_ac[1], n_ac0 + reach) + 1, spacing)

        indices, designs = [], []
        for n_pv, n_bt, n_iv, gen, n_ac in itertools.product(
                pv_range, bt_range, iv_range, lattice.generator_ratings, ac_range):
            if not lattice.admits(n_pv, n_iv, n_ac):
                continue
            indices.append((n_pv, n_bt, n_iv, n_ac))
            designs.append(lattice.capacities(n_pv, n_bt, n_iv, gen, n_ac))

        # The centre is read when the next level's ranges are built, never inside the
        # level, so the whole level goes out as one batch and reduces afterwards.
        values = evaluator.map(designs)
        calls += len(designs)
        for k, value in enumerate(values):
            if value < best:
                best, best_design = value, designs[k]
                centre = indices[k]
    return best, best_design, calls


def _refine(instance, lattice, centre, economics, battery, generator, controller,
            annualised, radius: int = 3,
            evaluator: "_Evaluator | None" = None) -> tuple[float, Capacities, int]:
    """Local search around a design, again with the cheap oracle only."""
    if evaluator is None:      # called outside a certification: evaluate in series
        evaluator = _Evaluator((instance, economics, battery, generator, controller,
                                annualised, None, lattice.coupling,
                                _generator_catalogue(lattice.generators,
                                                     generator.fuel_price_usd_l)),
                               workers=1)
    best, best_design, calls = float("inf"), centre, 0
    n_pv0 = int(round(centre.pv_kw / lattice.pv_unit_kw))
    n_bt0 = int(round(centre.battery_kwh / lattice.batt_unit_kwh))
    n_iv0 = int(round(centre.inverter_kw / lattice.inv_unit_kw))
    n_ac0 = int(round(centre.pv_ac_kw / lattice.pv_unit_kw))

    designs = []
    for d_pv in range(-radius, radius + 1):
        for d_bt in range(-radius, radius + 1):
            for d_iv in range(-1, 2):
                for d_ac in range(-radius, radius + 1):
                    for gen in lattice.generator_ratings:
                        n_pv = min(max(n_pv0 + d_pv, lattice.n_pv[0]), lattice.n_pv[1])
                        n_bt = min(max(n_bt0 + d_bt, lattice.n_batt[0]), lattice.n_batt[1])
                        n_iv = min(max(n_iv0 + d_iv, lattice.n_inv[0]), lattice.n_inv[1])
                        n_ac = min(max(n_ac0 + d_ac, lattice.n_pv_ac[0]),
                                   lattice.n_pv_ac[1])
                        if not lattice.admits(n_pv, n_iv, n_ac):
                            continue
                        designs.append(lattice.capacities(n_pv, n_bt, n_iv, gen, n_ac))

    value, winner, calls = evaluator.best(designs)
    if winner is not None and value < best:
        best, best_design = value, winner
    return best, best_design, calls


def _first_true(candidates: list[int], flags: list[bool],
                left: int, right: int) -> tuple[int, int]:
    """Bracket the threshold from one round of a monotone predicate.

    ``flags`` is non-decreasing along ``candidates``. The answer lies just above the last
    candidate that came back false and no higher than the first that came back true.
    """
    for candidate, flag in zip(candidates, flags):
        if flag:
            return left, candidate
        left = candidate + 1
    return left, right


def _search_threshold(evaluate, left: int, right: int, width: int) -> int:
    """Smallest integer in ``[left, right)`` satisfying a monotone predicate.

    Bisection halves the bracket per solve and is therefore sequential: eight rounds for a
    range of two hundred, each waiting on the one before. Evaluating ``width`` thresholds at
    once divides the bracket by ``width + 1`` per round instead, which turns those eight
    rounds into two without changing the answer — the predicate being monotone, the same
    threshold separates the false candidates from the true ones however many are probed.
    """
    while left < right:
        span = right - left
        count = max(1, min(width, span))
        # Probes spread over the whole bracket, the first of them being ``left`` itself:
        # a bracket of one is then still tested rather than assumed, which is where a
        # bisection written to stop at a span of one silently returns the wrong end.
        candidates = sorted({left + ((i + 1) * span) // (count + 1)
                             for i in range(count)})
        left, right = _first_true(candidates, evaluate(candidates), left, right)
    return left


def narrow_to_incumbent(instance, lattice, incumbent, economics, battery, generator,
                        solver: str | None = None, tolerance: float = 1e-6,
                        width: int = 1, grid=None,
                        verbose: bool = True,
                        fuel_line: str = "own") -> tuple["Lattice", int]:
    """Shrink each axis of the lattice to the interval no bound can exclude.

    A generous lattice is the price of not excluding the optimum by assumption, and it is
    paid in full at enumeration: sized around a doubled demand, the reference instance
    offers a million designs, of which the great majority are obviously absurd — an array
    of a hundred kilowatts for a village whose peak is twenty-three. Trimming them by
    judgement would be a pre-sizing heuristic, and a heuristic that excludes the optimum
    turns a certificate into an assertion.

    They can be trimmed by a *bound* instead, which excludes nothing that could win. The
    relaxation over the sub-box ``{d >= k}`` is non-decreasing in ``k``, the box shrinking
    as ``k`` rises, so the smallest ``k`` whose bound exceeds the incumbent can be found by
    bisection in about eight relaxations rather than by scanning every value. Every design
    beyond it costs at least that bound and so is strictly worse than a sizing already in
    hand. The same argument from below gives the other end.

    On the reference instance this removes the greater part of the lattice in a few dozen
    relaxations. Whether it pays is measured rather than assumed: since the hourly
    loops were compiled, enumerating what the capital floor leaves is cheaper on both
    reference sites, and ``_worth_narrowing`` decides at run time.
    What it removes is *counted as discarded*, not forgotten: the certificate still accounts
    for every design of the lattice it was asked to search.
    """
    axes = ("pv", "pv_ac", "batt", "inv")
    ranges = {"pv": lattice.n_pv, "pv_ac": lattice.n_pv_ac,
              "batt": lattice.n_batt, "inv": lattice.n_inv}
    calls = 0

    def bound_over(current: dict) -> float:
        nonlocal calls
        calls += 1
        box = _Box(-np.inf, current["pv"], current["batt"], current["inv"],
                   lattice.generator_ratings, current["pv_ac"])
        return _bound(instance, lattice, box, economics, battery, generator, solver=solver,
                      grid=grid, fuel_line=fuel_line)

    def excluded(current: dict) -> bool:
        return bound_over(current) > incumbent + tolerance

    for axis in axes:
        low, high = ranges[axis]

        def upper(candidates, _axis=axis, _high=high):
            flags = []
            for k in candidates:
                trial = dict(ranges); trial[_axis] = (k, _high)
                flags.append(excluded(trial))
            return flags

        # smallest k with {axis >= k} excluded; everything from k up cannot win
        new_high = _search_threshold(upper, low, high + 1, width) - 1

        def kept(candidates, _axis=axis, _low=low):
            # A wider {axis <= k} has a lower bound, so exclusion fails as k grows. Negating
            # gives the non-decreasing predicate the search expects, and its threshold is
            # the smallest k that survives -- the new floor of the axis.
            flags = []
            for k in candidates:
                trial = dict(ranges); trial[_axis] = (_low, k)
                flags.append(not excluded(trial))
            return flags

        # Searched from ``low`` rather than from a sentinel below it: an axis whose floor is
        # already final would otherwise be probed at ``low - 1``, an inverted range that the
        # relaxation prices rather than refuses, and the axis came back starting at minus one.
        ranges[axis] = (_search_threshold(kept, low, new_high + 1, width), new_high)
        if ranges[axis][0] > ranges[axis][1]:            # nothing survives on this axis
            ranges[axis] = (new_high, new_high)

    narrowed = Lattice(pv_unit_kw=lattice.pv_unit_kw, batt_unit_kwh=lattice.batt_unit_kwh,
                       inv_unit_kw=lattice.inv_unit_kw,
                       generator_ratings=lattice.generator_ratings,
                       n_pv=ranges["pv"], n_batt=ranges["batt"], n_inv=ranges["inv"],
                       n_pv_ac=ranges["pv_ac"], architecture=lattice.architecture)
    removed = lattice.size - narrowed.size
    if verbose:
        print(f"  narrowed by bounds: {lattice.size:,} -> {narrowed.size:,} "
              f"designs ({100.0 * removed / max(lattice.size, 1):.1f} % excluded, "
              f"{calls} relaxations)", flush=True)
        for name, axis, unit in (("PV DC", "pv", lattice.pv_unit_kw),
                                 ("PV AC", "pv_ac", lattice.pv_unit_kw),
                                 ("storage", "batt", lattice.batt_unit_kwh),
                                 ("inverter", "inv", lattice.inv_unit_kw)):
            before, after = getattr(lattice, f"n_{axis}"), ranges[axis]
            print(f"      {name:9s} {before[0]*unit:6.0f}-{before[1]*unit:<6.0f} -> "
                  f"{after[0]*unit:6.0f}-{after[1]*unit:<6.0f}", flush=True)
    return narrowed, removed, calls


def _capital_floor(lattice, box, annualised, constant: float = 0.0,
                   installed: tuple = (0.0, 0.0, 0.0, 0.0)) -> float:
    """Cheapest annualised capital any design in the box can carry.

    Operating cost is non-negative and capital is increasing in every capacity, so the
    capital of the box's lower corner is a valid lower bound on the total cost of every
    design inside it — obtained without solving anything. On a lattice sized generously
    enough to be sure of containing the optimum, most of the volume sits at capacities far
    above it, and this free test discards that volume before a single relaxation is spent.

    ``constant`` carries the costs no design escapes -- the connection, the network, the
    civil works, the development, the upkeep of the plant already standing -- which raise
    every floor by the same amount and so make the test bite sooner without ever
    discarding the optimum.

    ``installed`` is what the village already has, in the same four units. Only capacity
    above it is bought, and since the lattice's own floor is that plant, the subtraction
    can never turn negative on an admissible box.
    """
    pv0, batt0, inv0, gen0 = installed
    return (constant
            + annualised[0] * max(box.pv[0] * lattice.pv_unit_kw - pv0, 0.0)
            + annualised[1] * max(box.batt[0] * lattice.batt_unit_kwh - batt0, 0.0)
            + annualised[2] * max(box.inv[0] * lattice.inv_unit_kw - inv0, 0.0)
            + annualised[3] * max(min(box.gens) - gen0, 0.0))


def _field_bounds(lattice, box) -> dict:
    """How the relaxation may place the field, given how the search counts it.

    When the search counts the whole field and derives the split, the relaxation is handed
    the total and both ceilings and left to divide it as it likes. That is a relaxation of
    the rule the search applies, so the value it returns still minorises every design the
    search can reach.
    """
    inverter_high = box.inv[1] * lattice.inv_unit_kw
    if not lattice.derive_split:
        return {"pv_kw": (box.pv[0] * lattice.pv_unit_kw, box.pv[1] * lattice.pv_unit_kw),
                "pv_ac_kw": (box.pv_ac[0] * lattice.pv_unit_kw,
                             box.pv_ac[1] * lattice.pv_unit_kw)}
    total = (box.pv[0] * lattice.pv_unit_kw, box.pv[1] * lattice.pv_unit_kw)
    return {"pv_kw": (0.0, min(total[1], lattice.ratio_dc * inverter_high)),
            "pv_ac_kw": (0.0, min(total[1], lattice.ratio_ac * inverter_high)),
            "pv_total_kw": total}


def _bound(instance, lattice, box, economics, battery, generator,
           relax_commitment: bool = True, solver: str | None = None,
           threads: int | None = None, grid=None, fuel_line: str = "own") -> float:
    """Cost-optimal relaxation over a box: the lower bound of Proposition 1.

    Its dual bound, not its incumbent: where the box admits several sets the relaxation
    chooses among them by a binary, and only the dual bound is never above its minimum.
    """
    capacity_box = CapacityBox(
        battery_kwh=(box.batt[0] * lattice.batt_unit_kwh,
                     box.batt[1] * lattice.batt_unit_kwh),
        architecture=lattice.architecture,
        inverter_kw=(box.inv[0] * lattice.inv_unit_kw, box.inv[1] * lattice.inv_unit_kw),
        generator_kw=(min(box.gens), max(box.gens)),
        **_field_bounds(lattice, box),
    )
    # The operating cost must be annualised *inside* the objective, not after it. On a
    # window shorter than a year the relaxation is free to choose the capacities, and
    # weighing a year of capital against a few days of fuel would make it choose a plant
    # far too small -- and return a value that is no longer a bound on the annual cost.
    scale = 8760.0 / instance.demand_kw.size
    weights = np.full(instance.demand_kw.size, scale)
    result = cost_optimal_dispatch(instance, capacity_box, economics, battery, generator,
                                   relax_commitment=relax_commitment, weights=weights,
                                   terminal="free", solver=solver, threads=threads,
                                   initial_soc_fraction=battery.initial_soc_fraction,
                                   grid=grid, coupling=lattice.coupling,
                                   fuel_line=fuel_line,
                                   generator_ratings=(tuple(box.gens) if fuel_line == "own"
                                                      else None))
    return result.bound


def _split(box: _Box) -> list[_Box]:
    """Divide a box along its widest coordinate."""
    axis = box.widest()
    if axis == "gen":
        half = len(box.gens) // 2
        return [_Box(box.bound, box.pv, box.batt, box.inv, box.gens[:half], box.pv_ac),
                _Box(box.bound, box.pv, box.batt, box.inv, box.gens[half:], box.pv_ac)]
    lo, hi = getattr(box, axis)
    mid = (lo + hi) // 2
    children = []
    for span in ((lo, mid), (mid + 1, hi)):
        spans = {"pv": box.pv, "batt": box.batt, "inv": box.inv, "pv_ac": box.pv_ac}
        spans[axis] = span
        children.append(_Box(box.bound, spans["pv"], spans["batt"], spans["inv"],
                             box.gens, spans["pv_ac"]))
    return children


def _centre(box: _Box) -> tuple[int, int, int, float, int]:
    """A representative integer point of a box."""
    return ((box.pv[0] + box.pv[1]) // 2, (box.batt[0] + box.batt[1]) // 2,
            (box.inv[0] + box.inv[1]) // 2, box.gens[len(box.gens) // 2],
            (box.pv_ac[0] + box.pv_ac[1]) // 2)


def certify(
    instance: SiteYear,
    lattice: Lattice | None = None,
    settings: ProjectSettings | None = None,
    tolerance: float = 1e-3,
    max_relaxations: int = 400,
    relaxation_cost_ratio: float = 58.0,
    coarse_step: int = 6,
    workers: int | None = None,
    verbose: bool = True,
    fuel_line: str = "own",
) -> Certificate:
    """Certify the optimal sizing for the deployed controller over the whole lattice.

    ``fuel_line`` is how every relaxation costs the set's fuel (``lower_bound.FUEL_LINES``).
    """
    settings = default_settings() if settings is None else settings
    lattice = Lattice.around(instance, settings) if lattice is None else lattice

    # Every price, life and rate from the project, not only the handful this passed before.
    economics, battery, generator, controller, annualised = oracle_parts(
        settings, lattice.architecture)

    started = time.time()
    grid = _grid_link(instance, settings)
    evaluator = _Evaluator((instance, economics, battery, generator, controller,
                            annualised, grid, settings.coupling,
                            _generator_catalogue(
                                settings.generators,
                                settings.economics.diesel_price_usd_l)),
                           workers=workers)
    with evaluator:
        return _certify(instance, lattice, settings, tolerance, max_relaxations,
                        relaxation_cost_ratio, coarse_step, verbose, evaluator,
                        economics, battery, generator, controller, annualised, started,
                        grid, fuel_line)


def _certify(instance, lattice, settings, tolerance, max_relaxations,
             relaxation_cost_ratio, coarse_step, verbose, evaluator,
             economics, battery, generator, controller, annualised, started,
             grid=None, fuel_line: str = "own") -> Certificate:
    # --- phase 1: a strong incumbent, bought with the cheap oracle only
    incumbent, design, sims = coarse_incumbent(instance, lattice, economics, battery,
                                               generator, controller, annualised,
                                               step=coarse_step, evaluator=evaluator)
    refined, refined_design, more = _refine(instance, lattice, design, economics, battery,
                                            generator, controller, annualised,
                                            evaluator=evaluator)
    sims += more
    if refined < incumbent:
        incumbent, design = refined, refined_design
    if verbose:
        print(f"  incumbent after {sims} simulations: {incumbent:,.0f} $/yr", flush=True)

    # A relaxation costs about sixty simulations, so pruning a box is only worth its price
    # when the box holds more designs than that; below the threshold, enumerating with the
    # cheap oracle is both faster and exact.
    threshold = max(int(relaxation_cost_ratio), 1)

    solver = settings.solver.name
    # Trim the lattice to what a bound cannot exclude before searching any of it.
    full_size = lattice.size
    lattice, removed_by_narrowing, narrowing_calls = narrow_to_incumbent(
        instance, lattice, incumbent, economics, battery, generator,
        solver=solver, grid=grid, verbose=verbose, fuel_line=fuel_line)

    root = _Box(-np.inf, lattice.n_pv, lattice.n_batt, lattice.n_inv,
                lattice.generator_ratings, lattice.n_pv_ac)
    root.bound = _bound(instance, lattice, root, economics, battery, generator,
                        solver=solver, grid=grid, fuel_line=fuel_line)
    relaxations, boxes, pruned_points, enumerated, free_prunes = (
        1 + narrowing_calls, 0, 0, 0, 0)
    queue: list[_Box] = [root]
    heapq.heapify(queue)
    global_bound = root.bound

    while queue and relaxations < max_relaxations:
        box = heapq.heappop(queue)
        boxes += 1
        margin = tolerance * max(abs(incumbent), 1.0)

        if box.bound >= incumbent - margin:
            pruned_points += box.n_admissible(lattice)   # none of them can beat the incumbent
            continue

        if box.n_points <= threshold:
            designs = [lattice.capacities(n_pv, n_bt, n_iv, gen, n_ac)
                       for n_pv, n_bt, n_iv, gen, n_ac in itertools.product(
                           range(box.pv[0], box.pv[1] + 1),
                           range(box.batt[0], box.batt[1] + 1),
                           range(box.inv[0], box.inv[1] + 1), box.gens,
                           range(box.pv_ac[0], box.pv_ac[1] + 1))
                       if lattice.admits(n_pv, n_iv, n_ac)]
            value, winner, evaluated = evaluator.best(designs)
            sims += evaluated
            enumerated += evaluated
            if winner is not None and value < incumbent:
                incumbent, design = value, winner
            continue

        n_pv, n_bt, n_iv, gen, n_ac = _centre(box)
        value = _evaluate_rule(instance, lattice.capacities(n_pv, n_bt, n_iv, gen, n_ac),
                               economics, battery, generator, controller, annualised,
                               grid, lattice.coupling,
                               _generator_catalogue(lattice.generators,
                                                    generator.fuel_price_usd_l))
        sims += 1
        if value < incumbent:
            incumbent = value
            design = lattice.capacities(n_pv, n_bt, n_iv, gen, n_ac)

        for child in _split(box):
            floor = _capital_floor(lattice, child, annualised,
                                   economics.grid_connection_usd_yr
                                   + economics.infrastructure_usd_yr
                                   + economics.existing_plant_usd_yr,
                                   installed=_installed_capacities(economics))
            if floor >= incumbent - margin:
                pruned_points += child.n_admissible(lattice)   # discarded on capital, for free
                free_prunes += 1
                continue
            if relaxations >= max_relaxations:
                child.bound = floor
                heapq.heappush(queue, child)       # unexplored: the search is incomplete
                continue
            child.bound = max(floor,
                              _bound(instance, lattice, child, economics, battery,
                                     generator, solver=solver, grid=grid,
                                     fuel_line=fuel_line))
            relaxations += 1
            if child.bound >= incumbent - margin:
                # Nothing inside can beat the sizing already in hand — and a box holding no
                # buildable design at all comes back with an infinite bound, which belongs
                # among the discarded rather than in the queue, where it would be reported
                # as the search's remaining lower bound.
                pruned_points += child.n_admissible(lattice)
                continue
            heapq.heappush(queue, child)

    exhausted = not queue
    if queue:
        global_bound = min(b.bound for b in queue)
    gap_abs = incumbent - global_bound
    # Optimality is proven by exhaustion, not by the gap: every design has been either
    # discarded by a bound or evaluated by a simulation.
    proven = exhausted

    # --- the cost-optimal optimum, for the price of the controller
    z_opt_lower = root.bound
    design_opt, z_best, z_opt, opt_solve = _best_cost_optimal(
        instance, lattice, design, economics, battery, generator, annualised, solver=solver,
        grid=grid, fuel_line=fuel_line)
    relaxations += 1

    return Certificate(
        design=design, z_rule=incumbent, lower_bound=global_bound,
        gap_abs=gap_abs, gap_rel=100.0 * gap_abs / max(incumbent, 1.0), proven=proven,
        design_opt=design_opt, z_opt=z_opt,
        price_abs=incumbent - z_opt,
        price_rel=_price_relative(incumbent, z_opt, economics),
        lattice_size=full_size, simulations=sims, relaxations=relaxations,
        boxes=boxes, seconds=time.time() - started,
        pruned_points=pruned_points + removed_by_narrowing, enumerated_points=enumerated,
        free_prunes=free_prunes, design_opt_solve=opt_solve, fuel_line=fuel_line,
        z_opt_incumbent=z_best,
    )


def _best_cost_optimal(instance, lattice, near, economics, battery, generator,
                       annualised, solver: str | None = None,
                       grid=None, fuel_line: str = "own"
                       ) -> tuple[Capacities, float, float, dict]:
    """The best design under cost-optimal dispatch, over the lattice, its value and the
    programme's dual bound.

    This is an integer programme and it is given to the solver as one: the capacities are
    declared integer multiples of their module sizes and the generator catalogue is handed
    over as a selection. The earlier route — relax the capacities, round the continuous
    optimum to the lattice, pin the relaxation there — was a hand-written substitute for
    the branch-and-bound the solver performs exactly, and it was not merely inelegant. On
    the reference instance it returned a design a hundred and eighteen dollars a year worse
    than the true lattice optimum, which is more than the price of the controller being
    measured and was enough to reverse its sign.

    Commitment stays relaxed, so the value returned is the exact minimum over the lattice of
    a relaxation of the cost-optimal problem: a valid lower bound on the cost-optimal optimum
    and, being attained at a lattice point, a tight one. Its solve's termination and gap
    come back with it (section 14, point 39): no time limit is passed, so it closes to the
    solver's own tolerance, and the value is its incumbent, at most that tolerance above
    the dual bound.

    Returned as ``(design, incumbent, bound, record)``. What a price may be measured against
    is the bound, which never exceeds the programme's minimum: the incumbent may, by up to
    the tolerance, and at the reference case the same plant solved alone came out 0.27 $/yr
    below it (session 4 quattuordecies, part F). The design stays the incumbent's, the
    optimum of the relaxation the solver found. A solver that gives no dual bound leaves the
    incumbent, and the record says so.
    """
    whole = CapacityBox(
        battery_kwh=(lattice.n_batt[0] * lattice.batt_unit_kwh,
                     lattice.n_batt[1] * lattice.batt_unit_kwh),
        inverter_kw=(lattice.n_inv[0] * lattice.inv_unit_kw,
                     lattice.n_inv[1] * lattice.inv_unit_kw),
        generator_kw=(min(lattice.generator_ratings), max(lattice.generator_ratings)),
        **_field_bounds(lattice, _Box(-np.inf, lattice.n_pv, lattice.n_batt,
                                      lattice.n_inv, lattice.generator_ratings,
                                      lattice.n_pv_ac)),
        architecture=lattice.architecture,
    )
    scale = 8760.0 / instance.demand_kw.size
    weights = np.full(instance.demand_kw.size, scale)
    solved = cost_optimal_dispatch(
        instance, whole, economics, battery, generator,
        relax_commitment=True, weights=weights, terminal="free", solver=solver,
        initial_soc_fraction=battery.initial_soc_fraction,
        integer_units=(lattice.pv_unit_kw, lattice.batt_unit_kwh, lattice.inv_unit_kw),
        generator_ratings=lattice.generator_ratings, grid=grid,
        coupling=lattice.coupling, fuel_line=fuel_line)
    gap = solved.mip_gap
    bound = float(solved.bound)
    available = bool(np.isfinite(bound))
    if not available:
        bound = float(solved.value)
    record = {"status": solved.status, "termination": solved.termination or None,
              "mip_gap": None if gap != gap else gap,
              "above_tolerance": bool(gap == gap and gap > 1e-4 * (1 + 1e-9) + 1e-9),
              "incumbent_usd_yr": float(solved.value), "dual_bound_usd_yr": bound,
              "dual_bound_available": available}
    return solved.capacities, float(solved.value), bound, record


def certified_year(year0_age: int, node_year: str | None = None,
                   horizon_years: int | None = None) -> tuple[int, int]:
    """The plan year the single certified year is, and the village age at its first month.

    The root's year: the year whose demand the root of the tree carries, so that the proven
    plant and the tree's year-0 plant answer about the same year. Under ``node_year =
    "first"`` it is the plan's year 0; under ``"last"``, the default, the last year of the
    root's span, which a village still connecting reaches with the most households the
    year-0 plant has to serve before the next milestone. The command line and the interface
    both take it from here.
    """
    defaults = config.ModelConfig
    cfg = config.ModelConfig(
        node_year=defaults.node_year if node_year is None else node_year,
        horizon_years=defaults.horizon_years if horizon_years is None else horizon_years)
    cfg.validate()
    plan_year = cfg.demand_year(0)
    return plan_year, int(year0_age) + 12 * plan_year


def growth_trajectory(site_name: str, connection, requested: str | None = None) -> str:
    """The growth trajectory a certified year follows: ``requested`` where one is given,
    else the village's own where the year starts from its record, else ``central``.

    A brownfield run at a reference village follows its own growth, slow at Samionta and
    fast at Gbowele, as its connection follows its own curve; ``connection`` is the plan
    the year is drawn on, whose derived age says it starts from a record.
    """
    if requested is not None:
        return requested
    from ..demand.growth import own_trajectory

    own = own_trajectory(site_name) if connection.year0_age is not None else None
    return own or "central"


@dataclass
class CertifiedYear:
    """The year a certificate is drawn on, and how it was reached."""

    instance: SiteYear
    connection: object
    schedule: object
    trajectory: str
    plan_year: int
    village_age: int
    year0_age: int


def certified_instance(site: str, settings: ProjectSettings, year: int = 2025,
                       trajectory: str | None = None,
                       maturity_months: int | None = None,
                       node_year: str | None = None,
                       brownfield: bool = False) -> CertifiedYear:
    """Build the year ``main`` certifies, from a project already set up.

    Who is on the grid in the year certified. Under the whole census every household, as
    old as the village; under progressive connection the trajectory's stock, and for a
    brownfield site with its own record the record up to its last month, from the age the
    record gives the plan's first January rather than the one declared. The year is the
    root's: under the default node year, the last of the root's span.

    Kept apart from the command so that a study re-costing a stored certificate builds the
    same year through the same lines, rather than through a copy of them that could drift.
    """
    from ..demand.connection import plan as connection_plan
    from ..sites import get_site

    node_year = config.ModelConfig.node_year if node_year is None else node_year
    connection = connection_plan(get_site(site), settings, brownfield=brownfield)
    schedule = connection.schedule(settings.connection.trajectory)
    trajectory = growth_trajectory(site, connection, trajectory)
    year0_age = (connection.year0_age if connection.year0_age is not None
                 else settings.maturity_months if maturity_months is None
                 else maturity_months)
    plan_year, village_age = certified_year(year0_age, node_year,
                                            settings.economics.horizon_years)
    instance = build_site_year(
        site, year, trajectory=trajectory,
        maturity_months=village_age,
        network_loss_fraction=settings.infrastructure.network_loss_fraction,
        module=module_from(settings.photovoltaic),
        chemistry=settings.battery.chemistry,
        connection=schedule,
        productive_scale=settings.productive_intensity_scale)
    return CertifiedYear(instance=instance, connection=connection, schedule=schedule,
                         trajectory=trajectory, plan_year=plan_year,
                         village_age=village_age, year0_age=year0_age)


def oracle_parts(settings: ProjectSettings, architecture: str = "dc") -> tuple:
    """The economics, models and controller a certificate costs every design with.

    Returned as ``(economics, battery, generator, controller, annualised)``, the order the
    evaluator takes them in, from the same lines ``certify_exhaustive`` uses.
    """
    economics = Economics.from_settings(
        settings, architecture=architecture,
        min_service_fraction=settings.economics.min_service_fraction,
        grid_connection_usd_yr=_grid_capital_usd_yr(settings),
        grid_import_usd_kwh=settings.grid.import_usd_kwh if settings.grid.connected else 0.0,
        grid_export_usd_kwh=settings.grid.export_usd_kwh if settings.grid.connected else 0.0,
        infrastructure_usd_yr=_infrastructure_usd_yr(settings),
        battery_spec=settings.battery)
    battery = BatteryModel.from_spec(settings.battery)
    biggest = max(settings.generators, key=lambda g: g.rating_kw)
    generator = GeneratorModel.from_spec(biggest, settings.economics.diesel_price_usd_l)
    controller = Controller.from_settings(settings.controller)
    return economics, battery, generator, controller, economics.annualised()


#: What a certificate stored before session 4 duodecies was computed under, for the keys
#: ``strategy_record`` writes: the reference rule, the pack replaced at the shorter of its
#: two lives with a calendar life of 16 years, the set's upkeep on its capital, no draw of
#: the inverters. A record of sessions 4 duodecies and 4 terdecies carries the first keys
#: and not the calendar life (16 years then) nor the standing inverters' draw (none then).
STRATEGY_RECORD_BEFORE = {"strategy": "reserve_load_following",
                          "battery_replacement": "calendar_or_cycles",
                          "battery_lifetime_years": 16,
                          "generator_maintenance": "capital",
                          "generator_maintenance_usd_per_running_hour": 0.0,
                          "generator_maintenance_floor_hours_per_year": 0.0,
                          "inverter_self_consumption_kw_per_kw": 0.0,
                          "standing_inverter_draw": [0.0, 0.0]}


def strategy_record(settings) -> dict:
    """The strategy, the pack's replacement and the set's upkeep a result was computed under."""
    from dataclasses import asdict

    generator = max(settings.generators, key=lambda g: g.rating_kw)
    return {"strategy": Controller.from_settings(settings.controller).label,
            "controller": asdict(settings.controller),
            "battery_replacement": settings.battery.replacement,
            "generator_maintenance": generator.maintenance,
            "generator_maintenance_usd_per_running_hour": generator.running_hour_cost_usd(),
            "generator_maintenance_floor_hours_per_year":
                generator.maintenance_floor_hours_per_year(),
            "battery_lifetime_years": int(settings.battery.lifetime_years),
            "inverter_self_consumption_kw_per_kw":
                float(settings.coupling.inverter_self_consumption_kw_per_kw),
            "standing_inverter_draw": [float(x) for x in
                                       settings.coupling.standing_inverter_draw]}


def apply_strategy_record(settings, stored: dict):
    """Put back into a project the strategy and the bases a stored result was computed under.

    A result is read again under what computed it, never under the defaults of the day: a
    certificate stored before session 4 duodecies carries no record and was computed under
    the reference rule (with its reserve at a margin of 1.0, a look-ahead of 14 h and the set
    at its minimum load), the pack at the shorter of its two lives and the set's upkeep on
    its capital; one stored in session 4 duodecies under the controller carries no
    ``need_counts_peak`` and was computed without the peak in its need. Returns the project.
    """
    from dataclasses import fields, replace

    from ..settings import ControllerSettings

    record = {key: stored.get(key, value) for key, value in STRATEGY_RECORD_BEFORE.items()}
    held = stored.get("controller")
    if held is None:
        settings.controller = replace(ControllerSettings(), strategy="reserve_load_following",
                                      reserve_multiplier=1.0, lookahead_hours=14,
                                      generator_setpoint=0.30, min_run_hours=0.0)
    else:
        names = {f.name for f in fields(ControllerSettings)}
        kept = {k: v for k, v in held.items() if k in names}
        if "need_counts_peak" not in held:
            kept["need_counts_peak"] = False
        if "need_until" not in held:
            # Every controller before session 4 quattuordecies ran its need to the first
            # surplus.
            kept["need_until"] = "first_surplus"
        settings.controller = replace(ControllerSettings(), **kept)
    settings.battery.replacement = record["battery_replacement"]
    settings.battery.lifetime_years = int(record["battery_lifetime_years"])
    settings.coupling = replace(
        settings.coupling,
        inverter_self_consumption_kw_per_kw=float(record["inverter_self_consumption_kw_per_kw"]),
        standing_inverter_draw=tuple(float(x) for x in record["standing_inverter_draw"]))
    for spec in settings.generators:
        spec.maintenance = record["generator_maintenance"]
        rate = stored.get("generator_maintenance_usd_per_running_hour")
        if rate:
            spec.maintenance_usd_per_running_hour = float(rate)
    Controller.from_settings(settings.controller)
    return settings


def add_strategy_arguments(parser) -> None:
    """The command-line options that choose the strategy, the pack's replacement and the
    set's upkeep, over the project's own (section 12, session 4 duodecies)."""
    from .simulator import STRATEGIES

    parser.add_argument("--strategy", default=None, choices=STRATEGIES,
                        help="the dispatch strategy; the project's by default")
    parser.add_argument("--start-soc", type=float, default=None,
                        help="state of charge at which the set starts (inverter thresholds; "
                             "the late start of the controller), as a fraction")
    parser.add_argument("--stop-soc", type=float, default=None,
                        help="state of charge at which the inverters stop the set")
    parser.add_argument("--generator-charge-kw", default=None,
                        help="charge power the inverters accept from the set, at the "
                             "battery's terminals [kW]; 'none' for the battery's own limit")
    parser.add_argument("--start-rule", default=None, choices=["early", "late"])
    parser.add_argument("--forecast", default=None, choices=["perfect", "persistence"])
    parser.add_argument("--persistence-days", type=int, default=None)
    parser.add_argument("--margin", type=float, default=None,
                        help="the controller's margin on the need (reserve_multiplier)")
    parser.add_argument("--min-run-hours", type=float, default=None)
    parser.add_argument("--battery-replacement", default=None,
                        choices=["calendar_or_cycles", "cycles"],
                        help="when the pack is replaced; the project's by default")
    parser.add_argument("--battery-calendar-years", type=int, default=None,
                        help="the pack's calendar life under calendar_or_cycles [years]; the "
                             "project's by default (10 since session 4 septendecies, 15 "
                             "before)")
    parser.add_argument("--generator-maintenance", default=None,
                        choices=["capital", "running_hours", "running_hours_or_year"],
                        help="how the set's upkeep is charged; the project's by default")
    parser.add_argument("--maintenance-usd-per-hour", type=float, default=None,
                        help="the set's upkeep per running hour [$/h] (0.2404 by default, "
                             "120.18 $ a service over 500 h; 0.1531 and 0.3276 on either "
                             "bill alone with its share of the labour)")
    parser.add_argument("--inverter-self-consumption", type=float, default=None,
                        help="the battery inverters' own consumption [kW per kW of inverter]; "
                             "0.00656 by default (session 4 quattuordecies, part C), 0 for "
                             "none, a standing inverter of another make keeping its own")
    parser.add_argument("--no-peak-in-need", action="store_true",
                        help="the controller's need without the energy above the set's "
                             "rating, as in session 4 duodecies")
    parser.add_argument("--need-until", default=None, choices=["first_surplus", "battery_full"],
                        help="how far the controller's need runs: to the first surplus (the "
                             "default) or to the first hour the forecast battery would be "
                             "full (session 4 quattuordecies, part G)")


def apply_strategy_arguments(settings, args) -> None:
    """Write the options of ``add_strategy_arguments`` into the project."""
    c = settings.controller
    for name in ("strategy", "start_soc", "stop_soc", "start_rule", "forecast",
                 "persistence_days", "min_run_hours"):
        value = getattr(args, name, None)
        if value is not None:
            setattr(c, name, value)
    if getattr(args, "margin", None) is not None:
        c.reserve_multiplier = args.margin
    charge = getattr(args, "generator_charge_kw", None)
    if charge is not None:
        c.generator_charge_kw = None if str(charge).lower() == "none" else float(charge)
    if getattr(args, "battery_replacement", None) is not None:
        settings.battery.replacement = args.battery_replacement
    if getattr(args, "battery_calendar_years", None) is not None:
        settings.battery.lifetime_years = int(args.battery_calendar_years)
    if getattr(args, "generator_maintenance", None) is not None:
        for spec in settings.generators:
            spec.maintenance = args.generator_maintenance
    if getattr(args, "maintenance_usd_per_hour", None) is not None:
        for spec in settings.generators:
            spec.maintenance_usd_per_running_hour = args.maintenance_usd_per_hour
    if getattr(args, "no_peak_in_need", False):
        c.need_counts_peak = False
    if getattr(args, "need_until", None) is not None:
        c.need_until = args.need_until
    if getattr(args, "inverter_self_consumption", None) is not None:
        from dataclasses import replace

        settings.coupling = replace(
            settings.coupling, inverter_self_consumption_kw_per_kw=args.inverter_self_consumption)
    Controller.from_settings(c)       # refuses settings that do not make a strategy


#: The controller every result "under B" is read under since session 4 terdecies: at full
#: power, started late, by a persistence forecast (``--strategy controller_full_power
#: --start-rule late --forecast persistence``, the twelve ``_strategy_B_late_persistence``
#: certificates), the rest of the strategy and every basis the project's.
CONTROLLER_B = {"strategy": "controller_full_power", "start_rule": "late",
                "forecast": "persistence"}
CONTROLLER_B_NAME = "B_late_persistence"


def under_controller_b(settings):
    """A copy of the project under the controller B, everything else left as it is.

    What the tree's plan is priced under beside the project's own strategy (session 4
    quindecies, part B3): the programme and its bound do not depend on the strategy, so the
    same solve serves both, and only the descent and the simulation are run again.
    """
    import argparse
    import copy

    other = copy.deepcopy(settings)
    apply_strategy_arguments(other, argparse.Namespace(**CONTROLLER_B))
    return other


def main(argv: list[str] | None = None) -> int:
    """Certify the sizing of one site and record the result."""
    import argparse
    import json
    from pathlib import Path

    from ..paths import RESULTS_DIR

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", default="Samionta")
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--trajectory", default=None,
                        choices=["slow", "central", "fast"],
                        help="growth trajectory of the year; central by default, and a "
                             "brownfield site with its own record follows its own, slow at "
                             "Samionta and fast at Gbowele, as its connection follows its "
                             "own curve")
    parser.add_argument("--maturity-months", type=int, default=None,
                        help="village age at the plan's year 0: whole months since the "
                             "first connection; defaults to the project's, zero for a site "
                             "being energised. A brownfield site with its own record "
                             "derives it from the record under progressive connection, and "
                             "this is then not read")
    parser.add_argument("--node-year", default=config.ModelConfig.node_year,
                        choices=["first", "last"],
                        help="which year of the root's span is certified: the plan's year "
                             "0, or the span's last year, whose demand the tree's root "
                             "carries by default")
    parser.add_argument("--out", type=Path, default=RESULTS_DIR,
                        help="directory the certificate is written to")
    parser.add_argument("--connection", default=None, choices=["low", "central", "high"],
                        help="connection trajectory of the year; defaults to the project "
                             "setting, and has no effect while the project connects the "
                             "whole census")
    parser.add_argument("--network-loss", type=float, default=None,
                        help="share of the energy injected that the distribution network "
                             "consumes; measured at Gbowele, unmeasurable at Samionta")
    parser.add_argument("--voll", type=float, default=None,
                        help="value of lost load; defaults to the project setting")
    parser.add_argument("--max-relaxations", type=int, default=350)
    parser.add_argument("--coarse-step", type=int, default=16)
    parser.add_argument("--method", default="exhaustive",
                        choices=["exhaustive", "branch"],
                        help="exhaustive: free capital bound then enumeration, faster when "
                             "the simulation oracle is cheap; branch: policy-constrained branch-and-bound "
                             "with the cost-optimal relaxation")
    parser.add_argument("--workers", type=int, default=None,
                        help="evaluation processes; every core by default. The "
                             "simulation holds the interpreter lock, so only separate "
                             "processes use the other cores")
    parser.add_argument("--solver", default=None,
                        help="overrides the project setting; gurobi is about four times "
                             "faster than highs on the wide boxes of the search, when a "
                             "licence is available")
    parser.add_argument("--brownfield", action="store_true",
                        help="size the extension of the plant already standing at the "
                             "site, rather than a plant on bare ground. The standing "
                             "capacity becomes the floor of the search and is not bought "
                             "again; what it still owes, its upkeep and the replacement "
                             "its remaining life defers, is charged")
    parser.add_argument("--project", type=Path, default=None,
                        help="a project's parameters (YAML, as the settings module writes "
                             "them) in place of the shipped ones; what it omits stays at "
                             "its default, and the options above apply over it")
    parser.add_argument("--fuel-line", default="own", choices=["own", "catalogue"],
                        help="how the relaxations cost the set's fuel: each set on its own "
                             "minorant (the default), or every set on the line below the "
                             "whole catalogue, as the certificates stored before session 4 "
                             "decies were computed")
    parser.add_argument("--suffix", default="",
                        help="appended to the certificate's name, so that a run on another "
                             "basis does not write over one already stored")
    parser.add_argument("--evaluate-standing", action="store_true",
                        help="with --brownfield: cost the plant standing, without any "
                             "addition and without a search, in whole modules and with its "
                             "field on both its buses, under the strategy asked, against the "
                             "certificate's bound; written as <certificate>_standing")
    parser.add_argument("--keep-standing-buses", action="store_true",
                        help="with --brownfield: the derived split keeps the field standing "
                             "on the load's bus there (Lattice.ac_floor_kw); off by default, "
                             "the certificates' lattice, and implied by --evaluate-standing")
    add_strategy_arguments(parser)
    args = parser.parse_args(argv)
    if (args.evaluate_standing or args.keep_standing_buses) and not args.brownfield:
        parser.error("--evaluate-standing and --keep-standing-buses need --brownfield")

    settings = (default_settings() if args.project is None
                else ProjectSettings.load(args.project))
    if args.brownfield:
        settings.stand(reference_plant(args.site))
        if settings.installed.is_empty:
            raise SystemExit(f"no plant is on record at {args.site}; a brownfield plan "
                             "needs the capacities already standing and the years they "
                             "went in")
    if args.solver is not None:
        settings.solver.name = args.solver
    if args.voll is not None:
        settings.economics.value_of_lost_load_usd_kwh = args.voll
        low, high = settings.economics.value_of_lost_load_range_usd_kwh
        settings.economics.value_of_lost_load_range_usd_kwh = (min(low, args.voll),
                                                               max(high, args.voll))
    if args.network_loss is not None:
        settings.infrastructure.network_loss_fraction = args.network_loss
    if args.connection is not None:
        settings.connection.trajectory = args.connection
    apply_strategy_arguments(settings, args)
    settings.validate()

    # Who is on the grid in the year certified, and which year it is: ``certified_instance``.
    from ..sites import get_site

    built = certified_instance(args.site, settings, year=args.year,
                               trajectory=args.trajectory,
                               maturity_months=args.maturity_months,
                               node_year=args.node_year, brownfield=args.brownfield)
    connection, schedule, instance = built.connection, built.schedule, built.instance
    args.trajectory = built.trajectory
    year0_age, plan_year, village_age = built.year0_age, built.plan_year, built.village_age
    print(f"{args.site} {args.year} -- trajectory {args.trajectory}, plan year {plan_year} "
          f"({args.node_year} of the root's span), village age {village_age} months "
          f"({year0_age} at year 0"
          + (", from the record" if connection.year0_age is not None else "") + "), "
          f"connection "
          f"{connection.mode if connection.mode == 'census' else settings.connection.trajectory}"
          f" ({sum(schedule.connected(village_age).values())} households "
          "connected in the first month)")
    print(f"solver   : {settings.solver.name}")
    print("coupling : divided array -- the split between the two buses is searched over")

    # The coupling is no longer a choice between two arrangements but a split of the field
    # between two buses, each with its own converter, its own ceiling and its own price. A
    # field wholly on the battery's bus and a field wholly on the load's bus are the two
    # corners of that split, so nothing is lost by searching over it — and something was
    # being lost by not doing so, the ceiling on the first having been saturated at every
    # optimum certified when only the corners were available.
    lattice = Lattice.around(instance, settings,
                             keep_standing_buses=(args.keep_standing_buses
                                                  or args.evaluate_standing))
    print(f"search space: {lattice.size:,} wirable designs")
    grid = _grid_link(instance, settings)
    architecture = "mixed"
    print(f"fuel line: {args.fuel_line}")
    if args.evaluate_standing:
        result = evaluate_standing(instance, lattice, settings, fuel_line=args.fuel_line)
        print("the plant standing, without any addition and without a search")
    elif args.method == "exhaustive":
        result = certify_exhaustive(instance, lattice, settings,
                                    coarse_step=args.coarse_step,
                                    workers=args.workers, fuel_line=args.fuel_line)
    else:
        result = certify(instance, lattice, settings,
                         max_relaxations=args.max_relaxations,
                         coarse_step=args.coarse_step, workers=args.workers,
                         fuel_line=args.fuel_line)
    ranked = [(architecture, result)]

    print("\n" + result.summary())
    print(f"\n  pruned without simulation : {result.pruned_points:,} "
          f"({result.pruned_fraction:.1f} % of the lattice)")
    print(f"  simulated                 : {result.enumerated_points:,}")
    print(f"  covered                   : {result.covered_points:,} / {result.lattice_size:,}")
    print(f"  relaxations               : {result.relaxations}")
    print(f"  runtime                   : {result.seconds / 60:.1f} min")
    if result.design_opt is not None:
        print(f"\n  z_A* = {result.z_opt:,.0f} $/yr  ->  PV {result.design_opt.pv_kw:.1f} kW, "
              f"battery {result.design_opt.battery_kwh:.0f} kWh, "
              f"generator {result.design_opt.generator_kw:.0f} kW")
    print(f"  price of the controller : {result.price_abs:,.0f} $/yr "
          f"({result.price_rel:.1f} %)")

    # --- what the certified design implies for the tariff -------------------
    # Through the same function the interface uses. These two blocks were once written out
    # separately and drifted: the storage double-charge was corrected in one and left in
    # the other, so certificates written here reported a levelised cost the interface no
    # longer agreed with, and nothing failed.
    from ..post.appraisal import price_certified_design
    from .simulator import simulate

    design = result.design
    battery = BatteryModel.from_spec(settings.battery)
    unit = min(settings.generators,
               key=lambda g: abs(g.rating_kw - design.generator_kw))
    generator = GeneratorModel.from_spec(unit, settings.economics.diesel_price_usd_l)
    dispatch = simulate(instance.demand_kw, instance.specific_yield, instance.t_amb_c,
                        design, battery, generator,
                        Controller.from_settings(settings.controller), grid=grid,
                        coupling=settings.coupling)
    priced = price_certified_design(instance, design, settings, dispatch, generator)
    cost = priced.cost
    served = priced.energy_served_kwh
    target = cost.tariff_target_usd_kwh
    local = settings.currency.to_local

    print(f"\n  energy served           : {served:,.0f} kWh  "
          f"(unserved {instance.demand_kwh - served:,.0f} kWh)")
    if priced.billable_energy_kwh < served - 1.0:
        print(f"  of which billable       : {priced.billable_energy_kwh:,.0f} kWh  "
              f"(unbilled {served - priced.billable_energy_kwh:,.0f} kWh)")
    print(f"  net present cost        : {cost.net_present_cost:,.0f} $ = "
          f"{local(cost.net_present_cost):,.0f} FCFA")
    print(f"  levelised cost (LCOE)   : {cost.lcoe_usd_kwh:.4f} $/kWh = "
          f"{local(cost.lcoe_usd_kwh):.0f} FCFA/kWh")
    if target is None:
        print(f"  full-recovery tariff    : {local(cost.tariff_usd_kwh):.0f} FCFA/kWh")
    else:
        print(f"  target tariff           : {local(target):.0f} FCFA/kWh")
        if cost.subsidy_fraction > 0:
            print(f"  subsidy needed          : {cost.subsidy_fraction:.1%} of the "
                  f"investment, that is {local(cost.subsidy_usd):,.0f} FCFA")
        else:
            print(f"  subsidy needed          : none -- the levelised cost is already "
                  f"below the target")
    # What the certified plant does over the year, and not only what it costs. These were
    # reported in writing without being archived anywhere, which made them reproducible but
    # not checkable: a reader had to re-run the simulation to know whether the generator
    # really ran three hundred hours. They are cheap to carry and they are what an operator
    # asks about first.
    _gen = np.asarray(dispatch.generator_kw)
    _on = _gen[_gen > 1e-6]
    _thermal = float(_gen.sum())
    _running = dispatch.running_hours
    _discharged = float(dispatch.discharge_kw.sum())
    _curtailed = float(np.asarray(dispatch.curtailed_kw).sum())
    _delivered = float(dispatch.pv_to_load_kw.sum()) + _discharged + _thermal
    _usable = design.battery_kwh * (settings.battery.soc_max - settings.battery.soc_min)
    _flow = np.abs(np.asarray(dispatch.inverter_flow_kw))
    _hour = np.arange(_flow.size) % 24
    _day = _flow[(_hour >= 7) & (_hour <= 18)]
    _peak_flow = float(_flow.max() / design.inverter_kw) if design.inverter_kw else 0.0
    _peak_flow_day = (float(_day.max() / design.inverter_kw)
                      if design.inverter_kw and _day.size else 0.0)
    operation = {
        # Whole hours with output under the reference rule, which runs the set by whole
        # hours; the hours it ran, fractions included, under the two other strategies.
        "generator_hours": (int(_on.size) if dispatch.generator_on_h is None
                            else float(_running)),
        "generator_mean_load_fraction": (
            (float(_on.mean() / design.generator_kw) if dispatch.generator_on_h is None
             else _thermal / (_running * design.generator_kw))
            if _on.size and design.generator_kw and _running > 0 else 0.0),
        "generator_starts": int(np.asarray(dispatch.generator_starts).sum()),
        "generator_to_battery_kwh": float(np.asarray(dispatch.generator_charge_kw).sum()),
        "generator_kwh": _thermal,
        "fuel_litres": dispatch.fuel_litres_total,
        "solar_penetration_pct": 100.0 * (1.0 - _thermal / max(served, 1.0)),
        "curtailed_kwh": _curtailed,
        "curtailed_pct": 100.0 * _curtailed / max(_delivered + _curtailed, 1.0),
        "storage_throughput_kwh": _discharged,
        "equivalent_full_cycles_per_year": (_discharged / _usable) if _usable > 0 else 0.0,
        # How hard the power electronics is worked, over the year and during production
        # hours. The second is the one that decides whether the array on the battery's bus
        # ever disputes the passage with the discharge, and it is what justifies deriving
        # the split rather than searching it -- an argument that was made in writing from
        # numbers nothing recorded.
        "inverter_peak_fraction": _peak_flow,
        "inverter_peak_fraction_daylight": _peak_flow_day,
    }

    record_tariff = {
        **operation,
        "energy_served_kwh": served,
        # What the tariff is collected on. Below the energy served by whatever the plant
        # delivers to no meter -- the street lighting above all -- and equal to it where the
        # community declared none.
        "billable_energy_kwh": priced.billable_energy_kwh,
        "npc_usd": cost.net_present_cost,
        "lcoe_usd_kwh": cost.lcoe_usd_kwh,
        "tariff_target_usd_kwh": target,
        "subsidy_fraction": cost.subsidy_fraction,
        "subsidy_usd": cost.subsidy_usd,
        "battery_life_years": priced.battery_life_years,
        "infrastructure_usd": priced.infrastructure_usd,
        "collection_rate": settings.economics.collection_rate,
        # It decides the demand, so it decides the plant. A certificate that did not say
        # which loss it was computed under would not describe a study anyone could repeat.
        "network_loss_fraction": settings.infrastructure.network_loss_fraction,
        "binding_ceilings": list(priced.binding_ceilings),
        "irr": priced.finance.irr,
        "irr_without_salvage": priced.finance.irr_without_salvage,
    }

    args.out.mkdir(parents=True, exist_ok=True)
    record = {
        "site": args.site, "year": args.year, "trajectory": args.trajectory,
        "maturity_months": village_age,
        "brownfield": bool(args.brownfield),
        # Which households the year was built on: it decides the demand, so the plant.
        "connection": {
            "mode": connection.mode,
            "trajectory": (None if connection.mode == "census"
                           else settings.connection.trajectory),
            # The year certified: the root's, a year of the plan counted from its year 0.
            "node_year": args.node_year,
            "plan_year": plan_year,
            "village_age_months": village_age,
            "year0_village_age_months": year0_age,
            "village_age_derived": connection.year0_age is not None,
            "connected_first_month": schedule.connected(village_age),
            "connected_last_month": schedule.connected(village_age + 11),
            # The two readings a sensitivity moves, so that a certificate says which.
            "high_plateau": settings.connection.high_plateau,
            "census": dict(get_site(args.site).census),
            "productive_intensity_scale": settings.productive_intensity_scale},
        "voll_usd_kwh": settings.economics.value_of_lost_load_usd_kwh,
        "design": {"pv_kw": result.design.pv_kw, "battery_kwh": result.design.battery_kwh,
                   "pv_ac_kw": result.design.pv_ac_kw,
                   "inverter_kw": result.design.inverter_kw,
                   "generator_kw": result.design.generator_kw},
        "z_rule_usd_yr": result.z_rule,
        # The price is measured against the programme's dual bound since session 4
        # quattuordecies (part F); before, against its best solution, ``z_opt_usd_yr`` then.
        "z_opt_usd_yr": result.z_opt,
        "price_against": "dual_bound",
        "z_opt_dual_bound_usd_yr": result.z_opt,
        "z_opt_incumbent_usd_yr": result.z_opt_incumbent,
        "z_opt_gap_usd_yr": (None if result.z_opt_incumbent is None
                             else result.z_opt_incumbent - result.z_opt),
        "design_opt": (None if result.design_opt is None else {
            "pv_kw": result.design_opt.pv_kw,
            "pv_ac_kw": result.design_opt.pv_ac_kw,
            "battery_kwh": result.design_opt.battery_kwh,
            "inverter_kw": result.design_opt.inverter_kw,
            "generator_kw": result.design_opt.generator_kw}),
        "price_abs_usd_yr": result.price_abs, "price_rel_pct": result.price_rel,
        "design_opt_solve": result.design_opt_solve,
        "fuel_line": result.fuel_line,
        **strategy_record(settings),
        "proven": result.proven, "lattice_size": result.lattice_size,
        "pruned_points": result.pruned_points,
        "enumerated_points": result.enumerated_points,
        "simulations": result.simulations, "relaxations": result.relaxations,
        "seconds": result.seconds,
        "discount_rate": settings.economics.discount_rate,
        **record_tariff,
    }
    # The name carries every input that moves the answer. Keying on site and trajectory
    # alone let a sensitivity run overwrite the certificate it was meant to be compared
    # against, silently and after an hour of computation.
    record["architecture"] = architecture
    if args.brownfield:
        # The standing plant the certificate was computed with, its ages and logs included
        # (session 4 quattuordecies, part D), and what its pack's first replacement is at the
        # certified plant's discharge.
        from dataclasses import asdict

        record["installed"] = asdict(settings.installed)
        rate = settings.economics.discount_rate
        record["standing_pack"] = [
            {"capacity_kwh": v.capacity, "commissioned_year": v.commissioned_year,
             "age_years": settings.installed.age_years(v),
             "annuity_factor": settings.battery.standing_annuity_factor(
                 rate, design.battery_kwh, _discharged * 8760.0 / instance.demand_kw.size,
                 v.capacity, settings.installed.age_years(v), v.logged_discharge_kwh,
                 v.logged_years),
             "floor_factor": settings.battery.standing_floor_factor(
                 rate, settings.installed.age_years(v)),
             **settings.battery.standing_first_replacement(
                 design.battery_kwh, _discharged * 8760.0 / instance.demand_kw.size,
                 v.capacity, settings.installed.age_years(v), v.logged_discharge_kwh,
                 v.logged_years)}
            for v in settings.installed.vintages("battery")]
        # The price read against what the plan decides, beside the standing plant's fixed
        # part (session 4 septendecies, part B).
        economics_here = oracle_parts(settings, lattice.architecture)[0]
        fixed, decided = price_on_decisions(result.z_rule, result.z_opt, economics_here)
        record["standing_fixed_usd_yr"] = fixed
        record["price_rel_decisions_pct"] = decided
        if lattice.ac_floor_kw > 0.0:
            record["lattice_ac_floor_kw"] = lattice.ac_floor_kw
    if args.evaluate_standing:
        # The plant standing at its plates as well, off the modules: what the rounding of
        # the corner moves (25.86 kWp against 25.5, 48 kW of inverter against 47.5).
        plant = settings.installed
        plates = Capacities(pv_kw=plant.capacity("pv"), pv_ac_kw=plant.capacity("pv_ac"),
                            battery_kwh=plant.capacity("battery"),
                            inverter_kw=plant.capacity("inverter"),
                            generator_kw=plant.capacity("generator"), architecture="mixed")
        parts = oracle_parts(settings, lattice.architecture)
        catalogue = _generator_catalogue(settings.generators,
                                         settings.economics.diesel_price_usd_l)
        z_plates = _evaluate_rule(instance, plates, *parts, grid=grid,
                                  coupling=settings.coupling, generators=catalogue)
        at_plates = simulate(instance.demand_kw, instance.specific_yield, instance.t_amb_c,
                             plates, parts[1], _generator_for(plates.generator_kw, parts[2],
                                                              catalogue),
                             parts[3], grid=grid, coupling=settings.coupling)
        record["evaluated"] = "standing_plant"
        record["at_plates"] = {
            "design": {"pv_kw": plates.pv_kw, "pv_ac_kw": plates.pv_ac_kw,
                       "battery_kwh": plates.battery_kwh, "inverter_kw": plates.inverter_kw,
                       "generator_kw": plates.generator_kw},
            "z_rule_usd_yr": z_plates,
            "price_rel_pct": _price_relative(z_plates, result.z_opt, parts[0]),
            "generator_hours": float(at_plates.running_hours),
            "fuel_litres": float(at_plates.fuel_litres_total),
            "unserved_kwh": float(np.asarray(at_plates.unserved_kw).sum())}
    if len(ranked) > 1:
        record["architecture_runner_up"] = ranked[1][0]
        record["architecture_margin_usd_yr"] = ranked[1][1].z_rule - result.z_rule
    stem = (f"summary_certification_{args.site.lower()}_{args.trajectory}_{architecture}"
            f"_m{village_age}"
            f"_voll{settings.economics.value_of_lost_load_usd_kwh:g}")
    # Appended only under progressive connection, or for an extension of a standing plant,
    # so a whole-census certificate on bare ground keeps the name it always had.
    if connection.mode != "census":
        stem += f"_c{settings.connection.trajectory}"
    if args.brownfield:
        stem += "_brownfield"
    if args.evaluate_standing:
        stem += "_standing"
    stem += args.suffix
    path = args.out / f"{stem}.json"
    # A certificate stored on another fuel line is another result, not an older copy of
    # this one: those stored before session 4 decies carry no line and were all computed on
    # the catalogue's.
    if path.exists():
        stored = json.loads(path.read_text())
        stored_line = stored.get("fuel_line", "catalogue")
        if stored_line != result.fuel_line:
            raise SystemExit(f"{path.name} holds a certificate on the {stored_line} fuel "
                             f"line and this one is on the {result.fuel_line} line; give "
                             "it another name with --suffix")
        # Likewise a certificate under another strategy, another replacement of the pack or
        # another upkeep of the set; those stored before session 4 duodecies carry none of
        # the three and were all computed on the reference rule, the shorter of the two
        # lives and the upkeep on the capital.
        here = json.loads(json.dumps(strategy_record(settings)))
        before = {key: stored.get(key, value) for key, value in STRATEGY_RECORD_BEFORE.items()}
        differs = [key for key in STRATEGY_RECORD_BEFORE if before[key] != here[key]]
        if differs:
            raise SystemExit(f"{path.name} holds a certificate with another {', '.join(differs)}"
                             "; give this one another name with --suffix")
    path.write_text(json.dumps(record, indent=2))
    print(f"\nwritten {path}")
    return 0




def certify_exhaustive(
    instance: SiteYear,
    lattice: Lattice | None = None,
    settings: ProjectSettings | None = None,
    coarse_step: int = 16,
    workers: int | None = None,
    verbose: bool = True,
    fuel_line: str = "own",
) -> Certificate:
    """Certify by the cheapest valid bound there is, then enumerate what survives.

    Capital cost is increasing in every capacity and operating cost is non-negative, so a
    design whose capital alone exceeds the incumbent cannot be optimal — a bound that costs
    nothing to evaluate. On the reference instances it discards between six and seven designs
    in ten before any programme is solved, and the survivors are settled exactly by the cheap
    oracle.

    That this outruns the branch-and-bound is a property of the instance, not a defect of
    the method, and it is worth stating: measured on the same clock, a simulation costs about
    a millisecond of processor time and a relaxation thirty-five seconds, so a relaxation must
    displace some thirty-five thousand simulations to pay for itself, and only a bound far
    tighter than the trivial one can. The relaxation earns its
    price where the simulation oracle becomes expensive — over a scenario tree, where every
    upper bound means simulating each node and each scenario in turn. Both routes yield the
    same certificate; this one is faster here.

    Designs are visited in increasing order of capital, so the incumbent falls early and
    the free bound bites on as much of the lattice as possible.
    """
    settings = default_settings() if settings is None else settings
    lattice = Lattice.around(instance, settings) if lattice is None else lattice

    # Every price, life and rate from the project, not only the handful this passed before.
    economics, battery, generator, controller, annualised = oracle_parts(
        settings, lattice.architecture)

    started = time.time()
    grid = _grid_link(instance, settings)
    with _Evaluator((instance, economics, battery, generator, controller, annualised, grid,
                     settings.coupling,
                     _generator_catalogue(
                         settings.generators,
                         settings.economics.diesel_price_usd_l)),
                    workers=workers) as evaluator:
        return _certify_exhaustive(instance, lattice, settings, coarse_step, verbose,
                                   evaluator, economics, battery, generator, controller,
                                   annualised, started, grid, fuel_line)

def standing_design(lattice: "Lattice") -> Capacities:
    """The plant standing, in whole modules: the lattice's lower corner.

    Built with ``Lattice.around(..., keep_standing_buses=True)`` the corner keeps the field
    standing on the load's bus there, so that a divided field is costed as it stands. The
    floors round down, as the lattice's do: 25.86 kWp is 25.5, 48 kW of inverter 47.5.
    """
    from dataclasses import replace

    corner = lattice.capacities(lattice.n_pv[0], lattice.n_batt[0], lattice.n_inv[0],
                                min(lattice.generator_ratings), lattice.n_pv_ac[0])
    return replace(corner, architecture="mixed")


def evaluate_standing(instance: SiteYear, lattice: Lattice,
                      settings: ProjectSettings | None = None,
                      fuel_line: str = "own") -> Certificate:
    """The plant standing at a village, without any addition, against the certificate's bound.

    No search: the lattice's lower corner (``standing_design``) is costed under the
    project's strategy by the certificate's own oracle (``_evaluate_rule``), and the
    relaxation over the whole lattice gives the bound its price is read against, its dual
    bound as in every certificate (session 4 quattuordecies, part F). The bound is the
    certificate's: the relaxation leaves the split of the field free, so the corner held
    with its two buses lies inside what it minorises. Returned as a certificate that proves
    nothing (``proven`` false), its design the plant standing (session 4 septendecies,
    part A3).
    """
    settings = default_settings() if settings is None else settings
    started = time.time()
    economics, battery, generator, controller, annualised = oracle_parts(
        settings, lattice.architecture)
    grid = _grid_link(instance, settings)
    catalogue = _generator_catalogue(settings.generators,
                                     settings.economics.diesel_price_usd_l)
    design = standing_design(lattice)
    z_rule = _evaluate_rule(instance, design, economics, battery, generator, controller,
                            annualised, grid=grid, coupling=settings.coupling,
                            generators=catalogue)
    design_opt, z_best, z_opt, opt_solve = _best_cost_optimal(
        instance, lattice, design, economics, battery, generator, annualised,
        solver=settings.solver.name, grid=grid, fuel_line=fuel_line)
    return Certificate(
        design=design, z_rule=z_rule, lower_bound=z_opt, gap_abs=z_rule - z_opt,
        gap_rel=100.0 * (z_rule - z_opt) / max(z_rule, 1.0), proven=False,
        design_opt=design_opt, z_opt=z_opt, price_abs=z_rule - z_opt,
        price_rel=_price_relative(z_rule, z_opt, economics), lattice_size=lattice.size,
        simulations=1, relaxations=1, boxes=0, seconds=time.time() - started,
        enumerated_points=1, design_opt_solve=opt_solve, fuel_line=fuel_line,
        z_opt_incumbent=z_best)


def price_on_decisions(z_rule: float, z_opt: float, economics) -> tuple[float, float]:
    """The standing plant's fixed part, and the price read against what the plan decides.

    ``_price_relative`` keeps the standing plant in the denominator, so that a plant which
    needs little added is not priced against its fuel alone. This reads the same price
    against the part of the bound the decisions move: the bound less the connection, the
    network and what the standing plant owes whatever the plan does
    (``Economics.existing_plant_usd_yr``: its upkeep and the replacements its remaining life
    defers, a standing pack at its floor). Returned as ``(fixed part [$/yr], price [%])``
    (session 4 septendecies, part B).
    """
    constant = (getattr(economics, "grid_connection_usd_yr", 0.0)
                + getattr(economics, "infrastructure_usd_yr", 0.0))
    fixed = float(economics.existing_plant_usd_yr)
    decided = max(z_opt - constant - fixed, 1.0)
    return fixed, 100.0 * (z_rule - z_opt) / decided


def _measure_design_cost(lattice: "Lattice", evaluator: "_Evaluator") -> float:
    """Seconds one design costs, timed on a batch the size the enumeration will use.

    Timed on the coarse sweep instead, this came out three times too high: that sweep is a
    few hundred points, where opening the pool and posting the work dominate what the
    simulations themselves take. The enumeration runs in batches two orders of magnitude
    larger, whose marginal cost is what the trade actually turns on, so the calibration uses
    a batch of that size and the decision follows the rate that will apply.
    """
    sample: list[Capacities] = []
    for n_pv in range(lattice.n_pv[0], lattice.n_pv[1] + 1):
        for n_bt in range(lattice.n_batt[0], lattice.n_batt[1] + 1):
            n_iv = (lattice.n_inv[0] + lattice.n_inv[1]) // 2
            if lattice.admits(n_pv, n_iv):
                sample.append(lattice.capacities(n_pv, n_bt, n_iv,
                                                 lattice.generator_ratings[0]))
            if len(sample) >= _CALIBRATION_DESIGNS:
                break
        if len(sample) >= _CALIBRATION_DESIGNS:
            break
    if not sample:
        return 0.0
    started = time.time()
    evaluator.map(sample)
    return (time.time() - started) / len(sample)


def _worth_narrowing(survivors: int, per_design_s: float, verbose: bool) -> bool:
    """Whether solving the narrowing programmes costs less than enumerating without them.

    The narrowing buys a smaller enumeration with about three dozen relaxations. That was a
    bargain when a simulated year cost sixty-six milliseconds: a relaxation displaced a
    hundred simulations and paid for itself many times over. Compiled and spread over the
    cores a year costs a fraction of a millisecond, and the same relaxation must now displace
    tens of thousands of designs before it earns its price. The trade is therefore decided on
    the measured cost of a design rather than on the assumption that held when the search was
    written, and on this machine it comes out against narrowing on both reference instances,
    which enumerate five to eleven times more designs in a fraction of the time.
    """
    enumeration_s = survivors * per_design_s
    narrowing_s = _NARROWING_RELAXATIONS * _RELAXATION_SECONDS
    if verbose:
        print(f"  enumerating {survivors:,} designs: ~{enumeration_s:.0f} s; "
              f"narrowing first: ~{narrowing_s:.0f} s of relaxations", flush=True)
    return enumeration_s > narrowing_s


def _certify_exhaustive(instance, lattice, settings, coarse_step, verbose, evaluator,
                        economics, battery, generator, controller, annualised,
                        started, grid=None, fuel_line: str = "own") -> Certificate:
    incumbent, design, sims = coarse_incumbent(instance, lattice, economics, battery,
                                               generator, controller, annualised,
                                               step=coarse_step, evaluator=evaluator)
    refined, refined_design, more = _refine(instance, lattice, design, economics, battery,
                                            generator, controller, annualised,
                                            evaluator=evaluator)
    sims += more
    if refined < incumbent:
        incumbent, design = refined, refined_design
    if verbose:
        print(f"  incumbent after {sims} simulations: {incumbent:,.0f} $/yr", flush=True)

    # Trim the lattice to what a bound cannot exclude -- but only when that costs less than
    # enumerating it. The capital bound is free, so what the enumeration would actually have
    # to simulate is counted first, on the untrimmed lattice, and the relaxations are spent
    # only if they would save more than they cost.
    full_size = lattice.size
    survivors = sum(1 for p, b, i, g in itertools.product(
                        range(lattice.n_pv[0], lattice.n_pv[1] + 1),
                        range(lattice.n_batt[0], lattice.n_batt[1] + 1),
                        range(lattice.n_inv[0], lattice.n_inv[1] + 1),
                        lattice.generator_ratings)
                    if lattice.admits(p, i)
                    and (annualised[0] * p * lattice.pv_unit_kw
                         + annualised[1] * b * lattice.batt_unit_kwh
                         + annualised[2] * i * lattice.inv_unit_kw
                         + annualised[3] * g) < incumbent)
    if _worth_narrowing(survivors, _measure_design_cost(lattice, evaluator), verbose):
        lattice, removed_by_narrowing, narrowing_calls = narrow_to_incumbent(
            instance, lattice, incumbent, economics, battery, generator,
            solver=settings.solver.name, grid=grid, verbose=verbose, fuel_line=fuel_line)
    else:
        removed_by_narrowing, narrowing_calls = 0, 0

    points = [(annualised[0] * p * lattice.pv_unit_kw
               + annualised[1] * b * lattice.batt_unit_kwh
               + annualised[2] * i * lattice.inv_unit_kw + annualised[3] * g,
               p, b, i, g)
              for p, b, i, g in itertools.product(
                  range(lattice.n_pv[0], lattice.n_pv[1] + 1),
                  range(lattice.n_batt[0], lattice.n_batt[1] + 1),
                  range(lattice.n_inv[0], lattice.n_inv[1] + 1),
                  lattice.generator_ratings)
              if lattice.admits(p, i)]
    points.sort(key=lambda row: row[0])

    # Designs are ordered by increasing capital, so the capital bound, once it bites, bites
    # on every design left: the scan stops rather than skipping. The incumbent falls as the
    # scan proceeds, which is why the batch is a slice rather than the whole list — a slice
    # is evaluated against the incumbent standing when it was cut, and since the incumbent
    # only falls, that bound is the conservative one. A design a sequential pass would have
    # pruned mid-batch is therefore simulated rather than skipped, which costs a simulation
    # and cannot change the minimum.
    pruned = enumerated = 0
    batch = max(evaluator.batch_size, 1)
    cursor = 0
    while cursor < len(points):
        window = points[cursor:cursor + batch]
        if window[0][0] >= incumbent:
            break
        keep = [row for row in window if row[0] < incumbent]
        pruned += len(window) - len(keep)
        designs = [lattice.capacities(p, b, i, g) for _, p, b, i, g in keep]
        values = evaluator.map(designs)
        sims += len(designs)
        enumerated += len(designs)
        for k, value in enumerate(values):
            if value < incumbent:
                incumbent, design = value, designs[k]
        cursor += batch
    pruned += len(points) - cursor if cursor < len(points) else 0

    design_opt, z_best, z_opt, opt_solve = _best_cost_optimal(
        instance, lattice, design, economics, battery, generator, annualised,
        solver=settings.solver.name, grid=grid, fuel_line=fuel_line)
    return Certificate(
        design=design, z_rule=incumbent, lower_bound=z_opt,
        gap_abs=incumbent - z_opt, gap_rel=100.0 * (incumbent - z_opt) / max(incumbent, 1.0),
        proven=True, design_opt=design_opt, z_opt=z_opt,
        price_abs=incumbent - z_opt,
        price_rel=_price_relative(incumbent, z_opt, economics),
        lattice_size=full_size, simulations=sims, relaxations=2 + narrowing_calls, boxes=0,
        seconds=time.time() - started, pruned_points=pruned + removed_by_narrowing,
        enumerated_points=enumerated, free_prunes=pruned, design_opt_solve=opt_solve,
        fuel_line=fuel_line, z_opt_incumbent=z_best,
    )


if __name__ == "__main__":
    raise SystemExit(main())
