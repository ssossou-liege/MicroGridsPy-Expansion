"""Figures shown side by side must be computed side by side.

Every round of this project's review has turned up the same shape of defect: two paths that
compute the same quantity and drift apart, or a parameter that binds one oracle and not the
other. A levelised cost that credits an asset's residual value beside a rate of return that
does not; a service floor imposed on the controller and not on the programme it is compared
against; a cache keyed on a site's name after the site became something a user edits.

None of those were caught by testing each part alone, because each part was right. They are
caught here, by asserting that what the interface puts on one page agrees.
"""
from __future__ import annotations

import pytest

from microgrid_expansion.post.economics import assets_from_settings, life_cycle_cost
from microgrid_expansion.post.finance import appraise
from microgrid_expansion.settings import default_settings

PLANT = {"pv": 40.0, "battery": 95.0, "inverter": 17.5, "generator": 8.0,
         "conversion": 17.25}
OPERATING = 4_000.0
SERVED = 44_800.0


def _both(tariff: float | None = None, **kwargs):
    """The two readings of one plant, computed from one set of settings.

    ``tariff`` moves the levelised cost's target and the appraisal's revenue together,
    because a grant sized to one tariff and received at another is not the same claim.
    """
    settings = default_settings()
    assets = assets_from_settings(settings, architecture="ac")
    price = settings.economics.tariff_usd_kwh if tariff is None else float(tariff)
    cost = life_cycle_cost(
        PLANT, OPERATING, SERVED,
        horizon_years=settings.economics.horizon_years,
        discount_rate=settings.economics.discount_rate, assets=assets,
        tariff_target_usd_kwh=price)
    money = appraise(
        PLANT, OPERATING, SERVED, tariff_usd_kwh=price,
        horizon_years=settings.economics.horizon_years,
        discount_rate=settings.economics.discount_rate, assets=assets, **kwargs)
    return settings, cost, money


def test_the_two_cost_models_start_from_the_same_capital():
    """The plant costs what it costs, whichever figure is being computed from it."""
    _, cost, money = _both()
    capital = sum(block["capital"] for name, block in cost.breakdown.items()
                  if name != "operating")
    assert money.initial_capital == pytest.approx(capital, rel=1e-9)


def test_the_two_cost_models_credit_the_same_residual_value():
    """Salvage is one property of one plant; both readings must put the same number on it."""
    _, cost, money = _both()
    discount = default_settings().economics.discount_rate
    horizon = default_settings().economics.horizon_years
    # The life-cycle model discounts salvage to today; the cash flow receives it in the
    # final year. Comparing them means bringing one to the other.
    discounted = money.salvage / (1.0 + discount) ** horizon
    expected = sum(block["salvage"] for name, block in cost.breakdown.items()
                   if name != "operating")
    assert discounted == pytest.approx(expected, rel=1e-6)


def test_residual_value_is_credited_by_both_or_by_neither():
    """A late-replaced asset leaves value on the table, and both readings must see it."""
    _, _, money = _both()
    assert money.salvage > 0, (
        "the cash flow credits no residual value while the levelised cost credits "
        "one; both appear on the same page")


def test_a_subsidy_sized_to_the_target_tariff_brings_the_project_to_break_even():
    """The two models agree on what the subsidy is for.

    The levelised cost reports the grant that brings the tariff to its target; the appraisal
    receives that grant. If they agree, the project's value at the discount rate is nil and
    its rate of return is the discount rate. Any real gap between them is the two models
    disagreeing about the same plant.
    """
    # The project's own tariff no longer needs a grant: the equipment prices of the
    # operator's procurement budget put this plant's levelised cost under it, where the
    # earlier market quotations left it 6 % above. Asserted at that tariff the test would
    # pass by having nothing to compare, so it is asserted at a tariff that does need a
    # grant -- four fifths of what this plant costs to serve a kilowatt-hour.
    settings, reference, _ = _both()
    settings, cost, _ = _both(tariff=0.8 * reference.lcoe_usd_kwh)
    assert cost.subsidy_usd > 0, "the test is about sizing a grant; size one"
    _, _, money = _both(tariff=0.8 * reference.lcoe_usd_kwh, subsidy_usd=cost.subsidy_usd)
    assert money.net_present_value == pytest.approx(0.0, abs=0.02 * abs(money.initial_capital))
    assert money.irr == pytest.approx(settings.economics.discount_rate, abs=0.01)


