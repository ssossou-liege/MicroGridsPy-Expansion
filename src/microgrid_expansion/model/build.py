"""Assemble the deterministic-equivalent programme over the scenario tree.

This is the *lower* oracle of the certification, generalised from one year to the tree: it
answers what a plan would cost under perfectly anticipative dispatch. The upper oracle
remains the controller, simulated node by node, because no formulation of it exists to hand
a solver — which is the premise of the whole method rather than a limitation of this module.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..config import ModelConfig
from ..exact.lower_bound import fuel_minorant
from ..exact.simulator import BatteryModel, GeneratorModel
from ..settings import ProjectSettings, default_settings
from ..timedomain.rep_days import RepDays
from ..tree.tree_model import ScenarioTree
from .coords import build_coords
from .dispatch_constraints import add_dispatch_constraints
from .economics import add_objective, check_one_discount_rate, check_tree_discount_rate
from .investment_constraints import add_investment_constraints
from .variables import add_variables


@dataclass
class TreeProgramme:
    """A built programme and what is needed to read its solution back."""

    model: object
    coords: object
    variables: dict
    architecture: str


def catalogue_minorant(settings: ProjectSettings, cfg: ModelConfig) -> tuple[float, float]:
    """A fuel line lying below every unit of the catalogue (``fuel_line = "catalogue"``).

    The programme chooses which generating set to install, so its fuel model must minorise
    whichever it picks. Taking the minorant of one unit — the largest, say — and applying it
    to a plan that installs the smallest charges the programme the efficiency of a machine it
    did not buy: the small unit burns a quarter more per kilowatt-hour, and the difference
    lands squarely in the price of the controller, which is measured between this programme
    and a simulation that does use the right curve.
    """
    from ..exact.simulator import GeneratorModel

    intercepts, slopes = [], []
    for spec in settings.generators:
        model = GeneratorModel.from_spec(spec, settings.economics.diesel_price_usd_l)
        intercept, slope = fuel_minorant(model, spec.rating_kw)
        intercepts.append(intercept)
        slopes.append(slope)
    return min(intercepts), min(slopes)


def set_fuel_lines(settings: ProjectSettings, cfg: ModelConfig) -> tuple:
    """Each set of the configuration's catalogue on its own minorant, in ``gsize`` order.

    The programme then chooses a node's set by its binary and burns that set's fuel on
    that set's line: a relaxation of the information alone, where the catalogue's line
    relaxed the fuel model as well (``ModelConfig.fuel_line``).
    """
    from ..exact.lower_bound import SetLine

    lines = []
    for rating in cfg.gen_catalog_kw:
        spec = next((g for g in settings.generators
                     if abs(float(g.rating_kw) - float(rating)) <= 1e-9), None)
        if spec is None:
            raise ValueError(f"the configuration's catalogue holds a {rating:g} kW set the "
                             "project does not declare")
        model = GeneratorModel.from_spec(spec, settings.economics.diesel_price_usd_l)
        intercept, slope = fuel_minorant(model, spec.rating_kw)
        lines.append(SetLine(rating_kw=float(spec.rating_kw), intercept_l_h=intercept,
                             slope_l_kwh=slope, min_load_fraction=spec.min_load_fraction))
    return tuple(lines)


def node_data(tree: ScenarioTree, rep: dict[int, RepDays],
              settings=None) -> dict[int, dict]:
    """Reduced operating arrays per node, on the ``(rday, htod)`` grid.

    What each day stands for is not among them: the coordinates carry every node's own
    weights (``Coords.hour_weight``), and the objective reads them there.
    """
    blocks = {}
    for node in tree.nodes:
        days = rep[node]
        blocks[node] = {
            "demand": days.demand,
            "yield": days.specific_yield,
            "usable": days.usable_fraction,
            "retention": 1.0 - np.clip(days.self_discharge, 0.0, 1.0),
            "costs": tree.node_data[node].costs,
            "grid_connected": getattr(tree.node_data[node], "grid_connected", False),
            "grid_availability": (settings.grid.availability if settings else 0.6),
            "grid_mean_outage_hours": (settings.grid.mean_outage_hours
                                       if settings else 4.0),
        }
    return blocks


def build_model(tree: ScenarioTree, rep: dict[int, RepDays], cfg: ModelConfig,
                architecture: str = "dc", relax_commitment: bool = True,
                settings: ProjectSettings | None = None,
                opening_condition: str = "fixed",
                root_box=None,
                tied: "list[list[int]] | None" = None) -> TreeProgramme:
    """Build the tree-wide programme for one coupling architecture.

    ``root_box`` confines the year-0 plant, leaving every later decision free. Solved over
    such a box the programme is the lower oracle of a branch-and-bound on the first stage,
    which is the decision this tool exists to answer.

    ``tied`` lists groups of nodes that take one investment decision between them, which
    is the multi-horizon reading of the tree (``tree.multi_horizon.tied_members``). None,
    the default, ties nothing.
    """
    import linopy

    settings = default_settings() if settings is None else settings
    check_one_discount_rate(cfg, settings)
    if tree.discount_rate is not None:
        check_tree_discount_rate(tree, settings)
    coords = build_coords(tree, rep, cfg)
    battery = BatteryModel.from_spec(settings.battery)
    biggest = max(settings.generators, key=lambda g: g.rating_kw)
    generator = GeneratorModel.from_spec(biggest, settings.economics.diesel_price_usd_l)

    own = cfg.fuel_line == "own"
    lines = set_fuel_lines(settings, cfg) if own else None

    model = linopy.Model()
    variables = add_variables(model, coords, relax_commitment=relax_commitment,
                              per_set=own)
    add_investment_constraints(model, variables, coords, cfg, architecture=architecture,
                               root_box=root_box, settings=settings, tied=tied)
    data = node_data(tree, rep, settings)
    add_dispatch_constraints(model, variables, coords, cfg, data, battery, generator,
                             architecture=architecture,
                             opening_condition=opening_condition, settings=settings,
                             set_lines=lines)
    add_objective(model, variables, coords, cfg, data, generator,
                  lines if own else catalogue_minorant(settings, cfg),
                  architecture=architecture, settings=settings)
    return TreeProgramme(model=model, coords=coords, variables=variables,
                         architecture=architecture)
