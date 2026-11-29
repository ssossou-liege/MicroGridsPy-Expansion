"""Project parameters, declared once and supplied by the user.

Everything the model needs that is not measured data lives here: the site, the equipment,
the economics, the operating policy and the calibration settings. They are held in one
typed tree that round-trips through a YAML file, so that sizing a new project is a matter
of editing a document rather than of editing the source, and so that the parameters behind
a published result can be archived with it.

Three principles govern what belongs here.

*One definition.* A quantity that appears in two places will eventually disagree in two
places. Every parameter has exactly one home, and the modules read it from here rather than
keeping a copy — a discipline this project adopted after three separate defects were traced
to duplicated definitions.

*Equipment describes itself.* Fuel curves belong to a generator, not to the model; a
catalogue of four ratings carries four fuel curves. Manufacturers publish consumption at
half, three-quarter and full load, so that is what the user is asked for and the efficiency
curve is fitted from it.

*Unverified values announce themselves.* A parameter nobody has sourced is marked as such
and reported, rather than passing silently as though it were measured.
"""
from __future__ import annotations

from functools import lru_cache
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any

import numpy as np

#: Physical constants: properties of matter, not choices, and so not user parameters.
DIESEL_HHV_KJ_KG = 45800.0
DIESEL_DENSITY_KG_L = 0.832
SOLAR_CONSTANT_W_M2 = 1361.0
T_STC_C = 25.0
G_STC_W_M2 = 1000.0


def crf_years(rate: float, years: float) -> float:
    """Capital recovery factor over a life that need not be a whole number of years.

    ``r / (1 - (1+r)^-L)``, the annuity of buying an asset now and again every ``L`` years
    for ever; ``r`` for a life without end, which is where it tends.
    """
    years = float(years)
    if not np.isfinite(years):
        return float(rate)
    if years <= 0.0:
        raise ValueError(f"a life of {years} years recovers nothing")
    if rate <= 0.0:
        return 1.0 / years
    return float(rate / -np.expm1(-years * np.log1p(rate)))


@dataclass
class Provenance:
    """Where a group of parameters comes from, and whether anyone has checked it."""

    source: str = "unsourced"
    verified: bool = False
    note: str = ""


@dataclass
class CurrencySettings:
    """Conversion between the currency of the field and the currency of the model.

    Equipment is quoted and tariffs are set in CFA francs, while the model computes in
    dollars. The CFA franc is pegged to the euro at a fixed parity, so only the euro-dollar
    rate moves; recording both makes a cost traceable back to the quotation it came from
    and lets a result be restated at another rate without re-sourcing anything.
    """

    local_code: str = "XOF"
    xof_per_eur: float = 655.957          # fixed parity, not a market rate
    usd_per_eur: float = 1.08
    rate_note: str = "euro-dollar rate of August 2026; update when restating costs"

    @property
    def local_per_usd(self) -> float:
        return self.xof_per_eur / self.usd_per_eur

    def to_usd(self, amount_local: float) -> float:
        """Convert an amount in the local currency into dollars."""
        return amount_local / self.local_per_usd

    def to_local(self, amount_usd: float) -> float:
        """Convert an amount in dollars into the local currency."""
        return amount_usd * self.local_per_usd


# --------------------------------------------------------------------- equipment
@dataclass
class PhotovoltaicSpec:
    """A photovoltaic module and the array losses around it."""

    unit_kw: float = 0.5                       # rated power of one panel
    #: 55 438 FCFA/kW, which is what it costs this operator to have a module on site: the
    #: supplier's price in its procurement budget of October 2025, capacity-weighted over
    #: the 764 Risen RSM132-8-650BMDG and forty LONGI LR5-72HBD-550M it buys, plus 9.56 %
    #: for duty and sea freight. That uplift is measured and not assumed: the payment
    #: ledger of July 2025 to September 2026 charges 47.9 million FCFA of duty and 3.6
    #: million of identified sea leg against 539 million of invoices from manufacturers
    #: outside the customs union.
    #:
    #: The same budget prices the module bought in Benin at 169 765 FCFA/kW, three times as
    #: much, which is the price of the importer's margin rather than of the module. Four
    #: fifths of this operator's equipment comes straight from the manufacturer, so the
    #: landed price is the one its projects face. A developer without that capacity faces
    #: the other, and the basis changes what the sizing chooses and not only what it costs.
    #:
    #: The array and not the module, which is a widening of the basis and is deliberate.
    #: The modules land at 55 438 FCFA/kW and the same budget prices everything that scales
    #: with the array at a further 36 425 FCFA/kW landed: 20 816 of mounting structure,
    #: 9 612 of solar cable, 409 of connectors, and 5 587 of the direct side's protection
    #: and distribution --- string fuses and their holders, surge arresters, the string
    #: boards and their combs, and the earthing bolt of every module frame. The sizing
    #: spends this figure per kilowatt of array, so leaving it out was tolerable while the
    #: modules were priced at retail and absurd once they are priced at the manufacturer's
    #: gate, where it is two fifths of what an installed kilowatt of array costs.
    #:
    #: The structure is taken at its own price per kilowatt-peak and not by spreading its
    #: total over the modules: the budget buys 550.4 kWc of structure for 518.6 kW of
    #: modules, one site having structure standing without modules on it, and spreading it
    #: charged every kilowatt six per cent too much for holding itself up.
    #:
    #: Labour is still nowhere, here or anywhere else in these settings, and neither is
    #: what a plant buys once whatever its size: the cabinet, the alternating side's
    #: protection and changeover, the supervision, the cameras and the lightning
    #: protection. The operator's turnkey construction contract runs at about 118 000
    #: dollars a village, which is comparable to everything the sizing does price, and both
    #: it and the per-site equipment belong to the project perimeter rather than to a
    #: capacity cost.
    cost_usd_kw: float = 151.2
    lifetime_years: int = 25
    om_rate: float = 0.018                     # annual, as a fraction of capital
    noct_c: float = 45.0
    temperature_coefficient_per_k: float = -0.0035
    derate: float = 0.85                       # soiling, wiring, mismatch, conversion
    faiman_u0_w_m2_k: float = 25.0
    faiman_u1_w_s_m3_k: float = 6.84
    provenance: Provenance = field(default_factory=lambda: Provenance(
        source="91 864 FCFA/kW landed, over the array: 55 438 of modules, capacity-weighted "
               "over those the operator's procurement budget of October 2025 buys, plus "
               "36 425 of mounting structure, solar cable, connectors and the direct "
               "side's protection and distribution from the same budget, all at the "
               "supplier's price plus the 9.56 % duty and freight measured on its payment "
               "ledger; crystalline silicon, open rack, generic thermal characteristics",
        verified=True,
        note="the price is sourced and landed, and it covers the array rather than the "
             "module alone, including everything in the budget that scales with it; no "
             "labour is in it, and nothing bought once per site, here or anywhere else in "
             "these settings. The thermal characteristics remain generic"))


