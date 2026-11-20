"""A first-stage bound that knows the controller: the nodal relaxation, node by node.

The bound the first-stage search has used is the deterministic-equivalent programme with
the root confined to a box: an information relaxation, which minorises the controller's
cost of every plan in the box, but by the price of the controller -- the very gap the
search cannot close by branching. This module builds the other bound the literature offers
for a scenario tree, the nodal relaxation (Rosa and Ruszczynski, 1996; Dentcheva and
Romisch, 2004; Singh et al., 2009) with zero multipliers, whose subproblems are costed by
the controller itself.

The tree's objective under the controller is a weighted sum of node terms,

    Z(plan) = sum over operating nodes n of  w_n f_n(x_n),   w_n = pi_n delta_n Delta_n,

where f_n is exactly what ``tree_oracle.simulate_node`` charges: the annuity of the plant
held, at the node's prices, plus the controller's fuel and unserved energy over the node's
whole operating year. Nothing else links the nodes: the pack starts every node's year
afresh, wear is recovered in the capital term, and the only coupling is that capacity never
falls along a path. Relaxing that coupling below the root, and keeping only that every node
holds at least the box's lower corner l, gives for every plan whose root lies in a box B

    Z(plan) >= min over x in B of  sum over r in S0 of w_r f_r(x)
              + sum over the other operating nodes n of  w_n m_n(l),
    m_n(l)   =  min over x >= l of f_n(x),

S0 being the operating nodes that hold the root's plant. Each m_n(l) is the optimum of one
year under the controller, with a floor, which is what the certificate of one year computes.

Three conditions make the sum a bound, and each is enforced here rather than assumed:

    exactness   f_n is ``simulate_node``'s cost, through that function, at the node's year and
                prices: the term of the tree's objective, not an approximation of it;
    certified   every term is a certified minimum or a certified lower bound, never the
                best plant found: a plant not simulated is charged its capital plus an
                operating floor that no dispatch can beat, and the threshold under which
                plants are simulated bounds everything above it;
    no state    nothing but capacity passes from a node to its children, which the oracle
                guarantees by simulating each node's year on its own.

One further condition is inherited from the certificate of one year and stated, not proven:
the split of the field between the two buses. The certificate's lattice fills the battery's
bus up to what its converter admits and puts the rest on the load's bus, a rule validated
against the undivided search rather than derived. The node terms here are computed on the
same lattice, so the bound holds for every plan if that rule holds at every node; the test
of the rule is reported beside the bound.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

import numpy as np

from ..settings import ProjectSettings, default_settings
from ..tree.tree_model import ScenarioTree
from .simulator import BatteryModel, Capacities, Controller, GeneratorModel


# ----------------------------------------------------------------- the node's own floor
def night_energies(demand: np.ndarray, pv_unit: np.ndarray) -> np.ndarray:
    """Energy demanded over each maximal run of hours in which the array produces nothing.

    The year is read as a ring, as the controller's own reserve is: the last night of the
    year and the first are one run. In such a run the load is met by the pack, by the set,
    or not at all.
    """
    dark = np.asarray(pv_unit, dtype=float) <= 0.0
    demand = np.asarray(demand, dtype=float)
    if dark.all():
        return np.array([demand.sum()])
    # Rotate so that the ring starts at a lit hour, then sum each dark run.
    start = int(np.argmax(~dark))
    dark, demand = np.roll(dark, -start), np.roll(demand, -start)
    edges = np.flatnonzero(np.diff(np.concatenate([[0], dark.astype(int), [0]])))
    return np.array([demand[a:b].sum() for a, b in zip(edges[::2], edges[1::2])])


def fuel_slope(spec, fuel_price: float) -> float:
    """Litres per kilowatt-hour no output of this set can beat.

    The tangent parallel to the chord lies below the consumption on the operating range and
    meets the axis above zero, so every hour on burns at least this slope times its output.
    Checked against the curve itself down to a hundredth of the rating, the region a
    minimum-load rule keeps the set out of, rather than trusted.
    """
    from .lower_bound import fuel_minorant

    model = GeneratorModel.from_spec(spec, fuel_price)
    intercept, slope = fuel_minorant(model, spec.rating_kw)
    outputs = np.linspace(0.01, 1.0, 400) * spec.rating_kw
    per_kwh = np.asarray(model.fuel_litres(outputs, spec.rating_kw), dtype=float) / outputs
    return float(min(slope, per_kwh.min())) if intercept >= 0.0 else float(per_kwh.min())


@dataclass
class NodeYear:
    """What a node's year needs for its floor and its simulations."""

    node: int
    weight: float
    demand_kwh: float
    yield_kwh_per_kw: float
    nights_kwh: np.ndarray
    #: Annual cost of one unit of each capacity at the node's prices, in the order
    #: ``annualised_unit_costs`` returns them: pv, battery, inverter, set, pv on the load bus.
    annuities: tuple[float, float, float, float, float]
    #: Dollars per kilowatt-hour the set cannot beat, one per rating of the catalogue.
    fuel_usd_kwh: dict[float, float]


