"""The layer of regimes, seed to seed: which three the tree keeps, and what it costs.

The 27 regimes of the bench village (three connection, three growth and three cost
trajectories, each equiprobable and drawn independently) are a known, finite set. Until
session 4 decies they were drawn path by path, about 37 paths each out of a thousand, and
three of them were then chosen by weighted k-medoids over their means; the three kept
changed from one seed to the next, and with them the root and the expected cost. Kaut and
Wallace (2007, sections 3.1 and 3.3): a construction without randomness has no stability
problem, and where a tree is sampled the first suspect is the sampling. This module asks how
much of the spread across seeds comes from that layer (section 14, point 44 of the design).

``diagnose`` draws the trees alone, no programme and no descent, for a list of seeds under
both layers (``ModelConfig.regime_sampling``): per seed, the regimes kept and their masses,
the distortion of the tree, and how the clustering of the regimes into branches lies along
each axis.

``spread`` reads two seed studies of the free tree (``seed_spread tree``), one per layer, and
reports for each the root under the controller and the expected cost: mean, standard
deviation and Student interval at 95 %, the share of the root's variance the stratified
layer removes with the F interval of the ratio, and the paired differences seed by seed.
The two layers share every draw of a seed but the regime's (``scenarios.mc_sampler``), so a
paired difference is a comparison on common random numbers (Mak, Morton and Wood 1999),
though the regimes themselves differ between the two trees.

Run with::

    python -m microgrid_expansion.exact.regime_layer diagnose --seeds 0-19 --workers 4
    python -m microgrid_expansion.exact.regime_layer spread --monte-carlo A.json --stratified B.json
"""
from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

#: The three axes of a regime, in the order ``tree.reduce.regime_of`` reads them.
AXES = ("connection", "growth", "cost")
LAYERS = ("monte_carlo", "stratified")


def _seeds(text: str) -> list[int]:
    """``0-19`` or ``0,3,5`` or a mix of both."""
    out: list[int] = []
    for part in text.split(","):
        if "-" in part:
            low, high = part.split("-")
            out.extend(range(int(low), int(high) + 1))
        elif part:
            out.append(int(part))
    return sorted(set(out))


def axis_reading(table, reduction) -> dict:
    """How the branches lie along each axis.

    ``kept`` is the set of values the representatives take; ``purity`` the mass of the
    regimes whose value on the axis is their representative's. A clustering that splits the
    regimes along one axis has a purity of one on it, and its representatives take as many
    values as there are branches.
    """
    reps = [table.regimes[r] for r in reduction.representatives]
    out = {}
    for k, axis in enumerate(AXES):
        own = np.array([table.regimes[i][k]
                        == reps[int(reduction.assignment[i])][k]
                        for i in range(len(table.regimes))], dtype=float)
        purity = float((table.mass * own).sum() / table.mass.sum())
        out[axis] = {"kept": sorted({r[k] for r in reps}),
                     "purity": round(purity, 4),
                     "separated": bool(purity > 1.0 - 1e-9
                                       and len({r[k] for r in reps}) == len(reps))}
    return out


def diagnose_one(task: tuple[int, str, str, int]) -> dict:
    """One seed's tree under one layer, drawn and read but never solved."""
    from ..scenarios.assemble import sample_scenario_paths
    from ..scenarios.uncertainty_space import space_from_settings
    from ..tree import reduce as _reduce
    from ..tree.build_tree import build_tree
    from .seed_spread import configuration, project, regimes_of

    seed, layer, site, n_paths = task
    started = time.perf_counter()
    settings = project(site, False)
    # The sampled layer is this study's question (session 4 decies), not the default since
    # session 4 quindecies.
    cfg = configuration(site, seed, settings, "highs", 64, n_paths, regime_sampling=layer,
                        regime_reduction="sampled")
    paths = sample_scenario_paths(cfg, space_from_settings(settings), settings)
    table = _reduce.regime_table(paths, cfg.stage_years)
    reduction = _reduce.reduce_regimes(table, cfg.regime_branches)
    tree = build_tree(paths, cfg)
    kept = regimes_of(tree)
    for branch, row in zip(reduction.representatives, kept):
        if tuple(table.regimes[branch]) != (row["connection"], row["growth"], row["cost"]):
            raise RuntimeError("the tree's branches are not the reduction's representatives")
    members = {}
    for b, rep in enumerate(reduction.representatives):
        label = "/".join(table.regimes[rep])
        members[label] = sorted("/".join(table.regimes[i])
                                for i in range(len(table.regimes))
                                if int(reduction.assignment[i]) == b)
    return {
        "seed": seed, "layer": layer,
        "kept": kept,
        "members": members,
        "axes": axis_reading(table, reduction),
        "all_three_connections_kept": sorted({r["connection"] for r in kept})
        == ["central", "high", "low"],
        "regime_masses": {"min": float(table.mass.min()), "max": float(table.mass.max()),
                          "count": len(table.regimes)},
        "paths_per_regime": {"min": int(min(len(m) for m in table.members)),
                             "max": int(max(len(m) for m in table.members))},
        "distortion": tree.distortion,
        "seconds": round(time.perf_counter() - started, 1),
    }


