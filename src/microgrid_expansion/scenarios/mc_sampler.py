"""Monte-Carlo sampling of complete uncertainty paths.

Draws ``cfg.n_mc_paths`` independent paths. Each path assigns, at every stage, a
draw from each of the four uncertainty families. The heavy hourly arrays (demand,
specific yield) are attached by :mod:`microgrid_expansion.scenarios.assemble`.

Under ``cfg.regime_sampling = "stratified"`` the three draws a path holds, its connection,
growth and cost trajectories, are not drawn but assigned: the regimes are the support of
those draws (``regime_support``), each is given the same number of paths, the remainder of
``n_mc_paths`` going to the first regimes in that order, and each path carries the weight
that gives its regime its exact probability. Everything else is drawn as under the
Monte-Carlo layer and from the same streams, the held draws included and then set aside, so
that the climate and the year-to-year variability of path ``i`` are the same under both
layers for one seed. This is stratified sampling over a finite, known set (Kaut and Wallace
2007 note that a construction without randomness has no stability problem; here only the
part of the layer that is known is made so).
"""
from __future__ import annotations

import numpy as np

from ..config import ModelConfig
from .uncertainty_space import UncertaintySpace


def draw_axis_values(
    space: UncertaintySpace,
    stage_year: int,
    rng: np.random.Generator,
) -> dict:
    """Draw one realisation of the four families at a single stage."""
    resource = rng.choice(space.resource.pathways, p=space.resource.probabilities)
    policy = rng.choice(space.policy.penetration_levels, p=space.policy.probabilities)
    return {
        "stage_year": stage_year,
        "resource": str(resource),
        "policy": float(policy),
        # demand and economic draws are resolved lazily in assemble.py
    }


def draw_path(space: UncertaintySpace, stage_years, rng: np.random.Generator,
              connection_rng: np.random.Generator | None = None) -> list[dict]:
    """Draw one coherent path over the horizon.

    Three draws are made *once* and held: the growth trajectory, the cost future and the
    connection trajectory. A village that grows does not stop growing between two
    milestones, a household once connected stays connected, and a world in which storage
    learns quickly is one in which converters do too; redrawing any of them at each stage
    would manufacture a mean reversion neither the reference sites nor the learning
    literature supports. The pathway and the policy target are redrawn per stage, being
    genuinely exogenous events rather than persistent states.

    The connection trajectory is drawn from ``connection_rng``, a generator of its own, so
    that adding it left every other draw of every path where it was.
    """
    from .cost_paths import draw_cost_scenario
    from .demand_paths import draw_connection, draw_trajectory

    trajectory = draw_trajectory(rng, space.demand.trajectory_probabilities)
    connection = draw_connection(space.demand, trajectory,
                                 rng if connection_rng is None else connection_rng)
    cost_scenario = draw_cost_scenario(
        rng, space.economic.scenario_probabilities,
        names=getattr(space.economic, "scenario_names", ()))

    # The line arrives once and stays. Drawn per stage and forgotten between them, a village
    # would be connected at year five, off again at ten and back at fifteen, which is not
    # what a distribution network does; the arrival is a state, so it is drawn as one.
    hazards = getattr(space.grid, "hazard_by_stage", ())
    connected_from = None
    for index, _ in enumerate(stage_years):
        hazard = float(hazards[index]) if index < len(hazards) else 0.0
        if connected_from is None and hazard > 0.0 and rng.random() < hazard:
            connected_from = index

    stages = []
    for index, year in enumerate(stage_years):
        stage = draw_axis_values(space, year, rng)
        stage["trajectory"] = trajectory
        stage["cost_scenario"] = cost_scenario
        stage["connection"] = connection
        stage["grid_connected"] = (connected_from is not None and index >= connected_from)
        stages.append(stage)
    return stages


def regime_support(space: UncertaintySpace) -> list[tuple[tuple[str, str, str], float]]:
    """Every regime the three held draws can produce, with its probability, in a fixed order.

    A regime is ``(connection, growth, cost)``, as ``tree.reduce.regime_of`` reads it.
    Under the whole census the connection is ``census``; paired with growth, it is the
    growth's pair and carries no probability of its own. Regimes of probability zero are
    left out.
    """
    from ..demand.connection import PAIRED_WITH_GROWTH, TRAJECTORIES as CONNECTIONS
    from .cost_paths import cost_scenarios
    from .demand_paths import TRAJECTORIES

    demand = space.demand
    growth_p = demand.trajectory_probabilities or (1.0 / 3,) * 3
    names = tuple(getattr(space.economic, "scenario_names", ())) or cost_scenarios()
    cost_p = (space.economic.scenario_probabilities
              or tuple(1.0 / len(names) for _ in names))
    if demand.connection_mode == "census":
        connections = {g: (("census", 1.0),) for g in TRAJECTORIES}
    elif demand.connection_pairing == "paired":
        connections = {g: ((PAIRED_WITH_GROWTH[g], 1.0),) for g in TRAJECTORIES}
    else:
        connection_p = demand.connection_probabilities or (1.0 / 3,) * 3
        connections = {g: tuple(zip(CONNECTIONS, connection_p)) for g in TRAJECTORIES}
    support = []
    for growth, p_growth in zip(TRAJECTORIES, growth_p):
        for connection, p_connection in connections[growth]:
            for cost, p_cost in zip(names, cost_p):
                p = float(p_growth) * float(p_connection) * float(p_cost)
                if p > 0.0:
                    support.append(((str(connection), str(growth), str(cost)), p))
    total = sum(p for _, p in support)
    return [(regime, p / total) for regime, p in sorted(support)]


def stratified_assignment(n_paths: int, support: list) -> list[tuple[tuple, float]]:
    """The regime of each path and its weight: equal counts, exact probabilities.

    Path ``i`` follows regime ``i`` modulo their number, so the remainder falls to the first
    regimes of the support's order, and a path's weight is its regime's probability shared
    among that regime's paths.
    """
    if n_paths < len(support):
        raise ValueError(f"{n_paths} paths cannot hold the {len(support)} regimes once each")
    regimes = [support[i % len(support)] for i in range(n_paths)]
    counts: dict = {}
    for regime, _ in regimes:
        counts[regime] = counts.get(regime, 0) + 1
    return [(regime, p / counts[regime]) for regime, p in regimes]


def sample_paths(cfg: ModelConfig, space: UncertaintySpace) -> list[list[dict]]:
    """Return ``n_mc_paths`` paths, each a list of per-stage axis draws.

    Under a stratified regime layer the first stage of each path also carries its
    ``weight``; under the Monte-Carlo layer every path weighs the same and carries none.
    """
    rng = np.random.default_rng(cfg.seed)
    # Created once and consumed path after path, beside the stream every other draw comes
    # from, which it never touches.
    connection_rng = np.random.default_rng(np.random.SeedSequence([int(cfg.seed), 0xC0]))
    paths = [draw_path(space, cfg.stage_years, rng, connection_rng)
             for _ in range(cfg.n_mc_paths)]
    if getattr(cfg, "regime_sampling", "monte_carlo") != "stratified":
        return paths
    for stages, ((connection, growth, cost), weight) in zip(
            paths, stratified_assignment(len(paths), regime_support(space))):
        for stage in stages:
            stage["connection"], stage["trajectory"], stage["cost_scenario"] = (
                connection, growth, cost)
        stages[0]["weight"] = weight
    return paths