@dataclass
class BatterySpec:
    """A storage pack: chemistry, limits and economics."""

    chemistry: str = "lfp"
    unit_kwh: float = 5.0                      # usable energy of one module
    #: 62 770 FCFA/kWh landed: the supplier's price in the operator's procurement budget
    #: of October 2025, capacity-weighted over the 146 DEYE SE-G10.2 packs of 10.24 kWh and
    #: twenty-three BYD LV Flex of 5 kWh it buys, plus the duty and freight its payment
    #: ledger shows. The weighting matters here more than anywhere: the DEYE pack is nine
    #: tenths of the energy bought and half the price per kilowatt-hour of the BYD, which
    #: is the pack the market quotation this all replaces was taken from.
    #:
    #: Storage is the capacity the basis moves least, a factor of 1.8 against three for the
    #: modules and nearly four for the generator. Against the array it therefore hardly
    #: moves at all: a kilowatt-hour of storage costs 0.74 kilowatts of array landed and
    #: 0.68 bought in Benin, so the storage-against-array arbitration is very nearly the
    #: one the retail prices gave. What the change of basis moves is the generator, which
    #: halves against everything else, and the conversion, which gains a quarter. The
    #: sizing is pushed towards a standby set and away from a divided array, not away from
    #: storage.
    #:
    #: The pack and not the cells, for the same reason as the array. The same budget prices
    #: everything that scales with the stored energy at a further 5 101 FCFA/kWh landed, of
    #: which 4 422 is the battery cable from 16 to 95 mm² and the rest the rack, the
    #: busbars on their supports, the fused isolator and the crimp lugs. It is a seventh of
    #: the array's basket per unit of capacity, which is why leaving it out mattered less
    #: here, and it is still seven and a half per cent of what a stored kilowatt-hour costs.
    cost_usd_kwh: float = 111.7
    #: The pack's calendar life, the ceiling on its life under ``calendar_or_cycles``: 10
    #: years (author, 27 November 2026), the first of its cycles and this life still ending
    #: the pack. The reason: home batteries of lithium iron phosphate followed in the field
    #: lose on average 2.2 percentage points of their capacity a year (Figgener et al. 2024,
    #: p. 1441), which leaves 80 % of it after about nine years. It was 16 years, without a
    #: source, until session 4 quattuordecies, then 15 (author, 26 November 2026), which no
    #: datasheet in the repository gave; ``--battery-calendar-years 15`` rebuilds the
    #: results of sessions 4 quattuordecies and 4 quindecies.
    lifetime_years: int = 10
    cycles: int = 6000
    #: When the pack is replaced: ``calendar_or_cycles``, at the shorter of its calendar life
    #: and its cycles, the default (every result before session 4 terdecies, at 16 years;
    #: again since session 4 quattuordecies, at 15, the author having judged on 26 November
    #: 2026 that the cycles alone give lives that are not realistic, 37.5 years at Samionta
    #: with its plant; and at 10 since session 4 septendecies); or ``cycles``, when it has
    #: run its cycles at its depth, with no calendar ceiling (author, 25 November 2026; the
    #: default of session 4 terdecies), an option.
    replacement: str = "calendar_or_cycles"
    om_rate: float = 0.060
    charge_efficiency: float = 0.975
    discharge_efficiency: float = 0.975
    soc_min: float = 0.05
    soc_max: float = 0.95
    #: Maximum charge or discharge power as a fraction of nameplate energy, per hour.
    c_rate: float = 0.25
    #: State of charge the plant starts from, as a fraction of the usable ceiling.
    initial_soc_fraction: float = 0.5
    provenance: Provenance = field(default_factory=lambda: Provenance(
        source="67 872 FCFA/kWh landed, over the pack: 62 770 of cells, capacity-weighted "
               "over those the operator's procurement budget of October 2025 buys, plus "
               "5 101 of rack, busbars, fused isolator, battery cable and lugs from the "
               "same budget, all at the supplier's price plus the 9.56 % duty and freight "
               "measured on its payment ledger; DEYE SE-G10.2 and BYD LV Flex, lithium "
               "iron phosphate",
        verified=True,
        note="the price is sourced, landed and weighted: the DEYE pack is nine tenths of "
             "the energy bought and half the price of the BYD the earlier quotation used "
             "alone. It covers the pack rather than the cells alone, and excludes the "
             "battery management unit, which is bought once per site. Cycle life and "
             "efficiencies remain manufacturer figures. "
             "Checked against the operator's Deye invoice of October 2025, which prices a "
             "high-voltage rack -- packs, control box and accessories -- at 89.6 $/kWh "
             "before shipping, three per cent above the same budget's export price for the "
             "SE-G10.2. Landed at the 9.56 % uplift that is 98.2 $/kWh, and at the 650 "
             "FCFA to the invoiced dollar the payment ledger shows for that order it is "
             "about 105, so the rack lands six to twelve per cent below the pack price "
             "declared here, before the cabling a 51.2 V plant needs. It is a check and "
             "not a substitute: the modelled sites are 51.2 V plants, which the weighting "
             "above describes, and a high-voltage rack is another architecture, needing a "
             "high-voltage hybrid inverter that invoice does not carry"))

    def __post_init__(self) -> None:
        if self.replacement not in ("calendar_or_cycles", "cycles"):
            raise ValueError(f"a pack is replaced on 'calendar_or_cycles' or 'cycles', not "
                             f"{self.replacement!r}")

    def degradation_usd_kwh(self) -> float:
        """Throughput cost of storage [$ per kWh discharged].

        Kept because it is the natural way to read a cycle life as a price, and it is what
        ``effective_lifetime_years`` is built on. It is no longer charged as an operating
        cost: doing that beside a pack that is also replaced on its calendar life paid for
        the same battery twice, and inflated the levelised cost by a sixth.

        Nor is it worth carrying inside the programme, and it is worth saying why once so
        that the question does not have to be reopened. The right general form is a maximum
        -- the pack costs the greater of its capital over the calendar life and its wear
        over the cycles -- and under minimisation a maximum of two linear terms is exact
        with one variable and two constraints, so the obstacle is not formulation. It is
        arithmetic. The wear term overtakes the calendar term only above

            (crf(calendar) + om) x cycles x depth
              = 0.1730 x 6000 x 0.90 = 934 kWh a year per kWh installed,

        which is 2.84 full cycles a day, every day of the year. A solar plant charges once
        a day. Every certified pack in this project runs at about 272 -- twenty-nine per
        cent of the threshold, a factor of 3.4 short -- so the calendar life is what ends
        the pack and the wear term would never be the binding one.

        The constraint would therefore be correct and inert, and inert constraints on a
        programme of a million columns are a cost with no return. If the chemistry is ever
        changed for one with a shorter cycle life, or the maintenance rate falls far enough
        to lower the calendar charge, this stops being true;
        ``test_the_calendar_life_is_what_ends_the_pack`` is what will say so.

        (Session 4 quattuordecies.) The arithmetic above compares the wear with the calendar
        charge, upkeep included; the pack's life is the shorter of the two lives, so its
        cycles end it once it delivers more than ``cycles x depth / calendar``, 540 kWh a
        year per kWh at 10 years (360 at 15). The programmes now carry the tangents of the
        annuity above the calendar's floor (``annuity_cut_factors``), so a pack cycled that
        hard is charged at its life there too.
        """
        throughput = self.cycles * (self.soc_max - self.soc_min)
        return self.cost_usd_kwh / throughput

    def cycle_limited_years(self, capacity_kwh: float,
                            annual_discharge_kwh: float) -> float:
        """Years until the pack's cycle life is spent at this rate of use.

        A pack cycled hard is worn out before its calendar life is up, and a pack barely
        used outlives its cycles by years. Which of the two binds is a property of the
        design and its dispatch, not a constant, so it is computed rather than assumed.
        """
        if capacity_kwh <= 0 or annual_discharge_kwh <= 0:
            return float("inf")
        usable = capacity_kwh * (self.soc_max - self.soc_min)
        cycles_per_year = annual_discharge_kwh / usable
        return self.cycles / cycles_per_year

    def effective_lifetime_years(self, capacity_kwh: float = 0.0,
                                 annual_discharge_kwh: float = 0.0) -> float:
        """The life that actually ends the pack, on the project's replacement basis.

        The battery is bought once and charged once. Before this, its capital was recovered
        over the calendar life *and* its throughput was charged at the cycle-life price,
        which is the same capital counted a second time. Under ``replacement =
        "calendar_or_cycles"`` the two lives compete and the shorter one sets the
        replacement interval; under ``"cycles"`` the pack is replaced when it has run its
        cycles (author, 25 November 2026), with no calendar ceiling, and a pack that does
        not discharge is never replaced. Nothing is charged per kilowatt-hour.
        """
        cycles = self.cycle_limited_years(capacity_kwh, annual_discharge_kwh)
        if self.replacement == "cycles":
            return cycles
        return min(float(self.lifetime_years), cycles)

    @property
    def throughput_per_kwh(self) -> float:
        """Energy one kilowatt-hour of pack delivers over its cycles [kWh]: cycles x depth."""
        return self.cycles * (self.soc_max - self.soc_min)

    def annuity_factor(self, rate: float, capacity_kwh: float = 0.0,
                       annual_discharge_kwh: float = 0.0) -> float:
        """Capital recovery factor of the pack at the life its use gives it.

        ``crf(r, L)`` with ``L`` from ``effective_lifetime_years``: the annuity of buying the
        pack now and again at every replacement for ever. A life past the horizon is charged
        the same way; the life-cycle cost of a single horizon (``post.economics``) credits
        what is left of the last pack at the horizon, straight-line, instead. Under
        ``"calendar_or_cycles"`` and without a dispatch it is the calendar's, as before.
        """
        if self.replacement == "cycles":
            return crf_years(rate, self.cycle_limited_years(capacity_kwh,
                                                            annual_discharge_kwh))
        if capacity_kwh <= 0.0 or annual_discharge_kwh <= 0.0:
            return crf_years(rate, float(self.lifetime_years))
        return crf_years(rate, self.effective_lifetime_years(capacity_kwh,
                                                             annual_discharge_kwh))

    def minimum_annuity_factor(self, rate: float) -> float:
        """The least capital recovery factor any use of the pack can give it.

        What a floor on the capital may charge: the calendar's under
        ``"calendar_or_cycles"`` (a pack cannot outlive it), the discount rate itself under
        ``"cycles"`` (a pack barely used is replaced so late that its annuity tends to the
        interest on its price).
        """
        if self.replacement == "cycles":
            return float(rate)
        return crf_years(rate, float(self.lifetime_years))

    def annuity_cuts(self, rate: float, lives_years: tuple = (60.0, 45.0, 35.0, 30.0, 27.0,
                                                             24.0, 22.0, 20.0, 18.5, 17.0,
                                                             15.5, 14.0, 12.0, 10.0, 8.0,
                                                             6.0, 4.5, 3.0, 2.0, 1.0)
                     ) -> tuple[tuple[float, float], ...]:
        """Linear minorants of the pack's capital annuity in its capacity and its throughput.

        Under ``"cycles"`` the annuity of a pack of ``B`` kWh discharging ``D`` kWh a year is
        ``C B f(u)``, ``u = D / (K B)`` its replacements per year, ``K`` its throughput per kWh
        and ``f(u) = crf(r, 1/u) = r / (1 - (1+r)^(-1/u))``. ``f`` is convex in ``u`` (section
        12, session 4 duodecies: with ``x = ln(1+r)/u``, ``f''`` has the sign of the derivative
        of ``-(x / (2 sinh(x/2)))^2``, which is non-negative), so each tangent ``f(u_k) +
        f'(u_k)(u - u_k)`` lies below it; and ``B f(D/(K B))`` is the perspective of ``f``,
        so ``C [(f(u_k) - f'(u_k) u_k) B + f'(u_k) D / K]`` lies below the annuity for every
        ``B > 0`` and ``D >= 0``. Returned as ``(per kWh of capacity, per kWh discharged)``,
        the first being ``r`` at ``u = 0``, tangents at the lives given. Under
        ``"calendar_or_cycles"`` one cut: the calendar's annuity per kWh, as before.
        """
        price = float(self.cost_usd_kwh)
        return tuple((price * x, price * y)
                     for x, y in self.annuity_cut_factors(rate, lives_years))

    def annuity_cut_factors(self, rate: float, lives_years: tuple = (
            60.0, 45.0, 35.0, 30.0, 27.0, 24.0, 22.0, 20.0, 18.5, 17.0, 15.5, 14.0, 12.0,
            10.0, 8.0, 6.0, 4.5, 3.0, 2.0, 1.0)) -> tuple[tuple[float, float], ...]:
        """``annuity_cuts`` per dollar of the pack's price, for a caller pricing it elsewhere
        (a node of the tree at its own cost future).

        Under ``"calendar_or_cycles"`` the annuity per dollar is ``max(c, f(u))``, ``c`` the
        calendar's ``crf(r, L_c)``: the greater of a constant and a convex function, convex,
        and its perspective ``B max(c, f(D/(K B)))`` is the greater of two jointly convex
        functions (section 12, session 4 quattuordecies, part B3). Its minorants are the
        calendar floor ``(c, 0)`` and the tangents of ``f`` at the lives up to ``L_c``; a
        tangent at a longer life lies below the floor wherever it lies above the tangent at
        ``L_c``, and adds nothing. Tangents every half year from ``L_c`` down to ten years,
        where the packs of this project end, and at the lives given below that.
        """
        k = self.throughput_per_kwh
        a = np.log1p(rate)

        def tangent(life: float) -> tuple[float, float]:
            u = 1.0 / life
            value = crf_years(rate, life)
            # f'(u) = r a e^{-a/u} / (u^2 (1 - e^{-a/u})^2)
            e = np.exp(-a / u)
            slope = rate * a * e / (u * u * (1.0 - e) ** 2)
            return value - slope * u, slope / k

        if self.replacement != "cycles":
            calendar = float(self.lifetime_years)
            lives = sorted({calendar, *[calendar - 0.5 * j for j in range(1, 11)
                                        if calendar - 0.5 * j >= 10.0],
                            *[life for life in lives_years if life < calendar]},
                           reverse=True)
            cuts = [(crf_years(rate, calendar), 0.0)] + [tangent(life) for life in lives]
            return tuple((float(x), float(y)) for x, y in cuts)
        cuts = [(float(rate), 0.0)] + [tangent(life) for life in lives_years]
        return tuple((float(x), float(y)) for x, y in cuts)

    def standing_floor_factor(self, rate: float, age_years: float) -> float:
        """The least capital recovery factor of a batch already standing, whatever its use.

        Under ``"calendar_or_cycles"`` its first replacement falls at the latest when its
        calendar life is spent, ``L_c - a`` years on, and every later one at most ``L_c``
        apart, so its factor is at least ``crf(r, L_c) / (1 + r)^(L_c - a)``: the calendar
        basis's deferral, a constant (section 12, session 4 quattuordecies, part B3). Under
        ``"cycles"`` a batch barely used is replaced so late that its factor tends to zero.
        """
        if self.replacement == "cycles":
            return 0.0
        calendar = float(self.lifetime_years)
        return crf_years(rate, calendar) / (1.0 + rate) ** max(calendar - float(age_years),
                                                               0.0)

    def standing_annuity_factor(self, rate: float, bank_kwh: float,
                                bank_discharge_kwh: float, vintage_kwh: float,
                                age_years: float, logged_discharge_kwh: float = 0.0,
                                logged_years: float = 0.0) -> float:
        """Capital recovery factor of a pack already standing.

        The bank is operated as one, so each batch delivers its share of the bank's annual
        discharge ``D``, ``D_v = D B_v / B``. What it has already delivered is its log over
        the years the log covers, and the rest of its age at the log's own rate (author, 26
        November 2026, point 52; the early months, with fewer households, are counted high,
        the prudent side); a batch without a log counts its age at ``D_v``, the model's own
        cycles, as in session 4 terdecies. Its remaining throughput lasts
        ``T_K = max((K B_v - past) / D_v, 0)`` years.

        Under ``"cycles"`` its first replacement falls at ``T_K`` and every later one at the
        bank's life, ``L = K B / D`` (session 4 terdecies, part C2): ``crf(r, L) / (1 +
        r)^T_K``; a bank that delivers nothing is never replaced, and its factor is zero.

        Under ``"calendar_or_cycles"`` (session 4 quattuordecies, part B2) the first falls at
        the first of its remaining calendar years and its remaining throughput, ``T =
        min(L_c - a, T_K)`` (never negative), and every later one at the bank's life on that
        basis, ``L = min(L_c, K B / D)``: ``crf(r, L) / (1 + r)^T``. A bank that delivers
        nothing is replaced at its calendar life, the calendar basis's deferral.
        """
        if vintage_kwh <= 0.0:
            return 0.0
        k = self.throughput_per_kwh
        calendar = float(self.lifetime_years)
        on_cycles = self.replacement == "cycles"
        if bank_kwh <= 0.0 or bank_discharge_kwh <= 0.0:
            return 0.0 if on_cycles else self.standing_floor_factor(rate, age_years)
        life = k * bank_kwh / bank_discharge_kwh
        share = bank_discharge_kwh * vintage_kwh / bank_kwh
        logged, covered = float(logged_discharge_kwh), float(logged_years)
        pace = logged / covered if covered > 0.0 else share
        past = logged + max(float(age_years) - covered, 0.0) * pace
        remaining = max((k * vintage_kwh - past) / share, 0.0)
        if not on_cycles:
            life = min(calendar, life)
            remaining = max(min(calendar - float(age_years), remaining), 0.0)
        return crf_years(rate, life) / (1.0 + rate) ** remaining

    def standing_first_replacement(self, bank_kwh: float, bank_discharge_kwh: float,
                                   vintage_kwh: float, age_years: float,
                                   logged_discharge_kwh: float = 0.0,
                                   logged_years: float = 0.0) -> dict:
        """When a standing batch is first replaced, and which term sets it (part D3).

        The two terms of ``standing_annuity_factor``: its remaining calendar years and its
        remaining throughput, the years from the plan's first milestone each gives, the first
        of the two on this basis, and the share of its throughput already spent.
        """
        k = self.throughput_per_kwh
        share = (bank_discharge_kwh * vintage_kwh / bank_kwh
                 if bank_kwh > 0.0 and bank_discharge_kwh > 0.0 else 0.0)
        logged, covered = float(logged_discharge_kwh), float(logged_years)
        pace = logged / covered if covered > 0.0 else share
        past = logged + max(float(age_years) - covered, 0.0) * pace
        throughput = (max((k * vintage_kwh - past) / share, 0.0) if share > 0.0
                      else float("inf"))
        calendar = (float("inf") if self.replacement == "cycles"
                    else max(float(self.lifetime_years) - float(age_years), 0.0))
        return {"past_discharge_kwh": past, "spent_share": past / (k * vintage_kwh),
                "years_by_calendar": calendar, "years_by_throughput": throughput,
                "first_replacement_years": min(calendar, throughput),
                "set_by": "calendar" if calendar <= throughput else "throughput"}