def node_year(tree: ScenarioTree, node: int, settings: ProjectSettings,
              architecture: str) -> NodeYear:
    from ..model.economics import annualised_unit_costs

    data = tree.node_data[node]
    if getattr(data, "grid_connected", False):
        raise NotImplementedError("a node on the grid can export, so its operating cost may "
                                  "be negative and the capital is no longer a floor")
    costs = data.costs
    return NodeYear(
        node=node, weight=tree.prob[node] * tree.disc[node] * tree.n_years[node],
        demand_kwh=float(np.sum(data.demand)),
        yield_kwh_per_kw=float(np.sum(data.pv_unit)),
        nights_kwh=night_energies(data.demand, data.pv_unit),
        annuities=tuple(float(a) for a in annualised_unit_costs(costs, architecture,
                                                                settings)),
        fuel_usd_kwh={float(g.rating_kw): min(float(costs["fuel_price"])
                                              * fuel_slope(g, float(costs["fuel_price"])),
                                              settings.economics.value_of_lost_load_usd_kwh)
                      for g in settings.generators})


# ----------------------------------------------------------------- the grid of plants
@dataclass(frozen=True)
class Units:
    """The module sizes and the catalogue the grid is counted in."""

    pv_kw: float
    batt_kwh: float
    inv_kw: float
    ratings: tuple[float, ...]
    ratio_dc: float
    ratio_ac: float

    @classmethod
    def of(cls, settings: ProjectSettings) -> "Units":
        return cls(pv_kw=settings.photovoltaic.unit_kw, batt_kwh=settings.battery.unit_kwh,
                   inv_kw=settings.inverter.unit_kw,
                   ratings=tuple(sorted(float(g.rating_kw) for g in settings.generators)),
                   ratio_dc=settings.coupling.dc_ac_ratio_max,
                   ratio_ac=settings.coupling.ac_ratio_max)


def split_field(field_kw: np.ndarray, inverter_kw: np.ndarray, units: Units):
    """The certificate's split: the battery's bus filled to what its converter admits."""
    dc = np.minimum(field_kw, units.ratio_dc * inverter_kw)
    return dc, field_kw - dc


def floor_and_capital(year: NodeYear, t, b, i, g, units: Units, battery: BatteryModel):
    """Capital and the operating floor of every plant ``(t, b, i, g)``, in dollars a year.

    Capital as ``simulate_node`` charges it. The floor is what the set and the lost load
    must at least cost: every dark run's demand beyond what the pack can deliver from full
    to empty, and the year's demand beyond what the array can produce at all, each at the
    cheapest the installed set can generate a kilowatt-hour or the value of lost load,
    whichever is less. The larger of the two is taken; both bound the same energy.
    """
    a_pv, a_batt, a_inv, a_gen, a_pv_ac = year.annuities
    field = t * units.pv_kw
    inverter = i * units.inv_kw
    dc, ac = split_field(field, inverter, units)
    ratings = np.asarray(units.ratings)[g]
    capital = (a_pv * dc + a_pv_ac * ac + a_batt * b * units.batt_kwh
               + a_inv * inverter + a_gen * ratings)
    # The dark-run floor depends on the storage alone, so it is computed once per size of
    # pack and read back, rather than over every plant and every night of the year.
    sizes, which = np.unique(np.atleast_1d(np.asarray(b)), return_inverse=True)
    reach = battery.discharge_efficiency * (battery.soc_max - battery.soc_min) \
        * sizes * units.batt_kwh
    per_size = np.array([np.maximum(year.nights_kwh - r, 0.0).sum() for r in reach])
    nights = per_size[np.asarray(which).ravel()].reshape(np.shape(b)) if np.ndim(b) \
        else float(per_size[0])
    energy = np.maximum(year.demand_kwh - field * year.yield_kwh_per_kw, 0.0)
    price = np.array([year.fuel_usd_kwh[r] for r in units.ratings])[g]
    return capital, price * np.maximum(nights, energy)