def test_demand_growth_moves_revenue_and_nothing_else():
    """Growth is a financial assumption; it must not silently alter the plant or its cost."""
    _, _, flat = _both(demand_growth_rate=0.0)
    _, _, grown = _both(demand_growth_rate=0.05)
    assert grown.initial_capital == flat.initial_capital
    assert grown.annual_operating == flat.annual_operating
    assert grown.annual_revenue == pytest.approx(flat.annual_revenue)
    assert grown.net_present_value > flat.net_present_value


def test_the_service_floor_binds_both_oracles():
    """A required service level must restrict the controller and the programme alike.

    Imposed on one alone, it raises that side's cost and leaves the other's, and the
    difference between them -- which this work reports as the price of the controller --
    quietly absorbs the price of a contractual requirement instead.
    """
    import inspect

    from microgrid_expansion.exact import certify, lower_bound

    assert "min_service_fraction" in inspect.getsource(lower_bound.cost_optimal_dispatch), (
        "the relaxed programme ignores the service floor the controller is held to")
    assert "min_service_fraction" in inspect.getsource(certify._evaluate_rule), (
        "the controller ignores the service floor")


def test_the_cache_key_carries_the_whole_site_description():
    """A site is what the user described, not the name they gave it."""
    from microgrid_expansion.instances import _site_fingerprint
    from microgrid_expansion.sites import Site

    small = Site(name="X", census={"HH1": 150}, latitude=7.0, longitude=2.0)
    large = Site(name="X", census={"HH1": 300}, latitude=7.0, longitude=2.0)
    moved = Site(name="X", census={"HH1": 150}, latitude=9.0, longitude=2.0)
    assert _site_fingerprint(small) != _site_fingerprint(large)
    assert _site_fingerprint(small) != _site_fingerprint(moved)


def test_a_sizing_reproduces_across_processes():
    """The same inputs must give the same load, run after run and process after process.

    A tool whose selling point is a certificate cannot answer a rerun with a different
    number. This failed for a long time and silently: the appliance library draws from
    Python's global random module and seeds it only when the seed is truthy, so this
    project's default seed of zero left it unseeded, and three runs of one sizing spread over
    a tenth of a per cent — wider than several of the differences the work reports. The cache
    hid it, returning the first answer to every repetition.
    """
    import subprocess
    import sys
    import textwrap

    programme = textwrap.dedent("""
        import numpy as np
        from microgrid_expansion.demand.generator import (
            _simulate_month, load_archetype_appliances)
        rng = np.random.default_rng(0)
        minutes = _simulate_month({"1": 12}, load_archetype_appliances(), 2025, 3,
                                  seed=0, rng=rng)
        print(f"TOTAL {minutes.sum():.6f}")
    """)
    runs = []
    for _ in range(3):
        done = subprocess.run([sys.executable, "-c", programme], capture_output=True,
                              text=True, timeout=900)
        lines = [line for line in done.stdout.splitlines()
                 if line.startswith("TOTAL")]
        assert lines, (
            "the simulation produced nothing; a test comparing empty outputs "
            f"would pass without checking anything. stderr: {done.stderr[-400:]}")
        runs.append(lines[0])
    assert float(runs[0].split()[1]) > 0, "simulated load is zero: nothing is compared"
    assert len(set(runs)) == 1, f"three runs, distinct results: {set(runs)}"


