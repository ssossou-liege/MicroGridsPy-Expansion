"""The design loss of the perfect pilot, and the descent that corrects its plant.

Sizing under anticipative dispatch and correcting the plant by simulation is a shortcut the
certificate is measured against. The descent that corrects it must never report a plant
dearer than the one it started from, must stop only where no single move pays, and must see
the joint move -- more array, more converter -- that the admission ceiling hides from a
search moving one coordinate at a time.
"""
from __future__ import annotations

import pytest

from microgrid_expansion.exact.design_loss import admit, descend, design_loss
from microgrid_expansion.exact.simulator import Capacities

UNITS = {"pv_kw": 0.5, "pv_ac_kw": 0.5, "battery_kwh": 5.0, "inverter_kw": 2.5}
RATINGS = (8.0, 12.0, 16.0)


def _plant(pv=10.0, pv_ac=0.0, batt=40.0, inv=10.0, gen=8.0) -> Capacities:
    return Capacities(pv_kw=pv, battery_kwh=batt, inverter_kw=inv, generator_kw=gen,
                      pv_ac_kw=pv_ac, architecture="mixed")


def _bowl(target: Capacities, ratio_dc=1.3, ratio_ac=1.0):
    """A cost with one minimum at ``target`` that refuses unwirable plants, as the oracle does."""
    def cost(plants):
        out = []
        for p in plants:
            if p.pv_kw > ratio_dc * p.inverter_kw + 1e-9 or \
                    p.pv_ac_kw > ratio_ac * p.inverter_kw + 1e-9:
                out.append(float("inf"))
                continue
            out.append(100.0 + (p.pv_kw - target.pv_kw) ** 2
                       + (p.pv_ac_kw - target.pv_ac_kw) ** 2
                       + 0.01 * (p.battery_kwh - target.battery_kwh) ** 2
                       + 0.1 * (p.inverter_kw - target.inverter_kw) ** 2
                       + 0.5 * abs(p.generator_kw - target.generator_kw))
        return out
    return cost


def test_the_converter_is_raised_by_whole_units_to_admit_the_array() -> None:
    raised = admit(_plant(pv=14.0, pv_ac=11.0, inv=10.0), 1.3, 1.0, 2.5)
    assert raised.inverter_kw == pytest.approx(12.5)
    assert raised.pv_kw <= 1.3 * raised.inverter_kw and raised.pv_ac_kw <= raised.inverter_kw
    admitted = _plant(pv=13.0, pv_ac=10.0, inv=10.0)
    assert admit(admitted, 1.3, 1.0, 2.5) is admitted


def test_the_descent_never_ends_dearer_than_it_started() -> None:
    start = _plant(pv=4.0, batt=10.0, inv=5.0, gen=16.0)
    cost = _bowl(_plant(pv=6.5, pv_ac=3.0, batt=55.0, inv=7.5, gen=8.0))
    result = descend(start, cost, UNITS, RATINGS, 1.3, 1.0)
    assert result.value <= result.start_value
    assert result.value == pytest.approx(cost([result.design])[0])


def test_the_descent_stops_where_no_single_move_pays() -> None:
    """At the end, every one-coordinate step at the finest scale costs at least as much."""
    target = _plant(pv=6.5, pv_ac=3.0, batt=55.0, inv=7.5, gen=8.0)
    cost = _bowl(target)
    result = descend(_plant(pv=2.0, batt=0.0, inv=2.5, gen=16.0), cost, UNITS, RATINGS,
                     1.3, 1.0)
    from microgrid_expansion.exact.design_loss import _stepped
    for field in ("pv_kw", "pv_ac_kw", "battery_kwh", "inverter_kw", "generator_kw"):
        for direction in (+1, -1):
            moved = admit(_stepped(result.design, field, direction, UNITS.get(field, 0.0),
                                   RATINGS), 1.3, 1.0, 2.5)
            assert cost([moved])[0] >= result.value - 1e-9


def test_the_descent_sees_the_move_the_admission_ceiling_hides() -> None:
    """From a plant on the ceiling, more array is reached only with more converter."""
    start = _plant(pv=13.0, pv_ac=0.0, batt=40.0, inv=10.0)     # 13.0 = 1.3 x 10.0
    target = _plant(pv=19.5, pv_ac=0.0, batt=40.0, inv=15.0)
    result = descend(start, _bowl(target), UNITS, RATINGS, 1.3, 1.0)
    assert result.design.pv_kw > start.pv_kw
    assert result.design.inverter_kw > start.inverter_kw


def test_the_two_losses_are_differences_on_one_oracle() -> None:
    """Measured from a certified optimum, neither loss is negative and the check gains nothing."""
    certified = _plant(pv=6.5, pv_ac=3.0, batt=55.0, inv=7.5, gen=8.0)
    perfect_pilot = _plant(pv=6.0, pv_ac=3.0, batt=40.0, inv=7.5, gen=8.0)
    cost = _bowl(certified)
    record = design_loss(certified, perfect_pilot, cost, UNITS, RATINGS, 1.3, 1.0)
    assert record["design_loss_usd_yr"] == pytest.approx(
        cost([perfect_pilot])[0] - cost([certified])[0])
    assert record["design_loss_usd_yr"] >= 0.0
    assert record["adjusted_loss_usd_yr"] >= 0.0
    assert record["adjusted_loss_usd_yr"] <= record["design_loss_usd_yr"]
    assert record["descent_from_certified_gain_usd_yr"] == pytest.approx(0.0)