def candidate_plants(year: NodeYear, threshold: float, units: Units,
                     battery: BatteryModel) -> tuple[np.ndarray, np.ndarray]:
    """Every admissible plant whose capital and floor together stay under ``threshold``.

    Returned as integer coordinates ``(t, b, i, g)`` -- modules of field, of storage, of
    conversion, and the rating's index -- with their floors. Any plant not returned costs
    at least the threshold, inside the grid by its floor and outside it by its capital
    alone: the grid's ceilings are where one more unit of a quantity, the cheapest plant
    holding it, already costs the threshold.
    """
    a_pv, a_batt, a_inv, a_gen, a_pv_ac = year.annuities
    least_set = a_gen * min(units.ratings)
    room = max(threshold - least_set, 0.0)
    per_module = units.pv_kw * (min(a_pv, a_pv_ac)
                                + a_inv / (units.ratio_dc + units.ratio_ac))
    t_max = int(room / per_module) + 1
    b_max = int(room / (a_batt * units.batt_kwh)) + 1
    i_max = int(room / (a_inv * units.inv_kw)) + 1
    coords, floors = [], []
    t = np.arange(t_max + 1)
    for g in range(len(units.ratings)):
        for i in range(i_max + 1):
            admitted = t[t * units.pv_kw <= (units.ratio_dc + units.ratio_ac)
                         * i * units.inv_kw + 1e-9]
            if admitted.size == 0:
                continue
            tt, bb = np.meshgrid(admitted, np.arange(b_max + 1), indexing="ij")
            tt, bb = tt.ravel(), bb.ravel()
            capital, floor = floor_and_capital(year, tt, bb, np.full_like(tt, i),
                                               np.full_like(tt, g), units, battery)
            keep = capital + floor < threshold
            if keep.any():
                coords.append(np.stack([tt[keep], bb[keep], np.full(keep.sum(), i),
                                        np.full(keep.sum(), g)], axis=1))
                floors.append((capital + floor)[keep])
    if not coords:
        return np.zeros((0, 4), dtype=np.int32), np.zeros(0)
    return np.concatenate(coords).astype(np.int32), np.concatenate(floors)


# ----------------------------------------------------------------- simulation
_WORKER: dict = {}


def _init_worker(years: dict, settings: ProjectSettings, architecture: str) -> None:
    _WORKER.update(years=years, settings=settings, architecture=architecture,
                   units=Units.of(settings),
                   controller=Controller(
                       reserve_multiplier=settings.controller.reserve_multiplier,
                       lookahead_hours=settings.controller.lookahead_hours,
                       generator_setpoint=settings.controller.generator_setpoint))


def _plant(t: int, b: int, i: int, g: int, units: Units, architecture: str) -> Capacities:
    field = t * units.pv_kw
    inverter = i * units.inv_kw
    dc = min(field, units.ratio_dc * inverter)
    return Capacities(pv_kw=dc, battery_kwh=b * units.batt_kwh, inverter_kw=inverter,
                      generator_kw=units.ratings[g], pv_ac_kw=field - dc,
                      architecture=architecture)


def node_cost(node_data, plant: Capacities, settings: ProjectSettings, architecture: str,
              controller: Controller) -> float:
    """The node's term of the tree's objective at one plant, through the tree's own oracle."""
    from .tree_oracle import simulate_node

    year = {"demand": node_data.demand, "yield": node_data.pv_unit,
            "t_amb": node_data.t_amb,
            "grid_connected": getattr(node_data, "grid_connected", False)}
    return simulate_node(plant, year, node_data.costs, settings, architecture,
                         controller).annual_cost_usd


def _simulate_chunk(task) -> np.ndarray:
    node, coords = task
    data = _WORKER["years"][node]
    units, architecture = _WORKER["units"], _WORKER["architecture"]
    return np.array([node_cost(data, _plant(*row, units, architecture), _WORKER["settings"],
                               architecture, _WORKER["controller"])
                     for row in coords.tolist()])


# ----------------------------------------------------------------- the bound
@dataclass
class NodeTerm:
    """One node's simulated plants, enough to answer ``min over x >= l of f_n(x)``."""

    node: int
    weight: float
    threshold: float
    coords: np.ndarray            # (k, 4) int: field, storage, conversion, rating index
    values: np.ndarray            # (k,) the controller's cost at each, $/yr
    order: np.ndarray = field(init=False)

    def __post_init__(self) -> None:
        self.order = np.argsort(self.values, kind="stable")
        self.coords = self.coords[self.order]
        self.values = self.values[self.order]

    def least_above(self, floor: tuple[int, int, int, int]) -> float:
        """The least cost of a plant holding at least ``floor``, or the threshold.

        The threshold is a floor on every plant that was not simulated, so the value is a
        certified lower bound, and the certified minimum when it is below the threshold.
        """
        if self.values.size == 0:
            return self.threshold
        dominates = np.all(self.coords >= np.asarray(floor, dtype=np.int32), axis=1)
        hit = np.argmax(dominates)
        if not dominates[hit]:
            return self.threshold
        return float(min(self.values[hit], self.threshold))