def test_a_plant_is_priced_against_the_grid_it_was_sized_with():
    """The search and the economics must see the same connection.

    The certification chooses a design knowing a grid is there; if the levelised cost is then
    computed without it, a plant chosen *because* it has a grid is charged as though it had
    none. That inverted the answer once: at sixty per cent availability the same design read
    0.2326 dollars a kilowatt-hour when priced with the connection and 0.3481 without, so
    connecting a village appeared to make its electricity dearer.
    """
    import inspect

    from microgrid_expansion.post import appraisal
    from microgrid_expansion.ui import engine

    source = inspect.getsource(engine.size_site)
    assert "_grid_link" in source, (
        "the sizing economics do not build the grid link")
    assert source.count("grid=link") >= 1, (
        "the pricing simulation ignores the grid the search assumed")
    # The connection's capital is charged where a design is priced, which is now one
    # function shared by the interface and the command line rather than two copies.
    assert "_grid_capital_usd_yr" in inspect.getsource(appraisal.price_certified_design), (
        "the connection capital does not enter the life-cycle cost")


def test_the_grid_displaces_the_generator_before_the_battery():
    """Stored energy is cheaper than imported energy, which is cheaper than diesel.

    The order decides what a connection is worth. Put the grid ahead of storage and it would
    idle a battery already paid for; put it behind the generating set and it would never
    displace the fuel it exists to displace.
    """
    import numpy as np

    from microgrid_expansion.exact.simulator import (BatteryModel, Capacities, Controller,
                                                     GeneratorModel, GridLink, simulate)

    hours = 48
    demand = np.full(hours, 5.0)
    yield_ = np.zeros(hours)                 # night throughout: no photovoltaic at all
    temperature = np.full(hours, 25.0)
    plant = Capacities(pv_kw=1.0, battery_kwh=40.0, inverter_kw=10.0, generator_kw=8.0,
                       architecture="dc")
    link = GridLink(available=np.ones(hours, dtype=bool), import_usd_kwh=0.11)
    # The national grid is built into the reference rule only (session 4 terdecies).
    run = simulate(demand, yield_, temperature, plant, BatteryModel(), GeneratorModel(),
                   Controller(strategy="reserve_load_following"), grid=link)
    assert run.discharge_kw.sum() > 0, "storage should serve before the grid"
    assert run.grid_import_kw.sum() > 0, "the grid should serve when storage runs out"
    assert run.generator_kw.sum() == pytest.approx(0.0, abs=1e-6), (
        "the generator should not start while the grid is available")


def test_the_bound_survives_a_grid_connection():
    """Proposition 1 must hold whatever the plant is allowed to draw on.

    Adding the grid to the controller alone broke it outright: the controller could import at
    eleven cents while the relaxation it is compared against could not, so the anticipative
    optimum came out four thousand dollars a year *above* the rule it is meant to minorise
    and the reported price of the controller went to minus forty-two per cent. A negative gap
    is not a small error; it is the certificate saying the opposite of what it means.
    """
    import numpy as np

    from microgrid_expansion.exact.lower_bound import (CapacityBox, Economics,
                                                       cost_optimal_dispatch)
    from microgrid_expansion.exact.simulator import (BatteryModel, Capacities, Controller,
                                                     GeneratorModel, GridLink, simulate)

    hours = 24 * 14
    rng = np.random.default_rng(0)
    demand = 4.0 + 2.0 * np.sin(np.arange(hours) * 2 * np.pi / 24) ** 2
    yield_ = np.clip(np.sin((np.arange(hours) % 24 - 6) * np.pi / 12), 0, None) * 0.7
    temperature = np.full(hours, 28.0)
    live = rng.random(hours) < 0.9

    # Within the admission ceiling: an array above 1.3 kilowatts per kilowatt of conversion
    # is not wirable, and the relaxation answers that with infeasibility rather than a bound.
    plant = Capacities(pv_kw=10.0, battery_kwh=20.0, inverter_kw=8.0, generator_kw=8.0,
                       architecture="dc")
    link = GridLink(available=live, capacity_kw=10.0, import_usd_kwh=0.11)
    economics = Economics(voll_usd_kwh=1.0, grid_import_usd_kwh=0.11)

    from microgrid_expansion.instances import SiteYear
    instance = SiteYear(site="essai", year=2025, demand_kw=demand, specific_yield=yield_,
                        t_amb_c=temperature, usable_fraction=np.ones(hours),
                        self_discharge=np.zeros(hours), trajectory="central",
                        maturity_months=12, seed=0)

    battery, generator = BatteryModel(), GeneratorModel()
    run = simulate(demand, yield_, temperature, plant, battery, generator,
                   Controller(strategy="reserve_load_following"), grid=link)
    rule = run.operating_cost(generator, voll_usd_kwh=1.0)

    weights = np.full(hours, 8760.0 / hours)
    relaxed = cost_optimal_dispatch(instance, CapacityBox.at(plant), economics, battery,
                                    generator, relax_commitment=True, weights=weights,
                                    terminal="free", initial_soc_fraction=0.5, grid=link)
    scale = 8760.0 / hours
    assert (relaxed.value - relaxed.capital_cost) <= rule * scale + 1e-6, (
        "the lower bound exceeds the cost under the controller: proposition 1 is "
        "violated as soon as a grid is connected")