#: How a set's upkeep is charged (``GeneratorSpec.maintenance``).
GENERATOR_MAINTENANCE = ("capital", "running_hours", "running_hours_or_year")


@dataclass
class GeneratorSpec:
    """One generator of the catalogue, carrying its own fuel curve.

    ``fuel_l_per_h`` is what a manufacturer publishes: consumption at half, three-quarter
    and full load. The quadratic efficiency the model uses is fitted from those three
    points, so a catalogue of several ratings carries several curves rather than borrowing
    one unit's behaviour for every size.
    """

    rating_kw: float
    fuel_l_per_h: dict[float, float]
    #: Generators are quoted per kVA of apparent power while the model sizes active
    #: power, so the quotation and the power factor are held separately rather than
    #: silently conflated: at a factor of 0.8 a kVA buys only 0.8 kW.
    #:
    #: 87 891 FCFA/kVA landed: the supplier's price of the 20 kVA set in the operator's
    #: procurement budget of October 2025, plus the duty and freight its payment ledger
    #: shows. That set alone, because the same budget's 30, 66 and 80 kVA sets cost half as
    #: much per kVA and the catalogue below holds 10, 15 and 20 kVA units: a figure
    #: weighted over the large sets would price a village's standby plant at the cost of a
    #: town's. The three ratings therefore share one figure per kVA rather than three.
    #:
    #: Bought in Benin the same set is 325 000 FCFA/kVA, nearly four times as much. Of the
    #: four capacities priced here this is the one the basis moves furthest, which matters
    #: because it is the generator that decides how much storage a plant needs.
    cost_usd_kva: float = 144.7
    power_factor: float = 0.8
    lifetime_years: int = 15
    #: Upkeep as a share of the capital a year, read under ``maintenance = "capital"``. It
    #: came with the project's first skeleton (9 July 2026) from the field study's settings,
    #: neither with a source; it charges a set's upkeep whether or not the set runs.
    om_rate: float = 0.080
    #: How the set's upkeep is charged: ``capital``, ``om_rate`` of the capital a year (every
    #: result before session 4 duodecies); ``running_hours``, per hour the set runs, at
    #: ``maintenance_usd_per_running_hour``; or ``running_hours_or_year``, one service at the
    #: first of ``service_interval_hours`` of running and ``service_interval_years``, so
    #: ``max(1, hours / 500)`` services a year, each at ``500 x`` that rate (one service,
    #: 72 995 FCFA). Under either of the last two ``om_rate`` is read by nothing. Never two at
    #: once, so that the same upkeep is not charged twice. The default since session 4
    #: terdecies is the last.
    maintenance: str = "running_hours_or_year"
    #: 0.2404 $ per running hour (session 4 quattuordecies, author, 26 November 2026): one
    #: service at the operator's own bills over the 500 hours of the manufacturer's interval
    #: ("intervalles d'entretien de 500 heures", the maker's brochure in docs/generator, the
    #: source of the 500 hours). A service is the mean of the parts of the two services of
    #: 12 June 2026 in the operator's payment ledger, one for each of its two 20 kVA sets
    #: (91 250 FCFA for Samionta's, 38 250 FCFA for Gbowele's, mean 64 750), plus the labour of
    #: the two, one invoice of 29 June 2026 (16 490 FCFA, the upkeep of a generating set),
    #: shared equally for want of detail, 8 245 FCFA a service: 72 995 FCFA, 120.18 $ at 607.4
    #: FCFA to the dollar, over 500 hours. Either bill alone with its share of the labour
    #: gives 46 495 FCFA (76.55 $, 0.1531 $/h) and 99 495 FCFA (163.80 $, 0.3276 $/h), the
    #: sensitivities. Local prices, so no import uplift. Not in it: the rewinding of the
    #: alternators the same ledger pays (346 500 FCFA over three lines, January to March
    #: 2026), a repair and not a service. One figure for the three ratings, the bills being
    #: for 20 kVA sets: an upper value for the smaller ones. Until session 4 quattuordecies,
    #: 0.2132 $/h, the parts alone.
    maintenance_usd_per_running_hour: float = 72995.0 / 607.4 / 500.0
    #: The service interval, at the first of the two terms: every 500 hours of running or
    #: every year (engine oil and filter, fuel filters, air cleaner element), as the
    #: documentation of a Perkins 20 kVA set consulted gives it, an unofficial copy of the
    #: operation and maintenance manual of the 400A and 400D industrial engines (session 4
    #: terdecies, part D). No copy from Perkins itself was obtained, and the manuscript does
    #: not cite that manual; the brochure in docs/generator gives the 500 hours, nothing
    #: calendar.
    service_interval_hours: float = 500.0
    service_interval_years: float = 1.0
    min_load_fraction: float = 0.30
    salvage_fraction: float = 0.40
    provenance: Provenance = field(default_factory=Provenance)

    def __post_init__(self) -> None:
        if self.maintenance not in GENERATOR_MAINTENANCE:
            raise ValueError(f"a set's maintenance is charged on one of "
                             f"{GENERATOR_MAINTENANCE}, not {self.maintenance!r}")

    @property
    def cost_usd_kw(self) -> float:
        """Capital cost per kilowatt of active power."""
        return self.cost_usd_kva / self.power_factor

    def annual_om_rate(self) -> float:
        """Upkeep charged on the capital a year: ``om_rate``, or nothing per running hour."""
        return self.om_rate if self.maintenance == "capital" else 0.0

    def running_hour_cost_usd(self) -> float:
        """Upkeep charged per hour the set runs [$/h]: nothing on the capital basis."""
        return (self.maintenance_usd_per_running_hour
                if self.maintenance in ("running_hours", "running_hours_or_year") else 0.0)

    def maintenance_floor_hours_per_year(self) -> float:
        """Running hours a year the upkeep is charged for at least [h].

        Under ``running_hours_or_year`` a set that runs fewer hours than its interval in a
        year is still serviced once a year: its upkeep is ``rate x max(hours, 500 / 1)``,
        which is ``max(1, hours / 500)`` services at ``500 x rate`` each. Zero otherwise.
        """
        if self.maintenance != "running_hours_or_year":
            return 0.0
        return float(self.service_interval_hours) / float(self.service_interval_years)

    def efficiency_coefficients(self) -> tuple[float, float, float]:
        """Fit ``eta = a + b x + c x^2`` to the published consumption figures.

        Efficiency at part load ``x`` is the electrical output divided by the fuel power,
        so each published point gives one equation; three points determine the quadratic
        exactly, and more are fitted by least squares.
        """
        loads = np.array(sorted(self.fuel_l_per_h), dtype=float)
        if loads.size < 3:
            raise ValueError(
                f"generator {self.rating_kw} kW needs at least three fuel points, "
                f"got {sorted(self.fuel_l_per_h)}")
        litres = np.array([self.fuel_l_per_h[float(x)] for x in loads], dtype=float)

        fuel_kw = litres * DIESEL_DENSITY_KG_L * DIESEL_HHV_KJ_KG / 3600.0
        efficiency = loads * self.rating_kw / fuel_kw
        design = np.vstack([np.ones_like(loads), loads, loads ** 2]).T
        a, b, c = np.linalg.lstsq(design, efficiency, rcond=None)[0]
        return float(a), float(b), float(c)


def default_generator_catalogue() -> list[GeneratorSpec]:
    """The Perkins 400-series units available in the size range this study needs.

    Each entry carries the consumption its manufacturer publishes at half, three-quarter
    and full load, so the four ratings are genuinely distinguishable rather than one
    curve stretched over a catalogue — which matters, the certificate arbitrating between
    exactly these sizes.

    Ratings are quoted in kVA of apparent power and converted to the active power the model
    sizes. Their specific consumption is not monotone in size: the 15 kVA unit is a
    naturally aspirated three-cylinder and burns less per kilowatt-hour at full load than
    the larger four-cylinder, which is precisely the kind of detail a single scaled curve
    erases.
    """
    perkins = Provenance(
        source="Perkins 400 series, manufacturers' published consumption at 50/75/100 % "
               "load; ratings converted from kVA at the catalogue power factor",
        verified=True)
    return [
        GeneratorSpec(rating_kw=8.0, fuel_l_per_h={0.5: 1.7, 0.75: 2.3, 1.0: 3.0},
                      provenance=Provenance(source="Perkins 403A-11G1, 10 kVA — " +
                                            perkins.source, verified=True)),
        GeneratorSpec(rating_kw=12.0, fuel_l_per_h={0.5: 2.0, 0.75: 2.8, 1.0: 3.7},
                      provenance=Provenance(source="Perkins 403A-15G1, 15 kVA — " +
                                            perkins.source, verified=True)),
        GeneratorSpec(rating_kw=16.0, fuel_l_per_h={0.5: 2.9, 0.75: 4.0, 1.0: 5.3},
                      provenance=Provenance(source="Perkins 404A-22G1, 20 kVA — " +
                                            perkins.source, verified=True)),
    ]


@dataclass
class InverterSpec:
    """The hybrid inverter coupling the assets to the load."""

    unit_kw: float = 2.5
    #: 70 883 FCFA/kW landed: the supplier's price in the operator's procurement budget of
    #: October 2025, capacity-weighted over the nineteen DEYE SUN-20K and three SUN-12K it
    #: buys, plus the duty and freight its payment ledger shows. Bought in Benin the same
    #: inverters are 108 894 FCFA/kW, and the market quotation both of those replace was
    #: 250 000. It is the price that moves a divided array most.
    #: Restate through the currency block if the euro-dollar rate is updated.
    cost_usd_kw: float = 116.7
    lifetime_years: int = 10
    om_rate: float = 0.020
    provenance: Provenance = field(default_factory=lambda: Provenance(
        source="hybrid inverter, 70 883 FCFA/kW landed: the supplier's price in the "
               "operator's procurement budget of October 2025, capacity-weighted over the "
               "DEYE SUN-20K and SUN-12K it buys, plus the duty and freight measured on "
               "its payment ledger",
        verified=True,
        note="restate through the currency block if the euro-dollar rate is updated"))