@dataclass
class RootTerm:
    """The nodes that hold the root's plant, costed together at each plant of the grid."""

    nodes: tuple[int, ...]
    weights: tuple[float, ...]
    thresholds: tuple[float, ...]
    coords: np.ndarray            # (k, 4)
    values: np.ndarray            # (k,) weighted sum of their costs

    @property
    def ceiling(self) -> float:
        """What any plant outside the simulated set costs them at least, weighted."""
        return float(sum(w * t for w, t in zip(self.weights, self.thresholds)))

    def least_within(self, low: tuple[int, int, int], high: tuple[int, int, int],
                     ratings: tuple[int, ...]) -> float:
        """The least weighted cost over the box ``low <= (t, b, i) <= high``, set in ``ratings``."""
        if self.values.size == 0:
            return self.ceiling
        c = self.coords
        inside = ((c[:, 0] >= low[0]) & (c[:, 0] <= high[0])
                  & (c[:, 1] >= low[1]) & (c[:, 1] <= high[1])
                  & (c[:, 2] >= low[2]) & (c[:, 2] <= high[2])
                  & np.isin(c[:, 3], np.asarray(ratings)))
        if not inside.any():
            return self.ceiling
        return float(min(self.values[inside].min(), self.ceiling))


@dataclass
class NodalBound:
    """The nodal relaxation of the tree under the controller, ready to bound any root box."""

    root: RootTerm
    terms: list[NodeTerm]
    units: Units
    simulations: int
    seconds: float
    queries: int = 0

    def box_coordinates(self, box) -> tuple:
        """A root box as the grid counts it: field, storage, conversion, rating indices."""
        field = box.field_range
        ratings = tuple(self.units.ratings.index(float(r)) for r in box.generator_ratings)
        low = (int(field[0]), int(box.n_batt[0]), int(box.n_inv[0]))
        high = (int(field[1]), int(box.n_batt[1]), int(box.n_inv[1]))
        return low, high, ratings

    def parts(self, box) -> dict:
        """The two halves of the bound for a box, the root's and the rest of the tree's."""
        low, high, ratings = self.box_coordinates(box)
        floor = (*low, min(ratings))
        below = sum(term.weight * term.least_above(floor) for term in self.terms)
        return {"root": self.root.least_within(low, high, ratings), "below": below}

    def of(self, box) -> float:
        """The nodal bound for every plan whose year-0 plant lies in ``box``."""
        self.queries += 1
        parts = self.parts(box)
        return parts["root"] + parts["below"]


