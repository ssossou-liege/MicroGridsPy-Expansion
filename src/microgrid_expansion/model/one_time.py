"""One-time payments over the tree: an extension's fixed cost, and capital paid when bought.

The experiment on the weight of the first stage (``exact.first_stage_value``) asks whether
the year-0 plant matters so little because the model makes deferring a purchase almost free.
Two of the three traits it names are in how the tree charges capital, and each has an option
here, off by default, so that every result computed without them is unchanged.

*A1, a fixed cost per extension* (``EconomicSettings.extension_fixed_cost_usd``). Every node
that adds any capacity, the root among them, pays ``K`` once: a binary per investing node is
one when the node adds anything, and the node's additions are bounded by it. The simulation
charges the same ``K`` at every node whose plant exceeds its parent's.

*A2, capital paid when bought* (``EconomicSettings.capital_charging = "lump_sum"``). Instead
of the annuity of all the capacity a node holds, at that node's prices, each addition is paid
once at the price of the node that makes it, replaced at the end of its life at the price of
the node standing then, and credited its linear residual value at the horizon (the
multi-step formulation of Stevanato et al. 2020, p. 19, eqs. 8 to 12). Upkeep stays a yearly
charge on what a node holds, and the pack's wear above its calendar floor stays the annual
charge it was: the pack is replaced at its calendar life in the lump sums, and earlier, where
its cycles end it first, through that charge.

One convention ties the two to the tree. The tree charges every year of a node's span at the
discount of the span's first year, so a flow lasting a span of ``N`` years is counted
``N / a(r, N)`` times its exact present value, ``a`` the annuity factor (1.252 for five years
at 8 %). A payment made once at year ``y`` is therefore counted at ``(1 + r)^-y`` times the
same factor of the span that holds ``y``. On spans of equal length the factor is one number,
which changes no decision, and with it the two ways of charging capital coincide exactly at
constant prices when the horizon is a whole number of lives: what the annuity charges over a
life is then the purchase, to the cent (``tests/test_first_stage_value_options.py``).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

#: Capacities a plan holds, and the module variable of the programme that adds each.
MODULES = (("b_pv", "pv_kw"), ("b_pv_ac", "pv_ac_kw"), ("b_batt", "battery_kwh"),
           ("b_inv", "inverter_kw"))

#: A plan's capacities, the generating set's rating among them.
CAPACITIES = ("pv_kw", "pv_ac_kw", "battery_kwh", "inverter_kw", "generator_kw")

GREW_BY = 1e-6


def fixed_cost(settings) -> float:
    return float(getattr(settings.economics, "extension_fixed_cost_usd", 0.0) or 0.0)


def lump_sum(settings) -> bool:
    return getattr(settings.economics, "capital_charging", "annuity") == "lump_sum"


def active(settings) -> bool:
    """Whether any one-time payment is charged: either option on."""
    return fixed_cost(settings) > 0.0 or lump_sum(settings)


def check_supported(settings) -> None:
    """Capital paid when bought is written for bare ground and a pack with a calendar."""
    if not lump_sum(settings):
        return
    installed = getattr(settings, "installed", None)
    if installed is not None and not installed.is_empty:
        raise NotImplementedError("capital paid when bought is written for bare ground; a "
                                  "plant already standing would need its own vintages")
    if settings.battery.replacement != "calendar_or_cycles":
        raise NotImplementedError("capital paid when bought replaces the pack at its "
                                  "calendar life, which the 'cycles' basis does not have")


def annuity_factor(rate: float, years: float) -> float:
    """Present value of one dollar a year, paid at the end of each of ``years`` years."""
    return float(years) if rate <= 0.0 else (1.0 - (1.0 + rate) ** -float(years)) / rate


@dataclass
class TreeShape:
    """What the one-time payments read of a tree: its nodes, dates, spans and prices."""

    nodes: list
    parent: dict
    children: dict
    prob: dict
    year: dict
    span: dict
    costs: dict
    invests: dict
    rate: float
    horizon: float

    @classmethod
    def from_tree(cls, tree, settings) -> "TreeShape":
        rate = float(settings.economics.discount_rate)
        return cls._make([int(n) for n in tree.nodes],
                         {int(n): (None if tree.parent[n] is None else int(tree.parent[n]))
                          for n in tree.nodes},
                         {int(n): float(tree.prob[n]) for n in tree.nodes},
                         {int(n): float(tree.disc[n]) for n in tree.nodes},
                         {int(n): float(tree.n_years[n]) for n in tree.nodes},
                         {int(n): tree.node_data[n].costs for n in tree.nodes},
                         {int(n): bool(tree.invests_at(n)) for n in tree.nodes},
                         rate, float(settings.economics.horizon_years))

    @classmethod
    def from_coords(cls, c, data: dict, settings) -> "TreeShape":
        rate = float(settings.economics.discount_rate)
        nodes = [int(n) for n in c.node]
        return cls._make(nodes,
                         {n: (None if c.parent[n] is None else int(c.parent[n]))
                          for n in nodes},
                         {n: float(c.prob[n]) for n in nodes},
                         {n: float(c.disc[n]) for n in nodes},
                         {n: float(c.n_years[n]) for n in nodes},
                         {n: data[n]["costs"] for n in nodes},
                         {n: n not in c.holds_parent for n in nodes},
                         rate, float(settings.economics.horizon_years))

    @classmethod
    def _make(cls, nodes, parent, prob, disc, span, costs, invests, rate, horizon):
        year = {n: node_year(disc[n], rate) for n in nodes}
        children = {n: [] for n in nodes}
        for n in nodes:
            if parent[n] is not None:
                children[parent[n]].append(n)
        ends = {year[n] + span[n] for n in nodes if span[n] > 0}
        if ends and max(ends) > horizon + 1e-9:
            raise ValueError(f"the tree's last span ends at year {max(ends):g}, past the "
                             f"horizon of {horizon:g} years")
        return cls(nodes=nodes, parent=parent, children=children, prob=prob, year=year,
                   span=span, costs=costs, invests=invests, rate=rate,
                   horizon=max(ends) if ends else horizon)

    # ------------------------------------------------------------------ dates and paths
    def descendants(self, node: int) -> list[int]:
        out, stack = [], [node]
        while stack:
            current = stack.pop()
            out.append(current)
            stack.extend(self.children[current])
        return out

    def leaves_under(self, node: int) -> list[int]:
        return [n for n in self.descendants(node) if not self.children[n]]

    def covering(self, node: int, year: float) -> list[int]:
        """The node's descendants whose span holds ``year``: where a payment then falls."""
        return [d for d in self.descendants(node) if self.span[d] > 0
                and self.year[d] - 1e-9 <= year < self.year[d] + self.span[d] - 1e-9]

    def on_path(self, leaf: int, year: float) -> int:
        """The node on the path to ``leaf`` whose span holds ``year``."""
        cursor = leaf
        while cursor is not None:
            if (self.span[cursor] > 0 and self.year[cursor] - 1e-9 <= year
                    < self.year[cursor] + self.span[cursor] - 1e-9):
                return cursor
            cursor = self.parent[cursor]
        raise ValueError(f"no node on the path to {leaf} stands at year {year:g}")

    def scale(self, year: float) -> float:
        """How the tree counts a dollar paid once at ``year``, against its exact value.

        The factor ``N / a(r, N)`` of the span that holds the year, the horizon being held
        by the last span: the tree counts each year of a span at the span's first discount.
        """
        spans = [self.span[n] for n in self.nodes if self.span[n] > 0
                 and (self.year[n] - 1e-9 <= year < self.year[n] + self.span[n] - 1e-9
                      or (year >= self.horizon - 1e-9
                          and abs(self.year[n] + self.span[n] - self.horizon) < 1e-9))]
        if not spans:
            raise ValueError(f"no span of the tree holds year {year:g}")
        span = spans[0]
        return span / annuity_factor(self.rate, span)

    def discount(self, year: float) -> float:
        return (1.0 + self.rate) ** -float(year)

    def once(self, probability: float, year: float) -> float:
        """The tree's weight on one dollar paid once at ``year`` with ``probability``."""
        return probability * self.discount(year) * self.scale(year)


