"""Each generating set burns on its own fuel line in every relaxation (session 4 decies).

The price of the controller is the gap to an information relaxation. The line below the
whole catalogue relaxed the fuel model as well: an 8 kW set burnt on the 12 kW set's line,
its commitment scaled to the 16 kW set. Under ``fuel_line = "own"`` each set the relaxation
may install is chosen by a binary and burns on its own minorant. What this holds:

* each set's line lies below its consumption over its whole operating range, which is what
  Proposition 1 needs of the set installed;
* the bound of a box on the sets' own lines never falls below the catalogue's, and never
  rises above the controller's cost of a plant of the box;
* choosing the set by a binary gives exactly the least of one solve per set;
* the tree's programme on the own lines is no cheaper than on the catalogue's, and only
  the set a node installs produces there;
* the six certificates of year 4 computed again keep their plant and its cost under the
  controller to the cent, and their relaxation rises inside the bracket the decomposition
  of session 4 nonies gave for it.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest

from microgrid_expansion.config import ModelConfig
from microgrid_expansion.exact.certify import (_evaluate_rule, _generator_catalogue,
                                               oracle_parts)
from microgrid_expansion.exact.lower_bound import (CapacityBox, cost_optimal_dispatch,
                                                   fuel_minorant)
from microgrid_expansion.exact.simulator import Capacities, GeneratorModel
from microgrid_expansion.instances import SiteYear
from microgrid_expansion.model import build_model
from microgrid_expansion.paths import RESULTS_DIR
from microgrid_expansion.settings import default_settings
from microgrid_expansion.solve import solve
from microgrid_expansion.timedomain.rep_days import RepDays
from microgrid_expansion.tree.tree_model import NodeData, ScenarioTree


@pytest.fixture(scope="module")
def year() -> SiteYear:
    days = 30
    hours = np.arange(24 * days)
    hour = hours % 24
    rng = np.random.default_rng(1)
    cloud = np.repeat(rng.uniform(0.4, 1.0, days), 24)
    sun = np.clip(np.sin((hour - 6) / 12 * np.pi), 0.0, None) * 0.85 * cloud
    demand = (0.6 + np.where((hour >= 18) & (hour < 23), 3.0, 0.0)
              + np.where((hour >= 9) & (hour < 13), 2.0, 0.0))
    return SiteYear(site="synthetic", year=2026, demand_kw=demand, specific_yield=sun,
                    t_amb_c=np.full(hours.size, 27.0), usable_fraction=np.ones(hours.size),
                    self_discharge=np.zeros(hours.size), trajectory="central",
                    maturity_months=48, seed=0)


@pytest.fixture(scope="module")
def parts():
    settings = default_settings()
    settings.solver.name = "highs"
    return settings, oracle_parts(settings, "mixed")


def _bound(year, box, parts, fuel_line, ratings=None) -> float:
    settings, (economics, battery, generator, _c, _a) = parts
    n = year.demand_kw.size
    return cost_optimal_dispatch(
        year, box, economics, battery, generator, weights=np.full(n, 8760.0 / n),
        solver="highs", terminal="free", initial_soc_fraction=battery.initial_soc_fraction,
        coupling=settings.coupling, fuel_line=fuel_line, generator_ratings=ratings).bound


#: Boxes over the synthetic year's lattice: a wide one, narrower ones, one pinned.
BOXES = [
    dict(pv_kw=(0.0, 12.0), battery_kwh=(0.0, 30.0), inverter_kw=(2.5, 7.5),
         generator_kw=(8.0, 16.0), pv_ac_kw=(0.0, 6.0)),
    dict(pv_kw=(4.0, 8.0), battery_kwh=(10.0, 20.0), inverter_kw=(5.0, 5.0),
         generator_kw=(8.0, 12.0), pv_ac_kw=(0.0, 3.0)),
    dict(pv_kw=(2.0, 4.0), battery_kwh=(0.0, 10.0), inverter_kw=(2.5, 5.0),
         generator_kw=(12.0, 16.0), pv_ac_kw=(0.0, 2.0)),
    dict(pv_kw=(6.5, 6.5), battery_kwh=(20.0, 20.0), inverter_kw=(5.0, 5.0),
         generator_kw=(8.0, 8.0), pv_ac_kw=(1.5, 1.5)),
]


def _plants_in(box: dict, settings) -> list[Capacities]:
    """A grid of plants inside the box, its corners included."""
    ratings = [g.rating_kw for g in settings.generators
               if box["generator_kw"][0] <= g.rating_kw <= box["generator_kw"][1]]
    out = []
    for pv in np.unique(np.linspace(*box["pv_kw"], 3)):
        for ac in np.unique(np.linspace(*box["pv_ac_kw"], 2)):
            for batt in np.unique(np.linspace(*box["battery_kwh"], 3)):
                for inv in np.unique(np.linspace(*box["inverter_kw"], 2)):
                    if pv > settings.coupling.dc_ac_ratio_max * inv + 1e-9 \
                            or ac > settings.coupling.ac_ratio_max * inv + 1e-9:
                        continue
                    for rating in ratings:
                        out.append(Capacities(pv_kw=float(pv), pv_ac_kw=float(ac),
                                              battery_kwh=float(batt),
                                              inverter_kw=float(inv),
                                              generator_kw=float(rating),
                                              architecture="mixed"))
    return out


def test_each_sets_line_lies_below_its_consumption_on_its_whole_range() -> None:
    settings = default_settings()
    price = settings.economics.diesel_price_usd_l
    for spec in settings.generators:
        unit = GeneratorModel.from_spec(spec, price)
        intercept, slope = fuel_minorant(unit, spec.rating_kw)
        outputs = np.linspace(spec.min_load_fraction * spec.rating_kw, spec.rating_kw, 4001)
        litres = np.asarray(unit.fuel_litres(outputs, spec.rating_kw), dtype=float)
        assert np.all(intercept + slope * outputs <= litres + 1e-9), spec.rating_kw
        # A tangent, not a line far below: it touches the curve inside the range.
        assert float(np.min(litres - intercept - slope * outputs)) < 1e-6, spec.rating_kw


@pytest.mark.parametrize("index", range(len(BOXES)))
def test_the_own_bound_lies_between_the_catalogues_and_the_controller(year, parts,
                                                                      index) -> None:
    settings, (economics, battery, generator, controller, annualised) = parts
    box = CapacityBox(architecture="mixed", **BOXES[index])
    own = _bound(year, box, parts, "own")
    catalogue = _bound(year, box, parts, "catalogue")
    assert own >= catalogue - 1e-6 * max(abs(catalogue), 1.0), (
        "the sets' own lines gave a bound below the catalogue's line")
    catalogue_units = _generator_catalogue(settings.generators,
                                           settings.economics.diesel_price_usd_l)
    least = min(_evaluate_rule(year, plant, economics, battery, generator, controller,
                               annualised, None, settings.coupling, catalogue_units)
                for plant in _plants_in(BOXES[index], settings))
    assert own <= least + 1e-6 * max(abs(least), 1.0), (
        f"the bound {own:.2f} exceeds the controller's {least:.2f} at a plant of its box")


def test_the_binary_choice_is_the_least_of_one_solve_per_set(year, parts) -> None:
    box = BOXES[0]
    chosen = _bound(year, CapacityBox(architecture="mixed", **box), parts, "own")
    each = [_bound(year, CapacityBox(architecture="mixed",
                                     **{**box, "generator_kw": (r, r)}), parts, "own")
            for r in (8.0, 12.0, 16.0)]
    assert chosen == pytest.approx(min(each), rel=2e-4)


def test_a_box_names_the_sets_it_holds(year, parts) -> None:
    """A lattice off the catalogue is bounded over its own sets, not the catalogue's."""
    settings, (economics, battery, generator, controller, annualised) = parts
    box = dict(BOXES[1], generator_kw=(5.0, 10.0))
    bound = _bound(year, CapacityBox(architecture="mixed", **box), parts, "own",
                   ratings=(5.0, 10.0))
    for rating in (5.0, 10.0):
        alone = _bound(year, CapacityBox(architecture="mixed",
                                         **{**box, "generator_kw": (rating, rating)}),
                       parts, "own", ratings=(rating,))
        assert bound <= alone * (1 + 2e-4) + 1e-6