def build_nodal_bound(tree: ScenarioTree, settings: ProjectSettings | None,
                      architecture: str, thresholds: dict[int, float],
                      workers: int | None = None, chunk: int = 256,
                      verbose: bool = True, cfg=None) -> NodalBound:
    """Simulate, node by node, every plant that could fall under its node's threshold.

    ``thresholds`` maps each operating node to the cost above which its plants are not
    simulated; any figure is valid, a higher one costs more simulations and bounds more
    tightly. The nodes holding the root's plant are simulated on the union of their
    candidate sets, so that their weighted sum is exact wherever it is read.

    The grid is counted in the project's modules, and it bounds the plans of the tree only
    if those plans are counted in the same ones. The programme takes its modules from the
    configuration and the descent from the project; ``cfg``, when given, is checked against
    the project, and a disagreement is refused rather than bounded on the wrong grid.
    """
    from concurrent.futures import ProcessPoolExecutor

    from ..model.investment_constraints import installed_base

    settings = default_settings() if settings is None else settings
    if any(installed_base(getattr(settings, "installed", None))):
        raise NotImplementedError("the nodal bound is written for a plant on bare ground")
    units = Units.of(settings)
    if cfg is not None:
        declared = (float(cfg.pv_unit_kw), float(cfg.batt_unit_kwh), float(cfg.inv_unit_kw),
                    tuple(sorted(float(r) for r in cfg.gen_catalog_kw)))
        if declared != (units.pv_kw, units.batt_kwh, units.inv_kw, units.ratings):
            raise ValueError(f"the programme counts modules of {declared} and the project "
                             f"of {(units.pv_kw, units.batt_kwh, units.inv_kw, units.ratings)}"
                             "; the nodal grid would not hold the tree's plans")
    battery = BatteryModel.from_spec(settings.battery)
    root = min(tree.nodes)
    operating = [n for n in tree.nodes if tree.operates(n)]
    held = tuple(n for n in operating if tree.parent[n] == root and not tree.invests_at(n))
    below = [n for n in operating if n not in held]
    years = {n: node_year(tree, n, settings, architecture) for n in operating}

    started = time.time()
    candidates = {n: candidate_plants(years[n], thresholds[n], units, battery)[0]
                  for n in operating}
    if held:
        union, inverse = np.unique(np.concatenate([candidates[n] for n in held]), axis=0,
                                   return_inverse=True)
        inverse = np.asarray(inverse).ravel()
    else:
        union, inverse = np.zeros((0, 4), dtype=np.int32), np.zeros(0, dtype=int)
    # Each node holding the root's plant is simulated on its own candidates only. Elsewhere
    # in the union it is charged its capital and its floor, which bound it from below and
    # already reach its threshold: simulating it there would not change the bound.
    jobs = [(n, candidates[n]) for n in held] + [(n, candidates[n]) for n in below]
    total = sum(len(c) for _, c in jobs)
    if verbose:
        print(f"  nodal bound: {total:,} plants to simulate over {len(jobs)} nodes "
              f"({len(union):,} plants in the union of the {len(held)} nodes holding the "
              "root's plant)", flush=True)

    tasks = [(n, coords[k:k + chunk]) for n, coords in jobs
             for k in range(0, len(coords), chunk)]
    workers = workers or min(os.cpu_count() or 1, 16)
    payload = {n: tree.node_data[n] for n in operating}
    values: dict[int, list] = {n: [] for n, _ in jobs}
    with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker,
                             initargs=(payload, settings, architecture)) as pool:
        for (n, _), out in zip(tasks, pool.map(_simulate_chunk, tasks)):
            values[n].append(out)
    cost = {n: (np.concatenate(values[n]) if values[n] else np.zeros(0)) for n, _ in jobs}

    root_values = np.zeros(len(union))
    offset = 0
    for n in held:
        capital, floor = floor_and_capital(years[n], union[:, 0], union[:, 1], union[:, 2],
                                           union[:, 3], units, battery)
        own = capital + floor
        rows = inverse[offset:offset + len(candidates[n])]
        own[rows] = cost[n]
        offset += len(candidates[n])
        root_values += years[n].weight * own
    root_term = RootTerm(nodes=held, weights=tuple(years[n].weight for n in held),
                         thresholds=tuple(thresholds[n] for n in held),
                         coords=union, values=np.asarray(root_values, dtype=float))
    terms = [NodeTerm(node=n, weight=years[n].weight, threshold=thresholds[n],
                      coords=candidates[n], values=cost[n]) for n in below]
    seconds = time.time() - started
    if verbose:
        print(f"  nodal bound built: {total:,} simulations in {seconds:.0f} s", flush=True)
    return NodalBound(root=root_term, terms=terms, units=units, simulations=total,
                      seconds=seconds)


def thresholds_from_plan(tree: ScenarioTree, traces: dict, margin: float) -> dict[int, float]:
    """A node's threshold: what the plan in hand costs it, plus a margin.

    Any threshold is valid. This one makes the bound exact wherever the plan in hand's own
    node costs are within reach, which is where a box that might beat it has to be read.
    """
    return {n: (1.0 + margin) * float(traces[n]["annual_cost_usd"])
            for n in tree.nodes if tree.operates(n)}


# ----------------------------------------------------------------- the split rule
def _cost_plants(task) -> np.ndarray:
    node, plants = task
    data = _WORKER["years"][node]
    architecture = _WORKER["architecture"]
    return np.array([node_cost(data, Capacities(pv_kw=dc, battery_kwh=b, inverter_kw=i,
                                                generator_kw=g, pv_ac_kw=ac,
                                                architecture=architecture),
                               _WORKER["settings"], architecture, _WORKER["controller"])
                     for dc, ac, b, i, g in plants])