@dataclass
class CouplingSpec:
    """Where the array joins the plant, and what that junction permits.

    A hybrid inverter is not a bare converter: it ships with its own maximum-power-point
    trackers, two to four of them on current three-phase units, and it expects to be the
    single authority over the battery. Bolting separate charge controllers onto the same
    lithium bank puts two regulators on one pack, and unless both answer to the same
    battery-management conversation the result is conflicting set-points and a real risk of
    overcharge. It is done — Victron coordinates its controllers and its inverters from one
    device that holds the conversation with the pack — but only inside a single
    manufacturer's ecosystem, and never by mixing brands. The model therefore does not size
    external controllers at all. Conversion on the direct-current side is *inside* the
    hybrid inverter and is bought with it.

    What that costs the design is not money but a ceiling. Integrated trackers accept only
    so much array per kilowatt of inverter — a thirty-kilowatt three-phase unit takes
    thirty-nine kilowatts of array, a ratio of about 1.3 — so enlarging the array past that
    means buying another inverter. Enlarging the *array* and enlarging the *converter* are
    thus one decision, not two.

    The alternative is to put the surplus array on the alternating-current side through its
    own string inverters, where it serves the load without passing the hybrid inverter at
    all. That has its own ceiling: off grid, whatever the load does not take must be
    absorbable by the battery inverter, which is why such an array is not sized beyond the
    hybrid inverter's own rating. It is also curtailed by frequency shift rather than by
    command, and it pays a second conversion on everything that reaches storage.

    Neither is assumed cheaper, and neither has to be chosen: the default divides the array
    between the two buses, each part limited by its own converter, so the pure arrangements
    are the corners of one search rather than two cases to be tried. ``"auto"`` remains for
    certifying the corners separately, which is how the divided array was first measured.
    """

    #: ``"dc"``, ``"ac"``, ``"mixed"``, or ``"auto"``. The divided array is the default:
    #: it holds the two pure arrangements as its corners, so nothing is given up by
    #: searching over it, and it removes the need to solve one programme per arrangement.
    architecture: str = "mixed"
    #: Array admitted per kilowatt of hybrid inverter by its integrated trackers. 1.3 is
    #: what current three-phase units publish (30 kW of inverter, 39 kW of array).
    dc_ac_ratio_max: float = 1.3
    #: Array admitted per kilowatt of hybrid inverter when coupled on the alternating side.
    #: Held at parity: off grid the battery inverter must be able to absorb the whole array
    #: the instant the load drops.
    ac_ratio_max: float = 1.0
    #: String inverters for an alternating-coupled array, 50 000 FCFA/kW. Nothing
    #: corresponds to this under direct-current coupling, the conversion being integrated.
    #:
    #: This one price is still on the Beninese market and not landed, because the operator's
    #: budget buys no string inverter: it builds on hybrids. So the arrangement comparison
    #: now prices the alternating side at retail and the direct side at the manufacturer's
    #: invoice, which penalises alternating coupling by whatever the margin on a string
    #: inverter is. The architecture the sizing selects should not be read as settled while
    #: that holds, and the way to settle it is one quotation from the same supplier.
    string_inverter_cost_usd_kw: float = 82.3
    lifetime_years: int = 12
    om_rate: float = 0.020
    #: Round-trip penalty on array energy that reaches storage through the alternating bus,
    #: converted up by the string inverter and down again by the hybrid inverter.
    ac_double_conversion_efficiency: float = 0.94
    #: The battery inverters' own consumption, a constant draw on the battery while they are
    #: on, per kilowatt of inverter installed [kW/kW]. On since session 4 quattuordecies
    #: (author, 26 November 2026, point 50), at the value of the inverter every plant of the
    #: model buys: the hybrid inverter priced at Deye's landed price (``InverterSpec``),
    #: under every architecture. Neither the maker's datasheet (Deye SUN-5/6/8/10/12K-
    #: SG04LP3-EU) nor its user manual (SUN-8/10/12K-SG04LP3, version 2.1, datasheet pp.
    #: 36-37) states a no-load consumption, so the value is the one read at night on
    #: Samionta's log: 0.236 kW unexplained by the model's discharge efficiency for its
    #: 36 kW of SUN12K, flat in the load, 0.00656 kW per kW (session 4 terdecies, part F1). A
    #: reading, not a datasheet value. Per kW rather than per unit, the sheet saying nothing
    #: either way: linear in the inverter's rating, it is the same load in the relaxation,
    #: which keeps it a minorant. It is upstream of the network's loss
    #: (``InfrastructureSpec.network_loss_fraction``), which is read against the inverters'
    #: output, and apart from the double conversion above. A standing inverter of another
    #: make carries its own (``Vintage.self_consumption_kw_per_kw``, through
    #: ``standing_inverter_draw``). Zero rebuilds every result before session 4
    #: quattuordecies.
    inverter_self_consumption_kw_per_kw: float = 0.00656
    #: The standing inverters that carry their own make's value: their kilowatts and their
    #: draw at that value [kW, kW], ``(0, 0)`` where every inverter is charged at the rate
    #: above. Set from the plant by ``ProjectSettings.stand``: at Gbowele the three Victron
    #: Quattro 48/10000/140-2x100, 24 kW and 0.18 kW at the datasheet's 60 W each (session 4
    #: quattuordecies, part C; the model given by the author on 27 November 2026).
    standing_inverter_draw: tuple = (0.0, 0.0)
    provenance: Provenance = field(default_factory=lambda: Provenance(
        source="integrated-tracker ratio from current three-phase hybrid inverter data "
               "sheets (30 kW AC / 39 kW PV); string inverters at 50 000 FCFA/kW quoted on "
               "the Beninese market (2026); parity rule for off-grid alternating coupling",
        verified=True))

    def __post_init__(self) -> None:
        # A tuple whatever it was read from, so that a project reloaded from a file equals
        # itself.
        self.standing_inverter_draw = tuple(float(x) for x in self.standing_inverter_draw)

    @property
    def inverter_draw_constant_kw(self) -> float:
        """The part of the inverters' own draw that does not scale with the rating [kW].

        The draw of a plant with ``I`` kW of inverter is ``k (I - I_s) + d_s``, ``k`` the
        rate per kW, ``I_s`` and ``d_s`` the standing inverters that carry their own make's
        value (``standing_inverter_draw``): ``k I`` plus this constant, ``d_s - k I_s``,
        linear in ``I`` wherever ``I`` holds them, as every admissible plan does.
        """
        kw, draw = (float(x) for x in self.standing_inverter_draw)
        return draw - float(self.inverter_self_consumption_kw_per_kw) * kw

    def inverter_draw_kw(self, inverter_kw: float) -> float:
        """The inverters' own draw of a plant with ``inverter_kw`` of inverter [kW]."""
        rate = float(self.inverter_self_consumption_kw_per_kw)
        if rate <= 0.0 and not any(self.standing_inverter_draw):
            return 0.0
        return max(rate * float(inverter_kw) + self.inverter_draw_constant_kw, 0.0)

    def cost_usd_kw(self, architecture: str) -> float:
        """Conversion bought per kilowatt of array, beyond the hybrid inverter itself."""
        if architecture in ("dc", "mixed"):
            # Under the divided array each part carries its own price, the one on the load's
            # bus buying string inverters where this coefficient applies to the whole field.
            return 0.0                     # the trackers come inside the inverter
        if architecture == "ac":
            return self.string_inverter_cost_usd_kw
        raise ValueError("architecture must be 'dc', 'ac' or 'mixed', "
                         f"not {architecture!r}")

    def array_ratio_max(self, architecture: str) -> float:
        """Array admitted per kilowatt of hybrid inverter under the given architecture."""
        if architecture == "dc":
            return self.dc_ac_ratio_max
        if architecture == "ac":
            return self.ac_ratio_max
        raise ValueError(f"architecture must be 'dc' or 'ac', not {architecture!r}")

    def architectures(self) -> tuple[str, ...]:
        """The architectures the search must consider.

        One under the divided array, where the split between the two buses is a decision of
        the programme rather than a case to be tried: the pure arrangements are its corners,
        so solving it once settles what solving two settled before.
        """
        return ("dc", "ac") if self.architecture == "auto" else (self.architecture,)


@dataclass
class CostTrajectory:
    """How one price moves over the planning horizon, under three futures.

    A twenty-year plan cannot be costed at today's prices. Equipment gets cheaper and fuel
    does not move predictably, and the *rates* at which they do are themselves uncertain —
    which is why they are carried as three futures rather than one, and why the sizing is
    reported across them rather than at a central case.

    Rates are real, annual, and compound: a price at year ``y`` is the base price times
    ``(1 + rate) ** y``. A negative rate is a decline. Two segments are allowed because the
    published projections break at the mid-2030s, beyond which the learning literature
    expects the decline to flatten as the cheap reductions are exhausted.
    """

    #: Annual real rate to ``break_year``, by scenario.
    early: dict[str, float] = field(default_factory=dict)
    #: Annual real rate after ``break_year``, by scenario.
    late: dict[str, float] = field(default_factory=dict)
    break_year: int = 10
    provenance: Provenance = field(default_factory=lambda: Provenance(source=""))

    def factor(self, scenario: str, years_ahead: int) -> float:
        """Multiplier on the base price ``years_ahead`` years from the base year."""
        if scenario not in self.early:
            raise ValueError(f"unknown cost scenario {scenario!r}; "
                             f"available: {sorted(self.early)}")
        first = min(years_ahead, self.break_year)
        rest = max(years_ahead - self.break_year, 0)
        return ((1.0 + self.early[scenario]) ** first
                * (1.0 + self.late[scenario]) ** rest)

    def scenarios(self) -> tuple[str, ...]:
        return tuple(self.early)


def default_cost_trajectories() -> dict[str, CostTrajectory]:
    """Price trajectories for each technology and for fuel, from the literature.

    Photovoltaic modules and their balance of system follow experience curves whose rate
    is itself declining: the industry's learning rate over 1976--2025 is put at 26 % per
    doubling and is expected to fall towards 17 % by 2050, while balance-of-system costs
    — today the larger share of a mini-grid's photovoltaic capital — learn far more slowly
    than modules. Against that, African mini-grid capital costs fell about a fifth between
    2020 and 2024 and remain roughly twice the global figure, so there is room to converge
    that a mature market does not have.

    Storage is the fastest-moving and the best documented. The three futures below reproduce
    the reductions a national laboratory publishes for small-scale battery storage between
    2022 and 2035 — seventeen, thirty and fifty-two per cent — and the flattening it
    projects thereafter.

    Fuel is the one that does not learn. The near-term outlook is dominated by supply shocks
    rather than by any trend, and the long-run scenarios disagree in sign: prices rise to
    2050 where policy does not tighten, and fall where it does. The three futures are
    therefore built around a flat real price rather than around a forecast, which is an
    admission of ignorance rather than a projection.

    Scenario names are shared across technologies so that a draw is coherent: ``low``
    reduces prices slowly, ``central`` at the published median, ``high`` quickly. For fuel,
    the same names order the *price*, not the rate of learning — ``high`` is the expensive
    fuel future, which is the one that favours a larger array.
    """
    learning = Provenance(
        source="photovoltaic: experience curve at 26 % per doubling over 1976-2025, "
               "expected to decline towards 17 % by 2050, with balance-of-system learning "
               "more slowly than modules; African mini-grid capital fell about 20 % over "
               "2020-2024 and stands near twice the global figure",
        verified=True,
        note="rates are inferred from published learning rates and deployment outlooks, "
             "not read from a table of prices")
    storage = Provenance(
        source="small-scale battery storage capital falls 17 %, 30 % and 52 % between "
               "2022 and 2035 under the conservative, moderate and advanced cases of a "
               "national laboratory's technology baseline, flattening to 0.3 % and 1.5 % "
               "a year thereafter",
        verified=True)
    fuel = Provenance(
        source="near-term outlooks are dominated by supply shocks rather than trend "
               "(Brent projected at 86 then 70 dollars a barrel over two consecutive "
               "years), and long-run scenarios disagree in sign; the band is centred on a "
               "flat real price",
        verified=False,
        note="the weakest-sourced trajectory of the four, and the reason the fuel price "
             "is an uncertainty axis rather than a parameter")

    return {
        "pv": CostTrajectory(early={"low": -0.015, "central": -0.030, "high": -0.050},
                             late={"low": -0.005, "central": -0.015, "high": -0.025},
                             provenance=learning),
        "battery": CostTrajectory(early={"low": -0.014, "central": -0.023, "high": -0.040},
                                  late={"low": -0.003, "central": -0.015, "high": -0.020},
                                  provenance=storage),
        # Converters follow the balance of system rather than the modules, and generating
        # sets are a mature technology whose real price barely moves.
        "inverter": CostTrajectory(early={"low": -0.010, "central": -0.020, "high": -0.030},
                                   late={"low": -0.005, "central": -0.010, "high": -0.015},
                                   provenance=learning),
        "generator": CostTrajectory(early={"low": 0.0, "central": -0.005, "high": -0.010},
                                    late={"low": 0.0, "central": -0.005, "high": -0.010},
                                    provenance=Provenance(
                                        source="reciprocating generating sets are a mature "
                                               "technology; real capital cost is taken as "
                                               "flat to slowly declining",
                                        verified=False)),
        "diesel": CostTrajectory(early={"low": -0.010, "central": 0.0, "high": 0.020},
                                 late={"low": -0.010, "central": 0.0, "high": 0.020},
                                 provenance=fuel),
    }