def node_year(disc: float, rate: float) -> float:
    """A node's year, read off its discount factor, ``(1 + r)^-year``."""
    if disc <= 0.0:
        raise ValueError(f"a discount factor of {disc} names no year")
    year = -math.log(disc) / math.log1p(rate)
    whole = round(year)
    if abs(year - whole) > 1e-6:
        raise ValueError(f"a discount factor of {disc} at {rate} is not a whole year")
    return float(whole)


# ---------------------------------------------------------------------- what is bought
def components(settings, architecture: str) -> dict[str, list[tuple[str, float]]]:
    """For each module variable, the priced parts one unit of it buys, with their lives.

    The array on the load's bus buys its modules and the string inverters behind them; the
    pack is replaced in the lump sums at its calendar life.
    """
    pv = (("capex_pv", float(settings.photovoltaic.lifetime_years)),)
    strings = (("capex_conv_ac", float(settings.coupling.lifetime_years)),)
    return {
        "b_pv": list(pv + (strings if architecture == "ac" else ())),
        "b_pv_ac": list(pv + strings),
        "b_batt": [("capex_batt", float(settings.battery.lifetime_years))],
        "b_inv": [("capex_inv", float(settings.inverter.lifetime_years))],
    }


def generator_life(settings) -> float:
    return float(max(settings.generators, key=lambda g: g.rating_kw).lifetime_years)