def _kept_key(row: dict) -> str:
    return " + ".join(sorted("/".join((k["connection"], k["growth"], k["cost"]))
                             for k in row["kept"]))


def summarise_diagnosis(rows: list[dict]) -> dict:
    """What holds across seeds, per layer."""
    out = {}
    for layer in LAYERS:
        mine = [r for r in rows if r["layer"] == layer]
        if not mine:
            continue
        triples = Counter(_kept_key(r) for r in mine)
        singles = Counter("/".join((k["connection"], k["growth"], k["cost"]))
                          for r in mine for k in r["kept"])
        out[layer] = {
            "seeds": len(mine),
            "seeds_keeping_the_three_connections": sum(r["all_three_connections_kept"]
                                                       for r in mine),
            "distinct_sets_kept": len(triples),
            "most_frequent_set": triples.most_common(1)[0],
            "regimes_kept_most_often": singles.most_common(6),
            "seeds_separating_each_axis": {a: sum(r["axes"][a]["separated"] for r in mine)
                                           for a in AXES},
            "mean_purity": {a: round(float(np.mean([r["axes"][a]["purity"] for r in mine])),
                                     4) for a in AXES},
            "distortion_mean": {
                key: round(float(np.mean([r["distortion"][key] for r in mine])), 4)
                for key in ("regime", "coverage", "plausibility")},
        }
    return out


# ------------------------------------------------------------------ the spread of seeds
def student(values: list[float]) -> dict:
    """Mean, standard deviation and the Student interval at 95 % of a small sample."""
    from scipy import stats

    x = np.asarray(values, dtype=float)
    n = x.size
    mean = float(x.mean())
    sd = float(x.std(ddof=1)) if n > 1 else 0.0
    half = float(stats.t.ppf(0.975, n - 1) * sd / np.sqrt(n)) if n > 1 else float("nan")
    return {"n": n, "mean": mean, "sd": sd, "ci95": [mean - half, mean + half],
            "min": float(x.min()), "max": float(x.max())}


def variance_ratio(stratified: list[float], monte_carlo: list[float]) -> dict:
    """The share of the variance the stratified layer removes, with the F interval at 95 %.

    The ratio of the two sample variances is F-distributed under normal draws; five seeds a
    side give four degrees of freedom each, so the interval is wide and is reported with
    the point.
    """
    from scipy import stats

    a, b = np.asarray(stratified, float), np.asarray(monte_carlo, float)
    va, vb = float(a.var(ddof=1)), float(b.var(ddof=1))
    if vb == 0.0:
        return {"ratio": None, "share_removed": None, "ratio_ci95": None}
    ratio = va / vb
    da, db = a.size - 1, b.size - 1
    low = ratio / float(stats.f.ppf(0.975, da, db))
    high = ratio / float(stats.f.ppf(0.025, da, db))
    return {"ratio": ratio, "share_removed": 1.0 - ratio,
            "ratio_ci95": [low, high], "share_removed_ci95": [1.0 - high, 1.0 - low]}


def _field(root: dict) -> float:
    return float(root["pv_kw"]) + float(root.get("pv_ac_kw", 0.0))


def seed_readings(stored: dict) -> dict[int, dict]:
    """Per seed: the root under the controller and both expected costs."""
    out = {}
    for seed, row in stored.get("seeds", {}).items():
        free = row.get("free")
        if not free:
            continue
        auto, prog = free["automaton"], free["programme"]
        root = auto["root"]
        out[int(seed)] = {
            "field_kwp": _field(root), "battery_kwh": float(root["battery_kwh"]),
            "inverter_kw": float(root["inverter_kw"]),
            "generator_kw": float(root["generator_kw"]),
            "expected_cost_usd": float(auto["expected_usd"]),
            "programme_usd": float(prog["expected_usd"]),
            "programme_root_field_kwp": _field(prog["root"]),
            "regimes": [(r["connection"], r["growth"], r["cost"], r["mass"])
                        for r in row.get("tree", {}).get("regimes", [])],
            "seconds": row.get("seconds_total")}
    return out