# ---------------------------------------------------------------------- economics
@dataclass
class EconomicSettings:
    """Discounting, fuel and the price put on unserved energy."""

    discount_rate: float = 0.08
    horizon_years: int = 25
    diesel_price_usd_l: float = 1.29
    #: Tariff the operator intends to charge; 160 FCFA/kWh. It is also the revealed lower
    #: bound of what a connected household is prepared to pay for a kilowatt-hour.
    tariff_usd_kwh: float = 0.263
    #: Whether that tariff is a *target* to be reached with a capital subsidy. When it is,
    #: the model reports the share of the investment a grant must cover for the levelised
    #: cost to fall to the target. When it is not, the project is assumed to recover its
    #: full cost and the tariff simply is the levelised cost.
    tariff_is_target: bool = True
    #: Value of lost load. See ``voll_provenance``: it fixes the reliability the design
    #: aims at, so it is reported across a range rather than asserted as one number.
    #: Least share of the demand a design must serve to be admissible, or ``None`` when
    #: reliability is priced rather than required. A concession contract usually names one,
    #: and a sizing that reports the shortfall after the fact cannot honour it: the level
    #: has to bound the search, not describe its outcome.
    min_service_fraction: float | None = None
    #: Share of the energy *billed to customers* that is actually collected. Arrears and
    #: non-technical losses keep it below one, and taking every invoice as paid is the
    #: optimistic end of an appraisal whose other end is a cost boundary that stops at the
    #: plant. One is worth as much as the other.
    #:
    #: It applies to the customer energy and not to everything the plant delivers, which is
    #: a different quantity: street lighting and the plant's own supply are served and
    #: invoiced to nobody. Those are carried by the demand, as loads, because that is what
    #: they are -- a village's street lighting burns the same hours whatever the village
    #: consumes, so the share of the delivery it represents moves with the sales and cannot
    #: be a parameter. Folding it in here would bill the street lamps at the customer tariff
    #: and then call the shortfall a collection problem.
    collection_rate: float = 1.0
    #: Annual growth of the energy billed, used by the financial appraisal alone. The
    #: sizing is done for the year and maturity stated, not for this curve; a plant that
    #: must serve the growth is what the expansion plan is for.
    demand_growth_rate: float = 0.0
    value_of_lost_load_usd_kwh: float = 1.00
    value_of_lost_load_range_usd_kwh: tuple[float, float] = (0.50, 3.00)
    #: A cost paid once by every node of the tree that adds any capacity, the root among
    #: them: bringing a crew and its equipment to the village, whatever the extension holds
    #: [$]. Zero, the default, charges nothing and leaves every model as it was (the
    #: experiment on the weight of the first stage, option A1; ``model.one_time``).
    extension_fixed_cost_usd: float = 0.0
    #: How the tree charges capital: ``annuity``, the default, each node paying the annuity
    #: of all the capacity it holds at its own prices; ``lump_sum``, each addition paid once
    #: at the price of the node that makes it, replaced at the end of its life at the
    #: price of the node standing then, and credited its linear residual value at the
    #: horizon (the experiment on the weight of the first stage, option A2;
    #: ``model.one_time``).
    capital_charging: str = "annuity"
    discount_provenance: Provenance = field(default_factory=lambda: Provenance(
        source="World Bank, Discounting Costs and Benefits in Economic Analysis of World "
               "Bank Projects, OPSPQ, May 2016",
        verified=True,
        note="the guidance derives the rate from per-capita growth through the Ramsey "
             "formula: client-country growth of about 3 % gives 6 %, and the 25-75 "
             "percentile band spans 2-10 %, while the descriptive approach suggests "
             "8-12 % for developing countries. 8 % is the lower end of the descriptive "
             "band and sits inside the Ramsey interval; the guidance asks for a "
             "sensitivity analysis over a range rather than a single value"))
    diesel_provenance: Provenance = field(default_factory=lambda: Provenance(
        source="central benchmark for the study region", verified=False,
        note="the formulation treats the fuel price as an uncertainty axis; this is its "
             "central value, not a fixed datum"))
    def __post_init__(self) -> None:
        # YAML has no tuple; normalising keeps a reloaded project equal to itself.
        self.value_of_lost_load_range_usd_kwh = tuple(
            self.value_of_lost_load_range_usd_kwh)

    tariff_provenance: Provenance = field(default_factory=lambda: Provenance(
        source="160 FCFA/kWh charged on the micro-grid (2026)", verified=True))
    voll_provenance: Provenance = field(default_factory=lambda: Provenance(
        source="bounded below by the tariff households demonstrably pay (0.26 $/kWh) and "
               "by the marginal cost of diesel generation in this model (0.40 $/kWh at "
               "the catalogue's best specific consumption), "
               "below which the optimiser would shed load rather than generate; anchored "
               "on the cost of the substitute households actually use during an outage, "
               "self-generation in Africa costing about 0.47 $/kWh and lighting and phone "
               "charging by kiosk far more per useful kilowatt-hour",
        verified=False,
        note="this parameter sets the reliability the design aims at, not merely a price; "
             "report the sizing across value_of_lost_load_range_usd_kwh rather than at the "
             "central value alone"))


# ------------------------------------------------------------------------- policy
@dataclass
class ControllerSettings:
    """Parameters of the operating rule — the policy class theta.

    ``strategy`` names the rule (``simulator.STRATEGIES``); the fields after it are read by
    the two strategies of session 4 duodecies, the first three by the reference rule and by
    the controller's look-ahead. ``simulator.Controller.from_settings`` turns this into what
    the simulation runs, and every caller goes through it.
    """

    reserve_multiplier: float = 1.0
    lookahead_hours: int = 14
    generator_setpoint: float = 0.30
    #: The inverters' strategy, the reference since session 4 terdecies (author, 25 November
    #: 2026, point 46); ``reserve_load_following`` is the rule every earlier result was
    #: computed under, kept as an option.
    strategy: str = "inverter_thresholds"
    #: The operator's settings on the inverters installed at Samionta (author, 25 November
    #: 2026): the set starts at 10 % and stops at 20 % of the state of charge. The five-minute
    #: log of 14 November 2025 to 28 July 2026 shows starts at 10 to 11 % displayed and stops
    #: at 18 to 19 % (section 12, session 4 duodecies).
    start_soc: float = 0.10
    stop_soc: float = 0.20
    #: Charge power the inverters accept from the set at the battery's terminals [kW]; None
    #: is the battery's own limit. Estimated on the same log at 6.6 kW, a plateau.
    generator_charge_kw: float | None = 6.6
    start_rule: str = "late"
    forecast: str = "perfect"
    persistence_days: int = 7
    #: Least run [h]; None is the strategy's own: half an hour under the controller (author,
    #: 25 November 2026, point 47), none under the two other strategies.
    min_run_hours: float | None = None
    #: Whether the controller's need also counts the energy the battery must give beyond
    #: the set's rating until the first surplus (session 4 terdecies, part B1).
    need_counts_peak: bool = True
    #: How far the controller's need runs: ``first_surplus``, to the first hour of
    #: photovoltaic surplus (every result before session 4 quattuordecies); or
    #: ``battery_full``, to the first hour the forecast battery would be full, at most 24 h
    #: (author, 26 November 2026, point 51; ``simulator.Controller.need_until``).
    need_until: str = "first_surplus"


# -------------------------------------------------------------------- calibration
@dataclass
class CalibrationSettings:
    """Choices made when turning measurements into archetypes and mixture laws.

    These four are what the two segmentation scripts read on their command lines, and they
    have to agree between the scripts: the outlier threshold's own help text asks the
    reader, in words, to keep it equal to the other script's. Reading both from here is that
    sentence made structural.

    Five more were declared here and were constants of the generation code with the same
    values: the minimum support (``partition.MIN_SUPPORT``), the prior strength and the
    maturity bands (``maturity.PRIOR_STRENGTH``, ``maturity.MATURITY_EDGES``) and the two
    spreads applied to an appliance's window (``generator.TIME_VARIABILITY``,
    ``generator.WINDOW_VARIABILITY``). They stay in the code, and the reason is the cache
    rather than style. A figure read at generation must be part of the demand key, or a
    project that changes it is served the cached years of the project that did not; and
    making the key carry this block would rebuild every stored year, three hours and a half,
    each time one of the parameters that cannot reach a cached year was touched. The code of
    those modules is already digested into the key, which covers them exactly.
    """

    #: Global clusters the segmentation fits, shared across months and sites.
    n_archetypes: int = 4
    #: Quantiles the monthly features are capped at before clustering.
    winsor_lower_quantile: float = 0.01
    winsor_upper_quantile: float = 0.99
    #: Robust z-score beyond which a household-month is labelled an outlier.
    outlier_mad_threshold: float = 4.5


@lru_cache(maxsize=1)
def best_available_solver() -> str:
    """The fastest solver this machine can actually run.

    The bound is the same whichever solves it, so the choice is one of runtime alone: on the
    wide boxes of the narrowing, a commercial solver returns the identical value in about
    two fifths of the time, and the narrowing is where the certification spends most of its
    wall clock once the simulations are spread across cores. The licence is checked by
    solving a trivial model rather than by importing the module, an expired or absent
    licence importing perfectly well and failing only when asked to work.
    """
    try:
        import gurobipy

        environment = gurobipy.Env(params={"OutputFlag": 0})
        environment.dispose()
        return "gurobi"
    except Exception:
        return "highs"