def vintage_weight(shape: TreeShape, node: int, price_key: str, life: float) -> float:
    """What one unit added at ``node`` costs over the tree, in the tree's weights.

    The purchase at the node's price; a replacement every ``life`` years before the horizon,
    at the price of each descendant whose span holds it, with that descendant's probability;
    less, on every path, the linear share of the last vintage's price that is left at the
    horizon.
    """
    start = shape.year[node]
    weight = shape.once(shape.prob[node], start) * float(shape.costs[node][price_key])
    renewals = 0
    while start + (renewals + 1) * life < shape.horizon - 1e-9:
        renewals += 1
        when = start + renewals * life
        for d in shape.covering(node, when):
            weight += shape.once(shape.prob[d], when) * float(shape.costs[d][price_key])
    last = start + renewals * life
    left = (last + life - shape.horizon) / life
    if left > 1e-12:
        for leaf in shape.leaves_under(node):
            bought = node if renewals == 0 else shape.on_path(leaf, last)
            weight -= (shape.once(shape.prob[leaf], shape.horizon) * left
                       * float(shape.costs[bought][price_key]))
    return weight


def om_unit_costs(costs: dict, architecture: str, settings) -> tuple[float, ...]:
    """The yearly upkeep of one unit of each capacity, at a node's prices, under A2.

    The upkeep part of ``economics.annualised_unit_costs``, in the same order, without the
    capital recovery the lump sums replace.
    """
    coupling = settings.coupling
    generator = max(settings.generators, key=lambda g: g.rating_kw)
    conversion = 0.0 if architecture in ("dc", "mixed") else costs["capex_conv_ac"]
    om_pv = settings.photovoltaic.om_rate
    return (
        costs["capex_pv"] * om_pv + conversion * coupling.om_rate,
        costs["capex_batt"] * settings.battery.om_rate,
        costs["capex_inv"] * settings.inverter.om_rate,
        costs["capex_ge"] * generator.annual_om_rate(),
        costs["capex_pv"] * om_pv + costs["capex_conv_ac"] * coupling.om_rate,
    )


# ---------------------------------------------------------------------- a plan's cost
def _value(plan, part: str) -> float:
    return float(getattr(plan, part, 0.0) or 0.0)


def _base(settings) -> dict[str, float]:
    from .investment_constraints import installed_base

    pv, battery, inverter, generator, pv_ac = installed_base(getattr(settings, "installed",
                                                                     None))
    return {"pv_kw": pv, "battery_kwh": battery, "inverter_kw": inverter,
            "generator_kw": generator, "pv_ac_kw": pv_ac}