QUANTITIES = ("field_kwp", "battery_kwh", "inverter_kw", "expected_cost_usd",
              "programme_usd", "programme_root_field_kwp")


def spread(monte_carlo: dict, stratified: dict) -> dict:
    """Both layers' spread across seeds, the variance removed and the paired differences."""
    from scipy import stats

    layers = {"monte_carlo": seed_readings(monte_carlo),
              "stratified": seed_readings(stratified)}
    out: dict = {"layers": {}, "variance": {}, "paired": {}}
    for layer, rows in layers.items():
        out["layers"][layer] = {
            "seeds": sorted(rows),
            "by_seed": rows,
            **{q: student([rows[s][q] for s in sorted(rows)]) for q in QUANTITIES}}
    for q in QUANTITIES:
        a = [layers["stratified"][s][q] for s in sorted(layers["stratified"])]
        b = [layers["monte_carlo"][s][q] for s in sorted(layers["monte_carlo"])]
        if len(a) > 1 and len(b) > 1:
            out["variance"][q] = variance_ratio(a, b)
        common = sorted(set(layers["stratified"]) & set(layers["monte_carlo"]))
        if len(common) > 1:
            d = [layers["stratified"][s][q] - layers["monte_carlo"][s][q] for s in common]
            reading = student(d)
            reading["p_value"] = (float(stats.ttest_1samp(d, 0.0).pvalue)
                                  if np.std(d) > 0 else None)
            out["paired"][q] = reading
    return out


def main(argv: list[str] | None = None) -> int:
    from ..paths import RESULTS_DIR
    from .tree_value import _head

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="question", required=True)
    d = sub.add_parser("diagnose", help="draw the trees alone and read their regimes")
    d.add_argument("--site", default="Samionta")
    d.add_argument("--seeds", default="0-19")
    d.add_argument("--layers", nargs="+", default=list(LAYERS), choices=LAYERS)
    d.add_argument("--mc-paths", type=int, default=1000)
    d.add_argument("--workers", type=int, default=4,
                   help="processes drawing trees at once; a draw holds about 1.2 GB")
    d.add_argument("--out", type=Path,
                   default=RESULTS_DIR / "summary_regime_layer_samionta.json")
    s = sub.add_parser("spread", help="the spread of two seed studies, one per layer")
    s.add_argument("--monte-carlo", type=Path, required=True)
    s.add_argument("--stratified", type=Path, required=True)
    s.add_argument("--out", type=Path,
                   default=RESULTS_DIR / "summary_regime_layer_spread_samionta.json")
    args = parser.parse_args(argv)

    if args.out.exists():
        stored = json.loads(args.out.read_text())
    else:
        stored = {}
    if args.question == "diagnose":
        tasks = [(seed, layer, args.site, args.mc_paths)
                 for seed in _seeds(args.seeds) for layer in args.layers]
        rows = {f"{r['layer']}_{r['seed']}": r
                for r in stored.get("by_seed", {}).values()}
        todo = [t for t in tasks if f"{t[1]}_{t[0]}" not in rows]
        started = time.perf_counter()
        with ProcessPoolExecutor(max_workers=max(1, args.workers)) as pool:
            for row in pool.map(diagnose_one, todo):
                rows[f"{row['layer']}_{row['seed']}"] = row
                print(f"  seed {row['seed']:>2} {row['layer']:<11} {_kept_key(row)} "
                      f"({row['seconds']:.0f} s)", flush=True)
                record = {"commit": _head(), "site": args.site, "n_mc_paths": args.mc_paths,
                          "by_seed": dict(sorted(rows.items())),
                          "summary": summarise_diagnosis(list(rows.values())),
                          "seconds": round(time.perf_counter() - started, 1)}
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(json.dumps(record, indent=2, default=str))
        print(f"written {args.out}")
        return 0
    record = {"commit": _head(),
              "sources": {"monte_carlo": str(args.monte_carlo),
                          "stratified": str(args.stratified)},
              **spread(json.loads(args.monte_carlo.read_text()),
                       json.loads(args.stratified.read_text()))}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(record, indent=2, default=str))
    print(f"written {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