@dataclass
class InfrastructureSpec:
    """Everything between the power plant and the customer's lamp.

    A certified plant is not a project. The generation equipment is perhaps half of what a
    mini-grid costs: the low-voltage network, the service drop and meter at each customer,
    the civil works the plant stands on and the development spent before a shovel moves are
    the rest, and leaving them out is not a conservative simplification -- it is the single
    largest error a sizing can make. Priced at the plant alone this project's own example
    site came to three hundred dollars a household, against the eight hundred to fifteen
    hundred a West African mini-grid actually costs to connect, and reported a levelised
    cost that needed no subsidy where the real one needs a third of its capital granted.

    None of it changes which plant is cheapest -- it does not depend on the design -- so it
    shifts the certified cost without disturbing the certificate. It changes the tariff, the
    subsidy and the return, which is to say everything a developer is asked about.

    All figures default to zero. That is not an estimate: nobody can guess a village's
    network from its coordinates, and a plausible-looking default would be quoted as though
    it were sourced. Zero is visibly missing, and the interface says so.
    """

    #: The low-voltage network: poles, conductor, earthing, and the labour to string it.
    #: A lump sum, because a developer knows their layout and no per-kilometre figure
    #: transfers between a compact village and a scattered one.
    distribution_usd: float = 0.0
    distribution_lifetime_years: int = 30
    distribution_om_rate: float = 0.02

    #: Per customer connected, meter included: the service drop, the board, the meter and
    #: the labour. Single- and three-phase are separated because they differ by a factor of
    #: two or more, and because it is the productive users -- the mill, the welder, the
    #: sawmill -- that take three phases and that decide whether the plant is daytime-heavy.
    connection_single_phase_usd: float = 0.0
    connection_three_phase_usd: float = 0.0
    connection_lifetime_years: int = 15
    connection_om_rate: float = 0.02

    #: Foundations, the plant room or container, fencing, access, earthing.
    civil_works_usd: float = 0.0
    civil_lifetime_years: int = 30
    civil_om_rate: float = 0.01

    #: Feasibility, survey, permits, design, and the developer's own time before financial
    #: close. Spent once, never replaced, and carrying no maintenance.
    development_usd: float = 0.0

    #: Share of the energy injected into the low-voltage network that the network itself
    #: consumes, counted on the injection as a distribution meter reading is. The plant has
    #: to produce it, nobody is billed for it, and it sizes the plant exactly as a customer
    #: would. Applied to what travels the conductor and not to the plant's own supply, which
    #: draws from the busbar beside it.
    #:
    #: Thirteen per cent by default, measured rather than assumed. Gbowele has meters on
    #: its two feeders, and the energy they pass exceeds what its customers, its street
    #: lighting and its own supply account for by that much -- which the operator's own
    #: energy balance puts at fifteen or sixteen per cent over a longer window.
    #:
    #: Samionta is given the same figure because its instruments cannot produce one: it has
    #: no feeder meter, and the only loss visible there is whatever the plant's generation
    #: exceeds the sum of its loads, which its generation records do not resolve. Carrying
    #: Gbowele's figure makes the two villages comparable, and it is a borrowed figure, not
    #: a measurement of Samionta.
    #:
    #: It was zero until the feeders were read, on the ground that what remained varying
    #: with the load at plant level could not be told from zero once the lighting and the
    #: plant's own supply were counted as the loads they are. The feeder meters answer the
    #: same question one step closer to the customer, and they answer it differently.
    network_loss_fraction: float = 0.13
    network_loss_provenance: Provenance = field(default_factory=lambda: Provenance(
        source="Gbowele's two feeder meters against its customers' meters, with the street "
               "lighting and the plant's own supply counted as the loads they are: 13 % of "
               "the energy injected; the operator's own energy balance gives 15 to 16 % over "
               "a longer window. Samionta has no feeder meter and carries Gbowele's figure",
        verified=False,
        note="the level is consistent with October 2026 and the form is not the measured "
             "one. The unexplained gap of that month, 18.2 % at Samionta and 19.1 % at "
             "Gbowele, includes the street lighting, which the model already counts as a "
             "load, and at Gbowele the plant's own supply; net of them it is about "
             "(516 - 181) / 2 533 kWh injected at Samionta, close to 13 %, and "
             "(402 - 140) / 2 338 on Gbowele's distribution side, close to 11 %. The loss "
             "measured is flat over the day, about 0.3 kW at Gbowele and uncorrelated with "
             "the load; Samionta's residual, which mixes the loss with other uses, is flat "
             "too, at about 0.6 kW. The share of the injection is kept, and the form is left "
             "to the work on the distribution network"))

    provenance: Provenance = field(default_factory=lambda: Provenance(
        source="", verified=False,
        note="the balance of plant is site-specific and must be quoted, not defaulted; "
             "left at zero the reported cost is the plant's alone and understates the "
             "project"))

    def connections_usd(self, single_phase: int, three_phase: int) -> float:
        """Capital of connecting this many customers of each kind."""
        return (self.connection_single_phase_usd * max(int(single_phase), 0)
                + self.connection_three_phase_usd * max(int(three_phase), 0))

    def capital_usd(self, single_phase: int = 0, three_phase: int = 0) -> float:
        """Everything the plant does not buy, at year zero."""
        return (self.distribution_usd + self.civil_works_usd + self.development_usd
                + self.connections_usd(single_phase, three_phase))

    def annualised_usd_yr(self, single_phase: int = 0, three_phase: int = 0,
                          discount_rate: float | None = None,
                          horizon_years: int | None = None) -> float:
        """The same capital as an annual charge, each part over its own service life.

        Development is recovered over the project horizon rather than a service life: it
        buys no equipment, so there is nothing to replace and nothing left at the end.
        """
        from . import config as _config

        rate = _config.DISCOUNT_RATE if discount_rate is None else discount_rate
        horizon = _config.PROJECT_YEARS if horizon_years is None else horizon_years

        def annuity(amount: float, life: int, om_rate: float) -> float:
            if amount <= 0:
                return 0.0
            return amount * (_config.crf(rate, life) + om_rate)

        return (annuity(self.distribution_usd, self.distribution_lifetime_years,
                        self.distribution_om_rate)
                + annuity(self.connections_usd(single_phase, three_phase),
                          self.connection_lifetime_years, self.connection_om_rate)
                + annuity(self.civil_works_usd, self.civil_lifetime_years,
                          self.civil_om_rate)
                + annuity(self.development_usd, horizon, 0.0))


@dataclass
class GridSpec:
    """A connection to the national grid, when there is one.

    Half the projects that need sizing sit where the grid is expected within a decade, and
    the two questions a developer actually faces are whether to build for that arrival and
    what to build in the meantime. Neither is answered by treating the grid as a perfect
    source: in the countries this tool is for it is intermittent, and a connection available
    six hours in ten is a different asset from one available all day.

    Availability is stated as a share of hours and a typical outage length, because those are
    the two things an operator knows about their feeder. They generate the outage pattern
    rather than describing one, so that a sizing is not tuned to the particular outages of
    one recorded year.
    """

    #: Whether a connection exists at all. Everything else is ignored when it does not.
    connected: bool = False
    #: Share of hours the feeder is energised.
    availability: float = 0.6
    #: Typical length of an outage [h]; with the availability it sets how often they start.
    mean_outage_hours: float = 4.0
    #: Largest power the connection can draw or inject [kW]. Zero means no physical limit
    #: beyond the plant's own conversion.
    capacity_kw: float = 0.0
    #: What imported energy costs and what exported energy earns. Both are placeholders and
    #: must be replaced: a utility tariff is a regulated, banded, country-specific figure
    #: that no default can stand in for, and an injection price is often zero or absent
    #: entirely. The value below is an order of magnitude for West Africa and nothing more.
    import_usd_kwh: float = 0.11
    export_usd_kwh: float = 0.0
    #: Capital of the connection itself: line, metering, protection.
    connection_usd: float = 0.0
    #: Whether the arrival of the line is treated as an uncertainty over the horizon rather
    #: than as a fact known today. Off by default: a village where the grid is already there,
    #: or plainly is not coming, is not helped by branching a tree over a question that has
    #: an answer.
    arrival_uncertain: bool = False
    #: Chance the line arrives during each milestone, given it has not arrived before.
    arrival_hazard_by_stage: tuple[float, ...] = (0.0, 0.15, 0.20, 0.20, 0.20)
    tariff_provenance: Provenance = field(default_factory=lambda: Provenance(
        source="", verified=False,
        note="an unsourced order of magnitude; take the utility's tariff and the export "
             "price from the concession holder before sizing anything"))
    provenance: Provenance = field(default_factory=lambda: Provenance(
        source="", verified=False,
        note="availability and outage regime: to be measured on the feeder concerned"))

    def __post_init__(self) -> None:
        # YAML has no tuple, so a reloaded document brings the hazards back as a list and a
        # saved project stops equalling itself. The same normalisation the maturity edges
        # already carry.
        self.arrival_hazard_by_stage = tuple(self.arrival_hazard_by_stage)


@dataclass
class SolverSettings:
    """How the mathematical programmes are solved."""

    name: str = field(default_factory=best_available_solver)
    #: Relative gap at which a mixed-integer solve may stop. One per cent was declared here
    #: and passed to nobody, while every bound in this repository was computed at the
    #: solvers' own tolerance, which is this figure. Declaring the looser one and wiring it
    #: would have loosened all of them at once, and it would have loosened the quantity the
    #: method measures: the price of the controller is of the order of five per cent, so a
    #: one-per-cent gap consumes a fifth of it. A study that wants a looser gap passes it on
    #: its own command line, which the driver lets win over the project.
    mip_gap: float = 1e-4
    time_limit_s: int = 3600
    #: Zero means every core, which is what both solvers do unasked.
    threads: int = 0


# ------------------------------------------------------------------------- project
def _rebuild(existing, item):
    """Restore ``item`` to the type of the value it replaces, however it is nested.

    Reconstruction keyed on a field's *name* left every differently named record as a plain
    mapping; keyed on its type it survives renaming, and it reaches into dictionaries and
    lists, which is where the cost trajectories live.
    """
    if is_dataclass(existing) and isinstance(item, dict):
        fields_of = {f.name for f in fields(type(existing))}
        kwargs = {k: _rebuild(getattr(existing, k, None), v)
                  for k, v in item.items() if k in fields_of}
        return type(existing)(**kwargs)
    if isinstance(existing, dict) and isinstance(item, dict):
        return {k: _rebuild(existing.get(k), v) for k, v in item.items()}
    return item


@dataclass
class TrajectoryWeights:
    """How likely each growth trajectory is held to be, when the tree is drawn.

    The tree samples one trajectory per path and holds it over the horizon, so these three
    numbers decide what futures the year-0 decision is sized against. They were implicit
    before, a third each, written nowhere and therefore neither stated nor questionable.

    They are not estimated, and nothing here pretends otherwise. Two reference villages
    cannot say that a community is likelier to grow slowly than quickly; an equal third is
    the honest statement of that ignorance, not a measurement. What they are for is the
    other direction: a developer who does have a view, or a reader who wants to see how
    much the answer depends on not having one, can move them and watch the plant move.
    """

    slow: float = 1.0 / 3
    central: float = 1.0 / 3
    fast: float = 1.0 / 3

    def as_probabilities(self) -> tuple[float, float, float]:
        """In the order ``demand_paths.TRAJECTORIES`` lists them."""
        return (float(self.slow), float(self.central), float(self.fast))


#: The names ``ConnectionSettings`` accepts, which ``demand.connection`` reads as well.
CONNECTION_MODES = ("census", "progressive")
#: From the fewest households connected in the end to the most.
CONNECTION_TRAJECTORIES = ("low", "central", "high")
CONNECTION_PAIRINGS = ("independent", "paired")
HIGH_PLATEAUS = ("profile_lower_bound", "census")
BROWNFIELD_BRACKETS = ("own", "between_villages")


@dataclass
class ConnectionWeights:
    """How likely each connection trajectory is held to be, when the tree is drawn.

    A third each, for the reason the growth weights are: two reference villages bracket how
    many households a third will connect, and say nothing about which end it is nearer.
    """

    low: float = 1.0 / 3
    central: float = 1.0 / 3
    high: float = 1.0 / 3

    def as_probabilities(self) -> tuple[float, float, float]:
        """In the order ``demand.connection.TRAJECTORIES`` lists them."""
        return (float(self.low), float(self.central), float(self.high))