def adds(plans: dict, shape: TreeShape, node: int, base: dict) -> bool:
    """Whether a node's plant exceeds its parent's (the plant standing, at the root)."""
    parent = shape.parent[node]
    before = base if parent is None else {p: _value(plans[parent], p) for p in CAPACITIES}
    return any(_value(plans[node], p) > before[p] + GREW_BY for p in CAPACITIES)


def plan_cost(plans: dict, tree, settings, architecture: str) -> dict:
    """The one-time payments of a plan over the tree, in the tree's weights.

    ``fixed`` is the fixed cost of every extension, ``lump_sum`` the capital paid when bought
    (purchases, replacements, residual value), each zero when its option is off; ``total``
    their sum, which ``tree_oracle.evaluate_plan`` adds to the plan's expected cost.
    """
    shape = TreeShape.from_tree(tree, settings)
    base = _base(settings)
    K = fixed_cost(settings)
    fixed = 0.0
    if K > 0.0:
        for n in shape.nodes:
            if shape.invests[n] and adds(plans, shape, n, base):
                fixed += K * shape.once(shape.prob[n], shape.year[n])
    lump = 0.0
    if lump_sum(settings):
        check_supported(settings)
        parts = components(settings, architecture)
        fields = dict(MODULES)
        for n in shape.nodes:
            if not shape.invests[n]:
                continue
            parent = shape.parent[n]
            for module, priced in parts.items():
                part = fields[module]
                before = base[part] if parent is None else _value(plans[parent], part)
                added = _value(plans[n], part) - before
                if added <= GREW_BY:
                    continue
                for key, life in priced:
                    lump += added * vintage_weight(shape, n, key, life)
        lump += _generator_cost(plans, shape, generator_life(settings), base)
    return {"fixed": fixed, "lump_sum": lump, "total": fixed + lump}


def _generator_cost(plans: dict, shape: TreeShape, life: float, base: dict) -> float:
    """The sets a plan buys, each paid when bought, replaced while held, credited at the end.

    A set is bought where the rating rises; being never shrunk, a rating held further down is
    the same machine, so it is replaced where its life ends if the plan still holds it there,
    and credited at the horizon on every path that keeps it to the end.
    """
    total = 0.0
    for n in shape.nodes:
        if not shape.invests[n]:
            continue
        parent = shape.parent[n]
        rating = _value(plans[n], "generator_kw")
        before = base["generator_kw"] if parent is None else _value(plans[parent],
                                                                     "generator_kw")
        if rating <= before + GREW_BY:
            continue
        start = shape.year[n]
        total += shape.once(shape.prob[n], start) * rating * float(shape.costs[n]["capex_ge"])
        renewals = 0
        while start + (renewals + 1) * life < shape.horizon - 1e-9:
            renewals += 1
            when = start + renewals * life
            for d in shape.covering(n, when):
                if abs(_value(plans[d], "generator_kw") - rating) <= GREW_BY:
                    total += (shape.once(shape.prob[d], when) * rating
                              * float(shape.costs[d]["capex_ge"]))
        last = start + renewals * life
        left = (last + life - shape.horizon) / life
        if left > 1e-12:
            for leaf in shape.leaves_under(n):
                if abs(_value(plans[leaf], "generator_kw") - rating) > GREW_BY:
                    continue
                bought = n if renewals == 0 else shape.on_path(leaf, last)
                total -= (shape.once(shape.prob[leaf], shape.horizon) * left * rating
                          * float(shape.costs[bought]["capex_ge"]))
    return total


# ---------------------------------------------------------------------- the programme
#: The bounds each programme's fixed-cost indicator was given, by the model's identity.
_BOUNDS: dict[int, dict[str, int]] = {}