def check_split_rule(tree: ScenarioTree, nodal: NodalBound, settings: ProjectSettings,
                     architecture: str, per_node: int = 10, nodes: list[int] | None = None,
                     workers: int | None = None) -> dict:
    """Test the split the grid assumes against every split of the field into whole modules.

    At each of the ``per_node`` cheapest plants of each node's grid, the field is laid out
    every way its two converters admit, and the cheapest layout is compared with the
    certificate's. A layout cheaper than the certificate's is a point where the rule fails
    and where the bound could exceed a plan's cost; its size is reported, not absorbed.
    """
    from concurrent.futures import ProcessPoolExecutor

    units = nodal.units
    chosen = nodes if nodes is not None else [t.node for t in nodal.terms]
    terms = {t.node: t for t in nodal.terms}
    jobs, keys = [], []
    for node in chosen:
        term = terms[node]
        for row, value in zip(term.coords[:per_node].tolist(),
                              term.values[:per_node].tolist()):
            t, b, i, g = row
            field, inverter = t * units.pv_kw, i * units.inv_kw
            layouts = []
            for k in range(t + 1):
                dc = k * units.pv_kw
                ac = field - dc
                if dc <= units.ratio_dc * inverter + 1e-9 and ac <= units.ratio_ac * inverter + 1e-9:
                    layouts.append((dc, ac, b * units.batt_kwh, inverter, units.ratings[g]))
            if layouts:
                jobs.append((node, layouts))
                keys.append((node, tuple(row), value))
    workers = workers or min(os.cpu_count() or 1, 16)
    payload = {n: tree.node_data[n] for n in {k[0] for k in keys}}
    with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker,
                             initargs=(payload, settings, architecture)) as pool:
        costs = list(pool.map(_cost_plants, jobs))
    worst, failures, checked = 0.0, [], 0
    for (node, row, rule_value), layout_costs in zip(keys, costs):
        checked += 1
        best = float(np.min(layout_costs))
        gap = rule_value - best
        if gap > 1e-6:
            failures.append({"node": node, "plant": list(row), "rule_usd_yr": rule_value,
                             "best_layout_usd_yr": best, "gap_usd_yr": gap,
                             "gap_pct": 100.0 * gap / rule_value})
            worst = max(worst, gap)
    return {"plants_checked": checked, "layouts_simulated": int(sum(len(c) for c in costs)),
            "failures": len(failures), "worst_gap_usd_yr": worst,
            "worst_gap_pct": max((f["gap_pct"] for f in failures), default=0.0),
            "examples": sorted(failures, key=lambda f: -f["gap_usd_yr"])[:10]}


# ----------------------------------------------------------------- multipliers
@dataclass
class LagrangianResult:
    """The best bound the multipliers reached, and how they got there."""

    bound: float
    zero_multipliers: float
    iterations: int
    history: list
    violated_at_best: int
    seconds: float


def _linear_capital(year: NodeYear, units: Units) -> np.ndarray:
    """Dollars a year per unit of (field module, pack module, converter unit, set kW).

    A floor on the capital the grid charges: the field at the cheaper bus's price.
    """
    a_pv, a_batt, a_inv, a_gen, a_pv_ac = year.annuities
    return np.array([min(a_pv, a_pv_ac) * units.pv_kw, a_batt * units.batt_kwh,
                     a_inv * units.inv_kw, a_gen])