@dataclass
class ConnectionSettings:
    """How the households of the census come onto the grid.

    Connecting the whole census at year 0 sized every plan for a village that does not
    exist yet: the two reference villages connected a fifth and three fifths of theirs over
    two and a half years. ``progressive`` follows a logistic diffusion fitted on them, with
    the households joining in monthly cohorts that each age on their own clock.
    """

    #: ``progressive`` follows the fitted curves; ``census`` connects the whole census at
    #: village month 0, the model before progressive connection, kept to reproduce what was
    #: computed under it.
    mode: str = "progressive"
    #: Trajectory of the single certified year.
    trajectory: str = "central"
    weights: ConnectionWeights = field(default_factory=ConnectionWeights)
    #: ``independent`` draws the connection and the growth trajectory apart; ``paired``
    #: joins each reference village's connection to its own growth.
    pairing: str = "independent"
    #: The high plateau while Gbowele's is not identified: the smallest its record does not
    #: reject at 95 %, or the whole census, the conservative end for sizing.
    high_plateau: str = "profile_lower_bound"
    #: A site with its own record follows its own fit (``own``), or the two villages'
    #: bracket conditioned on its observed stock (``between_villages``).
    brownfield_bracket: str = "own"
    provenance: Provenance = field(default_factory=lambda: Provenance(
        source="logistic fit of the connected household stock in the operator's customer "
               "roster and the meter archive, Samionta from June 2023 and Gbowele from "
               "June 2024 to October 2026 (demand/build_connection_curves.py, "
               "data/ramp_params/reference/connection_curves.csv)",
        verified=False,
        note="Samionta's plateau is identified, 49 households (s.e. 1.9, optimistic for a "
             "cumulative series); Gbowele's is not: 96 households are connected and its "
             "record rejects any plateau below 124, which the high trajectory reads as its "
             "plateau. Two villages bracket a third: the spread between them is carried, "
             "the within-site errors are not drawn"))


@dataclass
class Vintage:
    """One batch of capacity already standing, and the calendar year it went in.

    Capacity alone is not enough to price an existing asset. What the project still owes on
    it is the replacement it will need, and when that falls due depends on how much of its
    service life is already spent: a converter installed this year and one installed nine
    years ago are the same kilowatt and not remotely the same liability.
    """

    #: Kilowatts, or kilowatt-hours for storage. Whatever unit the technology is sized in.
    capacity: float = 0.0
    #: Calendar year of commissioning. A year's resolution is enough: it moves the deferral
    #: factor by a few per cent of a term that is itself a fraction of the annuity.
    commissioned_year: int = 0
    #: Storage only: the energy this batch delivered over the part of its service its log
    #: covers [kWh], and how many years that is. The rest of its age is counted at the log's
    #: own rate (author, 26 November 2026, point 52), and without a log at the cycles the
    #: model gives it (``BatterySpec.standing_annuity_factor``). Zero is no log.
    logged_discharge_kwh: float = 0.0
    logged_years: float = 0.0
    #: Inverters only: this batch's own consumption per kW where its make is not the one the
    #: model buys [kW/kW]; ``None`` takes ``CouplingSpec.inverter_self_consumption_kw_per_kw``.
    self_consumption_kw_per_kw: float | None = None


@dataclass
class InstalledPlant:
    """The plant already on the ground, which a plan extends rather than invents.

    Both reference villages have been running for years, and every plan computed for them
    was nonetheless a greenfield plan. That is wrong in two directions at once. It charges
    the project for an array, a pack and a converter that are standing and paid for, which
    overstates what the next step costs. And it leaves the search free to answer with a
    plant smaller than the one in service, which is not an answer: nobody uninstalls a
    working array to follow a plan.

    Each technology holds a *list* of vintages, because neither village has a single age.
    Samionta's field is 17.48 kWp from February 2024 and 8.38 kWp more from November 2025;
    its storage is 55 kWh from 2024 and 40 kWh more from July 2026. One age per technology
    would charge those at the same deferral, and the error runs in the project's favour,
    which is the direction that does not get noticed.

    Everything defaults to empty, and silence is read as bare ground. That is the honest
    reading: inventing a plant for a village that has none would charge it for equipment
    nobody bought, which is the mirror of the fault this block exists to fix.
    """

    #: Calendar year the plan's first milestone falls in. The ages are measured from it.
    #: It is not ``ProjectSettings.year``, which names the meteorological year the demand
    #: and the resource are built for: a plan decided in 2026 may well be studied on the
    #: weather of 2025, and conflating the two would age the plant by the wrong interval.
    base_year: int = 2026
    #: Array on the hybrid inverter's own trackers, feeding the battery's bus.
    pv: tuple[Vintage, ...] = ()
    #: Array on string inverters, feeding the load's bus.
    pv_ac: tuple[Vintage, ...] = ()
    battery: tuple[Vintage, ...] = ()
    inverter: tuple[Vintage, ...] = ()
    generator: tuple[Vintage, ...] = ()

    #: The technologies this block describes, in the order the cost coefficients use.
    TECHNOLOGIES = ("pv", "battery", "inverter", "generator", "pv_ac")

    def vintages(self, technology: str) -> tuple[Vintage, ...]:
        """The batches of one technology, oldest first."""
        if technology not in self.TECHNOLOGIES:
            raise ValueError(f"unknown technology {technology!r}; "
                             f"available: {', '.join(self.TECHNOLOGIES)}")
        return tuple(sorted(getattr(self, technology),
                            key=lambda v: v.commissioned_year))

    def capacity(self, technology: str) -> float:
        """Total capacity of one technology, every vintage together."""
        return float(sum(v.capacity for v in self.vintages(technology)))

    def age_years(self, vintage: Vintage) -> float:
        """Service life already spent, in years, never negative.

        A batch commissioned after the plan's first milestone is treated as new rather than
        as owed a credit: the plan cannot take delivery before it begins.
        """
        return float(max(self.base_year - int(vintage.commissioned_year), 0))

    @property
    def is_empty(self) -> bool:
        """Whether this describes bare ground."""
        return all(not getattr(self, name) for name in self.TECHNOLOGIES)

    def inverter_draw(self) -> tuple[float, float]:
        """The standing inverters of another make: their kW and their own draw [kW, kW].

        The batches that carry their own value (``Vintage.self_consumption_kw_per_kw``); the
        others are charged at the coupling's rate, as an inverter the plan buys
        (``CouplingSpec.standing_inverter_draw``).
        """
        own = [v for v in self.vintages("inverter") if v.self_consumption_kw_per_kw is not None]
        return (float(sum(v.capacity for v in own)),
                float(sum(v.capacity * v.self_consumption_kw_per_kw for v in own)))


#: The plant standing at each reference village, as its operator declares it and the
#: production logs corroborate it. Not a default: ``ProjectSettings.installed`` stays empty,
#: so every figure computed before this one is unchanged and a brownfield plan is asked for
#: rather than assumed.
#:
#: Two unit conventions meet here and they are not interchangeable. Victron plates its
#: inverters in kVA, which this project converts at 0.8 kW per kVA -- the same factor the
#: generating-set catalogue above is built on, where 10, 15 and 20 kVA become 8, 12 and
#: 16 kW. Deye plates in watts, so a SUN12K is twelve kilowatts and converting it would
#: understate it by a fifth. The 20 kVA sets of both villages are therefore 16 kW, Gbowele's
#: 30 kVA of Quattro is 24 kW, and Samionta's three and then four SUN12K are 36 and 48 kW.
REFERENCE_PLANTS: dict[str, "InstalledPlant"] = {
    # On trial from June 2023 (first readings on 11 June 2023), on the installations its
    # commercial service has run on since February 2024; the ages count from the trial
    # (author, 26 November 2026, point 52), at the year's resolution 2023 for the first
    # field, the 55 kWh pack, the 36 kW of inverter and the set. The field was extended in
    # November 2025, and on 29 July 2026 the storage went from 55 to 95 kWh while a repaired
    # conversion unit was reinstalled, taking the three SUN12K to four. Direct-current
    # coupling throughout: one hybrid inverter with its own trackers and no string inverter,
    # so nothing on the load's bus. The inverters are Deye's, the make the model buys.
    #
    # The 55 kWh pack's log: the plant's hourly log of 14 November 2025 to 28 July 2026, the
    # pack alone, 257 days, 11 466.7 kWh discharged (329 equivalent cycles a year on the 90 %
    # window), read in place in the manuscript's calculations and never copied (session 4
    # terdecies, part C); the years it does not cover at its rate. The 40 kWh of 29 July 2026
    # have no log before the plan begins.
    "Samionta": lambda: InstalledPlant(
        base_year=2026,
        pv=(Vintage(17.48, 2023), Vintage(8.38, 2025)),
        battery=(Vintage(55.0, 2023, logged_discharge_kwh=11466.7, logged_years=0.704),
                 Vintage(40.0, 2026)),
        inverter=(Vintage(36.0, 2023), Vintage(12.0, 2026)),
        generator=(Vintage(16.0, 2023),)),
    # On trial from June 2024 (first readings on 18 June 2024) and commissioned October 2024,
    # unchanged since; the ages count from the trial, 2024 at the year's resolution either
    # way. The field is genuinely divided between the two buses -- three Victron solar
    # chargers on the battery's and a photovoltaic inverter on the load's -- which is what
    # the model calls mixed coupling. The plate is the authority on the total, 22.45 kWp,
    # and the Victron export is the authority on the split: peaks of 16.11 kW across the
    # chargers against 6.06 kW on the alternating side, so 72.7 per cent of the field on the
    # battery's bus and the rest on the load's.
    #
    # The pack's log: the Victron export of 21 September 2025 to 24 March 2026, 185 days,
    # 7 713.3 kWh discharged by the system's battery power (423 equivalent cycles a year on
    # the 90 % window), read in place and never copied (session 4 terdecies, part C); the
    # years it does not cover at its rate.
    #
    # The inverter: three Victron Quattro 48/10000/140-2x100 on one three-phase VE.Bus
    # system, the model given by the author on 27 November 2026 (session 4 septendecies,
    # part A2), which the export's three device serial numbers and the 30 kVA of the
    # operator's plate had suggested (session 4 quattuordecies, part C1). Victron's
    # datasheet (Quattro 3-15 kVA, July 2022) gives the 48/10000 a no-load consumption of
    # 60 W in its normal mode (40 W with AES, 15 W searching): 180 W for the three, the
    # 0.18 kW kept for the 24 kW the model counts, 0.0075 kW per kW.
    "Gbowele": lambda: InstalledPlant(
        base_year=2026,
        pv=(Vintage(22.45 * 16.11 / 22.17, 2024),),
        pv_ac=(Vintage(22.45 * 6.06 / 22.17, 2024),),
        battery=(Vintage(40.0, 2024, logged_discharge_kwh=7713.3, logged_years=0.507),),
        inverter=(Vintage(24.0, 2024, self_consumption_kw_per_kw=0.180 / 24.0),),
        generator=(Vintage(16.0, 2024),)),
}


def reference_plant(site: str) -> InstalledPlant:
    """The plant standing at one reference village, or bare ground for anywhere else.

    A village this project has no record of is bare ground, which is the honest reading:
    inventing a plant for it would charge it for equipment nobody bought.
    """
    build = REFERENCE_PLANTS.get(str(site))
    return build() if build is not None else InstalledPlant()


