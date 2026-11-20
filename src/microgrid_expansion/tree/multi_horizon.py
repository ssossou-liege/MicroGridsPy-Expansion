"""Whether the fan within a regime is operational uncertainty, and the strategic nodes if so.

Below a persistent root the regime -- connection, growth and cost future -- is held along a
path, and only the climate and the year-to-year variability branch, as a fan. A multi-horizon
tree (Kaut et al., 2014) separates the two kinds of uncertainty: strategic nodes carry the
investment decisions, and each carries the operational scenarios of its period, weighted,
which inform no later draw. The reformulation is exact when the operational branching is
independent from one stage to the next and when nothing but capacity passes from a node to
its children.

Both conditions are read off the tree as built, rather than off the builder's intentions:

    independence    every node of one regime and one stage hangs the same children below it,
                    the same operating years with the same conditional weights, so that the
                    branch taken at one milestone says nothing about the next;
    state           the programme links a node to its parent through accumulated capacity
                    and the generating set alone. The pack opens every representative day at
                    a fixed charge, wear is recovered in the capital term and carries no
                    state, and the controller is simulated afresh at every node.

Under both, tying the investment of the nodes of one regime and one stage turns the tree of
operating nodes into the multi-horizon programme: the decision at a milestone is taken once
for the regime, before the year's climate is known, and is operated under every year of its
fan with that year's mass.
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from .tree_model import ScenarioTree


def year_signature(tree: ScenarioTree, node: int) -> str:
    """A digest of everything a node operates on: its hourly year and its prices."""
    data = tree.node_data[node]
    digest = hashlib.sha1()
    for array in (data.demand, data.pv_unit, data.t_amb):
        digest.update(np.ascontiguousarray(array, dtype=float).tobytes())
    digest.update(repr(sorted((k, round(float(v), 12) if isinstance(v, (int, float))
                               else str(v)) for k, v in data.costs.items())).encode())
    digest.update(repr((bool(data.grid_connected), data.trajectory, data.connection,
                        data.cost_scenario)).encode())
    return digest.hexdigest()


def regime_of(tree: ScenarioTree, node: int) -> int | None:
    """The operating-only node of year 0 a node descends from, which names its regime.

    ``None`` for the root, which belongs to no regime: it is decided before one is known.
    """
    chain = tree.ancestors(node)
    return chain[1] if len(chain) > 1 else None


def strategic_key(tree: ScenarioTree, node: int) -> tuple:
    """The strategic node a node's investment belongs to: its regime, stage and grid state."""
    return (regime_of(tree, node), tree.stage[node],
            bool(tree.node_data[node].grid_connected))


@dataclass
class FanReport:
    """What the tree says about its own fan."""

    independent: bool
    #: Groups of parents (one regime, one stage) whose children were compared.
    groups_checked: int
    #: Parents whose children differ from those of the first parent of their group.
    violations: list[dict] = field(default_factory=list)
    strategic_nodes: int = 0
    operating_nodes: int = 0


def fan_report(tree: ScenarioTree) -> FanReport:
    """Check that every parent of one regime and stage hangs the same children below it.

    The children are compared as a multiset of (operating year, conditional weight). Two
    parents with the same children are indistinguishable to everything below them, so the
    branch that led to either carries no information about what follows.
    """
    if tree.tree_mode != "persistent":
        raise ValueError("a fan nested over the whole ensemble changes regime at every "
                         "milestone; only a persistent tree separates the two kinds of "
                         "uncertainty")
    parents: dict[tuple, list[int]] = defaultdict(list)
    for node in tree.nodes:
        if tree.children[node] and tree.parent[node] is not None:
            parents[strategic_key(tree, node)].append(node)

    def children_of(node: int) -> list[tuple[str, float]]:
        mass = tree.prob[node]
        return sorted((year_signature(tree, c), round(tree.prob[c] / mass, 12))
                      for c in tree.children[node])

    violations = []
    for key, members in parents.items():
        reference = children_of(members[0])
        for other in members[1:]:
            if children_of(other) != reference:
                violations.append({"regime": key[0], "stage": key[1], "parent": other,
                                   "compared_with": members[0]})
    groups = strategic_groups(tree)
    return FanReport(independent=not violations, groups_checked=len(parents),
                     violations=violations,
                     strategic_nodes=len(set(groups.values())) + 1,
                     operating_nodes=sum(1 for n in tree.nodes if tree.operates(n)))


def strategic_groups(tree: ScenarioTree) -> dict[int, tuple]:
    """The investing nodes below the root, mapped to the strategic node they belong to.

    The root is its own strategic node and is left out, as are the nodes that invest
    nothing: they hold their parent's plant already.
    """
    return {n: strategic_key(tree, n) for n in tree.nodes
            if tree.parent[n] is not None and tree.invests_at(n)}


def tied_members(tree: ScenarioTree) -> list[list[int]]:
    """Groups of two or more investing nodes that a multi-horizon programme ties together."""
    by_key: dict[tuple, list[int]] = defaultdict(list)
    for node, key in strategic_groups(tree).items():
        by_key[key].append(node)
    return [sorted(members) for members in by_key.values() if len(members) > 1]