def module_bounds(c, data: dict, cfg) -> dict[str, int]:
    """Bounds on what one node may add, for the fixed cost's indicator.

    Generous multiples of the tree's highest hourly demand, at least ten kilowatts: forty
    kilowatts of array, a hundred and sixty kilowatt-hours of pack and twenty kilowatts of
    conversion per kilowatt of peak, where the plants of the two villages hold about two and
    a half, six and one. ``assert_bounds_slack`` refuses a solution that reaches one.
    """
    peak = max(float(np.max(data[int(n)]["demand"])) for n in c.node)
    peak = max(peak, 10.0)
    return {"b_pv": int(math.ceil(40.0 * peak / cfg.pv_unit_kw)),
            "b_pv_ac": int(math.ceil(40.0 * peak / cfg.pv_unit_kw)),
            "b_batt": int(math.ceil(160.0 * peak / cfg.batt_unit_kwh)),
            "b_inv": int(math.ceil(20.0 * peak / cfg.inv_unit_kw))}


def programme_terms(m, v: dict, c, cfg, data: dict, settings, architecture: str):
    """The one-time payments as a linear expression of the programme, or ``0.0`` when off.

    Records the bounds used (``_BOUNDS``, by the model's identity: a linopy model takes no
    attribute of its own) so that the solution can be checked against them
    (``assert_bounds_slack``).
    """
    import xarray as xr

    if not active(settings):
        return 0.0
    shape = TreeShape.from_coords(c, data, settings)
    investing = [n for n in shape.nodes if shape.invests[n]]
    ratings = np.asarray(cfg.gen_catalog_kw, dtype=float)
    base = _base(settings)
    total = 0.0

    K = fixed_cost(settings)
    if K > 0.0:
        bounds = module_bounds(c, data, cfg)
        _BOUNDS[id(m)] = bounds
        extends = m.add_variables(binary=True, coords={"node": investing}, name="extends")
        top = float(ratings.max())
        for n in investing:
            flag = extends.sel(node=n)
            for module, bound in bounds.items():
                m.add_constraints(v[module].sel(node=n) - bound * flag <= 0,
                                  name=f"extends_{module}_{n}")
            chosen = sum(float(r) * v["z_ge"].sel(node=n, gsize=k)
                         for k, r in enumerate(ratings))
            parent = shape.parent[n]
            if parent is None:
                m.add_constraints(chosen - top * flag <= base["generator_kw"],
                                  name=f"extends_gen_{n}")
            else:
                before = sum(float(r) * v["z_ge"].sel(node=parent, gsize=k)
                             for k, r in enumerate(ratings))
                m.add_constraints(chosen - before - top * flag <= 0,
                                  name=f"extends_gen_{n}")
            total = total + K * shape.once(shape.prob[n], shape.year[n]) * flag

    if lump_sum(settings):
        check_supported(settings)
        units = {"b_pv": cfg.pv_unit_kw, "b_pv_ac": cfg.pv_unit_kw,
                 "b_batt": cfg.batt_unit_kwh, "b_inv": cfg.inv_unit_kw}
        for n in investing:
            for module, priced in components(settings, architecture).items():
                weight = sum(vintage_weight(shape, n, key, life) for key, life in priced)
                total = total + weight * units[module] * v[module].sel(node=n)
        total = total + _generator_terms(m, v, c, shape, ratings, generator_life(settings))
    return total