@dataclass
class ProjectSettings:
    """Everything a project needs beyond its measured data."""

    site: str = "Samionta"
    year: int = 2025
    demand_trajectory: str = "central"
    #: The village age at the plan's year 0: zero for a site being energised. A village with
    #: a plant and a record derives its age from the record instead.
    maturity_months: int = 0
    seed: int = 0
    #: A factor on the productive-use intensity the rule reads, for the certified year
    #: alone. One is the calibration as measured; the sensitivity of section 14, point 14,
    #: scales it to what a village's record shows against what the rule expects there.
    productive_intensity_scale: float = 1.0

    #: What the tree is drawn over. ``demand_trajectory`` above is a different question: it
    #: fixes one trajectory for the reference year, which is a study of a demand assumed,
    #: while these weigh the futures the expansion plan is sized against.
    trajectory_weights: TrajectoryWeights = field(default_factory=TrajectoryWeights)
    #: How the households come onto the grid, for the reference year and for the tree.
    connection: ConnectionSettings = field(default_factory=ConnectionSettings)

    currency: CurrencySettings = field(default_factory=CurrencySettings)
    photovoltaic: PhotovoltaicSpec = field(default_factory=PhotovoltaicSpec)
    battery: BatterySpec = field(default_factory=BatterySpec)
    inverter: InverterSpec = field(default_factory=InverterSpec)
    coupling: CouplingSpec = field(default_factory=CouplingSpec)
    cost_trajectories: dict[str, CostTrajectory] = field(
        default_factory=default_cost_trajectories)
    generators: list[GeneratorSpec] = field(default_factory=default_generator_catalogue)
    economics: EconomicSettings = field(default_factory=EconomicSettings)
    controller: ControllerSettings = field(default_factory=ControllerSettings)
    calibration: CalibrationSettings = field(default_factory=CalibrationSettings)
    grid: GridSpec = field(default_factory=GridSpec)
    infrastructure: InfrastructureSpec = field(default_factory=InfrastructureSpec)
    #: What is already built. Empty means bare ground; see ``InstalledPlant``.
    installed: InstalledPlant = field(default_factory=InstalledPlant)
    solver: SolverSettings = field(default_factory=SolverSettings)

    def stand(self, plant: InstalledPlant) -> "ProjectSettings":
        """Put a standing plant into the project, with its inverters' own draw.

        The plant is the floor of the plan and what it still owes; its inverters of another
        make than the one the model buys carry their own consumption
        (``InstalledPlant.inverter_draw``, ``CouplingSpec.standing_inverter_draw``). Returns
        the project.
        """
        from dataclasses import replace

        self.installed = plant
        self.coupling = replace(self.coupling, standing_inverter_draw=plant.inverter_draw())
        return self

    # ---------------------------------------------------------------- validation
    def validate(self) -> None:
        """Reject a configuration that cannot describe a real plant."""
        from .battery import CHEMISTRIES

        if self.battery.chemistry not in CHEMISTRIES:
            raise ValueError(f"unknown battery chemistry {self.battery.chemistry!r}; "
                             f"available: {sorted(CHEMISTRIES)}")
        if not 0.0 <= self.battery.soc_min < self.battery.soc_max <= 1.0:
            raise ValueError("battery state-of-charge limits must satisfy 0 <= min < max <= 1")
        if not 0.0 < self.economics.discount_rate < 1.0:
            raise ValueError("the discount rate must lie strictly between 0 and 1")
        if self.grid.connected:
            if not 0.0 < self.grid.availability <= 1.0:
                raise ValueError("grid.availability must lie in (0, 1]")
            if self.grid.mean_outage_hours <= 0:
                raise ValueError("grid.mean_outage_hours must be positive")
        if self.coupling.architecture not in ("dc", "ac", "mixed", "auto"):
            raise ValueError("coupling.architecture must be 'dc', 'ac', 'mixed' or "
                             f"'auto', not {self.coupling.architecture!r}")
        if min(self.coupling.dc_ac_ratio_max, self.coupling.ac_ratio_max) <= 0.0:
            raise ValueError("the array-to-inverter ratios must be strictly positive")
        if self.economics.horizon_years <= 0:
            raise ValueError("the horizon must be a positive number of years")
        if self.economics.capital_charging not in ("annuity", "lump_sum"):
            raise ValueError("economics.capital_charging is 'annuity' or 'lump_sum', not "
                             f"{self.economics.capital_charging!r}")
        if float(self.economics.extension_fixed_cost_usd) < 0.0:
            raise ValueError("an extension's fixed cost cannot be negative, not "
                             f"{self.economics.extension_fixed_cost_usd}")
        if not 0.0 <= self.infrastructure.network_loss_fraction < 1.0:
            raise ValueError(
                "the network loss is a share of the energy injected and must lie in "
                f"[0, 1), not {self.infrastructure.network_loss_fraction}")
        if not self.generators:
            raise ValueError("the generator catalogue must not be empty")
        ratings = [g.rating_kw for g in self.generators]
        if len(set(ratings)) != len(ratings):
            raise ValueError(f"duplicate generator ratings in the catalogue: {ratings}")
        for generator in self.generators:
            generator.efficiency_coefficients()          # raises if under-specified
            if not 0.0 <= generator.min_load_fraction < 1.0:
                raise ValueError(f"minimum loading of the {generator.rating_kw} kW unit "
                                 "must lie in [0, 1)")
        if self.demand_trajectory not in ("slow", "central", "fast"):
            raise ValueError(f"unknown demand trajectory {self.demand_trajectory!r}")
        if not float(self.productive_intensity_scale) > 0.0:
            raise ValueError("the productive intensity scale must be positive, not "
                             f"{self.productive_intensity_scale}")

        # Refused rather than normalised. Weights that do not sum to one are not a scaling
        # mistake to be absorbed: they are a reader who has changed one of three numbers and
        # not the others, and quietly rescaling would answer a question they did not ask.
        weights = self.trajectory_weights.as_probabilities()
        if any(w < 0.0 for w in weights):
            raise ValueError(f"trajectory weights must be non-negative, got {weights}")
        if abs(sum(weights) - 1.0) > 1e-6:
            raise ValueError(
                f"trajectory weights must sum to one, got {sum(weights):.6f} "
                f"from {weights}")

        connection = self.connection
        for name, value, allowed in (
                ("mode", connection.mode, CONNECTION_MODES),
                ("trajectory", connection.trajectory, CONNECTION_TRAJECTORIES),
                ("pairing", connection.pairing, CONNECTION_PAIRINGS),
                ("high_plateau", connection.high_plateau, HIGH_PLATEAUS),
                ("brownfield_bracket", connection.brownfield_bracket, BROWNFIELD_BRACKETS)):
            if value not in allowed:
                raise ValueError(f"unknown connection.{name} {value!r}; choose from "
                                 f"{list(allowed)}")
        # Refused rather than normalised, as the growth weights are.
        weights = connection.weights.as_probabilities()
        if any(w < 0.0 for w in weights):
            raise ValueError(f"connection weights must be non-negative, got {weights}")
        if abs(sum(weights) - 1.0) > 1e-6:
            raise ValueError(
                f"connection weights must sum to one, got {sum(weights):.6f} "
                f"from {weights}")

        low, high = self.economics.value_of_lost_load_range_usd_kwh
        if not 0 < low <= self.economics.value_of_lost_load_usd_kwh <= high:
            raise ValueError(
                "the value of lost load must lie inside its own reported range")
        if self.economics.value_of_lost_load_usd_kwh < self.economics.tariff_usd_kwh:
            raise ValueError(
                "the value of lost load cannot fall below the tariff households pay: "
                "they demonstrably value a kilowatt-hour at least that much")

    def unverified(self) -> list[tuple[str, Provenance]]:
        """Every parameter group nobody has sourced, so the software can say so."""
        found: list[tuple[str, Provenance]] = []

        def walk(obj: Any, path: str) -> None:
            if isinstance(obj, Provenance):
                if not obj.verified:
                    found.append((path, obj))
                return
            if is_dataclass(obj):
                for f in fields(obj):
                    walk(getattr(obj, f.name), f"{path}.{f.name}" if path else f.name)
            elif isinstance(obj, (list, tuple)):
                for i, item in enumerate(obj):
                    walk(item, f"{path}[{i}]")
            elif isinstance(obj, dict):
                # Parameters keyed by name — the cost trajectories, one per technology —
                # were walked past entirely, so an unsourced one announced nothing.
                for key, item in obj.items():
                    walk(item, f"{path}[{key}]")

        walk(self, "")
        return found

    # --------------------------------------------------------------------- files
    def to_dict(self) -> dict:
        return asdict(self)

    def save(self, path: str | Path) -> Path:
        """Write the parameters to a YAML document."""
        import yaml

        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(self.to_dict(), sort_keys=False,
                                       allow_unicode=True, default_flow_style=False))
        return path

    @classmethod
    def load(cls, path: str | Path) -> "ProjectSettings":
        """Read parameters from a YAML document, filling anything absent with defaults."""
        import yaml

        raw = yaml.safe_load(Path(path).read_text()) or {}
        settings = cls.from_dict(raw)
        settings.validate()
        return settings

    @classmethod
    def from_dict(cls, raw: dict) -> "ProjectSettings":
        """Build settings from a plain mapping, tolerating omitted sections."""
        def build(kind, value):
            if value is None:
                return None
            if is_dataclass(kind) and isinstance(value, dict):
                kwargs = {}
                for f in fields(kind):
                    if f.name in value:
                        kwargs[f.name] = build(f.type if is_dataclass(f.type) else None,
                                               value[f.name]) or value[f.name]
                return kind(**kwargs)
            return value

        settings = cls()
        for f in fields(cls):
            if f.name not in raw:
                continue
            value = raw[f.name]
            if f.name == "installed":
                # Rebuilt by hand, because the generic path cannot see inside a list: a
                # saved plant came back as a list of plain mappings, and a reloaded project
                # then described a village whose vintages had no dates.
                setattr(settings, f.name, InstalledPlant(
                    base_year=int(value.get("base_year", InstalledPlant.base_year)),
                    **{name: tuple(Vintage(**item) if isinstance(item, dict) else item
                                   for item in (value.get(name) or ()))
                       for name in InstalledPlant.TECHNOLOGIES}))
            elif f.name == "generators":
                setattr(settings, f.name, [
                    GeneratorSpec(**{**g, "provenance": Provenance(**g["provenance"])}
                                  if isinstance(g.get("provenance"), dict) else g)
                    for g in value])
            elif isinstance(value, dict):
                current = getattr(settings, f.name)
                if isinstance(current, dict):
                    # Parameters keyed by name — the cost trajectories, one per technology.
                    # Left as plain mappings they lose their type, and with it the
                    # provenance that says whether anybody sourced them.
                    setattr(settings, f.name,
                            {k: _rebuild(current.get(k), v) for k, v in value.items()})
                elif is_dataclass(current):
                    for key, item in value.items():
                        if not hasattr(current, key):
                            continue
                        # Rebuild a nested record from its own type rather than from its
                        # name. Keying on the name ``provenance`` left every differently
                        # named one — ``diesel_provenance``, ``voll_provenance`` — as a
                        # plain mapping, so a reloaded project reported no unsourced
                        # parameter at all and the one guarantee this file makes was void
                        # for exactly the projects that read their settings from a file.
                        existing = getattr(current, key)
                        item = _rebuild(existing, item)
                        setattr(current, key, item)
                else:
                    setattr(settings, f.name, value)
            else:
                setattr(settings, f.name, value)

        # Sections are populated attribute by attribute, which bypasses the normalisation
        # a dataclass does on construction; re-run it so a reloaded project equals itself.
        for f in fields(settings):
            section = getattr(settings, f.name)
            if is_dataclass(section) and hasattr(section, "__post_init__"):
                section.__post_init__()
        return settings


def default_settings() -> ProjectSettings:
    """The parameters this study runs with, as shipped."""
    settings = ProjectSettings()
    settings.validate()
    return settings


# ---------------------------------------------------------------------------- CLI
TEMPLATE_HEADER = """\
# Project parameters -- microgrid-expansion
#
# This document holds everything the model needs to know beyond the measured data. Edit it
# rather than the code: published results must be archivable together with the parameter
# set that produced them.
#
# A "provenance" block says where a parameter comes from and whether anyone has checked it.
# A parameter marked "verified: false" has not been sourced and should not support a
# published conclusion until it is replaced.
#
# Fuel consumptions are the manufacturer's own, at 50, 75 and 100 % of load; the efficiency
# curve is derived from them. Every size in the catalogue carries its own, which is what
# economically distinguishes the sizes the certificate arbitrates between.
"""


def write_template(path: str | Path) -> Path:
    """Write a documented parameter file for a user to edit."""
    settings = default_settings()
    written = settings.save(path)
    written.write_text(TEMPLATE_HEADER + "\n" + written.read_text())
    return written


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Project parameters.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("template", help="write a parameter file to fill in") \
        .add_argument("--output", default="project.yaml")
    sub.add_parser("check", help="validate a file and report what is unsourced") \
        .add_argument("path")

    args = parser.parse_args(argv)
    if args.command == "template":
        path = write_template(args.output)
        print(f"written {path}")
        return 0

    settings = ProjectSettings.load(args.path)
    print(f"{args.path}: valid")
    unverified = settings.unverified()
    if not unverified:
        print("every parameter is sourced.")
        return 0
    print(f"\n{len(unverified)} unverified parameter group(s):")
    for path, provenance in unverified:
        print(f"  {path}")
        print(f"      origin:  {provenance.source}")
        if provenance.note:
            print(f"      to do:   {provenance.note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
