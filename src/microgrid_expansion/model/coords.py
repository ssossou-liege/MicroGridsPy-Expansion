"""Build the xarray coordinate system shared by all model variables.

Dimensions (formulation, Section "Sets and indices"):

* ``node``  -- scenario-tree node n.
* ``rday``  -- representative day t within a node.
* ``htod``  -- hour-of-day h in 0..23.
* ``gsize`` -- generator catalogue option s (single active unit; the PV array, battery
  and inverter are modular integer counts, not catalogue dimensions).

Every node is reduced to the same number of representative days, so dispatch variables
live on the dense ``(node, step)`` grid; the construction refuses a tree whose nodes were
reduced to different numbers. What a day stands for is the node's own: each node's days carry
the cluster sizes of that node's own reduction (the formulation's ``W_{n,t}``), on the same
``(node, step)`` grid. Per-node scalars (stage, parent, prob, disc, n_years) are carried as
aligned coordinates, not extra dimensions.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import xarray as xr

from ..config import ModelConfig
from ..tree.tree_model import ScenarioTree
from ..timedomain.rep_days import RepDays


@dataclass
class Coords:
    """Coordinate arrays and aligned per-node attributes for model construction.

    The operating axis is a single continuous ``step`` per node rather than a day-by-hour
    grid, because the storage recursion has to run across the whole of a node's year. Split
    into independent days, the programme opens each one at the same state of charge and is
    handed a free recharge every morning — three hundred and sixty-five of them a year,
    worth about a sixth of the annualised cost on the reference site, and enough to put the
    lower bound below anything the plant could actually achieve.
    """

    node: np.ndarray
    step: np.ndarray
    gsize: np.ndarray
    parent: dict[int, int | None]
    prob: pd.Series          # indexed by node
    disc: pd.Series
    n_years: pd.Series
    #: Days each hour of each node stands for, over ``node`` and ``step``: the cluster sizes
    #: of the node's own representative days, each repeated over its 24 hours. It once held
    #: the first node's weights alone, and every node was charged at them (point 36 in
    #: section 14 of ``docs/design/progressive_connection_and_persistence.md``): a node's
    #: rarest days, its days of highest demand, then stood for as many days as an average
    #: day of the root's.
    hour_weight: xr.DataArray
    #: Nodes that hold their parent's plant and buy nothing: the operating-only nodes below
    #: a persistent root. Empty on a fan, where every node may invest.
    holds_parent: frozenset = frozenset()


def build_coords(
    tree: ScenarioTree,
    rep: dict[int, RepDays],
    cfg: ModelConfig,
) -> Coords:
    """Assemble the coordinate system from the tree, representative days and config.

    Each node's hours are weighted by its own representative days. A tree whose nodes were
    reduced to different numbers of days has no common ``step`` axis and is refused rather
    than truncated or padded.
    """
    nodes = np.array(tree.nodes)
    counts = {int(n): rep[int(n)].n_days for n in nodes}
    if len(set(counts.values())) != 1:
        by_count: dict[int, list[int]] = {}
        for node, count in counts.items():
            by_count.setdefault(count, []).append(node)
        raise ValueError(
            "every node of the tree must be reduced to the same number of representative "
            "days; found " + ", ".join(f"{count} days at nodes {sorted(members)[:5]}"
                                       for count, members in sorted(by_count.items())))
    n_days = counts[int(nodes[0])]
    steps = np.arange(n_days * 24)
    weights = np.vstack([np.repeat(np.asarray(rep[int(n)].weight, dtype=float), 24)
                         for n in nodes])
    return Coords(
        node=nodes,
        step=steps,
        gsize=np.arange(len(cfg.gen_catalog_kw)),
        parent=tree.parent,
        prob=pd.Series(tree.prob),
        disc=pd.Series(tree.disc),
        n_years=pd.Series(tree.n_years),
        hour_weight=xr.DataArray(weights, coords={"node": nodes, "step": steps},
                                 dims=("node", "step")),
        holds_parent=frozenset(int(n) for n in nodes
                               if not getattr(tree, "invests_at", lambda _: True)(int(n))),
    )