def _generator_terms(m, v: dict, c, shape: TreeShape, ratings: np.ndarray, life: float):
    """The sets bought, replaced and credited, linear in the commitment of each rating.

    ``bought[n, k]`` is at least the rise of rating ``k``'s indicator from the parent to the
    node; a replacement at a descendant ``d`` is at least ``bought[n, k] + z[d, k] - 1``,
    and the credit at a leaf at most ``bought[n, k]`` and ``z[leaf, k]``. Costs are what
    hold each at its least, the credit always below what the purchase it credits cost.
    """
    import xarray as xr

    sizes = {"gsize": c.gsize}
    total = 0.0
    for n in shape.nodes:
        if not shape.invests[n]:
            continue
        here = v["z_ge"].sel(node=n)
        bought = m.add_variables(lower=0.0, upper=1.0, coords=sizes, name=f"gen_bought_{n}")
        parent = shape.parent[n]
        if parent is None:
            m.add_constraints(bought - here >= 0, name=f"gen_bought_root_{n}")
        else:
            m.add_constraints(bought - here + v["z_ge"].sel(node=parent) >= 0,
                              name=f"gen_bought_{n}")
        start = shape.year[n]
        price = xr.DataArray(ratings * float(shape.costs[n]["capex_ge"]), dims="gsize",
                             coords=sizes)
        total = total + shape.once(shape.prob[n], start) * (price * bought).sum()
        renewals = 0
        while start + (renewals + 1) * life < shape.horizon - 1e-9:
            renewals += 1
            when = start + renewals * life
            for d in shape.covering(n, when):
                renewed = m.add_variables(lower=0.0, coords=sizes,
                                          name=f"gen_renewed_{n}_{renewals}_{d}")
                m.add_constraints(renewed - bought - v["z_ge"].sel(node=d) >= -1.0,
                                  name=f"gen_renewed_{n}_{renewals}_{d}")
                cost = xr.DataArray(ratings * float(shape.costs[d]["capex_ge"]),
                                    dims="gsize", coords=sizes)
                total = total + shape.once(shape.prob[d], when) * (cost * renewed).sum()
        last = start + renewals * life
        left = (last + life - shape.horizon) / life
        if left > 1e-12:
            for leaf in shape.leaves_under(n):
                credited = m.add_variables(lower=0.0, upper=1.0, coords=sizes,
                                           name=f"gen_credit_{n}_{leaf}")
                m.add_constraints(credited - bought <= 0, name=f"gen_credit_a_{n}_{leaf}")
                m.add_constraints(credited - v["z_ge"].sel(node=leaf) <= 0,
                                  name=f"gen_credit_b_{n}_{leaf}")
                held = n if renewals == 0 else shape.on_path(leaf, last)
                cost = xr.DataArray(ratings * float(shape.costs[held]["capex_ge"]),
                                    dims="gsize", coords=sizes)
                total = total - (shape.once(shape.prob[leaf], shape.horizon) * left
                                 * (cost * credited).sum())
    return total


def assert_bounds_slack(programme) -> None:
    """Refuse a solution whose additions reach the fixed cost's bounds: they were binding."""
    bounds = _BOUNDS.pop(id(programme.model), None)
    if not bounds:
        return
    for module, bound in bounds.items():
        reached = float(programme.variables[module].solution.max())
        if reached >= bound - 0.5:
            raise RuntimeError(f"{module} adds {reached:g} modules at a node, at the bound "
                               f"{bound} the fixed cost's indicator was given")


# ---------------------------------------------------------------------- the regime revealed
def reveal_ties(tree, cfg, reveal_year: int | None) -> list[list[int]]:
    """Groups of nodes tied into one decision when the regime is revealed at ``reveal_year``.

    Under the persistent tree the regime is revealed at the first milestone after the root.
    Revealed one milestone later, the investing nodes of that first milestone, one a regime,
    take one decision between them; their parents hold the root's plant, so they then hold
    one plant. ``None``, or the first milestone itself, ties nothing. Only the next milestone
    is written: later ones would tie fans within regimes, which need a pairing this does not
    have.
    """
    years = list(cfg.stage_years)
    if reveal_year is None or len(years) < 3 or int(reveal_year) == years[1]:
        return []
    if int(reveal_year) != years[2]:
        raise NotImplementedError(f"the regime can be revealed at year {years[1]} or "
                                  f"{years[2]}, not {reveal_year}")
    if getattr(tree, "tree_mode", "persistent") != "persistent":
        raise ValueError("the regime is revealed by the persistent tree's branching")
    group = sorted(int(n) for n in tree.nodes
                   if int(tree.stage[n]) == 1 and tree.invests_at(n))
    parents = {tree.parent[n] for n in group}
    for p in parents:
        if tree.invests_at(p) and tree.parent[p] is not None:
            raise ValueError("the first milestone's parents do not all hold the root's plant")
    return [group] if len(group) > 1 else []
