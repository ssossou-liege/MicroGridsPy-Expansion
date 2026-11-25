"""Assemble Monte-Carlo paths into fully-resolved :class:`ScenarioPath` objects.

Joins the per-stage axis draws with the heavy hourly arrays (demand, specific yield,
temperature) and the per-stage cost dictionary, producing the inputs consumed by the
scenario-tree reduction.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

import numpy as np

from ..config import ModelConfig
from . import cost_paths, demand_paths, pv_paths, mc_sampler
from .uncertainty_space import UncertaintySpace

if TYPE_CHECKING:
    from ..settings import ProjectSettings


@dataclass
class AxisDraw:
    """One stage's realisation across the four uncertainty families."""

    stage_year: int
    resource: str                       # SSP pathway
    policy: float                       # minimum penetration target
    costs: dict[str, float] = field(default_factory=dict)
    trajectory: str = "central"        # demand growth, held over the path
    cost_scenario: str = "central"      # cost future, held over the path
    #: Whether the national grid has reached the village by this milestone. A state, not an
    #: event: once the line is there it stays.
    grid_connected: bool = False
    #: Connection trajectory, held over the path; ``census`` under the whole census.
    connection: str = "census"
    #: Village age, in months, of the year whose demand the stage carries (``node_year``).
    village_age_months: int = 0
    #: Households connected in that year's first month, every category together.
    connected_households: int = 0


@dataclass
class ScenarioPath:
    """A complete Monte-Carlo realisation along the planning horizon."""

    path_id: int
    draws: list[AxisDraw]               # one per stage
    demand: dict[int, np.ndarray]       # stage_year -> 8760 kW
    pv_unit: dict[int, np.ndarray]      # stage_year -> 8760 kW per installed kW
    t_amb: dict[int, np.ndarray]        # stage_year -> 8760 degC
    #: The path's share of the ensemble's probability, under a stratified regime layer;
    #: ``None`` under the Monte-Carlo layer, where every path weighs the same.
    weight: float | None = None
    #: The exact probability of the path's regime under the space it was drawn from
    #: (``mc_sampler.regime_support``), under either layer: what a reduction of the regimes
    #: from their definition gives each regime as its mass. Read by nothing else.
    regime_probability: float | None = None


def own_growth_space(space: UncertaintySpace, site: str, connection) -> UncertaintySpace:
    """The space a run draws its paths from, with a village's own growth where it starts from
    its record.

    A brownfield run at a reference village follows its own growth on every path, as its
    connection follows its own curve: the trajectory is still drawn, so that every other draw
    stays where it was, and it is the village's own whatever the project's weights. Any other
    run keeps the space it was given.
    """
    if connection.year0_age is None:
        return space
    from ..demand.growth import own_trajectory

    own = own_trajectory(site)
    if own is None:
        return space
    weights = tuple(1.0 if name == own else 0.0 for name in demand_paths.TRAJECTORIES)
    return replace(space, demand=replace(space.demand, trajectory_probabilities=weights))


def sample_scenario_paths(
    cfg: ModelConfig,
    space: UncertaintySpace | None = None,
    settings: ProjectSettings | None = None,
) -> list[ScenarioPath]:
    """Draw and fully resolve ``cfg.n_mc_paths`` scenario paths.

    Structures the loop and delegates the realisation of each axis to its own module.

    ``settings`` carries the prices a unit of capacity starts from, which the cost
    trajectories then move along the horizon. Left out, the defaults are used -- and that
    was the whole of a defect worth naming here: the prices were read from the defaults
    whatever settings the caller had built, so a project that priced its own equipment got
    a tree costed at someone else's prices, in silence and with no figure out of place.
    Everything else in the resolution already takes its settings from the space.
    """
    space = space or UncertaintySpace()
    rng = np.random.default_rng(cfg.seed)
    # The module the project describes, for the same reason as the prices: the yield of a
    # dirtier site or a hotter mounting is not the yield of the package's own module.
    from ..resource.yield_model import module_from
    from ..settings import default_settings

    module = module_from((settings or default_settings()).photovoltaic)

    site = getattr(cfg, "site", "Samionta")
    # The schedules a path may follow, built once: drawn per path by name, held over it.
    from ..demand.connection import plan as connection_plan
    from ..sites import get_site

    project = settings or default_settings()
    if space.demand.connection_mode != project.connection.mode:
        raise ValueError(
            f"the space draws the connection under {space.demand.connection_mode!r} and the "
            f"project describes it under {project.connection.mode!r}; build the space from "
            "the project's settings")
    # Refused rather than ignored: the pools are drawn at the calibration, and a tree that
    # read the factor nowhere would answer a sensitivity with the base case.
    if float(project.productive_intensity_scale) != 1.0:
        raise ValueError(
            "the productive intensity scale is read by the certified year alone; the "
            "tree's demand is drawn at the calibration")
    connection = connection_plan(get_site(site), project)
    space = own_growth_space(space, site, connection)
    raw_paths = mc_sampler.sample_paths(cfg, space)
    # Computed from the space alone, consuming no draw.
    probability = dict(mc_sampler.regime_support(space))
    # A site with its own record in a brownfield run starts from its derived age.
    base_maturity = (connection.year0_age if connection.year0_age is not None
                     else getattr(cfg, "maturity_months", 12))
    # The year of each milestone's span whose demand the node carries. Under ``last`` the
    # village is aged to the end of the span, and nothing else moves: the climate series
    # exist at the milestones, the prices are the milestone's, and the stream of draws is
    # the same, the demand consuming one draw whatever age it is read at.
    demand_years = [cfg.demand_year(k) for k in range(len(cfg.stage_years))]
    resolved: list[ScenarioPath] = []
    for pid, raw in enumerate(raw_paths):
        draws, demand, pv_unit, t_amb = [], {}, {}, {}
        for index, stage in enumerate(raw):
            y = stage["stage_year"]
            costs = cost_paths.stage_costs(space.economic, y, rng,
                                           scenario=stage["cost_scenario"],
                                           settings=settings)
            schedule = connection.schedule(stage.get("connection", "census"))
            age = base_maturity + 12 * demand_years[index]
            draws.append(AxisDraw(y, stage["resource"], stage["policy"], costs,
                                  trajectory=stage["trajectory"],
                                  cost_scenario=stage["cost_scenario"],
                                  grid_connected=bool(stage.get("grid_connected", False)),
                                  connection=stage.get("connection", "census"),
                                  village_age_months=int(age),
                                  connected_households=int(
                                      sum(schedule.connected(age).values()))))
            demand[y] = demand_paths.simulate_stage_demand(
                space.demand, demand_years[index], rng, site=site,
                trajectory=stage["trajectory"],
                base_maturity_months=base_maturity,
                network_loss_fraction=getattr(cfg, "network_loss_fraction", 0.0),
                connection=schedule)
            pv_unit[y], t_amb[y] = pv_paths.simulate_stage_pv(
                stage["resource"], y, site=site, rng=rng, module=module)
        regime = (str(raw[0].get("connection", "census")), str(raw[0]["trajectory"]),
                  str(raw[0]["cost_scenario"]))
        resolved.append(ScenarioPath(pid, draws, demand, pv_unit, t_amb,
                                     weight=raw[0].get("weight"),
                                     regime_probability=probability.get(regime)))
    return resolved