# ------------------------------------------------------------------ the tree's programme
HOURS = np.arange(24)
SHAPE = 3.0 * (1.0 + 1.5 * np.exp(-0.5 * ((HOURS - 19) / 2.0) ** 2))
SUN = np.clip(np.sin(np.pi * (HOURS - 6) / 12.0), 0.0, None)
COSTS = {"capex_pv": 650.0, "capex_batt": 280.0, "capex_inv": 300.0, "capex_ge": 450.0,
         "capex_conv_ac": 120.0, "fuel_price": 1.1}


def _tree() -> tuple[ScenarioTree, dict[int, RepDays]]:
    year = np.zeros(8760)
    node = lambda: NodeData(demand=year, pv_unit=year, t_amb=year, costs=dict(COSTS),
                            resource="ssp2", policy=0.0)
    tree = ScenarioTree(nodes=[0, 1, 2], stage={0: 0, 1: 1, 2: 1},
                        parent={0: None, 1: 0, 2: 0}, children={0: [1, 2], 1: [], 2: []},
                        prob={0: 1.0, 1: 0.6, 2: 0.4}, disc={0: 1.0, 1: 0.62, 2: 0.62},
                        n_years={0: 5, 1: 15, 2: 15}, leaves=[1, 2],
                        node_data={n: node() for n in (0, 1, 2)}, tree_mode="fan")
    days = {0: ((200.0, 100.0, 65.0), (0.8, 1.0, 1.6), (1.0, 0.6, 0.3)),
            1: ((40.0, 120.0, 205.0), (1.0, 1.3, 2.2), (1.0, 0.7, 0.4)),
            2: ((330.0, 30.0, 5.0), (0.9, 1.2, 2.0), (0.9, 0.5, 0.2))}
    rep = {n: RepDays(weight=np.asarray(w, dtype=float),
                      demand=np.vstack([s * SHAPE for s in scale]),
                      specific_yield=np.vstack([c * SUN for c in sun]),
                      t_amb_c=np.full((3, 24), 25.0), usable_fraction=np.ones((3, 24)),
                      self_discharge=np.full((3, 24), 1e-4), medoid_days=np.arange(3),
                      labels=np.zeros(int(sum(w)), dtype=int))
           for n, (w, scale, sun) in days.items()}
    return tree, rep