def lagrangian_bound(nodal: NodalBound, tree: ScenarioTree, settings: ProjectSettings,
                     architecture: str, box, incumbent: float, iterations: int = 50,
                     alpha: float = 1.0, theta_max: float = 0.5,
                     max_seconds: float = 900.0) -> LagrangianResult:
    """Price the accumulation of capacity, and bound the box by the nodal Lagrangian.

    Each investing node below the root carries a multiplier per quantity on ``x_child >=
    x_parent``; with them every node term gains a linear price on its own plant, and the
    sum of the priced minima is a valid bound for any non-negative multipliers (weak
    duality). Zero multipliers give the nodal bound itself. The multipliers move along the
    subgradient, the accumulation each priced minimum violates, by Polyak's step towards
    the plan in hand.

    A plant left unsimulated is charged at least its capital and its floor, and the price
    may lower that by no more than ``theta`` of the capital, the multipliers being held so
    that ``theta`` stays below ``theta_max``: the unsimulated part is then worth at least
    ``(1 - theta)`` times the node's threshold. A step that would break this is halved.
    """
    started = time.time()
    units = nodal.units
    ratings = np.asarray(units.ratings)
    low, high, allowed = nodal.box_coordinates(box)
    floor = np.array([low[0], low[1], low[2], ratings[min(allowed)]], dtype=float)
    root = min(tree.nodes)
    held = set(nodal.root.nodes)
    terms = {t.node: t for t in nodal.terms}
    years = {n: node_year(tree, n, settings, architecture)
             for n in list(held) + list(terms)}
    slope = {n: _linear_capital(years[n], units) for n in years}

    def as_plant(coords: np.ndarray) -> np.ndarray:
        x = coords.astype(float).copy()
        x[:, 3] = ratings[coords[:, 3]]
        return x

    plants = {n: as_plant(t.coords) for n, t in terms.items()}
    r = nodal.root
    root_inside = ((r.coords[:, 0] >= low[0]) & (r.coords[:, 0] <= high[0])
                   & (r.coords[:, 1] >= low[1]) & (r.coords[:, 1] <= high[1])
                   & (r.coords[:, 2] >= low[2]) & (r.coords[:, 2] <= high[2])
                   & np.isin(r.coords[:, 3], np.asarray(allowed)))
    root_plants, root_values = as_plant(r.coords[root_inside]), r.values[root_inside]
    root_weight = sum(years[n].weight for n in held)
    root_slope = sum(years[n].weight * slope[n] for n in held) / max(root_weight, 1e-12)
    dominating = {n: np.all(plants[n] >= floor, axis=1) for n in terms}

    # The constraint x_child >= x_parent, for every investing child of a node in the
    # relaxation; the children of the nodes holding the root's plant face the root's.
    children = [n for n in terms if tree.invests_at(n)]
    parent_of = {c: (root if tree.parent[c] in held else tree.parent[c]) for c in children}
    mu = {c: np.zeros(4) for c in children}

    def solve(mu) -> tuple[float, dict, float]:
        price = {n: np.zeros(4) for n in terms}
        price[root] = np.zeros(4)
        for c, m in mu.items():
            price[c] = price[c] - m
            price[parent_of[c]] = price[parent_of[c]] + m
        total, chosen, worst = 0.0, {}, 0.0
        for n, term in terms.items():
            w, q = term.weight, price[n]
            theta = float(np.max(np.maximum(-q, 0.0) / (w * slope[n])))
            worst = max(worst, theta)
            if theta >= 1.0:
                return -float("inf"), {}, theta
            fallback = (1.0 - theta) * w * term.threshold
            keep = dominating[n]
            if keep.any():
                priced = w * term.values[keep] + plants[n][keep] @ q
                k = int(np.argmin(priced))
                value, at = float(priced[k]), plants[n][keep][k]
            else:
                value, at = float("inf"), floor
            if fallback < value:
                value, at = fallback, floor
            total += value
            chosen[n] = at
        q = price[root]
        theta = float(np.max(np.maximum(-q, 0.0) / (root_weight * root_slope)))
        worst = max(worst, theta)
        if theta >= 1.0:
            return -float("inf"), {}, theta
        fallback = (1.0 - theta) * r.ceiling
        if root_values.size:
            priced = root_values + root_plants @ q
            k = int(np.argmin(priced))
            value, at = float(priced[k]), root_plants[k]
        else:
            value, at = float("inf"), floor
        if fallback < value:
            value, at = fallback, floor
        chosen[root] = at
        return total + value, chosen, worst

    # Deepest first, so that a node's cap reads its children's multipliers already capped.
    depth = {n: len(tree.ancestors(n)) for n in children}
    kids = {n: [c for c in children if parent_of[c] == n] for n in children}

    def project(trial: dict) -> dict:
        """Hold every node's price within ``theta_max`` of its capital, multiplier by multiplier.

        A node's price is what its children's multipliers add less its own, so lowering its
        own multiplier to its children's sum plus that margin restores the guard; the nodes
        are visited from the leaves up. Any non-negative multipliers give a valid bound, so
        projecting changes the step and never the validity.
        """
        out = {c: m.copy() for c, m in trial.items()}
        for n in sorted(children, key=lambda c: -depth[c]):
            above = sum((out[c] for c in kids[n]), np.zeros(4))
            out[n] = np.minimum(out[n], above + theta_max * terms[n].weight * slope[n])
            out[n] = np.maximum(out[n], 0.0)
        return out

    zero, chosen, _ = solve(mu)
    best, best_violations = zero, None
    history = [{"iteration": 0, "bound": zero}]
    for k in range(1, iterations + 1):
        if time.time() - started > max_seconds or alpha < 1e-6:
            break
        grads = {c: chosen[parent_of[c]] - chosen[c] for c in children}
        violations = sum(int(np.any(g > 1e-9)) for g in grads.values())
        if best_violations is None:
            best_violations = violations
        norm = sum(float(g @ g) for g in grads.values())
        if norm <= 1e-12:
            break                              # the priced minima accumulate: tight
        step = alpha * max(incumbent - history[-1]["bound"], 1e-6) / norm
        trial = project({c: np.maximum(mu[c] + step * grads[c], 0.0) for c in children})
        value, trial_chosen, theta = solve(trial)
        if theta >= 1.0:
            alpha *= 0.5
            continue
        mu, chosen = trial, trial_chosen
        history.append({"iteration": k, "bound": value, "alpha": alpha,
                        "violated": violations})
        if value > best:
            best, best_violations = value, violations
        elif len(history) > 5 and value <= history[-5]["bound"]:
            alpha *= 0.5
    return LagrangianResult(bound=best, zero_multipliers=zero, iterations=len(history) - 1,
                            history=history, violated_at_best=int(best_violations or 0),
                            seconds=time.time() - started)


