"""The price of the controller, decomposed term by term, adds up to the price.

``exact.price_decomposition`` reads four costs on a certificate's year: the certified plant
under the controller (A), the same plant under the perfect pilot on its own set's fuel line
(B_own) and on the catalogue's line the certificate's relaxation uses (B_cat), and the
perfect pilot's plant under that relaxation (C). What this holds, on a synthetic year:

* each cost is the sum of its lines, and A is the certificate's own oracle to the cent;
* the three steps, dispatch, fuel line and plant, add up to the price exactly, line by line;
* the orderings a decomposition rests on: the controller never beats the perfect pilot on
  the same plant, the catalogue's line never costs more than the set's own, and the perfect
  pilot's optimum is no dearer than the certified plant under the same relaxation;
* under the controller the fuel beyond full load is a surcharge, never a credit.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from microgrid_expansion.exact import price_decomposition as pd
from microgrid_expansion.exact.certify import (Lattice, _best_cost_optimal,
                                               _generator_catalogue, oracle_parts)
from microgrid_expansion.exact.design_loss import RebuiltYear, _plant
from microgrid_expansion.exact.simulator import Capacities
from microgrid_expansion.instances import SiteYear
from microgrid_expansion.settings import default_settings


@pytest.fixture(scope="module")
def rebuilt() -> RebuiltYear:
    days = 30
    hours = np.arange(24 * days)
    hour = hours % 24
    rng = np.random.default_rng(1)
    cloud = np.repeat(rng.uniform(0.4, 1.0, days), 24)
    sun = np.clip(np.sin((hour - 6) / 12 * np.pi), 0.0, None) * 0.85 * cloud
    demand = (0.6 + np.where((hour >= 18) & (hour < 23), 3.0, 0.0)
              + np.where((hour >= 9) & (hour < 13), 2.0, 0.0))
    year = SiteYear(site="synthetic", year=2026, demand_kw=demand, specific_yield=sun,
                    t_amb_c=np.full(hours.size, 27.0), usable_fraction=np.ones(hours.size),
                    self_discharge=np.zeros(hours.size), trajectory="central",
                    maturity_months=48, seed=0)
    settings = default_settings()
    settings.solver.name = "highs"
    economics, battery, generator, controller, annualised = oracle_parts(settings, "mixed")
    payload = (year, economics, battery, generator, controller, annualised, None,
               settings.coupling,
               _generator_catalogue(settings.generators,
                                    settings.economics.diesel_price_usd_l))
    lattice = Lattice(pv_unit_kw=0.5, batt_unit_kwh=5.0, inv_unit_kw=2.5,
                      generator_ratings=tuple(g.rating_kw for g in settings.generators),
                      n_pv=(0, 24), n_batt=(0, 6), n_inv=(1, 3))
    # A certificate of the catalogue's line, as every one stored before session 4 decies:
    # its record carries no fuel line, and the decomposition reads it as the catalogue's.
    design_opt, z_opt, _bound, _ = _best_cost_optimal(year, lattice, None, economics,
                                                      battery, generator, annualised,
                                                      solver="highs", fuel_line="catalogue")
    certified = Capacities(pv_kw=6.5, pv_ac_kw=1.5, battery_kwh=20.0, inverter_kw=5.0,
                           generator_kw=8.0)
    stored = {"site": "synthetic", "design": _plant(certified),
              "design_opt": _plant(design_opt),
              "connection": {"trajectory": "central",
                             "connected_last_month": {"HH1": 10}},
              "z_rule_usd_yr": 0.0, "z_opt_usd_yr": z_opt, "price_abs_usd_yr": 0.0,
              "price_rel_pct": 0.0}
    return RebuiltYear(path=Path("synthetic.json"), stored=stored, settings=settings,
                       built=SimpleNamespace(instance=year), payload=payload,
                       units={"pv_kw": 0.5},
                       ratings=[g.rating_kw for g in settings.generators])


@pytest.fixture(scope="module")
def decomposed(rebuilt) -> dict:
    return pd.decompose(rebuilt)


def test_each_cost_is_the_sum_of_its_lines(decomposed) -> None:
    costs = decomposed["costs"]
    a = costs["controller_at_certified"]
    assert a["total_usd_yr"] == pytest.approx(a["evaluate_rule_usd_yr"], abs=1e-6), (
        "the controller's lines do not add up to the certificate's own oracle")
    for name in ("pilot_at_certified_own_line", "pilot_at_certified_catalogue_line",
                 "pilot_at_its_optimum"):
        assert costs[name]["total_usd_yr"] == pytest.approx(
            costs[name]["relaxation_usd_yr"], rel=1e-9, abs=1e-6), name


def test_the_steps_add_up_to_the_price_line_by_line(decomposed) -> None:
    steps = decomposed["steps_by_line_usd_yr"]
    assert sum(decomposed["steps_usd_yr"].values()) == pytest.approx(
        decomposed["price_usd_yr"], abs=1e-6)
    a = decomposed["costs"]["controller_at_certified"]["lines_usd_yr"]
    # What the price is measured against: the pilot's optimum's lines, and the solver's
    # tolerance its own line (session 4 quattuordecies, part F4).
    z = decomposed["costs"]["price_measured_against"]["lines_usd_yr"]
    for line in pd.LINES:
        assert sum(step[line] for step in steps.values()) == pytest.approx(
            a[line] - z[line], abs=1e-6), line


def test_the_reading_adds_up_to_the_price(decomposed) -> None:
    """Part-load surcharge, more diesel, the fuel line, the plant: nothing left over."""
    assert sum(decomposed["reading_usd_yr"].values()) == pytest.approx(
        decomposed["price_usd_yr"], abs=1e-6)
    assert sum(decomposed["reading_points_of_price"].values()) == pytest.approx(
        decomposed["price_pct"], abs=1e-9)


def test_the_orderings_the_decomposition_rests_on(decomposed) -> None:
    costs = decomposed["costs"]
    a = costs["controller_at_certified"]["total_usd_yr"]
    own = costs["pilot_at_certified_own_line"]["total_usd_yr"]
    cat = costs["pilot_at_certified_catalogue_line"]["total_usd_yr"]
    opt = costs["pilot_at_its_optimum"]["total_usd_yr"]
    assert a >= own - 1e-6, "the controller beat the perfect pilot on the same plant"
    assert own >= cat - 1e-6, "the catalogue's line cost more than the set's own"
    assert cat >= opt * (1 - 1e-4) - 1e-6, (
        "the perfect pilot's optimum over the lattice is dearer than a plant of it")
    assert opt == pytest.approx(decomposed["stored_z_opt_usd_yr"], rel=2e-4)


def test_the_controller_pays_a_surcharge_at_part_load(decomposed) -> None:
    a = decomposed["costs"]["controller_at_certified"]
    if a["generator_kwh"] > 0:
        assert a["lines_usd_yr"]["fuel_beyond_full_load"] >= -1e-9
        assert a["fuel_l_kwh"] >= a["full_load_l_kwh"] - 1e-12
    cat = decomposed["costs"]["pilot_at_certified_catalogue_line"]
    assert cat["fuel_l_kwh"] <= cat["full_load_l_kwh"] + 1e-12, (
        "a relaxation's fuel line lay above the installed set's full-load consumption")