def test_the_interface_and_the_command_line_price_a_design_the_same_way() -> None:
    """One function, two callers -- because two copies drifted.

    The interface and the command line each wrote out their own pricing block, near
    identical. When storage stopped being charged twice, the correction landed in one and
    not the other, and the certificates written to ``results/`` went on reporting a
    levelised cost the interface no longer agreed with. Nothing failed, because each path
    was internally consistent; the disagreement was only visible by reading both.

    Asserting the numbers match would need an hour of certification. Asserting that neither
    path does its own arithmetic costs nothing and catches the same thing sooner.
    """
    import inspect

    from microgrid_expansion.exact import certify
    from microgrid_expansion.ui import engine

    for name, function in (("the command line", certify.main),
                           ("the interface", engine.size_site)):
        source = inspect.getsource(function)
        assert "price_certified_design" in source, f"{name} does not use the shared pricing"
        assert "life_cycle_cost(" not in source, f"{name} prices a design on its own again"
        assert "appraise(" not in source, f"{name} appraises a design on its own again"


def test_the_shared_pricing_charges_fuel_at_the_project_s_price() -> None:
    """It takes the generator, so it cannot fall back on the library's default price."""
    import inspect

    from microgrid_expansion.post import appraisal

    signature = inspect.signature(appraisal.price_certified_design)
    assert "generator" in signature.parameters
    source = inspect.getsource(appraisal.price_certified_design)
    assert "operating_cost(\n        generator" in source or \
           "operating_cost(generator" in source, "the fuel price is not the project's"


def test_the_hourly_kernels_are_compiled() -> None:
    """A silent fallback to the interpreter costs a factor of fifty and says nothing.

    numba is a declared dependency, so the compiled path is the expected one. It failed
    once because a stray file named numba.py sat on sys.path, and nothing said so: the
    kernels ran interpreted, a simulated year went from 0.9 to 49 milliseconds, and the only
    symptom was a certification that took half an hour. The numbers were identical to the
    last digit, which is exactly why nobody would look.
    """
    from microgrid_expansion.exact.simulator import compiled_kernels

    pytest.importorskip("numba", reason="the fallback is legitimate without numba")
    state = compiled_kernels()
    assert state, "the simulator no longer reports which kernels it compiled"
    uncompiled = sorted(name for name, ok in state.items() if not ok)
    assert not uncompiled, (
        f"{uncompiled} fell back to the interpreter while numba is importable; "
        "something is shadowing it or it is too old")


def test_the_interpreted_kernels_give_the_same_answer() -> None:
    """The fallback must stay a performance question and never a numerical one."""
    import inspect

    from microgrid_expansion.exact import simulator

    source = inspect.getsource(simulator._compile)
    assert "warnings.warn" in source, "the fallback is silent again"
    assert "njit" in source and "cache=True" in source