def main(argv: list[str] | None = None) -> int:
    """Rebuild the nodal bound of a stored first-stage search and price its accumulation."""
    import argparse
    import json
    from pathlib import Path

    from ..config import ModelConfig
    from ..paths import RESULTS_DIR
    from .certify import Lattice
    from .first_stage import RootBox, tree_and_days
    from ..run import _NodeInstance

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", default="Samionta")
    parser.add_argument("--search", type=Path,
                        default=RESULTS_DIR / "summary_first_stage_samionta_mixed_nodal.json",
                        help="the first-stage summary whose plan in hand sets the thresholds")
    parser.add_argument("--tree-file", type=Path, default=None)
    parser.add_argument("--iterations", type=int, default=60)
    parser.add_argument("--max-seconds", type=float, default=1800.0)
    parser.add_argument("--out", type=Path,
                        default=RESULTS_DIR / "summary_nodal_lagrangian_samionta.json")
    args = parser.parse_args(argv)

    stored = json.loads(args.search.read_text())
    settings = default_settings()
    architecture = stored["architecture"]
    defaults = ModelConfig()
    cfg = ModelConfig(site=args.site, solver=stored["settings"]["solver"],
                      n_rep_days=stored["settings"]["n_rep_days"],
                      n_mc_paths=stored["settings"]["n_mc_paths"], seed=stored["seed"],
                      stage_years=tuple(stored["settings"]["stage_years"]),
                      branching=tuple(stored["settings"]["branching"]),
                      horizon_years=settings.economics.horizon_years,
                      discount_rate=settings.economics.discount_rate,
                      tree_mode=defaults.tree_mode, node_year=stored["tree"]["node_year"])
    tree, _ = tree_and_days(cfg, settings, args.tree_file)
    margin = stored["nodal_bound"]["margin"]
    thresholds = {int(n): (1.0 + margin) * float(v)
                  for n, v in stored["nodal_bound"]["plan_in_hand_by_node_usd_yr"].items()
                  if tree.operates(int(n))}
    nodal = build_nodal_bound(tree, settings, architecture, thresholds, cfg=cfg)
    whole = RootBox.around(Lattice.around(_NodeInstance(tree.node_data[min(tree.nodes)],
                                                        settings), settings,
                                          architecture=architecture),
                           by_field=architecture == "mixed")
    incumbent = float(stored["certificate"]["z_rule"])
    result = lagrangian_bound(nodal, tree, settings, architecture, whole, incumbent,
                              iterations=args.iterations, max_seconds=args.max_seconds)
    record = {
        "site": args.site, "search": args.search.name, "margin": margin,
        "incumbent_usd": incumbent,
        "search_lower_bound_usd": stored["certificate"]["lower_bound"],
        "whole_lattice": {"zero_multipliers_usd": result.zero_multipliers,
                          "lagrangian_usd": result.bound,
                          "gap_pct": 100.0 * (incumbent - result.bound) / incumbent,
                          "iterations": result.iterations,
                          "accumulation_violated_at_best": result.violated_at_best,
                          "seconds": round(result.seconds, 1),
                          "history": result.history},
        "first_stage_lower_bound_usd": max(result.bound,
                                           float(stored["certificate"]["lower_bound"])),
        "simulations": nodal.simulations,
    }
    record["first_stage_gap_pct"] = (100.0 * (incumbent - record["first_stage_lower_bound_usd"])
                                     / incumbent)
    args.out.write_text(json.dumps(record, indent=2))
    print(f"  whole lattice: zero multipliers {result.zero_multipliers:,.0f} $, Lagrangian "
          f"{result.bound:,.0f} $ after {result.iterations} iterations; first-stage gap "
          f"{record['first_stage_gap_pct']:.2f} %")
    print(f"written {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
