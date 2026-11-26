"""Forward simulation of the deployed rule-based controller — the upper-bound oracle.

This is the operating model that will actually run the plant, and the quantity it returns
is the upper bound of the certificate. It reproduces the generation-balance controller of
off-grid practice: photovoltaic power serves the load first, its surplus charges the
battery and is curtailed only once the battery is full, the remaining deficit is drawn from
the battery, and the generator starts only when the battery cannot carry the load — refined
by a look-ahead that reserves enough stored energy to reach the next photovoltaic surplus.

**What is ported and what is not.** The *decision rule* is taken faithfully: the priority
order, the night-reserve look-ahead, the temperature dependence of usable capacity and
self-discharge, and the quadratic dependence of generator efficiency on part load. The
*physics* is that of the feasible set :math:`\\mathcal{F}(x)` rather than the reference
implementation's, which differs on three points: it updates the state of charge without
round-trip losses, it has no minimum stable loading for the generator, and it lets a
deficit the generator cannot cover disappear instead of counting it as unserved energy.
Those three would put the trajectory outside :math:`\\mathcal{F}(x)` and invalidate the
bound, so the rule is applied under the model's own physics. This is precisely the
"policy class whose trajectories lie in the feasible set" the formulation requires, and
:meth:`Dispatch.feasibility` verifies the result rather than assuming it.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .. import config

#: Mass density of diesel [kg/L], to convert the fuel mass the efficiency curve yields
#: into the volume the fuel price is quoted against.
DIESEL_DENSITY_KG_L = 0.832
#: Higher heating value of diesel [kJ/kg].
DIESEL_HHV_KJ_KG = 45800.0


@dataclass(frozen=True)
class BatteryModel:
    """Storage behaviour, including the temperature effects the controller reacts to."""

    charge_efficiency: float = config.ETA_CHARGE
    discharge_efficiency: float = config.ETA_DISCHARGE
    soc_min: float = config.SOC_MIN_FRAC
    soc_max: float = config.SOC_MAX_FRAC
    #: Maximum charge or discharge power as a fraction of nameplate energy, per hour.
    c_rate: float = 0.25
    #: Storage chemistry, by name or as a Chemistry; drives the temperature response.
    chemistry: str = config.BATTERY_CHEMISTRY
    #: State of charge the plant starts from, as a fraction of the usable ceiling. Declared
    #: once here and read by the bound, so the two cannot start from different states.
    initial_soc_fraction: float = 0.5

    @classmethod
    def from_spec(cls, spec) -> "BatteryModel":
        """Build the operating model of the pack described in the project settings."""
        return cls(charge_efficiency=spec.charge_efficiency,
                   discharge_efficiency=spec.discharge_efficiency,
                   soc_min=spec.soc_min, soc_max=spec.soc_max, c_rate=spec.c_rate,
                   chemistry=spec.chemistry,
                   initial_soc_fraction=spec.initial_soc_fraction)

    def usable_fraction(self, t_amb_c: np.ndarray) -> np.ndarray:
        """Temperature derating of the nameplate energy (single definition)."""
        from ..battery import usable_fraction
        return usable_fraction(t_amb_c, self.chemistry)

    def self_discharge(self, capacity_kwh: float, t_amb_c: np.ndarray,
                       timestep_h: float = 1.0) -> np.ndarray:
        """Energy lost to self-discharge over one step [kWh] (single definition)."""
        from ..battery import self_discharge_kwh
        return self_discharge_kwh(capacity_kwh, t_amb_c, self.chemistry, timestep_h)


@dataclass(frozen=True)
class GeneratorModel:
    """Diesel generator, with efficiency varying over the part-load range."""

    min_load_fraction: float = config.GEN_MIN_LOAD_FRAC
    fuel_price_usd_l: float = config.DIESEL_PRICE_USD_L
    #: Quadratic efficiency in the part load, fitted on the manufacturer's fuel curve.
    eta_0: float = 0.0995
    eta_1: float = 0.4215
    eta_2: float = -0.2368
    eta_floor: float = 0.02
    #: Maintenance charged per hour the set runs [$/h]. Zero when the project charges the
    #: set's upkeep as a share of its capital instead (``GeneratorSpec.maintenance``), so
    #: that the same upkeep is never charged twice.
    maintenance_usd_per_running_hour: float = 0.0
    #: Running hours a year the upkeep is charged for at least, where the set is serviced at
    #: the first of its hours and a year (``GeneratorSpec.maintenance_floor_hours_per_year``);
    #: zero otherwise.
    maintenance_floor_hours_per_year: float = 0.0

    @classmethod
    def from_spec(cls, spec, fuel_price_usd_l: float) -> "GeneratorModel":
        """Build the operating model of one catalogue entry from its datasheet.

        Each rating carries its own consumption figures, so each gets its own efficiency
        curve. Applying one unit's curve to a whole catalogue would make the sizes
        indistinguishable in exactly the dimension the certificate arbitrates over.
        """
        a, b, c = spec.efficiency_coefficients()
        return cls(min_load_fraction=spec.min_load_fraction,
                   fuel_price_usd_l=fuel_price_usd_l,
                   eta_0=a, eta_1=b, eta_2=c,
                   maintenance_usd_per_running_hour=spec.running_hour_cost_usd(),
                   maintenance_floor_hours_per_year=spec.maintenance_floor_hours_per_year())

    def upkeep_hours(self, running_hours: float, series_hours: float,
                     installed: bool = True) -> float:
        """Running hours the upkeep is charged for over a series of ``series_hours``.

        The hours the set ran, or, where it is serviced at the first of its hours and a
        year, at least the yearly floor pro rata to the series: annualised, this charges
        ``rate x max(hours, floor)``. A plant without a set is charged nothing.
        """
        if not installed:
            return 0.0
        floor = self.maintenance_floor_hours_per_year * float(series_hours) / 8760.0
        return max(float(running_hours), floor)

    def efficiency(self, part_load: np.ndarray | float) -> np.ndarray:
        """Conversion efficiency at a given fraction of the nameplate rating."""
        p = np.asarray(part_load, dtype=float)
        eta = self.eta_0 + self.eta_1 * p + self.eta_2 * p ** 2
        return np.maximum(eta, self.eta_floor)

    def fuel_litres(self, output_kw: np.ndarray, rating_kw: float,
                    timestep_h: float = 1.0,
                    running_hours: np.ndarray | None = None) -> np.ndarray:
        """Fuel burnt over one step [L].

        ``output_kw`` is the step's mean output. Without ``running_hours`` a step with any
        output is taken to run the whole step at that output, which is how the reference
        rule runs the set. With it, a step runs for ``running_hours`` at the power
        ``output / running_hours`` and is off for the rest: the curve is read at the power
        the set actually delivers, and burns for the time it runs. A fraction of an hour at
        a given power therefore costs that fraction of the hour's fuel at that power, and a
        part-load hour is not mistaken for a full-power fraction of an hour.
        """
        output = np.asarray(output_kw, dtype=float)
        if rating_kw <= 0:
            return np.zeros_like(output)
        if running_hours is None:
            eta = self.efficiency(np.divide(output, rating_kw))
            fuel_kj = np.where(output > 0, output / eta * timestep_h * 3600.0, 0.0)
            return fuel_kj / DIESEL_HHV_KJ_KG / DIESEL_DENSITY_KG_L
        on = np.asarray(running_hours, dtype=float)
        power = np.divide(output, on, out=np.zeros_like(output), where=on > 0)
        eta = self.efficiency(np.divide(power, rating_kw))
        fuel_kj = np.where((output > 0) & (on > 0), output / eta * timestep_h * 3600.0, 0.0)
        return fuel_kj / DIESEL_HHV_KJ_KG / DIESEL_DENSITY_KG_L


@dataclass(frozen=True)
class GridLink:
    """A connection to the national grid, as the controller sees it hour by hour.

    ``available`` carries the outage pattern rather than an availability figure: what a plant
    must carry alone is the length of the stretches, not their average, and averaging them
    away would size the storage against a grid that dims instead of one that goes out.
    """

    available: np.ndarray | None = None
    capacity_kw: float = 0.0
    import_usd_kwh: float = 0.0
    export_usd_kwh: float = 0.0
    exports: bool = False

    @property
    def present(self) -> bool:
        return self.available is not None


#: The dispatch strategies the simulation runs (session 4 duodecies).
#:
#: ``reserve_load_following`` -- the rule every result before session 4 duodecies was
#: computed under: the battery serves the load above a reserve, the sum of the deficits up to
#: the next photovoltaic surplus read off the actual year (a perfect forecast inside its
#: window), and the set follows the load at no less than its minimum stable loading. It is
#: kept to the bit.
#:
#: ``inverter_thresholds`` -- what the inverters installed at Samionta do on their own
#: settings: the set starts when the state of charge falls to ``start_soc`` and stops when it
#: reaches ``stop_soc``; between the two it serves the load and charges the battery within the
#: charge power the inverters accept from it (``generator_charge_kw``). No forecast.
#:
#: ``controller_full_power`` -- the controller under design: it estimates the energy left to
#: cover until the next photovoltaic surplus (the same reserve, from a perfect or a
#: persistence forecast) and sends the inverters their start and stop settings. The set runs
#: at full power, the surplus charging the battery, and stops once the battery holds what is
#: left to cover times ``reserve_multiplier``, or at the first hour the measured array covers
#: the load. ``start_rule`` ``early`` starts it as soon as the battery holds less than that;
#: ``late`` waits, as well, for the state of charge to fall to ``start_soc``.
STRATEGIES = ("reserve_load_following", "inverter_thresholds", "controller_full_power")

#: The least run each strategy takes when none is given [h]. Half an hour under the
#: controller (author, 25 November 2026, point 47; Barley and Winn judge thirty minutes to an
#: hour enough); none under the inverters' thresholds, whose runs last longer already; none
#: under the reference rule, which runs the set by whole hours.
MIN_RUN_DEFAULT_H = {"reserve_load_following": 0.0, "inverter_thresholds": 0.0,
                     "controller_full_power": 0.5}

#: How far the controller's need runs (``Controller.need_until``).
NEED_UNTIL = ("first_surplus", "battery_full")
#: The longest window of the need to the full battery [h]: a day, the most a persistence
#: forecast of the same hour on the days before can read without reading the hour itself.
NEED_WINDOW_H = 24


@dataclass(frozen=True)
class Controller:
    """Parameters of the dispatch strategy.

    The default is the inverters' strategy on the operator's settings (10 %, 20 %, 6.6 kW),
    the reference since session 4 terdecies; ``settings.ControllerSettings`` carries the same
    defaults and is what every production caller reads (``from_settings``).

    ``reserve_multiplier`` scales the look-ahead reserve and ``lookahead_hours`` sets how
    far it looks; ``generator_setpoint`` is the loading the generator targets once running,
    the power beyond the served deficit going to the battery. The reference rule is
    recovered at a setpoint equal to the minimum stable loading. Those three are what the
    reference rule reads; the strategy and the fields after it are read by the two other
    strategies (``STRATEGIES``), the margin also by the controller.

    The thresholds are fractions of the pack's nameplate energy, the scale its battery
    management system displays and the model's floor (``BatteryModel.soc_min``) and ceiling
    (``soc_max`` times the temperature derating) are counted on: a start at 10 % lies above the
    model's floor of 5 %, so the floor binds only when the set cannot cover the load.
    """

    reserve_multiplier: float = 1.0
    lookahead_hours: int = 14
    generator_setpoint: float = config.GEN_MIN_LOAD_FRAC
    #: The reference strategy since session 4 terdecies (author, 25 November 2026, point
    #: 46): the inverters installed at Samionta on the operator's settings. The reference
    #: rule every earlier result was computed under is ``reserve_load_following``.
    strategy: str = "inverter_thresholds"
    #: State of charge at which the set starts (the inverters' setting under
    #: ``inverter_thresholds``; the low threshold of the late start under
    #: ``controller_full_power``).
    start_soc: float = 0.10
    #: State of charge at which the inverters stop the set (``inverter_thresholds``).
    stop_soc: float = 0.20
    #: Charge power the inverters accept from the set, at the battery's terminals [kW]:
    #: ``None`` leaves only the battery's own rate, the inverter and the set's rating. 6.6 kW
    #: is the plateau read on Samionta's five-minute log (session 4 duodecies, part A2).
    generator_charge_kw: float | None = 6.6
    #: ``early`` or ``late`` (``controller_full_power``).
    start_rule: str = "late"
    #: ``perfect`` or ``persistence`` (``controller_full_power``).
    forecast: str = "perfect"
    #: Days the persistence forecast averages, at the same hour.
    persistence_days: int = 7
    #: Least time a run lasts once started [h]; zero is no minimum. ``None`` is the
    #: strategy's own (``MIN_RUN_DEFAULT_H``): half an hour under the controller (author, 25
    #: November 2026, point 47), none under the two others.
    min_run_hours: float | None = None
    #: Under ``controller_full_power``, whether the need also counts the energy the battery
    #: must give beyond the set's rating until the first surplus (``forecast_peak_need``):
    #: the late start then starts the set, above ``start_soc`` as well, as soon as the
    #: battery above its floor no longer holds it (session 4 terdecies, part B1). ``False``
    #: rebuilds the controller of session 4 duodecies.
    need_counts_peak: bool = True
    #: Under ``controller_full_power``, how far the need and the peak's energy run:
    #: ``first_surplus``, to the first hour of photovoltaic surplus, ``R(t)`` (sessions 4
    #: duodecies and 4 terdecies); ``battery_full``, to the first hour the forecast battery
    #: would be full, at most ``NEED_WINDOW_H`` hours (author, 26 November 2026, point 51;
    #: session 4 quattuordecies, part G): the forecast battery starts from its state at the
    #: hour, the forecast surplus recharges it at the charge efficiency within its capacity,
    #: and the need is the most energy it would lack over that window never to fall below its
    #: floor. A surplus hour that does not fill it no longer ends the window; where the first
    #: surplus fills it, the need is ``R(t)``.
    need_until: str = "first_surplus"

    def __post_init__(self) -> None:
        if self.min_run_hours is None:
            object.__setattr__(self, "min_run_hours",
                               MIN_RUN_DEFAULT_H.get(self.strategy, 0.0))
        if self.strategy not in STRATEGIES:
            raise ValueError(f"strategy is one of {STRATEGIES}, not {self.strategy!r}")
        if self.start_rule not in ("early", "late"):
            raise ValueError(f"start_rule is 'early' or 'late', not {self.start_rule!r}")
        if self.forecast not in ("perfect", "persistence"):
            raise ValueError(f"forecast is 'perfect' or 'persistence', not {self.forecast!r}")
        if not 0.0 <= self.start_soc < self.stop_soc <= 1.0:
            raise ValueError(f"the set starts at {self.start_soc} and stops at "
                             f"{self.stop_soc}: the start must lie below the stop")
        if self.generator_charge_kw is not None and self.generator_charge_kw <= 0.0:
            raise ValueError("generator_charge_kw is a power above zero, or None")
        if self.min_run_hours < 0.0:
            raise ValueError("min_run_hours cannot be negative")
        if self.strategy == "reserve_load_following" and self.min_run_hours > 0.0:
            raise ValueError("the reference rule runs the set by whole hours; a minimum run "
                             "is read by the two other strategies only")
        if self.persistence_days < 1:
            raise ValueError("persistence_days counts at least one day")
        if self.need_until not in NEED_UNTIL:
            raise ValueError(f"need_until is one of {NEED_UNTIL}, not {self.need_until!r}")

    @classmethod
    def from_settings(cls, controller_settings) -> "Controller":
        """The strategy a project declares (``settings.ControllerSettings``)."""
        cs = controller_settings
        return cls(reserve_multiplier=cs.reserve_multiplier,
                   lookahead_hours=cs.lookahead_hours,
                   generator_setpoint=cs.generator_setpoint,
                   strategy=cs.strategy, start_soc=cs.start_soc, stop_soc=cs.stop_soc,
                   generator_charge_kw=cs.generator_charge_kw, start_rule=cs.start_rule,
                   forecast=cs.forecast, persistence_days=cs.persistence_days,
                   min_run_hours=cs.min_run_hours,
                   need_counts_peak=getattr(cs, "need_counts_peak", True),
                   need_until=getattr(cs, "need_until", "first_surplus"))

    @property
    def label(self) -> str:
        """A short name of the strategy and its settings, for records and tables."""
        if self.strategy == "reserve_load_following":
            return "reserve_load_following"
        if self.strategy == "inverter_thresholds":
            charge = ("full" if self.generator_charge_kw is None
                      else f"{self.generator_charge_kw:g}kW")
            text = (f"inverter_thresholds_{100 * self.start_soc:g}_{100 * self.stop_soc:g}"
                    f"_{charge}")
        else:
            text = f"controller_full_power_{self.start_rule}_{self.forecast}"
            if self.forecast == "persistence":
                text += f"{self.persistence_days}d"
            if self.reserve_multiplier != 1.0:
                text += f"_margin{self.reserve_multiplier:g}"
            if not self.need_counts_peak:
                text += "_need_without_peak"
            if self.need_until == "battery_full":
                text += "_need_to_full"
        if self.min_run_hours > 0.0:
            text += f"_minrun{self.min_run_hours:g}h"
        return text


@dataclass(frozen=True)
class Capacities:
    """One point of the design lattice, in physical units.

    ``architecture`` records where the array joins the plant, ``"dc"`` through charge
    controllers onto the battery's bus or ``"ac"`` through string inverters onto the load's.
    It belongs here because it is a decision, not a convention: the two differ in what they
    cost and in what the hybrid inverter has to carry, and the certificate proves the choice
    rather than assuming it.

    ``pv_conversion_kw`` is the rating of that photovoltaic-side conversion. Left unset it
    matches the array, which is how controllers and string inverters are ordinarily sized.
    """

    #: Array on the hybrid inverter's own trackers, feeding the battery's bus.
    pv_kw: float
    battery_kwh: float
    inverter_kw: float
    generator_kw: float
    #: Array on string inverters, feeding the load's bus. Zero recovers a plant whose whole
    #: field is on the hybrid inverter; setting ``pv_kw`` to zero recovers the converse.
    pv_ac_kw: float = 0.0
    architecture: str = "mixed"
    pv_conversion_kw: float | None = None

    @property
    def pv_total_kw(self) -> float:
        """Installed array, both buses together."""
        return self.pv_kw + self.pv_ac_kw

    @property
    def conversion_kw(self) -> float:
        """Photovoltaic-side conversion rating, defaulting to the array's own.

        Under direct-current coupling this is the hybrid inverter's integrated trackers,
        bought with the inverter; under alternating coupling it is the string inverters,
        bought separately. Either way it matches the array, which is how both are sized.
        """
        return self.pv_kw if self.pv_conversion_kw is None else self.pv_conversion_kw

    def admissible(self, ratio_dc: float, ratio_ac: float | None = None) -> bool:
        """Whether each part of the array is within what its converter admits.

        The two parts are limited separately and for different reasons: the trackers
        integrated in the hybrid inverter accept a bounded array per unit of rating, and an
        array on the load's bus must be absorbable by the battery inverter the instant the
        load falls away.
        """
        ratio_ac = ratio_dc if ratio_ac is None else ratio_ac
        return (self.pv_kw <= ratio_dc * self.inverter_kw + 1e-9
                and self.pv_ac_kw <= ratio_ac * self.inverter_kw + 1e-9)


def _night_reserve_loop(n, horizon, deficit, pv, demand, reserve):
    """Sum each hour's deficit up to the next surplus, filling ``reserve`` in place.

    Written as an explicit scan rather than with array primitives: the interpreted version
    called ``flatnonzero`` once per hour, eight thousand times per simulated year, and that
    single line outweighed the whole dispatch recursion once the latter was compiled.
    """
    for h in range(n):
        end = min(h + horizon, n)
        total = 0.0
        for k in range(h, end):
            if pv[k] > demand[k]:
                break
            total += deficit[k]
        reserve[h] = total


#: Whether the two hour-by-hour kernels were compiled. Read by ``compiled_kernels`` and by
#: the test that keeps a silent fallback from going unnoticed.
_COMPILED: dict[str, bool] = {"night_reserve": False, "controller": False,
                              "thresholds": False}


def _compile(kernel, name: str):
    """Compile one kernel, or hand back the interpreted one and say so.

    numba is a declared dependency, so the fallback is not the expected path: it means the
    library is missing, too old, or shadowed. Any of those costs a factor of fifty on every
    simulated year, which is a certification in half an hour rather than half a minute, and
    the previous ``except Exception: pass`` let it happen without a word. It is not an error
    -- the interpreted kernels give the same numbers to the last digit -- so it warns rather
    than raises, once, naming what it costs.
    """
    try:
        from numba import njit

        compiled = njit(cache=True)(kernel)
        _COMPILED[name] = True
        return compiled
    except Exception as exc:           # pragma: no cover - depends on the installation
        import warnings

        warnings.warn(
            f"the {name} kernel could not be compiled ({type(exc).__name__}: {exc}); "
            "it will run interpreted, which is about fifty times slower per simulated "
            "year and turns a half-minute certification into half an hour. Install numba, "
            "or check that nothing on sys.path shadows it.",
            RuntimeWarning, stacklevel=2)
        return kernel


_night_reserve_loop = _compile(_night_reserve_loop, "night_reserve")


def night_reserve(demand_kw: np.ndarray, pv_kw: np.ndarray,
                  controller: Controller) -> np.ndarray:
    """Energy needed to reach the next photovoltaic surplus [kWh].

    The look-ahead the field controller applies: at each hour, the net demand that the
    battery would have to carry until generation next exceeds consumption, capped at the
    horizon. It is what stops the battery being emptied in the evening and the generator
    having to run all night.
    """
    demand = np.asarray(demand_kw, dtype=float)
    pv = np.asarray(pv_kw, dtype=float)
    deficit = np.clip(demand - pv, 0.0, None)
    horizon = int(controller.lookahead_hours)
    n = demand.size

    reserve = np.zeros(n)
    _night_reserve_loop(n, horizon, deficit, pv, demand, reserve)
    return controller.reserve_multiplier * reserve


def forecast_need(demand_kw: np.ndarray, pv_kw: np.ndarray,
                  controller: Controller) -> tuple[np.ndarray, np.ndarray]:
    """What the controller expects to cover, at each hour and from the next one on [kWh].

    ``R(t)`` is the reserve of :func:`night_reserve`: the sum of the hourly deficits (load
    less array) from ``t`` up to the first hour of photovoltaic surplus, zero in a surplus
    hour, capped at the look-ahead. It is never the next night's reserve: in the morning it
    covers only the hours left before the surplus.

    Under a ``perfect`` forecast it is read off the year itself. Under ``persistence`` it is
    the mean, over the ``persistence_days`` days before, of the reserve the same hour held on
    each of them -- that day's deficits up to that day's first surplus, which is the
    published seasonal naive forecast (the same hour, a day before) averaged over several
    days. It is causal: the reserve of hour ``t - 24 j`` reads the year up to at most
    ``t - 24 j + lookahead_hours``, before ``t`` for any look-ahead under a day. The days
    before the first of the series are the last of the series, the year being a year that
    follows a year.

    Returns ``(need_now, need_next)``: the expected need from hour ``t``, and from hour
    ``t + 1``, each times ``reserve_multiplier`` (the margin).
    """
    true = night_reserve(demand_kw, pv_kw, Controller(
        reserve_multiplier=1.0, lookahead_hours=controller.lookahead_hours))
    need_now = controller.reserve_multiplier * _forecast(true, controller)
    need_next = np.append(need_now[1:], 0.0)
    return need_now, need_next


def _forecast(true: np.ndarray, controller: Controller) -> np.ndarray:
    """A series the controller reads ahead, as its forecast gives it: the series itself
    under ``perfect``, the mean of the same hour over the ``persistence_days`` days before
    under ``persistence`` (the days before the first being the last of the series)."""
    if controller.lookahead_hours >= 24 and controller.forecast == "persistence":
        raise ValueError("a persistence forecast with a look-ahead of a day or more would "
                         "read the hours it forecasts")
    if controller.forecast == "perfect":
        return true
    days = int(controller.persistence_days)
    estimate = np.zeros_like(true)
    for j in range(1, days + 1):
        estimate += np.roll(true, 24 * j)
    return estimate / days


def _forecast_hourly(true: np.ndarray, controller: Controller) -> np.ndarray:
    """An hourly series as the controller forecasts it over the need's window to the full
    battery: itself under ``perfect``; under ``persistence`` the mean of the same hour over
    the ``persistence_days`` days before, the days before the first being the last of the
    series. Read at most ``NEED_WINDOW_H - 1`` hours ahead, it reads only the past."""
    if controller.forecast == "perfect":
        return np.asarray(true, dtype=float)
    days = int(controller.persistence_days)
    estimate = np.zeros(np.asarray(true).size)
    for j in range(1, days + 1):
        estimate += np.roll(true, 24 * j)
    return estimate / days


def forecast_peak_need(demand_kw: np.ndarray, pv_kw: np.ndarray, controller: Controller,
                       rating_kw: float) -> np.ndarray:
    """What the battery must give beyond the set's rating until the first surplus [kWh].

    At each hour, the sum over the hours from ``t`` to the first hour of photovoltaic
    surplus (capped at the look-ahead, as ``R(t)``) of the part of the deficit above the
    set's rating: the energy the set cannot carry even at full power, which the battery
    must therefore hold above its floor. Barley and Winn size the set to at least the peak
    load (their Simple Model, feature 5), so the case does not arise for them; the sources
    read give it no name. Forecast as ``R(t)`` is (``_forecast``), times the margin, and
    compared, as ``R(t)`` is, with what the battery holds above its floor net of its own
    losses until the surplus and times its discharge efficiency (session 4 terdecies,
    part B1). It never exceeds ``R(t)``, so it moves the late start only.
    """
    demand = np.asarray(demand_kw, dtype=float)
    pv = np.asarray(pv_kw, dtype=float)
    above = np.clip(np.clip(demand - pv, 0.0, None) - float(rating_kw), 0.0, None)
    n = demand.size
    true = np.zeros(n)
    _night_reserve_loop(n, int(controller.lookahead_hours), above, pv, demand, true)
    return controller.reserve_multiplier * _forecast(true, controller)


@dataclass
class Dispatch:
    """The trajectory produced by the controller and what it costs."""

    generator_kw: np.ndarray
    charge_kw: np.ndarray
    discharge_kw: np.ndarray
    soc_kwh: np.ndarray
    curtailed_kw: np.ndarray
    unserved_kw: np.ndarray
    fuel_litres: np.ndarray
    capacities: Capacities
    derating_spill_kwh: float = 0.0
    #: Power crossing the hybrid inverter each hour. What crosses it depends on the
    #: architecture — under direct-current coupling the array reaches the load through it,
    #: under alternating-current coupling the array reaches the battery through it — so the
    #: total is accumulated as the trajectory is built rather than reconstructed afterwards.
    inverter_flow_kw: np.ndarray | None = None
    #: Array output refused by the photovoltaic-side conversion, already counted in
    #: ``curtailed_kw``. Reported apart because it is an equipment-sizing loss, not a
    #: surplus the plant had no use for.
    clipped_kwh: float = 0.0

    @property
    def fuel_litres_total(self) -> float:
        """Litres burned over the horizon simulated.

        This was once called ``fuel_cost_usd`` and returned exactly this number, so anyone
        reading it as a cost was out by the price of a litre. It had no callers, which is
        the only reason no reported figure was wrong. Costing fuel is ``operating_cost``'s
        business, because that is where the price lives.
        """
        return float(self.fuel_litres.sum())

    def operating_cost(self, generator: GeneratorModel = GeneratorModel(),
                       degradation_usd_kwh: float = 0.0,
                       voll_usd_kwh: float = config.VOLL_USD_KWH) -> float:
        """Annual operating cost: fuel, unserved energy, and the grid's net bill.

        Storage wear is deliberately absent. It used to be charged here at the pack's
        cost divided by its cycle life, beside a pack that was *also* replaced on its
        calendar life in the capital accounts -- the same battery bought twice, worth a
        sixth of the levelised cost. Wear now sets the replacement interval instead, in
        ``BatterySpec.effective_lifetime_years``, and is charged there or nowhere.

        The argument survives at zero for callers that genuinely want a throughput price
        -- a pack under a warranty priced per kilowatt-hour, say -- but nothing in this
        project passes one.
        """
        degradation = degradation_usd_kwh
        imported = (0.0 if self.grid_import_kw is None
                    else float(self.grid_import_kw.sum()) * self.grid_import_usd_kwh)
        exported = (0.0 if self.grid_export_kw is None
                    else float(self.grid_export_kw.sum()) * self.grid_export_usd_kwh)
        cost = float(self.fuel_litres.sum() * generator.fuel_price_usd_l
                     + self.discharge_kw.sum() * degradation
                     + self.unserved_kw.sum() * voll_usd_kwh
                     + imported - exported)
        # The set's upkeep per hour it runs, where the project charges it so; zero where its
        # upkeep is a share of its capital, so that neither basis charges it twice. Where it
        # is serviced at the first of its hours and a year, at least the year's floor, pro
        # rata to the series (session 4 terdecies, part D).
        if generator.maintenance_usd_per_running_hour:
            cost += generator.maintenance_usd_per_running_hour * generator.upkeep_hours(
                self.running_hours, self.generator_kw.size,
                installed=self.capacities.generator_kw > 0.0)
        return cost

    @property
    def running_hours(self) -> float:
        """Hours the set ran over the series simulated."""
        if self.generator_on_h is not None:
            return float(self.generator_on_h.sum())
        return float(np.count_nonzero(self.generator_kw > 1e-9))

    @property
    def served_kwh(self) -> float:
        return float(self.demand_kwh - self.unserved_kw.sum())

    demand_kwh: float = 0.0
    #: Energy drawn from and injected into the national grid [kW per step], and their prices.
    grid_import_kw: np.ndarray | None = None
    grid_export_kw: np.ndarray | None = None
    grid_import_usd_kwh: float = 0.0
    grid_export_usd_kwh: float = 0.0
    #: Array power reaching the load directly, before any storage.
    pv_to_load_kw: np.ndarray | None = None
    #: Hours the set ran within each step, where a strategy stops it within a step; ``None``
    #: under the reference rule, which runs it for whole steps (every step with output).
    generator_on_h: np.ndarray | None = None
    #: Steps in which the set was started.
    generator_starts: np.ndarray | None = None
    #: Power the set sent into the battery each step [kW at the inverter], within
    #: ``charge_kw``. The rest of ``charge_kw`` came from the array.
    generator_charge_kw: np.ndarray | None = None
    #: The strategy that produced the trajectory (``Controller.label``).
    strategy: str = "reserve_load_following"
    #: The battery inverters' own consumption covered over the series [kWh], beside the
    #: customers' ``demand_kwh`` (``CouplingSpec.inverter_self_consumption_kw_per_kw``).
    self_consumption_kwh: float = 0.0

    def feasibility(self, battery: BatteryModel, generator: GeneratorModel,
                    usable_fraction: np.ndarray, tolerance: float = 1e-6) -> dict:
        """Check the trajectory against the operating feasible set.

        The certificate rests on the trajectory being admissible for the cost-optimal
        problem; this reports each condition rather than trusting it.

        A set that runs ``on`` hours of a step at a power between its minimum load and its
        rating delivers between ``min_load * on`` and ``rating * on`` over the step, which is
        what the relaxation admits at a commitment of ``on``; that is what is checked where
        the strategy records the running time. Under the reference rule a step with output
        runs whole.
        """
        cap = self.capacities
        simultaneous = float(np.minimum(self.charge_kw, self.discharge_kw).max(initial=0.0))
        running = self.generator_kw > tolerance
        min_load = generator.min_load_fraction * cap.generator_kw
        on = (np.where(running, 1.0, 0.0) if self.generator_on_h is None
              else np.asarray(self.generator_on_h, dtype=float))
        return {
            "no_simultaneous_charge_discharge": simultaneous <= tolerance,
            "generator_within_rating":
                bool((self.generator_kw <= cap.generator_kw * on + tolerance).all())
                if self.generator_on_h is not None else
                bool((self.generator_kw <= cap.generator_kw + tolerance).all()),
            "generator_running_time_within_step":
                bool(((on >= -tolerance) & (on <= 1.0 + tolerance)).all()),
            "generator_above_minimum_load":
                bool((self.generator_kw[running] >= min_load * on[running] - 1e-6).all())
                if running.any() else True,
            "inverter_within_rating":
                bool((self.inverter_flow_kw <= cap.inverter_kw + tolerance).all())
                if self.inverter_flow_kw is not None else
                bool((self.charge_kw <= cap.inverter_kw + tolerance).all()
                     and (self.discharge_kw <= cap.inverter_kw + tolerance).all()),
            "pv_conversion_within_rating":
                bool((self.pv_to_load_kw + self.charge_kw
                      <= cap.conversion_kw + cap.generator_kw + tolerance).all())
                if self.pv_to_load_kw is not None else True,
            "soc_within_trips": bool(
                (self.soc_kwh >= battery.soc_min * cap.battery_kwh - 1e-6).all()
                and (self.soc_kwh[:-1] <= battery.soc_max * usable_fraction
                     * cap.battery_kwh + 1e-6).all()),
            "no_negative_flows": bool(
                (self.generator_kw >= -tolerance).all()
                and (self.charge_kw >= -tolerance).all()
                and (self.discharge_kw >= -tolerance).all()
                and (self.unserved_kw >= -tolerance).all()
                and (self.curtailed_kw >= -tolerance).all()),
        }




# --------------------------------------------------------------- the controller's kernel
def _controller_loop(n, demand, pv, soc, losses, ceilings, next_ceiling, reserve,
                     gen, charge, discharge, curtailed, unserved, pv_to_load,
                     inverter_flow, floor, share_dc, eta_ac, power_limit, timestep_h,
                     cap_pv_kw, cap_pv_ac_kw, cap_inverter_kw, cap_generator_kw,
                     eta_charge, eta_discharge, gen_setpoint, gen_min_load,
                     grid_available, grid_import, grid_export, grid_capacity_kw,
                     grid_exports, gen_charge):
    """The controller's hour-by-hour recursion, over scalars and arrays alone.

    Lifted out of :func:`simulate` so that it can be compiled. The body is a scalar
    recursion over the hours of a year and holds the interpreter lock throughout, which made
    it the floor under every search built on this oracle: a certification spends most of its
    time here, and interpreted it runs at about a hundred and thirty thousand hours a
    second. Compiled, the same arithmetic runs untouched.

    The arrays are filled in place; the two running totals come back as the return value.
    """
    spill = 0.0
    clipped_total = 0.0
    for h in range(n):
        energy = max(soc[h] - losses[h], floor)
        ceiling = ceilings[h]

        # Neither part of the array delivers more than its own converter is rated for; the
        # excess is clipped and reaches no bus at all.
        offered = pv[h] * share_dc
        offered_ac = pv[h] - offered
        available_dc = min(offered, cap_pv_kw)
        available_ac = min(offered_ac, cap_pv_ac_kw)
        clipped = (offered - available_dc) + (offered_ac - available_ac)
        clipped_total += clipped

        inverter_left = cap_inverter_kw
        # The field on the load's bus serves it without conversion, and is therefore drawn
        # on first; what the field on the battery's bus sends the load is converted.
        served_ac = min(available_ac, demand[h])
        remaining_demand = demand[h] - served_ac
        served_dc = min(available_dc, remaining_demand, inverter_left)
        inverter_left -= served_dc
        inverter_flow[h] += served_dc

        served = served_ac + served_dc
        surplus_dc = available_dc - served_dc
        surplus_ac = available_ac - served_ac
        deficit = demand[h] - served
        pv_to_load[h] = served

        # 1. the surplus charges the battery. From the battery's own bus it arrives without
        #    conversion; from the load's bus it must be rectified, and the hybrid inverter
        #    limits it.
        headroom = max(ceiling - energy, 0.0)
        charge_dc = min(surplus_dc, power_limit,
                        headroom / eta_charge / timestep_h)
        charge_dc = max(charge_dc, 0.0)
        energy += eta_charge * charge_dc * timestep_h

        headroom = max(ceiling - energy, 0.0)
        charge_ac = min(surplus_ac, inverter_left, power_limit - charge_dc,
                        headroom / eta_ac / timestep_h)
        charge_ac = max(charge_ac, 0.0)
        energy += eta_ac * charge_ac * timestep_h
        inverter_left -= charge_ac
        inverter_flow[h] += charge_ac

        charge_kw = charge_dc + charge_ac
        reste = (surplus_dc - charge_dc) + (surplus_ac - charge_ac)
        # What the battery could not take goes to the grid before it is thrown away, up to
        # what the connection can inject and what the converter can still carry. Only the
        # part on the battery's bus needs the inverter to get there; the part already on the
        # load's bus is on the right side of it.
        if grid_available[h] and grid_exports and reste > 1e-9:
            room = grid_capacity_kw if grid_capacity_kw > 0.0 else reste
            grid_export[h] = min(reste, room)
            reste -= grid_export[h]
        curtailed[h] = reste + clipped
        charge[h] = charge_kw

        if deficit > 0:
            # 2. the battery may serve the load only above the look-ahead reserve
            #
            # The grid comes *after* storage and *before* the generating set. Stored energy
            # was bought with sunlight and costs only the wear of the cycle; imported energy
            # costs the utility's tariff, which is nonetheless a third of what a litre of
            # diesel costs to deliver at the same kilowatt-hour. So a connection displaces
            # the generator, not the battery -- which is what operators report when a feeder
            # reaches a village, and why the plant it justifies has less diesel and no less
            # storage.
            reserve_floor = min(max(floor, reserve[h]), ceiling)
            available = max(energy - reserve_floor, 0.0) * eta_discharge
            from_battery = min(deficit, inverter_left, power_limit, available / timestep_h)
            from_battery = max(from_battery, 0.0)

            if from_battery >= deficit - 1e-9:
                discharge[h] = from_battery
                energy -= from_battery / eta_discharge * timestep_h
                inverter_left -= from_battery
                inverter_flow[h] += from_battery
            else:
                # 3. the grid carries what storage could not, while it is energised
                remaining = deficit - from_battery
                if from_battery > 0.0:
                    discharge[h] = from_battery
                    energy -= from_battery / eta_discharge * timestep_h
                    inverter_left -= from_battery
                    inverter_flow[h] += from_battery
                if grid_available[h] and remaining > 1e-9:
                    room = grid_capacity_kw if grid_capacity_kw > 0.0 else remaining
                    taken = min(remaining, room)
                    grid_import[h] = taken
                    remaining -= taken
                if remaining <= 1e-9:
                    unserved[h] = 0.0
                    closing = min(max(energy, floor), ceiling)
                    derated = min(closing, next_ceiling[h])
                    spill += closing - derated
                    soc[h + 1] = derated
                    continue

                # 4. the generating set starts, at least at its minimum stable loading
                target = max(remaining,
                             gen_setpoint * cap_generator_kw,
                             gen_min_load * cap_generator_kw)
                output = min(cap_generator_kw, target)
                gen[h] = output

                to_load = min(output, remaining)
                remaining -= to_load
                spare = output - to_load
                if spare > 0:
                    headroom = max(ceiling - energy, 0.0)
                    extra = min(spare, inverter_left, power_limit - charge[h],
                                headroom / eta_charge / timestep_h)
                    extra = max(extra, 0.0)
                    energy += eta_charge * extra * timestep_h
                    charge[h] += extra
                    gen_charge[h] = extra
                    inverter_left -= extra
                    inverter_flow[h] += extra
                    curtailed[h] += spare - extra      # generator power with nowhere to go
                if remaining > 1e-9:
                    # the battery covers what the generator could not, down to its floor
                    available = max(energy - floor, 0.0) * eta_discharge
                    from_battery = min(remaining, inverter_left, power_limit,
                                       available / timestep_h)
                    from_battery = max(from_battery, 0.0)
                    discharge[h] = from_battery
                    energy -= from_battery / eta_discharge * timestep_h
                    inverter_flow[h] += from_battery
                    remaining -= from_battery
                unserved[h] = max(remaining, 0.0)

        closing = min(max(energy, floor), ceiling)
        derated = min(closing, next_ceiling[h])
        spill += closing - derated
        soc[h + 1] = derated
    return spill, clipped_total


_controller_loop = _compile(_controller_loop, "controller")


# ------------------------------------------------- the two strategies of session 4 duodecies
def _threshold_loop(n, demand, pv, soc, losses, ceilings, next_ceiling, need_now, need_next,
                    peak_now,
                    loss_reserve, gen, on_h, started, gen_charge, charge, discharge, curtailed, unserved,
                    pv_to_load, inverter_flow, floor, share_dc, eta_ac, power_limit,
                    cap_pv_kw, cap_pv_ac_kw, cap_inverter_kw, cap_generator_kw,
                    eta_charge, eta_discharge, gen_min_load,
                    mode, late_start, start_energy, stop_energy, charge_setting_kw,
                    min_run_h, to_full, f_deficit, f_surplus, f_above, window_h, margin,
                    count_peak):
    """Hour-by-hour recursion of the inverters' thresholds (``mode`` 1) and of the
    controller at full power (``mode`` 2), over scalars and arrays alone.

    The array is placed exactly as under the reference rule. What differs is the set:

    - its state, on or off, passes from one hour to the next (hysteresis);
    - it starts at the instant within the hour the battery crosses the start threshold
      (mode 1, and mode 2's late start), or at the beginning of the hour in which the battery
      holds less than the expected need (mode 2's early start) or, under the late start,
      less than the energy it must give beyond the set's rating until the surplus
      (``peak_now``, zero when the need does not count it); never, under mode 2, in an hour
      the array covers the load;
    - once on, it serves the load and sends the battery what it accepts -- within the
      inverters' setting under mode 1, at full power under mode 2 -- never below its minimum
      stable loading, what has nowhere to go being curtailed;
    - it stops within the hour at which the battery reaches the stop target (mode 1: the
      stop threshold; mode 2: what is left to cover after this hour, plus the rest of this
      hour, divided by the discharge efficiency), after ``tau`` hours; under mode 2 also at
      the first hour the array covers the load; never before ``min_run_h`` hours of running.

    Under mode 2 with ``to_full`` the need, the peak's energy and the pack's own losses are
    read at each hour from the battery's state then (``Controller.need_until``): the forecast
    deficits and surpluses (``f_deficit``, ``f_surplus``, ``f_above``) run a forecast battery
    from the energy it holds, the window closing after the first hour it would be full and at
    most ``window_h`` hours on; the need is the greatest cumulative net deficit over the
    window at the load (a surplus counting at the charge and discharge efficiencies), the need
    after this hour the same from the next hour on, each times ``margin``.

    An hour in which the set runs ``tau`` hours and the battery then serves the load holds a
    charge and a discharge; the model's hour holds net flows, so the two are netted. The set
    serves the hour's load, the battery takes or gives the net, and the set's running time
    is its net energy over its running power: never more than ``tau``, the difference being
    the round trip avoided by the netting. The trajectory then lies in the feasible set: at
    most one of charge and discharge per hour, and the set between its minimum load and its
    rating times its running time (``Dispatch.feasibility``).

    The arrays are filled in place; the two running totals come back as the return value.
    """
    spill = 0.0
    clipped_total = 0.0
    running = False
    run_time = 0.0
    min_load_kw = gen_min_load * cap_generator_kw
    for h in range(n):
        energy = max(soc[h] - losses[h], floor)
        ceiling = ceilings[h]

        # --- the array, as the reference rule places it
        offered = pv[h] * share_dc
        offered_ac = pv[h] - offered
        available_dc = min(offered, cap_pv_kw)
        available_ac = min(offered_ac, cap_pv_ac_kw)
        clipped = (offered - available_dc) + (offered_ac - available_ac)
        clipped_total += clipped
        inverter_left = cap_inverter_kw
        served_ac = min(available_ac, demand[h])
        remaining_demand = demand[h] - served_ac
        served_dc = min(available_dc, remaining_demand, inverter_left)
        inverter_left -= served_dc
        inverter_flow[h] += served_dc
        served = served_ac + served_dc
        surplus_dc = available_dc - served_dc
        surplus_ac = available_ac - served_ac
        deficit = demand[h] - served
        pv_to_load[h] = served
        headroom = max(ceiling - energy, 0.0)
        charge_dc = max(min(surplus_dc, power_limit, headroom / eta_charge), 0.0)
        energy += eta_charge * charge_dc
        headroom = max(ceiling - energy, 0.0)
        charge_ac = max(min(surplus_ac, inverter_left, power_limit - charge_dc,
                            headroom / eta_ac), 0.0)
        energy += eta_ac * charge_ac
        inverter_left -= charge_ac
        inverter_flow[h] += charge_ac
        charge_pv = charge_dc + charge_ac
        charge[h] = charge_pv
        curtailed[h] = (surplus_dc - charge_dc) + (surplus_ac - charge_ac) + clipped
        sun_covers = deficit <= 1e-9
        need_h = need_now[h]
        next_h = need_next[h]
        peak_h = peak_now[h]
        loss_h = loss_reserve[h]
        if to_full:
            # The forecast battery, from the energy it holds now, to the first hour it would
            # be full (part G of session 4 quattuordecies).
            forecast = energy
            cum = 0.0
            best = 0.0
            cum_peak = 0.0
            best_peak = 0.0
            first = 0.0
            best_next = 0.0
            lost = 0.0
            for k in range(window_h):
                t = h + k
                if t >= n:
                    break
                if k >= 1:
                    lost += losses[t]
                back = eta_charge * eta_discharge * f_surplus[t]
                cum += f_deficit[t] - back
                cum_peak += f_above[t] - back
                forecast += eta_charge * f_surplus[t] - f_deficit[t] / eta_discharge
                if cum > best:
                    best = cum
                if cum_peak > best_peak:
                    best_peak = cum_peak
                if k == 0:
                    first = cum
                elif cum - first > best_next:
                    best_next = cum - first
                if forecast >= ceilings[t] - 1e-9:
                    break
            need_h = margin * best
            next_h = margin * best_next
            peak_h = margin * best_peak if count_peak else 0.0
            loss_h = lost
        need = max(need_h, deficit)
        # What the battery must hold above its floor for the need: the need at the load over
        # the discharge efficiency, and its own self-discharge until the surplus.
        holds = (energy - floor - loss_h) * eta_discharge

        # --- on or off this hour
        held = running and run_time < min_run_h - 1e-9
        # Hours of this hour that pass before the set starts: a threshold crossed within the
        # hour starts it at the crossing, the battery serving the load until then.
        before = 0.0
        crossing = 0.0
        if deficit > 1e-12 and energy > start_energy:
            crossing = min((energy - start_energy) * eta_discharge / deficit, 1.0)
        if running and not held:
            if mode == 2:
                if sun_covers or holds >= need - 1e-9:
                    running = False
            elif energy >= min(stop_energy, ceiling) - 1e-9:
                running = False
        elif not running:
            if mode == 1:
                if energy - deficit / eta_discharge < start_energy:
                    running = True
                    before = crossing
            elif not sun_covers and holds < need - 1e-9:
                if not late_start:
                    running = True
                elif holds < peak_h - 1e-9:
                    # Above the low threshold, but the battery no longer holds what the set
                    # cannot carry at the peak: it starts now (part B1).
                    running = True
                elif energy - deficit / eta_discharge < start_energy:
                    running = True
                    before = crossing
            if running:
                started[h] = True
                run_time = 0.0

        tau = 0.0
        power = 0.0
        rate = 0.0
        to_load = 0.0
        window = 1.0 - before
        at_run = energy - deficit * before / eta_discharge
        if running:
            # The charge the set can send the battery while it runs [kW at the inverter].
            accept = max(min(power_limit - charge_pv, inverter_left), 0.0)
            if mode == 1 and charge_setting_kw > 0.0:
                accept = min(accept, charge_setting_kw / eta_charge)
            if deficit >= cap_generator_kw:
                power = cap_generator_kw
                rate = 0.0
            else:
                power = max(min(cap_generator_kw, deficit + accept), min_load_kw)
                rate = min(accept, power - deficit)
            to_load = min(deficit, power)
            if rate > 1e-12:
                if mode == 1:
                    target = min(stop_energy, ceiling)
                    tau = (target - at_run) / (eta_charge * rate)
                else:
                    # Stop once the battery holds the rest of the way, this hour's remainder
                    # included, so that it ends the hour with the need after it.
                    target = (floor + loss_h
                              + (next_h + deficit * window) / eta_discharge)
                    tau = (target - at_run) / (eta_charge * rate + deficit / eta_discharge)
                    if floor + loss_h + next_h / eta_discharge > ceiling:
                        tau = window
            else:
                tau = window
            if run_time + tau < min_run_h:
                tau = min_run_h - run_time
            tau = min(max(tau, 0.0), window)
            if tau <= 1e-9:
                running = False
                if started[h]:
                    started[h] = False
                tau = 0.0

        if running:
            stored = min(rate * tau, max(ceiling - at_run, 0.0) / eta_charge)
            set_energy = power * tau
            spare = set_energy - to_load * tau - stored
            battery_need = deficit - to_load * tau
            after_charge = energy + eta_charge * stored
            deliverable = max(after_charge - floor, 0.0) * eta_discharge
            delivered = max(min(battery_need, deliverable, power_limit, inverter_left), 0.0)
            unserved[h] = max(battery_need - delivered, 0.0)
            change = eta_charge * stored - delivered / eta_discharge
            if change >= 0.0:
                net = change / eta_charge
                charge[h] += net
                gen_charge[h] = net
                inverter_flow[h] += net
                output = (deficit - unserved[h]) + net + spare
            else:
                given = -change * eta_discharge
                discharge[h] = given
                inverter_flow[h] += given
                output = (deficit - unserved[h]) - given + spare
            gen[h] = output
            on_h[h] = output / power if power > 0.0 else 0.0
            curtailed[h] += spare
            energy += change
            run_time += tau
            if before + tau < 1.0 - 1e-9:
                running = False
        else:
            available = max(energy - floor, 0.0) * eta_discharge
            from_battery = max(min(deficit, inverter_left, power_limit, available), 0.0)
            discharge[h] = from_battery
            energy -= from_battery / eta_discharge
            inverter_flow[h] += from_battery
            unserved[h] = max(deficit - from_battery, 0.0)

        closing = min(max(energy, floor), ceiling)
        derated = min(closing, next_ceiling[h])
        spill += closing - derated
        soc[h + 1] = derated
    return spill, clipped_total


_threshold_loop = _compile(_threshold_loop, "thresholds")


def compiled_kernels() -> dict[str, bool]:
    """Which hour-by-hour kernels are compiled, for a caller that wants to check."""
    return dict(_COMPILED)


def simulate(
    demand_kw: np.ndarray,
    specific_yield: np.ndarray,
    t_amb_c: np.ndarray,
    capacities: Capacities,
    battery: BatteryModel = BatteryModel(),
    generator: GeneratorModel = GeneratorModel(),
    controller: Controller = Controller(),
    timestep_h: float = 1.0,
    grid: "GridLink | None" = None,
    coupling=None,
) -> Dispatch:
    """Run the controller over a series and return its trajectory.

    ``coupling`` is the project's junction between the array and the plant, and what it
    carries here is the penalty on array energy that reaches storage across the load's bus.
    Omitted, the project defaults apply; a caller that holds a settings object passes its
    own, or the simulation charges a round trip the project did not declare.
    """
    customers = np.asarray(demand_kw, dtype=float)
    # The whole field produces, whichever bus each part of it is on; the split governs the
    # path to the load, not the output.
    pv = np.asarray(specific_yield, dtype=float) * capacities.pv_total_kw
    temperature = np.asarray(t_amb_c, dtype=float)
    n = customers.size
    if pv.size != n or temperature.size != n:
        raise ValueError("demand, yield and temperature must have the same length")
    if coupling is None:
        from ..settings import default_settings

        coupling = default_settings().coupling
    # The battery inverters' own consumption, where the project declares one: a constant
    # draw the plant covers like the load, under every strategy (session 4 terdecies, part
    # F; on by default since session 4 quattuordecies, a standing inverter of another make at
    # its own value, ``CouplingSpec.inverter_draw_kw``). At zero the load is the customers'
    # to the bit.
    own = (coupling.inverter_draw_kw(capacities.inverter_kw)
           if hasattr(coupling, "inverter_draw_kw")
           else float(getattr(coupling, "inverter_self_consumption_kw_per_kw", 0.0))
           * capacities.inverter_kw)
    demand = customers + own if own > 0.0 else customers

    usable = battery.usable_fraction(temperature)
    # Ceiling of the next step as well as the current one: the usable capacity follows the
    # temperature and can tighten from one hour to the next below the energy already
    # stored. A real management system derates and that excess becomes unavailable; not
    # modelling it would leave the trajectory outside the feasible set and invalidate the
    # bound, for a loss of about one per cent of capacity in one hour in sixty.
    ceilings = battery.soc_max * usable * capacities.battery_kwh
    next_ceiling = np.append(ceilings[1:], ceilings[-1])
    losses = battery.self_discharge(capacities.battery_kwh, temperature, timestep_h)
    reserve = night_reserve(demand, pv, controller)
    power_limit = battery.c_rate * capacities.battery_kwh

    gen = np.zeros(n)
    charge = np.zeros(n)
    discharge = np.zeros(n)
    curtailed = np.zeros(n)
    unserved = np.zeros(n)
    pv_to_load = np.zeros(n)
    inverter_flow = np.zeros(n)
    soc = np.zeros(n + 1)
    soc[0] = min(battery.initial_soc_fraction * battery.soc_max * capacities.battery_kwh,
                 ceilings[0] if n else 0.0)

    floor = battery.soc_min * capacities.battery_kwh
    total_array = capacities.pv_total_kw
    share_dc = (capacities.pv_kw / total_array) if total_array > 0 else 0.0
    # Array energy reaching storage across the load's bus is converted twice, up by the
    # string inverter and down again by the hybrid inverter. That second conversion is what
    # a field placed on the load's bus pays for the one it saves on the way to the load.
    eta_ac = battery.charge_efficiency * coupling.ac_double_conversion_efficiency
    grid = GridLink() if grid is None else grid
    if grid.available is None:
        grid_available = np.zeros(n, dtype=np.bool_)
    else:
        grid_available = np.asarray(grid.available, dtype=np.bool_)[:n]
        if grid_available.size != n:
            raise ValueError(
                f"the outage pattern covers {grid_available.size} hours and the year {n}")
    grid_import = np.zeros(n)
    grid_export = np.zeros(n)
    gen_charge = np.zeros(n)

    if controller.strategy != "reserve_load_following":
        dispatch = _simulate_strategy(demand, pv, soc, losses, ceilings, next_ceiling,
                                      capacities, battery, generator, controller, timestep_h,
                                      grid, floor, share_dc, eta_ac, power_limit)
        dispatch.demand_kwh = float(customers.sum())
        dispatch.self_consumption_kwh = own * n
        return dispatch

    spill, clipped_total = _controller_loop(
        n, demand, pv, soc, losses, ceilings, next_ceiling, reserve,
        gen, charge, discharge, curtailed, unserved, pv_to_load, inverter_flow,
        floor, share_dc, eta_ac, power_limit, timestep_h,
        capacities.pv_kw, capacities.pv_ac_kw, capacities.inverter_kw,
        capacities.generator_kw, battery.charge_efficiency, battery.discharge_efficiency,
        controller.generator_setpoint, generator.min_load_fraction,
        grid_available, grid_import, grid_export, float(grid.capacity_kw),
        bool(grid.exports), gen_charge)

    running = gen > 1e-9
    return Dispatch(
        generator_kw=gen, charge_kw=charge, discharge_kw=discharge, soc_kwh=soc,
        curtailed_kw=curtailed, unserved_kw=unserved,
        fuel_litres=generator.fuel_litres(gen, capacities.generator_kw, timestep_h),
        capacities=capacities, demand_kwh=float(customers.sum()),
        self_consumption_kwh=own * n,
        derating_spill_kwh=float(spill),
        pv_to_load_kw=pv_to_load, inverter_flow_kw=inverter_flow,
        clipped_kwh=float(clipped_total),
        grid_import_kw=grid_import, grid_export_kw=grid_export,
        grid_import_usd_kwh=float(grid.import_usd_kwh),
        grid_export_usd_kwh=float(grid.export_usd_kwh),
        generator_starts=running & ~np.r_[False, running[:-1]],
        generator_charge_kw=gen_charge, strategy=controller.label,
    )


def _simulate_strategy(demand, pv, soc, losses, ceilings, next_ceiling, capacities,
                       battery, generator, controller, timestep_h, grid, floor, share_dc,
                       eta_ac, power_limit) -> Dispatch:
    """The inverters' thresholds or the controller at full power over a series."""
    if timestep_h != 1.0:
        raise ValueError("the strategies of session 4 duodecies run on hourly steps; the "
                         "running time within a step is counted in hours")
    if grid.present:
        raise NotImplementedError(
            "the national grid is built into the reference rule only; under "
            f"{controller.strategy} it would have to be ordered against the set's start and "
            "stop, which is not done")
    n = demand.size
    if controller.strategy == "controller_full_power":
        need_now, need_next = forecast_need(demand, pv, controller)
        # The pack's own losses until the surplus, from the hour after this one: a need met
        # exactly at the stop is otherwise short by them at the next hour, and the set
        # restarts for seconds at a time.
        loss_reserve = np.zeros(n)
        _night_reserve_loop(n, int(controller.lookahead_hours),
                            np.append(losses[1:], 0.0), pv, demand, loss_reserve)
        peak_now = (forecast_peak_need(demand, pv, controller, capacities.generator_kw)
                    if controller.need_counts_peak else np.zeros(n))
        mode = 2
    else:
        need_now = need_next = loss_reserve = peak_now = np.zeros(n)
        mode = 1
    # The hourly series the need to the full battery reads, as its forecast gives them: each
    # hour's deficit, surplus and part of the deficit above the set's rating, under
    # persistence the mean of the same hour over the days before (``_forecast``), as R(t) is.
    to_full = mode == 2 and controller.need_until == "battery_full"
    if to_full:
        deficit_true = np.clip(demand - pv, 0.0, None)
        f_deficit = _forecast_hourly(deficit_true, controller)
        f_surplus = _forecast_hourly(np.clip(pv - demand, 0.0, None), controller)
        f_above = _forecast_hourly(np.clip(deficit_true - capacities.generator_kw, 0.0, None),
                                   controller)
    else:
        f_deficit = f_surplus = f_above = np.zeros(n)
    arrays = {k: np.zeros(n) for k in ("gen", "on_h", "gen_charge", "charge", "discharge",
                                       "curtailed", "unserved", "pv_to_load",
                                       "inverter_flow")}
    started = np.zeros(n, dtype=np.bool_)
    setting = (-1.0 if controller.generator_charge_kw is None
               else float(controller.generator_charge_kw))
    spill, clipped_total = _threshold_loop(
        n, demand, pv, soc, losses, ceilings, next_ceiling, need_now, need_next, peak_now,
        loss_reserve, arrays["gen"], arrays["on_h"], started, arrays["gen_charge"], arrays["charge"],
        arrays["discharge"], arrays["curtailed"], arrays["unserved"], arrays["pv_to_load"],
        arrays["inverter_flow"], floor, share_dc, eta_ac, power_limit,
        capacities.pv_kw, capacities.pv_ac_kw, capacities.inverter_kw,
        capacities.generator_kw, battery.charge_efficiency, battery.discharge_efficiency,
        generator.min_load_fraction, mode, controller.start_rule == "late",
        controller.start_soc * capacities.battery_kwh,
        controller.stop_soc * capacities.battery_kwh, setting,
        float(controller.min_run_hours), to_full, f_deficit, f_surplus, f_above,
        int(NEED_WINDOW_H), float(controller.reserve_multiplier),
        bool(controller.need_counts_peak))
    gen = arrays["gen"]
    return Dispatch(
        generator_kw=gen, charge_kw=arrays["charge"], discharge_kw=arrays["discharge"],
        soc_kwh=soc, curtailed_kw=arrays["curtailed"], unserved_kw=arrays["unserved"],
        fuel_litres=generator.fuel_litres(gen, capacities.generator_kw, timestep_h,
                                          running_hours=arrays["on_h"]),
        capacities=capacities, demand_kwh=float(demand.sum()),
        derating_spill_kwh=float(spill), pv_to_load_kw=arrays["pv_to_load"],
        inverter_flow_kw=arrays["inverter_flow"], clipped_kwh=float(clipped_total),
        grid_import_kw=np.zeros(n), grid_export_kw=np.zeros(n),
        generator_on_h=arrays["on_h"], generator_starts=started,
        generator_charge_kw=arrays["gen_charge"], strategy=controller.label)
