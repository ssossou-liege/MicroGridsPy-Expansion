"""The split of the field between the two buses is a rule, tested where it is used.

The certificate of one year and the nodal bound derive the split: the battery's bus filled
to what the hybrid inverter's trackers admit, the rest on the load's bus (point 40 of
section 14 of the design). ``exact.split_rule`` tests that rule at a certificate's plant and
its runners-up against every layout of the field in whole modules. What this holds:

* the lattice the check walks is the certificate's, plant for plant;
* every whole-module layout the two converters admit is tried, and only those;
* the rule is not a theorem of the model: with the hybrid inverter saturated in daylight a
  field moved off the battery's bus serves the load the inverter cannot, and the check
  reports the failure rather than absorbing it;
* where the inverter has room, the rule holds and the check says so.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from microgrid_expansion.exact import split_rule
from microgrid_expansion.exact.certify import Lattice, _generator_catalogue, oracle_parts
from microgrid_expansion.exact.design_loss import RebuiltYear
from microgrid_expansion.exact.simulator import Capacities
from microgrid_expansion.instances import SiteYear
from microgrid_expansion.settings import default_settings


def _year(mill_kw: float, days: int = 60) -> SiteYear:
    """A synthetic year: a clear-sky sun, a mill at midday, a small evening load."""
    hours = np.arange(24 * days)
    hour = hours % 24
    sun = np.clip(np.sin((hour - 6) / 12 * np.pi), 0.0, None) * 0.85
    demand = (np.where((hour >= 10) & (hour < 15), mill_kw, 0.0)
              + np.where((hour >= 18) & (hour < 22), 2.0, 0.3))
    return SiteYear(site="synthetic", year=2026, demand_kw=demand, specific_yield=sun,
                    t_amb_c=np.full(hours.size, 27.0), usable_fraction=np.ones(hours.size),
                    self_discharge=np.zeros(hours.size), trajectory="central",
                    maturity_months=48, seed=0)


def _rebuilt(year: SiteYear) -> RebuiltYear:
    settings = default_settings()
    economics, battery, generator, controller, annualised = oracle_parts(settings, "mixed")
    payload = (year, economics, battery, generator, controller, annualised, None,
               settings.coupling,
               _generator_catalogue(settings.generators,
                                    settings.economics.diesel_price_usd_l))
    return RebuiltYear(path=Path("synthetic.json"),
                       stored={"site": "synthetic", "connection": {"trajectory": "central"},
                               "lattice_size": None, "design": None,
                               "z_rule_usd_yr": float("nan")},
                       settings=settings, built=SimpleNamespace(instance=year),
                       payload=payload, units={"pv_kw": settings.photovoltaic.unit_kw},
                       ratings=[g.rating_kw for g in settings.generators])


def _cost(rebuilt: RebuiltYear):
    from microgrid_expansion.exact.certify import _evaluate_rule

    return lambda plants: [_evaluate_rule(rebuilt.payload[0], p, *rebuilt.payload[1:])
                           for p in plants]


def test_the_lattice_walked_is_the_certificate_s() -> None:
    lattice = Lattice(pv_unit_kw=0.5, batt_unit_kwh=5.0, inv_unit_kw=2.5,
                      generator_ratings=(8.0, 12.0), n_pv=(0, 30), n_batt=(0, 4),
                      n_inv=(1, 5))
    plants = split_rule.lattice_plants(lattice)
    assert len(plants) == lattice.size
    ratio = default_settings().coupling.dc_ac_ratio_max
    assert all(p.pv_kw == pytest.approx(min(p.pv_kw + p.pv_ac_kw, ratio * p.inverter_kw))
               for p in plants), "a plant of the walk was not split by the rule"


def test_every_whole_module_layout_is_tried_and_only_those() -> None:
    coupling = default_settings().coupling
    plant = Capacities(pv_kw=16.25, pv_ac_kw=12.25, battery_kwh=60.0, inverter_kw=12.5,
                       generator_kw=8.0)
    found = split_rule.layouts(plant, 0.5, coupling.dc_ac_ratio_max, coupling.ac_ratio_max)
    field = plant.pv_kw + plant.pv_ac_kw
    assert all(c.pv_kw + c.pv_ac_kw == pytest.approx(field) for c in found)
    assert all(abs(c.pv_kw / 0.5 - round(c.pv_kw / 0.5)) < 1e-9 for c in found)
    assert all(c.admissible(coupling.dc_ac_ratio_max, coupling.ac_ratio_max) for c in found)
    # 28.5 kWp behind 12.5 kW: the battery's bus takes 16.0 kWp at most in whole modules
    # and the load's bus 12.5 at most, which leaves a single layout, 16.0 + 12.5.
    expected = [k * 0.5 for k in range(58)
                if k * 0.5 <= coupling.dc_ac_ratio_max * 12.5 + 1e-9
                and field - k * 0.5 <= coupling.ac_ratio_max * 12.5 + 1e-9]
    assert sorted(c.pv_kw for c in found) == pytest.approx(expected)
    assert max(c.pv_kw for c in found) == pytest.approx(16.0), (
        "the rule's quarter-module was not rounded down to the last whole module")


def test_the_rule_fails_when_the_inverter_is_saturated_in_daylight() -> None:
    """Not a theorem: a midday mill behind a small inverter reverses it."""
    rebuilt = _rebuilt(_year(mill_kw=15.0))
    cost = _cost(rebuilt)
    rule = Capacities(pv_kw=13.0, pv_ac_kw=7.0, battery_kwh=40.0, inverter_kw=10.0,
                      generator_kw=8.0)
    off_ceiling = Capacities(pv_kw=12.5, pv_ac_kw=7.5, battery_kwh=40.0, inverter_kw=10.0,
                             generator_kw=8.0)
    at_rule, below = cost([rule, off_ceiling])
    assert below < at_rule - 1.0, (
        "the premise: with the inverter full at midday, a module moved to the load's bus "
        "lets the battery cover the deficit and keeps the set off")


def test_the_check_reports_a_failure_and_passes_where_the_inverter_has_room(
        monkeypatch) -> None:
    lattice = Lattice(pv_unit_kw=0.5, batt_unit_kwh=5.0, inv_unit_kw=2.5,
                      generator_ratings=(8.0,), n_pv=(38, 42), n_batt=(8, 8), n_inv=(4, 4))
    monkeypatch.setattr(split_rule, "lattice_of", lambda rebuilt: lattice)

    congested = split_rule.check_certificate(_rebuilt(_year(mill_kw=15.0)),
                                             _cost(_rebuilt(_year(mill_kw=15.0))),
                                             cheapest=3)
    assert congested["failures"] >= 1
    failed = [row for row in congested["plants"] if row["fails"]]
    assert all(row["best_layout_usd_yr"] < row["rule_usd_yr"] for row in failed)

    calm = _rebuilt(_year(mill_kw=4.0))
    passed = split_rule.check_certificate(calm, _cost(calm), cheapest=3)
    assert passed["failures"] == 0
    assert passed["plants"][0]["rule_usd_yr"] == pytest.approx(
        min(row["rule_usd_yr"] for row in passed["plants"]))
    low, high = passed["buildable_optimum_between_usd_yr"]
    assert low <= high + 1e-9
