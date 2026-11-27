"""Named constants, derived from the project settings.

Every technical and economic quantity here is read from
:mod:`microgrid_expansion.settings`, which is the single place a project declares them.
This module exists only so that the symbols of the formulation keep short, stable names in
the code; it holds no values of its own.

Declaring these twice is not a style question. A second linear fuel model once lived here
and disagreed with the fitted efficiency curve by 59 % on its intercept; an inverter price
and a value of lost load once lived here and silently overrode the ones a user had supplied.
Both were found by comparing the two copies, which is not a discipline worth relying on.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .settings import best_available_solver, default_settings

_S = default_settings()

# --- economics (see settings.EconomicSettings) ------------------------------
DISCOUNT_RATE = _S.economics.discount_rate            # r
PROJECT_YEARS = _S.economics.horizon_years            # planning horizon [yr]
DIESEL_PRICE_USD_L = _S.economics.diesel_price_usd_l  # c^fuel
VOLL_USD_KWH = _S.economics.value_of_lost_load_usd_kwh
TARIFF_USD_KWH = _S.economics.tariff_usd_kwh

# --- capital and maintenance (see the equipment specifications) -------------
PV_COST_USD_KW = _S.photovoltaic.cost_usd_kw          # C^inv_pv
BATT_COST_USD_KWH = _S.battery.cost_usd_kwh           # C^inv_batt
INV_COST_USD_KW = _S.inverter.cost_usd_kw             # C^inv_inv
GEN_COST_USD_KVA = max(_S.generators, key=lambda g: g.rating_kw).cost_usd_kw

PV_LIFETIME_Y = _S.photovoltaic.lifetime_years
INV_LIFETIME_Y = _S.inverter.lifetime_years
GEN_LIFETIME_Y = max(_S.generators, key=lambda g: g.rating_kw).lifetime_years

# --- photovoltaic-side conversion (charge controllers or string inverters) --
COUPLING_ARCHITECTURE = _S.coupling.architecture
CONV_STRING_USD_KW = _S.coupling.string_inverter_cost_usd_kw
CONV_OM_RATE = _S.coupling.om_rate
CONV_LIFETIME_Y = _S.coupling.lifetime_years
DC_AC_RATIO_MAX = _S.coupling.dc_ac_ratio_max      # array per kW of hybrid inverter
AC_RATIO_MAX = _S.coupling.ac_ratio_max
AC_DOUBLE_CONVERSION_EFF = _S.coupling.ac_double_conversion_efficiency

PV_OM_RATE = _S.photovoltaic.om_rate                  # O_pv
BATT_OM_RATE = _S.battery.om_rate                     # O_batt
INV_OM_RATE = _S.inverter.om_rate                     # O_inv
GEN_OM_RATE = max(_S.generators, key=lambda g: g.rating_kw).om_rate

# --- storage ----------------------------------------------------------------
BATTERY_CHEMISTRY = _S.battery.chemistry
BATT_CYCLES = _S.battery.cycles
BATT_LIFETIME_Y = _S.battery.lifetime_years
ETA_CHARGE = _S.battery.charge_efficiency             # eta^c
ETA_DISCHARGE = _S.battery.discharge_efficiency       # eta^d
SOC_MIN_FRAC = _S.battery.soc_min                     # underline{e}
SOC_MAX_FRAC = _S.battery.soc_max                     # overline{e}

# --- generator --------------------------------------------------------------
GEN_MIN_LOAD_FRAC = min(g.min_load_fraction for g in _S.generators)   # phi^ge
GEN_CATALOG_KW = tuple(g.rating_kw for g in _S.generators)            # kappa^ge_s
GEN_SALVAGE_FRAC = max(_S.generators, key=lambda g: g.rating_kw).salvage_fraction

# --- modular unit sizes -----------------------------------------------------
PV_UNIT_KW = _S.photovoltaic.unit_kw                  # u^pv
BATT_UNIT_KWH = _S.battery.unit_kwh                   # u^batt
INV_UNIT_KW = _S.inverter.unit_kw                     # u^inv

# --- distribution network (see settings.InfrastructureSpec) -----------------
NETWORK_LOSS_FRACTION = _S.infrastructure.network_loss_fraction



@dataclass
class ModelConfig:
    """Top-level configuration for one model run."""

    # --- What is being sized ---
    site: str = "Samionta"

    # --- Stage calendar (milestone years, relative to commissioning) ---
    stage_years: tuple[int, ...] = (0, 5, 10, 15, 20)

    # --- Scenario-tree shape ---
    n_mc_paths: int = 1000               # Monte-Carlo paths drawn before reduction
    branching: tuple[int, ...] = (1, 3, 2, 2, 2)  # children per stage (root first)
    seed: int = 0
    # How the reduced outcomes are nested. ``persistent`` branches over regimes -- the
    # connection trajectory, the growth trajectory and the cost future of a path -- at the
    # first milestone after the root and holds each regime below its branch. ``fan`` reduces
    # each stage over the whole ensemble and gives every node of a stage the same children,
    # which is the tree the results before progressive connection were drawn on; along one
    # of its paths the growth trajectory and the cost future can change from one milestone
    # to the next. ``branching`` shapes the fan; ``regime_branches``, ``regime_fan`` and
    # ``root_period`` shape the persistent tree.
    tree_mode: str = "persistent"
    # Regime branches below the root. When the ensemble holds more regimes, they are reduced
    # to this many medoid regimes, each carrying the mass of its cluster.
    regime_branches: int = 3
    # Children per stage within a regime, root first. ``None``, the default, is one child
    # below the root's node of each regime and two below every node from the first milestone
    # on, whatever the calendar holds: ``(1, 1, 2, 2, 2)`` on the five milestones, so that
    # climate and the year-to-year variability branch within each regime as the formulation
    # has them (its section on the tree), at 49 nodes and 24 futures, the size of the
    # programme the fan had. A tuple of ones is the tree of session 4 bis, which built no fan
    # within a regime.
    regime_fan: tuple[int, ...] | None = None
    # Who operates the root's span in a persistent tree. ``regimes``: one node per regime
    # branch, holding the root's plant and investing nothing, so the year-0 plant is
    # operated under every regime it may meet; the root then invests and does not operate.
    # ``root``: the root operates it on the medoid of the whole ensemble, as in the fan.
    root_period: str = "regimes"
    # Centre the stage features before scaling them, and set a channel that does not vary to
    # zero (``tree.reduce._scaled``). Without it a constant channel -- the prices at year 0,
    # where every cost future starts from the same ones -- is divided by a spread of pure
    # rounding, and the distances the medoids are chosen by all come out zero: the fan's
    # root is then the first path drawn, not the medoid of year 0. Off only to reproduce the
    # fans drawn before the defect was found; the persistent tree always centres, since
    # within one cost future the prices are constant at every stage and none of its medoids
    # would otherwise be one.
    centre_features: bool = True
    # The year of its span whose demand a node carries. ``last`` is the span's last year,
    # the most demanding one of a village still connecting, which the plant really has to
    # carry; ``first`` is the milestone's own year, which the results before progressive
    # connection used. Only the demand moves: the yield, the temperature and the prices
    # remain the milestone's. The single certified year follows it (``exact.certify``).
    node_year: str = "last"
    # How the programme costs the fuel of the set a node installs. ``own``: each set of the
    # catalogue on its own minorant, chosen with the node's set and committed in proportion
    # to its own rating, which relaxes the information and nothing else. ``catalogue``:
    # every set on the line below the whole catalogue, the commitment scaled to the largest
    # set, which is how every tree stored before session 4 decies was solved; it relaxes the
    # fuel model as well, by a fifth of the 8 kW set's consumption.
    fuel_line: str = "own"
    # How the regimes of the Monte-Carlo ensemble are drawn. ``monte_carlo``: each path
    # draws its connection, growth and cost trajectories, as every stored tree was drawn,
    # so a regime's mass is its share of the paths. ``stratified``: the regimes are the
    # support of those three independent draws, each given ``n_mc_paths`` divided by their
    # number (the remainder to the first regimes in a fixed order) and its exact
    # probability as its mass; climate and the year-to-year variability are drawn within
    # each, from the same streams as under ``monte_carlo``.
    regime_sampling: str = "monte_carlo"
    # Which channels describe a regime when the regimes are reduced to ``regime_branches``.
    # ``all``: the nine stage channels of ``tree.reduce`` at every milestone after the root,
    # as every stored tree was reduced. ``without_climate``: the same without the resource
    # and the demand-yield correlation, which the regime does not set: across regimes their
    # means differ by sampling noise alone, which the scaling brings to the size of the
    # energy (session 4 decies). The reduction is then the same for every seed, and keeps the
    # cost futures at the central connection and growth. A diagnostic, off by default.
    regime_features: str = "all"
    # What the regimes are reduced to ``regime_branches`` on. ``sampled``: the means of
    # their sampled paths at the milestones (``regime_features``), as every stored tree was
    # reduced; session 4 decies found that the seed then redraws which three regimes the
    # tree keeps. ``definition``: each regime's level on each axis (low, central or high),
    # times ``regime_axis_weights``, at its exact probability (``tree.reduce.
    # definition_table``), the same on every seed by construction. Which axis the branches
    # carry is then the weights' choice, and it is the author's (point 44 of section 14):
    # ``definition`` is refused without weights, and refused when the weights do not decide.
    # Decided by the author on 26 November 2026 and the default since session 4 quindecies:
    # from the definition, the connection first, each branch its medoid, as the published
    # reduction keeps a subset of the scenarios and gives each one removed to its nearest
    # (Heitsch and Romisch 2003). ``sampled`` rebuilds every tree stored before.
    regime_reduction: str = "definition"
    # The weight of each axis of a regime, (connection, growth, cost), under
    # ``regime_reduction = "definition"``; the larger the weight, the more the branches
    # separate on that axis. Not read under ``sampled``. The connection first, the two other
    # axes alike and still in the distance, so that each branch's medoid is the regime at
    # their centre (lcc, ccc and hcc at 9/27 each); any weight of the connection from 1.01
    # to 10 keeps the same three, only the recorded error moving (session 4 quindecies, B1).
    regime_axis_weights: tuple[float, float, float] | None = (3.0, 1.0, 1.0)
    # Which paths a branch holds. ``medoid``: those of its medoid regime alone, as every
    # stored tree does, so that along a path the three trajectories are those of one village
    # and the other regimes of its cluster are represented by their medoid (the author's
    # choice of 26 November 2026). ``cluster``:
    # those of every regime of its cluster, each at its exact mass, so that the branch keeps
    # the spread of the axes it does not separate on, which the fan below it then reduces
    # stage by stage (a path of the tree may then change growth or cost future between two
    # milestones within its branch, which the distortion counts). Under ``definition`` only.
    regime_branch_paths: str = "medoid"

    # --- Time-domain reduction ---
    # Sixty-four days, which is what produced every stored tree result: 777 538 columns
    # over forty-six nodes and eleven flow variables is 1 536 steps a node, and 1 536 hours
    # is sixty-four days. The default read eight and the command line read 365, neither of
    # them the figure the results came from, and at 365 the programme grows sevenfold --
    # 5.6 million columns and sixteen gigabytes -- for a bound whose compression error is
    # measured and reported anyway.
    n_rep_days: int = 64                 # 365 or more is the whole year

    # --- Horizon and discounting, shared with the project settings ---
    # Copies, not second sources: the tree is drawn before a settings object exists, so the
    # calendar and the rate have to be here too. The project's figures govern, and
    # ``model.economics.check_one_discount_rate`` refuses a copy that disagrees rather than
    # letting a twelve-per-cent future be met with an eight-per-cent plant.
    horizon_years: int = PROJECT_YEARS
    discount_rate: float = DISCOUNT_RATE

    # The operating layer once offered a second, "rule-faithful", encoding which added the
    # night-reserve floor to the cost objective and claimed to reproduce the field
    # controller. It is gone: the rule trajectory sits below that floor in four to sixty
    # per cent of the hours, so the constraint excludes the behaviour it claims to encode,
    # and a programme minimising over a whole horizon is anticipative where the controller
    # is causal. The controller is simulated instead, which is the premise of the method.

    # --- Solver ---
    # The name only. The time limit, the tolerance and the thread count live in
    # ``settings.solver``, which the interface edits and ``solve.driver`` reads; they were
    # here as well, read by nobody, which is how a limit comes to be declared twice and
    # applied never.
    solver: str = field(default_factory=best_available_solver)
    # The relative gap the tree's programme is solved to on the sets' own fuel lines,
    # decided by the author on 25 November 2026 (point 43 of the design's section 14): 0.1 %,
    # the project's time limit of an hour kept as a guard. At one hour and 0.01 % fifteen
    # trees of session 4 decies stopped, all below 0.082 %; 0.1 % is less than an eighth of
    # the programme's spread across seeds on the most stable arm, and the cost under the
    # controller is read by simulation, not off the programme. A solve stopped above it is
    # still refused unless the caller accepts it, and every record states the gap reached
    # and the tolerance. Only the tree's programme is handed it: a year's relaxation and a
    # plant held over one year keep the project's tolerance (``settings.solver.mip_gap``).
    tree_mip_gap: float = 1e-3

    # --- Modular unit sizes (PV, battery, inverter) ---
    pv_unit_kw: float = PV_UNIT_KW
    batt_unit_kwh: float = BATT_UNIT_KWH
    inv_unit_kw: float = INV_UNIT_KW

    # --- Generator (single unit, catalogue, upgrades only) ---
    gen_catalog_kw: tuple[float, ...] = GEN_CATALOG_KW
    gen_salvage_frac: float = GEN_SALVAGE_FRAC

    # The plant already standing is declared with the village, in
    # ``settings.InstalledPlant``, not here. It was declared here as well -- four figures no
    # module read -- and the generator's default was the smallest set in the catalogue, so
    # the day anything read it every greenfield plan would have started with a generating
    # set nobody had bought.

    # --- Age of the village the tree starts from ---
    # The village age at year 0: whole months since the site's first customer connection.
    # The plan ages the community from this, milestone by milestone. Under the whole census
    # every household is that old, which is what the figure meant before households joined
    # in cohorts; under progressive connection each cohort is younger by the month it
    # joined in. Held here for the same reason as the horizon: the tree is drawn before a
    # settings object exists, and a plan built from a one-year-old village is the wrong
    # plan for a village being connected next month. Zero for a site being energised, which
    # is what the tool exists to size. A brownfield site with its own record derives its age
    # from the record instead, and this is then not read.
    maturity_months: int = 0

    # --- The network between the plant and the customer ---
    # Share of the energy injected that the distribution network consumes. Held here as
    # well as in the project settings, for the same reason the horizon and the discount
    # rate are: the tree is drawn before a settings object exists, and the demand it draws
    # is the demand the plant must produce. The default is read from the project's, so the
    # two cannot disagree: a plan and the certificate of its first year would otherwise be
    # sized for different demands.
    network_loss_fraction: float = NETWORK_LOSS_FRACTION

    def spans(self) -> tuple[int, ...]:
        """Operating years each milestone stands for: to the next one, or to the horizon."""
        years = list(self.stage_years)
        return tuple(max(int((years[k + 1] if k + 1 < len(years)
                              else int(self.horizon_years)) - year), 1)
                     for k, year in enumerate(years))

    def fan(self) -> tuple[int, ...]:
        """Children per stage within a regime, one entry per milestone, root first.

        Under ``regime_fan = None``: one at the root and at the first milestone, two at every
        later one, ``(1, 1, 2, 2, 2)`` on the five milestones."""
        if self.regime_fan is None:
            n = len(self.stage_years)
            return (1,) * min(n, 2) + (2,) * max(n - 2, 0)
        return tuple(int(n) for n in self.regime_fan)

    def tree_gap(self) -> float | None:
        """The relative gap the tree's programme is handed, or ``None`` for the project's.

        ``tree_mip_gap`` on the sets' own lines. On the catalogue's line, ``None``: every
        tree stored before session 4 decies was solved on that line at the project's own
        tolerance, and a tree rebuilt on it is solved as it was.
        """
        return float(self.tree_mip_gap) if self.fuel_line == "own" else None

    def demand_year(self, stage: int) -> int:
        """The year of a milestone's span whose demand its node carries (``node_year``)."""
        year = int(self.stage_years[stage])
        return year if self.node_year == "first" else year + self.spans()[stage] - 1

    def validate(self) -> None:
        """Check internal consistency (stage count vs branching, etc.)."""
        if len(self.branching) != len(self.stage_years):
            raise ValueError(
                "branching must have one entry per stage in stage_years"
            )
        if self.branching and self.branching[0] != 1:
            raise ValueError("the first stage is the here-and-now decision and holds one "
                             "node; branching starts after it")
        if self.n_rep_days < 1:
            raise ValueError("a node needs at least one representative day")
        if self.tree_mode not in ("fan", "persistent"):
            raise ValueError(f"tree_mode is 'fan' or 'persistent', not {self.tree_mode!r}")
        if self.node_year == "both":
            # Two operating years per node would change how the programme is indexed, for a
            # bias that ``first`` and ``last`` already bracket.
            raise ValueError(
                "node_year 'both' is not built: it would give every node two operating "
                "years, which changes how the programme is indexed, and 'first' and "
                "'last' already bracket the bias it would measure; run both of those")
        if self.node_year not in ("first", "last"):
            raise ValueError(f"node_year is 'first' or 'last', not {self.node_year!r}")
        if self.fuel_line not in ("own", "catalogue"):
            raise ValueError(f"fuel_line is 'own' or 'catalogue', not {self.fuel_line!r}")
        if not 0.0 < float(self.tree_mip_gap) < 1.0:
            raise ValueError(f"tree_mip_gap is a relative gap in (0, 1), not "
                             f"{self.tree_mip_gap!r}")
        if self.regime_sampling not in ("monte_carlo", "stratified"):
            raise ValueError("regime_sampling is 'monte_carlo' or 'stratified', not "
                             f"{self.regime_sampling!r}")
        if self.regime_features not in ("all", "without_climate"):
            raise ValueError("regime_features is 'all' or 'without_climate', not "
                             f"{self.regime_features!r}")
        if self.regime_reduction not in ("sampled", "definition"):
            raise ValueError("regime_reduction is 'sampled' or 'definition', not "
                             f"{self.regime_reduction!r}")
        if self.regime_branch_paths not in ("medoid", "cluster"):
            raise ValueError("regime_branch_paths is 'medoid' or 'cluster', not "
                             f"{self.regime_branch_paths!r}")
        if self.regime_reduction == "definition":
            weights = self.regime_axis_weights
            if weights is None or len(weights) != 3:
                raise ValueError(
                    "a reduction of the regimes from their definition needs a weight for "
                    "each axis, (connection, growth, cost): which axis the branches carry "
                    "is the author's choice (point 44), not a default")
            if min(float(w) for w in weights) < 0 or max(float(w) for w in weights) <= 0:
                raise ValueError(f"the axis weights are not negative and one at least is "
                                 f"positive, not {weights!r}")
            if self.regime_features != "all":
                raise ValueError("a reduction from the regimes' definition reads no sampled "
                                 "channel; regime_features is not to be set with it")
        elif self.regime_branch_paths != "medoid":
            raise ValueError("a branch holds its whole cluster's paths under a reduction "
                             "from the regimes' definition only, whose masses are exact")
        if self.regime_sampling == "stratified" and self.tree_mode != "persistent":
            # The fan reduces each stage over all the paths as equals, and the stratified
            # ensemble's paths are not equals when the regimes do not divide them evenly.
            raise ValueError("a stratified regime layer is drawn for the persistent tree; "
                             "the fan weighs every path alike")
        if self.tree_mode == "persistent":
            fan = self.fan()
            if len(fan) != len(self.stage_years):
                raise ValueError("regime_fan must have one entry per stage in stage_years")
            if fan[0] != 1:
                raise ValueError("the first stage is the here-and-now decision and holds "
                                 "one node; a regime's fan starts after it")
            if min(fan) < 1 or self.regime_branches < 1:
                raise ValueError("a regime needs at least one branch and one child a stage")
            if self.root_period not in ("regimes", "root"):
                raise ValueError(
                    f"root_period is 'regimes' or 'root', not {self.root_period!r}")


def crf(r: float = DISCOUNT_RATE, n: int = PROJECT_YEARS) -> float:
    """Capital recovery factor r(1+r)^n / ((1+r)^n - 1)."""
    return r * (1 + r) ** n / ((1 + r) ** n - 1)


def battery_degradation_cost() -> float:
    """Battery throughput-degradation cost c^deg [$/kWh discharged]."""
    throughput = BATT_CYCLES * (SOC_MAX_FRAC - SOC_MIN_FRAC)  # per kWh of capacity
    return BATT_COST_USD_KWH / throughput