def _programme(fuel_line: str):
    settings = default_settings()
    settings.solver.name = "highs"
    cfg = ModelConfig(site="Samionta", n_rep_days=3, stage_years=(0, 5), branching=(1, 2),
                      seed=0, solver="highs", fuel_line=fuel_line,
                      horizon_years=settings.economics.horizon_years,
                      discount_rate=settings.economics.discount_rate)
    tree, rep = _tree()
    programme = build_model(tree, rep, cfg, architecture=settings.coupling.architectures()[0],
                            settings=settings)
    return programme, solve(programme, settings, solver="highs"), cfg


def test_the_programme_on_own_lines_is_no_cheaper_and_burns_the_installed_set() -> None:
    own, solved_own, cfg = _programme("own")
    _, solved_catalogue, _ = _programme("catalogue")
    assert solved_own.objective >= solved_catalogue.objective * (1 - 1e-4) - 1e-6
    produced = own.variables["p_set"].solution
    installed = own.variables["z_ge"].solution
    assert float(produced.sum()) > 0.0, "the set never ran: the test says nothing"
    for node in own.coords.node:
        for k in range(len(cfg.gen_catalog_kw)):
            if float(installed.sel(node=int(node), gsize=k)) < 0.5:
                assert float(produced.sel(node=int(node), gsize=k).sum()) <= 1e-6, (
                    f"a set node {node} does not install produced")


# ------------------------------------------------------------- the certificates of year 4
SITES, CONNECTIONS = ("samionta", "gbowele"), ("low", "central", "high")
#: Since session 4 undecies the certificates on the own lines hold the canonical names, and
#: those on the catalogue's line, with the decomposition that gave the bracket, are archived.
ARCHIVE = RESULTS_DIR / "superseded" / "2026-11-24_before_own_fuel_lines"
#: The certificates on the own lines, under the reference rule and the old bases, archived in
#: their turn when the inverters' strategy became the default (session 4 terdecies).
OWN_LINES = RESULTS_DIR / "superseded" / "2026-11-26_before_inverter_strategy"


def _stored(path) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None


@pytest.mark.parametrize("site", SITES)
@pytest.mark.parametrize("connection", CONNECTIONS)
def test_the_certificates_keep_their_plant_and_their_relaxation_rises(site,
                                                                      connection) -> None:
    stem = f"summary_certification_{site}_central_mixed_m48_voll1_c{connection}"
    old, new = _stored(ARCHIVE / f"{stem}.json"), _stored(OWN_LINES / f"{stem}.json")
    decomposition = _stored(ARCHIVE / "summary_price_decomposition_year4.json")
    assert old is not None and new is not None and decomposition is not None, (
        "the certificates on both lines, and the decomposition, are stored in the archives")
    assert new["fuel_line"] == "own" and old.get("fuel_line", "catalogue") == "catalogue"
    assert new["design"] == old["design"], "the plant under the controller moved"
    assert new["z_rule_usd_yr"] == pytest.approx(old["z_rule_usd_yr"], abs=0.005)
    assert new["z_opt_usd_yr"] >= old["z_opt_usd_yr"] - 0.005, "the relaxation fell"
    low, high = decomposition["certificates"][f"{site}_{connection}"][
        "price_on_own_lines_pct_between"]
    reading = decomposition["certificates"][f"{site}_{connection}"]
    denominator = (old["z_opt_usd_yr"]
                   - reading["costs"]["pilot_at_its_optimum"]["lines_usd_yr"][
                       "standing_and_fixed"])
    price = 100.0 * (new["z_rule_usd_yr"] - new["z_opt_usd_yr"]) / denominator
    assert low - 0.01 <= price <= high + 0.01, (
        f"the price on the own lines, {price:.2f} % of the old denominator, lies outside "
        f"the bracket [{low:.2f}, {high:.2f}]")
