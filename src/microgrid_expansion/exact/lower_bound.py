"""Cost-optimal dispatch over a capacity box — the lower-bound oracle.

Solves the operating problem to optimality with the capacities themselves free within a
box, which is the relaxation Proposition 1 licenses: relaxing integrality enlarges the
admissible set and replacing the rule-based operating cost by the cost-optimal one lowers
the objective, so the value returned underestimates the best rule-based sizing anywhere in
the box. That is what makes it a pruning bound.

**The fuel model must underestimate too.** The controller burns fuel according to an
efficiency that varies quadratically with part load, which no linear programme can express.
A linear fuel curve is therefore fitted as a *minorant* of the true consumption over the
operating range rather than as a fit through it: on that range the true consumption is
convex, so the tangent parallel to the chord lies below it everywhere and touches at about
three-quarters of the rating, where a generator normally runs. Using a least-squares fit or
the chord instead would overestimate consumption at some outputs and could raise the bound
above the true optimum, which would let the policy-constrained branch-and-bound prune the optimal design.

Two modes are exposed. Relaxing the commitment binary gives a cheaper and looser bound;
keeping it integral gives a tighter one at a higher cost. Both are valid.

**Each set burns on its own line** (``fuel_line = "own"``, the default since session 4
decies). The relaxation chooses the set by a binary over the ratings it admits, and the set
chosen produces on its own variables, bounded by its own rating, committed in proportion to
its own rating and costed on its own minorant. Until then every set burnt on one line below
the whole catalogue, the 12 kW set's slope and intercept with the commitment scaled to the
largest set (``fuel_line = "catalogue"``, kept to reproduce the stored results): valid, but a
relaxation of the fuel model as well as of the information, which put 1.0 to 2.1 points into
the price of the controller of one year that were not the controller's.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .. import config
from ..instances import SiteYear
from .simulator import BatteryModel, Capacities, GeneratorModel


@dataclass(frozen=True)
class CapacityBox:
    """Box of admissible capacities. A degenerate box pins the design to a point."""

    pv_kw: tuple[float, float]
    battery_kwh: tuple[float, float]
    inverter_kw: tuple[float, float]
    generator_kw: tuple[float, float]
    #: Field on string inverters, feeding the load's bus.
    pv_ac_kw: tuple[float, float] = (0.0, 0.0)
    #: Bounds on the whole field, both buses together. Supplied when the search fixes the
    #: total and leaves the split to be resolved: the relaxation is then free to divide it,
    #: which relaxes the rule the search applies and therefore still minorises it.
    pv_total_kw: tuple[float, float] | None = None
    #: Where the array joins the plant. A box spans capacities, never architectures: the
    #: two impose different constraints, so a box holding both could not be bounded by one
    #: linear programme. The search enumerates them separately.
    architecture: str = "dc"

    @classmethod
    def at(cls, capacities: Capacities) -> "CapacityBox":
        """The degenerate box at one design point."""
        return cls(pv_kw=(capacities.pv_kw, capacities.pv_kw),
                   battery_kwh=(capacities.battery_kwh, capacities.battery_kwh),
                   inverter_kw=(capacities.inverter_kw, capacities.inverter_kw),
                   generator_kw=(capacities.generator_kw, capacities.generator_kw),
                   pv_ac_kw=(capacities.pv_ac_kw, capacities.pv_ac_kw),
                   architecture=capacities.architecture)


@dataclass(frozen=True)
class Economics:
    """Annualised cost of capacity and the unit costs of operation."""

    crf: float = None                      # capital recovery factor
    pv_usd_kw: float = config.PV_COST_USD_KW
    battery_usd_kwh: float = config.BATT_COST_USD_KWH
    inverter_usd_kw: float = config.INV_COST_USD_KW
    generator_usd_kw: float = config.GEN_COST_USD_KVA
    om_rates: tuple[float, float, float, float] = (
        config.PV_OM_RATE, config.BATT_OM_RATE, config.INV_OM_RATE, config.GEN_OM_RATE)
    #: Service life of each asset [years], in the same order. Each is annualised over its
    #: own life rather than the project's, which is what charges an asset for the
    #: replacements it will need. Annualising a ten-year inverter at a twenty-five-year
    #: factor makes it look some two-fifths cheaper than it is and biases the optimum
    #: towards conversion capacity the project would in truth have to buy twice.
    lifetimes: tuple[int, int, int, int] = (
        config.PV_LIFETIME_Y, config.BATT_LIFETIME_Y,
        config.INV_LIFETIME_Y, config.GEN_LIFETIME_Y)
    #: Photovoltaic-side conversion, per kilowatt of array. It is proportional to the array
    #: and so is folded into the array's own coefficient rather than carried as a fifth
    #: dimension the search would have to explore for nothing.
    conversion_usd_kw: float = 0.0
    #: String inverters, bought per kilowatt of field placed on the load's bus.
    string_inverter_usd_kw: float = config.CONV_STRING_USD_KW
    conversion_om_rate: float = config.CONV_OM_RATE
    conversion_lifetime_y: int = config.CONV_LIFETIME_Y
    fuel_usd_l: float = config.DIESEL_PRICE_USD_L
    degradation_usd_kwh: float = None
    voll_usd_kwh: float = config.VOLL_USD_KWH
    #: Least share of demand a design must serve; ``None`` when reliability is only priced.
    #: Carried here so the rule oracle can reject what the contract forbids.
    min_service_fraction: float | None = None
    #: Annualised capital of the connection to the national grid, when there is one. A cost
    #: the plant carries whatever it dispatches, so it belongs beside the other capitals.
    grid_connection_usd_yr: float = 0.0
    #: What imported energy costs and what exported energy earns, per kilowatt-hour.
    grid_import_usd_kwh: float = 0.0
    grid_export_usd_kwh: float = 0.0
    #: Annualised capital of everything between the plant and the customer -- network,
    #: connections, civil works, development. It does not depend on the design, so it moves
    #: every cost by the same amount and leaves the ranking, and the certificate, untouched.
    #: It moves the tariff and the subsidy, which is what the project is judged on.
    infrastructure_usd_yr: float = 0.0

    #: The rate every annuity here is computed at. It belongs to the project, and the field
    #: exists because this object is what the certification carries its prices in: read from
    #: ``config`` instead, as the methods below did, a project at twelve per cent recovered
    #: its plant at eight and nothing said so.
    discount_rate: float = config.DISCOUNT_RATE

    def __post_init__(self) -> None:
        if self.crf is None:
            object.__setattr__(self, "crf", config.crf(self.discount_rate))
        if self.degradation_usd_kwh is None:
            object.__setattr__(self, "degradation_usd_kwh",
                               config.battery_degradation_cost())

    #: The storage pack, needed to work out which of its two lives ends it. Left unset the
    #: calendar life is used, which is the relaxation the lower bound wants.
    battery_spec: object | None = None

    #: The set's upkeep per hour it runs [$/h], where the project charges it so
    #: (``GeneratorSpec.maintenance``); the set's share of ``om_rates`` is then zero.
    generator_maintenance_usd_h: float = 0.0
    #: Running hours a year the set's upkeep is charged for at least, where it is serviced
    #: at the first of its hours and a year (``GeneratorSpec.maintenance_floor_hours_per_year``).
    generator_maintenance_floor_h: float = 0.0

    #: The plant already standing, as ``settings.InstalledPlant`` describes it. ``None`` is
    #: bare ground. It enters the cost twice and in two different ways: what it already
    #: covers is capacity the design does not buy, and what it still owes -- its upkeep and
    #: the replacement its remaining life defers -- is a constant every design carries.
    installed: object | None = None

    @classmethod
    def from_settings(cls, settings, architecture: str = "mixed", **overrides
                      ) -> "Economics":
        """Every price, life and rate of one project, in the form the oracles read.

        The defaults of this dataclass are the defaults of the package, which is only
        acceptable where a production caller replaces them. The certification did not: it
        passed the fuel price, the value of lost load and the balance of plant, and left the
        prices of the equipment, the service lives, the maintenance rates and the discount
        rate to whatever ``config`` had read at import. A project that declared a dearer
        array was certified at the default array.
        """
        generator = max(settings.generators, key=lambda g: g.rating_kw)
        coupling = settings.coupling
        # The plant on the ground belongs to the project like every price here. Left out,
        # a village running since 2024 was certified as bare ground.
        overrides.setdefault("installed", getattr(settings, "installed", None))
        # The pack's basis belongs to the project too: without it a standing pack was charged
        # on the calendar's deferral whatever the basis, which beside the tree's oracle (which
        # reads the basis) counted it twice under the cycles (session 4 quattuordecies).
        overrides.setdefault("battery_spec", settings.battery)
        overrides.setdefault("generator_maintenance_usd_h", generator.running_hour_cost_usd())
        overrides.setdefault("generator_maintenance_floor_h",
                             generator.maintenance_floor_hours_per_year())
        return cls(
            discount_rate=settings.economics.discount_rate,
            pv_usd_kw=settings.photovoltaic.cost_usd_kw,
            battery_usd_kwh=settings.battery.cost_usd_kwh,
            inverter_usd_kw=settings.inverter.cost_usd_kw,
            generator_usd_kw=generator.cost_usd_kw,
            om_rates=(settings.photovoltaic.om_rate, settings.battery.om_rate,
                      settings.inverter.om_rate, generator.annual_om_rate()),
            lifetimes=(settings.photovoltaic.lifetime_years,
                       settings.battery.lifetime_years,
                       settings.inverter.lifetime_years,
                       generator.lifetime_years),
            conversion_usd_kw=coupling.cost_usd_kw(architecture),
            string_inverter_usd_kw=coupling.string_inverter_cost_usd_kw,
            conversion_om_rate=coupling.om_rate,
            conversion_lifetime_y=coupling.lifetime_years,
            fuel_usd_l=settings.economics.diesel_price_usd_l,
            voll_usd_kwh=settings.economics.value_of_lost_load_usd_kwh,
            **overrides)

    def string_inverter_annualised(self) -> float:
        """Annual cost of one kilowatt of string inverter, capital and maintenance.

        Computed here rather than memoised at module level, as it was. Keyed on nothing, the
        cache held the first project a process certified and served it to every project
        after -- two villages sized one after another, the second priced with the first
        one's converters.
        """
        return self.string_inverter_usd_kw * (
            config.crf(self.discount_rate, self.conversion_lifetime_y)
            + self.conversion_om_rate)

    def battery_annualised(self, capacity_kwh: float = 0.0,
                           annual_discharge_kwh: float = 0.0) -> float:
        """Annualised cost of one kilowatt-hour of storage, on the life that ends it.

        A pack cycled beyond its cycle life is replaced sooner than the calendar says, and
        charging it over the calendar life would understate it. Charging it over both --
        capital on the calendar, wear on the cycles -- is what this replaces, and that
        overstated it by more.
        """
        _, om_batt, _, _ = self.om_rates
        if self.cycles_replacement:
            # Replaced at its cycles, with no calendar ceiling (session 4 duodecies).
            return self.battery_usd_kwh * (self.battery_spec.annuity_factor(
                self.discount_rate, capacity_kwh, annual_discharge_kwh) + om_batt)
        life = self.lifetimes[1]
        if self.battery_spec is not None and capacity_kwh > 0 and annual_discharge_kwh > 0:
            life = self.battery_spec.effective_lifetime_years(capacity_kwh,
                                                              annual_discharge_kwh)
        return self.battery_usd_kwh * (config.crf(self.discount_rate, life) + om_batt)

    @property
    def cycles_replacement(self) -> bool:
        """Whether the pack is replaced at its cycles alone (``BatterySpec.replacement``)."""
        return (self.battery_spec is not None
                and getattr(self.battery_spec, "replacement", "") == "cycles")

    def battery_wear_cuts(self) -> tuple[tuple[float, float], ...]:
        """Linear minorants of the pack's capital annuity above its floor [$/kWh, $/kWh].

        The annuity of ``B`` kWh discharging ``D`` a year is ``C B crf(r, L)``, ``L`` the life
        its basis gives it: ``K B / D`` under replacement at the cycles, floored by
        ``annualised`` at ``C B r``; ``min(L_c, K B / D)`` under the shorter of the two,
        floored at the calendar's ``C B crf(r, L_c)`` (session 4 quattuordecies, part B3).
        Each pair ``(a, b)`` here bounds what lies above that floor, ``a B + b D``
        (``BatterySpec.annuity_cut_factors``), and a programme charges the greatest. Empty
        without the pack's specification, the calendar's floor alone being then charged.
        """
        if self.battery_spec is None:
            return ()
        price = self.battery_usd_kwh
        floor = price * self.battery_spec.minimum_annuity_factor(self.discount_rate)
        cuts = tuple((price * x - floor, price * y)
                     for x, y in self.battery_spec.annuity_cut_factors(self.discount_rate))
        return tuple((x, y) for x, y in cuts if not (abs(x) < 1e-12 and y == 0.0))

    def standing_wear_offset(self) -> float:
        """What the wear cuts are lowered by where a pack stands [$/yr].

        A standing batch is charged at its floor, ``standing_floor_factor``, in the standing
        plant's constant (``existing_annualised`` without a discharge), and its capacity is
        credited at the bank's floor. The cuts on the whole bank, as a new pack, bound it from
        below once lowered by the price of each batch times its floor less the as-new floor
        ``f(0) - r`` (``m - r``, ``m`` the bank's least factor), so that the relaxation's
        charge is the greater of the two minorants of part B3: the bank as a new pack less
        ``C r B_s``, and the added pack at its floor with each standing batch at its own.
        Zero under the cycles alone, where both floors are nil, and on bare ground.
        """
        plant = self.installed
        if plant is None or self.battery_spec is None or not plant.vintages("battery"):
            return 0.0
        rate = float(self.discount_rate)
        new_floor = self.battery_spec.minimum_annuity_factor(rate) - rate
        return float(sum(
            vintage.capacity * self.battery_usd_kwh
            * (self.battery_spec.standing_floor_factor(rate, plant.age_years(vintage))
               - new_floor)
            for vintage in plant.vintages("battery")))

    # ------------------------------------------------------------ the standing plant
    def _deferred(self, life: float, age_years: float) -> float:
        """Capital recovery factor of an asset whose replacement is deferred by its age.

        A kilowatt is recovered here at the factor of its own service life, and that is
        exactly the annuity of buying it now and replacing it for ever:
        ``crf(r, L) = r / (1 - (1+r)^-L)``. One already standing differs in a single
        respect, that its first replacement falls in ``L - a`` years rather than in ``L``,
        so its annuity is the same one discounted over that deferral. At ``a = L`` the two
        coincide, which is right: an asset at the end of its life has to be bought again,
        and being there is worth nothing. Past its life it is not charged *more* than a new
        one, hence the floor on the remaining years.
        """
        remaining = max(float(life) - float(age_years), 0.0)
        return config.crf(self.discount_rate, life) / (1.0 + self.discount_rate) ** remaining

    def existing_annualised(self, plant=None, bank_kwh: float | None = None,
                            bank_discharge_kwh: float | None = None
                            ) -> tuple[float, float, float, float, float]:
        """Annual cost of keeping what already stands, per technology [$/yr].

        In the order the capacities are counted in: array on the battery's bus, storage,
        hybrid inverter, generating set, array on the load's bus. Each vintage is charged
        separately, because neither reference village has a field or a pack of one age, and
        one age for the lot would defer the whole of it by the wrong interval.

        The storage is charged on what remains of its life
        (``BatterySpec.standing_annuity_factor``): under replacement at the cycles its
        remaining throughput (session 4 terdecies, part C), under the shorter of the two
        lives the first of its remaining calendar years and its remaining throughput (session
        4 quattuordecies, part B2). Both depend on what the plan makes the bank discharge:
        given the bank's capacity and annual discharge (``bank_kwh``, ``bank_discharge_kwh``)
        the charge is that one; without them it is the least any plan can give it, the
        floor every bound reads (``BatterySpec.standing_floor_factor``): its upkeep alone
        under the cycles, the calendar's deferral under the shorter of the two. The
        relaxation's wear cuts on the whole bank, lowered by ``standing_wear_offset``, carry
        it above that floor and keep it a minorant (section 12, sessions 4 terdecies and 4
        quattuordecies). Without the pack's specification, the calendar's deferral, as
        before session 4 terdecies.
        """
        plant = self.installed if plant is None else plant
        if plant is None:
            return (0.0, 0.0, 0.0, 0.0, 0.0)
        on_life = self.battery_spec is not None and bool(plant.vintages("battery"))
        om_pv, om_batt, om_inv, om_gen = self.om_rates
        life_pv, life_batt, life_inv, life_gen = self.lifetimes
        out = []
        for technology, unit_cost, life, om in (
                ("pv", self.pv_usd_kw, life_pv, om_pv),
                ("battery", self.battery_usd_kwh, life_batt, om_batt),
                ("inverter", self.inverter_usd_kw, life_inv, om_inv),
                ("generator", self.generator_usd_kw, life_gen, om_gen),
                ("pv_ac", self.pv_usd_kw, life_pv, om_pv)):
            total = 0.0
            for vintage in plant.vintages(technology):
                age = plant.age_years(vintage)
                if technology == "battery" and on_life:
                    factor = (self.battery_spec.standing_floor_factor(self.discount_rate, age)
                              if bank_discharge_kwh is None else
                              self.battery_spec.standing_annuity_factor(
                                  self.discount_rate, float(bank_kwh),
                                  float(bank_discharge_kwh), vintage.capacity, age,
                                  vintage.logged_discharge_kwh, vintage.logged_years))
                    total += vintage.capacity * unit_cost * (factor + om)
                    continue
                total += vintage.capacity * unit_cost * (self._deferred(life, age) + om)
                if technology == "pv":
                    total += vintage.capacity * self.conversion_usd_kw * (
                        self._deferred(self.conversion_lifetime_y, age)
                        + self.conversion_om_rate)
                elif technology == "pv_ac":
                    total += vintage.capacity * self.string_inverter_usd_kw * (
                        self._deferred(self.conversion_lifetime_y, age)
                        + self.conversion_om_rate)
            out.append(total)
        return tuple(out)

    @property
    def existing_plant_usd_yr(self) -> float:
        """What the standing plant costs a year, whatever the plan decides.

        A constant of the design, like the network and the connections: it shifts every
        cost by the same amount and leaves the ranking, and so the certificate, untouched.
        What moves the optimum is the floor the plant puts under the search, not this.

        Under replacement at the cycles a standing pack is charged here at its floor, its
        upkeep alone; what the plan's discharge adds to it is
        ``existing_plant_usd_yr_at``'s, which the certificate's cost of a design reads.
        """
        return float(sum(self.existing_annualised()))

    def existing_plant_usd_yr_at(self, bank_kwh: float, bank_discharge_kwh: float) -> float:
        """What the standing plant costs a year under one design's dispatch.

        Equal to ``existing_plant_usd_yr`` except for a pack standing under replacement at
        the cycles, which is charged on what remains of its throughput at the rate the
        design's bank discharges.
        """
        return float(sum(self.existing_annualised(bank_kwh=bank_kwh,
                                                  bank_discharge_kwh=bank_discharge_kwh)))

    def installed_capacity(self, technology: str) -> float:
        """Capacity of one technology already standing, in its own unit."""
        if self.installed is None:
            return 0.0
        return self.installed.capacity(technology)

    def added_capacity(self, capacities) -> tuple[float, float, float, float, float]:
        """What one design buys, over and above what is already there.

        Never negative. A design below the standing plant is not admissible -- the lattice
        puts its floor at what exists -- and clamping here keeps a cost finite rather than
        crediting the project for capacity it would have to remove.
        """
        return (max(capacities.pv_kw - self.installed_capacity("pv"), 0.0),
                max(capacities.battery_kwh - self.installed_capacity("battery"), 0.0),
                max(capacities.inverter_kw - self.installed_capacity("inverter"), 0.0),
                max(capacities.generator_kw - self.installed_capacity("generator"), 0.0),
                max(capacities.pv_ac_kw - self.installed_capacity("pv_ac"), 0.0))

    def annualised(self) -> tuple[float, float, float, float]:
        """Annualised cost of one unit of each capacity, capital plus maintenance.

        Each asset is recovered over its own service life, so that a short-lived one is
        charged for the replacements it requires. The photovoltaic coefficient carries the
        conversion equipment on top of the modules, that equipment being sized to the array.
        """
        om_pv, om_batt, om_inv, om_gen = self.om_rates
        life_pv, life_batt, life_inv, life_gen = self.lifetimes
        rate = self.discount_rate
        # Under replacement at the cycles the pack's coefficient here is the least any use
        # gives it, the discount rate: every floor on the capital stays a floor, and what
        # its use adds is charged by the dispatch (``battery_annualised``) or, in a
        # programme, by ``battery_wear_cuts``.
        battery_factor = (self.battery_spec.minimum_annuity_factor(rate)
                          if self.battery_spec is not None else config.crf(rate, life_batt))
        return (self.pv_usd_kw * (config.crf(rate, life_pv) + om_pv)
                + self.conversion_usd_kw * (config.crf(rate, self.conversion_lifetime_y)
                                            + self.conversion_om_rate),
                self.battery_usd_kwh * (battery_factor + om_batt),
                self.inverter_usd_kw * (config.crf(rate, life_inv) + om_inv),
                self.generator_usd_kw * (config.crf(rate, life_gen) + om_gen))


#: How a relaxation costs the fuel of the set it chooses. ``own``: each set on its own
#: minorant, its commitment scaled to its own rating. ``catalogue``: every set on the line
#: below the whole catalogue, the commitment scaled to the largest set, as every result
#: stored before session 4 decies was computed.
FUEL_LINES = ("own", "catalogue")


def check_fuel_line(fuel_line: str) -> str:
    if fuel_line not in FUEL_LINES:
        raise ValueError(f"fuel_line is 'own' or 'catalogue', not {fuel_line!r}")
    return fuel_line


@dataclass(frozen=True)
class SetLine:
    """One generating set's fuel line: ``F0 + F1 p`` below its consumption on its range."""

    rating_kw: float
    intercept_l_h: float
    slope_l_kwh: float
    min_load_fraction: float


def own_fuel_lines(generator: GeneratorModel,
                   ratings: tuple[float, ...]) -> tuple[SetLine, ...]:
    """Each rating's own minorant, from its catalogue entry.

    A rating the catalogue does not hold takes the supplied model's curve at that rating,
    which is the fallback ``catalogue_fuel_minorant`` makes for a box pinned off the
    catalogue.
    """
    from ..settings import default_settings

    specs = default_settings().generators
    out = []
    for rating in ratings:
        spec = next((s for s in specs if abs(s.rating_kw - float(rating)) <= 1e-9), None)
        unit = (generator if spec is None
                else GeneratorModel.from_spec(spec, generator.fuel_price_usd_l))
        intercept, slope = fuel_minorant(unit, float(rating))
        out.append(SetLine(rating_kw=float(rating), intercept_l_h=intercept,
                           slope_l_kwh=slope, min_load_fraction=unit.min_load_fraction))
    return tuple(out)


def catalogue_ratings_within(rating_range: tuple[float, float]) -> tuple[float, ...]:
    """The catalogue's ratings a box over the set's rating admits, in increasing order."""
    from ..settings import default_settings

    low, high = rating_range
    return tuple(sorted(float(s.rating_kw) for s in default_settings().generators
                        if low - 1e-9 <= s.rating_kw <= high + 1e-9))


def catalogue_fuel_minorant(generator: GeneratorModel,
                            rating_range: tuple[float, float]) -> tuple[float, float]:
    """A fuel line below every catalogue unit the box allows.

    Falls back to the supplied model when no catalogue unit falls inside the range, which
    is the degenerate case of a box pinned to a rating the project does not stock.
    """
    from ..settings import default_settings

    low, high = rating_range
    intercepts, slopes = [], []
    for spec in default_settings().generators:
        if not (low - 1e-9 <= spec.rating_kw <= high + 1e-9):
            continue
        unit = GeneratorModel.from_spec(spec, generator.fuel_price_usd_l)
        intercept, slope = fuel_minorant(unit, spec.rating_kw)
        intercepts.append(intercept)
        slopes.append(slope)
    if not intercepts:
        return fuel_minorant(generator, high if high > 0 else 1.0)
    return min(intercepts), min(slopes)


def fuel_minorant(generator: GeneratorModel, rating_kw: float) -> tuple[float, float]:
    """Linear fuel curve ``F0 + F1 p`` lying below the true consumption [L/h, L/kWh].

    On the operating range the true consumption is convex, so the affine minorant with the
    smallest maximum gap is the tangent parallel to the chord. Its intercept is the exact
    minimum of ``fuel(p) - slope x p`` over the range, found by numerical minimisation
    rather than by sampling: a minorant that holds only at the sampled points is not a
    minorant, and a fuel model above the truth could raise the bound above the optimum it
    is supposed to bound.
    """
    if rating_kw <= 0:
        return 0.0, 0.0
    from scipy.optimize import minimize_scalar

    lo = generator.min_load_fraction * rating_kw
    hi = rating_kw
    fuel_lo = float(generator.fuel_litres(lo, rating_kw))
    fuel_hi = float(generator.fuel_litres(hi, rating_kw))
    slope = (fuel_hi - fuel_lo) / (hi - lo)

    gap = lambda p: float(generator.fuel_litres(p, rating_kw)) - slope * p
    result = minimize_scalar(gap, bounds=(lo, hi), method="bounded",
                             options={"xatol": 1e-10})
    intercept = float(result.fun)
    return intercept, float(slope)


@dataclass
class LowerBound:
    """Value of the relaxation over a box, and the design that attains it.

    ``termination`` and ``mip_gap`` say whether the design is the relaxation's optimum
    over the box or where its solve stopped (section 14, point 39). ``parts`` holds the
    value term by term when it was asked for (``detail=True``).

    ``bound`` is what may prune: the solve's dual bound, the constant terms added. For a
    linear programme it is ``value``; where the relaxation chooses among several sets by a
    binary, or keeps its commitment integral, ``value`` is the incumbent and may lie up to
    the solver's tolerance above the relaxation's minimum, which ``bound`` never does.
    """

    value: float
    capacities: Capacities
    operating_cost: float
    capital_cost: float
    relaxed_commitment: bool
    status: str
    termination: str = ""
    mip_gap: float = float("nan")
    parts: dict | None = None
    bound: float | None = None

    def __post_init__(self) -> None:
        if self.bound is None:
            self.bound = self.value


def cost_optimal_dispatch(
    instance: SiteYear,
    box: CapacityBox,
    economics: Economics = Economics(),
    battery: BatteryModel = BatteryModel(),
    generator: GeneratorModel = GeneratorModel(),
    relax_commitment: bool = True,
    weights: np.ndarray | None = None,
    solver: str | None = None,
    terminal: str = "free",
    initial_soc_fraction: float | None = None,
    integer_units: tuple[float, float, float] | None = None,
    generator_ratings: tuple[float, ...] | None = None,
    threads: int | None = None,
    grid=None,
    coupling=None,
    detail: bool = False,
    fuel_ratings: tuple[float, float] | None = None,
    fuel_line: str = "own",
) -> LowerBound:
    """Minimise annualised total cost over the box and return the bound.

    ``fuel_line`` is how the set's fuel is costed (``FUEL_LINES``). Under ``"own"`` the
    relaxation chooses one of the sets the box admits by a binary (``generator_ratings``
    where the caller names them, as a search over a lattice does, the catalogue's ratings
    within the box's range otherwise), and only that set produces:
    on its own variables, at most its rating times its commitment, at least its minimum
    load times its rating times its commitment, its commitment at most its choice, its fuel
    on its own minorant. No coefficient is a big M: each is a rating, a minimum load or the
    bound of a binary. A box that admits no catalogue rating falls back to one line, the
    supplied model's at the box's largest rating.

    ``fuel_ratings``, under ``"catalogue"`` only, is the range of catalogue ratings whose
    shared minorant the relaxation burns at and whose largest rating scales the relaxed
    commitment; by default the box's own. A box pinned to one plant but costed with the
    whole catalogue's line reproduces, at that plant, the relaxation the certificates stored
    before session 4 decies minimised over the lattice. ``detail`` returns the value term by
    term.

    ``terminal`` governs the storage boundary condition, and the choice bears directly on
    whether the result is a valid bound. A *causal* controller ends the horizon wherever
    its decisions leave it, generally poorer than it started; requiring the relaxation to
    close its cycle would constrain it where the controller is not constrained, and the
    relaxation could then exceed the very quantity it is supposed to bound — which is
    observed, and worth up to fifteen per cent of the operating cost over a week. Leaving
    the terminal state ``"free"`` keeps every controller trajectory admissible and the bound
    valid. ``"cyclic"`` reproduces the representative-day closure of the formulation and is
    tighter, but is only comparable with a controller run under the same closure.
    """
    import linopy
    import xarray as xr

    if coupling is None:
        from ..settings import default_settings

        coupling = default_settings().coupling
    demand = instance.demand_kw
    n = demand.size
    weights = np.ones(n) if weights is None else np.asarray(weights, dtype=float)
    steps = np.arange(n)

    check_fuel_line(fuel_line)
    if fuel_line == "own" and fuel_ratings is not None:
        raise ValueError("fuel_ratings names the range a shared line is taken over; under "
                         "fuel_line 'own' each set burns on its own")
    # A box may span several catalogue ratings, and the relaxation is free to choose among
    # them. Its fuel model must lie below whichever it installs: taking the minorant of a
    # single unit and applying it to a design that installs another charges an efficiency
    # that was never bought -- a quarter of a litre per kilowatt-hour separates the ends of
    # this catalogue -- and the bound then stops bounding. Two ways keep it below: one line
    # below every set (``catalogue``), or each set on its own line once it is chosen
    # (``own``), which is the tighter and the one that relaxes the information alone.
    lines: tuple[SetLine, ...] | None = None
    if fuel_line == "own":
        # The sets the box holds. A search names them: its lattice may hold ratings the
        # catalogue's range would not give back, and a set charged that the box does not
        # hold stops the bound bounding.
        if generator_ratings:
            ratings_here = tuple(float(r) for r in generator_ratings)
        elif integer_units is not None:
            ratings_here = (float(box.generator_kw[1]),)
        else:
            ratings_here = catalogue_ratings_within(tuple(box.generator_kw))
        if ratings_here:
            lines = own_fuel_lines(generator, ratings_here)
    if lines is None:
        fuel_range = (tuple(box.generator_kw) if fuel_ratings is None
                      else tuple(fuel_ratings))
        big_m = fuel_range[1]
        fuel_0, fuel_1 = catalogue_fuel_minorant(generator, fuel_range)
    a_pv, a_batt, a_inv, a_gen = economics.annualised()
    a_pv_ac = a_pv + economics.string_inverter_annualised()

    m = linopy.Model()
    if integer_units is None:
        cap_pv = m.add_variables(lower=box.pv_kw[0], upper=box.pv_kw[1], name="cap_pv")
        cap_pv_ac = m.add_variables(lower=box.pv_ac_kw[0], upper=box.pv_ac_kw[1],
                                    name="cap_pv_ac")
        cap_batt = m.add_variables(lower=box.battery_kwh[0], upper=box.battery_kwh[1],
                                   name="cap_batt")
        cap_inv = m.add_variables(lower=box.inverter_kw[0], upper=box.inverter_kw[1],
                                  name="cap_inv")
        if lines is None:
            cap_gen = m.add_variables(lower=box.generator_kw[0], upper=box.generator_kw[1],
                                      name="cap_gen")
        else:
            # The set is one of the catalogue's, chosen by a binary; a box that admits a
            # single one holds it, and stays a linear programme.
            units = {"unit": np.arange(len(lines))}
            if len(lines) == 1:
                choose = m.add_variables(lower=1.0, upper=1.0, coords=units, name="choose")
            else:
                choose = m.add_variables(coords=units, binary=True, name="choose")
                m.add_constraints(choose.sum() == 1, name="one_generator")
            cap_gen = sum(line.rating_kw * choose.sel(unit=k)
                          for k, line in enumerate(lines))
    else:
        # Capacities restricted to the lattice itself. Declaring them integer and handing
        # the catalogue to the solver as a selection is the whole of the integer search:
        # relaxing and then rounding by hand is doing badly, and outside any guarantee,
        # what a mixed-integer solver does exactly — and it was returning designs a
        # hundred dollars a year worse than the true lattice optimum, enough to reverse
        # the sign of the very quantity this study exists to measure.
        pv_unit, batt_unit, inv_unit = integer_units
        n_pv = m.add_variables(lower=int(round(box.pv_kw[0] / pv_unit)),
                               upper=int(round(box.pv_kw[1] / pv_unit)),
                               integer=True, name="n_pv")
        n_batt = m.add_variables(lower=int(round(box.battery_kwh[0] / batt_unit)),
                                 upper=int(round(box.battery_kwh[1] / batt_unit)),
                                 integer=True, name="n_batt")
        n_inv = m.add_variables(lower=int(round(box.inverter_kw[0] / inv_unit)),
                                upper=int(round(box.inverter_kw[1] / inv_unit)),
                                integer=True, name="n_inv")
        n_pv_ac = m.add_variables(lower=int(round(box.pv_ac_kw[0] / pv_unit)),
                                  upper=int(round(box.pv_ac_kw[1] / pv_unit)),
                                  integer=True, name="n_pv_ac")
        cap_pv, cap_batt, cap_inv = n_pv * pv_unit, n_batt * batt_unit, n_inv * inv_unit
        cap_pv_ac = n_pv_ac * pv_unit
        ratings = tuple(generator_ratings or (box.generator_kw[1],))
        choose = m.add_variables(coords={"unit": np.arange(len(ratings))},
                                 binary=True, name="choose")
        m.add_constraints(choose.sum() == 1, name="one_generator")
        cap_gen = sum(float(r) * choose.sel(unit=k) for k, r in enumerate(ratings))

    coords = {"step": steps}
    as_series = lambda values: xr.DataArray(np.asarray(values, dtype=float),
                                            coords=coords, dims="step")
    p_gen = m.add_variables(lower=0.0, coords=coords, name="p_gen")
    p_ch = m.add_variables(lower=0.0, coords=coords, name="p_ch")
    p_dis = m.add_variables(lower=0.0, coords=coords, name="p_dis")
    curtail = m.add_variables(lower=0.0, coords=coords, name="curtail")
    # Within the customers' demand, or within it and the inverters' own draw where one is
    # declared (the constraint ``unserved_within_load`` below).
    own_constant = float(getattr(coupling, "inverter_draw_constant_kw", 0.0))
    own_draw = (float(getattr(coupling, "inverter_self_consumption_kw_per_kw", 0.0)) > 0.0
                or own_constant != 0.0)
    unserved = m.add_variables(lower=0.0, upper=np.inf if own_draw else demand,
                               coords=coords, name="unserved")
    # Each source is split by destination. The aggregated balance could not express which
    # flows cross the hybrid inverter, and that is precisely what the two architectures
    # disagree about: under direct-current coupling the array reaches the load through it
    # and the battery around it, under alternating-current coupling the reverse.
    pv_load = m.add_variables(lower=0.0, coords=coords, name="pv_load")
    pv_batt = m.add_variables(lower=0.0, coords=coords, name="pv_batt")
    ac_load = m.add_variables(lower=0.0, coords=coords, name="ac_load")
    ac_batt = m.add_variables(lower=0.0, coords=coords, name="ac_batt")
    ac_curtail = m.add_variables(lower=0.0, coords=coords, name="ac_curtail")
    gen_load = m.add_variables(lower=0.0, coords=coords, name="gen_load")
    gen_batt = m.add_variables(lower=0.0, coords=coords, name="gen_batt")
    soc = m.add_variables(lower=0.0, coords={"step": np.arange(n + 1)}, name="soc")
    # linopy refuses bounds on a binary variable, so the two modes are declared apart:
    # relaxed, the commitment is a continuous fraction of an hour; tight, it is integral.
    # Under the sets' own lines there is one commitment and one output per set.
    set_coords = (coords if lines is None
                  else {"unit": np.arange(len(lines)), "step": steps})
    if relax_commitment:
        commit = m.add_variables(lower=0.0, upper=1.0, coords=set_coords, name="commit")
    else:
        commit = m.add_variables(coords=set_coords, name="commit", binary=True)
    p_set = (None if lines is None
             else m.add_variables(lower=0.0, coords=set_coords, name="p_set"))

    yield_ = as_series(instance.specific_yield)
    # Every kilowatt the array produces goes to the load, to the battery, or nowhere.
    m.add_constraints(pv_load + pv_batt + curtail - yield_ * cap_pv == 0, name="pv_split")
    m.add_constraints(ac_load + ac_batt + ac_curtail - yield_ * cap_pv_ac == 0,
                      name="pv_ac_split")
    # The generator likewise; what it cannot place is burnt for nothing.
    gen_curtail = m.add_variables(lower=0.0, coords=coords, name="gen_curtail")
    m.add_constraints(gen_load + gen_batt + gen_curtail - p_gen == 0, name="gen_split")
    # The battery is charged from one or the other.
    m.add_constraints(p_ch - pv_batt - ac_batt - gen_batt == 0, name="charge_split")
    # What reaches the load.
    # The national grid, when the plant has one. It must be here and not only in the
    # simulation: the controller can import cheaply, so a relaxation that cannot would price
    # the plant above what the controller achieves and stop being a lower bound at all. It
    # did, once -- the anticipative optimum came out four thousand dollars a year above the
    # rule it is meant to minorise, and the reported price of the controller went negative.
    if grid is not None and grid.available is not None:
        live = np.asarray(grid.available, dtype=float)[:steps.size]
        room = (float(grid.capacity_kw) if grid.capacity_kw > 0
                else float(np.max(np.asarray(demand, dtype=float))) * 2.0)
        grid_load = m.add_variables(lower=0.0, upper=live * room, coords=coords,
                                    name="grid_load")
        grid_export = m.add_variables(lower=0.0, upper=live * room, coords=coords,
                                      name="grid_export")
        m.add_constraints(grid_export - curtail - ac_curtail <= 0, name="export_from_spill")
    else:
        grid_load = None
        grid_export = None

    load_sources = pv_load + ac_load + gen_load + p_dis + unserved
    if grid_load is not None:
        load_sources = load_sources + grid_load
    # The battery inverters' own consumption, where the project declares one: the same
    # constant draw the simulation covers, linear in the inverter's rating, so a strategy's
    # trajectory stays a point of the relaxation (session 4 terdecies, part F). What the
    # strategy leaves unserved may then include that draw, and so may the relaxation.
    # A standing inverter of another make carries its own value, the constant part of the
    # draw (``CouplingSpec.inverter_draw_constant_kw``, session 4 quattuordecies, part C).
    own_rate = float(getattr(coupling, "inverter_self_consumption_kw_per_kw", 0.0))
    if own_draw:
        m.add_constraints(load_sources - own_rate * cap_inv
                          == as_series(np.asarray(demand, dtype=float) + own_constant),
                          name="balance")
        m.add_constraints(unserved - own_rate * cap_inv
                          <= as_series(np.asarray(demand, dtype=float) + own_constant),
                          name="unserved_within_load")
    else:
        m.add_constraints(load_sources == as_series(demand), name="balance")

    # A required service level binds both oracles or neither. Imposed on the controller
    # alone -- which is where it first went -- it raised the cost of the rule without
    # raising the cost of perfect anticipation, and the difference between them, which this
    # work reports as the price of the controller, silently absorbed the price of a
    # contractual requirement instead. On the reference instance that was one point in three
    # of a gap of eight.
    if economics.min_service_fraction is not None:
        total_demand = float(np.asarray(demand, dtype=float).sum())
        allowance = (1.0 - economics.min_service_fraction) * total_demand
        m.add_constraints(unserved.sum() <= allowance, name="service_floor")

    # generator
    if lines is None:
        m.add_constraints(p_gen - cap_gen <= 0, name="gen_rating")
        m.add_constraints(p_gen - big_m * commit <= 0, name="gen_commit")
        m.add_constraints(
            p_gen - generator.min_load_fraction * cap_gen + big_m * (1 - commit) >= 0,
            name="gen_min_load")
    else:
        # The hull of each set's states, off or on between its minimum load and its
        # rating: what the controller does in any hour lies in it, at its own commitment
        # of 0 or 1, and costs no more on the set's line than on its curve.
        rating = xr.DataArray([line.rating_kw for line in lines], dims="unit",
                              coords={"unit": np.arange(len(lines))})
        floor = xr.DataArray([line.min_load_fraction * line.rating_kw for line in lines],
                             dims="unit", coords={"unit": np.arange(len(lines))})
        m.add_constraints(p_set - rating * commit <= 0, name="gen_rating")
        m.add_constraints(p_set - floor * commit >= 0, name="gen_min_load")
        if len(lines) > 1:
            m.add_constraints(commit - choose <= 0, name="gen_commit")
        m.add_constraints(p_gen - p_set.sum("unit") == 0, name="gen_sets")

    # storage
    retention = as_series(1.0 - np.clip(instance.self_discharge, 0.0, 1.0))
    # The recursion couples consecutive steps, so both ends are re-indexed onto a common
    # axis before being combined; linopy aligns expressions by coordinate.
    soc_next = soc.isel(step=slice(1, None)).assign_coords(step=steps)
    soc_prev = soc.isel(step=slice(0, n)).assign_coords(step=steps)
    # Array energy stored across the alternating bus is converted twice; generator energy
    # is rectified once whichever bus it crosses. The two charging streams therefore do not
    # share an efficiency, and the relaxation must apply the same penalty as the controller
    # or it would minorise a plant with better storage than the one being certified.
    eta_ac = battery.charge_efficiency * coupling.ac_double_conversion_efficiency
    m.add_constraints(
        soc_next - retention * soc_prev
        - battery.charge_efficiency * (pv_batt + gen_batt) - eta_ac * ac_batt
        + (1.0 / battery.discharge_efficiency) * p_dis == 0,
        name="soc_dynamics")
    if terminal == "cyclic":
        m.add_constraints(soc.isel(step=0) - soc.isel(step=n) == 0, name="soc_cyclic")
    elif terminal != "free":
        raise ValueError(f"terminal must be 'free' or 'cyclic', not {terminal!r}")
    if initial_soc_fraction is not None:
        m.add_constraints(
            soc.isel(step=0) - initial_soc_fraction * battery.soc_max * cap_batt == 0,
            name="soc_initial")
    ceiling = xr.DataArray(
        battery.soc_max * np.concatenate([instance.usable_fraction,
                                          instance.usable_fraction[-1:]]),
        coords={"step": np.arange(n + 1)}, dims="step")
    m.add_constraints(soc - ceiling * cap_batt <= 0, name="soc_upper")
    m.add_constraints(soc - battery.soc_min * cap_batt >= 0, name="soc_lower")
    # The hybrid inverter carries what the field on the battery's bus sends the load, every
    # discharge, and everything rectified into storage from the load's bus. A field on the
    # load's bus reaches that load without crossing it.
    m.add_constraints(pv_load + p_dis + gen_batt + ac_batt - cap_inv <= 0,
                      name="inverter_rating")
    # Each part of the array is limited by its own converter, and for different reasons: the
    # trackers integrated in the hybrid inverter accept a bounded field per unit of rating,
    # and a field on the load's bus must be absorbable by the battery inverter the instant
    # the load falls away. Neither part is enlarged without buying the conversion it needs.
    m.add_constraints(cap_pv - coupling.dc_ac_ratio_max * cap_inv <= 0,
                      name="array_ratio_dc")
    m.add_constraints(cap_pv_ac - coupling.ac_ratio_max * cap_inv <= 0,
                      name="array_ratio_ac")
    if box.pv_total_kw is not None:
        low, high = box.pv_total_kw
        m.add_constraints(cap_pv + cap_pv_ac - high <= 0, name="field_upper")
        m.add_constraints(cap_pv + cap_pv_ac - low >= 0, name="field_lower")
    m.add_constraints(p_ch - battery.c_rate * cap_batt <= 0, name="charge_rate")
    m.add_constraints(p_dis - battery.c_rate * cap_batt <= 0, name="discharge_rate")

    w = as_series(weights)
    if lines is None:
        fuel = ((w * (economics.fuel_usd_l * fuel_1) * p_gen).sum()
                + (w * (economics.fuel_usd_l * fuel_0) * commit).sum())
    else:
        unit_coords = {"unit": np.arange(len(lines))}
        slope = xr.DataArray([economics.fuel_usd_l * line.slope_l_kwh for line in lines],
                             dims="unit", coords=unit_coords)
        intercept = xr.DataArray([economics.fuel_usd_l * line.intercept_l_h
                                  for line in lines], dims="unit", coords=unit_coords)
        fuel = (w * slope * p_set).sum() + (w * intercept * commit).sum()
    operating = (
        fuel
        + (w * economics.voll_usd_kwh * unserved).sum()
        + ((w * economics.grid_import_usd_kwh * grid_load).sum()
           - (w * economics.grid_export_usd_kwh * grid_export).sum()
           if grid_load is not None else 0.0)
    )
    # No throughput charge on the battery. Its cost is its capital, recovered over the life
    # that ends it, and charging its wear here as well paid for the same pack twice. Under
    # replacement at the shorter of the calendar and the cycles, the capital below recovers
    # it over the calendar life, the longest it can have and therefore the cheapest: a
    # relaxation, which is what a lower bound must be. Under replacement at the cycles there
    # is no longest life, and the wear cuts below take its place.
    #
    # A field on the battery's bus buys only its modules, the conversion coming with the
    # hybrid inverter; a field on the load's bus buys its string inverters as well.
    capital = (a_pv * cap_pv + a_pv_ac * cap_pv_ac + a_batt * cap_batt
               + a_inv * cap_inv + a_gen * cap_gen)
    # The set's upkeep per hour it runs, on the commitment. Whatever a strategy does in an
    # hour -- run whole, or ``tau`` of it at a power between its minimum load and its rating
    # -- lies in the hull at a commitment of ``tau``, so this charges no more than the
    # strategy's running time does, and the relaxation stays below it.
    if economics.generator_maintenance_usd_h:
        operating = operating + (w * economics.generator_maintenance_usd_h * commit).sum()
        # Serviced at the first of its hours and a year, the set is charged for at least the
        # year's floor of hours: ``rate x max(floor, hours)``, convex in the hours (the
        # greater of two affine functions) and represented exactly by its epigraph. At a
        # strategy's trajectory the relaxed commitment is the strategy's running time, so
        # the relaxation charges what the strategy is charged, and less wherever it runs
        # less; a set is always installed here, the catalogue holding no plant without one
        # (session 4 terdecies, part D).
        if economics.generator_maintenance_floor_h:
            # In the weighted hours the rest of the objective is counted in: the year's
            # floor, pro rata to what the weights stand for.
            shortfall = m.add_variables(lower=0.0, name="upkeep_floor_shortfall")
            m.add_constraints(shortfall + (w * commit).sum()
                              >= economics.generator_maintenance_floor_h
                              * float(np.sum(weights)) / 8760.0,
                              name="upkeep_floor")
            operating = operating + economics.generator_maintenance_usd_h * shortfall
    # The pack's annuity rises with what it delivers once its cycles end it before its
    # calendar does, or always when it is replaced at its cycles alone. ``annualised``
    # charges its floor, the calendar's annuity or the discount rate; above it the greatest
    # of the tangents of the convex annuity, each linear in the capacity and the annual
    # discharge, all of them below it (``Economics.battery_wear_cuts``). At a strategy's
    # trajectory the discharge is the strategy's, so the relaxation charges no more than the
    # strategy does. Where a pack stands each cut is lowered by ``standing_wear_offset``,
    # its batches being charged at their own floor in the constant (part B3).
    wear_cuts = economics.battery_wear_cuts()
    if wear_cuts:
        wear = m.add_variables(lower=0.0, name="battery_wear")
        discharged = (w * p_dis).sum()
        offset = economics.standing_wear_offset()
        for k, (per_kwh, per_discharged) in enumerate(wear_cuts):
            if per_kwh == 0.0 and per_discharged == 0.0:
                continue
            m.add_constraints(wear - per_kwh * cap_batt - per_discharged * discharged
                              >= -offset, name=f"battery_wear_{k}")
        capital = capital + wear
    # The connection and the balance of plant are the same amount for every design, so they
    # move the bound and the rule oracle by exactly as much and leave the ranking alone.
    # Leaving them out of the bound alone does not make it invalid -- a smaller number is
    # still a lower bound -- but it makes it loose by their whole size, and a loose bound
    # prunes nothing. With them the gap is the price of the controller; without them it was
    # the price of the controller plus the network.
    # Added to the solved value rather than to the model: a constant term shifts no
    # optimum, and linopy declines to carry one.
    #
    # The plant already standing enters here for the same reason, and it is exactly a
    # constant. Every admissible design carries at least what exists -- the lattice puts
    # its floor there -- so ``cap - installed`` is the capacity actually bought and the
    # credit below is the difference between charging the whole and charging the
    # extension. What the standing plant still owes, its upkeep and the replacement its
    # remaining life defers, is added in its place. Were the floor not the standing plant
    # this credit would over-pay a design below it, which is why the floor and this term
    # belong to one change.
    credit = (a_pv * economics.installed_capacity("pv")
              + a_pv_ac * economics.installed_capacity("pv_ac")
              + a_batt * economics.installed_capacity("battery")
              + a_inv * economics.installed_capacity("inverter")
              + a_gen * economics.installed_capacity("generator"))
    constant = (economics.grid_connection_usd_yr + economics.infrastructure_usd_yr
                + economics.existing_plant_usd_yr - credit)
    m.add_objective(operating + capital)

    # The bound is solved thousands of times; its progress bars would drown every other
    # line of output, and each solver silences itself under a different name.
    if solver is None:
        from ..settings import default_settings
        solver = default_settings().solver.name
    quiet = {"highs": {"output_flag": False}, "gurobi": {"OutputFlag": 0}}
    options = dict(quiet.get(solver, {}))
    if threads is not None:
        # Several bounds solved at once must each keep to one thread, or sixteen solvers
        # each claiming every core spend their time contending rather than solving.
        options[{"gurobi": "Threads"}.get(solver, "threads")] = int(threads)
    if solver == "gurobi":
        # Gurobi prints its licence banner when the environment starts, before any model
        # option can apply; the global default has to be set first.
        import gurobipy
        gurobipy.setParam("OutputFlag", 0)
    m.solve(solver_name=solver, progress=False, **options)
    status = str(m.status)
    termination = getattr(m.termination_condition, "value", m.termination_condition)
    termination = str(termination) if termination else ""

    if "ok" not in status:
        # A box holding no buildable design — every array in it exceeding what its
        # converter admits — has no feasible point and therefore an infinite bound, which
        # is exactly what the search needs in order to discard it. Raising here instead
        # would abort a certification over one empty corner of the lattice.
        return LowerBound(value=float("inf"),
                          capacities=Capacities(pv_kw=box.pv_kw[0],
                                                battery_kwh=box.battery_kwh[0],
                                                inverter_kw=box.inverter_kw[0],
                                                generator_kw=box.generator_kw[0],
                                                pv_ac_kw=box.pv_ac_kw[0],
                                                architecture=box.architecture),
                          operating_cost=float("inf"), capital_cost=float("inf"),
                          relaxed_commitment=relax_commitment, status=status,
                          termination=termination)

    picked = (np.asarray(m.variables["choose"].solution, dtype=float)
              if "choose" in m.variables else None)
    if integer_units is None:
        resolved_ac = float(m.variables["cap_pv_ac"].solution)
        resolved = (float(m.variables["cap_pv"].solution),
                    float(m.variables["cap_batt"].solution),
                    float(m.variables["cap_inv"].solution),
                    (float(m.variables["cap_gen"].solution) if lines is None
                     else float(sum(line.rating_kw * round(float(x))
                                    for line, x in zip(lines, picked)))))
    else:
        pv_unit, batt_unit, inv_unit = integer_units
        resolved_ac = round(float(m.variables["n_pv_ac"].solution)) * pv_unit
        resolved = (round(float(m.variables["n_pv"].solution)) * pv_unit,
                    round(float(m.variables["n_batt"].solution)) * batt_unit,
                    round(float(m.variables["n_inv"].solution)) * inv_unit,
                    float(sum(r * w for r, w in zip(ratings, picked))))
    solution = Capacities(
        pv_kw=resolved[0],
        battery_kwh=resolved[1],
        inverter_kw=resolved[2],
        generator_kw=resolved[3],
        pv_ac_kw=resolved_ac,
        architecture=box.architecture,
    )
    capital_value = (a_pv * solution.pv_kw + a_pv_ac * solution.pv_ac_kw
                     + a_batt * solution.battery_kwh
                     + a_inv * solution.inverter_kw + a_gen * solution.generator_kw)
    if wear_cuts:
        capital_value += float(m.variables["battery_wear"].solution)
    objective = float(m.objective.value)
    total = objective + constant
    gap = float("nan")
    bound = total
    if (integer_units is not None or not relax_commitment
            or (lines is not None and len(lines) > 1)):
        from ..solve.driver import _dual_bound

        dual = _dual_bound(m)
        if np.isfinite(dual) and objective != 0.0:
            gap = abs(objective - dual) / abs(objective)
        # What may prune is the dual bound, which never exceeds the relaxation's minimum.
        bound = min(total, dual + constant) if np.isfinite(dual) else float("-inf")
    parts = None
    if detail:
        def weighted(name: str) -> float:
            return float((w * m.variables[name].solution).sum())

        generator_kwh = weighted("p_gen")
        if lines is None:
            litres = fuel_1 * generator_kwh + fuel_0 * weighted("commit")
            line_used = {"intercept_l_h": fuel_0, "slope_l_kwh": fuel_1,
                         "commitment_scale_kw": big_m, "per_set": False}
        else:
            produced = (w * m.variables["p_set"].solution).sum("step").values
            committed = (w * m.variables["commit"].solution).sum("step").values
            litres = float(sum(line.slope_l_kwh * kwh + line.intercept_l_h * hours
                               for line, kwh, hours in zip(lines, produced, committed)))
            chosen = lines[int(np.argmax(picked))]
            line_used = {"intercept_l_h": chosen.intercept_l_h,
                         "slope_l_kwh": chosen.slope_l_kwh,
                         "commitment_scale_kw": chosen.rating_kw, "per_set": True}
        unserved_kwh = weighted("unserved")
        grid_usd = (economics.grid_import_usd_kwh * weighted("grid_load")
                    - economics.grid_export_usd_kwh * weighted("grid_export")
                    if grid_load is not None else 0.0)
        parts = {
            "capital_usd_yr": {
                "pv_battery_bus": a_pv * solution.pv_kw,
                "pv_load_bus": a_pv_ac * solution.pv_ac_kw,
                "battery": a_batt * solution.battery_kwh,
                "inverter": a_inv * solution.inverter_kw,
                "generator": a_gen * solution.generator_kw,
                "standing_and_fixed": constant},
            "generator_kwh": generator_kwh,
            "fuel_litres": litres,
            "fuel_usd": economics.fuel_usd_l * litres,
            "fuel_line": line_used,
            "unserved_kwh": unserved_kwh,
            "unserved_usd": economics.voll_usd_kwh * unserved_kwh,
            "grid_usd": grid_usd,
            "discharge_kwh": weighted("p_dis"),
            "battery_wear_usd": (float(m.variables["battery_wear"].solution)
                                 if wear_cuts else 0.0),
            "maintenance_usd": (economics.generator_maintenance_usd_h
                                * (float((w * m.variables["commit"].solution).sum())
                                   + (float(m.variables["upkeep_floor_shortfall"].solution)
                                      if "upkeep_floor_shortfall" in m.variables
                                      else 0.0))),
            "committed_hours": float((w * m.variables["commit"].solution).sum()),
        }
    return LowerBound(value=total, capacities=solution,
                      operating_cost=total - capital_value - constant,
                      capital_cost=capital_value + constant,
                      relaxed_commitment=relax_commitment, status=status,
                      termination=termination, mip_gap=gap, parts=parts,
                      bound=bound)
