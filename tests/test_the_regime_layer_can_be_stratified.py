"""The regimes of the tree can be given their exact masses rather than drawn (session 4 decies).

The 27 regimes of independent connection, growth and cost trajectories are a known set;
drawn path by path, a regime of probability 1/27 received between 26 and 46 paths of a
thousand on the bench village's seed 0. Under ``regime_sampling = "stratified"`` each regime
receives the same number of paths, the remainder going to the first ones, and carries its
exact probability as its mass. What this holds:

* the support is every regime the three draws can make, at its probability;
* each regime receives ``n // 27`` or ``n // 27 + 1`` paths and its exact mass;
* every other draw of a path is the one the Monte-Carlo layer makes for the same seed;
* the Monte-Carlo layer is untouched: no weight, masses its shares of the paths;
* the fan, which weighs every path alike, refuses the stratified layer;
* the digest the demand cache is keyed on is kept per file version and still follows it;
* the k-medoids swap, rewritten so that a tree draws in minutes, returns the medoids the
  full reassignment returned, to the bit.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

from microgrid_expansion.config import ModelConfig
from microgrid_expansion.scenarios import mc_sampler
from microgrid_expansion.scenarios.uncertainty_space import space_from_settings
from microgrid_expansion.settings import default_settings
from microgrid_expansion.tree import reduce as _reduce


@pytest.fixture(scope="module")
def space():
    return space_from_settings(default_settings())


def _cfg(layer: str, n: int = 60, seed: int = 3) -> ModelConfig:
    return ModelConfig(n_mc_paths=n, seed=seed, regime_sampling=layer)


def test_the_support_is_every_regime_at_its_probability(space) -> None:
    support = mc_sampler.regime_support(space)
    assert len(support) == 27
    assert len({r for r, _ in support}) == 27
    assert sum(p for _, p in support) == pytest.approx(1.0, abs=1e-12)
    assert all(p == pytest.approx(1.0 / 27, abs=1e-12) for _, p in support)


def test_each_regime_receives_its_share_and_its_exact_mass(space) -> None:
    raw = mc_sampler.sample_paths(_cfg("stratified", n=60), space)
    labels = [(p[0]["connection"], p[0]["trajectory"], p[0]["cost_scenario"]) for p in raw]
    counts = {}
    for label in labels:
        counts[label] = counts.get(label, 0) + 1
    assert len(counts) == 27 and set(counts.values()) <= {2, 3}
    mass = {}
    for path, label in zip(raw, labels):
        mass[label] = mass.get(label, 0.0) + path[0]["weight"]
    assert all(m == pytest.approx(1.0 / 27, abs=1e-12) for m in mass.values())
    # A regime held: every stage of a path carries the same three.
    for path in raw:
        assert len({(s["connection"], s["trajectory"], s["cost_scenario"])
                    for s in path}) == 1


def test_every_other_draw_is_the_monte_carlo_layers(space) -> None:
    stratified = mc_sampler.sample_paths(_cfg("stratified"), space)
    drawn = mc_sampler.sample_paths(_cfg("monte_carlo"), space)
    for a, b in zip(stratified, drawn):
        assert [(s["resource"], s["policy"], s["grid_connected"]) for s in a] == \
            [(s["resource"], s["policy"], s["grid_connected"]) for s in b]
        assert "weight" not in b[0]


class _Path:
    def __init__(self, regime, weight=None):
        self.weight = weight
        self.regime = regime


def test_the_masses_follow_the_weights_and_only_them(monkeypatch) -> None:
    monkeypatch.setattr(_reduce, "regime_of", lambda p: p.regime)
    monkeypatch.setattr(_reduce, "raw_stage_features",
                        lambda paths, year: np.arange(len(paths), dtype=float)[:, None])
    drawn = [_Path(("a", "x", "1"))] * 3 + [_Path(("b", "x", "1"))]
    table = _reduce.regime_table(drawn, (0, 5))
    assert list(table.mass) == [0.75, 0.25]
    weighted = ([_Path(("a", "x", "1"), 0.5 / 3)] * 3 + [_Path(("b", "x", "1"), 0.5)])
    table = _reduce.regime_table(weighted, (0, 5))
    assert list(table.mass) == pytest.approx([0.5, 0.5])


def test_the_regimes_can_be_described_without_the_climate(monkeypatch) -> None:
    """The resource and the correlation are left out of the regimes' features on request,
    and the reduction then reads the other seven channels of each milestone."""
    monkeypatch.setattr(_reduce, "regime_of", lambda p: p.regime)
    rows = np.arange(9, dtype=float)[None, :] * np.ones((4, 1))
    rows[:, 3] = [1.0, 2.0, 3.0, 4.0]           # a resource that differs path to path
    monkeypatch.setattr(_reduce, "raw_stage_features", lambda paths, year: rows.copy())
    paths = [_Path(("a", "x", "1")), _Path(("a", "x", "1")), _Path(("b", "x", "1")),
             _Path(("b", "x", "1"))]
    everything = _reduce.regime_table(paths, (0, 5, 10))
    without = _reduce.regime_table(paths, (0, 5, 10),
                                   _reduce.regime_channels("without_climate"))
    assert everything.features.shape == (2, 18) and without.features.shape == (2, 14)
    assert np.all(without.features == 0.0), "a channel the regimes share moved them apart"
    assert np.any(everything.features != 0.0)
    with pytest.raises(ValueError, match="regime_features"):
        ModelConfig(regime_features="energy").validate()


def test_the_fan_refuses_a_stratified_layer() -> None:
    with pytest.raises(ValueError, match="persistent"):
        ModelConfig(tree_mode="fan", regime_sampling="stratified").validate()
    with pytest.raises(ValueError, match="regime_sampling"):
        ModelConfig(regime_sampling="latin").validate()


def test_the_code_digest_is_kept_per_version_of_a_file(tmp_path: Path) -> None:
    from microgrid_expansion import instances

    module = tmp_path / "module.py"
    module.write_text("def f():\n    '''A docstring.'''\n    return 1\n")
    first = instances._code_digest(module)
    assert first == instances._code_digest(module)
    module.write_text("def f():\n    '''Another docstring.'''\n    return 1\n")
    os.utime(module, ns=(1, 1))
    assert instances._code_digest(module) == first, "a docstring moved the digest"
    module.write_text("def f():\n    return 2\n")
    os.utime(module, ns=(2, 2))
    assert instances._code_digest(module) != first, "a change of code kept the digest"


def _reference_kmedoids(features, k, weights):
    """The swap as it was before session 4 decies: every observation reassigned per trial."""
    from microgrid_expansion.timedomain.kmedoids import _assign, pairwise_distances

    x = np.asarray(features, dtype=float)
    n = x.shape[0]
    w = np.asarray(weights, dtype=float)
    distances = pairwise_distances(x)
    weighted = distances * w[:, None]
    medoids = [int(np.argmin(weighted.sum(axis=0)))]
    while len(medoids) < k:
        _, nearest = _assign(distances, np.array(medoids))
        gains = ((nearest[:, None] - distances) * w[:, None]).clip(min=0.0).sum(axis=0)
        gains[medoids] = -np.inf
        medoids.append(int(np.argmax(gains)))
    medoids = np.array(sorted(medoids))
    _, nearest = _assign(distances, medoids)
    best = float((w * nearest).sum())
    for _ in range(100):
        improved = False
        for position in range(medoids.size):
            for candidate in range(n):
                if candidate in medoids:
                    continue
                trial = medoids.copy()
                trial[position] = candidate
                _, trial_nearest = _assign(distances, trial)
                cost = float((w * trial_nearest).sum())
                if cost < best - 1e-12:
                    medoids, best, improved = trial, cost, True
                    break
            if improved:
                break
        if not improved:
            break
    return np.sort(medoids), best


@pytest.mark.parametrize("seed", range(6))
def test_the_faster_swap_returns_the_same_medoids(seed) -> None:
    from microgrid_expansion.timedomain.kmedoids import kmedoids

    rng = np.random.default_rng(seed)
    n, k = int(rng.integers(20, 120)), int(rng.integers(1, 9))
    features = rng.normal(size=(n, 5)) * rng.uniform(0.1, 3.0, size=5)
    weights = rng.uniform(0.5, 2.0, size=n) if seed % 2 else np.ones(n)
    medoids, inertia = _reference_kmedoids(features, k, weights)
    clustering = kmedoids(features, k, weights=weights)
    assert np.array_equal(clustering.medoids, medoids)
    assert clustering.inertia == inertia
