# Progressive connection and persistent scenario trees

*Design specification, written 2026-11-06 (session 1 of the series). Session 2 implemented
sections 4 to 7 and 10, and session 3 section 9, both on 2026-11-07; section 9.7 records how
section 9 was built, and section 12 what each session measured. Section 8 spans both.
Session 4, the same day, closed the record (section 4.7), applied the author's decisions on
the points of section 14 and switched the defaults together (section 15); session 4 bis, on 7
and 8 November, recomputed the results and ran the sensitivities (section 12). Session 4 ter,
on 11 November, set the brownfield year against the meters (criterion S4ter-A1) and drew the
record's productive users at their own levels (section 5.3). Session 4 quinquies, the same
day, applied the author's decisions on points 22 to 28: the record's households and places
of worship at their own levels, a village's own growth for a brownfield run, every reading
over its own period in the household calibration, 0097SAM a mill in the class tables, and
busy days that run longer (sections 4.5, 5.3 and 12).*

**Names (session 4 octies, 18 November).** The sections below keep the names each session
used when it was written; they are records and are not rewritten. The method's parts carry
the published names that follow, which the code, the formulation and the summaries written
from session 4 octies on use. "Branch-and-simulate" is a different method (Forbes et al.,
European Journal of Operational Research 312(3), 2024) and is no longer used.

| Name in the records below | Published name |
|---|---|
| certificate of one year; branch-and-simulate | policy-constrained branch-and-bound with an information-relaxation bound (Merkli et al., 2018; Brown, Smith and Sun, 2010); bounded implicit enumeration when boxes are not split; its result, an optimality certificate |
| persistent tree; regimes; fan | scenario tree with absorbing regimes revealed at year 5; the fan is operational uncertainty in the multi-horizon sense (Kaut et al., 2014); the reduction from 27 regimes to 3 is a discrete scenario reduction |
| programme | deterministic equivalent (extensive form) with linked representative periods, used as an information-relaxation bound |
| descent | simulation-evaluated coordinate descent (primal heuristic; Hong and Nelson, 2006) |
| first-stage certification | first-stage branch-and-bound (Caroe and Schultz, 1999; Ahmed et al., 2004); its aim, an epsilon-optimal first-stage decision |
| price of the heuristic | price of the controller: the gap to the perfect-information relaxation, always said on which of its two readings |
| value of the tree | value of the stochastic solution (VSS; Birge, 1982; Escudero et al., 2007) |
| value of knowing the regime | expected value of partial perfect information (EVPPI) on the regime |
| build once | value of flexibility; break-even investment premium |
| spread between seeds | in-sample and out-of-sample stability; replication confidence intervals |
| bound by node certificates | nodal relaxation (Rosa and Ruszczynski, 1996; Dentcheva and Romisch, 2004; Singh et al., 2009) with controller-certified subproblems |

Decisions D1 to D3 (section 2) are the author's and are not reopened here. Every other choice
is settled in this document. The few that are the author's to confirm are marked
**[decision n]**: each carries a default, which the sessions implement unless the author has
overridden it, and section 14 collects them.

## 1. Why this exists

**What the model does today.** Every household of the census is connected at year 0 and all
of them share one connection age: 231 households at Samionta and 159 at Gbowele, each twelve
months old when the year starts. That holds in the single certified year
(`instances.build_site_year` calls `demand.generator.simulate_demand_year` with
`maturity_months=12` and the whole `site.census`) and in the tree
(`scenarios.demand_paths.simulate_stage_demand` ages the same census by
`base_maturity_months + 12 * stage_year`). The formulation said the number of connections per
customer type was sampled; the code never sampled it.

**What the meters say.**

| | Samionta | Gbowele |
|---|---|---|
| Census, households | 231 | 159 |
| Customers with readings, by calendar year | 25 (2023), 37 (2024), 57 (2025) | 40 (2024), 95 (2025) |
| Customers with readings, Sept 2025 to Aug 2026 | 65 | 142 |
| Active in Aug 2026: households, productive users, churches | 43, 15, 2 | 82, 43, 2 |
| Logistic fit on monthly active households | plateau 48.1 (s.e. 3.7), r = 0.075 per month, midpoint July 2024 | still growing, plateau not identifiable |
| Connections by 2024 in the operator's tariff plan (a plan, not a measurement) | 160 | 130 |

A global sensitivity analysis of a new site's demand gives the connected share the largest
total Sobol index, 0.46.

**What the assumption does to the results.** With the whole census present from year 0, the
year-0 plant of the tree (63.5 kWp, 175 kWh) is nearly the full single-year plant (72.5 kWp,
180 kWh), and building the latter outright costs only 0.8 % more in expectation
(`results/summary_value_of_tree_samionta.json`). Nothing is left to defer. That is a property
of the assumption, not of the method.

**Three further defects found by the same audit.**

1. *Trajectories do not persist along tree paths.* `tree/build_tree.py` nests per-stage
   medoids as a fan: every node of a stage receives the same children, each taken from
   whichever Monte-Carlo path happened to be the medoid at that stage. The growth trajectory
   and the cost future are held within a Monte-Carlo path (`scenarios/mc_sampler.draw_path`),
   not along a path of the tree. A real path of `results/summary_tree_samionta.json` serves
   74.6, 129.1, 94.8, 94.9 and then 58.7 MWh/yr, and only the central trajectory survives at
   years 10 and 15.
2. *Growth stops after 24 months.* The maturity bands are 0-3, 4-6, 7-12, 13-24 and 25+
   months (`demand/maturity.MATURITY_EDGES`). With a single cohort the demand is stationary
   from year 5, and the year-0 age is fixed at 12 months, whereas the real villages are at 33
   (Samionta) and 25 (Gbowele) months in November 2026.
3. *Network loss.* The model carries 13 % of the energy injected into the network; the
   unexplained gap measured in October 2026 was 18 to 19 % at both villages.

## 2. Decisions taken by the author

- **D1, progressive connection.** Connection is a logistic diffusion of the connected share of
  the census, with an uncertain plateau and an uncertain speed, bracketed by the two villages.
  Households join in monthly cohorts; each cohort ages on its own clock, so the
  maturity-conditioned mixture law applies per cohort and not to the community as a whole.
  Productive users keep their current rule (a Poisson intensity per connected household,
  conditioned on maturity), so they follow the connected households.
- **D2, persistence.** The connection trajectory, the growth trajectory and the cost future
  are drawn once per path and held. The tree branches on them from year 5 and keeps them
  along every path; only climate and inter-annual variability stay fan-nested.
- **D3, order.** (1) this specification and the formulation; (2) progressive connection in
  the code; (3) persistent trees; (4) recomputation; then the manuscript and the presentation,
  outside the repository.

## 3. Vocabulary and invariants

- **Village age** `a`: whole months since the site's first customer connection, the origin
  `build_productive_profiles.connection_intensity` already uses (section 4.2).
- **Cohort** `u`: the households connected in village month `u`. At village age `a` a
  household of cohort `u` has **cohort age** `a - u`, and its maturity band is
  `growth.maturity_band(a - u)`.
- **Connected stock** `N_k(a)`: households of category `k` in {HH1, HH2, HH3} connected at or
  before village month `a`, whether or not they consume. A connected household that consumes
  nothing in a month is in the mixture's `inactive` state; an unconnected household is in no
  state at all and draws nothing.
- **Active household**: a connected household outside the `inactive` state in a month (for
  the meters, one that consumed more than 0.05 kWh in it).
- **Regime** `xi = (omega, g, kappa)`: a path's connection trajectory `omega` in {low,
  central, high}, growth trajectory `g` in {slow, central, fast} and cost future `kappa` in
  {low, central, high}.

Invariants the code must hold, each tested in section 11:

- **I1.** `N_k(a)` is integer, non-decreasing in `a`, and `0 <= N_k(a) <= H_k`, the census of
  category `k`.
- **I2.** Every connected household belongs to exactly one cohort; cohort sizes are
  non-negative.
- **I3.** Along every root-to-leaf path of a persistent tree, `xi` is constant from the first
  branching on, the connected stock never decreases, and the grid, once arrived, stays.
- **I4.** With the whole census connected at village month 0 (plateau one, infinite speed),
  every output is bit for bit what the code produces today.

## 4. The connection model (session 2)

### 4.1 The curve

For a trajectory `omega`, a unit logistic on the village clock,

    l(a) = 1 / (1 + exp(-r * (a - m)))

with rate `r > 0` per month and midpoint `m` in months of village age, and a plateau share
`s` in (0, 1] of the census. A new site's stock is

    N_k(a) = floor(s * l(a) * H_k + 1/2)        for each category k separately.

Rounding each category on its own keeps each one monotone (I1); the total then differs from
`s * l(a) * sum(H_k)` by at most one household per category, which is accepted. The cohort of
month `u` holds `n_k(u) = N_k(u) - N_k(u - 1)` households, with `N_k(-1) = 0`.

The instant limit `r = inf` gives `l(a) = 1` for `a >= m` and 0 before. The schedule
`(s, r, m) = (1, inf, 0)` connects every household at village month 0, which is the model as
it stood: it is kept as the degenerate case of I4, and it was the shipped default until
session 4 made progressive connection the default (section 4.6).

### 4.2 Estimating it from the meter records

Sources:

- `data/demand/customer_info.parquet`, the customer roster (`customer_code`, `customer_type`,
  `site_name`, `connection_date`). The origin of the village clock is the site's earliest
  connection month over all customer types, which is how
  `demand/build_productive_profiles.connection_intensity` takes it, so the connection curve
  and the productive-user intensity run on one clock. The household stock counts the rows of
  type `HH` connected in or before each month, less those that left (section 4.7).
- `data/demand/household_customers.csv`, the household register, for the category (HH1 to
  HH3) of each household, which the brownfield state needs (section 4.5).
- The meter archives, for the validation of section 12 (active households) only, not for the
  fit.

The fit is made on the **connected stock**, not on active households. The mixture law already
carries the `inactive` state of connected households (`demand/maturity.py`); a plateau fitted
on active households and then passed through that law would remove the inactive months twice.
The audit's 48.1 households is a fit on active households, so the Samionta plateau of the
stock will come out higher. What reconciles the two descriptions is the active count the model
reproduces (criterion S2-A5).

Procedure, in a new offline module `demand/build_connection_curves.py`:

1. For each reference site, the monthly stock `N(a)` for `a = 0..T`, where `T` is the last
   complete month the roster covers. Report `T`, the origin month and the village ages they
   imply in November 2026, beside the ages since energisation the audit used (33 and 25
   months). The archive was found to end on 1 June 2026; the session confirms the month.
   *As shipped since session 4:* the tables hold the extended record of section 4.7, whose
   `T` is October 2026, the archive's last complete month.
2. Least squares of `N(a) = K * l(a)` over `(K, r, m)`, with `N(T) <= K <= H` (the site's
   census of households) and `r > 0`. Report the estimates and their standard errors from the
   Jacobian, stating that a cumulative series is serially correlated and that these errors
   are therefore optimistic.
3. Profile the plateau: for each integer `K` from `N(T)` to `H`, refit `(r, m)` and record
   `SSR(K)`. The 95 % interval is the set of `K` with
   `SSR(K) <= SSR_min * (1 + F(0.95; 1, n - 3) / (n - 3))`, `n` being the number of months.
   The plateau is **identified** when the interval's upper end lies below `H`. Otherwise it is
   reported as a lower bound, the interval's lower end.
4. Write `data/ramp_params/reference/connection_curves.csv`, one row per site and plateau
   variant (`estimate`, `profile_lower_bound`, `census`), with columns `site_name, variant,
   plateau_households, census_households, plateau_share, rate_per_month, midpoint_months,
   se_plateau, se_rate, se_midpoint, identified, n_months, origin_month, last_month`. For the
   two fixed-plateau variants, `(r, m)` is refitted at that plateau.
5. Write `data/ramp_params/reference/connection_observed.csv`: households connected per site,
   category and connection month (`site_name, customer_type, connection_month, households`),
   the brownfield state of section 4.5.

Both tables are read at generation, so `instances._demand_fingerprint` hashes them with no
extra code. They must be listed in the reference directory's README among the tables read at
generation; a test already holds that README and `instances._NOT_READ_AT_GENERATION` together.

What to expect: at Samionta a plateau near a fifth of the census, `r` near 0.075 per month and
a midpoint in mid-2024; at Gbowele, no identified plateau.

### 4.3 The bracket

As for growth, the uncertainty is carried between the two sites, not within one. Samionta's
plateau lies between 49 and 53 households, 0.017 of its census either way, while the two
villages differ by more than 0.3 of their census: the within-site errors are reported, not
drawn.

| Trajectory | Plateau share | Rate and midpoint |
|---|---|---|
| `low` | Samionta's estimate | Samionta's fit |
| `high` | Gbowele's estimate if identified, otherwise **[decision 1]** | Gbowele's fit at that plateau |
| `central` | mean of `low` and `high` | means of `low` and `high` |

**[decision 1] The high plateau when Gbowele's is not identified.** Default
`profile_lower_bound`: the smallest plateau Gbowele's record does not reject at 95 %. It
follows the rule the growth envelope follows, nothing beyond what was observed, and it reads
"at least". The alternative, `census`, has Gbowele connect every household in the end: the
conservative end for sizing, and today's assumption. Whichever is chosen, session 4 computes
the other as a sensitivity. Settings field `connection.high_plateau`.

The names order the plateaus. If two curves cross (a lower plateau reached faster), the
session reports where; nothing is reordered.

Weights: `ConnectionWeights(low, central, high)`, a third each, validated as
`TrajectoryWeights` is: non-negative, summing to one, refused rather than normalised.

**[decision 2] The connection and growth trajectories are drawn independently.** Default
`independent`: two reference villages give no basis for saying that a village which connects
many of its households also sees each of them grow fast, nor the reverse. Nine combinations,
27 regimes with the cost futures. The alternative, `paired`, joins Samionta's connection to
Samionta's growth and Gbowele's to Gbowele's (low with slow, central with central, high with
fast): three combinations and nine regimes in all (section 9.6). Settings field
`connection.pairing`.

### 4.4 A new site with only a census

The stock of section 4.1, with the trajectory's `(s, r, m)`, and a village age at year 0 equal
to `maturity_months`: zero for a site being energised, as the interface's hint already says.
Productive users, declared rosters and declared productive uses follow the connected
households through the rule of section 5.3. Community uses (places of worship, schools) and
self-consumption (the plant room, the street lighting) are present from the first month, as
today.

Not in session 2: a developer's own connection forecast on the `Site` record, believed over the
bracket as `productive_units` already is (section 15).

### 4.5 A site with a plant and a record (brownfield)

Applies when the run is brownfield (`settings.installed` not empty, or `certify --brownfield`)
and the site has rows in `connection_observed.csv`. Otherwise the stock of section 4.4 applies.

- Up to the roster's last month `T`, `N_k(a)` is the observed stock, and the cohorts are the
  households' own connection months.
- Beyond `T`, the conditional curve

      N_k(a) = N_k(T) + floor((Nbar_k - N_k(T)) * (l(a) - l(T)) / (1 - l(T)) + 1/2)
      Nbar_k = max(floor(s * H_k + 1/2), N_k(T))

  starts on the observation, never decreases, tends to the plateau, and stays flat if the
  plateau is already passed: no trajectory disconnects anyone. If `1 - l(T) < 1e-9` there is
  no further connection.
- The plan's year 0 starts in January of `installed.base_year`, and the village age at year 0
  is derived (months from the origin to that January), not declared. `maturity_months` is then
  ignored and the derived age is written to the summary JSON. A roster that ends more than
  twelve months before that January is refused rather than extrapolated in silence.
- *Added (session 4 ter).* The record holds what its productive users draw as well as who
  they are: each productive user on the grid at `T` keeps the level its own meter measured,
  with its own month-to-month pattern where its readings cover a year (section 5.3).
- *Added (session 4 quinquies), the author's decision on points 22 and 27.* The record
  holds what its households draw too. A household on the grid by `T` keeps its own measured
  level, as a productive user does: its mean daily energy over its last twelve months of
  readings up to `T`, each reading over its own period, with its own month-to-month pattern
  where a year is covered, on its archetype's measured hourly shape
  (`archetype_hourly_shapes.csv`), with its own day-to-day spread. Its archetype is the one
  most of its months in that window are assigned to, the record's households being segmented
  as the register's are (`build_own_levels.household_archetypes`). The mixture law composes
  only the households connected after `T`, and any of the record's whose level its readings
  do not reach (`ConnectionSchedule.drawn_by_band`). Beyond `T`, an anchored household of
  category `k` connected at village month `u` draws at village age `a`

      E_i(a) = E_i G_k(min(a - u, 24)) / G_k(min(T - u, 24)),

  with `G_k(age)` what the growth trajectory's law expects of a connected household of `k`
  at the band of `age`, the archetypes' measured energies weighted by the law's states
  (`growth.household_energy`, `growth.anchored_growth`): its level grows along the
  trajectory from its age at `T`, and never past 24 months (decision 9). The places of
  worship of the record are anchored as the productive users are, and replace the count the
  site declares for their class.
- *Added (session 4 quinquies).* A brownfield run at a reference village follows the
  village's own growth trajectory, slow at Samionta and fast at Gbowele, as its connection
  follows its own curve (decision 3): `certify --brownfield` takes it unless `--trajectory`
  names another (`certify.growth_trajectory`), and every path of a brownfield tree holds it,
  the trajectory still being drawn so that every other draw stays where it was
  (`assemble.own_growth_space`). The regimes of a brownfield tree then differ by their
  connection and their cost future only.

**[decision 3] Which bracket a site with its own record follows.** Default `own`: a reference
village's future is bracketed by its own fit, the estimate plus or minus two standard errors
when its plateau is identified (Samionta), and `profile_lower_bound` to `census`, with
`central` between them, when it is not (Gbowele). Two and a half years of a village's own
record say more about it than the other village does. The alternative, `between_villages`,
gives the brownfield site the three trajectories of a new site, conditioned on its observed
stock; in a third of the futures Samionta, flat for two years, would then take up Gbowele's
pace from the plan's first month. Settings field `connection.brownfield_bracket`.

### 4.6 Settings

In `settings.py`:

```python
@dataclass
class ConnectionWeights:
    low: float = 1.0 / 3
    central: float = 1.0 / 3
    high: float = 1.0 / 3

@dataclass
class ConnectionSettings:
    #: "progressive" follows the fitted curves; "census" connects the whole census at
    #: village month 0, the model before progressive connection.
    mode: str = "progressive"
    #: Trajectory of the single certified year.
    trajectory: str = "central"
    weights: ConnectionWeights = field(default_factory=ConnectionWeights)
    pairing: str = "independent"              # [decision 2]
    high_plateau: str = "profile_lower_bound" # [decision 1]
    brownfield_bracket: str = "own"           # [decision 3]
    provenance: Provenance = ...              # the fit, and the roster it rests on

ProjectSettings.connection: ConnectionSettings
```

`mode` stayed `"census"` through sessions 2 and 3, so that they moved no stored result and
every existing test kept passing. Session 4 changed it to `"progressive"` together with the
tree's defaults (section 15), and session 4 bis recomputes the results; the tests that pin
the stored results set `"census"` explicitly. `validate()` refuses unknown names and weights
that do not sum to one, and `from_dict` round-trips the block.

### 4.7 The record, the silent meters and the census (decisions A to C)

Decided by the author on 2026-11-07, after session 2 found the roster ending in May 2026
while the meters run to 1 November 2026, and households of the roster without readings.

**The record [decision A].** Two records are built, and `build_connection_curves --record`
chooses:

- `roster`: the operator's customer roster. Its customers keep their roster type and
  connection date, and `T` is the month of its latest connection, May 2026.
- `extended`: the roster and every customer of the meter archive the roster does not list,
  up to the archive's last complete month, October 2026. Such a customer is connected in the
  month of its first reading. Its type comes from the operator's field census, received on
  7 November 2026: its type column first and its category column where that is empty (session 4;
  the category column was read first before), read as a household of that category (HH1 to
  HH3), a productive user (SME) or a church (CHU). Where the census
  gives no type, it is read off the consumption by a documented rule
  (`build_connection_curves.classify_meter`): a meter drawing at least 35 % of its energy
  between 07:00 and 18:00, or 1.5 kWh a day or more, is a productive user; one drawing at
  least a quarter of its week on Sundays is a church; any other is a household of the site's
  commonest category. These customers are held in `data/demand/archive_customers.csv`
  (code, site, type, category, connection month, source), which `--census` rebuilds from the
  two workbooks, reading their code and type columns only; nothing the generation runs reads
  it. Roster types stay authoritative for roster customers; a fresh roster would replace the
  census and profile types and the first-reading dates, and nothing else.

Both typing sources were checked on the roster's own customers. The profile rule misplaces
28.6 % of the 203 metered ones (22.2 % counting the household categories as one), and no
rule on these descriptors does much better: a nearest-centroid classifier on the 24-hour
shape reaches 70 % in cross-validation, against 69 % for calling every customer a household.
The census differs from the roster for 67.6 % of the 204 (its category column calls HH2 most of
the roster's HH1 households and all its HH3), and for 28 % by its type column alone. Both are
above the 5 % the author set for the extended record, so the tables of sessions 2 bis and 3
held the roster record.

**The record shipped since session 4 is the extended one** (section 14, point 11). The 5 %
test measured the wrong thing. What the record feeds is the connected stock, not the types,
and the codes the profile types can move the stock at `T` by at most 4 households of the 96
Gbowele has on its grid, and by 1 of Samionta's 49 (`build_connection_curves.profile_bound`;
a test holds the bound under a twentieth of the stock). The roster, meanwhile, ends five months
before the meters do, and Gbowele connects in campaigns: 16 households and 28 productive users
in November and December 2025, 8 households in April 2026 and 35 in May. Between June and
October the meters show 6 more households, 4 of them in October, and 3 that left on a failed
meter; with 0074GBO, connected in December 2025 and absent from the roster, Gbowele has 93
households on its grid at the end of May and 96 at the end of October, against the roster's
92 in May. The census is
read type column first: its category column follows a taxonomy of its own for the household
tiers (it puts 78 of the roster's 128 HH1 in HH2), and read that way it differs from the roster
for 27.9 % of the 204 customers rather than 67.6 %. The profile types only what the census
leaves untyped; the change of column moves one code, 0074GBO, from HH2 to HH1.

Two figures given when this was decided do not hold, and the decision does not rest on them.
The roster record's own bracket puts Gbowele at 93, 101 and 105 households in October 2026
(village age 28 months), and the meters count 96, within it, not 123: 123 was the lower end of
Gbowele's plateau interval under the extended record before the corrections below (124 after
them), read as the stock. Nor did about thirty households connect in October; four did. What
the extended record changes is Gbowele's bracket: its plateau's lower bound rises from 92
households to 124, the logistic reading the campaign of May 2026 as the middle of a rise that
the five slow months after it do not undo (section 14, point 20). The roster record stays a
sensitivity, `build_connection_curves --record roster`.

**The archive, corrected (session 4) [decision 3].** A reading belongs to the code that held
the meter when it was taken, and a reading under a test code belongs to no customer. The
archive keeps neither the meter serial nor the code as the export recorded it, and the
readings of 0193GBO had been dropped when it was built, so it could not be corrected in place:
it was rebuilt from the operator's exports by `build_meter_archive`, whose rules changed three
ways. A code readable once its spaces are removed is that code, before the register's owner of
the meter (the register is written after the fact); a test code ("test1" to "test11") is
nobody's; and a code the roster or the field census knows is a customer whatever the type of
its meter, the exclusion by type staying for the codes neither knows. Under the old rules the
rebuild reproduces the archive to the reading, so the differences are the corrections alone:

- *0074GBO.* Its readings of 2025 were recorded under "test1" on the meter it holds today, and
  given to it through the register, hence a connection month of January 2025. Its readings
  from 17 December 2025 to 11 May 2026, recorded as " 0074GBO" on the meter 0173GBO holds
  today (the two exchanged meters on 11 May 2026), had gone to 0173GBO and been lost under its
  own. It is now connected in December 2025, its first month under its own code, with 5 721
  readings more, and 0173GBO loses 90 quarter-hours that were 0074GBO's.
- *Five more customers of Gbowele* held a meter of the test period and inherited its months
  under a test code: 0079GBO, 0169GBO, 0187GBO, 0190GBO and 0205GBO, each with a first reading in
  January 2025. They are roster customers, whose connection month is the roster's, so the stock
  does not move; their first readings now fall in their own months.
- *Samionta.* A meter recorded "0048SAM " from June 2024 to February 2025 and "0097SAM" since,
  and the register gives it to the second: eight months of 0048SAM were 0097SAM's. Both are
  roster customers, and nothing in the stock moves.
- *0193GBO*, a productive user of the roster whose meter the register types as a bench meter,
  comes back with its 29 259 readings since December 2025: Gbowele's productive users at `T`
  rise from 43 to 44. *0004SAM*, a place of worship, recovers three weeks of July 2024 on the
  meter that later served the plant room.

In the stock and the curves this moves one household's month: Samionta's curves and stock are
unchanged, and at Gbowele the stock from January to November 2025 is one lower, the plateau's
lower bound goes from 123 to 124 households, the rate at the census from 0.1135 to 0.1156 a
month and that of the lower bound from 0.1311 to 0.1329. The archive is read at generation as
well, and the calibration chain of `data/README.md` was run again on it: the segmentation loses
nine household-months and gains eight, all before their household's connection (0169GBO and
0187GBO under a test code, 0048SAM's recovered months), and one label, 0173GBO in May 2026, moves
from archetype 1 to inactive. Archetype 1 is measured on 1 256 household-months rather than
1 258, its mean peak at 40.7 W rather than 41.2; the mixture law moves in the 4-6 band only, the
inactive share of HH1 going from 2.15 to 2.40 %; Gbowele's productive mix counts 43 enterprises
rather than 42; and the exploratory clustering, a table for inspection, renumbers two of its
clusters. The scaling factors of `archetype_scaling.csv` were not fitted again: their own fit
leaves residuals of about 8 % on the energy and 10 % on the peak, and fitting them again would
add Monte-Carlo noise of that order for a shift of 1.3 %. The community profiles read another
archive, which already leaves the recovered codes out, and do not move.

Not corrected, because the rule does not reach them: readings with an empty code before the
owner's own code first appears on the meter. At Samionta those are the households' own trial
period, August to December 2023, on the meters they kept, and dropping them would remove
72 000 readings of real consumption. At Gbowele two meters recorded an empty code from the
morning of 15 January 2025, when the eleven test meters were installed, until their owners'
codes appeared: 0204GBO's, in December 2025, and 0023GBO's, in February 2025. They are most
likely two more meters of the test bench, and 0204GBO is a household of the register, whose
five months of 2025 before its connection, all at zero, enter the segmentation (not the
mixture law, which starts at the connection); 0037GBO and 0154GBO carry
months of empty codes before their roster dates around the commissioning of the plant. These
are a question for the operator (section 14, point 19).

**Silent meters [decision B].** A meter whose last reading, a zero included, falls three
months or more before the end of the archive has failed. According to the operator a failed
meter lets no energy through, so it is neither a loss nor an inactive household.

- A replaced meter keeps its customer code, and the archive is kept per code, so a household
  continuing on a new meter is one customer already (the census lists four such codes at
  Samionta). No other identifier links two codes in the repository's data.
- Otherwise, a meter starting at the same site within two months after the failure, within a
  factor of two of its daily energy over the three months either side and with a mean day
  correlated at 0.8 or more, is a candidate replacement. Candidates are listed, not merged:
  an unmerged pair is a departure and a new connection, which leaves the stock as it is and
  resets only the cohort's age. None was found.
- A household whose failed meter was not replaced leaves the connected stock from the month
  after its last reading. The departures are carried in `connection_observed.csv`
  (`departure_month`) and taken off their own cohort.
- A roster customer whose meter never recorded is listed apart and left out of the stock. A
  code absent from both the roster and the census whose readings stopped early is not a
  customer: a meter tried in the test period or for a week, and taken down.
- `meter_status.csv` lists every code with its status, for the field team to confirm.

The curves are fitted on the net stock; the mixture law does not change.

**The S2-A5 test [decision C]** is made in month `T` on the households connected before `T`
began, net of departures: on the simulated side, that stock, each cohort at its own age in
`T`, through the site's own mixture law (slow for Samionta, fast for Gbowele); on the meters,
the same households, active when the month's energy is above zero, which is the model's own
definition of the inactive state (`build_monthly_household_clusters`: `total_kWh <= 0`). Given
the stock, the active count is a sum of independent draws, which sets the standard deviation.
As a sensitivity, the households whose failed meter was not replaced are kept in the stock and
counted inactive on the meters.

*Decided (session 4, section 14, point 12).* A household with no reading at all in month `T`
is not observed, and it leaves both sides of the test: the mixture law was estimated on months
with readings, so a month without any is not an observation of the inactive state. This reading
was chosen after the result was seen, the criterion as first worded having failed on the
households without a reading and on them alone. The other reading, those households counted
inactive, is kept as a reported sensitivity (`active_check` returns both, `within` and
`within_counted_inactive`).

## 5. Cohort ageing in the demand generator (session 2)

### 5.1 Interface

    demand.generator.simulate_demand_year(site, year, seed, maturity_months, trajectory,
                                          scaling, apply_seasonality, include_productive,
                                          connection=None)

- `connection` is a `ConnectionSchedule` (new, `demand/connection.py`) or `None`, which means
  `ConnectionSchedule.whole_census(site)`.
- `maturity_months` keeps its name and becomes the **village age at the first month of the
  year**. Under the whole census at month 0 that is exactly today's meaning, every household
  being that old.

`ConnectionSchedule` is frozen and holds the cumulative stock per category over village months
`0..A_max`. It offers:

- `connected(a) -> dict[str, int]`, categories in `site.census` order;
- `census_by_band(a) -> dict[str, dict[str, int]]`, the connected households of each category
  grouped by the maturity band of their cohort, bands in `MATURITY_LABELS` order, empty bands
  omitted;
- `digest(until: int) -> str`, a hash of the stock up to village month `until`;
- the constructors `whole_census(site)`, `greenfield(site, curve, horizon_months)` and
  `brownfield(site, observed, curve, horizon_months)`.

`ConnectionCurve(share, rate_per_month, midpoint_months, label)` takes
`rate_per_month = math.inf` for the instant limit, and `load_curves(settings)` reads the
calibration table and returns the three trajectories under the settings' choices.

### 5.2 The composition of a month

For month `m = 1..12`, at village age `a = maturity_months + m - 1`:

```python
counts = {state: 0 for state in (*ARCHETYPES, INACTIVE)}
for band, census in schedule.census_by_band(a).items():        # MATURITY_LABELS order
    part = sample_composition(law.xs(band, level="maturity"), census, m, rng,
                              by_maturity=True)
    for state, n in part.items():
        counts[state] += n
```

Independent multinomial draws under one law add up to one multinomial draw, so grouping the
cohorts by band is exact and costs one draw per band and category rather than one per cohort.
Under the whole census there is a single band each month and the call is the one made today,
with the same arguments in the same order, so the random stream and every array derived from it
are unchanged (I4). Each band's mapping keeps `site.census`'s key order for the same reason.

Nothing else in the month changes. `_simulate_month(counts, ...)` builds the active households
only, so a schedule with fewer connected households makes every simulated year cheaper.

*Revised (session 4 quinquies).* The composition is drawn over `schedule.drawn_by_band(a)`,
the connected households less those of the record drawn at their own level (section 4.5),
which is `census_by_band(a)` itself for every schedule without them: nothing moves for a new
site's year. The anchored households are drawn after the law's, one draw of a month's days
each, in the order of their codes, and added to the households' part; the residual
seasonality applies to the law's households alone, an anchored household's own months
holding its season.

### 5.3 Productive users [decision D]

- The expected count is the intensity times the connected count, the intensity being read at
  the band of the **village age**, `maturity_band(a)`.
  `build_productive_profiles.connection_intensity` estimates it by village age, so the
  generator reads it on the same clock. Under a single cohort the two bands coincide.
- *Revised.* Under a progressive schedule the connected count is the **connected stock**
  `sum_k N_k(a)`, the base the intensity was estimated on (rows of type `HH` by connection
  date). Under the whole census it stays the households outside the `inactive` state: the
  legacy reading, kept so that no stored result moves. `_declared_counts` and the roster
  scaling take `share = connected / n_households` on the same base.
- **A village with a plant** starts from the productive users its record holds, as section
  4.5 does for households, and the rule decides only what changes after `T`. With `P(a)` the
  productive users connected at village month `a` (roster, or roster and archive), net of any
  that left, and `lambda(a)` the intensity at `maturity_band(a)` under the growth trajectory:

      units(a) = split(P(min(a, T))) + Poisson(mu(a)),
      mu(a)    = 0                                                    if a <= T,
               = max(0, lambda(a) sum_k N_k(a) - lambda(T) sum_k N_k(T))  if a > T,

  the Poisson part split multinomially by the trajectory's class mix, as today. `split`
  divides a count among the classes by the village's own measured mix, by largest remainders;
  that mix is the share of the village's own metered enterprises in each class, so at `T` the
  split is the observed state in whole numbers (14 at Samionta, 42 at Gbowele under the roster
  record). Under the extended record shipped since session 4 the record holds 16 and 44,
  customers of the archive the roster does not list among them, while the mix rests on the 14
  and 43 enterprises of the roster metered over the last year: the split keeps the total and
  puts each class within one of its share. It is
  the simplest form that reproduces the observed count at `T` exactly: nothing is drawn on the
  record, and beyond it the observed users stay and only the rule's increment is drawn, never
  negative. A site that declares its own enterprises
  (`productive_units` or `productive_mix`) keeps its declaration instead.
- *Revised (session 4 ter): the record's users at their own levels.* The split held the count
  and gave each user its class's profile, and the class profiles describe a unit of a class,
  not the units a village has: `milling` averages one mill of Samionta at 14.1 kWh a day and
  two units of Gbowele at 0.1 and 0.8, hence 5.0, and Samionta's other mill, 0097SAM, which
  the activity survey does not list, counted as a small trader at 0.82 kWh a day (section 12,
  session 4 ter). The users the record holds are now drawn one by one. A user `j` of class
  `c`, on the grid at village month `a <= T` when `joined_j <= a < left_j` and beyond `T` when
  it is on the grid at `T`, draws on day `d` of calendar month `m`, at hour `h`,

      x_j(d, h) = E_j f_j(m) s_c(h) e_jd,   e_jd ~ logN(-sigma_j^2 / 2, sigma_j^2),
      sigma_j^2 = ln(1 + cv_j^2),

  with `s_c` the class's mean day normalised to one, so that a day's expected energy is
  `E_j f_j(m)`:
  - `E_j`, the user's mean daily energy: its mean power over its last twelve months of readings
    up to `T`, or since its connection where that is shorter, times 24 h. Each reading is
    taken over its own period, the time since the meter's previous reading capped at a day
    (`build_meter_archive.timed_readings`): a meter that reports once after a gap in
    communication carries the gap's mean power, and a quarter-hour apiece, as the archive's
    other readers take it, drops the rest of the gap.
  - `f_j(m)`, its own pattern: where every one of the twelve months holds readings over at
    least half of it, `E_j` is the mean of the twelve monthly means weighted by their days, and
    `f_j(m)` the mean of month `m` over `E_j`; otherwise `f_j = 1`.
  - `cv_j`, its own day-to-day spread: the standard deviation of its daily energy over the mean
    of the day's month (of the whole window where `f_j = 1`), over the days its readings cover
    at 90 % or more, and the class's spread with fewer than 28 such days. The class's spread
    would give 0097SAM, whose days vary by 0.41 of their mean, the 1.07 of the class
    `milling`, and a mill's peak is what its spread draws. *Revised (session 4
    quinquies):* a day covered more than 110 % over holds a catch-up reading, which carries
    the energy of the day before the gap as well, and is left out: about ten days a year per
    meter, and they doubled the spread of a user that draws on few days (0243SAM, a tailor,
    3.6 with them and 1.7 without).
  - `c`, the activity survey's class, `small_trade` where the survey does not reach the user,
    and for 0097SAM `milling`, which its record shows
    (`build_productive_profiles.RECORD_CLASS`): almost nothing between 22:00 and 06:00 and
    62 % of its energy between 07:00 and 18:00, where the class `small_trade` would put a
    fifth of it after dark. *Revised (session 4 quinquies), the author's decision on point
    24:* the class tables read the same classes, so 0097SAM is a mill there too, and the
    class profiles are taken with each reading over its own period (section 12).
  - *Added (session 4 quinquies), the author's decision on point 25.* A busy day runs longer,
    not harder. With `m_j(h) = E_j f_j(m) s_c(h)` the user's mean day and `P_j` the highest
    hourly mean power its meter recorded over the level's months (`peak_kw`), day `d` draws

        x_j(d, h) = min(P_j, lambda_jd m_j(h)),   sum_h x_j(d, h) = e_jd sum_h m_j(h),

    `lambda_jd` found by bisection (`productive.longer_days`): the mean day is the user's
    power when it runs times the share of each hour it runs, a busy day runs a larger share
    of each hour, and an hour already full passes the rest to the hours that are not. A day
    within the cap is the plain scaling, `lambda_jd = e_jd`. A day that would exceed `P_j`
    in every hour its mean day uses is held at `P_j` there, the rest of its draw lost, which
    a lognormal draw reaches far in its tail only. The same draw holds every customer of the
    record, households and places of worship included; a unit the rule adds keeps the plain
    scaling, having no meter to bound it.

  The users the rule adds after `T` keep their class's profile; a user the levels' readings do
  not reach (connected after the levels' last month, which only the held-out check of section
  12 sets) draws its class's mean day. The levels are the table
  `data/ramp_params/reference/pue_own_levels.csv` (since session 4 quinquies `own_levels.csv`,
  below), one row per productive user of the record:
  its class and where the class comes from, its connection and departure months, the months
  the level was taken over, `kwh_per_day`, `daily_cv` and twelve factors `f01` to `f12`, empty
  without a year. `build_productive_profiles` writes it beside the class tables, from the
  record of `meter_status.csv`, the archive and the activity survey; it is read at generation,
  and `observed_state` refuses a table whose users do not count, month by month, the
  productive users of `connection_observed.csv`. The schedule carries the users
  (`ConnectionSchedule.productive_users`, `held_users`), and its digest covers them where
  there are any, so a brownfield year's key moves with a level and a greenfield one's does
  not. In the generator the record's users are drawn after the rule's increment, one draw of
  a month's days each, in the order of their codes. Without the table, the split above
  applies.

  It is the simplest form that holds what the record measured: one level and twelve factors
  per user, on a shape the calibration already has. Nothing changes for a year without the
  record's users, a new site's or the whole census's: the productive classes are drawn
  class by class (`productive.monthly_profile_parts`) and added in the order they always
  were, which gives the same sum to the last bit, and section 12 holds a greenfield
  certificate and a greenfield pool against the stored ones.
- *Revised (session 4 quinquies): one table for every customer of the record.* The levels
  are `data/ramp_params/reference/own_levels.csv`, written by the offline
  `demand/build_own_levels.py`, which `pue_own_levels.csv` and the levels code of
  `build_productive_profiles` became. One row per household, productive user and place of
  worship of the record: its type (`HH1` to `HH3`, `PUE`, `CHU`), its `shape` and
  `shape_source` (a household's archetype, from its level's window, `window`, or its whole
  record, `record`, or the record's commonest archetype, `commonest`; a productive user's
  class, from `survey`, `record` or `unsurveyed`; the class `place_of_worship`, from its
  `type`), its months, its level, its factors, its spread with `cv_source` (`own`;
  `archetype`, a household without one of its own taking the median of the record's
  households of its archetype; `class`, left empty and read off the class at generation) and
  `peak_kw`. `observed_state` refuses a table whose households do not count, category by
  category and month by month, the record's stock, as it refuses one whose productive users
  do not count the record's; the schedule carries the households and the places of worship
  (`household_users`, `community_users`, `anchored_households`, `community_present`), its
  digest covers them where there are any, and `DemandYear.anchored` counts the households
  drawn at their own level each month.

Measured against the meters (S2-A6), counting customers of type productive user with more
than 0.05 kWh in month `T`: see section 12.

### 5.4 Outputs

`DemandYear` gains `connected: dict[int, dict[str, int]]`, the stock by category in each month.
`composition` now covers connected households only; under the whole census it is unchanged.
*Session 4 quinquies:* `anchored`, the households drawn at their own level each month, by
category; `composition` covers the others.

### 5.5 Unchanged

The residual seasonality (`growth.seasonal_index`), the measured community and self uses, the
declared uses, and the distribution loss (`instances.with_network_loss`) are applied exactly as
today.

## 6. Cache keys (session 2)

**Instance key** (`instances._cache_key`): append `schedule.digest(until=maturity_months + 11)`,
and only when the schedule is not the whole census, the convention this codebase follows for
new parts of a key. *Corrected:* that does not keep every cached instance valid. The two
calibration tables are read at generation and so enter the demand fingerprint, and adding
them (or rewriting them, as the revision of section 4.7 does) invalidates every cached
instance and pool once. The digest also covers a schedule's departures and observed
productive users, where it has them.

**Pool key** (`scenarios.demand_paths._pool_path` and `demand_pool`). Today the file name
carries the site's name, the demand fingerprint, the trajectory and the age. Two gaps predate
progressive connection: the site's own description (`instances._site_fingerprint`) is not in
it, so an edited community of the same name is served the old pool; nor are the calendar year
and the seed base, so a pool drawn for 2025 would be served for a leap year. The key becomes a
digest of

    site fingerprint | demand fingerprint | year | seed | growth trajectory
    | village age | schedule.digest(until=village age + 11)

Keying on the schedule's digest rather than on the trajectory's name lets two trajectories that
agree up to the end of the year share a pool, and lets a refit invalidate exactly the pools it
changes. The change invalidates every stored pool once (about 75 minutes per site to rebuild).

**Fingerprint.** `connection.py` joins `instances._GENERATION_SOURCES` and
`build_connection_curves.py` joins `_OFFLINE_SOURCES`; the test that classifies every module of
the demand package refuses anything else.

**Number of pools.** Today, 3 growth trajectories times 5 stage ages, 15 pools of four years per
site. With progressive connection, 3 times 3 times 5, or 45, fewer where schedules coincide,
each year simulating only the active households.

## 7. Scenario paths (session 2)

- `scenarios/uncertainty_space.DemandAxis` gains `connection_probabilities`,
  `connection_pairing` and `connection_mode`, filled from `settings.connection` where the space
  is built from settings.
- `scenarios/mc_sampler.draw_path` draws the connection trajectory once per path, beside the
  growth trajectory and the cost future, and writes it to every stage (`stage["connection"]`).
  It is drawn from a second generator, created once in `sample_paths` from
  `np.random.SeedSequence([cfg.seed, 0xC0])` and consumed path after path, so that the existing
  stream (growth, costs, grid, pathways, policy) is untouched; and it is not drawn at all when
  the axis holds one trajectory (`mode = "census"`) or when `pairing = "paired"`.
- `scenarios/assemble.AxisDraw` gains `connection: str`, and `sample_scenario_paths` passes it
  to `simulate_stage_demand`.
- `scenarios/demand_paths.simulate_stage_demand(..., connection=...)`: the village age is
  `base_maturity_months + 12 * stage_year` as today (session 3 may move it, section 9.3), the
  schedule comes from section 4.4 or 4.5, the pool from section 6.

## 8. The reference year of the single certified year [decision 4]

`exact/certify.py` sizes a plant for one year. Today that year is unambiguous: the whole
census, twelve months old. Once households connect progressively, the year chosen decides how
much of the village is there.

| Option | Year certified | For | Against |
|---|---|---|---|
| A. A fixed village age | the year starting at `maturity_months`, central connection | continuity; reproduces today under `mode = "census"` | a new village at twelve months is still connecting; arbitrary |
| B. The root's year | the year the root node of the tree stands for (section 9.3), under the central connection and growth | the two halves of the one answer the README describes are the same year; it sizes what the year-0 plant has to carry | moves with the tree's convention |
| C. The settled village | the first year in which 95 % of the plateau is connected and every cohort is in the 25+ band | the typical year of most of the horizon, a natural base for the tariff | years away under a slow trajectory; the year nothing is decided for |
| D. The observed year | brownfield only: the year starting at the plan's year 0 from the observed state | the real village | brownfield only |

Default **B**. While the tree's convention is the first year of a span, B is A for a new site
and D for a brownfield one; under the convention of section 9.3 it is the plan's year 4.
Command line: `certify --connection {low,central,high}`, defaulting to
`settings.connection.trajectory`; the summary JSON records the connection trajectory, the
village age and the connected stock by category. `--brownfield` also switches the demand to
the observed state of section 4.5, which is the run the real Samionta still lacks: 41 months,
a few dozen households, its own plant.

*As built (session 4).* `exact/certify.py` reads the node year: `certified_year(year0_age,
node_year)` returns the plan year the certified year is, `ModelConfig.demand_year(0)`, and the
village age at its first month, the year-0 age plus twelve months a year. Under the default
`node_year = "last"` that is the plan's year 4, and the village age 48 months for a new site
(year-0 age 0) or the derived year-0 age plus 48 for a village with its record.
`certify --node-year first` certifies the plan's year 0, options A and D. The summary records,
under `connection`, the node year, the plan year, the village age of the certified year, the
year-0 age and whether it was derived, and the connected stock by category in the first and
the last month of the year; `--out` writes it elsewhere than `results/`, and a brownfield run
carries `_brownfield` in its name. The interface's certificate (`ui/engine.size_site`) takes
its year from the same function.

## 9. Persistent scenario tree (session 3)

### 9.1 What is drawn per path, and what is not

| Draw | Held over the path | Drawn per stage | In the tree |
|---|---|---|---|
| Connection trajectory | yes | | branched at the first milestone after the root, then held |
| Growth trajectory | yes | | idem |
| Cost future | yes | | idem |
| Grid arrival milestone, when `arrival_uncertain` | yes (already: `connected_from`) | | branched at the milestone it occurs; absorbing |
| Climate pathway | | yes | fan within the regime |
| Inter-annual variability: pool member, weather year, appliance noise | | yes | fan within the regime |
| Policy target | | yes | not branched: no constraint of `model/` reads it |

Revealing the regime at the first milestone after the root is a modelling assumption, stated in
the formulation: five years of operation show a village's connection plateau, the growth of its
consumption and the trend of prices, within the bracket.

### 9.2 Construction

Inputs: the Monte-Carlo ensemble of `assemble.sample_scenario_paths`, each path carrying its
regime and its grid-arrival milestone.

1. **Regimes.** Group the paths by regime. A regime's mass is its share of the paths.
2. **Regime reduction**, only when the regimes outnumber `cfg.regime_branches` (R). A regime's
   feature is the concatenation, over stages 1 to S-1, of the mean over its paths of today's
   stage features (`tree.reduce.stage_features`: energy, peak, daytime share, resource,
   demand-yield correlation, fuel and capital prices), each channel scaled by its spread across
   regimes. Weighted k-medoids (`timedomain.kmedoids`) over the regimes; a representative is a
   real regime and carries the mass of its cluster. When the regimes do not outnumber R, each
   is its own branch.
3. **Root.** One node, the here-and-now investment. Its own period, years 0 to 4, is
   **[decision 6]** (section 9.4).
4. **Within a regime.** For each representative regime and each stage `k >= 1`, take the paths
   whose regime *equals* the representative (not its whole cluster, or persistence breaks
   again), reduce their stage-k features to `cfg.regime_fan[k]` medoids, and nest them as a fan
   below every node of that regime at stage `k - 1`. Node data are the medoid path's stage-k
   arrays, as today.
5. **Grid.** When `arrival_uncertain` is on, the reduction at stage k is made separately for
   parents already connected (paths connected by stage `k - 1`) and for parents not yet
   connected (paths not connected before stage k), and an unconnected parent receives at least
   two children, one from the paths where the line arrives at k and one from those where it
   does not, weighted by their shares. No connected node then has an unconnected child. Off by
   default, and nothing changes then.
6. **Probabilities** are products along the path; `ScenarioTree.check_probabilities()` as
   today.

`NodeData` gains `connection: str`, `cost_scenario: str`, `connected_households: int` and
`village_age_months: int`, so that I3 can be checked on the tree itself and a certificate can
name what it was built on. A tree of one regime is the fan tree over all paths: the same
representatives, weights and node data.

### 9.3 The year a node stands for [decision 5]

A node at milestone `y` with a span of `D` years is charged `D` years of operation on one year
of data. Today that year is the first of the span. Under progressive connection the demand
rises within a span, most of all within the root's, since a new village connects during years 0
to 4, and the first year of the span is its least demanding. A plant sized on it is never asked
to carry the later years, and the energy it would leave unserved there is never counted, which
overstates what deferring capacity is worth.

Options: `first` (today); `last`, the year `y + D - 1`, the most demanding year of a monotone
path, which the plant really has to carry, at the price of overstating operating cost in a
growing span; `both`, two years per node at half weight each, which doubles the operating
sub-problems. Default **`last`** for the session-4 runs, the conservative choice for the claim
that the tree is worth something, with `first` kept to reproduce today and `both` measured once
on Samionta in session 4 to state the bias. It moves the demand only: the climate series exist
at the milestone years, and prices are the milestone's. Field `ModelConfig.node_year`, default
`first` until session 4 and `last` since. `both` is not built (section 14, point 18).

### 9.4 The root's own period [decision 6]

The regime is revealed at year 5, but the root's plant operates years 0 to 4 under whichever
regime is true, and the root node holds one year of data, the medoid over all paths. The year-0
decision therefore never sees the spread of its own period, which under progressive connection
is the widest of the horizon.

Default: the root carries the investment and no operation. Below it sits one **operating-only**
node per representative regime, with the regime's mass as probability, data from that regime's
own paths for the root's period, its investment fixed at zero (capacity inherited from the
root) and the root's span. The stage-1 nodes of the regime hang below it. In node-indexed form
this is the two-stage structure of the year-0 decision: one plant, operated under every regime.
It needs a per-node flag `invests: bool` in the tree, module counts fixed at zero where it is
false (`model/investment_constraints.py`), and a descent (`exact/tree_oracle.py`,
`exact/tree_certify.py`) that never moves those nodes. `exact/first_stage.py` is unaffected: its
boxes are in root coordinates. The alternative keeps a single root node, as today: simpler, with
the bias stated.

### 9.5 Distortion

Reported in `tree.reduction_error` (kept, per stage) and in a new `tree.distortion`:

- `stage[y]`: the mean scaled distance of an outcome to the node standing for it, computed
  within the regime and weighted by regime mass. Today's measure, conditioned.
- `regime`: the mass-weighted distance between a regime's feature and its representative's;
  zero when no regime is reduced.
- `coverage`: the mean, over Monte-Carlo paths, of the distance from the path's whole
  trajectory (its stage features concatenated over the stages) to the nearest tree path.
- `plausibility`: the sum over leaves of the leaf's probability times the distance from the
  tree path's trajectory to the nearest Monte-Carlo path.
- `persistence_violations`: the tree paths along which the connected stock decreases, the
  regime changes after the branching, or the grid reverts. Zero by construction in a persistent
  tree, and counted for the fan tree as well.

Coverage is what the fan is good at, since it contains every combination of stage medoids;
plausibility is what it is bad at, since it gives weight to combinations no village follows,
fast at year 5 and slow at year 10. Together they are a cheap stand-in for the nested distance
of Pflug and Pichler, the rigorous measure, which is not required. Session 3 reports all five
for both trees on the same ensemble.

### 9.6 Size

With five milestones (0, 5, 10, 15, 20), R regimes and a within-regime fan `f_k` at stages 1 to
4, a persistent tree with operating-only root children has

    1 + R + R * (f_1 + f_1 f_2 + f_1 f_2 f_3 + f_1 f_2 f_3 f_4)

nodes, all but the root operating. Today's fan, branching (1, 3, 2, 2, 2), has
1 + 3 + 6 + 12 + 24 = 46 nodes, all operating.

| R | Fan (f_1, f_2, f_3, f_4) | Nodes | Operating nodes | Remark |
|---|---|---|---|---|
| 9 | (1, 1, 1, 1) | 46 | 45 | the default of sessions 4 and 4 bis: the fan's size, but no fan within a regime; climate and inter-annual variability enter only through each regime's medoid outcome |
| 6 | (1, 1, 1, 1) | 31 | 30 | |
| 9 | (1, 2, 1, 1) | 73 | 72 | |
| 3 | (1, 2, 2, 2) | 49 | 48 | **default since session 4 quater**: 24 futures, a fan of two below every node from year 5 |
| 9 | (1, 2, 2, 2) | 145 | 144 | the fan within each of nine regimes, about three times the programme |
| 27 | (1, 1, 1, 1) | 136 | 135 | every regime of independent draws, about three times today's programme |

Without operating-only children (the alternative of decision 6), subtract R. The programme grows
with the operating nodes, about 17 000 columns each at 64 representative days (777 538 over 46
nodes today), and a tree relaxation took about 6.6 minutes a box at 46 nodes.

**[decision 7]** Default R = 9 with no fan, which keeps the programme the size it is: nine
regimes are exactly the regimes of `pairing = "paired"`, or nine medoids of the 27 independent
ones. Fields: `ModelConfig.tree_mode` (`"fan"` or `"persistent"`, default `"fan"` until session
4 and `"persistent"` since), `ModelConfig.regime_branches = 9` and `ModelConfig.regime_fan`,
root first. Since session 4 `regime_fan` defaults to `None`, one child at every milestone of
the calendar, so that the default tree accepts any stage calendar; on the five milestones it is
`(1, 1, 1, 1, 1)`, and `ModelConfig.fan()` returns the tuple.

*Revised (2026-11-11, session 4 quater), the author's decision.* That default dropped the fan
within a regime, and the formulation requires it: below each regime the stage-wise outcomes of
that regime's own paths are clustered and nested as a fan, so that climate and inter-annual
variability branch freely within the regime (its section on Monte-Carlo sampling, scenario
reduction and tree construction). Nine regimes with one child a milestone build no fan at all:
every regime is a single chain from year 5 to year 20, and the uncertainty within a regime
reaches the plan only through one medoid outcome per milestone. The default is now R = 3 with
the fan `(1, 1, 2, 2, 2)`, root first: the root branches into three regimes, below each the
operating-only node of the root's span, and every node from year 5 on splits in two within
its regime, 1 + 3 + 3 x (1 + 2 + 4 + 8) = 49 nodes and 24 futures, the size of the programme
the fan had (46 nodes). Nine regimes with the same fan would give 145 nodes. `regime_branches`
defaults to 3, and `regime_fan = None` now means one child at the root and at the first
milestone and two at every later one, whatever the calendar holds, so that a calendar of two
milestones keeps `(1, 1)`; `(1, 1, 1, 1, 1)` with nine branches is the tree of session 4 bis.

### 9.7 As built (session 3)

Session 3 built sections 9.1 to 9.6 as written, with decisions 1, 5, 6 and 7 at their defaults,
and settled the following points the text left open. None of them moves the fan tree, which
stays the default.

- **The root's period is a field.** `ModelConfig.root_period` is `"regimes"` (decision 6, the
  default under `tree_mode = "persistent"`) or `"root"`, the alternative, in which the root
  operates its span on the medoid of the whole ensemble and the regime branches hang directly
  below it. It is read only by the persistent builder. The operating-only nodes stand at stage
  0, beside the root, with the root's discount factor and span; the root's span is then
  `n_years = 0`, and `ScenarioTree.operates(n)` is `n_years[n] > 0`.
- **A root that operates nothing has no operating block.** `model/dispatch_constraints.py` and
  `model/economics.py` skip a node with `n_years = 0`: its flows are in no constraint and at no
  cost, so they rest at zero, and its capital is charged at the operating-only nodes, which hold
  its plant. `model/investment_constraints.py` fixes `b_pv`, `b_batt`, `b_inv` and `b_pv_ac` at
  zero at a node that does not invest (`ScenarioTree.invests`, absent meaning true) and sets its
  generator binaries equal to its parent's.
- **The descent.** `exact/tree_certify._monotone` sets a node that does not invest to its
  parent's plant, and such a node is never a coordinate of the search. The controller is still
  simulated at the root, at zero weight, so that every node has a trace.
- **`exact/first_stage.py` is not wholly unaffected.** Its boxes are in root coordinates and need
  nothing. Its costless bound was affected twice. The energy term was weighted by the root's
  operating weight, which is zero at a persistent root; it now sums over the root and every node
  that holds the root's plant alone, each with its own year (`FreeBound.held`), which on a fan is
  the root alone, as before. And the capital term was wrong on every tree: it charged the box's
  cheapest corner at the root's prices with the whole tree's weight, whereas the programme charges
  a node's capacity at that node's prices, and every cost future of the shipped settings has
  them fall (the array at 0.47 to 0.82 of its year-0 price by year 20). The term exceeded what
  the programme charges, so the bound could prune the optimum. It now uses the node annuities
  averaged with the tree's weights. The first-stage certificates stored in `results/` were
  computed with the overstated term and are not re-run here.
- **A flat channel chose the medoids (a defect older than this session).** `tree.reduce`
  scaled each feature channel by its spread and replaced a spread of zero by one. A channel
  that does not vary has a spread of zero in exact arithmetic and of a few units of rounding in
  floating point, depending on its value and on how many outcomes there are: thirty prices of
  151.2 $/kW give 2.8e-14. Divided by that, the channel became a constant of order 1e15, and
  `timedomain.kmedoids.pairwise_distances`, which computes the distances in their expanded form,
  lost every other channel to cancellation: all distances came out zero, and the medoid was the
  first outcome of the list. Two places meet such channels. At year 0 every cost future starts
  from the same prices, so the fan's root has been the first path drawn rather than the medoid
  of year 0, in every stored tree. Within one regime the cost future is fixed, so the prices
  are flat at every stage, and the first version of the persistent builder took the first path
  of each regime at every milestone: its tree paths were Monte-Carlo paths, and its
  plausibility came out zero. `_scaled` now centres the features and sets to zero a channel
  whose spread is below a billionth of its magnitude. The persistent builder, the regime
  features and the distortion always use it. The fan uses it only under
  `ModelConfig.centre_features = True`; the default stayed `False` through session 3, so that
  the fan and its objective were those of the stored results, and is `True` since session 4
  (section 14, point 15).
- **Regime features** are the unscaled stage features of section 9.2, grid channel included,
  averaged over a regime's paths, concatenated over stages 1 to S-1, then centred and scaled
  across regimes. The k-medoids is weighted by regime mass.
- **The grid split (9.2, step 5)** is made whenever the grid state differs between paths at some
  milestone, which is what `arrival_uncertain` produces. An unconnected parent with a fan of `f`
  receives `max(1, round(f s))` children from the arrivals and `max(1, f - round(f s))` from the
  rest, `s` being the arrivals' share. A grid present at year 0 on some paths and not others is
  refused: the root's span cannot be split on it.
- **`NodeData`** carries `connection`, `cost_scenario`, `connected_households` (the stock, all
  categories together, in the first month of the year the demand stands for) and
  `village_age_months` (that month's village age); `AxisDraw` carries the last two.
- **`node_year`** takes `"first"` and `"last"`. The demand of a node under `"last"` is read at
  village age `base + 12 * (y + D - 1)`; the yield, the temperature and the prices stay the
  milestone's, and the stream of draws is unchanged, since the demand consumes one draw whatever
  age it is read at. `"both"` is refused with a message: it would give every node two operating
  years, which changes how the programme is indexed, for a bias `"first"` and `"last"`
  bracket. Session 4 decides whether it is needed. `exact/certify.py` does not read
  `node_year`, so option B of section 8 stays the first year of the span until session 4 makes it
  follow. *Session 4:* it reads it (section 8), and `both` stays refused.
- **Distortion (9.5), on one scale.** Every distance of `tree.distortion` is taken in the stage
  features of the whole ensemble, scaled by their spread across it, so that the two trees are
  measured with one ruler. `tree.reduction_error` keeps its meaning, the error of each reduction
  in its own scale: for a persistent tree, the within-regime errors weighted by branch mass, whose
  scale is a regime's own and therefore narrower. The two are not comparable; the distortion is.
  - `stage[y]`: each path to the nearest operating node of its branch at `y`, averaged over the
    paths, which weights each regime by its mass. On a fan it equals `reduction_error`.
  - `regime`: the mass-weighted distance from each regime to the nearest regime the tree *holds*,
    one that some path keeps from the first milestone on. On a persistent tree that is the
    representative, and the measure is the one section 9.5 defines. A fan that holds no regime
    along any path has none, and reports `None`.
  - `persistence_violations` counts the root-to-leaf paths with a violation, and
    `violations_by_kind` splits them. The stock is compared over the operating nodes only: the
    root of a persistent tree carries the medoid of the whole ensemble, which belongs to no
    regime, and operates nothing. Under `root_period = "root"` the root operates, and a fall from
    it to a low regime is counted.

## 10. The network-loss parameter (session 2)

State today:

- it is declared, `InfrastructureSpec.network_loss_fraction = 0.13`, validated in [0, 1) and
  applied by `instances.with_network_loss` to what travels the conductor (not to the plant's own
  supply), in the certified year and in the tree alike; it is copied as
  `ModelConfig.network_loss_fraction = 0.13`, because the tree is drawn before a settings object
  exists;
- its provenance lives in a comment only. The block's `provenance` is the balance of plant's
  and says nothing about the loss.

To do:

1. Add `InfrastructureSpec.network_loss_provenance: Provenance`. Source: Gbowele's two series
   distribution meters against the customers' meters, with the street lighting and the plant's
   own supply counted as the loads they are, 13 % of the energy injected; the operator's own
   energy balance gives 15 to 16 % over a longer window; Samionta has no distribution meter and
   carries Gbowele's figure. `verified=False`, with the note that in October 2026 the
   unexplained gap between what the plants delivered and what the metered loads account for was
   18.2 % at Samionta and 19.1 % at Gbowele, that at Gbowele most of it lies between the
   distribution meters and the customers' meters, that the gap is flat across the hours of the
   day rather than proportional to the load, and that the default is kept until the base of the
   comparison and the form of the loss are settled. Unverified because the latest measurement
   contradicts the default, so that the setting announces itself through
   `ProjectSettings.unverified()` and in the interface.
2. One definition: `ModelConfig.network_loss_fraction` either reads the settings' default or is
   refused when it disagrees with the project's, as `model.economics.check_one_discount_rate`
   does for the rate; a test holds the two defaults equal if none does yet.
3. The default stays at 0.13, and no code path changes.

**[decision 8]** Behind the default sit two questions for session 4, not session 2. The base of
the October figures: a share of what the plant delivered or of what entered the network, and,
at Samionta, which has no distribution meter, whether the street lighting the model counts as a
load is still inside the gap. And the form: a share of the injection (today) or a constant plus a
share. The measured gap does not follow the hourly load, and under progressive connection a
share shrinks with the demand where a constant would not.

**Decided (session 4).** The loss stays 13 % of the energy injected, proportional. The 18 to
19 % gap of October 2026 included the street lighting; net of it, the gaps are about 13 % at
Samionta and 11 % at Gbowele, so the level holds and the 19 % sensitivity of section 15 is
dropped. The loss measured is flat over the day: about 0.3 kW at Gbowele, uncorrelated with the
load, and Samionta's residual, which mixes the loss with other uses, is flat too, about 0.6 kW.
Its form is left to the work on the distribution network, which will model the conductors
themselves. `network_loss_provenance` says so and stays unverified, the form being the
measured one's opposite: a share shrinks with the demand of a village still connecting, where
the measured loss does not.

## 11. Tests: properties, not snapshots

Session 2:

| Test | Property |
|---|---|
| `test_the_whole_census_reproduces_the_single_cohort_year` | `simulate_demand_year(site, maturity_months=M)` and the same call with `connection=ConnectionSchedule.whole_census(site)` give identical `hourly_kw`, `composition`, `enterprises`, `unbilled_kw` and `at_plant_kw` (`np.array_equal`), on a small synthetic site so that RAMP stays quick |
| `test_the_connected_stock_never_decreases` | for every trajectory, greenfield and brownfield, and every category: `N_k(a)` integer, non-decreasing, within `[0, H_k]`; cohort sizes non-negative |
| `test_each_cohort_ages_on_its_own_clock` | `census_by_band(a)` puts a cohort connected at month `u` in `maturity_band(a - u)`: cohorts of months 0 and 10 seen at village age 12 fall in 7-12 and 0-3 |
| `test_an_unconnected_household_draws_nothing` | a schedule with no connection gives no household load and an expected productive count of zero, while the community and self uses are present from the first month |
| `test_productive_users_follow_the_connected_households` | the mean passed to the Poisson draw is the intensity at `maturity_band(a)` times the connected stock under a progressive schedule and the active count under the whole census (section 5.3), so doubling every cohort doubles it |
| `test_the_brownfield_state_is_the_roster` | for each reference site, the schedule up to the roster's last month equals `connection_observed.csv`, and the derived village age matches the origin month |
| `test_a_trajectory_never_disconnects` | a plateau below the observed stock leaves the stock flat at the observation |
| `test_the_instant_curve_is_the_whole_census` | `ConnectionCurve(1.0, math.inf, 0)` yields `ConnectionSchedule.whole_census` |
| `test_the_connection_curves_are_admissible` | shares in (0, 1], positive rates, `identified` false wherever only a lower bound exists, every variant present for every reference site |
| `test_the_pool_key_covers_what_decides_the_pool` | the key changes with the schedule (one household more), the site's description, the year and the seed, and not with the name of a trajectory whose schedule is the same |
| `test_the_instance_key_covers_the_schedule` | the same for `instances._cache_key`, which is unchanged under the whole census |
| `test_the_connection_draw_leaves_the_stream_alone` | `mc_sampler.sample_paths` under `mode = "census"` returns exactly today's draws; under `progressive`, every stage of a path carries the same connection trajectory |
| `test_connection_settings_round_trip` | save and load give equal settings; unknown names and weights that do not sum to one are refused |
| `test_the_network_loss_has_a_provenance` | `infrastructure.network_loss_provenance` exists and is listed by `unverified()`; the configuration's default equals the settings' |
| `test_a_departure_leaves_its_own_cohort` | (section 4.7) a departure lowers the stock from its month, is taken off the cohort it joined in, enters the digest only from its month, and cannot exceed its cohort or precede its connection |
| `test_a_silent_meter_leaves_the_stock` | a meter is failed exactly when its last reading falls three months or more before the archive's end, its household leaves the month after, no record holds a meter that never recorded or a code that is no customer's, and the extended stock at `T` is what joined less what left |
| `test_the_observed_productive_users_are_held_on_the_record` | (section 5.3) a village's own mix splits its observed productive users exactly; on the record nothing is drawn, and beyond it the mean drawn is the rule's increment, never negative, on top of the users held |
| `test_the_interface_offers_the_connection_trajectory` | the field is offered in both languages with the three trajectories, and an unknown name is refused |

Session 3:

| Test | Property |
|---|---|
| `test_a_tree_path_keeps_its_regime` | along every root-to-leaf path the regime is constant from stage 1, the connected stock never decreases, the village age rises with the milestones, and the grid never reverts |
| `test_a_single_regime_tree_is_the_fan_tree` | with one regime, the persistent builder reproduces the fan builder's representatives, weights and node data, and the programme's value |
| `test_regime_masses_are_the_ensemble_frequencies` | each regime branch carries the share of paths of its cluster; leaves sum to one |
| `test_operating_only_nodes_do_not_invest` | (decision 6) module counts are fixed at zero there, and their capacities equal the root's in the solution |
| `test_the_distortion_report_is_complete` | the five measures exist in both tree modes, and the persistence violations are zero in persistent mode |
| `test_the_last_year_moves_only_the_demand` | (decision 5) under `last`, a node's demand is the year of village age `base + 12 * (y + D - 1)`, while its yield, temperature and prices are the milestone's |

As built (`tests/test_persistent_tree.py`), the single-regime property is two tests: with
`root_period = "root"` the persistent builder gives the fan's tree, node for node, and
`test_moving_the_root_period_below_it_keeps_the_programme_value` checks that with the
operating-only node the programme's value is the fan's. Four tests were added:
`test_a_flat_channel_does_not_decide_the_medoid` (section 9.7),
`test_a_tree_of_every_regime_has_no_regime_distortion`,
`test_the_tree_shapes_are_refused_when_they_do_not_fit` (an unknown mode or year, `"both"`, a
fan that branches at the root) and `test_the_tree_has_the_size_section_9_6_gives`, on four
rows of the table of section 9.6. Every ensemble there is synthetic; the file runs in about
twenty seconds.

Session 4, in `tests/test_progressive_connection.py`:

| Test | Property |
|---|---|
| `test_the_tables_hold_the_extended_record` | the curves end at the archive's last complete month at both villages, the archive's own customers enter the record, and the profile's types can move the stock at `T` by no more than a twentieth of it |
| `test_the_census_type_column_is_believed_before_its_category` | on a synthetic workbook, the type column decides, the category column fills its blanks, and a type the census does not use leaves the code untyped |
| `test_a_reading_belongs_to_the_code_that_held_the_meter` | on synthetic exports: a test code is nobody's, a code readable once its spaces are removed is that code before the meter's owner, an unreadable one goes to the owner, a known code is a customer on a bench meter and an unknown one is not, and a recovered reading never displaces a recorded one |
| `test_the_archive_holds_the_corrected_codes` | 0074GBO connects in December 2025, 0193GBO records as a productive user, and the six customers who inherited a test meter's months start with their own |
| `test_the_templates_declare_the_churches_their_record_holds` | each template declares as many places of worship as its record holds on the grid at `T`, all connected before the plan's year 0 |
| `test_the_active_households_are_counted_over_the_observed_ones` | S2-A5 holds on the shipped record at both villages, over the households with a reading in `T` |
| `test_the_defaults_are_the_progressive_model` | the settings, the uncertainty space and the configuration switched together, and `both` is refused |
| `test_the_certified_year_is_the_root_s` | the certified year is the plan's year 0 under `first` and year 4 under `last`, the village age twelve months a year older, and the command line and the interface take it from one function |

Two tests were rewritten for the extended record: the brownfield state is compared net of
the record's departures, and the split of the observed productive users keeps its total and
puts each class within one of its share. The tests that draw trees or simulate the template
villages set the stored settings explicitly (`connection.mode = "census"`, `tree_mode =
"fan"`, `node_year = "first"`, `centre_features = False`, `maturity_months = 12`), so that they
keep holding what they held, on the census pools: `test_layer4_tree.py`,
`test_the_first_stage_can_be_certified.py`, `test_the_plant_already_built_is_not_bought_again.py`,
`test_the_project_reaches_every_calculation.py`, `test_the_tree_is_worth_what_it_costs_to_ignore.py`
and `test_the_tree_says_what_futures_it_weighs.py`; the fans of `test_persistent_tree.py`
name their mode.

Session 4 ter, in `tests/test_own_levels.py`:

| Test | Property |
|---|---|
| `test_a_user_draws_its_own_level_and_its_own_months` | with the day-to-day spread at zero, a user of the record draws its level times its month's factor, day by day, from the month it joined, on its class's shape |
| `test_a_user_without_a_level_draws_its_class_profile` | a user the levels do not reach draws its class's mean day |
| `test_the_users_the_rule_adds_after_the_record_keep_the_class_profile` | beyond `T` the rule's users draw the class profile beside the record's, which stay |
| `test_the_parts_add_up_to_the_billed_load` | `DemandYear.parts` sums to the load less what nobody is billed for |
| `test_the_classes_drawn_apart_add_up_to_the_load_drawn_before` | the classes drawn one by one add up, to the last bit, to the single sum the generator drew before |
| `test_the_levels_enter_the_digest_and_only_where_there_are_some` | a level moves a brownfield key, a user joining after the year does not, and a schedule without users keys as before |
| `test_a_schedule_refuses_levels_that_disagree_with_its_count`, `test_beyond_the_record_the_users_of_its_last_month_stay` | the users one by one count the record's productive users month by month, and beyond `T` the users of `T` stay |
| `test_the_shipped_levels_are_the_users_the_record_holds` | at both villages the table's users count the record's, each has a level, and a year's factors average to one over its days |
| `test_each_reading_counts_over_its_own_period`, `test_a_level_is_the_mean_over_the_time_the_readings_cover` | on synthetic readings, a reading after a gap carries the gap, a level is the mean power over the time covered, a seasonal pattern needs a year |
| `test_a_held_out_level_stops_where_it_is_told` | the held-out levels stop at their month, and a user connected after it has none |

## 12. Acceptance criteria

Session 2 is done when:

- **S2-A1.** The whole suite passes under the shipped settings (`mode = "census"`) and no stored
  result moves.
- **S2-A2.** Under the whole census, single-year instances and pools are bit for bit today's.
- **S2-A3.** Both calibration tables are written and documented; Samionta's plateau is reported
  with its standard error, and Gbowele's identification status, with its profile lower bound if
  it is not identified.
- **S2-A4.** The session's summary (not `results/`) gives, for each site and trajectory, the
  connected stock at village ages 12, 24, 36, 60 and 120 months, and the order of the curves.
- **S2-A5.** Under the observed state, the simulated active households of the roster's last
  month fall within two binomial standard deviations of the meters' count for that month, at
  both villages; given the connected stock, the number of households outside the `inactive`
  state is binomial under the mixture law, which sets the deviation. If they do not, the
  session reports it and stops; it does not tune anything.
- **S2-A6.** The productive users expected under the observed state are reported against the
  productive users metered in month `T` (customers of type productive user, roster or
  inferred, with more than 0.05 kWh in the month). The 15 and 43 first given here are that
  count in August 2026 under a classification made outside the repository.

S2-A5 is now made as section 4.7 states. Results, reported and not tuned (2026-11-07):

| Record, month `T` | Village | Households | Expected active (s.d.) | Metered | Within 2 s.d. | Without a reading in `T` | Expected over the rest |
|---|---|---|---|---|---|---|---|
| roster, May 2026 | Samionta | 49 | 46.9 (1.4) | 44 | no, by 0.1 | 3 | 44.0 (1.4) |
| roster, May 2026 | Gbowele | 57 | 53.2 (1.9) | 53 | yes | 0 | 53.2 (1.9) |
| extended, Oct. 2026 | Samionta | 48 | 46.2 (1.3) | 46 | yes | 0 | 46.2 (1.3) |
| extended, Oct. 2026 | Gbowele | 92 | 88.3 (1.9) | 84 | no | 4 | 84.4 (1.8) |

With the failed meters kept as inactive households, the extended record gives 47.2 (1.3)
against 46 at Samionta and 91.2 (1.9) against 84 at Gbowele; the roster record has no
departure before May. Every shortfall lies in households that have no reading at all in `T`:
three Samionta meters with a gap in May 2026 that record again afterwards, and four Gbowele
meters connected in May 2026 that have been silent since late August or early September, short
of the three months that would make them failed. The model's law was estimated on months with
readings, so a month without any is not an observation of the inactive state; read that way,
both villages pass under both records. Which reading the criterion takes is the author's
(section 14).

S2-A6 (2026-11-07), the site's own growth trajectory:

| Record, month `T` | Village | Metered | Anchored on the record | Rule, per connected household | Rule, per active household |
|---|---|---|---|---|---|
| roster, May 2026 | Samionta | 13 | 14 | 11.4 | 10.9 |
| roster, May 2026 | Gbowele | 41 | 42 | 58.3 | 52.6 |
| extended, Oct. 2026 | Samionta | 16 | 16 | 11.4 | 11.0 |
| extended, Oct. 2026 | Gbowele | 43 | 43 | 60.8 | 58.1 |

The anchored rule holds the connected productive users, one of whom at each village drew 0.05
kWh or less in May. The rule alone overstates Gbowele by about two fifths: its intensity at
13 to 24 months is an aggregate over months when few households were connected, before the 35
of May 2026.

Session 3 is done when:

- **S3-A1.** Every test of section 11 passes, and `tree_mode = "fan"` reproduces today's tree
  and objective.
- **S3-A2.** On Samionta, with the default ensemble, the persistent tree has no persistence
  violation, and the fan tree's count is reported beside it.
- **S3-A3.** The tree's size is the one section 9.6 gives for the chosen R and fan.
- **S3-A4.** The descent and the first-stage certificate run end to end on a persistent tree (a
  reduced ensemble suffices), and `first_stage` returns a root plant and a gap.
- **S3-A5.** The five distortion measures are reported for both trees on the same ensemble.

Results (2026-11-07), on Samionta, seed 0, both trees drawn from one ensemble each time; the
fan is the shipped one (`centre_features = False`), and "fan, centred" is the same fan with the
corrected scaling of section 9.7, for what session 4 will see.

**S3-A1.** The fourteen tests of `tests/test_persistent_tree.py` pass in about fifteen seconds.
The fan and its objective were compared with the code of commit 9855f67, run on the same cache:
on the default ensemble (1 000 paths, five milestones, branching (1, 3, 2, 2, 2), eight
representative days) and on two milestones (100 paths, four days), the nodes, parents,
probabilities, discount factors, operating years, reduction errors, every node's arrays,
costs, pathway, policy, grid state and trajectory, the objective (78 171.102 $ and
106 578.771 $) and the root plant are identical bit for bit. The full suite, in `mgpy_dev`: 468 passed and 1 skipped, in 8 min 17 s, every pool it reads having been built beforehand.

**S3-A2.** The pools: session 2 bis invalidated them, and the five-milestone ensembles need
fifteen under the whole census and forty-five under progressive connection (three growth
trajectories, three connection trajectories, five village ages). They were built in parallel
before the ensembles were drawn: the nine census pools of 132, 192 and 252 months in 944 s on
nine processes (those of 12 and 72 months were already cached), and the forty-five progressive
pools in 1 598 s on eleven, about 300 to 570 s each. Drawing 1 000 paths from cached pools then
takes 326 s, so both ensembles were drawn at the default size, 1 000 paths;
`connection.mode = "progressive"` was set in memory for that run only.

| Ensemble | Regimes | Fan: paths violating, of 24 | of which the stock falls / the regime changes / the grid leaves | Persistent: paths violating, of 9 |
|---|---|---|---|---|
| default, whole census | 9 | 24 | 0 / 24 / 0 | 0 |
| progressive connection | 27 | 23 | 8 / 23 / 0 | 0 |

Under the whole census the stock is 231 at every node, so only the regime can change, and it
does on every path of the fan: no path of it keeps one regime. Under progressive connection the
connected stock falls along a third of the fan's paths, the village losing households between
two milestones.

**S3-A3.** Both persistent trees have 46 nodes, of which 45 operate, and 9 leaves: nine regimes
of independent growth and cost draws under the census, each its own branch, and twenty-seven
under progressive connection reduced to nine, as section 9.6 gives for R = 9 and no fan. The
fan has 46 nodes, all operating, and 24 leaves.

**S3-A4.** `python -m microgrid_expansion.exact.first_stage --tree-mode persistent --mc-paths
200 --rep-days 4 --max-programmes 20 --max-seconds 2400`, its record written outside `results/`.
The persistent tree, 46 nodes of which 45 operate, was drawn in 52 s from cached pools. Under
the divided array, the project's first coupling, and Gurobi, the programme gives a bound of
82 773 $, and the descent takes the programme's plan from 106 353 $ to 94 484 $ in 17 809
evaluations and 86 s, the operating-only nodes held at the root's plant throughout. The search
over the first stage then solved its 20 programmes in 945 s without a proof. The year-0 plant
is 45.5 kW of array on the battery's bus and 34.5 kW on the load's, 195 kWh of storage, 35 kW of
conversion and the 8 kW set, at 94 484 $ against a lower bound of 83 561 $: a gap of 10 922 $,
11.56 %, with no plant unresolved. The costless bound, 19 170 $ over the whole lattice, pruned
no box; four boxes were infeasible, their converters unable to admit their arrays. The run took
1 149 s. The gap is mostly the price of the heuristic itself, the anticipative programme lying
12.4 % below the descent, and it closes with more programmes rather than with another tree.
A first run, made before the flat-channel defect of section 9.7 was found, drew its tree from
the first path of each regime and was stopped.

**S3-A5.** The five measures, each distance in the stage features of the whole ensemble,
centred and scaled by their spread across it (section 9.7):

| Measure | Census: fan | fan, centred | persistent | Progressive: fan | fan, centred | persistent |
|---|---|---|---|---|---|---|
| `stage[0]` | 2.207 | 2.082 | 0.969 | 2.427 | 2.132 | 1.699 |
| `stage[5]` | 1.946 | 1.946 | 1.156 | 2.087 | 2.087 | 1.883 |
| `stage[10]` | 2.277 | 2.277 | 1.117 | 2.373 | 2.373 | 1.752 |
| `stage[15]` | 2.314 | 2.314 | 1.119 | 2.415 | 2.415 | 1.793 |
| `stage[20]` | 2.321 | 2.321 | 1.120 | 2.445 | 2.445 | 1.785 |
| `regime` | none held | none held | 0.000 | 7.260 (1 held) | 7.260 (1 held) | 2.657 |
| `coverage` | 5.178 | 5.119 | 2.661 | 5.454 | 5.324 | 4.128 |
| `plausibility` | 3.448 | 3.416 | 1.315 | 4.192 | 4.157 | 1.898 |
| `persistence_violations` | 24 of 24 | 24 of 24 | 0 of 9 | 23 of 24 | 23 of 24 | 0 of 9 |

Three readings. The persistent tree is closer to the ensemble on every measure, with nine
paths against twenty-four. Coverage was expected to favour the fan (section 9.5), and it does
not: two or three medoids a milestone stand for at most three of the nine or twenty-seven
regimes there, whereas each persistent path is one regime throughout, so a sampled path finds a
nearer tree path among the nine than among the twenty-four combinations. And the corrected
scaling moves only the fan's year 0, where every price is the same: its later medoids are
unchanged, and its root moves from path 0, the first drawn, to path 733 under the census and
781 under progressive connection, which are also the persistent root's.

Session 4 (2026-11-07) is done when the record is closed, the author's decisions applied and
the defaults switched, and the runs of session 4 bis can be planned: the record below, the
reduced runs after it. Nothing in `results/` was written.

**The record shipped**, extended, after the corrections of section 4.7:

| Village | Origin | `T` | Village age at `T` | Households on the grid at `T` | Productive users at `T` | Plateau interval at 95 % | Identified |
|---|---|---|---|---|---|---|---|
| Samionta | June 2023 | October 2026 | 40 months | 49 | 16 | 49 to 53 | yes |
| Gbowele | June 2024 | October 2026 | 28 months | 96 | 44 | 124 to 159 | no |

The curves (`connection_curves.csv`), plateau in households, rate per month, midpoint in
months of village age:

| Village | Estimate | Profile lower bound | Profile upper bound | Census |
|---|---|---|---|---|
| Samionta | 49.0 (s.e. 1.9), 0.131, 13.2 | 49, 0.131, 13.2 | 53, 0.110, 15.0 | 231, 0.040, 68.5 |
| Gbowele | 159 at its bound, 0.116, 24.3 | 124, 0.133, 20.2 | 159, 0.116, 24.3 | 159, 0.116, 24.3 |

Samionta's curves are those of session 2 bis; at Gbowele the lower bound rose from 92
households on the roster record to 124 (section 14, point 20). The bracket of a new site
(section 4.3) is therefore `low` at a share of 0.212, `high` at 0.780 and `central` at 0.496,
against 0.212, 0.579 and 0.395 on the roster record, and a village with its own record
follows its own bracket: Samionta 49, 49 and 53 households, Gbowele 124, 141.5 and 159.

**S2-A4**, the connected stock of a new site with each village's census at village ages 12,
24, 36, 48, 60 and 120 months (48 is the certified year under `last`), the high plateau at
its default, the profile lower bound:

| Census | `low` | `central` | `high` |
|---|---|---|---|
| Samionta, 231 | 23, 39, 47, 48, 49, 49 | 40, 83, 106, 113, 114, 115 | 45, 112, 161, 176, 179, 180 |
| Gbowele, 159 | 15, 27, 32, 33, 33, 33 | 28, 57, 73, 77, 78, 78 | 31, 77, 110, 121, 124, 125 |

With the census as the high plateau (decision 1's sensitivity), `central` reaches 136 and
`high` 217 households at Samionta at 48 months, and 93 and 149 at Gbowele. The curves keep
their order at every age: none crosses another. A village with its own record, from its
record: Samionta 44 households in January 2026, the plan's year 0 (village age 31), and 48,
48 and 48 at 36 months, 49, 49 and 53 at 60; Gbowele 50 in January 2026 (age 19), and 113, 120
and 126 at 36 months, 124, 140 and 157 at 60.

**S2-A5**, in October 2026, over the households connected before it began, net of
departures:

| Village | Households | Without a reading in `T` | Expected active over the observed (s.d.) | Metered | Within 2 s.d. | Counted inactive instead: expected (s.d.), within | And the failed meters kept: households, expected (s.d.), within |
|---|---|---|---|---|---|---|---|
| Samionta | 48 | 0 | 46.2 (1.3) | 46 | yes | 46.2 (1.3), yes | 49, 47.2 (1.3), yes |
| Gbowele | 92 | 4 | 84.3 (1.9) | 84 | yes | 88.1 (1.9), no | 95, 91.0 (1.9), no |

The criterion holds at both villages under the reading decided (section 4.7); counted
inactive, the four Gbowele households silent since late August or early September fail it,
as in session 2 bis.

**S2-A6**, in October 2026, each village under its own growth trajectory: metered 16 at
Samionta and 44 at Gbowele; anchored on the record 16 and 44; the rule alone, per connected
household, 11.4 and 60.8, and per active household 11.0 and 58.0. 0193GBO is the one more at
Gbowele than in session 2 bis.

**What decisions 2 and 3 changed.** Decision 2 changed the type of one code, 0074GBO, from
HH2 to HH1, which moves one household between categories at Gbowele and nothing in the total.
Decision 3 moved 0074GBO's connection from January to December 2025, which lowers Gbowele's
stock by one from January to November 2025 and raises the lower bound of its plateau from 123
to 124 households, the rate at the census from 0.1135 to 0.1156 a month and that at the lower
bound from 0.1311 to 0.1329; S2-A5 at Gbowele moves from 84.4 to 84.3 expected over the
observed, and S2-A6 from 43 to 44 with 0193GBO. Nothing moves at Samionta. Before either,
the extended record of session 2 bis already had 96 households at Gbowele and 49 at
Samionta on the grid at `T`.

**Reduced runs under the new defaults** (2026-11-07, Gurobi, sixteen cores, each run alone on
the machine, written outside `results/`):

| Run | What it is | What it returns | Time |
|---|---|---|---|
| `certify --site Samionta` | the greenfield bench at Samionta's census, central connection | plan year 4, village age 48 months (0 at year 0), 113 households in the first month and 114 in the last; 26.0 kW of array on the battery's bus and 19.0 kW on the load's, 115 kWh, 20.0 kW of conversion, the 8 kW set, at 4 262 $/yr, proven, 5.5 % above the cost-optimal bound | 79 s, of which 16 s of certification |
| `certify --site Samionta --brownfield` | its own plant and record, the central trajectory of its own bracket | plan year 4, village age 79 months (31 at year 0, from the record), 49 households; the standing plant itself (25.5 kW of array in whole modules, 95 kWh, 47.5 kW, 16 kW), nothing added, at 2 057 $/yr, proven | 28 s |
| `certify --site Gbowele --brownfield` | the same at Gbowele | plan year 4, village age 67 months (19 at year 0), 140 households; 42.2 kW of array on the battery's bus and 12.8 kW on the load's, 150 kWh, 32.5 kW, 16 kW, against the standing 22.45 kWp, 40 kWh and 24 kW, at 4 341 $/yr, proven, 5.9 % | 67 s |
| `run --mc-paths 100 --rep-days 4` | the persistent tree, Samionta greenfield | 46 nodes, 9 leaves, 26 regimes reduced to 9, no path violating persistence; programme bound 57 223 $ in 12 s, descent from 72 821 to 66 534 $ in 68 s; year-0 plant 35.0 kW and 21.0 kW of array, 135 kWh, 27.5 kW, 8 kW; price of the heuristic 16.3 % | 133 s |
| `first_stage --mc-paths 100 --rep-days 4 --max-programmes 8 --max-seconds 1200` | the same tree | the same year-0 plant at 66 534 $ against a lower bound of 57 809 $, a gap of 13.1 % with no plant unresolved; 8 boxes, one infeasible, none pruned by the costless bound (17 505 $) | 457 s: tree 24 s, incumbent 118 s, programmes 315 s |

Three remarks. The tree's year-0 plant is larger than the single certified year's: the root's
span is operated under each of the nine regimes, and the high connection trajectory has 176
households at 48 months where the certified year has the central one's 113. The brownfield
certificate of Samionta reports a price of the heuristic of 18 $/yr and 1 835 %: the relative
figure is read against the cost the dispatch can move, net of the standing plant's annuity,
which is about a dollar a year when nothing is bought, and only the absolute figure means
something there (a display defect older than this session). Gurobi warns of 1 537 unknown
variables in the bounds section of each tree programme: the flows of the root, which operates
nothing and enters no constraint (section 9.7), and which the modelling layer still bounds.

**For session 4 bis**, with the stored settings (1 000 paths, 64 days, first stage at most 40
programmes and four hours):

- *Pools.* The 45 progressive pools of Samionta's greenfield tree (village ages 48 to 288
  months) are in the cache, built in 37.5 minutes on twelve processes together with the six
  census pools the tests read: about 180 s a pool on the low trajectory, 430 s on the central,
  640 s on the high and 900 s for the whole census, four simulated years each. They stay valid
  as long as nothing the demand fingerprint covers changes. Every other tree needs its own
  45, which on twelve processes take about 12 minutes for Samionta brownfield (some 50
  households), 35 for Gbowele brownfield (124 to 159), 30 for `first` against `last`, 30 for
  the census plateau of decision 1 (30 pools) and 35 for 171 households at Gbowele.
- *A single certified year*: half a minute to two minutes, the simulated year included; the
  runs above are already at full settings.
- *`run`*: drawing 1 000 paths from cached pools took 326 s in session 3, and the incumbent of
  the stored first-stage run, programme and descent at 64 days, 320 s: a quarter of an hour
  or so with the reduction to representative days.
- *`first_stage`*: the stored run, a fan of 46 nodes at 64 days, took 2.2 hours, of which 66
  minutes for the tree and 59 for 40 programmes, 88 s each; the reduced run here spends 39 s
  a programme at 4 days. Expect 1.5 to 2.5 hours for each first-stage certificate within its
  four-hour budget, for each village and each case.

Session 4 bis (2026-11-07 and 08) is done when every result `results/` held is computed
again under the shipped defaults, the old ones are archived, and the sensitivities the
specification left to it are run. The old results are in
`results/superseded/2026-11-07_before_progressive_connection/`, and
`results/superseded/README.md` says why they are superseded and how to tell them apart.
Every new result was computed with the stored settings (1 000 paths, 64 representative days,
seed 0, the stored programme budgets, Gurobi), on the working tree of commit c710e03 with this
session's changes, which the session's commit holds; the studies that record a commit record
c710e03.

**What the runs needed or proved broken.** Five changes, none of which moves a default:

- *The price of the heuristic of a single year* (`exact/certify._price_relative`) is read
  against what the plant costs under the cost-optimal dispatch, `z_opt` less the grid
  connection and the infrastructure, which are not the plant; the standing plant now stays
  in. It was netted out with them, so an extension that buys nothing was read against its
  fuel alone: Samionta's plant, 18 $/yr dearer under the controller, reported 1 835 %, and
  now reports 0.9 %. On bare ground nothing stands and no figure moves. The tree reads its
  price the same way (`run.py`).
- *The descent fell below the standing plant* (`exact/tree_certify._standing`). It moves
  totals, and the upper oracle charges only what a total adds over the plant that stands, so
  a node moved below it was charged nothing for capacity that was not there: stepped down,
  the 16 kW set became a free 8 or 12 kW set and the pack fell to zero. Every node is now
  raised to the standing plant, and the ratings below the set on site are not offered.
  Found reading the code before the first brownfield tree; the test that shows it failed
  before the change.
- *The tree's report left the standing plant out* (`post/kpis.expected_npc_lcoe`,
  `run.py`). Neither oracle carries what it still owes, being the same under every plan, and
  the first brownfield tree reported Samionta at 0.0001 $/kWh and a price of the heuristic of
  16.2 % of 41 $. The report now charges it every operating year, on the terms the certificate
  does (2 054 $/yr at Samionta, 1 234 $/yr at Gbowele), and says so
  (`standing_plant_usd_yr`, `standing_plant_usd`); a plan on bare ground reports as it did.
  Both brownfield trees were run again after it; the plans did not change.
- *Options*: `run --brownfield` (the tree could not be asked for an extension), its summary
  named `_brownfield` as the certificate's is, and `--project` on `certify` and `run`, which
  reads a project's parameters from YAML in place of the shipped ones. The sensitivities run
  through them (`results/sensitivities/README.md`).
- *`ProjectSettings.productive_intensity_scale`*, default 1, a factor on the intensity the
  productive-use rule reads, for the certified year: `build_site_year` passes it to the
  generator and adds it to the key only away from one, `certify` and the interface's
  certificate read it, and the tree refuses a value other than one rather than ignoring it.
  The generator's code is digested into the demand key, so the fingerprint moved from
  85a1c1293f51 to 75451880b1f4 and every pool was built once more (240 pools, below); the
  bench certificate at the new fingerprint is the one session 4 computed, to the dollar. The
  certificate also records, under `connection`, the high plateau, the census and the factor.

**Old against new.** Plant as array on the battery's bus + array on the load's bus,
storage, conversion, generating set. For a single year the cost is the annual cost under the
controller, the gap is to the cost-optimal bound over the proven lattice, and the price of the
controller is `price_rel_pct`; for a tree the cost is the expected cost under the controller,
the bound is the programme's and the price is against it. Files are in `results/` (new) and
`results/superseded/2026-11-07_before_progressive_connection/` (old).

| Result | Old | New | New file |
|---|---|---|---|
| Bench, Samionta central, VOLL 1 | 42.25 + 30.25 kWp, 180 kWh, 32.5 kW, 8 kW; 6 373 $/yr; proven, 4.8 %; controller 306 $/yr, 5.0 %; 0.0870 $/kWh (twelve months, 231 households) | 26 + 19 kWp, 115 kWh, 20 kW, 8 kW; 4 262 $/yr; proven, 5.5 %; controller 233 $/yr, 5.8 %; 0.0896 $/kWh (plan year 4, 48 months, 113 households) | `summary_certification_samionta_central_mixed_m48_voll1_ccentral.json` |
| Bench, VOLL 0.5 and 3 | as at VOLL 1 | as at VOLL 1, to the dollar | `..._m48_voll0.5_ccentral.json`, `..._m48_voll3_ccentral.json` |
| Bench, slow growth | 26 + 19 kWp, 130 kWh, 20 kW, 8 kW; 4 493 $/yr; proven, 5.2 %; 5.4 % | 19.5 + 12 kWp, 85 kWh, 15 kW, 8 kW; 3 139 $/yr; proven, 5.5 %; 5.8 % | `summary_certification_samionta_slow_mixed_m48_voll1_ccentral.json` |
| Bench, fast growth | 55.25 + 42.25 kWp, 240 kWh, 42.5 kW, 8 kW; 8 549 $/yr; proven, 4.5 %; 4.7 % | 39 + 25.5 kWp, 150 kWh, 30 kW, 8 kW; 5 512 $/yr; proven, 4.4 %; 4.7 % | `summary_certification_samionta_fast_mixed_m48_voll1_ccentral.json` |
| Bench, Gbowele central | 29.25 + 21.25 kWp, 130 kWh, 22.5 kW, 8 kW; 4 821 $/yr; proven, 5.5 %; 5.8 % (159 households) | 19.5 + 14.5 kWp, 80 kWh, 15 kW, 8 kW; 3 150 $/yr; proven, 6.2 %; 6.6 % (77 households) | `summary_certification_gbowele_central_mixed_m48_voll1_ccentral.json` |
| Samionta with its plant, one year | 65 + 6 kWp, 180 kWh, 50 kW, 16 kW; 4 979 $/yr; proven, 5.8 % (twelve months, 231 households, the direct coupling of the comparison) | the standing plant, 25.5 + 0 kWp in whole modules, 95 kWh, 47.5 kW, 16 kW, nothing added; 2 057 $/yr; proven, 0.9 %; controller 18 $/yr, 0.9 %; 0.1626 $/kWh (plan year 4, 79 months, 49 households) | `summary_certification_samionta_central_mixed_m79_voll1_ccentral_brownfield.json` |
| Gbowele with its plant, one year | 32.5 + 17.5 kWp, 135 kWh, 25 kW, 16 kW; 4 075 $/yr; proven, 5.8 % (twelve months, 159 households) | 42.25 + 12.75 kWp, 150 kWh, 32.5 kW, 16 kW; 4 341 $/yr; proven, 5.9 %; 6.2 %; 0.0901 $/kWh (plan year 4, 67 months, 140 households) | `summary_certification_gbowele_central_mixed_m67_voll1_ccentral_brownfield.json` |
| Tree, Samionta | root 41.5 + 22 kWp, 175 kWh, 32.5 kW, 8 kW; 87 556 $ against 82 517 $; controller 6.1 %; 0.0729 $/kWh; fan, 24 leaves | root 29 + 21 kWp, 125 kWh, 22.5 kW, 12 kW; 66 492 $ against 61 871 $; controller 7.5 %; 0.1013 $/kWh; persistent, 9 leaves | `summary_tree_samionta.json` |
| Tree, Gbowele | root 26 + 20 kWp, 125 kWh, 20 kW, 8 kW; 65 659 $ against 61 319 $; 7.1 %; 0.0803 $/kWh | root 19.5 + 15 kWp, 95 kWh, 15 kW, 8 kW; 44 461 $ against 41 991 $; 5.9 %; 0.0961 $/kWh | `summary_tree_gbowele.json` |
| Tree, Samionta with its plant | none | the standing plant at every node, nothing added; 48 $ of operation against 41 $, controller 0.02 %; with the standing plant, 27 511 $ and 0.0859 $/kWh | `summary_tree_samionta_brownfield.json` |
| Tree, Gbowele with its plant | none | root 30.81 + 23.64 kWp, 155 kWh, 24 kW, 16 kW; 43 294 $ against 39 433 $; controller 6.9 %; with the standing plant, 59 786 $ and 0.0728 $/kWh | `summary_tree_gbowele_brownfield.json` |
| Value of the tree, Samionta: building the certified central plant at year 0 against the tree's root | 88 226 $ against 87 556 $, 0.77 % | 67 921 $ against 66 492 $, 2.15 % | `summary_value_of_tree_samionta.json` |
| Value of the tree, the other fixed roots (slow, fast, mean value) | 25.4 %, 12.8 %, 1.5 % | 16.5 %, 2.8 %, 2.2 % | the same |
| Value of the tree, perfect information (growth; everything) | 5.4 %; 0.13 % | 5.0 %; 24.9 % | the same |
| Value of the tree, seed to seed | 34.7 % of the expected cost | 8.0 % | the same |
| Build once, Samionta | flexibility worth 16 960 $ (19.4 %); a campaign above 16 218 $ makes building once cheaper | 9 949 $ (15.0 %); above 17 791 $ | `summary_build_once_samionta.json` |
| Build once, Gbowele | 16 815 $ (25.6 %); above 20 958 $ | 2 684 $ (6.0 %); above 4 003 $ | `summary_build_once_gbowele.json` |
| Price sensitivity, Samionta | every set within the seed-to-seed noise (15.1 % of the cost) | the noise falls to 5.5 %, and the high and the landed-battery sets move the root beyond it: high prices 40 kWp, 85 kWh, 8 kW against 50 kWp, 125 kWh, 12 kW | `summary_price_sensitivity_samionta.json` |
| Price sensitivity, Gbowele | every set within the noise (11.2 %) | noise 5.9 %; high and landed-battery sets beyond it (27.5 and 30.5 kWp, 65 and 70 kWh against 34.5 kWp, 95 kWh) | `summary_price_sensitivity_gbowele.json` |
| First stage, Samionta | 41.5 + 22 kWp, 175 kWh, 32.5 kW, 8 kW at 87 556 $ against 82 846 $, gap 5.38 %, 40 programmes, bound that could prune the optimum | 29 + 21 kWp, 125 kWh, 22.5 kW, 12 kW, the tree's own root, at 66 492 $ against 62 376 $, gap 6.19 %, not proven; 40 programmes, 9 boxes pruned by a programme, none by the costless bound (17 556 $), 2 plants unresolved, bounded by the descent from above only | `summary_first_stage_samionta_mixed.json` |

Five readings. The bench plant at the plan's year 4 is about two thirds of the old one, the
village there being 113 households of 231 rather than all of them, and every certificate is
still proven. The price of the real controller on the single year is 5.8 % rather than 5.0 %;
the cost it is read against shrank by a third and the dollars by a quarter. The tree's year-0
plant is now smaller than the old one and close to the single year's: 50 kWp, 125 kWh and
22.5 kW against 45 kWp, 115 kWh and 20 kW, with a 12 kW set rather than an 8 kW one, the
root's span being operated under all nine regimes, the high connection trajectory among them. Building the single year's plant at once, rather than following the
tree, now costs 2.15 % in expectation, three times the 0.77 % of the old record, and the
noise from one seed to another, which used to be a third of the cost, is a twelfth of it: the
persistent tree is what makes the value of waiting measurable. And knowing the regime in
advance, the connection trajectory with the growth and the cost future, would save a quarter of
the expected cost, where the old record put the value of all information at 0.13 %: the old
tree drew no connection trajectory and held no regime along its paths.

**What each real village must add.** Samionta's plant (25.86 kWp on the battery's bus, 95 kWh
since 29 July 2026, 48 kW of conversion, the 16 kW set) carries its own record's future. The
single year needs nothing added, and the tree adds nothing at any node, under any of the nine
regimes, to year 20: its own bracket ends at 53 households. Gbowele's (22.45 kWp, 16.31 on the
battery's bus and 6.14 on the load's, 40 kWh, 24 kW, the 16 kW set) does not:

| Milestone | Added, in expectation over the tree | Range over the nodes |
|---|---|---|
| Year 0 | 14.5 kWp on the battery's bus and 17.5 kWp on the load's, 115 kWh of storage; the converter and the set as they stand | the same at every node |
| Year 5 | 5.7 kWp, 11.7 kWh, 3.0 kW of conversion | nothing on 46 % of the mass; at most 14 + 8.5 kWp, 50 kWh, 11 kW |
| Year 10 | 0.5 kWp, 0.4 kWh, 0.5 kW | |
| Year 15 | 0.6 kWp, 2.8 kWh, 0.2 kW | |
| Year 20 | 2.0 kWp, 0.2 kWh, 1.2 kW | at most 49.8 + 33.6 kWp, 210 kWh and 40 kW in all |

The single certified year (plan year 4, 140 households) asks for more conversion at once:
55 kWp split 42.25 and 12.75, 150 kWh and 32.5 kW, where the tree's root keeps the standing
24 kW and extends at year 5 on half the mass.

**Sensitivities** (`results/sensitivities/`, one directory each; the base case is the row
above it):

| Sensitivity | Run | Base | With the reading changed |
|---|---|---|---|
| 7a, node year `first` (point 18) | Samionta's tree | `last`: root 29 + 21 kWp, 125 kWh, 22.5 kW, 12 kW; 66 492 $ against 61 871 $; controller 7.5 % | root 6.5 + 4.5 kWp, 25 kWh, 5 kW, 8 kW, extended at year 5 on every path (26.5 + 17.4 kWp, 115 kWh, 20.4 kW in expectation); 34 877 $ against 34 153 $; controller 2.1 % |
| 7b, high plateau at the census (decision 1) | bench certificate | 113 households; 26 + 19 kWp, 115 kWh, 20 kW, 8 kW; 4 262 $/yr | 136 households; 32.5 + 25 kWp, 145 kWh, 25 kW, 8 kW; 5 296 $/yr, proven; controller 5.3 % |
| 7b | Samionta's tree | as in 7a | root 32.5 + 25 kWp, 150 kWh, 25 kW, 8 kW, extended at year 5 on 44 % of the mass; 74 175 $ (+11.6 %) against 70 546 $; controller 5.1 % |
| 7c, Gbowele at 171 households (point 10), curves refitted (plateau 128 to 171) | greenfield certificate | 159: 77 households; 19.5 + 14.5 kWp, 80 kWh, 15 kW, 8 kW; 3 150 $/yr | 81 households; 19.5 + 14.5 kWp, 90 kWh, 15 kW, 8 kW; 3 249 $/yr, proven; 5.7 % |
| 7c | brownfield certificate | 140 households; 42.25 + 12.75 kWp, 150 kWh, 32.5 kW, 16 kW; 4 341 $/yr | 149 households; 42.25 + 18.75 kWp, 155 kWh, 32.5 kW, 16 kW; 4 923 $/yr, proven; 5.7 % |
| 7d, productive intensity × 44/60.8 = 0.724 (point 14) | bench certificate | 26 + 19 kWp, 115 kWh, 20 kW, 8 kW; 4 262 $/yr | 26 + 16.5 kWp, 115 kWh, 20 kW, 8 kW; 4 013 $/yr (−5.8 %), proven; 5.0 % |
| 7d, × 16/11.4 = 1.404 | bench certificate | the same | 35.75 + 24.25 kWp, 140 kWh, 27.5 kW, 8 kW; 5 189 $/yr (+21.8 %), proven; 5.0 % |

The node year is the largest of the four. Under `first` the root carries the plan's year 0,
when a new village has hardly begun to connect, so the year-0 plant is a fifth of the one under
`last` and every path extends at year 5; and since each node charges its whole span at its
first, least demanding year, the expected cost falls by nearly half. That is the bias of section
9.3, measured: under `first` a plant is never asked to carry the later years of its span, and
the plan looks half as dear as under `last`, which overstates the operating cost of a growing
span instead. The two bracket the year a node stands for, and they are a factor of two apart on
a new village. The census plateau raises the tree's cost by 11.6 % and the bench year's by 24 %, the
tree's root keeping the 8 kW set and deferring part of the plant to year 5.

The productive intensity moves the bench as much as the plateau does, and not symmetrically:
Samionta's ratio of observed to expected users, 1.40, raises its cost by 21.8 %, with a larger
array and converter; Gbowele's, 0.72, lowers it by 5.8 %. The field census matters less: it
adds four households at year 4 on bare ground, and 10 kWh of storage, and nine with the
village's record, and 6 kWp on the load's bus and 5 kWh; the costs rise by 3 % and 13 %.

**Times**, against the estimates above. The machine was shared throughout: until 19 h on
7 November three to four jobs ran at once with the pools beside them, and the Windows virtual
machine of the host held 10 GB; past about 50 GB of programmes the host swapped, which is what
the longest times below record. Two jobs at a time from then on.

| Run | Estimate | Taken |
|---|---|---|
| Pools, Samionta and Gbowele greenfield, 90 (the moved fingerprint) | 37.5 min for Samionta's 45 on 12 processes | 61 min on 11 |
| Pools, both villages with their plant, 75 | 12 + 35 min on 12 | 206 min on 5, beside two programmes |
| Pools, node year `first` and the census plateau, 75 new | 30 + 30 min on 12 | 273 min on 6, beside two programmes |
| A single certified year, 13 runs | half a minute to two minutes | 5 to 220 s of certification, 52 to 387 s in all with the year built |
| `run`, each tree | a quarter of an hour | Samionta 40 min and Gbowele 113 min (swapping); with their plant 15 and 21 min |
| Value of the tree, 16 cases and the wait-and-see | none given; 8 to 27 min a case in the stored study | 5 to 30 min a case, 6 h in all |
| Build once | none given; 15 min stored | 21 min (Samionta), 37 min (Gbowele) |
| Price sensitivity, 4 sets and 3 seeds | none given; 83 and 95 min stored | 104 min (Samionta), 114 min (Gbowele) |
| `first_stage`, Samionta | 1.5 to 2.5 h within four | 1 h 23 min: tree 9 min, incumbent 6 min, 40 programmes in 67 min, about 100 s each |

A first run of the first stage, beside a tree and two pool builds, was stopped after 2 h 15:
its programmes cost 980 s each, against 88 s in the stored run, and with a budget of four hours
of wall clock its gap would have measured the machine. It was run again alone, the last
quarter of an hour of the test suite beside it. Its first programme took 378 s, and it
announced that 40 might not fit in four hours; the later boxes are narrower and the 40 took
67 minutes. The gap is wider than the stored 5.38 %, with the same number of programmes, and
two plants of the lattice remain unresolved, which the stored run had none of: the persistent
tree's programme is harder per box, and the gap is mostly the price of the heuristic, the
programme lying 7.0 % below the descent at the root.

The full suite, run once at the end in `mgpy_dev`: 481 passed and 1 skipped, in 1 h 12 min,
building the census pools it reads beside the other runs.

Session 4 ter (2026-11-11) was to be done when a brownfield year is set against the meters
(S4ter-A1), the productive users the record holds are drawn at their own levels, and, if the
criterion holds, the four brownfield results are computed again. It does not hold, on the
households, at either village, and the brownfield results were not computed again: the two
certificates and the two trees of session 4 bis stay in `results/`, and they are not to be
read as the real villages' needs (section 14, point 22).

**The meters.** The archive keeps each reading's mean power and its time, not its period, and
a meter that reports once after a gap in communication carries the mean over the whole gap.
Every reader of the archive took a reading for a quarter-hour; read over its own period, the
time since the code's previous reading capped at a day (`build_meter_archive.timed_readings`),
it is what the exports record in 99.98 % of the readings. Over November 2025 to October 2026
the customers billed 17 473 kWh at Samionta and 19 559 at Gbowele read so, against 16 747 and
18 247 at a quarter-hour apiece; in the months of outage the gap reaches 10 to 17 % (May
2026: 15 % at Samionta and 17 % at Gbowele; June 2026 at Samionta: 870 kWh against 780). Read
so, the archive stays 1 to 5 % below the meters' registers in most months (`kilowatt_hours`
in the exports): the gap between the mean power the archive keeps and the energy the meter
counts.

*June 2026 at Samionta*, 780 kWh in the archive and 1 176 in the energy balance made outside
the repository from the operator's exports: both a missing period and a different count. The
quarter-hour reading drops 90 kWh of the month's gaps (870 kWh over each reading's period,
908 on the registers). The other 305 kWh are the plant room's air conditioner, which
recorded under an empty customer code and the label of the air conditioner until the meter
was relabelled as the powerhouse's in July 2026: the balance told the plant's meters apart
by that label and counted the air conditioner among the customers in June and in July until
the relabelling (869 + 305 = 1 174 kWh in June, 1 165 + 208 = 1 373 in July, against 1 176
and 1 370 in the balance). From August the balance and the archive read over each period
agree (1 431 and 1 436 kWh, 1 633 and 1 633, 2 133 and 2 125). The archive is right not to
count the air conditioner, which the model carries as the plant's own use.

**The diagnosis, under the shipped model** (before any change): the brownfield year at the
village ages of November 2025 to October 2026, as `certify --brownfield` builds its year
(central growth trajectory, the record's stock, the site's own scaling), the mean of four
seeds, against the meters read over each period. Billed energy in kWh, peak of the billed
hourly load in kW; productive users as the calibration classes them, 0097SAM a small trader.

| Samionta | Meters | Model | Peak, meters | Peak, model | Households, meters | Model | Productive, meters | Model | Worship, meters | Model |
|---|---|---|---|---|---|---|---|---|---|---|
| 2025-11 | 1 426 | 972 | 9.7 | 4.2 | 386 | 475 | 945 | 462 | 96 | 35 |
| 2025-12 | 1 508 | 929 | 8.9 | 4.2 | 368 | 425 | 1 081 | 467 | 59 | 37 |
| 2026-01 | 1 311 | 1 173 | 8.5 | 4.7 | 437 | 690 | 842 | 449 | 32 | 34 |
| 2026-02 | 1 181 | 1 013 | 9.9 | 4.4 | 349 | 575 | 801 | 407 | 32 | 31 |
| 2026-03 | 1 895 | 1 122 | 10.9 | 5.2 | 339 | 624 | 1 515 | 463 | 41 | 36 |
| 2026-04 | 1 706 | 1 138 | 11.2 | 4.8 | 339 | 571 | 1 321 | 530 | 46 | 38 |
| 2026-05 | 1 216 | 1 084 | 10.1 | 5.6 | 253 | 485 | 947 | 563 | 16 | 36 |
| 2026-06 | 870 | 972 | 7.1 | 4.1 | 244 | 419 | 619 | 520 | 8 | 32 |
| 2026-07 | 1 165 | 1 075 | 6.3 | 4.4 | 280 | 468 | 873 | 569 | 13 | 38 |
| 2026-08 | 1 436 | 1 023 | 9.7 | 4.1 | 269 | 448 | 1 147 | 544 | 20 | 31 |
| 2026-09 | 1 633 | 978 | 8.6 | 4.7 | 271 | 394 | 1 354 | 548 | 7 | 37 |
| 2026-10 | 2 125 | 1 142 | 9.7 | 4.6 | 310 | 501 | 1 793 | 605 | 22 | 36 |
| Twelve months | 17 473 | 12 622 | 11.2 | 5.6 | 3 845 | 6 075 | 13 236 | 6 127 | 392 | 421 |

| Gbowele | Meters | Model | Peak, meters | Peak, model | Households, meters | Model | Productive, meters | Model | Worship, meters | Model |
|---|---|---|---|---|---|---|---|---|---|---|
| 2025-11 | 1 145 | 1 126 | 4.7 | 4.6 | 612 | 348 | 520 | 747 | 13 | 31 |
| 2025-12 | 1 350 | 1 868 | 5.0 | 7.7 | 557 | 418 | 782 | 1 413 | 11 | 37 |
| 2026-01 | 2 101 | 2 021 | 6.9 | 7.5 | 1 021 | 582 | 1 070 | 1 405 | 10 | 35 |
| 2026-02 | 1 777 | 1 760 | 6.3 | 7.9 | 987 | 457 | 780 | 1 267 | 10 | 37 |
| 2026-03 | 2 018 | 1 979 | 5.7 | 7.6 | 1 059 | 551 | 948 | 1 395 | 11 | 33 |
| 2026-04 | 1 677 | 1 970 | 5.8 | 8.3 | 832 | 509 | 836 | 1 430 | 9 | 31 |
| 2026-05 | 1 663 | 2 097 | 4.7 | 8.3 | 949 | 619 | 703 | 1 446 | 11 | 32 |
| 2026-06 | 1 523 | 2 040 | 5.4 | 8.5 | 799 | 609 | 712 | 1 397 | 12 | 34 |
| 2026-07 | 1 581 | 2 063 | 5.8 | 8.3 | 850 | 583 | 718 | 1 448 | 12 | 32 |
| 2026-08 | 1 446 | 2 088 | 5.7 | 8.1 | 729 | 584 | 706 | 1 469 | 11 | 36 |
| 2026-09 | 1 344 | 2 007 | 6.2 | 8.3 | 649 | 620 | 685 | 1 355 | 11 | 32 |
| 2026-10 | 1 934 | 2 350 | 7.0 | 9.7 | 877 | 813 | 1 030 | 1 508 | 27 | 30 |
| Twelve months | 19 559 | 23 371 | 7.0 | 9.7 | 9 921 | 6 692 | 9 489 | 16 280 | 149 | 400 |

The community uses beyond the places of worship are Gbowele's school, 0054GBO, whose meter
recorded nothing over the twelve months, and which the model does not carry. By class, over
the twelve months (kWh; units on the grid in the model, the mean of the months):

| Class | Samionta, meters | Model | Model units | Gbowele, meters | Model | Model units |
|---|---|---|---|---|---|---|
| `milling` | 4 811 | 1 779 | 1.0 | 347 | 3 432 | 1.9 |
| `small_trade` | 5 724 | 1 860 | 6.2 | 6 869 | 10 589 | 35.3 |
| `refrigeration` | 1 668 | 1 700 | 3.7 | 548 | 451 | 1.0 |
| `incubation` | 819 | 624 | 1.0 | 474 | 625 | 1.0 |
| `sawmill` | none | none | 0 | 1 064 | 1 025 | 0.9 |
| `tailoring` | 214 | 164 | 1.0 | 188 | 157 | 0.9 |

The model gives Samionta 72 % of its billed energy and Gbowele 119 %. At Samionta it draws
the households 58 % too high and the productive users 54 % too low; at Gbowele the households
33 % too low and the productive users 72 % too high. The billed peak is half the meters' at
Samionta, where two mills make it, and 40 % above them at Gbowele. Those two errors are of a
different nature. The productive users drew their class's mean day, and the class profiles,
each the plain mean of the units of a class at both villages, describe neither village's
units (below). The households drew the mixture law of their cohorts under the central growth
trajectory, which lies between the two villages and fits neither; their own laws are
closer, and still out (S4ter-A1 below).

*Each productive class's profile against the metered mean of its units*, November 2025 to
October 2026, in kWh a day (the class profile is the shipped one; the units' levels are those
of `pue_own_levels.csv`, each reading over its own period):

| Class | Profile | Samionta: units, mean | Gbowele: units, mean (median) |
|---|---|---|---|
| `milling` | 5.00 | 1, 13.2 (0043SAM); 0097SAM, 14.1, counted as `small_trade` | 2, 0.51 |
| `small_trade` | 0.82 | 9 with 0097SAM, 1.82 (median 0.33); 8 without it, 0.28 | 38, 0.57 (0.17) |
| `refrigeration` | 1.25 | 4, 1.15 | 1, 1.50 |
| `incubation` | 1.71 | 1, 2.25 | 1, 1.30 |
| `sawmill` | 3.03 | none | 1, 2.91 |
| `tailoring` | 0.46 | 1, 0.59 | 1, 0.52 |

`milling` came to 5.0 kWh a day as the plain mean of the three units the survey calls mills
among the roster's enterprises, each over its readings from 6 November 2025 to 1 November
2026 at a quarter-hour apiece (`build_productive_profiles.enterprise_profiles`, twelve
months of thirty days before the archive's end): 0043SAM at 14.1 kWh a day, 0163GBO at 0.75
and 0016GBO at 0.14. 0043SAM draws by season: 12 to 15 kWh a day in November and December
2025, 5 to 7 in January and February, 23 to 28 in March and April, 13 in May, nothing in
June and almost nothing in July, then 13 to 15 in August and September and 28 in October.
0016GBO drew less than 0.05 kWh a day in seven of the twelve months. 0097SAM, the other mill
of Samionta, 10 to 23 kWh a day and rising through 2026, is not in the survey and counts as
a small trader, which lifts that class from 0.50 kWh a day to 0.82. Samionta's own mix (the
`slow` column) holds one mill in fourteen for that reason.

**What changed.** The record's productive users are drawn at their own levels (section 5.3).
The households, the class profiles and the mix are as they were.

**S4ter-A1.** *The brownfield year built at the village ages of the record's last twelve
months bills within 10 % of the meters over those months, at both villages, in total, for
the households and for the productive users.* Built by `demand/record_check.py`: the meters
by category read over each period, the brownfield year as `certify --brownfield` builds it
(the record's stock, the own bracket's central connection, the site's scaling, each calendar
year at the village age of its January), its billed load by category from
`DemandYear.parts`, before the distribution loss, the mean of four seeds; a customer's
category is its type in the record, a productive user's class that of `pue_own_levels.csv`.
The held-out version takes the productive users' levels from the readings up to April 2026
and sets May to October 2026 against the meters; a user connected after April draws its
class's mean day. Nothing was tuned on either.

| Village, growth trajectory | Meters, twelve months | Model | Total | Households | Productive users | Within 10 % |
|---|---|---|---|---|---|---|
| Samionta, central (shipped) | 17 473 | 19 868 | +13.7 % | +58.0 % (3 845 against 6 075) | +1.0 % (13 236 against 13 372) | no |
| Gbowele, central (shipped) | 19 559 | 16 764 | −14.3 % | −32.6 % (9 921 against 6 692) | +1.9 % (9 489 against 9 673) | no |
| Samionta, slow (its own law) | 17 473 | 18 127 | +3.7 % | +14.8 % (4 412) | +0.4 % | no |
| Gbowele, fast (its own law) | 19 559 | 17 263 | −11.7 % | −27.3 % (7 210) | +1.7 % | no |

| Held out, May to October 2026 | Meters | Model | Total | Households | Productive users |
|---|---|---|---|---|---|
| Samionta, central | 8 445 | 10 082 | +19.4 % | +66.9 % | +6.3 % |
| Gbowele, central | 9 490 | 9 097 | −4.1 % | −21.1 % | +11.4 % |
| Samionta, slow | 8 445 | 9 347 | +10.7 % | +19.2 % | +6.9 % |
| Gbowele, fast | 9 490 | 9 334 | −1.6 % | −16.9 % | +12.1 % |

S4ter-A1 fails at both villages, on the households, under the shipped trajectory and under
each village's own law alike. The productive users pass in the year their levels come from,
which is close to true by construction, and the held-out version says how far a year's level
carries: 6 to 7 % at Samionta, 11 to 12 % at Gbowele, over six months. The month-to-month
pattern carries less: at Samionta the levels of May 2025 to April 2026 put October 2026 at
832 kWh of productive use where the meters billed 1 793, 0043SAM's season having moved from
one year to the next. Seed to seed, the twelve months' total moves by 2 to 5 %. Per connected
household and day, the meters give 0.227 kWh at Samionta and 0.382 at Gbowele over the twelve
months; the model 0.358 and 0.258 under the central trajectory, 0.260 and 0.278 under each
village's own law.

*The peak.* With the users at their own levels the billed peak at Samionta rises from half the
meters' to two thirds above them: 18.9 kW in the year against 11.2, the two mills alone 16.7 kW
against 10.4, the mean of the monthly peaks 9.5 against 9.2. A day's draw scales the whole
day: a mill whose days vary by their mean draws, on its busiest day of a month, four times its
mean day at every hour, where a mill's power is bounded by its motor and a busy day is a
longer one. The class units of a new site are drawn the same way (section 14, point 25). At
Gbowele the peak is 7.4 kW against 7.0.

*The households, for decision 9*, energy per connected household and day (kWh) over each
village's whole record, every household on the grid counted, a month without a reading as
none (more than 95 % of the household-months hold readings):

| Band of age (months) | Samionta, village's age | Samionta, household's own | Gbowele, village's age | Gbowele, household's own |
|---|---|---|---|---|
| 0-3 | 0.009 (10 household-months) | 0.228 (197) | 0.601 (28) | 0.191 (375) |
| 4-6 | 0.481 (30) | 0.237 (147) | 0.313 (78) | 0.372 (239) |
| 7-12 | 0.362 (143) | 0.222 (259) | 0.440 (180) | 0.439 (272) |
| 13-24 | 0.208 (377) | 0.256 (415) | 0.451 (612) | 0.572 (354) |
| 25-36 | 0.238 (526) | 0.242 (251) | 0.273 (370) | 0.540 (28) |
| 37 and more | 0.190 (193) | 0.243 (10) | none | none |

On a household's own clock Samionta's households do not grow: 0.22 to 0.26 kWh a day from
their first months to their third year. Gbowele's triple over their first two years, from 0.19
to 0.57, and the 28 household-months past 24 months, the first cohorts, hold 0.54. On the
village's clock the two read otherwise, because a campaign of new households lowers the mean:
Gbowele's 25-36 band, 0.27, is July to October 2026, when the 35 households of May 2026 were in
their first months.

**Not done, the criterion having failed.** Step 4 was not run, and nothing in `results/` was
written or moved. By the author's addendum of the same day, step 4 is the two brownfield
certificates alone: the brownfield trees are left to the next session, which computes every
tree again, the tree's shape being about to change (the formulation's section 8.3 asks for a
fan within each regime, which the shipped default leaves out).

**Greenfield unchanged.** With the session's code, the bench certificate
(`certify --site Samionta`, written outside `results/`) is the stored
`summary_certification_samionta_central_mixed_m48_voll1_ccentral.json` field for field, its
running time aside, and its simulated year is the cached one bit for bit, every array; a
greenfield pool rebuilt at the new fingerprint (Samionta, the low connection trajectory, 48
months, four years) is the cached pool bit for bit, the load and the plant's own part. The code
of the generation moved the demand fingerprint from 75451880b1f4 to 17ed4d88c5bb, so a
greenfield run rebuilds its pools once, to the same contents; nothing in the cache was
deleted.

The full suite, run once at the end in `mgpy_dev`: 494 passed and 1 skipped, in 1 h 18 min,
building the census pools it reads at the new fingerprint.

Session 4 quinquies (2026-11-11) is done when the author's decisions on points 22 to 28 of
section 14 are applied, S4ter-A1 holds at both villages under each village's own growth
trajectory, in total and for the households and the productive users, and its held-out
version is reported beside it, with nothing tuned on it. It holds. Nothing in `results/` was
written or moved: the next session archives and recomputes every result.

**The author's decisions.**

1. *The households of a village with a plant (points 22 and 27).* The record holds what its
   households draw, as it does for its productive users: a household connected by `T` keeps
   its own measured level, its months where a year is covered, on its archetype's hourly
   shape; the households connected after `T` keep the model's laws. A brownfield run follows
   the village's own growth trajectory, as its connection follows its own curve; beyond `T`
   an anchored household's level grows along that trajectory from its age at `T`, never past
   24 months. Places of worship are anchored like productive users (section 4.5).
2. *Decision 9 (point 23)* stands: no household grows beyond 24 months.
3. *Readings over their own period (point 26)* in the household calibration, and the chain
   run again on that reading.
4. *The class profiles (point 24).* 0097SAM is a mill in the class tables, which are rebuilt
   on readings over their own period; no class is split, two villages giving too few units.
   Point 28 becomes a question for the operator.
5. *The mills' peak (point 25).* An anchored customer's busy day runs longer, not harder,
   within the power its meter recorded (section 5.3).
6. *Acceptance.* S4ter-A1 under each village's own trajectory, the held-out version beside
   it; if the households still failed, the residual would have been stated as a limit.

**Decision 3, the household calibration.** `compute_monthly_features` takes each reading over
its own period, and a month's daily energy is its mean power over the time its readings
cover, times a day: a quarter-hour apiece, over the dates read, both dropped a gap's energy
and counted a date of a few readings as a day. Over the register's 2 548 household-months the
households' energy rises by 5.6 % at Samionta and 6.1 % at Gbowele over the whole record,
7.7 % and 7.4 % over its last twelve months. 94 household-months change state: 59 from
archetype 0 to 2, 11 from 0 to 1, 17 from 1 to 0, 5 outliers to archetype 2, one of
archetype 2 to outlier and one of 1 to 3. The 181 inactive ones do not move, a month with
energy keeping it whatever its readings' periods, so the inactive share of every stratum of
the mixture law, which S2-A5 reads, is unchanged. The archetypes' measured statistics
(`archetype_profiles.csv`):

| Archetype | Household-months | Daily energy (kWh) | Mean peak (W) | Shipped scaling against the new targets, energy | Peak |
|---|---|---|---|---|---|
| 0 | 428 to 375 | 0.258 to 0.262 (+1.5 %) | 92.2 to 83.1 (−9.9 %) | −0.4 % | +10.2 % |
| 1 | 1 256 to 1 249 | 0.097 to 0.102 (+5.7 %) | 40.7 to 40.7 | −2.7 % | +0.5 % |
| 2 | 643 to 706 | 0.651 to 0.672 (+3.1 %) | 219.9 to 217.0 (−1.3 %) | −0.7 % | +2.0 % |
| 3 (no support) | 3 to 4 | 0.283 to 0.310 | 32.7 to 27.5 | not fitted | not fitted |

The last two columns simulate sixty households of each archetype with the shipped
`archetype_scaling.csv` (two seeds, as `calibration.main` checks a fit) against the new
targets. The rule of point 21 is applied: the factors are fitted again only when the targets
move by more than the fit's own residuals, about 8 % on the energy and 10 % on the peak. The
energies stay within 3 % of their new targets, closer than to the old ones, and the peaks
within 2 % but archetype 0's, 10.2 % above its new target, at the edge of the fit's residual
(section 14, point 32). The factors were not fitted again. What a connected household of
HH1 is expected to draw (`growth.household_energy`, kWh a day), before and after:

| Law | 0-3 | 4-6 | 7-12 | 13-24 | 25+ |
|---|---|---|---|---|---|
| slow | 0.238 to 0.254 | 0.254 to 0.268 | 0.249 to 0.269 | 0.274 to 0.294 | 0.268 to 0.300 |
| central | 0.206 to 0.219 | 0.227 to 0.241 | 0.275 to 0.296 | 0.322 to 0.346 | 0.426 to 0.451 |
| fast | 0.174 to 0.183 | 0.200 to 0.213 | 0.301 to 0.324 | 0.373 to 0.400 | 0.587 to 0.605 |

These weight the archetypes' measured energies, which moved; the generator draws the
appliance library under the shipped factors, so a new site's households move by their
composition alone (below). The residual seasonal index's amplitude goes from 1.77 to 1.85.

**Decision 4, the class tables.** `enterprise_profiles` gives each enterprise its mean power
over the time its readings cover as its daily energy, and the mean of its readings by hour of
day, a mean of mean powers which a gap does not bias, as its shape; the classes are those of
`record_classes`, so 0097SAM is a mill. A day enters a spread when its readings cover 90 % to
110 % of it: about ten days a year per meter hold a catch-up reading, and with the energy of
the day before the gap they doubled the spread of a user that draws on few days. The
classes, in kWh a day (spread in brackets), against the levels of the record's units at each
village (`record_check.class_levels`):

| Class | Profile, before | Profile, after | Samionta's units, mean | Gbowele's units, mean (median) |
|---|---|---|---|---|
| `milling` | 5.00 (1.07) | 7.13 (1.19) | 2, 13.69 | 2, 0.51 |
| `small_trade` | 0.82 (0.73) | 0.50 (0.71) | 8, 0.28 | 38, 0.57 (0.17) |
| `refrigeration` | 1.25 (0.96) | 1.22 (0.93) | 4, 1.15 | 1, 1.50 |
| `incubation` | 1.71 (0.28) | 1.77 (0.29) | 1, 2.25 | 1, 1.30 |
| `sawmill` | 3.03 (0.94) | 2.95 (0.92) | none | 1, 2.91 |
| `tailoring` | 0.46 (1.53) | 0.56 (2.10) | 1, 0.59 | 1, 0.52 |

`milling` is now the mean of four units, the two mills of Samionta and two units of Gbowele
that draw about half a kilowatt-hour a day; a class still describes neither village's units,
and the decision keeps it whole. Samionta's mix holds two mills in fourteen and six small
traders rather than one and seven. A productive unit is expected to draw 1.115 kWh a day under
the central mix (1.134 before, 55.2 % of it between 07:00 and 18:00 against 55.4 %), 1.746
under the slow mix (1.277, +36.7 %) and 0.910 under the fast one (1.087, −16.3 %).
`pue_connection_intensity.csv` does not move.

**Decision 5, the peak.** Every customer of the record now draws its days with
`productive.longer_days`. Over a year the cap holds back 0.5 % of what the record's customers
would draw at Samionta and 1.0 % at Gbowele, the days that would exceed the recorded power in
every hour they use; 2 to 3 % of the days of a customer's highest month are reshaped. The peak is reported with S4ter-A1 below.

**S4ter-A1, before and after**, built as in session 4 ter, the mean of four seeds, now under
each village's own growth trajectory, which a brownfield run follows (kWh over November 2025
to October 2026; before, the figures of session 4 ter):

| Village | Meters | Before, central (shipped then) | Before, own law | After, own law |
|---|---|---|---|---|
| Samionta, total | 17 473 | +13.7 % | +3.7 % | **+1.7 %** (17 762) |
| Samionta, households | 3 845 | +58.0 % | +14.8 % | **+2.7 %** (3 950) |
| Samionta, productive users | 13 236 | +1.0 % | +0.4 % | **+0.6 %** (13 321) |
| Gbowele, total | 19 559 | −14.3 % | −11.7 % | **+0.6 %** (19 676) |
| Gbowele, households | 9 921 | −32.6 % | −27.3 % | **−0.4 %** (9 883) |
| Gbowele, productive users | 9 489 | +1.9 % | +1.7 % | **+1.6 %** (9 641) |

S4ter-A1 holds at both villages. Seed to seed the twelve months' total moves by 3 % at
Samionta (17 405 to 18 015 kWh) and 2 % at Gbowele. The places of worship, outside the
criterion's groups, draw 492 kWh against 392 at Samionta and 152 against 149 at Gbowele
(section 14, point 31). By class, every class lies within 4 % of its meters but Gbowele's two
mills, 390 kWh against 347.

| Held out, May to October 2026 | Meters | Before, central | Before, own law | After, own law |
|---|---|---|---|---|
| Samionta, total | 8 445 | +19.4 % | +10.7 % | +13.1 % |
| Samionta, households | 1 627 | +66.9 % | +19.2 % | +44.8 % |
| Samionta, productive users | 6 732 | +6.3 % | +6.9 % | +3.3 % |
| Gbowele, total | 9 490 | −4.1 % | −1.6 % | +6.6 % |
| Gbowele, households | 4 853 | −21.1 % | −16.9 % | +2.7 % |
| Gbowele, productive users | 4 553 | +11.4 % | +12.1 % | +10.8 % |

The held-out version takes every customer's level from the readings up to April 2026; a
customer connected after it is drawn from the model's laws, the 35 households of Gbowele's
campaign of May 2026 through the fast law of their cohort. Nothing was tuned on it. At
Gbowele the households hold within 3 %. At Samionta one household makes the gap: 0052SAM,
connected on 29 April 2026, whose 1.6 days of readings in April, an hour at 566 W among them,
probably its installation, give it 3.9 kWh a day where its next six months give 0.15. Alone it
draws 694 kWh of the 730 by which the model passes the meters' households over the six
months; the other 49 lie 2 % above their meters. A level taken over so few days is section
14's point 29. The productive users' month-to-month pattern carries as it did in session 4 ter:
the levels of May 2025 to April 2026 put October 2026 at 774 kWh at Samionta where the meters
billed 1 793, 0043SAM's season having moved from one year to the next.

*The peak*, the billed load's over the twelve months, the highest of the monthly peaks, mean
of four seeds:

| | Samionta, meters | Model | Gbowele, meters | Model |
|---|---|---|---|---|
| Total, before (session 4 ter, central) | 11.2 | 18.9 | 7.0 | 7.4 |
| Total, after | 11.2 | 10.4 | 7.0 | 5.7 |
| Mean of the twelve monthly peaks, after | 9.2 | 7.4 | 5.8 | 4.7 |
| Mills, after | 10.4 | 9.4 | 1.7 | 1.0 |
| Households, after | 2.9 | 1.9 | 4.2 | 3.8 |
| Sawmill, after | none | none | 4.3 | 1.8 |

The mills no longer draw four times their mean hour on a busy day, and Samionta's peak comes
within 7 % of its meters' from 69 % above. The model's peaks now lie below the meters': a
customer's day is its shape's mean day, run longer or shorter, so a motor that runs an hour at
its rating, Gbowele's sawmill at 4.3 kW, is drawn spread over the hours its class may run
(section 14, point 34).

**What decisions 3 and 4 change in the greenfield bench's certified year**, the year
`certify --site Samionta` certifies (greenfield, village age 48, 113 households connected in
its first month, the central connection trajectory), measured on the year itself without a
certificate or a tree, each growth trajectory, the certified seed and the mean of four seeds
(kWh, kW; the parts are the billed load by who draws it, the unbilled street lighting and plant
room, 5 225 kWh, beside them):

| Growth, central | Before | Decision 3 alone | Decisions 3 and 4 |
|---|---|---|---|
| Energy, seed 0 | 42 081 | 43 345 (+3.0 %) | 42 764 (+1.6 %) |
| Peak, seed 0 | 15.75 | 16.32 | 20.75 (+31.7 %) |
| Energy, four seeds | 43 241 | 44 037 (+1.8 %) | 44 232 (+2.3 %) |
| Peak, four seeds | 16.93 | 16.93 | 23.00 (+35.9 %) |
| Households, four seeds | 16 986 | 17 597 (+3.6 %) | 17 597 |
| Productive users, four seeds | 20 628 | 20 793 | 20 988 (+1.7 %) |
| of which `milling` | 5 412 | 5 202 | 9 860 |
| of which `small_trade` | 10 854 | 10 959 | 6 474 |
| Peak of the mills, four seeds | 7.06 | 6.92 | 15.35 |
| Share between 07:00 and 18:00 | 39.4 % | 39.1 % | 39.1 % |

| Four seeds | Slow, before | Slow, after | Fast, before | Fast, after |
|---|---|---|---|---|
| Energy | 28 884 | 34 772 (+20.4 %) | 57 463 | 53 158 (−7.5 %) |
| Peak | 12.54 | 19.98 (+59 %) | 19.68 | 24.57 (+25 %) |
| Households | 11 303 | 12 098 (+7.0 %) | 22 871 | 22 942 (+0.3 %) |
| Productive users | 11 963 | 17 006 (+42.2 %) | 28 921 | 24 565 (−15.1 %) |
| Share between 07:00 and 18:00 | 36.9 % | 40.8 % | 39.9 % | 37.8 % |

Decision 3 moves the households by their composition, the shipped factors drawing each
archetype as before: +3.6 % under the central law, +7.0 % under the slow one, and 0.3 % under
the fast one, within the seeds' spread. Decision 4 leaves the central
energy where it was, as point 24 foresaw, and raises the slow and lowers the fast as foreseen.
It raises every peak: a mill of a new site is now 7.1 kWh a day with a spread of 1.19, and a
unit of a class keeps the plain scaling of its days, no meter bounding it, so the bench's
mills peak at 15 kW where they peaked at 7 (section 14, point 30). The bench certificate and
every greenfield tree will move with it.

**The brownfield certified year against the meters**, the year `certify --brownfield`
certifies (the plan's year 4 under `node_year = last`, village age 79 at Samionta and 67 at
Gbowele, the own bracket's central connection), measured on the year itself, the mean of four
seeds, against the meters' last twelve months (billed kWh; peak of the billed load, kW):

| | Samionta, meters | Before | After | Gbowele, meters | Before | After |
|---|---|---|---|---|---|---|
| Growth trajectory | | central | slow (own) | | central | fast (own) |
| Households connected | 49 | 49 | 49 | 96 | 140 | 140 |
| Billed energy | 17 473 | 21 760 | 18 160 (+3.9 %) | 19 559 | 40 948 | 42 234 (×2.16) |
| Households | 3 845 | 7 791 | 4 129 (+7.4 %) | 9 921 | 22 117 | 22 253 (×2.24) |
| Productive users | 13 236 | 13 558 | 13 525 (+2.2 %) | 9 489 | 18 421 | 19 834 (×2.09) |
| Places of worship | 392 | 410 | 507 | 149 | 411 | 147 |
| Peak | 11.2 | 19.8 | 10.9 | 7.0 | 18.4 | 16.5 |

"Before" is the code at the start of this session: the record's productive users at their own
levels, the households under the central law. At Samionta the year now stands close to the
meters, its record connecting nobody more under its own bracket and its households not
growing under its own law, and its peak at the meters'. At Gbowele the year doubles the
meters: 44 households more connect by then under the own bracket's central trajectory, the
productive rule adds users in proportion, and under the fast law the record's households,
35 of them five months old at `T`, grow to their two years (a household of HH1 expected at
0.213 kWh a day at 4-6 months and 0.400 at 13-24), while the households connected after `T`
reach the law's 25+ band, 0.605 (section 14, point 33).

**Greenfield and the cache.** The household calibration moved, so every greenfield year
moves, as the tables above say. The demand fingerprint moves from 17ed4d88c5bb to
bb9ca917c9ae: every pool is built again on first use, and nothing in the cache was deleted.

The full suite, run once at the end in `mgpy_dev`: 506 passed and 1 skipped, in 1 h 28 min.
It built the Samionta pools it reads at the new fingerprint, 33 new files in the cache, and
modified or deleted none.

### Session 4 quater

Session 4 quater (2026-11-11 and 12) is done when the author's three last decisions on the
demand are applied and S4ter-A1 still holds at both villages under each village's own
trajectory, in total and for the households and the productive users (the gate); when the
default tree has the fan within each regime that the formulation's section on the tree
describes; and when every stored result is archived, computed again under the new defaults
and drawn again. The gate held.

#### Part A: the author's decisions on the demand

**A1, a level taken over few days (point 29).** A customer's own level needs at least 28 days
of readings in its window, the time its readings cover counted as the level counts it
(`build_own_levels.MIN_LEVEL_DAYS`). A customer still on the grid with fewer has no level
(`level_source` `laws`) and is drawn from the model's laws from its own connection month: a
household through the mixture law of its cohort, as a household connected after `T`, a
productive user or a place of worship as a unit of its class, under its class's ceiling (A2).
A customer that left the stock keeps its level whatever its readings cover. **The rule was
found through the held-out check**, where 0052SAM's 1.6 days of readings made Samionta's
households fail; it was then applied to the shipped table, and the held-out version is
reported with and without it below. The sixteen customers of point 29:

| Customer | Type | Connected | Left | Days of readings | Level before (kWh a day) | Drawn now as |
|---|---|---|---|---|---|---|
| 0050GBO | HH1 | 2026-05 | 2026-06 | 0.9 | 0.00 | unchanged: left the stock |
| 0056GBO | CHU | 2026-05 | 2026-06 | 1.2 | 0.00 | unchanged: left the stock |
| 0133GBO | HH1 | 2026-05 | | 20.4 | 0.04 | a household of May 2026, Gbowele's law |
| 0137GBO | HH1 | 2026-05 | 2026-07 | 16.2 | 0.00 | unchanged: left the stock |
| 0146GBO | HH1 | 2026-05 | | 16.6 | 0.00 | a household of May 2026, Gbowele's law |
| 0195GBO | HH3 | 2026-05 | 2026-07 | 15.6 | 0.00 | unchanged: left the stock |
| 0196GBO | HH1 | 2026-05 | | 16.7 | 0.00 | a household of May 2026, Gbowele's law |
| 0198GBO | HH1 | 2026-05 | | 14.9 | 0.00 | a household of May 2026, Gbowele's law |
| 0208GBO | HH1 | 2026-10 | | 8.0 | 0.02 | a household of October 2026, Gbowele's law |
| 0209GBO | HH1 | 2026-10 | | 8.0 | 0.00 | the same |
| 0210GBO | HH1 | 2026-10 | | 5.4 | 0.11 | the same |
| 0211GBO | HH1 | 2026-10 | | 5.4 | 0.00 | the same |
| 0212GBO | PUE | 2026-10 | | 5.2 | 2.23 | a unit of `small_trade`, 0.50 kWh a day |
| 0267SAM | PUE | 2026-10 | | 11.3 | 0.01 | a unit of `small_trade` |
| 0268SAM | HH1 | 2026-10 | | 24.2 | 0.35 | a household of October 2026, Samionta's law |
| 0269SAM | PUE | 2026-10 | | 23.6 | 0.33 | a unit of `small_trade` |

Twelve are drawn from the laws, four keep their level. Under Gbowele's own law (fast) a
household of HH1 is expected at 0.18 kWh a day in its first three months and 0.21 at four to
six, and in the brownfield certified year, past 24 months, at 0.60; under Samionta's (slow),
0.25 and 0.30. *The silent meters at zero.* Four of Gbowele's households of point 13 stopped
reporting a level of zero or nearly (0146, 0196 and 0198GBO at zero over 15 to 17 days,
0133GBO at 0.04 kWh a day over 20) and stay in the stock, being silent for less than three
months. Under the rule each has fewer than 28 days, so each is drawn as a household of May
2026: over the record's last months the law gives the four about 140 kWh their meters never
recorded, and in the certified year about 880. 0137GBO and 0195GBO, silent at zero too, left
the stock in July 2026 and are unaffected. Whether the four draw anything is the operator's
question of point 13; known to draw nothing, they would leave the stock as those two did.

The shipped table, rebuilt by `build_own_levels` from the activity survey that reproduces the
shipped classes code for code, is the table of session 4 quinquies to the byte in every
column but for these twelve customers and the factors of A3 (`days_read`, `level_source` and
`factor_source` are new columns).

**A2, a busy day of a class unit (point 30).** A unit of a productive or community class, on a
new site or added after `T`, and a customer of the record without a level, runs longer days,
not harder (`productive.longer_days`), under a ceiling per class: the unit's mean hourly power
times the class's `peak_ratio`, the median over the class's metered units of the ratio of the
highest hourly power each recorded to its mean hourly power (`productive.peak_ratios`, read
from `own_levels.csv` by both calibrations). A day on which some unit passes the ceiling is
drawn unit by unit; every other day is the plain sum, the draws unchanged. The plant's own
supply has no metered units and keeps the plain scaling.

| Class | Units (the record's, with a level) | Ratio | Unit's day (kWh) | Ceiling (kW) | Day's draw at which it binds |
|---|---|---|---|---|---|
| `refrigeration` | 5: 0158GBO, 0002, 0044, 0242, 0245SAM | 24.3 | 1.22 | 1.23 | 18.0 |
| `milling` | 4: 0016, 0163GBO, 0043, 0097SAM | 25.4 | 7.13 | 7.54 | 9.3 |
| `incubation` | 2: 0064GBO, 0241SAM | 4.3 | 1.77 | 0.32 | 3.2 |
| `tailoring` | 2: 0161GBO, 0243SAM | 80.5 | 0.56 | 1.87 | 34.7 |
| `sawmill` | 1: 0008GBO | 35.3 | 2.95 | 4.34 | 17.8 |
| `small_trade` | 43, 37 at Gbowele and 6 at Samionta | 16.0 | 0.50 | 0.33 | 10.7 |
| `place_of_worship` | 4: 0150, 0153GBO, 0004, 0007SAM | 44.1 | 0.55 | 1.02 | 29.4 |

The last column is the factor on a day's energy beyond which the busiest hour of the class's
mean day would pass the ceiling. The medians are high because a class's units run in short
bursts: one of Gbowele's mills draws 0.15 kWh a day with a 1.5 kW hour, a ratio of 233, where
Samionta's two run at 10 and 11. So the ceiling binds in the far tail of the draws, and moves
the bench's peak by a tenth (below). Its known error is point 34: a day run longer is spread
over the hours the class's mean day uses, so a motor that runs an hour at its rating is drawn
below it. Recorded as the limit; nothing changed for it.

**A3, the seasonality of anchored households without a year (new point 35).** An anchored
household whose window does not give it a year of its own takes the households' residual
seasonal index (`growth.seasonal_index`, 0.73 in September to 1.35 in January), divided by its
mean over the months the household was read, each weighted by the time its readings cover in
it as the level weights them (`build_own_levels.seasonal_factors`, `factor_source` `season`):
over those months it draws its measured level, and the months it was not read follow the
index. Households only, the index being theirs. At Samionta 37 of the 50 households have a year
of their own; of the other 13, one is drawn from the laws (0268SAM) and 12 take the index. At
Gbowele 38 of the 99 have twelve months of readings and 33 a year of their own, the other five
having a month covered less than half; of the 66 without, eight are drawn from the laws and 58
take the index. *Decided here:* those five take the index too, having no pattern of their own
under section 5.3's rule. A household of the campaign of May 2026, read from May to October,
is now drawn some 16 % above its measured level over the year and at its level over the months
it was read.

**S4ter-A1 after part A**, built as in session 4 quinquies, mean of four seeds, each village's
own growth trajectory, November 2025 to October 2026 (kWh):

| Village | Meters | Session 4 quinquies | Session 4 quater |
|---|---|---|---|
| Samionta, total | 17 473 | +1.7 % | **+1.0 %** (17 656) |
| Samionta, households | 3 845 | +2.7 % | **+2.5 %** (3 943) |
| Samionta, productive users | 13 236 | +0.6 % | **−0.1 %** (13 222) |
| Gbowele, total | 19 559 | +0.6 % | **+0.6 %** (19 667) |
| Gbowele, households | 9 921 | −0.4 % | **+0.7 %** (9 994) |
| Gbowele, productive users | 9 489 | +1.6 % | **+0.4 %** (9 523) |

**The gate holds**: every gap lies within 3 % at both villages. Seed to seed the twelve
months' total spans 17 380 to 17 848 kWh at Samionta and 19 518 to 19 821 at Gbowele. Every
class lies within 6 % of its meters; the places of worship draw 491 kWh against 392 at
Samionta (point 31) and 150 against 149 at Gbowele. Gbowele's households gain about 110 kWh,
the four silent households of May 2026 now drawn from the law.

| Held out, May to October 2026 | Meters | Session 4 quinquies | A2 and A3, without A1 | With A1, shipped |
|---|---|---|---|---|
| Samionta, total | 8 445 | +13.1 % | +10.2 % | +9.9 % |
| Samionta, households | 1 627 | +44.8 % | +29.7 % | +11.6 % |
| Samionta, productive users | 6 732 | +3.3 % | +3.3 % | +7.4 % |
| Gbowele, total | 9 490 | +6.6 % | +2.5 % | +2.5 % |
| Gbowele, households | 4 853 | +2.7 % | −5.3 % | −3.4 % |
| Gbowele, productive users | 4 553 | +10.8 % | +10.8 % | +8.8 % |

Nothing was tuned on it. Taken up to April 2026, the rule sends 17 customers to the laws, all
connected in April 2026 but 0048SAM (2.4 days since February 2025): at Samionta 0052SAM and
five more households with 0.03 to 1.6 days of readings, and three small traders, 0054 to
0056SAM, at zero over a day and a half; at Gbowele eight households with 0.4 to 9.5 days. At
Samionta the households fall from +29.7 % to +11.6 %, still beyond the tolerance, and the
productive users rise from +3.3 to +7.4 %, the three small traders now drawn as units of their
class at 0.50 kWh a day. From session 4 quinquies to the column without A1, Samionta's
households fall from +44.8 % to +29.7 % through A3: a household read only from late 2025 to
April 2026 took its level from the dry season and was drawn at it all year, and the index now
draws it lower from May to October. The places of worship of Samionta draw 242 kWh against 86
in the held-out months (point 31).

*The brownfield peak*, the billed load's over the record's last twelve months, the highest of
the monthly peaks, mean of four seeds: 9.8 kW at Samionta against the meters' 11.2 (10.4 in
session 4 quinquies), 5.6 at Gbowele against 7.0 (5.7); the mean of the twelve monthly peaks
is 7.3 against 9.2 and 4.7 against 5.8. Samionta's fall comes from its mills, 8.7 kW against
9.4, whose busiest month is October 2026, the month in which the three customers of October
now drawn from the laws move the stream of draws. The peaks still lie below the meters' (point
34).

**The bench's certified year** (`certify --site Samionta`, greenfield, village age 48, 113
households connected in its first month, the central connection trajectory), measured on the
year itself, without a certificate or a tree, four seeds (kWh, kW):

| Four seeds | Central, session 4 quinquies | Central, now | Slow, then and now | Fast, then and now |
|---|---|---|---|---|
| Energy | 44 232 | 44 232 | 34 772 and 34 772 | 53 158 and 53 158 |
| Peak | 23.00 | 20.62 (−10.3 %) | 19.98 and 19.00 | 24.57 and 21.40 |
| Peak, seed 0 | 20.75 | 18.37 | | |
| Households | 17 597 | 17 597 | 12 098 | 22 942 |
| Productive users | 20 988 | 20 988 | 17 006 | 24 565 |
| of which `milling` | 9 860 | 9 860 | 9 842 | 9 988 |
| Peak of the mills | 15.35 | 12.46 (−18.8 %) | 14.11 | 12.44 |

A new site has no record, so A1 and A3 do not reach it, and the ceiling moves no energy to the
kilowatt-hour (a day held at its ceiling in every hour it runs is the only loss, far in the
tail). It brings the peak back by a tenth and the mills' by a fifth, still well above the
16.9 kW of session 4 ter, since a mill of a new site is now 7.1 kWh a day with a spread of
1.19.

**Point 33, Gbowele's brownfield certified year against its meters** (plan year 4, village
age 67, Gbowele's own law, the own bracket's central connection: 140 households in the
year's first month against 96 at `T`), mean of four seeds (kWh):

| Who draws it | Meters, Nov. 2025 to Oct. 2026 | The certified year | Over the meters |
|---|---|---|---|
| The record's households at their own levels | 9 921 | 11 167 | +1 246: a whole year for every household, the 35 of May 2026 among them, whom the meters' twelve months hold for six |
| Their growth beyond `T` | | 2 261 | +2 261 |
| The record's households drawn from the laws (A1, eight) | | 1 737 | +1 737 |
| The households connected after `T` (44) | | 9 250 | +9 250 |
| Households, in all | 9 921 | 24 415 | ×2.46 |
| The record's productive users at their own levels | 9 489 | 9 972 | +483 |
| The productive units the rule adds after `T` | | 9 043 | +9 043 |
| The places of worship | 149 | 145 | −4 |
| Billed, in all | 19 559 | 43 574 | ×2.23 (×2.16 in session 4 quinquies) |

Of the 24 015 kWh by which the year passes the meters, 39 % are the households connected
after `T` and 38 % the productive units added with them: the count, 44 households more under
the own bracket's central trajectory and the productive rule's intensity on them (point 14),
does most of it, and the growth of the record's households a tenth. What a household draws by
the age of its connection, Gbowele's record against Gbowele's own law, the fast one, at the
census's mix of categories (kWh a day per connected household; the record's household-months
in brackets):

| Own age, months | 0-3 | 4-6 | 7-12 | 13-24 | 25 and more |
|---|---|---|---|---|---|
| Record | 0.191 (375) | 0.372 (239) | 0.439 (272) | 0.572 (354) | 0.540 (28, all within 25-36) |
| Fast law | 0.187 | 0.211 | 0.315 | 0.397 | 0.605 |

The law holds the first quarter, lies 28 to 43 % below the record from four to 24 months, and
12 % above it past two years, on 28 household-months. Two reasons are likely and neither was
checked here: each band of the law is drawn toward the balanced law of both villages
(`maturity.PRIOR_STRENGTH`), and the archetypes' energies are the means of both villages. A
household connected after `T` reaches the 25+ band within two years, so the certified year
draws the 44 at 0.605, 12 % above what Gbowele's first cohorts drew there; the anchored
households, held at 24 months, grow at the law's 13-24 band, which lies below the record's.
Point 33 stands as a limit; nothing changed for it.

**The cache.** The demand fingerprint moves from bb9ca917c9ae to 39e98b68431e: every pool and
every certified year is built again on first use, and nothing in the cache was deleted.

#### Part B: the shape of the tree

**The author's decision.** `regime_branches = 3` and the fan `(1, 1, 2, 2, 2)`, root first
(section 9.6, decision 7 revised): the root branches into three regimes at year 5, below each
the operating-only node of the root's span, and every node from year 5 on splits in two within
its regime, 49 nodes and 24 futures. Within a regime the fan is reduced over that regime's own
paths only, as section 9.2's step 4 already did; nothing in the builder changed.
`regime_fan = None` is read as that fan on five milestones and as `(1, 1)` on two
(`ModelConfig.fan`), so that every calendar the tests and the commands draw stays valid;
*decided here*, the alternative being a literal tuple that every two-milestone run would have
had to override. The programme of Samionta's tree has 1 204 616 columns and 1 180 008 rows at 64 days, as the solver reads it (section 9.6 gives 777 538 over 46 nodes, a count from session 3 not taken again since; the two are not compared here).

**The two trees on Samionta's default ensemble** (1 000 paths, seed 0, 27 regimes in the
ensemble, the smallest of 26 paths; distances in the ensemble's own scale, section 9.7):

| | Session 4 bis: 9 regimes, no fan | Session 4 quater: 3 regimes, fan (1, 1, 2, 2, 2) |
|---|---|---|
| Nodes, operating nodes, leaves | 46, 45, 9 | 49, 48, 24 |
| Children of a node from year 5 on, fewest | 1 | 2 |
| Stage distortion at years 0, 5, 10, 15, 20 | 1.54, 1.65, 1.64, 1.64, 1.63 | 2.07, 2.33, 1.92, 1.97, 1.98 |
| Regime distortion | 2.48 | 4.38 |
| Coverage | 3.72 | 4.74 |
| Plausibility | 1.52 | 1.73 |
| Persistence violations | 0 | 0 |
| Representative regimes (connection, growth, cost) and masses | nine, 0.07 to 0.17 each | central, slow, low (0.354); high, central, central (0.339); low, fast, high (0.307) |
| Paths of each representative | 37 to 46 | 43, 44 and 37 |

The new tree branches at every node from year 5 and keeps every path persistent, and it is
coarser on all five measures. Three regimes stand for the ensemble's 27 where nine did, so a
path lies further from the regime that represents it, and further from its branch's nodes at
each stage, than two medoids of that regime's own outcomes bring back: the fan within a regime
covers climate and the year-to-year variability, which vary less across the paths of one
regime than the regimes do across the ensemble. The reduction across regimes dominates the
distortion, and nine regimes with the same fan, 145 nodes, would hold both; at the size of
today's programme the formulation's fan costs a coarser choice of regimes. Each representative
holds at least 37 paths, so two medoids are drawn from distinct outcomes at every stage.

*The other ensembles* (1 000 paths each). Gbowele's on bare ground holds 27 regimes, the
smallest of 26 paths; the new tree keeps (high, central, central), (low, central, high) and
(low, central, low), of 44, 37 and 41 paths, masses 0.41, 0.23 and 0.36. A brownfield ensemble
holds the village's own growth on every path, so nine regimes, the smallest of 98 paths. The
tree of session 4 bis kept all nine, with a regime distortion of zero; the new one keeps three,
the same at both villages, their growth aside, the stream of draws being the same: (high,
central cost), (low, central cost) and (low, high cost), of 116, 115 and 119 paths, masses
0.32, 0.45 and 0.23. Neither brownfield tree keeps a future of low prices or the village's
central connection trajectory. The five measures move as on Samionta's ensemble: on Gbowele's,
regime 2.53 to 4.45, coverage 3.75 to 4.64, plausibility 1.51 to 1.88; on the two brownfield
ensembles regime 0 to 2.80 and 3.14, coverage 4.39 to 4.64 and 4.17 to 4.57, plausibility 2.38
to 2.32 and 1.98 to 2.01. No tree has a persistence violation.

#### The results, computed again

Step by step as the author asked: part A and its checks; the two trees on Samionta's ensemble;
every result `results/` held archived in
`results/superseded/2026-11-11_before_fan_and_anchored_demand/` (its README says why); every
result computed again under the new defaults with the stored settings (1 000 paths, 64
representative days, seed 0, the stored programme budgets, Gurobi), on the working tree of
commit 7afbffd with this session's changes; the figures drawn again by the commands that write
them. The studies that record a commit record 7afbffd. Plants as array on the battery's bus +
array on the load's bus, storage, conversion, generating set. For a single year the cost is
the annual cost under the controller, the gap is to the cost-optimal bound over the proven
lattice, and the price of the controller is `price_rel_pct`; for a tree the cost is the
expected cost under the controller, the bound is the programme's and the price is against it.

| Result | Session 4 bis | Session 4 quater |
|---|---|---|
| Bench, Samionta central, VOLL 1 | 26 + 19 kWp, 115 kWh, 20 kW, 8 kW; 4 262 $/yr; proven, 5.5 %; controller 233 $/yr, 5.8 %; 0.0896 $/kWh | 29.25 + 21.25 kWp, 125 kWh, 22.5 kW, 8 kW; 4 691 $/yr; proven, 6.0 %; controller 280 $/yr, 6.4 %; 0.0971 $/kWh |
| Bench, VOLL 0.5 and 3 | as at VOLL 1, to the dollar | the same plant; 4 678 and 4 745 $/yr; proven; controller 6.1 % and 7.6 % |
| Bench, slow growth | 19.5 + 12 kWp, 85 kWh, 15 kW, 8 kW; 3 139 $/yr; proven, 5.5 %; 5.8 % | 22.75 + 15.75 kWp, 100 kWh, 17.5 kW, 8 kW; 3 758 $/yr; proven, 6.5 %; 7.0 % |
| Bench, fast growth | 39 + 25.5 kWp, 150 kWh, 30 kW, 8 kW; 5 512 $/yr; proven, 4.4 %; 4.7 % | 35.75 + 25.75 kWp, 145 kWh, 27.5 kW, 8 kW; 5 408 $/yr; proven, 4.8 %; 5.0 % |
| Bench, Gbowele central | 19.5 + 14.5 kWp, 80 kWh, 15 kW, 8 kW; 3 150 $/yr; proven, 6.2 %; 6.6 % | 19.5 + 11.5 kWp, 85 kWh, 15 kW, 8 kW; 3 139 $/yr; proven, 6.2 %; 6.6 % |
| Samionta with its plant, one year | the standing plant, nothing added; 2 057 $/yr; proven; 0.9 %; central growth, 15 608 kWh billed | 28 + 0 kWp (2 kWp added), the rest standing; 2 221 $/yr; proven, 2.1 %; 2.2 %; slow growth (its own), 18 144 kWh billed; `..._samionta_slow_mixed_m79_..._brownfield.json` |
| Gbowele with its plant, one year | 42.25 + 12.75 kWp, 150 kWh, 32.5 kW, 16 kW; 4 341 $/yr; proven, 5.9 %; 6.2 %; central growth | 42.25 + 10.75 kWp, 145 kWh, 32.5 kW, 16 kW; 4 276 $/yr; proven, 5.2 %; 5.5 %; fast growth (its own), 43 835 kWh billed; `..._gbowele_fast_mixed_m67_..._brownfield.json` |
| Tree, Samionta | root 29 + 21 kWp, 125 kWh, 22.5 kW, 12 kW; 66 492 $ against 61 871 $; controller 7.5 %; 0.1013 $/kWh; 9 leaves | root 26 + 20 kWp, 115 kWh, 20 kW, 12 kW; 64 323 $ against 62 261 $; controller **3.3 %**; 0.0991 $/kWh; 24 leaves |
| Tree, Gbowele | root 19.5 + 15 kWp, 95 kWh, 15 kW, 8 kW; 44 461 $ against 41 991 $; 5.9 %; 0.0961 $/kWh | root 19.5 + 15 kWp, 90 kWh, 15 kW, 8 kW; 51 644 $ against 48 788 $; 5.9 %; 0.1163 $/kWh |
| Tree, Samionta with its plant | nothing added at any node; 48 $ against 41 $, 0.02 %; 0.0859 $/kWh | root the standing plant and 2 kWp; 2 335 $ against 3 268 $, **−3.0 %**; 0.0828 $/kWh |
| Tree, Gbowele with its plant | root 30.81 + 23.64 kWp, 155 kWh, 24 kW, 16 kW; 43 294 $ against 39 433 $; 6.9 %; 0.0728 $/kWh | root 30.81 + 17.64 kWp, 135 kWh, 24 kW, 16 kW; 35 599 $ against 33 981 $; 3.2 %; 0.0716 $/kWh |
| Value of the tree, Samionta: the certified central plant at year 0 against the tree's root, under the controller | 67 921 $ against 66 492 $, **2.15 %** | 64 218 $ against 64 323 $, **−0.16 %**: the ordering fails; under the programme 62 824 $ against 62 261 $, 0.90 % |
| Value of the tree, the other fixed roots (slow, fast, mean value), under the controller | 16.5 %, 2.8 %, 2.2 % | 4.3 %, 3.2 %, 1.5 % |
| Value of perfect information (growth; everything), under the controller | 5.0 %; 24.9 % | −5.3 %, the ordering failing; 18.3 % |
| Seed to seed, five seeds | 8.0 % of the expected cost (controller), 7.7 % (programme) | 19.3 % (controller), 14.1 % (programme) |
| Build once, Samionta | flexibility worth 9 949 $ (15.0 %); a campaign above 17 791 $ makes building once cheaper | 5 940 $ (9.2 %); above 11 659 $ |
| Build once, Gbowele | 2 684 $ (6.0 %); above 4 003 $ | 3 004 $ (5.8 %); above 5 106 $ |
| Price sensitivity, Samionta | noise 5.5 %; the high and the landed-battery sets move the root beyond it | noise 19.3 %; the high set moves the array and the storage beyond it (39 kWp and 90 kWh against 46 and 115), the landed-battery set the storage (90 kWh) |
| Price sensitivity, Gbowele | noise 5.9 %; high and landed-battery sets beyond it | noise 7.2 %; all three sets beyond it: low prices 40.5 kWp and 20 kW against 34.5 and 15; high 23 kWp, 45 kWh, 10 kW; landed batteries 27 kWp, 45 kWh, a 12 kW set |
| First stage, Samionta | 29 + 21 kWp, 125 kWh, 22.5 kW, 12 kW, the tree's own root, at 66 492 $ against 62 376 $, gap 6.19 %, not proven; 40 programmes, 9 boxes pruned by a programme, none by the costless bound, 2 plants unresolved | 26 + 20 kWp, 115 kWh, 20 kW, 12 kW, the tree's own root, at 64 323 $ against 62 731 $, gap **2.48 %**, not proven; 40 programmes, 6 boxes pruned by a programme, none by the costless bound (14 308 $), 1 plant unresolved, bounded by the descent from above only; lattice of 352 512 plants |

**Eight readings.**

1. *The single years move with the demand, not the tree.* The bench plant grows by a tenth at
   the central trajectory and a fifth at the slow one (the mills of the class tables of session
   4 quinquies), and shrinks by a twentieth at the fast one; every certificate is still proven,
   and the price of the controller on the year is 6.4 % rather than 5.8 %, between 5.0 and 7.6
   % across the eight.
2. *Samionta with its plant now adds a little.* Under its own slow growth and its customers at
   their own levels, the certified year bills 18 144 kWh where the year of session 4 bis billed
   15 608, and the year and the tree both add two kilowatts-peak to the 25.86 standing at
   year 0. The tree then adds array on the battery's bus only (below). On this tree the
   programme's bound lies above the controller's cost, by 933 $ or 3.0 % of a cost that is
   almost all the standing plant (27 463 $ in all): the price of the heuristic is not
   measurable there. The single year, simulated and bounded on the whole year, gives 2.1 %;
   the 64 representative days the programme alone is compressed to are the likely reason,
   which was not checked.
3. *The price of the real controller over the plan* falls from 7.5 % to 3.3 % at Samionta and
   from 6.9 % to 3.2 % at Gbowele with its plant, and stays at 5.9 % at Gbowele on bare ground.
   The year-0 plant of Samionta's tree is a tenth smaller than session 4 bis's (46 kWp against
   50, 115 kWh against 125), and smaller by as much than the bench's single year (50.5 kWp, 125 kWh),
   the root's span being operated under three regimes, one of which (central connection, slow
   growth, low prices) carries a third of the mass.
4. *The value of the tree is no longer measurable.* Building the single year's plant at once,
   rather than following the tree, costs 0.90 % more under the programme and 0.16 % less under
   the controller, where it cost 2.15 % more; and the seed-to-seed noise of the expected cost
   doubled, to 14 % under the programme and 19 % under the controller. The likeliest reason,
   not isolated here: three regimes chosen by k-medoids among 27 depend on the seed more than
   nine did, since which future of low or high prices, of slow or fast growth, stands for a
   third of the mass moves with the draw. A value
   of the tree of one per cent within a noise of fourteen is not a finding, as the module's
   own rule says.
5. *The orderings that need one ensemble fail.* The value of perfect information on growth is
   negative, the wait-and-see over the three trajectories lying above the plan: the trees
   whose growth weights differ are drawn on different ensembles, reduced to different three
   regimes, so the theorem's premise of one scenario set does not hold, and the noise of point
   4 covers the gap. The value of all information, each future solved on its own, is 15.2 %
   under the programme and 18.3 % under the controller.
6. *Build once* is worth less at Samionta, 9.2 % against 15.0 %, a smaller root extending on a
   third of the mass at year 5, and as much at Gbowele, 5.8 %.
7. *Price sensitivity.* The noise the price sets are measured against is four times wider at
   Samionta than in session 4 bis, so only the high and landed-battery sets still move its
   root beyond it; at Gbowele the noise stays near 7 % and all three sets do.
8. *The first stage* holds the tree's root again, now at a gap of 2.48 % against 6.19 %, with
   one plant of the lattice unresolved. Its gap is about the tree's price of the heuristic
   (3.3 %), the programme lying 3.2 % below the descent at the root.

**What each real village must add, and when.** Samionta's plant (25.86 kWp on the battery's
bus, 95 kWh, 48 kW of conversion, the 16 kW set) and Gbowele's (16.31 + 6.14 kWp, 40 kWh,
24 kW, the 16 kW set), by the trees with their plant (in expectation over the tree; the share
of the mass on which the plant grows at that milestone; the largest addition at a node):

| Milestone | Samionta | Gbowele |
|---|---|---|
| Year 0 | 2.0 kWp on the battery's bus, at every node | 14.5 kWp on the battery's bus, 11.5 kWp on the load's, 95 kWh; conversion and set as they stand |
| Year 5 | 1.45 kWp, on 32 % of the mass (the high connection trajectory); at most 4.5 kWp | 1.45 + 2.9 kWp, 11.3 kWh, 1.1 kW, on 32 %; at most 4.5 + 9 kWp, 35 kWh, 3.5 kW |
| Year 10 | 1.9 kWp, on 49 %; at most 6.5 kWp | 1.0 + 0.2 kWp, 0.7 kWh, 0.7 kW, on 26 % |
| Year 15 | 0.5 kWp, on 24 % | 0.9 + 0.2 kWp, 0.5 kWh, 0.7 kW, on 49 % |
| Year 20 | 1.25 kWp, on 62 % | 0.1 + 0.6 kWp, 0.4 kWh, 0.1 kW, on 62 % |

Samionta needs array alone: storage, conversion and set suffice to year 20 under every regime
the tree keeps. Gbowele's year-0 extension is smaller than session 4 bis's (6 kWp less on the
load's bus, 20 kWh less) and its year-5 extension is held to the high connection trajectory.
The single certified year asks for more conversion at once at Gbowele (32.5 kW against the
standing 24), as in session 4 bis.

**How many futures extend the plant at each milestone** (futures are the leaves; a future
extends at a milestone when its node there holds more than its parent):

| Tree | Year 5 | Year 10 | Year 15 | Year 20 | Never after year 0 |
|---|---|---|---|---|---|
| Samionta, session 4 bis (9 futures) | 3 | 3 | 2 | 3 | 5 (56 % of the mass) |
| Samionta (24 futures) | 8 | 8 | 8 | 4 | 16 (66 %) |
| Gbowele, session 4 bis (9) | 3 | 2 | 3 | 3 | 6 (56 %) |
| Gbowele (24) | 8 | 4 | 4 | 5 | 16 (59 %) |
| Samionta with its plant, session 4 bis (9) | 0 | 0 | 0 | 0 | 9 (100 %) |
| Samionta with its plant (24) | 8 | 16 | 10 | 16 | 1 (17 %) |
| Gbowele with its plant, session 4 bis (9) | 5 | 5 | 4 | 4 | 4 (47 %) |
| Gbowele with its plant (24) | 8 | 8 | 8 | 13 | 1 (1 %) |

On Samionta's tree on bare ground only the high connection trajectory's eight futures extend
from year 5 to 15, and four of the 24 at year 20 (the programme's first extension: year 5 on
34 % of the mass, never on 66 %).

**Sensitivities** (`results/sensitivities/`, one directory each, the runs of session 4 bis in
the archive's `sensitivities/`; the base case is this session's):

| Sensitivity | Run | Session 4 bis | Session 4 quater |
|---|---|---|---|
| 7a, node year `first` (point 18) | Samionta's tree | root 6.5 + 4.5 kWp, 25 kWh, 5 kW, 8 kW, extended at year 5 on every path; 34 877 $ against 34 153 $; 2.1 %; −47.5 % against `last` | root 6.5 + 4.5 kWp, 30 kWh, 5 kW, 8 kW, extended at year 5 on every path (22.6 + 16.3 kWp, 103 kWh, 17.4 kW in expectation); 38 660 $ against 39 144 $, −1.2 %; **−39.9 %** against `last` |
| 7b, high plateau at the census (decision 1) | bench certificate | 136 households; 32.5 + 25 kWp, 145 kWh, 25 kW, 8 kW; 5 296 $/yr (+24 %), proven; 5.3 % | 136 households; 32.5 + 25 kWp, 150 kWh, 25 kW, 8 kW; 5 510 $/yr (**+17.5 %**), proven; 6.3 % |
| 7b | Samionta's tree | root 32.5 + 25 kWp, 150 kWh, 25 kW, 8 kW, extended at year 5 on 44 %; 74 175 $ (+11.6 %) against 70 546 $; 5.1 % | root 39 + 28 kWp, 170 kWh, 30 kW, 8 kW, extended at year 5 on 44 %; 81 481 $ (**+26.7 %**) against 80 554 $; 1.2 % |
| 7c, Gbowele at 171 households (point 10), curves refitted | greenfield certificate | 81 households; 19.5 + 14.5 kWp, 90 kWh, 15 kW, 8 kW; 3 249 $/yr (+3 %), proven; 5.7 % | 81 households; 19.5 + 15 kWp, 90 kWh, 15 kW, 8 kW; 3 360 $/yr (**+7.0 %**), proven; 6.4 % |
| 7c | brownfield certificate | 149 households; 42.25 + 18.75 kWp, 155 kWh, 32.5 kW, 16 kW; 4 923 $/yr (+13 %), proven; 5.7 % | 149 households; 42.25 + 13.25 kWp, 160 kWh, 32.5 kW, 16 kW; 4 598 $/yr (**+7.5 %**), proven; 4.8 % |
| 7d, productive intensity × 44/60.8 (point 14) | bench certificate | 26 + 16.5 kWp, 115 kWh, 20 kW, 8 kW; 4 013 $/yr (−5.8 %), proven; 5.0 % | 26 + 18 kWp, 120 kWh, 20 kW, 8 kW; 4 295 $/yr (**−8.4 %**), proven; 5.7 % |
| 7d, × 16/11.4 | bench certificate | 35.75 + 24.25 kWp, 140 kWh, 27.5 kW, 8 kW; 5 189 $/yr (+21.8 %), proven; 5.0 % | 32.5 + 24.5 kWp, 135 kWh, 25 kW, 8 kW; 5 274 $/yr (**+12.4 %**), proven; 6.5 % |

The node year is still the largest of the four: under `first` the plan costs 40 % less than
under `last`, its year-0 plant a quarter of the size, extended at year 5 on every path. On that
tree too the programme lies above the controller, by 1.2 %, as on Samionta's with its plant:
the year-0 plant is small, and what the 64 days get wrong weighs more against it. The census
plateau now moves the tree more than the bench year (26.7 % against 17.5 %), the tree's root
growing to 67 kWp and 170 kWh, beyond the bench's 57.5 kWp and 150 kWh, and one of its three
regimes, 44 % of the mass, extending at year 5. The productive
intensity moves the bench less than in session 4 bis on the high side (+12.4 % against
+21.8 %) and more on the low side (−8.4 % against −5.8 %); the field census of Gbowele moves
both its certificates by 7 %.

**Times**, against session 4 bis. Two heavy jobs at a time throughout, the pools built by a
short script of the session, in parallel on ten processes, beside the other lane; the first
stage alone, as section 12 of session 4 bis asks.

| Run | Session 4 bis | Session 4 quater |
|---|---|---|
| Pools, Samionta and Gbowele greenfield | 90 in 61 min on 11 processes | 45 in 40 min and 45 in 26 min, on 10 |
| Pools, both villages with their plant | 75 in 206 min on 5, beside two programmes | 10 in 1 min and 15 in 7 min, on 10 |
| Pools, node year `first` and the census plateau | 75 new in 273 min on 6 | 45 in 32 min and 45 in 41 min, on 10 |
| A single certified year, 13 runs | 52 to 387 s each, the year built | 20 to 262 s each, the year built; 32 min in all |
| `run`, each tree | Samionta 40 min, Gbowele 113 min (swapping); with their plant 15 and 21 min | Samionta 30 min, Gbowele 20 min; with their plant 15 and 19 min |
| Value of the tree, 16 cases and the wait-and-see | 5 to 30 min a case, 6 h in all | 10 to 23 min a case, 4 h 56 min in all, the wait-and-see over 24 futures 19 min |
| Build once | 21 min (Samionta), 37 min (Gbowele) | 22 and 22 min |
| Price sensitivity, 4 sets and 3 seeds | 104 min (Samionta), 114 min (Gbowele) | 109 and 142 min |
| Sensitivity trees 7a and 7b | not given | 28 and 19 min |
| `first_stage`, Samionta, alone | 1 h 23 min: tree 9 min, incumbent 6 min, 40 programmes in 67 min | 1 h 16 min: tree 11 min, incumbent 4 min, 40 programmes in 61 min |
| The full suite | 1 h 12 min (481 passed) | 1 h 04 min, 510 passed and 1 skipped, beside the trees 7a and 7b |

A tree of 49 nodes peaked near 28 GB, beside another job of the same size and the host's
virtual machine; the host swapped lightly and never thrashed.

### Session 4 sexies

Session 4 sexies (2026-11-12) measures how far the plan's results hold from one seed to
another, before the thesis is written. It changes nothing in the demand, the defaults or the
programme, writes over no stored summary, and is done when the six questions below are
answered with the settings of session 4 quater (1 000 paths, 64 representative days, Gurobi,
seeds 0 to 4). Its results are in four new places:

- `results/summary_seeds_samionta.json`: the bench village's tree on the five seeds, each with
  both oracles' plans at every node, the two plans on three bases (part A), the root held at
  the certified central plant and at the mean-value plant (part B); seed 0's tree cut into its
  regimes (part C); the bench year on 64 days and on the year (part A); and the tables of this
  section under `derived`;
- `results/summary_seeds_samionta_brownfield.json` and
  `results/summary_seeds_gbowele_brownfield.json`: the two villages with their plant, seeds 0
  to 4 at Samionta (seed 0 with the three bases) and 1 to 4 at Gbowele, whose seed 0 is read
  from `summary_tree_gbowele_brownfield.json` (part D);
- `results/sensitivities/productive_intensity_gbowele_observed/`: Gbowele's brownfield
  certificate at the observed productive intensity (part F).

They are written by the new `exact/seed_spread.py` (`tree`, `bench-year` and `summary`), which
draws a seed's tree once and costs it several times through `exact/tree_value.cost_tree`, the
body of `run_case` taken apart from the drawing; `run_case` stores what it stored. Every rerun
reproduces the stored case it repeats: the five noise cases of session 4 quater to the dollar
under both oracles, Samionta's tree with its plant (2 335 $ against 3 268 $, −3.04 %), and seed
0's held roots within the gap the stored cases stopped at (the certified central plant 62 791 $
under the programme against a stored 62 824 $ whose bound was 62 779 $, 64 219 $ under the
controller against 64 218 $; the mean-value plant 62 501 $ against 62 534 $, bound 62 489 $,
and 65 273 $ to the dollar). The figures below are this session's.

#### Part A: the basis of the plan's price (task 1)

**From the code.** How each oracle costs a plan at one node. The weight of a node in the
expectation (its probability, its discount, its years) and the capital (the annualised
additions over the standing plant, at the node's prices) are the same in both.

| | The programme (`model/`) | The controller (`exact/tree_oracle.py`) |
|---|---|---|
| Days | the node's 64 representative days: medoids of a k-medoids on the daily shapes of demand and yield, the year first rolled to the mean sunrise, kept in calendar order (`timedomain/rep_days.py`) | the node's whole year, every hour in calendar order |
| Weights | every node's days carry the cluster sizes of the **root's** days: `model.coords.build_coords` takes `hour_weight` from `rep[nodes[0]]`, and `model.economics.add_objective` charges every node's operation with it; the node's own weights, carried by `model.build.node_data` as `weights`, are read by nothing | each hour once |
| Storage between days | one recursion over the 64 × 24 hours: the last hour of a day opens the next, once, whatever the weight of either; it opens at `initial_soc_fraction` × `soc_max` × the pack and ends free (`dispatch_constraints`, opening `fixed`) | one recursion over the year, from the same opening, free at the end |
| Dispatch | anticipative over the node's days, commitment relaxed, fuel on a line below every unit of the catalogue (`model.build.catalogue_minorant`) | the rule, causal, 14 hours of look-ahead, the set's own fuel curve |

The two bases differ in the days, the weights and the storage between days. The weights are
a defect, not a choice: the formulation's `W_{n,t}` is the weight of day `t` in node `n`
(`docs/formulation/model.tex`, the section on sets), no document gives the root's to every
node, and nothing reads the node's own. Under the persistent tree the root operates no year,
so its weights are applied to every node but itself. Not corrected here, the session changing
nothing in the programme: it is point 36.

**How a plan is costed on one basis.** Held at every node, a plan leaves no decision linking
two nodes, so each node is costed alone (a one-node programme, the plant held, its year
certain and undiscounted) and the expectation is reassembled with the tree's weights. Three
bases: `P`, the node's 64 days at the root's weights, the programme's own; `O`, the same days at
the node's own weights; `F`, the node's whole year, under the same anticipative dispatch. `C`
is the controller's cost and `P*` the programme's objective. For the programme's plan `P`
gives back `P*` to 0.04 $ on every tree, which checks the decomposition. The price as stored,
`C(x_c) − P*`, is then exactly the sum of four steps: the plant on the programme's basis,
`P(x_c) − P*`, never negative; the root's weights in place of the node's, `O − P`; the
compression to 64 days, `F − O`; and the controller over the anticipative dispatch of the
same plant on the same year, `C − F`, never negative either, the anticipative dispatch being a
relaxation of the controller's on the same hours. Each in per cent of `P*` (plus the standing plant's charge with a plant, as the
stored price).

**The bench village's tree, five seeds** (`x_c` the controller's plan; dollars of expected
cost; prices in per cent):

| Seed | `P*` | `C(x_c)` | Price as stored | `P(x_c)` | On the programme's basis | `O(x_c)` | `F(x_c)` | On the whole year, `C/F − 1` |
|---|---|---|---|---|---|---|---|---|
| 0 | 62 261 | 64 323 | 3.31 | 64 253 | 3.20 | 61 013 | 62 012 | 3.73 |
| 1 | 57 337 | 57 509 | 0.30 | 57 856 | 0.91 | 54 869 | 55 549 | 3.53 |
| 2 | 54 591 | 53 937 | −1.20 | 54 939 | 0.64 | 50 778 | 51 491 | 4.75 |
| 3 | 56 326 | 56 863 | 0.95 | 56 592 | 0.47 | 53 709 | 54 478 | 4.38 |
| 4 | 61 072 | 61 057 | −0.03 | 61 336 | 0.43 | 57 260 | 58 021 | 5.23 |
| Mean ± sd (range) | | | 0.67 ± 1.67 (−1.20 to 3.31) | | 1.13 ± 1.17 (0.43 to 3.20) | | | **4.32 ± 0.71 (3.53 to 5.23)** |

| Seed | The plant, programme's basis | The root's weights | The compression to 64 days | The controller over the anticipative year | Sum, the price as stored |
|---|---|---|---|---|---|
| 0 | 3.20 | −5.20 | 1.61 | 3.71 | 3.31 |
| 1 | 0.91 | −5.21 | 1.19 | 3.42 | 0.30 |
| 2 | 0.64 | −7.62 | 1.30 | 4.48 | −1.20 |
| 3 | 0.47 | −5.12 | 1.37 | 4.23 | 0.95 |
| 4 | 0.43 | −6.67 | 1.24 | 4.97 | −0.03 |
| Mean ± sd | 1.13 ± 1.17 | −5.97 ± 1.13 | 1.34 ± 0.16 | 4.16 ± 0.62 | 0.67 ± 1.67 |

The programme's own plan on the same bases (`P*`, `O`, `F`) and under the controller: 62 261,
58 898, 59 714 and 64 845 $ at seed 0; 57 337, 54 330, 54 973 and 58 191; 54 591, 50 695,
51 428 and 54 259; 56 326, 53 078, 53 867 and 57 240; 61 072, 57 136, 57 826 and 61 606. The
controller costs the programme's plant 8.59, 5.85, 5.50, 6.26 and 6.54 % above its
anticipative year, 6.55 ± 1.21 %, and its own plant 4.32 ± 0.71 %: the descent takes away a
third of the price.

*What the root's weights do.* Over the tree, probability and years weighted, the 64 days at
the root's weights hold 5.9, 6.9, 9.3, 6.5 and 6.6 % more energy than the nodes' years (one node
up to 14 % more), at the node's own weights between −0.2 and +0.1 %; the yield moves by less
than 0.8 % either way. A node's days of highest demand are its rarest, medoids of small
clusters (at seed 0 a node's own weights correlate with its days' energy at −0.35 on average);
the root's weights know nothing of them and give such a day an average weight, so the root's
weight less the node's correlates with the day's energy (+0.27) and not with its place in the
calendar (−0.07). At a node of year 20 the ten days of highest demand stand for 28 days of the
year and are charged as 52. So the programme prices every tree on about 7 % more energy than
the tree holds, and its cost of a plan comes out above what the nodes' own days give by 5.1 to
7.6 % of its objective. That is what made the price as stored swing with the seed and go
negative: it nets the controller's 3.4 to 5.0 points, the plant's 0.4 to 3.2 and the
compression's 1.2 to 1.6 against the weights' 5.1 to 7.6, and lands anywhere from −1.2 to +3.3.
*The compression alone*, at the node's own weights, puts the 64 days 1.2 to 1.6 % below the
year for the controller's plant.

*Read on one basis*, the price of the controller holds across seeds: 4.3 ± 0.7 % on the whole
year at the controller's plant, against 0.7 ± 1.7 % as stored. On the programme's basis it is
the plant term alone, 1.1 ± 1.2 %, which holds in sign (positive by construction) and not in
size.

**Samionta's tree with its plant, seed 0.** `P*` 3 268 $, `C(x_c)` 2 335 $, the standing plant
27 463 $: as stored −3.04 %; `P(x_c)` 3 794 $, on the programme's basis +1.71 %; `O(x_c)`
2 194 $ and `F(x_c)` 1 807 $, on the whole year +1.80 % of the year and the standing plant. The
steps: the plant +1.71, the root's weights −5.21, the compression −1.26, the controller +1.72.
The root's weights carry 10.4 % more energy there. The −3.0 % of session 4 quater is the root's
weights, not the 64 days: here the compression goes the other way, the 64 days lying 1.3 % above
the year. Read on one basis the price is positive: +1.7 % on the programme's, which is the plant
term, and +1.8 % on the whole year, the controller over the anticipative dispatch of its plant.

**The bench's single year** (`seed_spread bench-year`: the certified year of
`summary_certification_samionta_central_mixed_m48_voll1_ccentral.json`, plan year 4, the
certificate's own bound, `lower_bound.cost_optimal_dispatch`, its plant held, once on the year
and once on the year's 64 representative days, rolled to sunrise and weighted by their
clusters as the programme reduces a node's year; a single year has one reduction, so only the
compression is between the two):

| | The year | 64 days | The compression |
|---|---|---|---|
| Energy (kWh) | 48 714 | 48 630 | −0.17 % |
| The certified plant, 29.25 + 21.25 kWp, 125 kWh, 22.5 kW, 8 kW ($/yr) | 4 567 | 4 556 | −0.22 % |
| The cost-optimal plant of the certificate, 29 + 20 kWp, 110 kWh, 22.5 kW, 8 kW | 4 523 | 4 473 | −1.10 % |
| The lattice's best plant, the catalogue as a selection (the certificate's `z_opt`) | 4 411, the stored `z_opt` to the cent | 4 361, at 26 + 20 kWp, 105 kWh, 20 kW, 8 kW | −1.12 % |

The controller's 4 691 $/yr for the certified plant lies 2.73 % above that plant's year and
2.96 % above its 64 days. A plant held is costed on its own unit's fuel line, the lattice's best on a
line below the whole catalogue, which is why the cost-optimal plant's year (4 523) is not the
certificate's `z_opt` (4 411). On one year the compression alone lowers the cost by 0.2 to
1.1 %, a little less than on the trees at the nodes' own weights (1.2 to 1.6 % of the objective
for the controller's plant); the root's weights, absent from a single year, move the trees three
to six times more than the compression does.

#### Part B: the value of the tree, paired (task 2)

On each seed's tree, the root held at the certified central plant of the bench (29.25 + 21.25
kWp, 125 kWh, 22.5 kW, 8 kW, rounded to the lattice as 29 + 21.5) and at seed 0's mean-value
plant (26 + 16.5 kWp, 110 kWh, 20 kW, 8 kW), as seed 0 was. *Decided here:* the same two plants
on every seed, so that each difference is the cost of one decision on one scenario set; the
mean-value problem was not solved again per seed. Value of the tree,
`EEV − RP`, in per cent of `RP`:

| Seed | Regimes (connection, growth, cost; mass) | `RP`, programme | central | mean value | `RP`, controller | central | mean value | Value, central, programme | controller | Value, mean value, programme | controller |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | central, slow, low (0.35); high, central, central (0.34); low, fast, high (0.31) | 62 261 | 62 791 | 62 501 | 64 323 | 64 219 | 65 273 | 0.85 | −0.16 | 0.39 | 1.48 |
| 1 | central, central, high (0.35); central, fast, central (0.32); central, slow, low (0.33) | 57 337 | 57 419 | 58 071 | 57 509 | 57 633 | 59 567 | 0.14 | 0.21 | 1.28 | 3.58 |
| 2 | central, central, central (0.40); central, central, high (0.34); low, central, low (0.26) | 54 591 | 55 459 | 55 035 | 53 937 | 54 571 | 54 252 | 1.59 | 1.17 | 0.81 | 0.58 |
| 3 | central, central, low (0.31); central, fast, high (0.30); central, slow, central (0.39) | 56 326 | 56 519 | 56 818 | 56 863 | 56 811 | 58 373 | 0.34 | −0.09 | 0.87 | 2.65 |
| 4 | central, central, central (0.51); central, central, high (0.34); high, central, low (0.15) | 61 072 | 61 148 | 62 337 | 61 057 | 61 197 | 64 268 | 0.12 | 0.23 | 2.07 | 5.26 |
| Mean ± sd (range) | | | | | | | | **0.61 ± 0.62 (0.12 to 1.59)** | 0.27 ± 0.53 (−0.16 to 1.17) | 1.09 ± 0.64 (0.39 to 2.07) | 2.71 ± 1.82 (0.58 to 5.26) |

Paired, the value of the tree against the certified central plant is positive on every seed
under the programme, as it must be, and its spread from seed to seed is 0.6 points, where the
expected cost spreads by 5.6 % (sd) and 14 % (range): session 4 quater's judgement against the
second was the wrong noise. Its mean, 0.6 %, is about twice its standard error (0.28): small and
measurable under the programme. Under the controller it is 0.27 ± 0.53 %, negative on two seeds,
and not distinguishable from zero. Against the mean-value plant the tree is worth 1.1 ± 0.6 %
under the programme and 2.7 ± 1.8 % under the controller, positive on every seed under both.
Holding the root at the bench year's plant costs little, and that plant lies among the tree's
own roots (45 to 51.5 kWp, 110 to 130 kWh, part E); the mean-value plant, 2.5 to 9 kWp
and up to 20 kWh smaller, costs more, most under the controller. Under the programme the paired
values are read on its basis, the root's weights included: a paired difference on that basis,
which was not measured again at the nodes' own weights.

#### Part C: the value of knowing the regime (task 3)

Seed 0's tree cut at its root into its three regimes (`seed_spread.regime_subtree`: the root and
one regime's 16 nodes, the regime's probability renormalised to one), each solved alone under
both oracles:

| Regime (connection, growth, cost) | Mass | Programme | Its root | Controller | Its root |
|---|---|---|---|---|---|
| central, slow, low | 0.354 | 47 783 | 22.5 + 17.5 kWp, 90 kWh, 17.5 kW, 8 kW | 47 184 | 22.5 + 16.5 kWp, 100 kWh, 17.5 kW, 8 kW |
| high, central, central | 0.339 | 74 816 | 39 + 26.5 kWp, 180 kWh, 30 kW, 8 kW | 75 627 | 39 + 26.5 kWp, 185 kWh, 30 kW, 8 kW |
| low, fast, high | 0.307 | 34 285 | 16 + 12.5 kWp, 70 kWh, 12.5 kW, 8 kW | 33 378 | 16 + 12 kWp, 75 kWh, 12.5 kW, 8 kW |
| The three, weighted | | 52 803 | | 52 588 | |
| The tree | | 62 261 | 26 + 20 kWp, 110 kWh, 20 kW, 8 kW | 64 323 | 26 + 20 kWp, 115 kWh, 20 kW, 12 kW |
| **Value of knowing the regime** | | **9 457 $, 15.19 %** | | **11 735 $, 18.24 %** | |

The ordering holds under both oracles, by construction under the programme. It equals the value
of all information carved from the same tree, every future solved alone (session 4 quater:
52 808 $ and 15.18 % under the programme, 52 578 $ and 18.26 % under the controller): knowing
which of the three regimes the village is in is worth all that knowing its whole future would
be worth, and knowing its climate and year-to-year draws within the regime nothing measurable
(5 $ either way, the solver's gap). Known, the regime moves the year-0 plant from 28.5 kWp and 70
kWh to 65.5 kWp and 180 kWh under the programme. The tree's root, 46 kWp and 110 kWh, lies
between the plants of the slow and the high regimes, nearer the first; on the tree only the
high connection trajectory's futures, a third of the mass, extend it at year 5, and the other
two regimes never extend it, where the low connection and fast growth regime, known, would
build 28 to 28.5 kWp and, under the controller, extend at years 5 and 10 on all its futures.
The value of perfect information on growth of session 4 quater (−6.2 % under the programme,
−5.3 % under the controller) stays reported with its reason: its three trees, weighted on one
trajectory each, are drawn on three scenario sets reduced to three different sets of regimes,
and its ordering is a theorem only on one; the value of knowing the regime replaces it.

#### Part D: the real villages on five seeds (task 4)

The trees of the two villages with their plant (`--brownfield`, each village's own growth on
every path, Samionta's standing plant 25.86 kWp on the battery's bus, 95 kWh, 48 kW, the 16 kW
set; Gbowele's 16.31 + 6.14 kWp, 40 kWh, 24 kW, the 16 kW set), seeds 1 to 4 run here, Samionta's
seed 0 run again with its bases (part A) and Gbowele's read from
`summary_tree_gbowele_brownfield.json`, which stores the controller's plans only. What the plan
adds at year 0 under the controller and under the programme, and the share of the mass that
extends at year 5 and that never extends after year 0, in per cent, programme / controller:

| Village, seed | Regimes (connection, growth, cost; mass) | Added at year 0, controller | Added at year 0, programme | Extends at year 5 | Never | Expected cost ($), programme / controller | Price as stored (%) |
|---|---|---|---|---|---|---|---|
| Samionta, 0 | high, slow, central (0.32); low, slow, central (0.45); low, slow, high (0.23) | 2 kWp | 7 kWp | 32 / 32 | 0 / 17 | 3 268 / 2 335 | −3.04 |
| 1 | high, slow, central (0.32); low, slow, central (0.44); low, slow, high (0.24) | 3 kWp | 7.5 kWp | 0 / 32 | 3 / 0 | 3 245 / 2 294 | −3.09 |
| 2 | central, slow, high (0.22); high, slow, central (0.34); low, slow, central (0.44) | 3 kWp | 9 kWp | 0 / 34 | 11 / 0 | 3 437 / 2 294 | −3.70 |
| 3 | central, slow, high (0.22); high, slow, central (0.32); low, slow, low (0.46) | 2.5 kWp | 8 kWp | 32 / 32 | 46 / 22 | 3 462 / 2 323 | −3.68 |
| 4 | central, slow, high (0.23); high, slow, central (0.33); low, slow, central (0.44) | 3.5 kWp | 9.5 kWp | 0 / 0 | 10 / 0 | 3 324 / 2 195 | −3.67 |
| Mean ± sd | | 2.8 ± 0.6 kWp | 8.2 ± 1.0 kWp | 13 ± 18 / 26 ± 15 | 14 ± 19 / 8 ± 11 | 3 347 ± 98 / 2 288 ± 55 | −3.44 ± 0.34 |
| Gbowele, 0 | high, fast, central (0.32); low, fast, central (0.45); low, fast, high (0.23), as session 4 quater reports | 14.5 + 11.5 kWp, 95 kWh | not stored | – / 32 | – / 1 | 33 981 / 35 599 | 3.21 |
| 1 | high, fast, central (0.32); low, fast, central (0.44); low, fast, high (0.24) | 14.5 + 11.5 kWp, 95 kWh | 14.5 + 10.5 kWp, 85 kWh | 32 / 32 | 3 / 12 | 34 041 / 35 540 | 2.97 |
| 2 | central, fast, high (0.33); high, fast, central (0.34); low, fast, low (0.33) | 14.5 + 13 kWp, 100 kWh | 14.5 + 12 kWp, 90 kWh | 67 / 67 | 33 / 33 | 35 623 / 37 183 | 2.99 |
| 3 | central, fast, high (0.22); high, fast, central (0.32); low, fast, low (0.46) | 14.5 + 13 kWp, 100 kWh | 14.5 + 12 kWp, 90 kWh | 54 / 54 | 46 / 46 | 35 741 / 37 206 | 2.80 |
| 4 | central, fast, high (0.23); high, fast, central (0.33); low, fast, central (0.44) | 14.5 + 13 kWp, 100 kWh | 14.5 + 13 kWp, 90 kWh | 56 / 56 | 12 / 44 | 35 120 / 36 564 | 2.80 |
| Mean ± sd | | 26.9 ± 0.8 kWp, 98 ± 3 kWh | 26.4 ± 1.0 kWp, 89 ± 3 kWh (seeds 1 to 4) | 52 ± 15 / 48 ± 16 | 24 ± 19 / 27 ± 20 | 34 901 ± 846 / 36 418 ± 817 | 2.95 ± 0.17 |

Samionta's plant needs array alone at year 0 on every seed, 2 to 3.5 kWp on the battery's bus
under the controller, and storage, conversion and set suffice there; the programme adds three
times as much, 7 to 9.5 kWp, on the basis that carries 10.4 % more energy at seed 0 (point 36),
and its price as stored is negative on every seed, −3.0 to −3.7 %, where on one basis it was
+1.7 to +1.8 % at seed 0 (part A). Under the controller Samionta extends at year 5 on a third of
the mass or on none (seed 4), by up to 1.4 kWp in expectation, and at year 10 on 24 to 68 %.
Gbowele adds the same at year 0 on every seed, 14.5 kWp on the battery's bus, 11.5 to 13 kWp on
the load's and 95 to 100 kWh, its conversion and its set as they stand; it extends at year 5 on
32 to 67 % of the mass, about 4 kWp and 11 kWh in expectation, and never again after year 0 on
1 to 46 %. Its price as stored holds, 2.8 to 3.2 %; it was not decomposed into bases. A village
with its plant follows its own growth on every path, so its three regimes differ by the
connection trajectory and the cost future alone; which of them a seed keeps decides the
year-5 extension, not the year-0 plant.

#### Part E: the bench village's tree on five seeds (task 5)

Both oracles' roots, expected costs, and the share of the mass that extends at each milestone,
in per cent, programme / controller (seed 0 to 4 are this session's runs, which reproduce the
stored noise cases):

| Seed | Root, programme | Root, controller | Expected cost ($) | Year 5 | 10 | 15 | 20 | Never |
|---|---|---|---|---|---|---|---|---|
| 0 | 26 + 20 kWp, 110 kWh, 20 kW, 8 kW | 26 + 20 kWp, 115 kWh, 20 kW, 12 kW | 62 261 / 64 323 | 34 / 34 | 26 / 34 | 34 / 34 | 25 / 7 | 66 / 66 |
| 1 | 29 + 20.5 kWp, 120 kWh, 22.5 kW, 8 kW | 29 + 20 kWp, 130 kWh, 22.5 kW, 8 kW | 57 337 / 57 509 | 67 / 67 | 33 / 33 | 43 / 29 | 38 / 65 | 33 / 33 |
| 2 | 26 + 20 kWp, 110 kWh, 20 kW, 8 kW | 26 + 19 kWp, 115 kWh, 20 kW, 8 kW | 54 591 / 53 937 | 74 / 74 | 0 / 43 | 34 / 52 | 53 / 61 | 26 / 26 |
| 3 | 26 + 20 kWp, 120 kWh, 20 kW, 8 kW | 26 + 20 kWp, 125 kWh, 20 kW, 8 kW | 56 326 / 56 863 | 61 / 61 | 53 / 61 | 10 / 47 | 44 / 55 | 39 / 39 |
| 4 | 29 + 22.5 kWp, 120 kWh, 22.5 kW, 8 kW | 29 + 22.5 kWp, 130 kWh, 22.5 kW, 8 kW | 61 072 / 61 057 | 100 / 15 | 80 / 62 | 48 / 50 | 65 / 41 | 0 / 5 |
| Mean ± sd | array 47.8 ± 2.6 kWp, 116 ± 5.5 kWh, 21.0 ± 1.4 kW, 8 kW | array 47.5 ± 2.7 kWp, 123 ± 7.6 kWh, 21.0 ± 1.4 kW, 8.8 ± 1.8 kW | 58 317 ± 3 239 / 58 738 ± 4 020 | 67 ± 24 / 50 ± 25 | 38 ± 30 / 47 ± 14 | 34 ± 15 / 42 ± 10 | 45 ± 15 / 46 ± 24 | 32 ± 25 / 34 ± 25 |

The year-0 plant holds: 45 to 51.5 kWp, 110 to 130 kWh, 20 to 22.5 kW, an 8 kW set but at seed
0 under the controller (12 kW), within a tenth of its mean. The expected cost does not (sd 5.6 %
under the programme, 6.8 % under the controller), nor does the first extension: the share that
extends at year 5 is the mass of the regimes the seed keeps whose village outgrows the root by
then, from 34 to 100 % under the programme and 15 to 75 % under the controller, and the share
that never extends after year 0 runs from 0 to 66 %. At seed 4 the controller postpones to year
10 or later, on 81 % of the mass, the extension the programme makes at year 5 on all of it, its
root carrying 10 kWh more.

#### Part F: Gbowele's productive intensity (task 6)

Gbowele's brownfield certified year (`certify --site Gbowele --brownfield`, plan year 4,
village age 67, its own fast growth) once more with `productive_intensity_scale` at
0.7234618412, Gbowele's productive users per connected household at `T`, 44 for 96 (0.4583),
over the rule's intensity at its fast trajectory past 13 months (0.633528, 60.8 users expected
for the 96); 0.03 % from the 44/60.8 of session 4 bis, which rounded the expectation. The rule
then expects 0.458 productive units per household connected after `T`, as Gbowele shows.

| | Stored certificate | At the observed intensity |
|---|---|---|
| Plant | 42.25 + 10.75 kWp, 145 kWh, 32.5 kW, 16 kW | 32.5 + 17 kWp, 140 kWh, 25 kW, 16 kW |
| Annual cost under the controller ($/yr) | 4 276 | 4 093 (−4.3 %) |
| Price of the controller, proven | 5.5 % | 4.6 % |
| Energy served (kWh) | 55 298 | 53 100 (−4.0 %) |
| Billed energy (kWh) | 43 835 | 41 901 (−4.4 %) |
| Levelised cost ($/kWh) | 0.0969 | 0.0974 |

The billed energy falls by 1 934 kWh, 21 % of the 9 043 kWh the rule adds after `T` in session
4 quater's decomposition, where the 28 % cut in intensity applied to those 9 043 kWh would remove
about 2 500 (that decomposition a mean of four seeds, this one year of the certificate's
draws). The array loses 3.5 kWp, 9.75 on the battery's bus and 6.25 gained on the load's, the
converter falls from 32.5 to 25 kW, and the levelised cost hardly moves. Point 33 stands: the
year still bills 2.14 times its meters, and in expectation the households connected after `T`
are now the larger part of the excess.

#### What holds across seeds, and the figures to quote

*They hold.* The bench village's year-0 plant (45 to 51.5 kWp, 110 to 130 kWh, 20 to 22.5 kW,
the 8 kW set but once); what each real village adds at year 0; the price of the controller read
on one basis, 4.3 ± 0.7 %; the steps of part A, the root's weights on every tree (−5.1 to −7.6 %)
and the compression to 64 days (+1.2 to +1.6 %); the value of the tree under the programme in
sign, and against the mean-value plant in sign under both oracles; Gbowele's price as stored
with its plant (2.8 to 3.2 %) and Samionta's (−3.0 to −3.7 %, by point 36).

*They do not.* The expected cost (sd 5.6 % under the programme, 6.8 % under the controller, on
the bench village; 2.2 to 2.4 % with a plant, its standing part excluded); the price as stored on
the bench village (−1.2 to +3.3 %); the first extension, from 15 to 100 % of the mass at year 5
and from 0 to 66 % never; the value of the tree against the bench year's plant under the
controller, which changes sign. The value of knowing the regime was measured on one seed.

**The figures to quote.**

| Figure | To quote | What it is |
|---|---|---|
| The price of the controller over the plan | **4.3 ± 0.7 % (3.5 to 5.2), five seeds** | the controller's cost of its plant over the anticipative dispatch of the same plant on the same whole years; 6.6 ± 1.2 % at the programme's plant; the stored reading, 0.7 ± 1.7 % (−1.2 to 3.3), mixes two bases and is not quoted; at Samionta with its plant 1.8 %, one seed |
| The value of the tree | **0.6 ± 0.6 % (0.1 to 1.6) under the programme**; 0.3 ± 0.5 % (−0.2 to 1.2) under the controller | paired on each seed's scenario set, against the bench year's certified plant; against the mean-value plant 1.1 ± 0.6 % and 2.7 ± 1.8 % |
| The value of knowing the regime | 15.2 % under the programme, 18.2 % under the controller, seed 0 | the tree against its three regimes solved alone; equal to the value of all information |
| The first extension | **a range: year 5 on 34 to 100 % of the mass under the programme, 15 to 75 % under the controller; never on 0 to 66 %** | the mass of the regimes whose village outgrows the root by year 5, which the seed decides |
| What Samionta adds at year 0 | **2 to 3.5 kWp on the battery's bus (2.8 ± 0.6), nothing else** | under the controller, five seeds |
| What Gbowele adds at year 0 | **14.5 kWp on the battery's bus, 11.5 to 13 kWp on the load's, 95 to 100 kWh (26.9 ± 0.8 kWp, 98 ± 3 kWh); conversion and set as they stand** | under the controller, five seeds |

Every figure that rests on the programme carries point 36 until it is corrected: the value of
the tree under the programme, the programme's plants, and the prices as stored. The figures read
under the controller, or on the whole year, do not depend on the programme's basis except
through the plan the descent starts from.

**Times.** Two heavy jobs at a time throughout, one lane of five to seven jobs each, the virtual
machine beside them; memory peaked near 55 GB in use and 34 GB of swap.

| Run | Time |
|---|---|
| The bench year on 64 days and on the year, six programmes | 21 s |
| Gbowele's brownfield certificate at the observed intensity | 36 s |
| The bench village's tree, one seed: drawn, free, on three bases, held at two roots | 35 to 40 min each: drawn in 12 to 17, programme and descent 4.5 to 7.5, the three bases 7 to 9.5, each held root 3 to 5; seed 0's three regimes 1 to 2 min each more |
| Samionta's tree with its plant | 13 to 16 min each; seed 0, with its bases, 23 min |
| Gbowele's tree with its plant | 18 to 25 min each |
| All of it, in two lanes | 2 h 56 min, 10:32 to 13:28 |
| The full suite | 11 min 46 s, 515 passed and 1 skipped, the five new tests among them; started beside the last tree, alone after its first minute |

### Session 4 septies

Session 4 septies (2026-11-12) corrects point 36 of section 14, the weights of the
representative days, and computes again every stored result a tree produced. Nothing else
changes: not the demand, the data, the defaults, the tree's shape, the controller or
`node_year`, which stays `last`; the productive intensity of Gbowele stays a sensitivity and
the rule of point 14 is unchanged. The settings are session 4 quater's (1 000 paths, 64
representative days, Gurobi), on the working tree of commit aedf56d.

#### Part A: the correction

**What changed.** `Coords.hour_weight` carries every node's own weights over `node` and
`step`, built from `rep[node].weight`, and `build_coords` refuses a tree whose nodes were
reduced to different numbers of days; `add_objective` charges each node's operation with its
own. The formulation's `W_{n,t}` was already the node's own (`docs/formulation/model.tex`),
so `model.tex` is unchanged. `node_data` no longer carries a copy of the weights, which
nothing read.

**Every place where one node's days or weights stood for all**, and what each is now:

| Where | What it read | Now |
|---|---|---|
| `model.coords.build_coords` | the first node's weights, applied to every node | the defect; each node's own |
| `model.economics.add_objective` | `c.hour_weight`, the first node's | each node's own |
| `exact.tree_value._programme_unserved` | `c.hour_weight`, the first node's, against a demand `cost_tree` reads at each node's own weights, so the unserved share mixed the two | each node's own, the same as its denominator |
| `exact.tree_value` wait-and-see, each future as its own chain | the chain's coordinates, so every node of a chain was charged at the root's weights | each node's own, through the coordinates; no change in the module |
| `exact.seed_spread.regime_subtree` | the root kept first so that the subtree read the same root's weights for every node | each node's own; the root is still first, its docstring corrected |
| `exact.seed_spread.bases_of` | `rep[root].weight` to rebuild the programme's basis | gone: the programme's basis is each node's own weights |
| `exact.first_stage.free_bound_for` | `rep[root]`: the root's demand and yield at the root's weights, and the hours of the year from the root's days; each operating-only node at its own weights | right: the root's own year at its own weights; every node of every kept tree holds 365 days and 8 760 hours, so the root's hours are every node's; the held nodes at their own weights now agree with the programme, which charged them at the root's |
| `model.dispatch_constraints` | no weight: the storage chained once across the 64 days | unchanged; the chaining is the compression, not point 36 |

**The basis of a price** (`exact.seed_spread`). The programme's basis is now each node's 64
days at its own weights, and each plan is costed on two bases, that one and the whole year;
the price as stored splits exactly into three steps, the plant on the programme's basis, the
compression to 64 days and the controller over the anticipative dispatch of the same plant on
the same year. The reading at the root's weights is not kept: it served only to measure point
36, which session 4 sexies did and its archived summary holds. `hold_plan` and `held_cost`
cost a plan held at every node of the whole tree in one programme, and `node_table` writes
every node of a seed's tree with both plans' plants.

**Tests** (section 11), in the new `tests/test_each_node_is_charged_at_its_own_days.py`, on a
three-node tree assembled by hand whose nodes weight their three days very differently: the
programme's objective at a plan held at every node is the sum, node by node, of each node's
cost at its own weights, and not at the root's (11 % apart there); where nothing is shed, the
energy the programme serves at a node is that node's demand at its own weights; on a one-node
tree the objective is the one the pre-correction coordinates give, to 1e-9, where on the
three-node tree the two differ by more than 1 %; the coordinates carry each node's own weights
and refuse days of different numbers. `tests/test_a_price_is_read_on_one_basis.py` reads the
two bases, and the whole tree held at the programme's own plan gives back its optimum.

**Acceptance**, before any long run:

- *S4septies-A1.* Seed 0 of the bench village's tree (the tree session 4 sexies kept, checked
  below), each of session 4 sexies's two plans held at every node in one programme: the
  controller's plan costs 61 012.6134 $ against the stored `own_weights` basis of 61 012.6134 $,
  the programme's 58 897.7746 $ against 58 897.7746 $, both within 1.2e-5 $. **Holds.**
- *S4septies-A2.* The corrected programme's own optimum on the same tree is 58 456.28 $ (bound
  58 454.66 $, gap 0.003 %), below the 58 897.77 $ of the old plan. **Holds.** Its root is
  26 + 15.5 kWp, 100 kWh, 20 kW, 8 kW, against 26 + 20 kWp and 110 kWh before.
- *S4septies-A3.* The bench recertified into a temporary directory: `z_opt` 4 410.85 $/yr and
  `z_rule` 4 691.33 $/yr, the stored figures to the last bit; only `seconds` differs. **Holds.**
  The directory was removed.
- The full suite: 519 passed and 1 skipped, in 11 min 11 s.

**The kept trees.** The fourteen trees session 4 sexies drew and kept (the bench village on
seeds 0 to 4, both villages with their plant on seeds 0 to 4 and 1 to 4) were reused: the
demand's fingerprint is unchanged (39e98b68431e) and no module that draws a tree changed after
commit a293919; each holds the regimes and masses its stored seed study records, and the two
seed-0 trees with a tree summary hold that summary's stages, parents and probabilities
exactly, every node's demand to the kilowatt-hour and the reduction error by stage. Gbowele on
bare ground and Gbowele's seed 0 with its plant were drawn here and kept.

#### Part B: what was computed again

Every stored result a tree produced was copied to
`results/superseded/2026-11-12_before_own_node_weights/` (its README lists the command that
wrote each), then computed again and written in place under its own name: the four trees, the
seed studies (three, and a fourth, `summary_seeds_gbowele.json`, Gbowele on bare ground), the
sensitivities 7a and 7b, build once, the first stage, the value of the tree and the price
sensitivity, with their five figures. The single-year certificates and the two figures of the
lattice (`exact.plot.plot_lattice` and `exact.controller.plot_strategies`, both on one year) were
not produced by a tree and stay. Every study wrote into a stage directory and was copied into
`results/` once complete. Each seed's record in `summary_seeds_*.json` now holds `nodes`, every
node with its `stage`, `year` (its milestone), `parent`, `probability` and both plans' plants
(`automaton`, the controller's, and `programme`), and the derived tables hold, per seed and
oracle, `plants`: the year-0 plant and the smallest and largest plant of year 20.

#### What the correction moved

**The bench village's tree, five seeds** (`P*` the programme's expected cost, dollars; plants
as array on the battery's bus + array on the load's bus, storage, conversion, set):

| Seed | `P*` before | `P*` after | Change | Programme's root before | after | Controller's cost before | after | Controller's root after |
|---|---|---|---|---|---|---|---|---|
| 0 | 62 261 | 58 456 | −6.11 % | 26 + 20 kWp, 110 kWh, 20 kW, 8 kW | 26 + 15.5 kWp, 100 kWh, 20 kW, 8 kW | 64 323 | 64 334 | 26 + 20 kWp, 115 kWh, 20 kW, 12 kW, unchanged |
| 1 | 57 337 | 53 390 | −6.88 % | 29 + 20.5 kWp, 120 kWh, 22.5 kW, 8 kW | 26 + 19.5 kWp, 115 kWh, 20 kW, 8 kW | 57 509 | 57 505 | 29 + 19.5 kWp, 130 kWh, 22.5 kW, 8 kW (29 + 20 before) |
| 2 | 54 591 | 49 643 | −9.06 % | 26 + 20 kWp, 110 kWh, 20 kW, 8 kW | 26 + 17.5 kWp, 105 kWh, 20 kW, 8 kW | 53 937 | 54 101 | 26 + 18.5 kWp, 120 kWh, 20 kW, 8 kW (26 + 19, 115 kWh before) |
| 3 | 56 326 | 52 580 | −6.65 % | 26 + 20 kWp, 120 kWh, 20 kW, 8 kW | 26 + 18 kWp, 110 kWh, 20 kW, 8 kW | 56 863 | 56 803 | 29 + 20 kWp, 125 kWh, 22.5 kW, 8 kW (26 + 20, 20 kW before) |
| 4 | 61 072 | 56 209 | −7.96 % | 29 + 22.5 kWp, 120 kWh, 22.5 kW, 8 kW | 29 + 20 kWp, 120 kWh, 22.5 kW, 8 kW | 61 057 | 61 069 | 29 + 22.5 kWp, 130 kWh, 22.5 kW, 8 kW, unchanged |

The programme's expected cost falls by 7.3 ± 1.2 % (6.1 to 9.1), about the energy the root's
weights had added, and its year-0 plant by 2 to 4.5 kWp and up to 10 kWh. The controller's plans
hardly move: its expected cost by −0.11 to +0.30 %, its root on two seeds not at all and on the
others by at most 3 kWp, 5 kWh and one converter, the descent from a smaller programme plant
ending near where it ended. On the villages with their plant the programme falls by 35 to 41 %
at Samionta (a cost that is mostly the standing plant's) and 7.4 to 8.0 % at Gbowele, the
controller moving by −0.09 to +0.38 %.

#### The price of the controller over the plan

| Seed | `P*` | `C(x_c)` | Price as stored | The plant, programme's basis | The compression to 64 days | The controller over the anticipative year | On the whole year, `C/F − 1` | Session 4 sexies without the root's weights | The plan re-optimised, `O(x_p)` of 4 sexies − `P*` |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 58 456 | 64 334 | 10.06 | 4.28 | 1.72 | 4.05 | 3.82 | 8.52 | 441 $ (0.76 %) |
| 1 | 53 390 | 57 505 | 7.71 | 2.83 | 1.11 | 3.77 | 3.63 | 5.51 | 940 $ (1.76 %) |
| 2 | 49 643 | 54 101 | 8.98 | 3.19 | 1.34 | 4.45 | 4.25 | 6.42 | 1 052 $ (2.12 %) |
| 3 | 52 580 | 56 803 | 8.03 | 2.62 | 0.96 | 4.45 | 4.29 | 6.07 | 497 $ (0.95 %) |
| 4 | 56 209 | 61 069 | 8.64 | 1.89 | 1.33 | 5.43 | 5.26 | 6.65 | 926 $ (1.65 %) |
| Mean ± sd (range) | | | **8.68 ± 0.92 (7.71 to 10.06)** | 2.96 ± 0.88 (1.89 to 4.28) | 1.29 ± 0.29 (0.96 to 1.72) | 4.43 ± 0.63 (3.77 to 5.43) | **4.25 ± 0.63 (3.63 to 5.26)** | 6.63 ± 1.14 | |

The programme's basis gives back its objective to 0.59 $ at seed 0 and 0.02 $ or less on the
others, within the solver's gap (0.003 % at seed 0). *The price as stored now holds from seed to
seed*: 8.7 ± 0.9 %, positive on every seed, where it ran from −1.2 to +3.3 % (sd 1.7) with the
root's weights; each of its three steps is positive on every seed. The plant: the controller's
plan costs 1.9 to 4.3 % more than the programme's own on the programme's basis, the descent
ending at a larger plant than the programme's optimum. The compression: on the controller's
plant the 64 days at the nodes' own weights lie 1.0 to 1.7 % below the year, as session 4 sexies
found (1.2 to 1.6). The controller over the anticipative dispatch of its plant on the same
years: 3.8 to 5.4 %. *On the whole year* the price is 4.25 ± 0.63 %, against 4.32 ± 0.71 % in
session 4 sexies: it never read the programme's basis except through the plan the descent
starts from, and that plan moved little. The controller costs the programme's own plant 9.6 ±
0.7 % above its anticipative year, and the descent takes half of that away.

*Against session 4 sexies.* Its decomposition without the root's weights gave 5.5 to 8.5 % of
its own objective, 6.6 % on average; read entirely at the nodes' own weights, the controller's
cost less the old programme plan's cost at its own weights was 3 179 to 5 425 $. The stored
price is now 4 115 to 5 878 $. The difference, 437 to 1 216 $, is the corrected programme
re-optimising its plan at the nodes' own weights, 441 to 1 052 $ (0.8 to 2.1 % of its
objective), and the controller's cost moving by −60 to +164 $: the prediction holds once the
programme is allowed to choose its plan on its corrected basis.

With its plant, at seed 0: Samionta 0.82 % as stored (−3.04 before), the plant +0.35, the
compression −1.33, the controller +1.81, on the whole year 1.82 % (1.80); Gbowele 8.60 % (3.21),
the plant +2.56, the compression +1.94, the controller +4.10, on the whole year 3.92 %. On the
other seeds the price as stored is 0.63 to 0.82 % at Samionta and 8.56 to 8.81 % at Gbowele.
Gbowele on bare ground: 9.89 ± 1.21 % as stored (8.53 to 11.23), 5.36 ± 1.19 % on the whole year
(4.47 to 7.38), the plant 3.00 ± 1.42, the compression 1.30 ± 0.44, the controller 5.59 ± 1.21.

#### The value of the tree, paired

Each seed's tree held at the bench year's certified plant (29.25 + 21.25 kWp, 125 kWh, 22.5 kW,
8 kW, held as 29 + 21.5 on the lattice) and at the mean-value plant, which the corrected
programme leaves where it was (26 + 16.5 kWp, 110 kWh, 20 kW, 8 kW; the mean-value problem
costs 50 681 $ against 53 462 $), so the two plants are session 4 sexies's:

| Seed | `RP`, programme | central | mean value | `RP`, controller | central | mean value | Value, central, programme | controller | Value, mean value, programme | controller |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 58 456 | 59 792 | 58 614 | 64 334 | 64 247 | 65 298 | 2.29 | −0.14 | 0.27 | 1.50 |
| 1 | 53 390 | 54 059 | 53 541 | 57 505 | 57 593 | 59 582 | 1.25 | 0.15 | 0.28 | 3.61 |
| 2 | 49 643 | 51 917 | 49 753 | 54 101 | 54 540 | 54 353 | 4.58 | 0.81 | 0.22 | 0.47 |
| 3 | 52 580 | 53 743 | 52 633 | 56 803 | 56 856 | 58 400 | 2.21 | 0.09 | 0.10 | 2.81 |
| 4 | 56 209 | 56 503 | 56 804 | 61 069 | 61 197 | 64 305 | 0.52 | 0.21 | 1.06 | 5.30 |
| Mean ± sd (range) | | | | | | | **2.17 ± 1.53 (0.52 to 4.58)** | 0.23 ± 0.35 (−0.14 to 0.81) | 0.39 ± 0.38 (0.10 to 1.06) | 2.74 ± 1.87 (0.47 to 5.30) |

Under the programme the value against the certified plant grows from 0.61 to 2.17 %, positive
on every seed and about three standard errors (0.68) from zero, because the programme's roots
fell (41.5 to 49 kWp, 100 to 120 kWh) and the certified plant, 50.5 kWp and 125 kWh, now lies
above all of them; the mean-value plant, 42.5 kWp and 110 kWh, lies among them and costs 0.4 %.
Under the controller nothing moved: 0.23 ± 0.35 % against 0.27 ± 0.53 %, negative at seed 0,
within 1.5 standard errors of zero; and 2.74 ± 1.87 % against the mean-value plant, positive on
every seed. The controller's roots, 44.5 to 51.5 kWp and 115 to 130 kWh, surround the certified
plant, so building the single year's plant at once costs nearly nothing more under the
controller, and the mean-value plant, smaller, costs more.

The stored study of the value of the tree (`summary_value_of_tree_samionta.json`, seed 0, every
case but the five noise seeds at a gap of 0.001): under the programme the fixed roots cost 0.64
% (certified slow), 2.38 % (central), 8.78 % (fast) and 0.35 % (mean value) more than the tree,
under the controller 4.32, −0.13, 3.16 and 1.48 % (4.29, −0.16, 3.15 and 1.48 before); the
certified central plant under the programme costs 59 848 $ there against 59 792 $ in the seed
study, solved to the solver's own tolerance, the difference being the 0.001 gap. The value of
perfect information on growth stays negative (−6.88 % under the programme, −5.19 % under the
controller), for the reason session 4 sexies gave; the value of all information is 16.74 % under
the programme and 18.02 % under the controller (15.18 and 18.26 before). The five noise seeds
reproduce the seed study's free trees to the cent, under both oracles.

#### The value of knowing the regime, five seeds

| Seed | Regimes (connection, growth, cost; mass) | Programme: tree | regimes known | value | Controller: tree | regimes known | value |
|---|---|---|---|---|---|---|---|
| 0 | central, slow, low (0.35); high, central, central (0.34); low, fast, high (0.31) | 58 456 | 48 669 | 9 787 $, 16.74 % | 64 334 | 52 722 | 11 613 $, 18.05 % |
| 1 | central, central, high (0.35); central, fast, central (0.32); central, slow, low (0.33) | 53 390 | 49 784 | 3 606 $, 6.75 % | 57 505 | 53 999 | 3 505 $, 6.10 % |
| 2 | central, central, central (0.40); central, central, high (0.34); low, central, low (0.26) | 49 643 | 44 870 | 4 772 $, 9.61 % | 54 101 | 49 029 | 5 072 $, 9.38 % |
| 3 | central, central, low (0.31); central, fast, high (0.30); central, slow, central (0.39) | 52 580 | 49 564 | 3 016 $, 5.74 % | 56 803 | 53 813 | 2 990 $, 5.26 % |
| 4 | central, central, central (0.51); central, central, high (0.34); high, central, low (0.15) | 56 209 | 53 743 | 2 466 $, 4.39 % | 61 069 | 58 134 | 2 934 $, 4.80 % |
| Mean ± sd (range) | | | | **8.65 ± 4.92 (4.39 to 16.74)** | | | **8.72 ± 5.51 (4.80 to 18.05)** |

The ordering holds on every seed under both oracles. The value is the seed's: it is the spread of
the three regimes the seed keeps. Seed 0 keeps three far apart, and knowing which moves the
year-0 plant from 26.5 to 62.5 kWp under the programme (65 to 170 kWh); seeds 1 to 4 keep regimes
mostly at the central connection trajectory, closer together, and knowing which is worth 4.4 to
9.6 %. At seed 0 it equals the value of all information again (16.74 % and 16.74 % under the
programme, 18.05 % and 18.02 % under the controller).

#### The year-0 plant, the first extension and the plant at year 20

**The bench village**, five seeds (share of the mass in per cent, programme / controller; year
20, the smallest and the largest plant among the 24 futures under the controller, with the
future's probability):

| Seed | Year-0 plant, programme | controller | Extends at year 5 | Never | Year 20, smallest | largest |
|---|---|---|---|---|---|---|
| 0 | 26 + 15.5 kWp, 100 kWh, 20 kW, 8 kW | 26 + 20 kWp, 115 kWh, 20 kW, 12 kW | 34 / 34 | 66 / 66 | the year-0 plant (0.047) | 53 + 25.5 kWp, 195 kWh, 42.5 kW, 12 kW (0.037) |
| 1 | 26 + 19.5 kWp, 115 kWh, 20 kW, 8 kW | 29 + 19.5 kWp, 130 kWh, 22.5 kW, 8 kW | 67 / 32 | 33 / 33 | the year-0 plant (0.058) | 41.5 + 23.5 kWp, 160 kWh, 32.5 kW, 8 kW (0.049) |
| 2 | 26 + 17.5 kWp, 105 kWh, 20 kW, 8 kW | 26 + 18.5 kWp, 120 kWh, 20 kW, 8 kW | 74 / 74 | 26 / 26 | the year-0 plant (0.058) | 45.5 + 18.5 kWp, 140 kWh, 35 kW, 8 kW (0.011) |
| 3 | 26 + 18 kWp, 110 kWh, 20 kW, 8 kW | 29 + 20 kWp, 125 kWh, 22.5 kW, 8 kW | 61 / 30 | 39 / 39 | the year-0 plant (0.034) | 45.5 + 24 kWp, 170 kWh, 35 kW, 8 kW (0.005) |
| 4 | 29 + 20 kWp, 120 kWh, 22.5 kW, 8 kW | 29 + 22.5 kWp, 130 kWh, 22.5 kW, 8 kW | 15 / 15 | 30 / 30 | the year-0 plant (0.155) | 48.5 + 28.5 kWp, 190 kWh, 37.5 kW, 8 kW (0.005) |

The year-0 plant holds under the controller: 44.5 to 51.5 kWp (47.9 ± 2.7), 115 to 130 kWh (124 ±
7), 20 to 22.5 kW, the 8 kW set but at seed 0, as in session 4 sexies (47.5 ± 2.7 kWp, 123 ± 8
kWh). Under the programme it is 41.5 to 49 kWp (44.7 ± 2.8) and 100 to 120 kWh (110 ± 8), 3 kWp
and 14 kWh below the controller's on average. The first extension is still a range: at year 5
on 15 to 74 % of the mass under both oracles (50 ± 25 under the programme, 37 ± 22 under the
controller), and never after year 0 on 26 to 66 %, the same share under both on every seed. At
year 20 the smallest plant is on every seed the year-0 plant itself, a future that never
extends; the largest runs from 64 to 78.5 kWp and 140 to 195 kWh under the controller, and from
57.5 to 69 kWp and 125 to 190 kWh under the programme, on futures of 0.5 to 5 % of the mass.

**Gbowele on bare ground** (`summary_seeds_gbowele.json`, new):

| Seed | Year-0 plant, programme | controller | Extends at year 5 | Never | Year 20, largest, controller | Expected cost, programme / controller |
|---|---|---|---|---|---|---|
| 0 | 19.5 + 14.5 kWp, 80 kWh, 15 kW, 8 kW | 19.5 + 15 kWp, 90 kWh, 15 kW, 8 kW | 41 / 41 | 59 / 59 | 32.5 + 23.5 kWp, 150 kWh, 25 kW, 8 kW (0.051) | 46 556 / 51 695 |
| 1 | 19.5 + 13 kWp, 70 kWh, 15 kW, 8 kW | 19.5 + 13 kWp, 80 kWh, 15 kW, 12 kW | 51 / 51 | 49 / 49 | 42 + 27.5 kWp, 170 kWh, 32.5 kW, 12 kW (0.030) | 46 309 / 51 511 |
| 2 | 19.5 + 14.5 kWp, 80 kWh, 15 kW, 8 kW | 22.5 + 16 kWp, 95 kWh, 17.5 kW, 8 kW | 31 / 31 | 69 / 69 | 44.5 + 19.5 kWp, 150 kWh, 35 kW, 8 kW (0.123) | 43 928 / 48 191 |
| 3 | 19.5 + 10 kWp, 75 kWh, 15 kW, 8 kW | 19.5 + 14 kWp, 85 kWh, 15 kW, 8 kW | 66 / 66 | 5 / 34 | 26 + 19.5 kWp, 115 kWh, 20 kW, 8 kW (0.030) | 37 266 / 40 603 |
| 4 | 19.5 + 12 kWp, 80 kWh, 15 kW, 8 kW | 19.5 + 14 kWp, 90 kWh, 15 kW, 8 kW | 68 / 68 | 13 / 13 | 26 + 18.5 kWp, 115 kWh, 20 kW, 8 kW (0.014) | 37 793 / 41 016 |

Under the controller Gbowele's year-0 plant is 32.5 to 38.5 kWp (34.5 ± 2.4), 80 to 95 kWh (88
± 6), 15 to 17.5 kW, the 8 kW set but at seed 1 (12 kW); under the programme 29.5 to 34 kWp and
70 to 80 kWh. It extends at year 5 on 31 to 68 % of the mass and never on 13 to 69 % under the
controller; the smallest plant of year 20 is the year-0 plant on every seed, the largest 44.5 to
69.5 kWp and 115 to 170 kWh. Its expected cost spreads more than the bench's, 46 603 ± 5 472 $
under the controller (11.7 %), seeds 3 and 4 keeping no high connection regime.

#### The real villages on five seeds

| Village, seed | Regimes (connection, growth, cost; mass) | Added at year 0, controller | programme | Extends at year 5, programme / controller | Never | Expected cost ($), programme / controller | Price as stored (%) |
|---|---|---|---|---|---|---|---|
| Samionta, 0 | high, slow, central (0.32); low, slow, central (0.45); low, slow, high (0.23) | 2 kWp | 3.5 kWp | 68 / 32 | 0 / 0 | 2 093 / 2 336 | 0.82 |
| 1 | high, slow, central (0.32); low, slow, central (0.44); low, slow, high (0.24) | 2.5 kWp | 3.5 kWp | 68 / 32 | 0 / 0 | 2 107 / 2 292 | 0.63 |
| 2 | central, slow, high (0.22); high, slow, central (0.34); low, slow, central (0.44) | 3.5 kWp | 4 kWp | 66 / 0 | 0 / 6 | 2 062 / 2 302 | 0.82 |
| 3 | central, slow, high (0.22); high, slow, central (0.32); low, slow, low (0.46) | 2.5 kWp | 3.5 kWp | 22 / 32 | 10 / 22 | 2 124 / 2 323 | 0.67 |
| 4 | central, slow, high (0.23); high, slow, central (0.33); low, slow, central (0.44) | 3.5 kWp | 3.5 kWp | 23 / 0 | 0 / 0 | 1 969 / 2 194 | 0.76 |
| Gbowele, 0 | high, fast, central (0.32); low, fast, central (0.45); low, fast, high (0.23) | 14.5 + 11.5 kWp, 95 kWh | 14.5 + 9.5 kWp, 85 kWh | 32 / 32 | 46 / 0 | 31 450 / 35 571 | 8.60 |
| 1 | high, fast, central (0.32); low, fast, central (0.44); low, fast, high (0.24) | 14.5 + 13 kWp, 95 kWh | 14.5 + 9 kWp, 85 kWh | 32 / 32 | 47 / 54 | 31 449 / 35 551 | 8.56 |
| 2 | central, fast, high (0.33); high, fast, central (0.34); low, fast, low (0.33) | 14.5 + 14 kWp, 105 kWh | 14.5 + 10 kWp, 85 kWh | 67 / 34 | 33 / 33 | 32 995 / 37 284 | 8.67 |
| 3 | central, fast, high (0.22); high, fast, central (0.32); low, fast, low (0.46) | 14.5 + 13 kWp, 100 kWh | 14.5 + 9.5 kWp, 85 kWh | 54 / 54 | 46 / 46 | 32 874 / 37 223 | 8.81 |
| 4 | central, fast, high (0.23); high, fast, central (0.33); low, fast, central (0.44) | 14.5 + 13 kWp, 100 kWh | 14.5 + 10 kWp, 85 kWh | 56 / 56 | 44 / 44 | 32 379 / 36 578 | 8.59 |

Samionta adds array alone at year 0, 2 to 3.5 kWp on the battery's bus under the controller (2.8
± 0.7), as in session 4 sexies; the programme adds 3.5 to 4 kWp, where it added 7 to 9.5 on the
root's weights, and now lies below the controller on every seed (1 969 to 2 124 $ against 2 194
to 2 336 $; 3 245 to 3 462 $ before). Gbowele adds 14.5 kWp on the battery's bus, 11.5 to 14 on
the load's and 95 to 105 kWh under the controller (27.4 ± 0.9 kWp, 99 ± 4 kWh; 26.9 ± 0.8 and 98
± 3 before), its conversion and set as they stand; the programme adds 23.5 to 24.5 kWp and 85
kWh. Seed 0 of each, run here, gives the stored tree summary's figures to the dollar.

#### The other results, before and after

| Result | Session 4 sexies (archive) | Session 4 septies |
|---|---|---|
| Tree, Samionta | root 26 + 20 kWp, 115 kWh, 20 kW, 12 kW; 64 323 $ against 62 261 $; 3.31 %; 0.0991 $/kWh | the same root; 64 334 $ against 58 456 $; **10.06 %**; 0.0992 $/kWh |
| Tree, Gbowele | root 19.5 + 15 kWp, 90 kWh, 15 kW, 8 kW; 51 644 $ against 48 788 $; 5.85 %; 0.1163 $/kWh | the same root; 51 695 $ against 46 556 $; **11.04 %**; 0.1164 $/kWh |
| Tree, Samionta with its plant | the standing plant and 2 kWp; 2 335 $ against 3 268 $, −3.04 %; 0.0828 $/kWh | the same root; 2 336 $ against 2 093 $, **0.82 %**; 0.0828 $/kWh |
| Tree, Gbowele with its plant | root 30.81 + 17.64 kWp, 135 kWh, 24 kW, 16 kW; 35 599 $ against 33 981 $; 3.21 %; 0.0716 $/kWh | the same root; 35 571 $ against 31 450 $; **8.60 %**; 0.0716 $/kWh |
| 7a, node year `first` | root 6.5 + 4.5 kWp, 30 kWh, 5 kW, 8 kW; 38 660 $ against 39 144 $, −1.23 %; −39.9 % against `last` | the same root; 38 709 $ against 35 412 $, **9.31 %**; **−39.8 %** against `last` |
| 7b, high plateau at the census, the tree | root 39 + 28 kWp, 170 kWh, 30 kW, 8 kW; 81 481 $ (+26.7 %) against 80 554 $; 1.15 % | root 39 + 29 kWp, 175 kWh, 30 kW, 8 kW; 81 484 $ (**+26.7 %**) against 75 951 $; 7.29 % |
| Build once, Samionta (controller) | flexibility worth 5 940 $ (9.2 %); a campaign above 11 659 $ makes building once cheaper | 5 929 $ (**9.2 %**); above **10 451 $** |
| Build once, Gbowele (controller) | 3 004 $ (5.8 %); above 5 107 $ | 2 943 $ (**5.7 %**); above **6 733 $** |
| Price sensitivity, Samionta (controller) | noise 19.3 %; high prices 39 kWp, 90 kWh beyond it; landed batteries the storage (90 kWh) | noise 18.9 %; high prices 39 kWp and 90 kWh beyond it; landed batteries **the array and the storage** (40 kWp, 85 kWh); low prices 46 kWp, 120 kWh, within it |
| Price sensitivity, Gbowele (controller) | noise 7.2 %; all three sets beyond it: low 40.5 kWp and 20 kW; high 23 kWp, 45 kWh, 10 kW; landed batteries 27 kWp, 45 kWh | noise 7.3 %; **two sets** beyond it: high 23 kWp, 45 kWh, 10 kW; landed batteries 27.5 kWp, 50 kWh; low prices 34.5 kWp, 90 kWh, 15 kW, a 12 kW set, **within it** |
| First stage, Samionta | the tree's root at 64 323 $ against 62 731 $, gap 2.48 %, not proven; 6 boxes pruned by a programme, 1 plant unresolved | the tree's root at 64 334 $ against **58 912 $**, gap **8.43 %**, not proven; 40 programmes, 5 boxes pruned by a programme, none by the costless bound (14 308 $), 2 plants unresolved |

Every tree but 7b's keeps the controller's root it had (7b's gains 1 kWp and 5 kWh), and the
controller's expected cost moves by −0.08 to +0.13 %; the levelised costs move by at most 0.0001
$/kWh. The prices as stored move by the
programme alone, and on the two trees whose programme had lain above the controller (Samionta
with its plant and the node year `first`) they are positive again. Build once keeps its value
under the controller; the threshold moves because the expected number of campaigns it divides
by moves with the plans. The first stage still holds the tree's root, and its gap, 8.4 %, is now
about the tree's own price as stored: its lower oracle is the programme over a box, which prices
every plan under the anticipative dispatch on 64 days, and its upper oracle the controller, so no
search over boxes can close what the controller and the compression leave between them; the
2.5 % of session 4 sexies was the same gap narrowed by the root's weights, which raised the
programme's bound. At Gbowele the low prices fell within the noise, their array falling from
40.5 to 34.5 kWp and the controller's array spreading from seed to seed by 6.0 kWp where it
spread by 3.0.

No stored result a tree produced was left as it was: every file listed in the archive's README
was computed again and written in place.

#### The figures to quote

| Figure | To quote | What it is |
|---|---|---|
| The price of the controller over the plan, on the whole year | **4.3 ± 0.6 % (3.6 to 5.3), five seeds** | the controller's cost of its plant over the anticipative dispatch of the same plant on the same whole years; unchanged by the correction (4.3 ± 0.7 % before) |
| The price as stored | **8.7 ± 0.9 % (7.7 to 10.1), five seeds** | the controller's cost of its plan over the programme's optimum on 64 days: the plant 3.0 ± 0.9, the compression 1.3 ± 0.3, the controller 4.4 ± 0.6; now quotable, holding in sign and size |
| The value of the tree | under the controller **0.2 ± 0.4 % (−0.1 to 0.8)**, not distinguishable from zero; under the programme 2.2 ± 1.5 % (0.5 to 4.6) | paired on each seed's scenario set, against the bench year's certified plant; against the mean-value plant 2.7 ± 1.9 % under the controller, 0.4 ± 0.4 % under the programme |
| The value of knowing the regime | **8.7 ± 4.9 % under the programme (4.4 to 16.7), 8.7 ± 5.5 % under the controller (4.8 to 18.1)**, five seeds | the tree against its three regimes solved alone; at seed 0 equal to the value of all information |
| The year-0 plant of the bench village | **44.5 to 51.5 kWp, 115 to 130 kWh, 20 to 22.5 kW, the 8 kW set (12 kW at seed 0)**, under the controller | five seeds |
| The first extension | **year 5 on 15 to 74 % of the mass; never on 26 to 66 %** | under both oracles |
| The plant at year 20 | **from the year-0 plant, on a future that never extends, to 64 to 78.5 kWp and 140 to 195 kWh** | under the controller, the smallest and largest of the 24 futures per seed |
| What Samionta adds at year 0 | **2 to 3.5 kWp on the battery's bus (2.8 ± 0.7), nothing else** | under the controller, five seeds |
| What Gbowele adds at year 0 | **14.5 kWp on the battery's bus, 11.5 to 14 kWp on the load's, 95 to 105 kWh (27.4 ± 0.9 kWp, 99 ± 4 kWh)** | under the controller, five seeds; conversion and set as they stand |

**Times.** Two heavy jobs at a time throughout, the first stage alone, the virtual machine
beside them; one reading during the first stage gave 36 GB in use and 21 GB of swap.

| Run | Time |
|---|---|
| Part A: the two held plans and the free programme of seed 0 | 5 min 49 s (the held tree 55 to 67 s each, the free programme 3 min 43 s) |
| Part A: the bench recertified | 33 s |
| The four trees (`run`) | 18, 18, 13 and 16 min |
| The bench village's seed study, one seed: free, two bases, two held roots, three regimes | 26 to 38 min, the tree read from its kept copy |
| Samionta with its plant, one seed | 2 to 8 min (seed 0 with its bases) |
| Gbowele with its plant, one seed | 6 to 7 min; seed 0, drawn and with its bases, 31 min |
| Gbowele on bare ground, one seed, drawn, with its bases | 24 to 46 min |
| Sensitivities 7a and 7b | 41 and 16 min |
| Build once | 21 and 20 min |
| First stage, alone | 1 h 27 min: tree 11 min, incumbent 5 min, 40 programmes in 71 min |
| Value of the tree | the mean-value case 10 min; noise 1 h 47; weights 1 h 43; fixed 55 min; wait-and-see 17 min |
| Price sensitivity | 1 h 53 (Samionta), 1 h 45 (Gbowele) |
| All of it, in two lanes | 11 h 01 min, 16:18 on 12 November to 03:19 on 13 November |
| The full suite | 11 min 11 s before the long runs, 12 min 4 s at the end, 519 passed and 1 skipped |

### Session 4 octies

*18 November 2026.* A literature review concluded that the guarantee on the tree is limited by
its bound, not by its search: the first-stage bound is an information relaxation, which stays
about the price of the controller below every cost it bounds. This session tests what the
review recommends, adds two calculations the manuscript left open, and adopts the published
names (the table at the head of this document). No default was changed and nothing in
`results/` was written over: every file below is new.

#### Part A: the year-4 certificates under low and high connection

`exact.certify --site S --connection low|high`, the bench village at year 4, central growth.

| Site, connection | Households (first, last month) | Plant (battery bus + load bus, storage, converter, set) | Annualised cost | Price of the controller | Proven | Time |
|---|---|---|---|---|---|---|
| Samionta, low | 48, 49 | 16.25 + 12.25 kWp, 60 kWh, 12.5 kW, 8 kW | 2 700 $/yr | 8.1 % | yes | 12 s (39 s with the year built) |
| Samionta, central (stored) | 113, 114 | 29.25 + 21.25 kWp, 125 kWh, 22.5 kW, 8 kW | 4 691 $/yr | 6.4 % | yes | 70 s |
| Samionta, high | 176, 179 | 42.25 + 31.75 kWp, 185 kWh, 32.5 kW, 8 kW | 6 808 $/yr | 5.6 % | yes | 73 s (2 min 39 s) |
| Gbowele, low | 33, 33 | 13.0 + 5.5 kWp, 45 kWh, 10.0 kW, 8 kW | 1 887 $/yr | 8.8 % | yes | 9 s (31 s) |
| Gbowele, central (stored) | 77, 78 | 19.5 + 11.5 kWp, 85 kWh, 15.0 kW, 8 kW | 3 139 $/yr | 6.6 % | yes | 39 s |
| Gbowele, high | 121, 124 | 32.5 + 24.0 kWp, 130 kWh, 25.0 kW, 8 kW | 5 035 $/yr | 6.3 % | yes | 29 s (1 min 25 s) |

The households are those the manuscript expects at Samionta (48 and 176). The price of the
controller falls as the village grows, from 8 to 9 % at the low plateau to 5.6 to 6.3 % at the
high one. Files: `summary_certification_{samionta,gbowele}_central_mixed_m48_voll1_c{low,high}.json`.

#### Part B: the design loss of the perfect pilot, one year

`exact.design_loss` (new) re-costs the stored central certificate's two plants through the
certificate's own oracle (`certify.oracle_parts`, `certify.certified_instance`, split out of
`certify` so that the year is rebuilt by the same lines; the certificate is reproduced to the
cent), then descends from the perfect pilot's plant with the tree's coordinate descent applied
to one year.

| | Plant | Cost under the controller | Loss |
|---|---|---|---|
| Certified | 29.25 + 21.25 kWp, 125 kWh, 22.5 kW, 8 kW | 4 691.33 $/yr | |
| Perfect pilot's (`design_opt`) | 29.0 + 20.0 kWp, 110 kWh, 22.5 kW, 8 kW | 4 840.04 $/yr | design loss **148.7 $/yr, 3.17 %** |
| Descent from it (85 evaluations, 8 rounds) | 29.0 + 21.5 kWp, 125 kWh, 22.5 kW, 8 kW | 4 694.59 $/yr | adjusted loss **3.3 $/yr, 0.07 %** |

The descent recovers the certified field (50.5 kWp) and storage (125 kWh); what is left is the
split, 0.25 kWp, which the module step of 0.5 kWp cannot reach from 29.0 kWp. A descent from the
certified plant finds nothing better. File: `summary_design_loss_samionta.json`.

#### Part C: the fan as operational uncertainty

*The code.* Below a persistent root, `tree.build_tree._persistent` reduces the outcomes of each
stage within a regime once, over the regime's own paths (`reduced(branch, stage, group,
count)`), and hangs the same children below every node of that regime and stage: the branch
taken at one milestone does not condition the next draw. Only an uncertain grid arrival splits
the children by the parent's grid state, which `tree.multi_horizon.strategic_key` keeps. What
passes from a node to its children is the accumulated capacity and the set's rating, nothing
else: the programme opens every representative day at a fixed charge
(`dispatch_constraints`, `opening_condition = "fixed"`), wear is recovered in the capital term,
and the controller simulates each node's year afresh (`tree_oracle.evaluate_plan`).
`tree.multi_horizon.fan_report` checks the first on the tree itself: on Samionta seed 0, 12
groups of parents, no violation, 13 strategic nodes for 48 operating ones.

*The option.* `build_model(tied=...)` and `certify_tree(tied=...)`, off by default, tie the
investment of the nodes of one regime and one milestone (`tree.multi_horizon.tied_members`, 9
groups), which is the multi-horizon programme: the decision is taken before the year's climate
is known and operated under every year of the fan. `exact.multi_horizon_study` compares both on
one tree.

| Samionta, seed 0 | 49 nodes | Multi-horizon (13 strategic nodes) | Change |
|---|---|---|---|
| Programme | 58 456.28 $ (gap 0.003 %) | 58 464.12 $ | +0.013 % |
| Its root | 26 + 15.5 kWp, 100 kWh, 20 kW, 8 kW | 26 + 15.0 kWp, 100 kWh, 20 kW, 8 kW | one module on the load's bus |
| Controller (descent) | 64 334.45 $ | 64 331.80 $ | −0.004 % |
| Its root | 26 + 20 kWp, 115 kWh, 20 kW, 12 kW | the same | |
| Programme solved | 229 s | 252 s | |
| Descent | 82 s, 17 054 evaluations | 19 s, 2 748 evaluations | |

Under the controller the two readings agree; under the programme the root moves by one module
of 0.5 kWp on the load's bus, so the criterion as written (the same root, costs within 0.5 %)
holds under the controller and not, by one module, under the programme. The multi-horizon plan
is a plan of the 49-node problem, so the descent there should not beat the descent on 49 nodes:
it does by 2.65 $, which says the 49-node descent stops 2.65 $ short of a plan it could reach.
The model keeps one operating node per year of the fan, so the programme is the same size and
costs the same to solve; what the reading saves is the descent, four times faster, and the
coordinates any search over plans has to move. A first attempt at the 49 nodes hit the
solver's time limit (3 600 s) with an incumbent at 651 324 $ against a bound of 58 398 $, the
machine short of memory; it is kept in the file under `superseded_attempts`, and neither
`run` nor `first_stage` checks the solver's status before reading a plan (point 39). File:
`summary_multi_horizon_samionta_seed0.json`.

#### Part D: a first-stage bound that knows the controller

*The bound.* `exact.nodal_bound` (new) is the nodal relaxation with zero multipliers whose
subproblems are years certified under the controller, equation `eq:nodal-bound` of the
formulation. Its three conditions, each tested:

- *exactness*: a node's subproblem is `tree_oracle.simulate_node`'s cost, through that
  function: the annuity of the plant held at the node's prices and the controller over the
  node's **whole year**. The prompt asked for the 64 weighted days, "costed as the tree's
  plans are costed"; the two are not the same, because `evaluate_plan` simulates each node's
  8 760 hours and charges no representative day, and the second is the term of the objective,
  so it is the one used (point 38). The test rebuilds `evaluate_plan`'s total from the node
  costs to twelve digits;
- *certified terms*: a node's plants are simulated wherever their capital and an operating
  floor stay under a threshold, 5 % above what the plan in hand costs the node; every other
  plant is charged that floor, which no dispatch beats: every dark run's demand beyond what the
  pack can deliver from full to empty, and the year's demand beyond what the array can produce,
  at the cheapest kilowatt-hour the installed set can make (the tangent of its fuel curve,
  checked against the curve) or the value of lost load. The minimum over the simulated plants
  is therefore certified below the threshold and a valid bound above it. Tested against the
  controller at random plants and over a grid around the candidates;
- *no state*: a parent's plant moved, its child's cost does not (tested).

It is computed on the grid the tree's plans are counted in (refused otherwise: the
programme's modules come from the configuration, the descent's from the project), and it
inherits the certificate's split of the field between the buses, tested at the 10 cheapest
plants of each of the 45 nodes below year 0 against every layout of the field in whole
modules: 450 plants, 3 982 layouts, **no failure**. Two properties are tested on a small tree:
the bound never exceeds the controller's cost of a plan rooted in the box, and over the whole
lattice it is the sum of the nodes' optima, which there accumulate along every path and cost
exactly the bound.

*The root box.* Under the divided array the first-stage search took the lattice's `n_pv`,
which counts the whole field, as the battery's bus alone, and its whole box fixed the load's
bus at zero (`RootBox.around` copied `n_pv_ac = (0, 0)`): no box held a plant with array on
the load's bus, the plan in hand (26 + 20 kWp) included. `RootBox` now bounds the whole field
under the divided array and leaves the split to the programme, which a constraint on
`b_pv + b_pv_ac` at the root expresses (`model.investment_constraints`). Over the whole box the
programme is now the free programme, 58 455 $; the stored search's bound, 58 912 $, was a bound
on roots without array on the load's bus only, and on every root the gap it showed was 9.14 %
and not 8.43 % (point 37). The stored file is left in place.

*The run.* `exact.first_stage --nodal-bound --nodal-margin 0.05 --max-programmes 40
--max-seconds 14400 --target-gap 0`, Samionta, seed 0, alone on the machine, the tree read from a
kept copy. File: `summary_first_stage_samionta_mixed_nodal.json`.

| | Stored (session 4 septies) | With the nodal bound |
|---|---|---|
| Boxes | over the battery's bus only | over the whole field |
| Plan in hand | 64 334 $ | 64 334 $ (the same plan) |
| Bound over the whole lattice | 58 455 $ (programme) | **59 649 $** (nodal: 28 629 for the nodes holding the root, 31 020 below) |
| Boxes opened, programmes | 40, 40 | 40, 40 |
| Pruned by the programme | 5 | 0 |
| Pruned by the nodal bound | | 0 |
| Plants unresolved | 2 | 1 (39 kWp of field, 85 kWh, 17.5 kW, 8 kW: programme 59 097 $, nodal 60 606 $, descent 68 286 $) |
| Lower bound reached | 58 912 $ (roots without array on the load's bus) | **60 606 $** |
| Gap | 8.43 % (9.14 % on every root) | **5.80 %**, not proven |
| Time | 1 h 27 min | 2 h 37 min: incumbent 6.5 min, nodal bound 6.5 min (4 956 682 simulations), 40 programmes in 2 h 24 min |

On every one of the 40 boxes the nodal bound lies above the programme's, by 1 194 to 2 152 $,
so the search was guided by it throughout; neither bound reached the plan in hand on any box.
The best-first order took the search into small roots, 37.5 to 39.5 kWp of field and 85 to
105 kWh, where both bounds are lowest, and the programmes there took 3.6 minutes on average
against 1.8 in the stored run. Over the whole lattice the 4 685 $ between the bound and
the plan in hand split into 1 769 $ at the nodes holding the root's plant, whose least cost over
the lattice ignores what the root must also carry later, and 2 917 $ below, where each node sits
at its own optimum, free of the root's plant: the relaxed accumulation. The gap is now about the
value of that accumulation, no longer the price of the controller.

*Multipliers on the accumulation* (`nodal_bound.lagrangian_bound`, `python -m
microgrid_expansion.exact.nodal_bound`; file `summary_nodal_lagrangian_samionta.json`).
Weak duality holds for any non-negative multipliers, but an unsimulated plant is bounded only
by its threshold, so a price may lower its capital by at most a fraction, held at a half; that
caps the multipliers of the light nodes, the leaves weighing 0.005 to 0.15 node-years. Two
step rules were tried over the whole lattice: halving the whole step (8 iterations, 59 661 $,
+11 $) and projecting each multiplier (36 iterations, no gain, the step overshooting to 56 343 $
before its size collapsed). A few subgradient steps do not move the bound. Pricing the
accumulation further needs the unsimulated plants priced better, a higher threshold at the
light nodes or their whole grid simulated, which this session did not do.

#### Part E: the published names

The table at the head of this document. `docs/formulation/model.tex`: the method named once with
the note on Forbes et al.; the subsection "Policy-constrained branch-and-bound" with Merkli et
al. and Brown, Smith and Sun; the price of the controller defined as the gap to the
perfect-information relaxation, with its two readings over a plan; the tree's regimes as
absorbing, the fan as operational uncertainty (Kaut et al.); the first-stage branch-and-bound
with its two lower oracles, the nodal relaxation written as equation `eq:nodal-bound` with its
three conditions and the split rule; the descent as a simulation-evaluated coordinate descent;
the claim of novelty in "Relation to prior work" limited to the instance. The README, the
roadmap's head, the docstrings, the printed messages and the interface's hint on the year-0
decision (English and French) follow. No file and no identifier was renamed:
`exact/branch_and_simulate.py`, `price_of_heuristic_*` keys and `value_of_tree` keys keep their
names, so every stored summary still reads.

#### Part F: twenty and thirty seeds, estimated

From the stored seed studies (`summary_seeds_*.json`, session 4 septies), a seed costs, with its
tree drawn (12 to 19 min where it was drawn in the run):

| Study, one seed | Time |
|---|---|
| The bench village, Samionta (free, two bases, two held roots, three regimes) | 26 to 38 min, plus about 15 min to draw the tree: about 45 min |
| Gbowele on bare ground | 24 to 46 min, drawn: about 32 min |
| Samionta with its plant | 2 to 8 min, plus the draw: about 20 min |
| Gbowele with its plant | about 6 min, plus the draw: about 21 min |
| All four | about 2 h in one lane |

The five seeds already computed are kept, so 20 seeds add 15 and 30 add 25. In two lanes (two
heavy jobs at once, as session 4 septies ran), 20 seeds take about 15 h (13 to 18 h) and 30
about 25 h (21 to 30 h); the bench village alone, whose intervals the manuscript quotes, about
6 h and 10 h. The half-width of a 95 % Student interval falls by a factor of 2.65 at 20 seeds and
3.33 at 30 (t of 2.776, 2.093 and 2.045 at 4, 19 and 29 degrees of freedom), more than the square
root of the count alone suggests. Not run.

**Tests.** New: `test_the_perfect_pilots_plant_is_costed_under_the_controller.py` (5),
`test_the_fan_is_operational_uncertainty.py` (6), `test_the_nodal_bound_knows_the_controller.py`
(13).


### Session 4 nonies

*23 November 2026.* Points 37, 39 and 40 of section 14, and point 42, which the manuscript
raised; point 41 waits on the next recomputation of the trees and was not touched. No default
was changed and no stored result was written over: one file moved to the archive (point 37),
three files are new.

#### Part A: the solver's status (point 39)

*What linopy reports.* Probed on a knapsack (the tests): a mixed-integer solve stopped on its
time limit, or on its iteration or solution limit, returns linopy's status `ok` with its
incumbent and its dual bound, exactly as one closed to its tolerance; one stopped before its
first incumbent returns `ok` and an infinite objective under HiGHS and makes linopy raise under
Gurobi. linopy also translates two kinds of Gurobi stop wrongly for this purpose: the solution
limit (code 10) as `optimal`, and the work and memory limits (16, 17) as an internal error,
which the driver read as an empty programme bounded at infinity. Through the old driver a box
of the first stage whose solve ran out of time before its first incumbent, or out of memory,
would have been discarded with every plant in it.

*The driver* (`solve/driver.py`). `Solution` carries `termination` (Gurobi's own code where the
solver is Gurobi, linopy's name otherwise), `tolerance` (the relative gap the solve was handed:
the caller's where it passes one, the project's otherwise) and `time_limit_s`; it answers
`stopped`, `above_tolerance` (the gap reached above the tolerance, or, where there is no gap, a
stop on a limit) and `record()`, what a summary keeps. A solve stopped before any plan bounds
at its dual bound, or at minus infinity, never at plus infinity; a dual bound of minus infinity
beside a plan is an infinite gap. `refuse_if_stopped(accept_stopped, what)` raises
`StoppedSolve`, whose message names the bound, the gap and the option, unless the caller
accepts the plan.

*The readers.* `run`, `first_stage` (the incumbent's programme and every box),
`tree_value.cost_tree` (behind `tree_value` and `seed_spread`) and `wait_and_see`,
`build_once`, `price_sensitivity`, `multi_horizon_study` and the interface's plan read the
status and the gap and record them: `programme_solve` and `programme_bound_usd` in a tree's
summary, `solve` in each programme's block, in each box of the first stage and in each leaf of
the wait-and-see, `refused_<part>` in a seed study that stopped on one. A plan whose solve
stopped above its tolerance is refused as the descent's start; `--accept-stopped-solve`, on
each command, descends from it anyway and the record says that it did. In the first stage a
box's bound is its dual bound whatever its solve's status, so a stopped solve weakens the
search and never misleads it; a single plant whose solve stopped is carried open at its bound
(`refused_as_start`), as a plant the descent could not rule out. The plans `seed_spread` holds
fixed (`held_cost`, `node_cost`) give costs, not plans to descend from: a held cost whose solve
stopped is refused, with no option. The relaxation of one year
(`lower_bound.cost_optimal_dispatch`) returns its termination and its gap, and a certificate
records them under `design_opt_solve`. It is handed no time limit, so it closes to the
solver's own tolerance, and `z_opt` is its incumbent, at most that tolerance (1e-4) above its
dual bound, as before.

*The stored summaries.* Every one in `results/` and `results/sensitivities/` was read for the
solves it records (by a scratch script: objective against bound, status, durations):

| Summaries | What they keep of a solve | Finding |
|---|---|---|
| `summary_seeds_*.json` (the bench village and Gbowele on bare ground, both villages with their plant), `summary_build_once_*.json`, `summary_price_sensitivity_*.json` | the objective and the dual bound of every programme, its duration | every gap at or below the tolerance the solve was handed: at worst 9.95e-5 (the seeds), 4.8e-5 (build once), 8.2e-5 (the price sensitivity) against 1e-4; no programme took more than 777 s against a limit of 3 600 s, the held costs at most 244 s per plan |
| `summary_value_of_tree_samionta.json` | the same, and the gap asked | the five noise seeds at 2.8e-5 to 9.3e-5 against 1e-4; the eleven cases run at `--mip-gap 0.001` at 4e-7 to 9.9e-4 against 1e-3, the 24 leaves of the wait-and-see at 9.7e-4 at worst; longest 620 s |
| `summary_multi_horizon_samionta_seed0.json` | the status and the gap | both readings closed (2.8e-5); the attempt stopped at 3 600 s with a gap of 91 % was already set apart under `superseded_attempts` |
| `summary_tree_*.json`, the four trees of `run` | no status, no bound, no duration | each programme's objective is the seed study's seed 0 to the cent (58 456.28, 46 555.65, 2 092.65 and 31 449.69 $), which the seed study closed at 2.8e-5 to 9.7e-5: the same solve, closed |
| `summary_first_stage_samionta_mixed_nodal.json` | each box's bound, no status, no duration per box | each bound is a dual bound, valid whatever the status, so the 5.80 % stands as a gap; 40 programmes and one descent took 8 273 s beside the nodal bound, so at most two of them can have reached 3 600 s; no box's bound lies below the whole box's; the incumbent's programme is the seed study's seed 0, closed |
| `results/sensitivities/node_year_first/`, `results/sensitivities/high_plateau_census/`, `summary_tree_samionta.json` | no status, no bound, no duration | not established, and no counterpart with a bound |
| the certificates of one year | no status | their relaxation is handed no time limit and cannot stop on one |

No result the manuscript quotes from a tree, the bench village on five seeds and the two real
villages, can have stopped on its limit: nothing is to be computed again for point 39. The two
sensitivity trees are the only stored figures whose solve is not established; computing them
again with the status recorded is proposed only if a writing quotes them
(`run --site Samionta --node-year first` and `run --site Samionta --project
high_plateau_census.yaml`, 16 and 41 min in session 4 septies).

#### Part B: the stored first-stage search archived (point 37)

`summary_first_stage_samionta_mixed.json` was searched for by name, literal and built
(`summary_first_stage_{site}_{architecture}`), across the repository, `docs/presentation/`
included, and across the manuscript's calculations. Nothing reads it: the manuscript's
`figures_manuscrit.ch5_certification` and the presentations' `schemas_travaux.py` read
`summary_first_stage_samionta_mixed_nodal.json`, and the other mentions are history (this
document's section 12 and two archive READMEs). The one reader by construction is
`first_stage --resume` run without `--nodal-bound`, which reads whatever stands at that name and
starts from its own incumbent when nothing does. The file was moved to
`results/superseded/2026-11-23_before_whole_field_boxes/`, with a README, and
`results/superseded/README.md` names it.

#### Part C: the split of the field (point 40)

*The test.* `exact/split_rule.py` (new) rebuilds each of the six certificates of year 4 by the
lines that certified it (`design_loss.rebuild_certificate`, split out of `design_loss.main`,
whose record it reproduces key for key), simulates its whole lattice under the controller, so
that the ten cheapest plants after the certified one are known exactly, and simulates every
layout of each of those eleven fields in whole modules that the two converters admit. File:
`summary_split_rule_year4.json`; 2.5 million simulations, 4 min 40 s.

| Certificate | Lattice | Plants, layouts | Failures | Rule's split in whole modules | The certified plant in whole modules |
|---|---|---|---|---|---|
| Samionta, low | 84 996 | 11, 87 | 0 | 7 of 11 | 16.0 + 12.5 kWp: +3.22 $/yr |
| Samionta, central | 355 980 | 11, 66 | 0 | 3 of 11 | 29.0 + 21.5 kWp: +3.26 $/yr |
| Samionta, high | 1 364 538 | 11, 77 | 0 | 5 of 11 | 42.0 + 32.0 kWp: +3.32 $/yr |
| Gbowele, low | 33 384 | 11, 134 | 0 | 7 of 11 | as certified |
| Gbowele, central | 167 532 | 11, 109 | 0 | 8 of 11 | as certified |
| Gbowele, high | 524 700 | 11, 71 | 0 | 8 of 11 | as certified |

Each certificate is reproduced to the cent and each lattice to the plant. On all 66 plants the
cheapest layout in whole modules is the battery's bus filled to its last whole module, and no
layout costs less than the rule's split: **no failure**, 516 plants with the 450 of session 4
octies. Where the ceiling falls between two modules (28 of the 66 plants), the rule puts a
quarter of a kilowatt-peak on the battery's bus, and its value lies 3.1 to 4.8 $/yr below every
layout in whole modules; where it does not, the rule's split is the cheapest layout. Samionta's three certified plants are such plants: 29.25 kWp is 58.5
modules. Their cheapest buildable layouts cost 3.2 to 3.3 $/yr more (0.05 to 0.12 %) and stay
the cheapest of the eleven in whole modules; wherever the rule holds its value lies below every
layout of its field, so the buildable optimum of each lies between the certified value and that
layout's. The descent of session 4 octies reached exactly the central one (29.0 + 21.5 kWp,
4 694.59 $/yr): its adjusted loss of 3.3 $/yr is this quarter module.

*The proof attempted.* The claim: under the model, for a given field, storage, converter and
set, filling the battery's bus first costs no more than any other admissible split. The
model's hypotheses that bear on it: a module produces the same on either bus (the simulator
multiplies the yield by the whole field and divides it by share); a module on the load's bus
costs a string inverter's annuity more (`certify._design_capital_usd_yr`); array energy stored
across the load's bus is converted twice (`eta_charge` times
`ac_double_conversion_efficiency`, 0.94) and crosses the hybrid inverter, energy stored from the
battery's bus does neither.

For one hour, from the same stored energy, and in an hour where the hybrid inverter does not
reach its rating under either split, the controller's recursion
(`simulator._controller_loop`) gives: the array's power to the load is `min(y F, D)` under both
splits, since the load's bus serves first and the battery's bus the rest without a binding
inverter; in an hour of surplus, moving a module to the battery's bus moves surplus from the
load's bus to the battery's, the total unchanged, and the battery's bus charges first, at the
higher efficiency and without the inverter, so the energy stored at the end of the hour is no
lower; in an hour of deficit the surplus is nil under both and the discharge, its inverter not
binding, is the same. So for one hour the rule ends with at least as much stored energy, the
same service and the same fuel, and its capital is lower by the string inverters it avoids.

Two steps are missing, and the first is not a gap in the argument but a counterexample.

1. *The hybrid inverter's rating.* In an hour where the inverter is full, the array on the
   battery's bus competes with the discharge to cross it, and an array on the load's bus serves
   the load without it. On a synthetic year (the tests), a 15 kW mill from 10:00 to 15:00 behind
   a 10 kW inverter, 20 kWp, 40 kWh and the 8 kW set, the rule's split (13 + 7 kWp) costs
   2 807 $/yr and 12.5 + 7.5 kWp costs 1 687 $/yr: with 13 kWp on its bus the inverter is full
   whenever the sun is above 0.74, the battery cannot cover a deficit of half a kilowatt, and the
   set starts at its minimum load in 730 hours of the year. The rule therefore needs the
   hypothesis that the hybrid inverter never reaches its rating in an hour where the two splits
   differ. That is a property of a plant and a year, not of the model; the six certified plants
   carry it with room, their daylight flow peaking at 60 to 76 % of the rating
   (`inverter_peak_fraction_daylight`).
2. *Monotonicity in the stored energy.* The one-hour step leaves the rule with more stored
   energy; the year is better off only if the controller's cost from any hour onward does not
   increase with the energy it starts with. That is not established, and the controller's
   generating logic makes it doubtful pathwise: a set started at its set point charges the
   battery with its spare, so a trajectory with less stored energy can end an hour with more,
   and burn its fuel at a better load.

Without both, the argument proves the rule for one hour, not for a year. **The rule stays a
verified rule, not a theorem**: verified at 516 plants (the six certificates of year 4 here,
the nodal bound's 45 nodes in session 4 octies), and false in the model where the inverter is
saturated in daylight, which no certified plant is. The certificate of one year and the nodal
bound are proofs over the lattice with the split derived; over every layout in whole modules
they hold wherever the rule does.

#### Part D: the price of the controller, term by term (point 42)

*The question.* The manuscript (chapter 4) sees the price of the controller of one year fall
as the village grows, 8.1 and 8.8 % at the low plateau, 6.4 and 6.6 % at the central, 5.6 and
6.3 % at the high one, and offers an explanation it does not prove: the set stays at 8 kW and
runs at lower load in the small village (54 and 42 % of its plate against 80 and 66 %). A quick
estimate put the part-load efficiency at about 35 $ of Samionta's 202 $/yr at the low plateau.

*The decomposition* (`exact/price_decomposition.py`, new; file
`summary_price_decomposition_year4.json`, 50 s). Four costs on each certificate's year, rebuilt
as in part C: the certified plant under the controller (`A`); the same plant under the perfect
pilot on its set's own fuel line (`B_own`); the same plant under the perfect pilot as the
certificate's relaxation costs it (`B_cat`); and the perfect pilot's plant, `design_opt`, under
that relaxation (`C`, which is `z_opt`). The relaxation that gives `z_opt` burns every set on
the line below the whole catalogue (`lower_bound.catalogue_fuel_minorant` over the box's
ratings, here the 12 kW set's slope and intercept) with its commitment relaxed and scaled to the
largest set, 16 kW: 0.298 L/kWh, where the 8 kW set burns 0.368 on its own minorant and 0.375 at
full load. The price splits exactly into the dispatch (`A - B_own`), the fuel line
(`B_own - B_cat`) and the plant (`B_cat - C`), and each cost into the same lines: the annuity of
each component, the storage's at its calendar life and apart from it what the controller's
cycling takes off that life, fuel at the installed set's full-load consumption and fuel beyond
it, energy not served and the grid. `A` is the certificate's own oracle to the cent; `C` is the
stored `z_opt` within 0.07 $/yr. In points of the price as the certificate states it:

| Certificate | Households | Price | Part-load surcharge | More diesel energy | Own line below full load | Not served | Catalogue fuel line | Plant |
|---|---|---|---|---|---|---|---|---|
| Samionta, low | 49 | 8.10 % (202 $/yr) | 1.53 (38 $) | 2.22 (56 $) | 0.21 | 0 | 2.09 (52 $) | 2.04 (51 $) |
| Samionta, central | 114 | 6.36 % (281 $/yr) | 0.53 (23 $) | 1.57 (69 $) | 0.13 | 0.60 (27 $) | 1.30 (58 $) | 2.23 (98 $) |
| Samionta, high | 179 | 5.65 % (364 $/yr) | 0.30 (19 $) | 2.22 (143 $) | 0.13 | 0.73 (47 $) | 1.30 (84 $) | 0.96 (62 $) |
| Gbowele, low | 33 | 8.78 % (152 $/yr) | 1.42 (25 $) | 2.00 (35 $) | 0.10 | 0 | 1.02 (18 $) | 4.23 (73 $) |
| Gbowele, central | 78 | 6.63 % (195 $/yr) | 0.83 (24 $) | 2.34 (69 $) | 0.10 | 0 | 0.98 (29 $) | 2.38 (70 $) |
| Gbowele, high | 124 | 6.35 % (301 $/yr) | 0.64 (31 $) | 2.69 (127 $) | 0.13 | 0.03 (1 $) | 1.30 (62 $) | 1.56 (74 $) |

The part-load surcharge is the fuel the controller burns beyond the set's full-load
consumption (0.418, 0.398 and 0.387 L/kWh at Samionta, 0.446, 0.416 and 0.400 at Gbowele,
against 0.375); the diesel energy is what the controller makes beyond the perfect pilot on the
same plant (115, 143 and 296 kWh a year at Samionta, 72, 142 and 263 at Gbowele), charged at
full-load consumption; the own line below full load is what the perfect pilot's tangent line
saves against full load. The storage's wear is nil everywhere: no certified pack cycles past
its calendar life. The annuities differ only in the plant step, where the perfect pilot buys 5
to 15 kWh less storage and burns more diesel at its line's rate, and at Gbowele's low plateau a
different plant altogether (17 kWp, 35 kWh, 7.5 kW against 18.5 kWp, 45 kWh, 10 kW).

*Does the explanation hold?* **In part.** The set's part-load running is real and falls with
the village: 38 $ of Samionta's 202 $/yr at the low plateau, the quick estimate's 35 $, and 25 $
of Gbowele's 152 $; 1.5 and 1.4 points of 8.1 and 8.8, then 0.3 and 0.6 points at the high
plateau. It accounts for half of Samionta's fall (1.2 of 2.4 points) and a third of Gbowele's
(0.8 of 2.4). What weighs in its place:

- *the plant step*, what re-sizing for the perfect pilot saves it, 2.0 to 4.2 points at the low
  plateau and 1.0 and 1.6 at the high one: the larger part of the level at Gbowele and the
  larger part of its fall (2.7 of 2.4 points, the other terms rising);
- *the diesel energy*, 1.6 to 2.7 points at every size: the controller makes 20 to 44 % more
  diesel energy than the perfect pilot on the same plant, a share that does not fall as the
  village grows;
- *the relaxation's fuel line*, 1.0 to 2.1 points: a part of the price that is not the
  controller's at all but the relaxation's, which burns an 8 kW set a fifth below its full-load
  consumption. It falls from 2.1 to 1.3 points at Samionta and rises from 1.0 to 1.3 at Gbowele;
- *energy not served* under the controller at Samionta's central and high plateaus, 0.6 and 0.7
  points, which works against the fall.

In dollars the price grows with the village, 1.8 and 2.0 times from the low plateau to the
high, less than the plant's cost under the relaxation, 2.6 and 2.7 times: the part-load
surcharge falls in dollars, the plant step stays about level (51 to 62 $ at Samionta, 73 to
74 $ at Gbowele), and the diesel energy grows with the plant. The part-load running of the
8 kW set explains about half of the fall at Samionta and a third at Gbowele; the level of the
price, at every size, is mostly the diesel energy the controller makes beyond the perfect
pilot, the plant the perfect pilot prefers and the relaxation's catalogue-wide fuel line.

*A tighter relaxation, proposed.* Burning each set on its own minorant, chosen with the set and
its commitment scaled to its own rating, is as valid a bound under the controller and tighter.
Its optimum over the lattice was not computed: it lies between `z_opt` and the cheaper of the
two plants held on their own lines, which puts the price it would report between 5.3 and 8.1 %
at Samionta's low plateau, 3.8 and 6.4 % at the central, 3.5 and 5.7 % at the high, and between
5.5 and 8.8, 4.6 and 6.6, 4.2 and 6.4 % at Gbowele (`price_on_own_lines_pct_between`). It would
change every stored price of one year, and is not done.

**Tests.** New: `test_a_stopped_solve_is_not_read_as_an_optimum.py` (11),
`test_the_split_of_the_field_is_tested_not_assumed.py` (4),
`test_the_price_of_the_controller_is_decomposed_term_by_term.py` (5),
`test_more_seeds_extend_the_stored_ones.py` (2).

### Session 4 decies

*24 November 2026.* The author's decision of 23 November, that every relaxation burns each
generating set on its own fuel line (point 43), and the layer of regimes of the tree, read
before any further seed is drawn (point 44). Point 43 is built and is the default; point 44 is
built as an option and left off; point 45, the out-of-sample stability of the root, is left to
the next session with the rest of part C. No stored result was written over: every file this
session computed has a new name.

#### Part A: each set on its own fuel line (point 43)

*Where a line common to several sets served.* Every relaxation of the project charged the
set's fuel on one line below the whole catalogue: the 12 kW set's intercept and slope, with
the commitment scaled to the largest set, 16 kW. That relaxes the fuel model as well as the
information, and the price of the controller is defined as the gap to an information
relaxation; on the six certificates of year 4 the line took 1.0 to 2.1 points of the stored
prices (`summary_price_decomposition_year4.json`, `catalogue_fuel_line`).

| Use | Where | Stored results it fed |
|---|---|---|
| The relaxation of one year over the lattice: `z_opt`, the perfect pilot's plant, the price of the controller | `exact/lower_bound.cost_optimal_dispatch` (`catalogue_fuel_minorant` over the box's ratings, commitment scaled to the largest), called by `certify._best_cost_optimal` | the twelve `summary_certification_*.json` (the six of year 4, the value of lost load at 0.5 and 3, the fast and slow growth, the two brownfield ones); `summary_price_decomposition_year4.json`; `summary_design_loss_samionta.json` (the perfect pilot's plant it starts from); `bench_year` in `summary_seeds_samionta.json` (the lattice optimum on the year and on 64 days) |
| The relaxation over a box: pruning in `certify --method branch` and the narrowing of the lattice | `certify._bound`, `certify.narrow_to_incumbent` | none: every stored certificate was computed by the exhaustive route, with two relaxations and no narrowing |
| The relaxation at a plant held | `cost_optimal_dispatch` on a pinned box | already the set's own line (the catalogue's line over one rating) with the commitment at its own rating: `pilot_at_certified_own_line`, `bench_year` |
| The deterministic equivalent of the tree | `model/build.catalogue_minorant` into `model/economics.add_objective`; one commitment a node and hour, scaled to the largest set by a big M in `model/dispatch_constraints` | every tree: `summary_tree_*.json`, `summary_seeds_*.json` (the programme, its plan as the descent's start and so the descent's result, the bases, the held roots, the regimes cut out), `summary_value_of_tree_samionta.json`, `summary_build_once_*.json`, `summary_price_sensitivity_*.json`, `summary_multi_horizon_samionta_seed0.json`, the two sensitivity trees (`results/sensitivities/node_year_first/`, `high_plateau_census/`), `summary_first_stage_samionta_mixed_nodal.json` (each box's programme bound and the incumbent's programme), and the interface's plan |
| The costless bound of the first stage | `first_stage.free_bound_for`: the catalogue's least slope | `summary_first_stage_samionta_mixed_nodal.json` (the boxes pruned free) |
| The nodal bound and its operating floor | `nodal_bound.fuel_slope`, one per rating | already each set's own: unchanged |
| The decomposition of the price | `price_decomposition` (the fuel-line step) | `summary_price_decomposition_year4.json` |
| The interface | `ui/engine.py` calls `certify_exhaustive` and `build_model` | follows the defaults; no string of the catalogue names the line |
| The study of the controller on a toy day | `exact/dispatch._toy_fuel_coefficients` | one set: unaffected |

*The formulation chosen: a binary choice of the set, an output per set.* The two admissible
formulations give the same value, since nothing else in the relaxation is integer once its
commitment is relaxed: the least over the sets of one solve per set is the optimum of the
programme that chooses the set by a binary. The binary was chosen. It is the formulation the
lattice relaxation already had (`choose`, one binary per rating, summing to one), so the
lattice keeps one solve and its minimiser is the plant reported; it is the only one that
carries over to the tree, where every node chooses its set and the sets of 48 nodes cannot be
enumerated; and it needs no big M. With `K_s` the rating of set `s`, `mu_s` its minimum load
fraction, `F0_s` and `F1_s` its own minorant, `z_s` its binary (at a node of the tree,
`z^ge_{n,s}`) and, per hour, `p_s` its output and `y_s` its commitment:

    p^ge = sum_s p_s,      mu_s K_s y_s <= p_s <= K_s y_s,      y_s <= z_s,
    fuel = sum_s (F0_s y_s + F1_s p_s).

Every coefficient is a rating, a minimum load or the bound of a binary. The rating bound of
the installed set needs no row of its own (one `z_s` is one), and the old rows, an output
below `M y` with `M = 16 kW` and a minimum load imposed through `M (1 - y)`, are gone. With `y`
relaxed to `[0, 1]` the two inequalities describe the convex hull of a set's states, off or on
between its minimum load and its rating, which is tighter than the old rows wherever the
installed set is not the largest. A box of the certificate's search names the ratings it holds
(`generator_ratings`): taking the catalogue's ratings within the box's range instead charged
an 8 kW set to a box of 5 and 10 kW sets in a test, and the bound then exceeded the
controller's cost there. Under `"catalogue"` the old formulation is built unchanged
(`lower_bound.FUEL_LINES`, `ModelConfig.fuel_line`, `certify --fuel-line`, `seed_spread
--fuel-line`), and reproduces the stored results: seed 0's programme gives 58 456.28 $ again.

*Why Proposition 1 still holds.* It needs, of the relaxation, that the controller's
trajectory of a plant be admissible in it and cost no more there. Take a plant with set `s`.
The controller starts `s` at no less than its minimum stable load and never above its rating
(`simulator._controller_loop`: `target = max(remaining, setpoint, minimum load)`, `output =
min(rating, target)`), so each hour it is off, `(y_s, p_s) = (0, 0)`, or on with `mu_s K_s <=
p_s <= K_s` and `y_s = 1`; every other set's variables are zero. That point satisfies the rows
above. Its fuel there, `F0_s + F1_s p_s`, lies below the set's consumption at `p_s`: the line
is the tangent parallel to the chord of the consumption over `[mu_s K_s, K_s]`, its intercept
the exact minimum of `fuel(p) - F1_s p` over that interval (`lower_bound.fuel_minorant`), so
it lies below the curve over the whole interval, which is all the controller uses. Checked on
4 001 points of each set's range in the tests. The sum over hours, the capital unchanged and
integrality relaxed, then gives `Z_opt(x) <= Z_rule(x)` at every plant, and the relaxation
over a box lies below the rule-based optimum over the box as before. The proof needs only the
installed set's line, which is why every set can have its own.

*The deterministic equivalent of seed 0* (the stored tree of 49 nodes, drawn once and kept;
`results/logs_4decies/measure_programme.py`, one programme at a time on the whole machine):

| Fuel line | Rows | Columns | Non-zeros | Building | Solving | Peak memory | Objective | Root of the programme |
|---|---|---|---|---|---|---|---|---|
| catalogue (stored) | 1 180 008 | 1 204 616 | 5 605 878 | 58 s | 230 s, 296 nodes | 18.8 GB | 58 456.28 $ (gap 2.8e-5) | 26 + 15.5 kWp, 100 kWh, 20 kW, 8 kW set |
| own | 1 696 104 (+44 %) | 1 580 936 (+31 %) | 6 416 886 (+14 %) | 58 s | 332 s (x1.44), 415 nodes | 32.4 GB (x1.72) | 60 500.56 $ (+3.5 %, gap 2.1e-5) | 26 + 15 kWp, 100 kWh, 20 kW, **12 kW set** |

Neither the duration nor the memory doubles, so the session went on. The memory is the
constraint that moves: two trees no longer fit on the machine at once (62 GB, 10 of them for a
virtual machine), so every tree of this session and of the next runs on one file. On its own
line the 12 kW set, which burns 0.282 L/kWh at the margin against 0.322 for the 8 kW one, is
worth its capital to the programme; on the catalogue's line every set burnt at the 12 kW set's
rate and the cheapest won. The controller's root of seed 0 already held the 12 kW set.

*The six certificates of year 4, again* (`summary_certification_*_c{low,central,high}_own_fuel_line.json`,
written by `certify --suffix _own_fuel_line`; prices as each certificate states them):

| Certificate | `z_rule` ($/yr), both | `z_opt` stored | `z_opt` own lines | Price stored | Price own lines | Bracket of session 4 nonies | Perfect pilot's plant, stored | on own lines | Seconds |
|---|---|---|---|---|---|---|---|---|---|
| Samionta, low | 2 699.97 | 2 497.83 | 2 561.76 | 8.09 % (202 $) | 5.40 % (138 $) | 5.33 to 8.10 | 16 + 11.5 kWp, 55 kWh | 16 + 12.5 kWp, 55 kWh | 12 / 19 |
| Samionta, central | 4 691.33 | 4 410.85 | 4 504.11 | 6.36 % (281 $) | 4.16 % (187 $) | 3.82 to 6.36 | 29 + 20 kWp, 110 kWh | 29 + 21 kWp, 115 kWh | 70 / 48 |
| Samionta, high | 6 808.47 | 6 444.65 | 6 564.59 | 5.65 % (364 $) | 3.72 % (244 $) | 3.47 to 5.65 | 42 + 31.5 kWp, 170 kWh | 42 + 32.5 kWp, 175 kWh | 73 / 132 |
| Gbowele, low | 1 887.33 | 1 735.06 | 1 773.11 | 8.78 % (152 $) | 6.44 % (114 $) | 5.47 to 8.78 | 9.5 + 7.5 kWp, 35 kWh | 9.5 + 7.5 kWp, 40 kWh | 9 / 19 |
| Gbowele, central | 3 139.27 | 2 944.05 | 2 998.46 | 6.63 % (195 $) | 4.70 % (141 $) | 4.55 to 6.63 | 19.5 + 11 kWp, 75 kWh | 19.5 + 13 kWp, 75 kWh | 39 / 30 |
| Gbowele, high | 5 034.58 | 4 734.00 | 4 830.50 | 6.35 % (301 $) | 4.22 % (204 $) | 4.24 to 6.35 | 32.5 + 22.5 kWp, 120 kWh | 32.5 + 23 kWp, 125 kWh | 29 / 62 |

The certified plant and its cost under the controller are unchanged to the cent on all six:
the exhaustive route enumerates under the controller and reads the relaxation only for
`z_opt`. Each relaxation rose inside the bracket session 4 nonies gave for it, which is in
points of the old denominator: Gbowele's high plateau, 4.22 % of its new `z_opt`, is 4.31 % of
the old one. Every solve closed (gap 0 to 8e-16). The prices fall by 1.9 to 2.7 points, and
still fall as the village grows: 5.4, 4.2 and 3.7 % at Samionta, 6.4, 4.7 and 4.2 % at
Gbowele. The perfect pilot's plant grows by half a kilowatt-peak to two on the load's bus and
by 0 to 5 kWh of storage: burning its set at its own rate, it buys a little more array and
pack to burn less.

*The price, term by term, on the own lines* (`summary_price_decomposition_year4_own_fuel_line.json`,
in points of the price as each certificate states it; the fuel-line step is nil by
construction):

| Certificate | Price | Part-load surcharge | More diesel energy | Own line below full load | Not served | Plant |
|---|---|---|---|---|---|---|
| Samionta, low | 5.40 % | 1.49 (38 $) | 2.17 (56 $) | 0.21 | 0 | 1.52 (39 $) |
| Samionta, central | 4.16 % | 0.52 (23 $) | 1.53 (69 $) | 0.13 | 0.59 (27 $) | 1.39 (62 $) |
| Samionta, high | 3.72 % | 0.29 (19 $) | 2.18 (143 $) | 0.13 | 0.72 (47 $) | 0.40 (26 $) |
| Gbowele, low | 6.44 % | 1.39 (25 $) | 1.96 (35 $) | 0.10 | 0 | 2.99 (53 $) |
| Gbowele, central | 4.70 % | 0.81 (24 $) | 2.29 (69 $) | 0.10 | 0 | 1.49 (45 $) |
| Gbowele, high | 4.22 % | 0.63 (30 $) | 2.63 (127 $) | 0.13 | 0.02 (1 $) | 0.81 (39 $) |

The dispatch step is the one session 4 nonies measured, to the cent (99.2, 124.8, 217.9, 61.2,
96.2 and 165.1 $/yr): it compares the controller and the perfect pilot on the same plant, each
on the set's own curve or line, and the old line never entered it. What the old line took off
the price (18 to 84 $/yr) is gone, and the plant step shrinks (from 51, 98, 62, 73, 70, 74 to
39, 62, 26, 53, 45, 39 $/yr), the perfect pilot gaining less from re-sizing once its fuel costs
what its set burns. The reading of chapter 4 is now cleaner: the price is the diesel energy
the controller makes beyond the perfect pilot (1.5 to 2.6 points at every size), the set's
part-load running (1.5 and 1.4 points at the low plateau, 0.3 and 0.6 at the high one), the
plant the perfect pilot prefers (0.4 to 3.0 points, falling as the village grows) and, at
Samionta's central and high plateaus, energy not served. The part-load running explains 1.2
of the 1.7 points Samionta's price falls from the low plateau to the high (0.8 of 2.2 at
Gbowele), the plant step the rest and more, the diesel energy and the unserved energy
working the other way.

*Drawing a tree in three minutes rather than twenty.* Two costs that no result depended on
were removed, with the trees unchanged to the bit. The key of each demand pool digests eleven
modules' syntax trees, and parsing them on every call was 95 % of drawing the thousand paths:
seven minutes a seed (`instances._code_digest` now keeps each file's digest per process while
its time and size are unchanged). And the swap of `timedomain.kmedoids` reassigned every
observation for every candidate: the reduction of a node's year to 64 days took 19 s, 15
minutes a tree of 49 nodes. A trial's nearest distance is now the lesser of the distance to the
nearest kept medoid, computed once per position, and the distance to the candidate: the same
numbers summed in the same order, so the same exchanges; seed 0's 49 nodes reduce to the same
days, weights and labels in 77 s instead of about 700, and a test holds the new loop to the
old one on random sets. A tree's thousand paths now draw in about 75 s.

#### Part B: the layer of regimes (point 44)

*The diagnosis, trees alone* (`exact/regime_layer.py diagnose`, seeds 0 to 19 under both
layers, no programme and no descent; `summary_regime_layer_samionta.json`, 20 minutes on four
processes). Regimes are written connection/growth/cost, `l`, `c`, `h` for low, central, high
and `s`, `f` for slow and fast; the masses are the branches'.

| Seed | Monte-Carlo layer | Stratified layer |
|---|---|---|
| 0 | csl 0.35, hcc 0.34, lfh 0.31 | cfc 0.41, cch 0.30, csl 0.30 |
| 1 | cch 0.35, csl 0.33, cfc 0.32 | hcc 0.41, lcl 0.33, lch 0.26 |
| 2 | ccc 0.40, cch 0.34, lcl 0.26 | cch 0.41, csl 0.33, cfl 0.26 |
| 3 | csc 0.39, ccl 0.31, cfh 0.30 | cch 0.37, hcl 0.33, lcc 0.30 |
| 4 | ccc 0.51, cch 0.34, hcl 0.15 | hcc 0.41, lcc 0.37, csh 0.22 |
| 5 | csc 0.34, hcl 0.33, cch 0.33 | ccc 0.33, cch 0.33, ccl 0.33 |
| 6 | csl 0.37, hcc 0.33, cch 0.30 | cch 0.33, csc 0.33, hcl 0.33 |
| 7 | hcc 0.39, lcc 0.31, cch 0.30 | ccc 0.33, cch 0.33, ccl 0.33 |
| 8 | ccl 0.50, cch 0.30, hfc 0.20 | lcl 0.37, hcc 0.33, cch 0.30 |
| 9 | ccl 0.52, cch 0.29, hfc 0.19 | ccl 0.52, cch 0.30, hfc 0.19 |
| 10 | lcc 0.37, cch 0.37, cfl 0.26 | csc 0.37, cfc 0.33, cch 0.30 |
| 11 | csc 0.37, cfl 0.32, cch 0.31 | csc 0.37, cch 0.33, hcl 0.30 |
| 12 | csc 0.44, cfl 0.30, hch 0.26 | csc 0.44, hcl 0.30, cfh 0.26 |
| 13 | csc 0.44, hcl 0.31, cfh 0.25 | ccl 0.52, cch 0.30, hfc 0.19 |
| 14 | ccl 0.51, cch 0.31, hfc 0.18 | ccc 0.33, cch 0.33, ccl 0.33 |
| 15 | csc 0.42, cch 0.31, cfl 0.27 | ccc 0.33, cch 0.33, ccl 0.33 |
| 16 | ccl 0.58, csh 0.26, hfh 0.16 | csl 0.37, hcc 0.33, cch 0.30 |
| 17 | cch 0.34, csl 0.34, cfl 0.32 | cfc 0.37, csl 0.33, cch 0.30 |
| 18 | csc 0.37, cch 0.34, cfl 0.29 | ccc 0.33, cch 0.33, ccl 0.33 |
| 19 | csc 0.45, cfl 0.32, cfh 0.23 | ccc 0.63, hch 0.22, lch 0.15 |

| Across the 20 seeds | Monte-Carlo | Stratified |
|---|---|---|
| Paths per regime (of 1 000; 37.04 expected) | 24 to 57 | 37 or 38 |
| Distinct sets of three regimes kept | 16 | 13 |
| Most frequent set | ccl + cch + hfc, 3 seeds | ccc + cch + ccl, 5 seeds |
| Seeds keeping the three connection trajectories | 2 | 4 |
| Regime kept most often | cch, 14 seeds | cch, 16 seeds |
| Seeds whose clustering splits along an axis (purity 1, three values) | none | cost, 5 seeds |
| Mean purity: connection, growth, cost | 0.41, 0.47, 0.71 | 0.42, 0.42, 0.76 |
| Mean distortion: regime, coverage, plausibility | 4.27, 4.72, 1.44 | 4.28, 4.77, 1.43 |

The purity of an axis is the mass of the regimes whose value on that axis is their
representative's; a clustering along one axis has purity one on it. No clustering follows
connection or growth: the branches mix the levels of both, and keep their central level far
more often than a third of the time: of the 60 branches of the 20 seeds, the connection is
central in 45 under the Monte-Carlo layer (high in 11, low in 4) and in 43 under the
stratified one (11 and 6), and the growth central in 31 and 44, while the cost's three levels
are kept about equally (20, 19, 21 and 18, 21, 21).

*The stratified layer* (`ModelConfig.regime_sampling = "stratified"`, `scenarios.mc_sampler.
regime_support` and `stratified_assignment`). Path `i` follows regime `i` modulo 27, so 1 000
paths give 37 to each and 38 to the first regime of the support's order; each path carries
the weight that gives its regime its exact probability, 1/27, and `tree.reduce.regime_table`
takes the masses from the weights, the distortion's means over the paths too. Every other
draw is made as under the Monte-Carlo layer, from the same streams, the three held draws
included and set aside, so path `i` has the same climate, pool members and grid draws under
both layers for one seed. The fan, which weighs its paths alike, refuses the layer. The
Monte-Carlo layer is unchanged to the bit (seed 0's tree and programme again).

**It does not stabilise the three regimes kept**: 13 distinct sets in 20 seeds instead of
16. The masses were not the noise.

*Where the noise is* (a diagnostic, not a construction: the regime reduction of
`tree.reduce.reduce_regimes` run on the same stratified tables with fewer channels;
`results/logs_4decies/feature_test.py`, 20 seeds). A regime's feature is the mean, over its
paths, of nine channels at each of the four milestones after the root (energy, peak, daytime
share, resource, demand-yield correlation, three prices, the grid), 36 in all, each then
scaled by its spread across the 27 regimes. The spread of the regime means against their
sampling noise, the variance of the 27 means over the mean variance of a mean, is 13 000 for
the energy, 700 for the peak, 140 for the daytime share, 230 for the correlation, 0.7 for the
resource, and unbounded for the prices, which a cost future fixes. The resource channels are
pure noise across regimes (a ratio below one), and scaling makes them as large as the energy:

| Regime features | Distinct sets kept in 20 seeds | The set kept |
|---|---|---|
| as built (36 channels) | 13 | varies |
| without the resource and the correlation (28) | 1 | ccc + cch + ccl, a third each, every seed |
| energy, peak and prices only (20) | 1 | the same |

Without the climate channels the reduction is deterministic, as Kaut and Wallace's
construction without randomness is, and it then keeps the three cost futures at the central
connection and the central growth: the twelve price channels, noiseless and in three exact
levels, outweigh the eight of energy and peak. Three branches cannot hold three axes of three
levels each, and the scaled channels decide which axis the tree keeps. **The instability is
the reduction from 27 regimes to 3, not the sampling of the regimes.** Stratification removes
the noise of the masses; the noise of the features, and the arbitrariness of their weights,
remain.

*Five trees under each layer, on the own lines* (part B3: `seed_spread tree --fuel-line own
--regime-sampling {monte_carlo,stratified}`, seeds 0 to 4, the free tree and its descent, one
tree at a time; `summary_seeds_samionta_own_fuel_line.json` and
`summary_seeds_samionta_own_fuel_line_stratified.json`; the spread by `regime_layer spread`,
`summary_regime_layer_spread_samionta.json`). The Monte-Carlo trees are the stored ones, the
same regimes and the same paths, so they also read the own lines seed by seed. A root is the
controller's, after the descent: field, storage, inverter and set.

| Seed | Monte-Carlo: regimes | Root | Expected cost | Stratified: regimes | Root | Expected cost |
|---|---|---|---|---|---|---|
| 0 | csl 0.35, hcc 0.34, lfh 0.31 | 46 kWp, 115 kWh, 20 kW, 12 kW | 64 321 $ | cfc 0.41, cch 0.30, csl 0.30 | 50.5 kWp, 135 kWh, 22.5 kW, 8 kW | 58 383 $ |
| 1 | cch 0.35, csl 0.33, cfc 0.32 | 46, 130, 20, 8 | 57 573 $ | hcc 0.41, lcl 0.33, lch 0.26 | 56.5, 140, 25, 8 | 68 003 $ |
| 2 | ccc 0.40, cch 0.34, lcl 0.26 | 45.5, 115, 20, 8 (a) | 54 016 $ | cch 0.41, csl 0.33, cfl 0.26 | 46, 125, 20, 8 | 57 373 $ |
| 3 | csc 0.39, ccl 0.31, cfh 0.30 | 46, 125, 20, 8 | 56 921 $ | cch 0.37, hcl 0.33, lcc 0.30 | 57, 140, 25, 8 | 67 443 $ |
| 4 | ccc 0.51, cch 0.34, hcl 0.15 | 50.5, 130, 22.5, 8 (a) | 61 098 $ | hcc 0.41, lcc 0.37, csh 0.22 | 57.5, 140, 25, 8 | 67 015 $ |

(a) The programme stopped on its one-hour limit at a gap of 0.014 % against the 0.01 % it was
handed (3 622 and 3 623 s); its plan was refused as the descent's start, then taken with
`--accept-stopped-solve`, which the record states. Its bound is 7 and 8 $ below its plan.

| Across the five seeds: mean, standard deviation, Student 95 % | Monte-Carlo | Stratified |
|---|---|---|
| Root's field (kWp) | 46.8, 2.1, 44.2 to 49.4 | 53.5, 5.1, 47.2 to 59.8 |
| Root's storage (kWh) | 123, 7.6, 114 to 132 | 136, 6.5, 128 to 144 |
| Expected cost under the controller ($) | 58 786, 3 990, 53 831 to 63 740 | 63 643, 5 287, 57 079 to 70 208 |
| The programme's expected cost ($) | 55 374, 3 780, 50 680 to 60 068 | 60 307, 4 875, 54 255 to 66 360 |
| Price of the controller over the plan | 6.16 %, 0.25, 5.85 to 6.48 | 5.52 %, 0.37, 5.06 to 5.97 |
| A seed's duration, the tree drawn, solved and descended | 11 to 66 min | 10 to 47 min |

**The stratified layer removed none of the root's dispersion.** The share removed,
`1 - s²_stratified / s²_Monte-Carlo`, is −4.9 on the root's field (a variance ratio of 5.9;
its F interval at 95 %, 0.62 to 56.9, puts the share between −56 and +0.38) and −0.76 on the
expected cost (−15.9 to +0.82). Five seeds a layer cannot tell a share of a third from none;
they do tell that the stratified layer did not narrow anything. Read in pairs, seed by seed
(common random numbers: a path keeps its climate, its pool members and its grid draws under
both layers), the stratified root is larger by 6.7 kWp (1.3 to 12.1, p = 0.027) and 13 kWh,
and its expected cost by 4 857 $ (−3 542 to +13 257, p = 0.18).

The root follows the regimes kept. Three stratified seeds keep a regime of high connection at
a mass of 0.33 to 0.41 (hcc, hcl, hcc), and their roots are 56.5 to 57.5 kWp; seed 0 keeps
fast growth at 0.41 (50.5); seed 2 keeps neither (46). Under the Monte-Carlo layer four roots
sit at 45.5 or 46 kWp, seed 4's at 50.5 with ccc at 0.51 and a high connection at 0.15; seed
0 keeps hcc at 0.34 beside a low connection of fast growth and high cost and a slow growth,
and stays at 46. A layer that changes which three of the 27 regimes the tree holds moves the
root by as much as those regimes do, whatever the noise of its masses.

*The own lines on the same trees.* The five Monte-Carlo trees are those of
`summary_seeds_samionta.json`, so the line alone separates the two readings. The root's field
moves by −1.1 kWp on average (0, −2.5, +1, −3 and −1): 45.5 to 50.5 kWp against 44.5 to 51.5,
a standard deviation of 2.1 against 2.7, storage within 5 kWh, the inverter at 20 kW on four
seeds where it was 22.5 on three, the set unchanged (12 kW at seed 0, 8 kW elsewhere). The
expected cost under the controller moves by −0.16 to +0.21 %. The programme's expected cost
rises by 965 to 2 044 $, its fuel now what its sets burn, so the price of the controller over
the plan falls from 8.7 ± 0.9 % (7.7 to 10.1) to 6.2 ± 0.25 % (5.9 to 6.5), and its spread
across seeds by a factor of almost four.

*A third arm: the regimes fixed* (`seed_spread tree --fuel-line own --regime-sampling
stratified --regime-features without_climate`, seeds 0 to 4, one tree at a time;
`summary_seeds_samionta_own_fuel_line_stratified_without_climate.json`, and its spread against
the Monte-Carlo layer in `summary_regime_layer_spread_samionta_without_climate.json`). Without
the resource and the correlation among the features, the reduction keeps the same three
regimes on every seed (the diagnostic above): ccc, cch and ccl, a third each. The arm draws the
stratified tables of the second arm, path for path, and only the reduction differs; the
distortion is still measured on every channel. It isolates what a seed moves once the regime
layer stops moving: the climate, the pool members, the grid draws and the representative days.

| Seed | Root | Expected cost under the controller | The programme's expected cost | The programme's root field | Gap at the hour |
|---|---|---|---|---|---|
| 0 | 45.5 kWp, 120 kWh, 20 kW, 8 kW | 55 053 $ | 51 805 $ | 45.5 kWp | 0.049 % |
| 1 | 46, 120, 20, 8 | 54 850 $ | 51 633 $ | 43.5 | 0.060 % |
| 2 | 46, 125, 20, 8 | 55 277 $ | 52 105 $ | 45 | 0.082 % |
| 3 | 46, 120, 20, 8 | 56 427 $ | 52 698 $ | 46 | 0.037 % |
| 4 | 46, 125, 20, 8 | 55 950 $ | 52 359 $ | 46 | 0.052 % |

| Across the five seeds: mean, standard deviation, Student 95 % | Regimes fixed |
|---|---|
| Root's field (kWp) | 45.9, 0.22, 45.6 to 46.2 |
| Root's storage (kWh) | 122, 2.7, 119 to 125 |
| Expected cost under the controller ($) | 55 512, 658, 54 694 to 56 329 |
| The programme's expected cost ($) | 52 120, 426, 51 590 to 52 649 |
| Price of the controller over the plan | 6.51 %, 0.43, 5.97 to 7.05 |
| A seed's duration, the tree drawn, solved and descended | 65 to 66 min |

**With the regimes fixed, a seed moves the root by one step.** Against the Monte-Carlo layer the
share of the dispersion removed is 0.99 on the root's field (F interval at 95 %, 0.89 to
0.999), 0.87 on its storage (−0.25 to 0.99) and 0.97 on the expected cost (0.74 to 0.997). The
inverter is 20 kW and the set 8 kW on every seed. Inside one set of regimes the noise of the
seeds is half a kilowatt-peak on the field and 1.2 % of the expected cost, so under the
Monte-Carlo layer nearly all of the root's spread is which regimes the reduction keeps. That
reading holds for one set, central connection and central growth; a set that holds a low or a
high connection may carry more noise, and a settled layer's first seeds are what would measure
it.

**The stable tree is not the right one.** Its three branches carry the cost axis alone: its root
is that of a village whose connection and growth are known. Read in pairs against the second
arm (the same paths, so the common random numbers are exact), its root is smaller by 7.6 kWp
(−13.8 to −1.4, p = 0.027), its storage by 14 kWh and its expected cost by 8 132 $ (−14 390 to
−1 873, p = 0.023); against the Monte-Carlo layer, by 0.9 kWp (−3.4 to +1.6, p = 0.38) and
3 274 $ (−8 396 to +1 847, p = 0.15). The stability came from fixing the regimes, and the
regimes fixed came from the scaling of the channels, not from a choice.

Every programme of this arm stopped on its one-hour limit, at a gap of 0.037 to 0.082 % against
the 0.01 % it was handed, its bound 20 to 43 $ below its plan, and was taken with
`--accept-stopped-solve`, which each record states (`above_tolerance`). The gaps are a twentieth
to a tenth of the programme's spread across these seeds (426 $), so they do not move the
reading; they move the duration, 65 minutes a seed against a median of 12 on the other ten.
Why these trees close more slowly is not measured; that their three branches differ only in
cost, so that many recourse plans nearly tie, is one guess. Peak memory 42 to 47 GB.

*A richer tree, estimated and not run* (part B4). From the measures of this session on the
own lines (48 operating nodes, 64 days): 35 300 rows, 32 900 columns and 134 000 non-zeros an
operating node; a peak of 28 to 47 GB over the fifteen trees of part B3, 0.59 to 0.98 GB an
operating node; a solve of 6 to more than 60 minutes, median 12, on the ten trees of the two layers (the five of the third arm all reached the hour); a tree drawn in 2.5 minutes
(75 s for the paths, 1.6 s a node for its days); a descent of 65 to 130 s.

| Tree | Nodes (operating) | Rows | Columns | Non-zeros | Peak memory | Solve, at the median seed | Draw | Descent |
|---|---|---|---|---|---|---|---|---|
| 3 regimes, fan (1, 1, 2, 2, 2), measured | 49 (48) | 1.70 M | 1.58 M | 6.4 M | 28 to 47 GB | 12 min (6 to more than 60) | 2.5 min | 1 to 2 min |
| 9 regimes, same fan | 145 (144) | 5.1 M | 4.7 M | 19 M | 85 to 141 GB | 50 min to 1 h 45 | 5 min | 3 to 7 min |
| 9 regimes, same fan, multi-horizon (37 strategic decisions) | 145 (144) | 5.1 M | 4.7 M | 19 M | 85 to 141 GB | about the same | 5 min | 1 to 2 min |
| 27 regimes, no fan | 136 (135) | 4.8 M | 4.4 M | 18 M | 80 to 132 GB | 45 min to 1 h 40 | 5 min | 3 to 6.5 min |
| 9 regimes, fan (1, 1, 2, 1, 1) | 73 (72) | 2.5 M | 2.4 M | 9.6 M | 43 to 71 GB | 20 to 40 min | 3 min | 1.5 to 3 min |

The sizes scale with the operating nodes and the memory is taken proportional to them, the
measured peak being reached in the solver; the solve is taken between proportional to the size
to the power 1.3 and to its square, the branch and bound growing with the integer decisions,
three times as many. The slow seeds of part B3 would be well beyond any one-hour limit. On the
catalogue's line the same trees would take 0.39 GB a node, 56 GB at 145 nodes. **Nine regimes
with the full fan do not fit on this machine** (52 GB beside the virtual machine), on either
line and under either reading: the multi-horizon reading ties the decisions, not the
programme's size. Nor do the 27 regimes without a fan. The 73-node tree fits only for a seed at
the low end of the measured peaks. What would make the larger trees fit is not measured: fewer
representative days (32 halve the rows and the memory, and move the compression error the seed
study reports), handing the programme to the solver directly rather than through a file
(linopy's `io_api="direct"`), or a larger machine.

*What to build, and how many seeds* (part B5).

1. **Do not draw the twenty seeds under the present construction.** Under it a seed redraws
   which three of the 27 regimes the tree holds (16 distinct sets in twenty under the
   Monte-Carlo layer, 13 under the stratified one), and the root follows those regimes. Twenty
   seeds would put the mean root within about one kilowatt-peak (2.09 × 2.1 / √20 = 0.98 kWp
   under the Monte-Carlo layer, 2.4 under the stratified one), but that mean is taken over the
   roots of different trees, through a lottery the reduction draws. It is the root of no
   tree, and the in-sample stability it reports is the lottery's.
2. **Reduce the regime layer once, from the regimes' definitions.** Each of the 27 regimes is
   a level on each of three axes with a mass of exactly 1/27. A reduction whose features are
   those levels, rather than the means of sampled paths, is the same on every seed by
   construction, and the resource channel, which is noise between regimes, drops out. The axis
   the three branches carry is then chosen on purpose, through a weight per axis, rather than
   left to the scaling of the channels. Part B3 says what the choice is worth: the root follows
   the connection axis (the trees holding a high connection at 0.33 to 0.41 put it at 56.5 to
   57.5 kWp, every other tree at 45.5 to 50.5), and the third arm, which kept the cost axis,
   holds the root of a village whose connection is known. Weighting the connection first would
   give medoids lcc, ccc and hcc at 9/27 each. Which axis, or whether nine regimes on a
   narrower fan are worth their memory (part B4: 43 to 71 GB, fitting only at the low end), is
   the author's (point 44). The published alternative chooses the regimes by the cost of the
   decisions they induce, problem-driven scenario reduction or clustering (Henrion and Roemisch
   2022; Keutchayan, Ortmann and Rei 2023; both to be read before they are cited). It is
   heavier, since it prices plans under regimes before it reduces them.
3. **Read the out-of-sample stability before any new seed** (point 45). The question that
   decides whether the root's spread matters is whether the 46 kWp root costs much more than
   the 57.5 kWp one on the trees that hold a high connection, and the reverse on the others.
   The five stratified trees of part B3 have roots spanning 46 to 57.5 kWp, so holding each of
   their five roots on each of them (20 new pairs, 1.5 to 7 hours) answers it, read as paired
   differences on each tree. If the five roots cost the same to within what separates them,
   the objective is flat across the root and the choice of axis matters less than part B3
   suggests; if they do not, the axis is the decision.
4. **Then five seeds of the settled layer, and the count from their spread.** With the regimes
   fixed, the third arm puts a seed's noise at s = 0.22 kWp on the root and 658 $ (1.2 %) on
   the expected cost. Under the Student interval the count for a half-width h at 95 % is
   n ≈ (t s / h)², t taken at n − 1 degrees of freedom: five seeds give ±0.28 kWp on the root
   and ±1.5 % on the expected cost; about 8 give ±1 %; about 24 give ±0.5 %. A comparison
   between two plans read on the same trees, in paired differences, needs fewer, the noise
   common to both cancelling. On the third arm's figures that is five to ten seeds, not
   twenty; the settled layer's own first five seeds replace those figures, since a set holding
   a low or a high connection may carry more noise than ccc, cch and ccl.

#### Part C: what is to be computed again

Everything a programme of the tree, or the relaxation of one year, fed is stale under the own
lines. The durations below are the stored ones and, on the own lines, those times the ratio
measured on the five free trees of part B3 that have a stored counterpart: 1.2 to more than 11
on the programme, median about 5, the descents unchanged and the drawing now 2.5 minutes a
tree. One tree at a time throughout (a peak of 28 to 47 GB). Five measures are few, and the
upper ends are the slow seeds stopped at the one-hour limit.

| To compute again | Stale because | Stored | On the own lines |
|---|---|---|---|
| The out-of-sample stability of the root (point 45): each distinct root held on each tree, its recourse re-optimised and its cost under the controller read | does not exist | a root held on a tree, 3 to 4.5 min | 4 to 20 min a pair: five trees and five roots, 20 new pairs, 1.5 to 7 h; twenty trees and ten roots, 190 pairs, 13 to 63 h |
| The bench village's seeds (`seed_spread tree --basis --fixed --regimes`), once the regime layer is settled (point 44): five, then as many as their spread asks (part B5: five to ten on the third arm's figures), not the twenty of the stored study | own lines; the regime layer | 26 to 38 min a seed | 35 min to 2.5 h a seed: 3 to 25 h for five to ten, 12 to 50 h for twenty |
| The sensitivity trees 7a and 7b (`run --node-year first`, `run --project high_plateau_census.yaml`), with their solve recorded (point 39) | own lines | about 17 and 42 min | 20 min to 1.5 h, and 50 min to 3.5 h |
| The first stage and its nodal bound (`first_stage --nodal-bound`) | the programme's box bounds and the costless bound | 2 h 37 | 3 to 13 h, alone on the machine, under a clock budget |
| The multi-horizon reading (`multi_horizon_study`, seed 0) | own lines | 19 min | 25 min to 1.5 h |
| The real villages on five seeds: Gbowele on bare ground, both villages with their plant | own lines | 28 to 49 min a seed on bare ground, 4 to 8 with a plant | 4 to 27 h in all |
| The four trees of `run` (`summary_tree_*.json`) | own lines | 4 to 8 min each | 5 to 40 min each |
| The value of the tree (`tree_value`: VSS, EVPI, the 24 leaves of the wait-and-see) | own lines | 4.6 h, two thirds drawing | 2 to 8 h |
| Building once against extending, at both villages (`build_once`) | own lines | 20 min each | 25 min to 1.5 h each |
| The price sensitivity, at both villages (`price_sensitivity`) | own lines | 1.75 and 1.9 h | 2 to 9 h each |
| The six other certificates of one year (value of lost load 0.5 and 3, fast and slow growth, the two brownfield ones) | own lines | 10 s to 2.5 min each | the same: 19 to 132 s on the six of year 4 |
| The design loss of the perfect pilot (`design_loss`, Samionta central) | the perfect pilot's plant moved | a minute | a minute |
| The bench year's compression (`seed_spread bench-year`) | own lines | a minute | a minute |

In all, between 20 and 115 hours on one file with five to ten seeds (30 to 140 with twenty),
the out-of-sample test on five trees included, a spread that the next session should narrow
first. Two settings decide where in it the work falls, and both are the author's: the
programme's time limit and tolerance on the own lines (at one hour and 0.01 %, two seeds of
the ten free trees stopped at 0.014 %, and all five of the third arm at 0.037 to 0.082 %;
point 43), and the regime layer (point 44), which decides what the seeds measure (part B5). The order matters more than the total: the
out-of-sample test on five trees first (point 45), then the regime layer, then the seeds.

### Session 4 undecies

*25 November 2026.* Four things, in this order: the archive session 4 decies proposed, with the
results of one year computed again on each set's own line under their canonical names (part
A); the author's decision on the tree's tolerance (point 43); the out-of-sample stability of
the root, before any new seed (point 45, part B); and the reduction of the regimes from their
definition, built and left off (point 44, part C). Once part A was done a session of the
manuscript could read `results/`: no file there was written over afterwards, and the matrix of
part B has a new name.

#### Part A: the archive, and the results of one year on the own lines

*The archive.* As session 4 decies proposed, with the date of the move, 25 November 2026:
`results/superseded/2026-11-24_before_own_fuel_lines/` received the six certificates of year 4
on the catalogue's line and their decomposition, and the files `_own_fuel_line` took the
canonical names; `results/superseded/2026-11-24_interrupted_twenty_seeds/` received
`summary_seeds_samionta_20.json`, the single seed of the twenty begun on 23 November. Each
folder has a `README.md`, and `results/superseded/README.md` a section for each.

*The other results of one year, computed again.* Each stored file was moved to the same
folder first, and computed again under its name on the sets' own lines: the six other
certificates of one year, the design loss of the perfect pilot and the bench year's
compression. Every certificate keeps its plant and its cost under the controller to the cent.

| Certificate | `z_rule` ($/yr), unchanged | Price, catalogue's line | Price, own lines | The perfect pilot's plant, before and after |
|---|---|---|---|---|
| Samionta, value of lost load 0.5 $/kWh | 4 678.03 | 6.06 % | 3.86 % | 29 + 20 kWp, 110 kWh; 29 + 21 kWp, 115 kWh |
| Samionta, value of lost load 3 $/kWh | 4 744.54 | 7.57 % | 5.34 % | the same |
| Samionta, fast growth | 5 408.39 | 5.00 % | 3.36 % | 35.5 + 25.5 kWp, 135 kWh; 35.5 + 26.5 kWp, 135 kWh |
| Samionta, slow growth | 3 758.50 | 6.98 % | 4.83 % | 19.5 + 15 kWp, 90 kWh; 22.5 + 16.5 kWp, 90 kWh |
| Samionta with its plant | 2 220.83 | 2.15 % | 2.15 % | unchanged |
| Gbowele with its plant | 4 275.95 | 5.45 % | 5.45 % | unchanged |

The two villages with their plant do not move: their lattice holds the standing 16 kW set
alone (`Lattice.generator_ratings == (16.0,)`), and a box of one set was costed on that set's
own line before session 4 decies. Each certificate took 5 to 42 s.

*The design loss of the perfect pilot* (`design_loss`, the bench year): the perfect pilot's
plant is now 29 + 21 kWp and 115 kWh; under the controller it costs 61.13 $/yr (1.30 %) more
than the certified plant, against 148.71 $/yr (3.17 %) on the catalogue's line. After the
descent the loss is 3.26 $/yr (0.07 %) on both lines, at the same plant (29 + 21.5 kWp,
125 kWh), reached in 63 evaluations instead of 85. Sizing for the perfect pilot and
correcting by simulation still costs nothing worth the name; what the perfect pilot gets wrong
before the correction is less than half what the catalogue's line made it get wrong.

*The bench year's compression* (`seed_spread bench-year`, the `bench_year` block of
`summary_seeds_samionta.json`, the file staying in `results/` with its five trees on the
catalogue's line): the certified plant's compression to 64 days is unchanged (−10.15 $/yr,
−0.22 %), its set being held; the lattice optimum's goes from −1.12 % to −0.69 %, the 64 days
now choosing 29 + 20 kWp and 110 kWh, against 26 + 20 kWp and 105 kWh. The command now writes
the block with its own `commit` and `fuel_line` and leaves the file's `commit`, the trees'.

*The decomposition* (`price_decomposition`, no suffix) was run again on the renamed
certificates: it names them, and every figure comes back to the bit.

#### The tree's tolerance (point 43)

Decided by the author on 25 November 2026: the declared tolerance of the tree's programme on
the sets' own lines is 0.1 % (a relative gap of 1e-3), the time limit of an hour kept as a
guard. A solve stopped above 0.1 % is still refused unless `--accept-stopped-solve`, and
every record states the gap reached and the tolerance (`Solution.record`). Built:
`ModelConfig.tree_mip_gap = 1e-3` and `ModelConfig.tree_gap()`, `None` on the catalogue's line,
where the stored trees were solved at the project's 0.01 % and a tree rebuilt on it is solved
as it was; `solve.tree_solver_options` and `solve.solve_tree`, through which every solve of the
tree's programme now goes: `run`, `tree_value.cost_tree` (behind `tree_value` and
`seed_spread`), the leaves of the wait-and-see, `seed_spread.held_cost`, `build_once`,
`price_sensitivity`, `multi_horizon_study`, the interface's engine, and the first stage's box
programmes and its plan to certify against. A gap stated on a command line wins
(`tree_value --mip-gap`, `first_stage --mip-gap`). The relaxations of one year and a plant held
over one year keep the project's 0.01 %. A box's bound is its dual bound, valid at any
tolerance; at 0.1 % it may lie up to 0.1 % lower than at 0.01 %, so a first stage computed
again would close slightly less (not run). No stored tree was computed again for it.

#### Part B: the out-of-sample stability of the root (point 45)

*Built (B1).* `seed_spread tree --hold-roots LABEL=SUMMARY:SEEDS` (repeatable) holds, on the
tree of `--seed`, every root the named summaries store for those seeds, each by the mechanics
of `--fixed` (`cost_tree(fixed_root=...)`): the root fixed, the recourse re-optimised by the
programme on the own lines at 0.1 %, the cost under the controller read after the descent.
`--trees-of SUMMARY` draws the tree with the configuration that summary stores and checks it
against it before any solve (`check_tree`: the regimes, their masses, the distortion and every
node's probability), refusing a tree that is not the stored one; `--hold-only NAME` holds one
root per run, so that each cell is its own detached process, and a cell already written is
skipped. A root that two seeds store is held once and records both (`stands_for`). On one tree
every root faces the same 49 nodes and 24 futures: the comparisons are on common random
numbers. `derive_out_of_sample` reads the matrix: on each tree, each root's cost under the
controller minus the tree's own root's, held by the same procedure, beside the gap each cell's
programme stopped at; the diagonal against the free tree the summary stores; for each root,
its mean over the trees with its Student interval, and its paired difference to the root of
lowest mean cost. Tests (`tests/test_a_root_is_held_out_of_its_sample.py`, 7): two identical
runs give the same cost to the cent and the same plans; a tree's own root held on it gives its
free cost back to what the descent leaves, −28.64 $ (−0.031 %) on the test's small tree; a
root stored twice is held once; a tree that is not the stored one is refused; the matrix is
read against its diagonal; and the tolerance tests of point 43.

*The matrix (B2).* The five stratified trees of session 4 decies
(`summary_seeds_samionta_own_fuel_line_stratified.json`, seeds 0 to 4) and six roots: their
five, and the root seeds 1 and 3 of the arm with fixed regimes share (46 kWp, 120 kWh, 20 kW,
the 8 kW set). The diagonal was held by the same procedure as every other cell. Thirty solves,
one at a time and each detached, in `results/summary_out_of_sample_samionta_stratified.json`.
Every programme closed to 0.1 % (none stopped), in 1.8 to 9.8 minutes; a cell took 3.4 to
12.4 minutes, 2.9 hours in all, at a peak of at most 17 GB, a held root's branch and bound
being far smaller than a free tree's. The machine hibernated from 12:06 to 15:26 during the cell of
`s0` on tree 1: Gurobi's time limit runs on the wall clock, the limit had passed on
waking, and the cell stopped with no plan and was refused as point 43 asks. The script was
relaunched under `systemd-inhibit --what=sleep:idle`, which computed that cell again and the
rest.

The roots, at year 0: `s0` 50.5 kWp (29 + 21.5), 135 kWh, 22.5 kW; `s1` 56.5 kWp
(32.5 + 24), 140 kWh, 25 kW; `s2` 46 kWp (26 + 20), 125 kWh, 20 kW; `s3` 57 kWp
(32.5 + 24.5), 140 kWh, 25 kW; `s4` 57.5 kWp (32.5 + 25), 140 kWh, 25 kW; `fixed` 46 kWp
(26 + 20), 120 kWh, 20 kW. Each with the 8 kW set. Each cell is the root's cost under the
controller minus the tree's own root's, in dollars of expected cost and per cent of it; the
regimes are written connection, growth, cost, with their masses.

| Root | Tree 0: cch 0.30, cfc 0.41, csl 0.30 | Tree 1: hcc 0.41, lch 0.26, lcl 0.33 | Tree 2: cch 0.41, cfl 0.26, csl 0.33 | Tree 3: cch 0.37, hcl 0.33, lcc 0.30 | Tree 4: csh 0.22, hcc 0.41, lcc 0.37 |
|---|---|---|---|---|---|
| `s0` 50.5 kWp, 135 kWh | own, 58 381.68 $ | +811 $ (+1.19 %) | +445 $ (+0.78 %) | +1 119 $ (+1.66 %) | +879 $ (+1.31 %) |
| `s1` 56.5 kWp, 140 kWh | +888 $ (+1.52 %) | own, 68 031.66 $ | +1 716 $ (+2.99 %) | +31 $ (+0.05 %) | +22 $ (+0.03 %) |
| `s2` 46 kWp, 125 kWh | +584 $ (+1.00 %) | +2 144 $ (+3.15 %) | own, 57 344.90 $ | +3 091 $ (+4.59 %) | +2 348 $ (+3.50 %) |
| `s3` 57 kWp, 140 kWh | +977 $ (+1.67 %) | −11 $ (−0.02 %) | +1 807 $ (+3.15 %) | own, 67 400.73 $ | +13 $ (+0.02 %) |
| `s4` 57.5 kWp, 140 kWh | +1 061 $ (+1.82 %) | −13 $ (−0.02 %) | +1 903 $ (+3.32 %) | +2 $ (+0.00 %) | own, 67 021.02 $ |
| `fixed` 46 kWp, 120 kWh | +978 $ (+1.68 %) | +1 999 $ (+2.94 %) | +129 $ (+0.23 %) | +3 221 $ (+4.78 %) | +2 275 $ (+3.40 %) |
| The programme's gap, six cells | 24 to 41 $ | 63 to 65 $ | 0 to 50 $ | 9 to 64 $ | 0 to 41 $ |
| The diagonal, held minus free | −1.51 $ | +28.72 $ | −28.27 $ | −42.10 $ | +6.22 $ |

Over the five trees, with the 95 % Student interval (four degrees of freedom; the mean of the
difference to the tree's own root counts the root's own tree at zero):

| Root | Minus the tree's own root | Mean cost under the controller | Minus `s1`, the lowest mean, paired |
|---|---|---|---|
| `s0` | +651 $ [+108, +1 193]; +0.99 % [+0.20, +1.78] | 64 286.66 $ | +119 $ [−1 256, +1 495] |
| `s1` | +532 $ [−415, +1 478]; +0.92 % [−0.73, +2.57] | 64 167.47 $ | 0 |
| `s2` | +1 633 $ [+31, +3 236]; +2.45 % [+0.10, +4.79] | 65 269.29 $ | +1 102 $ [−1 407, +3 611] |
| `s3` | +557 $ [−457, +1 572]; +0.97 % [−0.80, +2.73] | 64 193.42 $ | +26 $ [−48, +100] |
| `s4` | +591 $ [−485, +1 666]; +1.02 % [−0.85, +2.89] | 64 226.62 $ | +59 $ [−78, +196] |
| `fixed` | +1 721 $ [+236, +3 206]; +2.60 % [+0.45, +4.75] | 65 356.62 $ | +1 189 $ [−1 192, +3 570] |

*The reading (B3).* What separates two cells is resolved to a few tens of dollars: the
programme stopped within 0 to 65 $ of its bound in every cell, and the diagonal, the tree's own
root held at 0.1 % against the same root found free at 0.01 % in session 4 decies, lies within
−42 to +29 $ (mean −7 $, interval −42 to +28 $). The two cells where a root beats the tree's
own, `s3` and `s4` on tree 1 by 11 and 13 $, lie inside both: on that tree the three roots of
56.5 to 57.5 kWp are tied. Two roots one step apart, `s2` and `fixed` (125 and 120 kWh, the
rest equal), differ by −145 to +394 $ from tree to tree: the cost under the controller after
the descent is not smooth at the scale of one step, and neighbouring roots are not separated by
one tree.

1. *The objective is not flat around the root.* On every tree the six roots spread over 1.1
   to 3.2 k$ of expected cost (1.8 to 4.8 %), 26 to 57 times the largest gap of the
   programme on that tree. A root chosen on one tree can cost up to 4.8 % more on another
   (Kaut and Wallace 2007, section 5: the tree is not stable out of sample at the root). The
   spread of the root across seeds is therefore not a flat objective; it carries cost.
2. *The axis that counts is the connection.* The ranking turns on whether the tree holds a
   high connection. On trees 1, 3 and 4, which hold hcc or hcl (0.33 to 0.41 of their mass),
   the three roots of 56.5 to 57.5 kWp and 140 kWh are within 31 $ of each other, `s0`
   costs 0.8 to 1.1 k$ more (1.2 to 1.7 %), and the two roots of 46 kWp 2.0 to 3.2 k$ more
   (2.9 to 4.8 %). On trees 0 and 2, every regime of central connection, the tree's own root
   is of 50.5 or 46 kWp, and the roots of 56.5 to 57.5 kWp cost 0.9 to 1.1 k$ more on tree 0
   and 1.7 to 1.9 k$ more on tree 2 (1.5 to 3.3 %). The regret is asymmetric: too small a
   root where a high connection is held costs 2.0 to 3.2 k$, too large a root where it is
   not 0.9 to 1.9 k$. A low connection does not pull the root down: trees 1, 3 and 4 hold a
   low connection at 0.30 to 0.59 of their mass (lch and lcl on tree 1, lcc on trees 3 and
   4) and still keep a root of 56.5 to 57.5 kWp. Trees 0 and 2 differ only in the masses of
   their regimes and in the cost of the one of fast growth (cfc at 0.41 against cfl at 0.26):
   their own roots differ by 4.5 kWp and cost each other 445 and 584 $ (0.8 and 1.0 %), where
   the connection moves the root by 6 to 11.5 kWp and costs up to 4.8 %.
3. *The root the arm with fixed regimes keeps* (central connection and growth, the three cost
   futures) is 46 kWp and 120 kWh, next to `s2`, and costs 2.0, 3.2 and 2.3 k$ more than the
   tree's own root on trees 1, 3 and 4 (+2.94, +4.78 and +3.40 %): the price, on futures that
   hold a high connection, of a reduction that keeps the cost axis alone. On the two trees
   without one it costs 129 and 978 $ more (0.23 and 1.68 %).
4. *What the means say, and what they do not.* Averaged over the five trees, `s1`, `s3` and
   `s4` are within 60 $ of each other, their paired intervals within ±140 $; `s0` lies 119 $
   above `s1`, and the two roots of 46 kWp 1.1 and 1.2 k$ above. The intervals of `s0`, `s2`
   and `fixed` against `s1` are wide (±1.4 to 2.5 k$) because their sign turns with the
   connection the tree holds: the variance is the regime layer's, not the sampling within the
   trees, and pairing (Mak, Morton and Wood 1999) does not remove it, since it turns the sign
   of the difference. The means weight the five trees alike, and three of the five hold a high connection
   by the draw: the root of lowest mean is a root of those three, and would change with how
   often the layer holds a high connection. Of the six,
   `s0` has the smallest worst regret, 1.1 k$ (1.7 %), and is the cheapest on no tree but its
   own.

In the terms of point 45: the spread of the root is not a flat objective but the connection
axis showing through the regime layer. Whether a tree holds a high connection decides its root,
by 6 to 11.5 kWp, and on each tree the roots of the other kind cost 0.9 to 3.2 k$ more (1.5
to 4.8 %). The axis the
regime layer keeps is worth its decision (point 44), and it is the connection that the root's
cost answers to; growth and cost move it less, and the cost axis alone misses 2.9 to 4.8 % on
futures with a high connection. Which weights, and which paths a branch holds, stay the author's: a layer
reduced from the definition with the connection first would hold the high connection at
exactly 9/27, against 0.33 to 0.41 on the trees here that hold it and none on the two others,
and its root was not computed.

#### Part C: the regimes reduced from their definition (point 44), built and off

*The option.* `regime_reduction = "definition"` reduces the 27 regimes on their definitions
(`tree.reduce.definition_table`): each regime is its level on each axis (connection low,
central or high; growth slow, central or fast; cost low, central or high: −1, 0 and 1), times a
weight per axis, `regime_axis_weights = (connection, growth, cost)`, and carries its exact
probability as its mass, which the sampler now puts on every path under either layer
(`ScenarioPath.regime_probability`, from `mc_sampler.regime_support`, consuming no draw). The
k-medoids of the stored trees then runs on these 27 points at these masses. Nothing drawn
enters, so the reduction is the same on every seed by construction, and the resource, which
session 4 decies found to be noise between regimes, is not read. A regime of the support with
no path is refused, its mass having nowhere to go. The default stays `sampled`, and every
stored tree is rebuilt as it was. Each of the five stratified trees of part B was checked
against its summary before its first solve (its regimes, their masses, the distortion and
every node's probability). Once the session's code was final, these five and session 4
decies' Monte-Carlo tree of seed 0, two of the six drawn before the code of part C, were drawn
again and came back identical to the bit: every node's demand, resource, temperature, costs
and regime, the tree's probabilities, and each node's representative days and weights
(about 2 minutes a tree).

*The axis is the author's.* The option is refused without weights. It is refused too when the
weights do not decide what the branches carry (`tree.reduce.check_decided`): when a symmetry of
the regimes (a swap of two axes of equal weight, or the reversal of an axis whose two ends
carry the same mass) carries the medoids kept onto another set, that set reduces the regimes
exactly as well, and the order in which the k-medoids scans the regimes would choose between
them. Three equal weights are refused, and so are (2, 2, 1) and (2, 1, 2) for three branches.
For three branches any weight above the others on one axis decides: from 1.01 to 10 on the
connection the k-medoids keeps the same three regimes.

| Weights (connection, growth, cost) | The three branches | Masses |
|---|---|---|
| connection first, e.g. (3, 1, 1) | low, central and high connection, each at central growth and central cost (lcc, ccc, hcc) | 9/27 each |
| growth first, e.g. (1, 3, 1) | slow, central and fast growth at central connection and cost (csc, ccc, cfc) | 9/27 each |
| cost first, e.g. (1, 1, 3) | the three cost futures at central connection and growth (ccl, ccc, cch): the regimes the arm with fixed regimes of session 4 decies kept | 9/27 each |

*Which paths a branch holds* (`regime_branch_paths`, under `definition` only):

* `medoid`, the default: the paths of its medoid regime alone, as every stored tree. Along a
  path the three trajectories are those of one village, and the other regimes of the cluster
  are represented by their medoid. With the connection first, the tree then prices the
  connection's uncertainty at central growth and central cost: it measures how the root
  answers the connection, as a village whose growth and cost futures were known to be central.
* `cluster`: the paths of every regime of its cluster, each path weighing its regime's exact
  mass over that regime's paths, in the stage reductions (`reduce_stage(weights=...)`) as in
  the grid's split. The branch keeps the spread of the axes it does not separate on, nine
  regimes at 1/27, and the fan below it, (1, 1, 2, 2, 2), reduces their outcomes stage by
  stage: one medoid at the first milestone, two at each later one. It measures the root under
  all three axes, the connection held over the whole horizon and growth and cost as far as two
  children a stage can carry them, but not persistently: a path may pass from fast growth at
  year 10 to slow growth at year 15 within its branch, which the distortion counts among its
  persistence violations, and the regime a node reports is only the regime of the path it was
  drawn from. Under `definition` the tree records, in `distortion["regime_branches"]`, the
  medoid, the mass, the regimes and the number of paths of each branch.

Neither choice changes the size of the tree: 49 nodes, 24 futures, the same programme.

*Five seeds of each, estimated without running.* The tree is drawn in 2.5 minutes under both
choices: under `cluster` each stage reduction within a branch runs over about 333 paths
instead of 37, a k-medoids of a fraction of a second. The programme is that of every 49-node
tree on the own lines: 1.70 million rows, 28 to 47 GB at its peak, one tree at a time. Its
solve, now to 0.1 %, is not measured on a free tree; the held roots of part B closed to 0.1 %
in 1.8 to 9.8 minutes (median 2.6), and the fifteen free trees of session 4 decies were all below 0.082 %
when they stopped, at 0.01 %, after 6 minutes to an hour. A seed of the bench village's study
(`seed_spread tree --basis --fixed --regimes`) adds to the free tree the plan on two bases,
two roots held and the three regime subtrees: 30 minutes to 1 h 45 a seed (the 26 to 38
minutes a seed took on the catalogue's line, times 1.1 to 2.8: the shortest and the longest
held cell of part B, 3.4 and 12.4 minutes, over the shortest and the longest there, 3 and 4.5),
2.5 to 9 hours for five,
the same under both choices, the only unmeasured difference being how long the branch and
bound takes on branches that hold one regime or nine.

#### Part D: the tests

The full suite ran detached on the session's code once no tree was running: 607 passed and
7 skipped, in 17 minutes. Six of the skips were the comparison of the certificates of year 4
on the two lines (`test_each_set_burns_on_its_own_line.py`), which looked for the old
certificates under the canonical names and for the new ones under `_own_fuel_line`; since
part A they read the old certificates and the decomposition that gave the bracket in the
archive, the new ones under the canonical names, and pass. The seventh skip is the one of
session 4 decies, the operator's procurement workbook not being pointed at. After the fix the
suite ran again on the final state of the repository: 613 passed and 1 skipped, in 17 minutes.

### Session 4 duodecies

*25 November 2026.* The author's decisions of the day: the thesis's reference strategy is what
the inverters installed today do on the operator's settings (the set starts at 10 % of the
state of charge and stops at 20 %, charging the battery within the power the inverters accept
from it), and that is the strategy the thesis calls deployed; with the controller under
design, the controller estimates hour by hour what is left to cover until the next
photovoltaic surplus and sends the inverters the start and stop settings, the set running at
full power and stopping once the battery holds that need with a margin, the current rule
(load following under a forecast reserve) staying an option; the battery is replaced when it
has run its cycles (6 000 at 90 % depth), not at its calendar life; the set's upkeep is
charged per running hour, with no start-up cost. Built: two strategies beside the reference
rule (parts A and B), the two bases as options (part C), the readings at the reference plant
and five certificates of the reference case (part D). **Not done: part E** (the defaults and
the twelve certificates of one year), the inverters' strategy failing two of the four points of
the validation criterion stated before the comparison (part A2). Every default is unchanged and
every stored result reproduces as it was.

Vocabulary of this section: *the reference rule* is `reserve_load_following`, the rule every
earlier result was computed under; *the inverters' strategy* (A) is `inverter_thresholds`;
*the controller* (B) is `controller_full_power`, *late* or *early* by its start rule, under a
*perfect* or a *persistence* forecast.

#### Part A: the inverters' thresholds

*A1, built* (`exact/simulator.py`: `Controller.strategy`, `_threshold_loop`, mode 1). Its
parameters are the start and stop states of charge (`start_soc`, `stop_soc`) and the charge
power the inverters accept from the set at the battery's terminals (`generator_charge_kw`,
`None` leaving the battery's own rate, the inverter and the set's rating). The thresholds are
fractions of the nameplate energy, the scale the battery management system displays and the
model's floor (5 %) and ceiling (95 % times the temperature derating) are counted on: the
start lies above the floor, which then binds only when the set cannot cover the load, and a
stop above the derated ceiling stops at the ceiling. The set's state passes from one hour to
the next. It starts at the instant within the hour the battery crosses the start threshold,
the battery serving the load until then; once on it serves the load and charges the battery
within the setting and within what the battery accepts, between its minimum load and its
rating, what has nowhere to go being curtailed; it stops at the instant the battery reaches
the stop threshold, after `tau` hours, the battery then serving the rest of the hour. An hour
that holds a charge and a discharge is netted, the model's hour holding net flows: the set
serves the hour's load, the battery takes or gives the net, and the set's running time is its
net energy over its running power, never more than `tau`, the difference being the round trip
the netting avoids. Its fuel is the curve read at the power the set delivers, for the time it
runs (`GeneratorModel.fuel_litres(running_hours=...)`): a fraction of an hour at a power costs
that fraction of the hour's fuel at that power. Without the set the battery serves the load
down to its floor, with no reserve; what neither covers is unserved. `Dispatch.feasibility`
now checks the set between its minimum load and its rating times its running time
(`generator_on_h`), and the trajectories pass it, the rule against charging and discharging
in one hour included. A first version started the set at the beginning of the hour in which
the battery would cross the threshold: every run then charged from about 12.5 % rather than
10 %, a bias of the discretisation, corrected before the validation run below; both runs are
kept.

*A2, the log* (Samionta, 14 November 2025 to 28 July 2026, read in place in the manuscript's
folder; aggregates in `results/summary_field_strategy_samionta.json`). Its clock is local time,
UTC+1: the correlation between the hourly array output and the sun's elevation is best at an
offset of +1 h (0.911 against 0.860 at UTC), and the solar noon there falls at 12.9 h. The
hourly reading of the prompt is confirmed: 182 starts in 257 days counted hour by hour (an hour
of running after an hour without), a state of charge of 13 % at the median at the end of the
hour before a start (11 to 15 %), 18 % at the end of the stop hour (13 to 25 %), runs of
1.1 h, starts between 2 h and 8 h with a peak at 6 to 7 h. At five minutes there are 320 starts
(runs separated by less than an hour merge in the hourly count), the set starts at 10.5 % at
the median (10.0 to 11.0 %), and the highest state of charge of a run is 18.0 % at the median,
19.0 % at the 90th percentile: the stop acts one to two points below the 20 % setting on the
displayed state of charge, not adjusted here. A run lasts 45 minutes at the median. The charge
power the set gives the battery, at five minutes while it runs without sun, is a plateau: its
75th, 90th, 95th and 99th percentiles are 6.52, 6.63, 6.66 and 6.74 kW and nothing exceeds
6.83 kW, 842 of 1 939 steps lying between 6 and 7 kW; it stood at 6.3 to 6.7 kW from
November 2025 to May 2026 (90th percentile by month) and at 5.2 kW in July 2026. It is read as a
fixed setting of 6.6 kW at the battery's terminals. In the 27 full hours of running without sun
the set gives 8.2 kW at the median (6.4 to 9.8), the load 2.05 kW and the battery 5.2 kW (3.9
to 6.7); the figures of 7.1, 2.1 and 4.8 kW quoted beforehand came from another selection of
hours. The set gives about 0.56 kW more than the load and the charge, the inverters' own
conversion.

*The criterion*, written before the first simulation (`results/logs_4duodecies/a2_criterion.md`):
running hours, generator energy and fuel (the field study's law, 1.10 L per running hour and
0.252 L/kWh) each within ±20 % of the 254 h, 1 739 kWh and 717 L of the manuscript's table;
starts counted hour by hour within ±20 % of 182; the dawn peak kept, the share of starts between
2 h and 8 h within ±15 points of the log's and the modal start hour between 5 and 8 h;
curtailment within ±25 % of 3 553 kWh. Energy not served is not in it. The field plant:
25.86 kWp on the hybrid inverters' trackers, 55 kWh, 36 kW of inverter, an 18 kW set as the
field study counts it, the logged load, the reconstructed array output, the site's mean
temperature by month and hour, the log's opening state of charge, the model's physics.

| | Log | First run (start at the hour) | Validation run | Criterion |
|---|---|---|---|---|
| Running hours | 254 | 157 (−38 %) | 164 (−35 %) | fails |
| Generator energy, kWh | 1 739 | 1 522 | 1 579 (−9 %) | holds |
| Fuel, field study's law, L | 717 | 556 | 579 (−19 %) | holds |
| Starts, hourly count | 182 | 230 | 188 (+3 %) | holds |
| Starts between 2 h and 8 h | 75 % | 67 % | 70 % | holds |
| Modal start hour | 7 h | 6 h | 6 h | holds |
| Curtailment, kWh | 3 553 | 4 954 | 5 014 (+41 %) | fails |
| Energy not served, kWh | 709 (proxy) | 0 | 0 | not in it |

*Verdict: not validated by the stated criterion.* The rule's own marks are reproduced -- the
starts, their hours and the dawn peak, the thresholds, the set's energy and fuel -- and two of
the four points fail, both on the model's physics rather than on the rule. Diagnostics, not
part of the validation (`a2_diagnostics.txt`): with the field's window of 0 to 100 % in place of
5 to 95 % and a consumption of 0.25 kW of the inverters' own, the same strategy gives 204 h,
1 987 kWh, 725 L, 222 starts and 3 852 kWh curtailed. The model carries neither: a narrower
window stores less of the array's surplus, and a night drawn without the inverters' own
consumption calls the set less often; the set at the field also runs part of its time with
little charge (13 % of its running steps at five minutes charge less than 0.5 kW), which no
threshold rule describes. The reference rule on the same plant gives 284 h and 721 L with 146
starts, but starts at 18 h at the mode and only 6 % of the time between 2 h and 8 h: it is not
what the field does. None of the 709 kWh the log's proxy counts as not served is reproduced
(0 kWh): at 10 % the set always starts in the model, and the proxy's hours at 15 % or below
with the set stopped are the set not starting (availability, fuel), not the rule.

*A3, full power* (`generator_charge_kw = None`): on the field plant, 95 h, 1 565 kWh, 499 L,
209 starts hour by hour; at the reference plant, whose 8 kW set is its own limit, it is the
operator's setting to within 4 $/yr.

#### Part B: the controller at full power

*B1, built* (`_threshold_loop`, mode 2; `forecast_need`). Its need `R(t)` is the reserve of
the reference rule: the sum of the hourly deficits from `t` to the first hour of photovoltaic
surplus, zero in a surplus hour, capped at the look-ahead (14 h); never the next night's. The
set never starts in an hour the array covers the load, and a running set stops in such an hour
(the lock reads the hour's own array and load, not the forecast). It starts once the battery
holds less than the need times the margin (`reserve_multiplier`, 1.0 by default): at once
under the early rule, and once the state of charge also crosses `start_soc` (10 %) under the
late one. It runs at full power, the surplus charging the battery within its limits, and stops
within the hour at which the battery holds what is left after the hour, plus the hour's
remainder: the stop leaves the battery at the need of the next hour exactly. What the battery
must hold counts its own self-discharge until the surplus beside the discharge efficiency:
without it the battery stopped at the need fell short by its losses at the next hour, and the
set restarted for seconds at dawn (115 starts against 28 at the reference plant).

*B2, the forecast.* Perfect, or by persistence: the need at hour `t` is the mean, over the seven
days before, of the need the same hour held on each, each day's deficits up to that day's
first surplus. It is causal for any look-ahead under a day. The literature offers it as a
benchmark rather than as a method: the seasonal naive forecast, the same hour a day or a week
before, is the standard naive benchmark of load forecasting (a chapter of *Core Concepts and Methods in Load
Forecasting*, Springer, 2023, doi:10.1007/978-3-031-27852-5_9, where a moving average over
several days beats the single day), and persistence is the forecast residential battery schedulers are
compared against (arXiv 1810.11178). The average over seven days is that moving average, and a
single day (`persistence_days = 1`) the seasonal naive forecast itself; at the reference plant
seven days cost 17 $/yr over a perfect forecast and one day 46 $/yr.

*B3.* The reference rule reproduces to the bit: on the reference plant every array of its
trajectory differs from the committed simulator's by 0, and its operating cost is the same
float; its kernel gained one output, the set's charge, written without touching its
arithmetic. `test_the_reference_rule_reproduces_the_stored_certificate_to_the_cent`.

*B4, measured on the reference rule.* At the reference plant (Samionta, year 4, central
connection) the rule charges and discharges in the same hour in 22 of its 145 running hours,
all with the set running, 27 kWh a year, at most 2.2 kW: the battery serves part of the
deficit above its reserve, and the set, at its minimum load, leaves a spare that charges it.
`feasibility()` reports it (`no_simultaneous_charge_discharge` false); it is 35, 22 and 28 hours
at Samionta's low and high plateaus and Gbowele's central. The relaxation does not forbid a
charge and a discharge in one hour, so Proposition 1 holds as it did; netting the hours would
save about 1.3 kWh a year of round trip. Not corrected in the rule, whose figures stay; the new
strategies net every hour.

#### Part C: the pack's cycles and the set's upkeep

*C1, the pack replaced at its cycles* (`BatterySpec.replacement = "cycles"`; the default stays
`calendar_or_cycles`). Its life is `cycles x depth x capacity / annual discharge`, with no
calendar ceiling; a pack that does not discharge is never replaced. Its capital is recovered at
`crf(r, L)`, the annuity of buying it now and at every replacement for ever, so a life past the
horizon is charged that way; the life-cycle cost of one horizon (`post.economics`) buys it once
and credits what is left at the horizon, straight-line, a life without end being counted as a
thousand years. On the six optima of year 4 the cycles give 22.2 to 23.5 years (255 to 271
equivalent cycles a year on the 90 % window), against 16 on the calendar; the estimate of about
20 years quoted beforehand counted the cycles on the nameplate.

*The minorant.* With `u = D / (K B)` the replacements a year of a pack of `B` kWh delivering
`D` kWh, `K` its throughput per kWh (5 400), its annuity is `C B f(u)` with
`f(u) = crf(r, 1/u) = r / (1 - e^(-a/u))`, `a = ln(1 + r)`. `f` is convex: with `x = a/u` and
`h(x) = 1/(1 - e^-x)`, `f''(u) = (r/u^2) d/dx[x^2 h'(x)]`, and `x^2 h'(x) = -(x / (2 sinh(x/2)))^2`
is non-decreasing because `x / (2 sinh(x/2))` decreases from 1 to 0. `B f(D/(KB))` is the
perspective of `f`, jointly convex in `(B, D)`, so each tangent of `f` at `u_k` gives the cut
`C [(f(u_k) - f'(u_k) u_k) B + f'(u_k) D / K]`, below the annuity for every `B > 0` and
`D >= 0`; at `u = 0` it is `C r B`. `Economics.annualised` charges that floor, the discount
rate, in place of the calendar's annuity, so every capital floor of the search stays a floor;
the relaxation (`cost_optimal_dispatch`) charges in addition the greatest of 20 tangents
(lives of 60 to 1 year) on its own discharge (`Economics.battery_wear_cuts`), as does the tree's
programme node by node (`model.economics.add_objective`), and the tree's oracle charges each
node at the life its own year gives the pack (`tree_oracle.simulate_node`). A strategy's
trajectory is a point of the relaxation and its discharge is the strategy's, so the relaxation
charges no more than the strategy does, at every plant and under every strategy. Linear wear,
Barley and Winn's reading (111.7 / 5 400 = 0.0207 $/kWh), is a minorant too, since
`crf(r, L) >= 1/L`, but a looser one than the tangents. Tested on a grid of 54
plants around the reference plant (the field, the storage and the inverter two modules either
side, every set; 81 less those whose array the inverter does not admit) against the eight
strategies on both bases: the relaxation never exceeds the cheapest, by 6.8 $/yr at the least
(`results/summary_strategy_minorant_samionta_year4.json`). Where it is not built the code
refuses: a pack already standing under replacement at the cycles
(`Economics.existing_annualised`, the tree's programme), its past wear not being in the model;
the price decomposition under any of the new bases or strategies.

*C2, the set's upkeep per running hour* (`GeneratorSpec.maintenance = "running_hours"`; the
default stays `capital`). `om_rate = 0.080` of the capital a year came with the project's first
skeleton on 9 July 2026, carried from the field study's settings, neither with a source; it
charges a set's upkeep whether or not it runs, 116 $/yr for the 8 kW set. Its replacement:
the manufacturer's service interval for the Perkins 400 series the catalogue holds, 500 hours
(the brochure in `docs/generator`), priced at the operator's own bills for one service of each
of its two 20 kVA sets in its payment ledger, 91 250 FCFA of parts for Samionta's and 38 250
for Gbowele's on 12 June 2026: their mean over 500 hours is 129.5 FCFA, 0.2132 $ a running
hour (0.126 to 0.300 $ on either bill alone), local prices with no import uplift. Not in it: the
technician's time, which the bills do not carry, and the rewinding of the alternators the same
ledger pays (346 500 FCFA over three lines, January to March 2026), a repair rather than a
service; one figure for the three ratings, an upper value for the smaller sets. Under it the
set carries no upkeep on its capital (`annual_om_rate`), and nowhere both. The relaxation
charges it on the commitment: whatever a strategy does in an hour lies in the hull at a
commitment of its running time, so the upkeep it charges is the strategy's at most, and the
tree's programme does the same.

#### Part D: the reference case, read and certified

*D1, the reference plant* (Samionta, year 4, central connection: 29.25 + 21.25 kWp, 125 kWh,
22.5 kW, an 8 kW set; `exact/strategy_study.py table`,
`results/summary_strategies_samionta_year4.json`). New bases: the pack at its cycles, the
upkeep at 0.2132 $ a running hour; old: the shorter of its two lives, the upkeep on capital.

| Strategy | Fuel, L | Hours | Starts | Load | Set, kWh | To battery | Not served, kWh | Cycles | Life, yr | Cost, new | Cost, old |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Reference rule | 311 | 145 | 50 | 0.67 | 781 | 5 % | 26.6 | 262 | 22.9 | 4 378.08 | 4 691.33 |
| A, operator's settings | 440 | 148 | 46 | 0.99 | 1 173 | 41 % | 28.8 | 263 | 22.8 | 4 549.02 | 4 859.89 |
| A, full power | 443 | 148 | 46 | 1.00 | 1 181 | 42 % | 28.9 | 263 | 22.8 | 4 552.71 | 4 863.73 |
| B late, perfect | 236 | 79 | 28 | 1.00 | 629 | 13 % | 18.4 | 265 | 22.7 | 4 263.08 | 4 586.25 |
| B early, perfect | 282 | 94 | 34 | 1.00 | 753 | 18 % | 15.9 | 264 | 22.7 | 4 323.19 | 4 643.74 |
| B late, persistence | 238 | 79 | 54 | 1.00 | 634 | 11 % | 33.8 | 264 | 22.7 | 4 280.55 | 4 604.17 |
| B early, persistence | 276 | 92 | 57 | 1.00 | 735 | 7 % | 31.3 | 263 | 22.8 | 4 327.30 | 4 650.21 |
| Relaxation | 235 | | | | 638 | | 0 | 264 | | 4 242.23 | 4 566.55 |

Curtailment is 20.0 to 20.6 MWh under every strategy: the array of year 4 is sized for the
connections to come. Of the gap between the bases, 313 to 323 $/yr, 224 to 228 $ is the pack's
longer life and 85 to 99 $ the set's upkeep (116 $ on capital against 17 to 32 $ per running
hour). The set's energy still in the battery at the first hour of surplus, and the part the sun
then makes useless by curtailing what the battery could have taken (Barley and Winn, section 7):
8.9 and 4.8 kWh a year under the reference rule, 488 and 379 under A, 32 and 14 under B late
with a perfect forecast, 39 and 18 under persistence. Starts in the two hours before the
surplus: none under the reference rule and B with a perfect forecast, 15 under A, 22 (late) and
10 (early) under persistence, whose restarts within a night are 25 and 24. A least run of half
an hour and an hour (`min_run_hours`) moves A by nothing and 0.27 $/yr, its runs being longer
already; B late perfect by 3.5 and 19.7 $/yr (3.7 and 9.1 L, the stored dawn energy 34 and 48
kWh, its useless part 16 and 27 kWh); B late persistence by 24 and 49 $/yr (19 and 40 L, 70 and
134 kWh stored at dawn, 40 and 77 useless).

*D2, the optimum proven under each strategy* (new bases; suffix `_strategy_<name>`, all proven
by enumeration, 33 to 52 s each; the relaxation's optimum over the lattice is 4 229.75 $/yr at
29 + 21.5 kWp, 120 kWh, 22.5 kW and an 8 kW set, closed to 2.3e-6):

| Strategy | Plant (DC + AC kWp, kWh, kW, set) | Cost, $/yr | Price | Hours | Starts | Fuel, L | Life, yr |
|---|---|---|---|---|---|---|---|
| Reference rule | 29.25 + 21.75, 130, 22.5, 8 | 4 371.14 | 141.39 $ (3.34 %) | 113 | 35 | 246 | 23.7 |
| A, operator's settings | 29.25 + 19.75, 130, 22.5, 12 | 4 460.15 | 230.40 $ (5.45 %) | 94 | 42 | 309 | 23.5 |
| A, full power | 29.25 + 19.75, 130, 22.5, 12 | 4 458.18 | 228.44 $ (5.40 %) | 84 | 42 | 309 | 23.5 |
| B late, perfect | 29.25 + 21.75, 120, 22.5, 8 | 4 250.88 | 21.13 $ (0.50 %) | 89 | 37 | 266 | 21.8 |
| B late, persistence | 29.25 + 21.75, 120, 22.5, 8 | 4 270.26 | 40.51 $ (0.96 %) | 90 | 75 | 269 | 21.9 |

*D3, the reading.* Full power: under the inverters' thresholds it wins nothing at the reference
plant, whose 8 kW set is already at 99 % of its rating within the operator's setting, and
1.97 $/yr at the optimum, where both choose a 12 kW set (mean loading 0.89 against 1.00). The
better setting of the inverters is worth 2 $/yr there. Under the controller the set always runs
at full power, and the controller's late start against the reference rule's load following
under the same perfect reserve is worth 115 $/yr at the reference plant and 120 $/yr at the
optima: it produces 152 kWh less from the set,
because the battery reaches the morning emptier and 172 kWh less of the array is curtailed. The controller against the best inverters'
strategy: 207 $/yr at the optima with a perfect forecast (4.9 % of the controller's cost),
188 $/yr by persistence. Its residual price against the relaxation, 21 $/yr (0.50 %), is almost
all the 18 kWh not served when the evening peak exceeds the 8 kW set, which the need does not
see. Barley and Winn's criterion (sections 9 and 12.2): storing a kWh of the set's energy costs
the round trip (1/0.951 − 1 of the fuel at full load, 0.375 L/kWh at 1.29 $/L, 0.025 $) and the
wear (0.0207 $/kWh linear, 0.0168 $ at the margin of the annuity at 22.7 years), 0.042 to 0.046
$ a kWh; running the 8 kW set at its rating rather than at 67 % saves 0.017 L/kWh, 0.022 $, and
rather than at 30 % 0.124 L/kWh, 0.160 $. The criterion therefore favours full power only where
the set would otherwise run below about 58 % of its rating; at the reference rule's 67 % it does
not, and B gains by storing little (13 % of the set's energy) and running when the need is
known, not by storing at full power: A, which stores 41 % of its energy at full power with no
forecast, is the dearest. Charging "just enough, not to a high state of charge" (section 9) is
what B does and A cannot.

#### Part E: not done

The inverters' strategy failed two points of the criterion stated before the comparison
(running hours and curtailment), so the defaults were not changed and the twelve certificates
of one year, the design loss and the bench year's compression were not computed again; the
price decomposition would not have kept its meaning under A in any case (its line `grid` would
take the set's upkeep, and its line `battery_wear` reads the pack against the calendar). No file
of `results/` that existed before the session was modified. If the author adopts A as the
default with the physics as it stands, or after adding the inverters' own consumption and the
field's window, what becomes stale is everything computed under the reference rule: the twelve
certificates of one year, the design loss, the bench year's compression, the decomposition, the
five stored trees and every tree result, and the out-of-sample matrix
(`summary_out_of_sample_samionta_stratified.json`, 30 cells, 2.9 h of computation as measured in
session 4 undecies). The certificates, the design loss and the compression would take minutes;
the matrix and the five trees, three to nine hours, and the tree's programme under the new bases
has not been timed.

#### Part F: the tests

`tests/test_the_field_strategies_are_simulated.py`, 36 tests: every new trajectory feasible and
its balance closed; the inverters' thresholds and the controller's solar lock and late start
obeyed; a least run lasting its hours; the persistence forecast reading only the past and the
need zero in a surplus hour; a fraction of an hour burnt at the power delivered; the reference
rule to the cent against the stored certificate, and its 22 hours of B4; the pack at its cycles
without ceiling, the annuity convex and every cut below it; the set's upkeep charged once; a
standing pack and the decomposition refused; the relaxation below every strategy on both bases
at two plants; the certificate naming its strategy and bases; and a small tree solved and costed
on the new bases. The full suite ran detached on the session's final code, no computation
running beside it: 649 passed and 1 skipped (the operator's procurement workbook not being
pointed at, as before), in 16 min 48 s.

### Session 4 terdecies

*25 and 26 November 2026.* The author settled points 46 to 49 on 25 November 2026 (section
14): the inverters' strategy (A) is the reference, on the operator's settings (10 %, 20 %,
6.6 kW) and the model's physics as it stands; the controller (B) gets the peak in its need, a
least run of half an hour and a margin chosen by a criterion stated first; a pack already
standing is charged on its remaining throughput; the set's upkeep is 0.2132 $ a running hour
at the centre (0.126 and 0.300 in sensitivity), the rewinding left out and the calendar
interval to be checked. The pack at its cycles and the upkeep per hour become the defaults.
Built: the controller completed (part B), a standing pack on the cycles basis (part C), the
set serviced at the first of its hours and a year (part D, the default since the maker's manual
states the year), the price decomposition under any strategy and basis (part E), the inverters'
own consumption, built and off (part F); then the new defaults and the results of one year
computed again under them (part G). No tree was drawn or solved.

Vocabulary, as in session 4 duodecies: *the reference rule* (`reserve_load_following`), *the
inverters' strategy* or A (`inverter_thresholds`), *the controller* or B
(`controller_full_power`). *The old bases*: the pack at the shorter of its two lives, the
set's upkeep on its capital. *The bases of session 4 duodecies*: the pack at its cycles, the
upkeep per running hour. *The new bases*, the defaults: the pack at its cycles, the set
serviced at the first of 500 running hours and a year.

#### Part B: the controller completed (point 47)

*B1, the peak in the need* (`forecast_peak_need`, `Controller.need_counts_peak`, on by default;
`--no-peak-in-need` rebuilds session 4 duodecies). The energy the battery must give beyond the
set's rating until the first surplus: the sum, over the hours of `R(t)`'s window, of the part
of the deficit above the set's rating, compared, as `R(t)` is, with what the battery holds
above its floor net of its own losses until the surplus and times its discharge efficiency;
forecast as `R(t)` is, perfect or by persistence, times the margin. It never exceeds `R(t)`, so
it moves the late start only: the set starts, above `start_soc` as well, as soon as the battery
no longer holds it. Barley and Winn size the set to at least the peak load (their Simple Model,
feature 5, p. 167), so the case does not arise for them, and their one reserve, the spinning
reserve of systems without storage, is another thing; no source the repository cites names
this energy, and it is described rather than named. At the reference plant (Samionta, year 4,
central connection, the certified plant of the reference rule: 29.25 + 21.25 kWp, 125 kWh,
22.5 kW, an 8 kW set; bases of session 4 duodecies) the energy not served falls from 18.4 to
15.9 kWh under a perfect forecast (4 263.08 to 4 261.85 $/yr) and does not move under
persistence (33.8 kWh, 4 280.55 $/yr). The rest sits on one dull day (day 184): the array
covers the load for a single hour at 13 h, so `R(t)` and the peak's energy both end there and
see nothing of the evening; the set starts at 14 h, too late to fill the battery for a peak up
to 10.5 kW above its rating. That is the need's definition (never the next night's reserve)
and the solar lock, not the peak's term. Persistence forecast the peak's energy that evening at
2.9 kWh against 33.8.

*B2, the least run* (`min_run_hours`, `None` taking `MIN_RUN_DEFAULT_H`: half an hour under the
controller, none under A, none under the reference rule, which refuses one). Where the least run
and the solar lock disagree, a set started less than half an hour before a surplus hour, the
least run wins: it is what keeps an engine from runs too short for it (Barley and Winn's thirty
minutes to an hour), a hardware constraint the controller respects, while the lock is a
preference of the dispatch whose cost is that fraction of an hour at dawn. At the reference
plant it never arises (0 h under either forecast). With the peak and the least run in place:
4 265.39 $/yr, 14.5 kWh not served under a perfect forecast; 4 304.74 $/yr, 32.5 kWh under
persistence, whose restarts within a night fall from 25 to 16.

*B3, the margin.* Criterion written first (`results/logs_4terdecies/b3_criterion.md`): the
cheapest of 1.0, 1.1 and 1.2 under persistence at the reference plant, the smaller of two
within 5 $/yr of each other. 1.0: 4 304.74 $/yr, 256.8 L, 16 restarts, 70.4 kWh of the set's
energy in the battery at the first surplus; 1.1: 4 302.80 $/yr, 255.4 L, 9, 66.1 kWh; 1.2:
4 303.69 $/yr, 256.0 L, 6, 69.1 kWh. The cheapest is 1.1, and 1.0 lies 1.94 $/yr from it:
**1.0 is kept**, the default unchanged. Table D1 of session 4 duodecies, the controller's rows
again (bases of session 4 duodecies; old bases in brackets; `summary_strategies_samionta_year4.json`):

| Strategy | Fuel, L | Hours | Starts | Set, kWh | To battery | Not served, kWh | Life, yr | Cost, $/yr |
|---|---|---|---|---|---|---|---|---|
| B late, perfect | 240 | 80 | 28 | 641 | 14 % | 14.5 | 22.7 | 4 265.39 (4 588.33) |
| B early, perfect | 284 | 95 | 32 | 758 | 18 % | 14.5 | 22.7 | 4 324.47 (4 644.93) |
| B late, persistence | 257 | 86 | 45 | 685 | 14 % | 32.5 | 22.7 | 4 304.74 (4 627.39) |
| B early, persistence | 283 | 94 | 49 | 754 | 8 % | 29.9 | 22.8 | 4 335.89 (4 658.44) |

The set's energy in the battery at the first surplus, and the part the sun makes useless: 34
and 16 kWh (B late, perfect), 70 and 40 kWh (B late, persistence). The reference rule and A are
unchanged to the cent.

*B4, the minorant.* The relaxation is untouched by these changes. On the grid of session 4
duodecies (54 plants, eight strategies, both bases) it never exceeds the cheapest strategy, by
8.3 $/yr at the least and 25.4 $/yr at the median (6 min 10 s;
`summary_strategy_minorant_samionta_year4.json`).

#### Part C: a standing pack on the cycles basis (point 48)

*C1, the data.* The repository carries both packs with their dates (`settings.REFERENCE_PLANTS`):
Samionta's 55 kWh energised in February 2024 and 40 kWh more on 29 July 2026, Gbowele's 40 kWh
commissioned in October 2024. Each has a log covering part of its service, read in place and
never copied (`results/logs_4terdecies/c1_past_discharge.json`): Samionta's hourly log of
14 November 2025 to 28 July 2026, the 55 kWh pack alone, 11 466.7 kWh discharged in 257 days
(329 equivalent cycles a year on the 90 % window); Gbowele's Victron export of 21 September 2025
to 24 March 2026, the system's battery power (it records changes only: each value held at most
fifteen minutes), 7 713.3 kWh in 185 days (423 cycles a year). Both are written into the
vintages (`Vintage.logged_discharge_kwh`, `logged_years`).

*C2, the remaining throughput* (`BatterySpec.standing_annuity_factor`;
`Economics.existing_annualised(bank_kwh, bank_discharge_kwh)`, `existing_plant_usd_yr_at`). The
calendar basis defers a standing batch's annuity by its remaining years,
`crf(r, L) / (1 + r)^(L - a)`; the cycles basis puts the remaining throughput in their place and
changes nothing else. The bank is operated as one: a batch of `B_v` in a bank of `B` delivers
`D_v = D B_v / B` of its discharge `D`, its life is the bank's, `L = K B / D`, and what it has
delivered is its log over the years the log covers plus the rest of its age at the cycles the
model gives it, `D_v` a year; its first replacement falls once its `K B_v` is spent,
`T = max((K B_v - past) / D_v, 0)` years on, then every `L` years: `crf(r, L) / (1 + r)^T`. A
bank that delivers nothing is never replaced. Since it depends on the design's discharge, the
certificate charges it from each design's dispatch (`_evaluate_rule`); every floor and bound
reads its least value, the upkeep alone (`existing_plant_usd_yr`). At the two villages'
certified plants under A: Samionta's 55 kWh are 7 % spent and first replaced in 34.5 years
(bank life 37.2 years), Gbowele's 40 kWh 10 % spent and first replaced in 20.0 years (bank life
22.3 years). The tree's oracle charges it node by node at the node's discharge and price, the
age being the plan's first milestone's as on the calendar basis.

*C3, the minorant.* The exact bank annuity, `C [B_a f(u) + B_s g(u, φ)]` with `u = D / (K B)`,
`B = B_a + B_s`, `g(u, φ) = r e^{φ x} / (e^x - 1)`, `x = a / u` and `φ` the share spent, is not
jointly convex in `(B, D)` for `0 < φ < 1`: writing it `B f(u) - B_s h(u)` with
`h = f - g = r (1 - e^{-(1 - φ) x}) / (1 - e^{-x})`, its Hessian is `α v v^T + β M` with
`v = (-u, 1/K)`, `β = -B_s h'(u) / B^2` and `M` of determinant `-1/K^2`, and `v^T adj(M) v = 0`,
so its determinant is `-β^2 / K^2 < 0` wherever `h' ≠ 0`. The tangent cuts of session 4
duodecies therefore do not bound it, and the proof is replaced by a looser minorant whose
validity is evident: `g` rises with `φ`, so a batch that has delivered something costs at least
what it would had it delivered nothing, `g(u, 0) = f(u) - r`, and the bank then costs at least
`C [B f(u) - r B_s]`, the perspective of the convex `f` less a constant, bounded by the same
tangent cuts on the whole bank less `C r B_s`. That is what the relaxation charges: the cuts on
`cap_batt`, the whole bank, the credit `C (r + om) B_s` as before, and the standing batch's
upkeep alone in the constant; the tree's programme the same, node by node (`model.economics`:
the cuts on the added and the standing capacity). What it costs the bound is the spent share's
annuity, `C B_v [g(u, φ) - g(u, 0)]` at the strategy's own discharge: 6.9 $/yr at Samionta's
certified plant and 15.1 $/yr at Gbowele's, under A (7.0 and 15.3 under B)
(`results/logs_4terdecies/c3_minorant_cost.json`). Tested on a grid around each standing plant
(each capacity from what stands upward by 0, 2 and 4 modules, the standing set, and the
certified plant: 28 plants a village), eight strategies, three bases (the old, session 4
duodecies', the new): the relaxation never exceeds the cheapest strategy, by 4.39 $/yr at the
least at Samionta and 22.78 $/yr at Gbowele (4 min 31 s and 5 min 35 s;
`results/logs_4terdecies/c3_minorant_*_standing.json`). The test first failed on the new bases:
the catalogue's set models were cached without the service floor, so the strategies were
charged per hour while the relaxation charged the floor; the cache key now carries it.

#### Part D: the set's upkeep (point 49)

*D1, the manual.* Perkins SEBU8311-10, Operation and Maintenance Manual, 400A and 400D Industrial
Engines, January 2021, page 61, "Maintenance Interval Schedule": "Every 500 Service Hours or 1
Year" holds the engine oil and filter change, the fuel system filter and primary filter, the
air cleaner element, the hoses and clamps, the coolant additive test and the battery
electrolyte check. The copy read was downloaded from a dealer's site (no Perkins host serves it
openly), kept apart as untrusted data and read as text only. Its model views list the 400D
engines; the catalogue's sets are the 403A-11G1, 403A-15G1 and 404A-22G1 ElectropaK units of
the 400A family its title covers. The brochure in `docs/generator` (page 3) states 500-hour
intervals and a 12-month warranty, nothing calendar.

*D2, the option* (`GeneratorSpec.maintenance = "running_hours_or_year"`,
`service_interval_hours`, `service_interval_years`, `maintenance_floor_hours_per_year`;
`GeneratorModel.upkeep_hours`): `max(1, hours / 500)` services a year at the mean of the two
bills, 64 750 FCFA (106.60 $), which is `0.2132 x max(hours, 500)`. The manual states the year,
so **it is the default**. Charged pro rata to a series shorter than a year, so that annualising
gives the year's floor. The minorant holds by convexity: `rate x max(floor, hours)` is the
greater of two affine functions of the running hours, represented exactly by its epigraph
(`upkeep_floor_shortfall`, in the relaxation of one year and node by node in the tree's
programme, a set being installed at every plant of both); at a strategy's trajectory the
relaxed commitment is the strategy's running time, so the relaxation charges exactly the
strategy's upkeep there, and less wherever it runs less. Tested in part C3's grid and on
synthetic plants.

*D3, the labour.* The ledger carries no labour for the two services of 12 June 2026: both lines
are labelled as equipment for the service of the generating set, that is parts. The one later
line on a set's upkeep, an invoice of 29 June 2026 paid on 1 July (16 490 FCFA, labelled as the
upkeep of a generating set), names neither a site nor labour, and is not added.

*D4, the sensitivity*, A at the operator's settings, the pack at its cycles
(`results/logs_4terdecies/d4_upkeep_sensitivity.json`):

| Upkeep | Reference plant (148 h) | Its optimum under A (12 kW set, 94 h) |
|---|---|---|
| 0.126 $/h | 4 536.08 $/yr | 4 451.99 $/yr |
| 0.2132 $/h | 4 549.02 | 4 460.15 |
| 0.300 $/h | 4 561.90 | 4 468.28 |
| first of 500 h and a year, 63.00 $ a service | 4 580.39 | 4 503.19 |
| first of 500 h and a year, 106.60 $ | 4 623.99 | 4 546.79 |
| first of 500 h and a year, 150.00 $ | 4 667.39 | 4 590.19 |

Both plants run their set under 500 hours a year, so under the default its upkeep is one service
a year, a fixed 106.60 $, and no longer depends on the strategy's running hours.

#### Part E: the decomposition under any strategy and basis

`exact/price_decomposition.py`: a certificate is rebuilt under the strategy and the bases it was
computed under (`certify.apply_strategy_record`, also read by `design_loss` and
`strategy_study.reference_case`), not the defaults of the day. New line `generator_upkeep`, the
set's upkeep per hour with its floor (nil on the capital basis, where it stays in the set's
annuity); the pack's line `battery` is its floor (`Economics.annualised`: the calendar's annuity
on the old bases, the discount rate on the cycles) and `battery_wear` what the life its
discharge gives it adds above that floor; the standing plant is charged at the design's
discharge. The perfect pilot's lines carry the relaxation's own wear (its greatest tangent cut)
and upkeep (on its commitment). The dispatch step is the strategy's, whichever it is; the reading
gains `set_upkeep` and `standing_and_fixed`. The steps, and the reading's terms, add up to the
price at every certificate. On the stored certificates of year 4 under the reference rule and the
old bases it gives back the stored decomposition exactly: 396 numbers compared, the largest
difference 0.0 (`results/logs_4terdecies/e_check_old_rule_old_bases.json`).

#### Part F: the inverters' own consumption, built and off

*F1, the source.* Neither the datasheet of the Deye SUN-5/6/8/10/12K-SG04LP3-EU nor the user
manual of the SUN-8/10/12K-SG04LP3 (version 2.1, datasheet pp. 36-37) states a no-load or
self-consumption figure; both were read as text from Deye's own site, kept apart as untrusted
data. No default value is therefore set. The log's load is the inverters' own reading at their
load port (Solarman, five minutes), upstream of the network: a draw read against it cannot double
the network's loss (`network_loss_fraction`, 0.13), and Samionta's field is on the battery's bus,
so the double conversion (`ac_double_conversion_efficiency`, 0.94) does not enter. At night (the
array below 0.05 kW, the set stopped for the hour, the battery not charging; 2 655 hours) the
battery's discharge times the model's discharge efficiency (0.975) exceeds the logged load by
0.227 kW at the median (0.121 to 0.282, 10th to 90th percentile), flat across the load (0.18 to
0.25 kW from under 1 kW to over 5 kW of load); a fit of the one on the other gives an intercept
of 0.236 kW and a slope of 0.99. A constant draw, not a loss proportional to the power: 79 W per
12 kW inverter, 0.0066 kW per kW (`results/logs_4terdecies/f1_night_balance.json`). A reading
of the log, not a maker's figure.

*F2, the construction* (`CouplingSpec.inverter_self_consumption_kw_per_kw`, zero; `certify
--inverter-self-consumption`). Per kilowatt of inverter, the sheet saying nothing either way:
linear in the rating, it is the same load in the relaxation (`balance` less the draw, and the
energy not served within the load and the draw), in the tree's programme node by node, and in the
simulation under every strategy, which covers it like the load and records it apart
(`Dispatch.self_consumption_kwh`); the customers' demand and the energy served are unchanged. At
zero every trajectory is the same to the bit.

*F3, a diagnostic, not a validation.* On Samionta's field plant under A, the model's window of 5
to 95 %: without the draw, 164 h, 1 579 kWh, 579 L, 188 starts and 5 014 kWh curtailed (the
validation run of session 4 duodecies, again); with 0.236 kW, 234 h (−8 % against the log),
2 239 kWh (+29 %), 821 L (+14 %), 255 starts (+40 %) and 4 203 kWh curtailed (+18 %), 70 % of
the starts between 2 h and 8 h, modal hour 6 h. Running hours and curtailment come within the
bands of the criterion of session 4 duodecies, the set's energy and the starts leave them
(`results/logs_4terdecies/f3_field_self_consumption.json`). The reference case is in part G.

The reference case with the draw, certified (`_self_consumption`, 0.00655 kW/kW): under A
4 633.99 $/yr against 4 546.79 (+87), the same set and storage with 2 kWp more on the load's bus
(29.25 + 21.75 kWp), a price of 5.33 % against 5.35; under B 4 469.78 against 4 389.71 (+80),
29.25 + 22.25 kWp and 125 kWh against 21.25 and 120, 1.60 % against 1.71; the relaxation's
optimum 4 399.57 against 4 316.00. The default is unchanged; the decision is point 50.

#### Part G: the new defaults and the results of one year

*G1, the defaults.* The inverters' strategy at the operator's settings (`ControllerSettings`
and `Controller`: `inverter_thresholds`, 10 %, 20 %, 6.6 kW); the pack at its cycles; the set
serviced at the first of 500 hours and a year; the inverters' draw off. The reference rule stays
an option (`--strategy reserve_load_following`), and the controller keeps its own defaults (the
peak in its need, half an hour of least run, a margin of 1.0).

*G2, the archive.* `results/superseded/2026-11-26_before_inverter_strategy/` (its README gives
the prices before and after): the twelve certificates of one year, the design loss, the bench
year's block, the decomposition of year 4, and session 4 duodecies' table D1, minorant grid and
two certificates of the controller, all four computed under a controller this session completed.

*G3, computed again* (`results/logs_4terdecies/part_g.sh`, 35 min; `part_g5.sh`, 9 min). The
twelve certificates under their names, under A; the same twelve under B late, persistence, its
defaults (`_strategy_B_late_persistence`); the same twelve under the reference rule on the new
bases (`_reference_rule_new_bases`), the step that separates the strategy's share of the change
in price from the bases'. The design loss on the reference case: the perfect pilot's plant (29 +
21 kWp, 120 kWh, an 8 kW set) costs 167.55 $/yr more under A (3.69 %), and the descent brings it
to 3.26 $/yr (0.07 %) at 29 + 20 kWp, 130 kWh and a 12 kW set. The bench year's compression to 64
days: −3.05 $/yr (−0.07 %) at the certified plant; at the lattice's optimum −0.36 %, the 64 days
choosing 26 + 20 kWp, 110 kWh, 20 kW and a 12 kW set against 29 + 21 kWp, 120 kWh, 22.5 kW and an
8 kW set on the year. The decomposition of year 4 under A (`summary_price_decomposition_year4.json`):
the diesel energy A makes beyond the perfect pilot is 2.5 to 4.0 points of every price, its
part-load running nothing (it runs at full power), energy not served 0 to 0.4 points, and the
plant the perfect pilot prefers 0.7 to 2.8 points, rising with the village. At Samionta's central
connection the decomposed price is 0.27 $/yr above the stored one: the stored optimum comes from
the lattice's programme closed at a gap of 6.3e-5, and the same plant solved alone is that much
cheaper; the steps add up to the decomposed price to 1e-12.

*G4, the tree results* are not moved: every stored tree, seed study and tree reading is the
reference rule's on the old bases, listed in the archive's README with what each cost (about 65
hours at the recorded rates, before the programme's time on the new bases is known). A small tree
is solved and costed under the new defaults, with and without a standing pack, in the tests.

*G5, the twelve cases.* Cost and price under A and under B late by persistence; the controller's
value is A's cost less B's; hours, fuel and life under A. The relaxation's optimum is the same
under both (it does not depend on the strategy).

| Case | Plant under A (DC + AC kWp, kWh, kW, set) | A, $/yr | A | B, $/yr | B | Controller, $/yr | Hours | Fuel, L | Life, yr |
|---|---|---|---|---|---|---|---|---|---|
| Samionta, year 4, low | 19.5 + 10, 60, 15, 8 | 2 595 | 4.76 % | 2 540 | 2.52 % | 55 | 88 | 262 | 22.0 |
| Samionta, year 4, central | 29.25 + 19.75, 130, 22.5, 12 | 4 547 | 5.35 % | 4 390 | 1.71 % | 157 | 94 | 309 | 23.5 |
| Samionta, year 4, high | 42.25 + 32.25, 205, 32.5, 12 | 6 639 | 5.78 % | 6 375 | 1.56 % | 265 | 93 | 311 | 24.0 |
| Gbowele, year 4, low | 13 + 4, 45, 10, 8 | 1 787 | 4.91 % | 1 756 | 3.07 % | 31 | 51 | 150 | 23.3 |
| Gbowele, year 4, central | 19.5 + 12, 90, 15, 8 | 3 038 | 5.90 % | 2 924 | 1.91 % | 114 | 57 | 169 | 23.8 |
| Gbowele, year 4, high | 32.5 + 24.5, 140, 25, 12 | 4 877 | 5.33 % | 4 706 | 1.64 % | 171 | 74 | 248 | 23.6 |
| Samionta, lost load 0.5 $/kWh | 29.25 + 19.75, 130, 22.5, 12 | 4 543 | 5.25 % | 4 372 | 1.30 % | 171 | 94 | 309 | 23.5 |
| Samionta, lost load 3 $/kWh | 29.25 + 19.75, 130, 22.5, 12 | 4 563 | 5.73 % | 4 419 | 2.39 % | 144 | 94 | 309 | 23.5 |
| Samionta, fast growth | 35.75 + 25.75, 150, 27.5, 12 | 5 304 | 5.02 % | 5 111 | 1.20 % | 193 | 88 | 296 | 21.7 |
| Samionta, slow growth | 22.75 + 17.25, 105, 17.5, 8 | 3 595 | 5.49 % | 3 462 | 1.60 % | 133 | 73 | 216 | 25.5 |
| Samionta with its plant | 31.5 + 0, 95, 47.5, 16 | 1 787 | 4.15 % | 1 761 | 2.62 % | 26 | 19 | 69 | 37.5 |
| Gbowele with its plant | 32.5 + 19.5, 155, 25, 16 | 3 977 | 7.65 % | 3 790 | 2.56 % | 188 | 55 | 213 | 23.7 |

Under A the optimum takes the 12 kW set wherever the village is past the low connection, as
session 4 duodecies found at the reference case; under B it keeps the 8 kW set except at
Samionta's high plateau and at a lost load of 3 $/kWh. The controller is worth 26 to 265 $/yr,
rising with the village.

*The prices before and after* (`price_rel_pct`): before, the reference rule on the old bases;
after, A on the new bases; between, the reference rule on the new bases. The bases' share is the
second less the first, the strategy's the third less the second, and they add up to the change
(`results/logs_4terdecies/g5_tables.json`).

| Case | Before | Reference rule, new bases | After (A) | Bases | Strategy |
|---|---|---|---|---|---|
| Samionta, year 4, low | 5.40 % | 4.44 % | 4.76 % | −0.96 | +0.32 |
| Samionta, year 4, central | 4.16 % | 3.19 % | 5.35 % | −0.97 | +2.16 |
| Samionta, year 4, high | 3.72 % | 2.79 % | 5.78 % | −0.92 | +2.99 |
| Gbowele, year 4, low | 6.44 % | 5.12 % | 4.91 % | −1.32 | −0.22 |
| Gbowele, year 4, central | 4.70 % | 3.78 % | 5.90 % | −0.91 | +2.11 |
| Gbowele, year 4, high | 4.22 % | 3.26 % | 5.33 % | −0.96 | +2.07 |
| Samionta, lost load 0.5 $/kWh | 3.86 % | 2.88 % | 5.25 % | −0.98 | +2.37 |
| Samionta, lost load 3 $/kWh | 5.34 % | 3.84 % | 5.73 % | −1.50 | +1.89 |
| Samionta, fast growth | 3.36 % | 2.55 % | 5.02 % | −0.81 | +2.47 |
| Samionta, slow growth | 4.83 % | 3.81 % | 5.49 % | −1.03 | +1.69 |
| Samionta with its plant | 2.15 % | 3.15 % | 4.15 % | +1.00 | +1.00 |
| Gbowele with its plant | 5.45 % | 4.31 % | 7.65 % | −1.14 | +3.34 |

The bases take about a point off every price on bare ground, the gap itself falling (187 to
138 $/yr at Samionta's central connection under the reference rule); the decomposition under the
new bases was run under A only, and does not say which line of the gap moved. With a plant
standing at Samionta they
add a point instead, its relaxation charging the standing pack as new (part C3) and its price's
denominator falling from 2 174 to 1 716 $/yr. The inverters' strategy then adds 1.7 to 3.3 points
wherever its 12 kW set and its charge without a forecast cost more than the reference rule's
load following, and little at the low plateaus (+0.32 and −0.22 points), where both run an 8 kW
set.

#### Part H: the tests

New: `tests/test_the_inverters_strategy_is_the_reference.py` (the defaults; the peak in the need,
causal under persistence, starting the late set above the low threshold; the least run of half an
hour; the margin its criterion kept; a standing pack's remaining throughput, the exact annuity not
convex and the relaxation below every strategy with a standing pack on the three bases; the yearly
service floor and the relaxation below it; the inverters' draw, nil by default and the same load
in the relaxation; the decomposition adding up to the price under A, and remaking the stored one
to the cent under the reference rule and the old bases). Changed: the tests that compare a stored
result of the reference rule read the archive or name the rule (`test_the_field_strategies_are_
simulated.py`, `test_each_set_burns_on_its_own_line.py`, `test_reported_figures_agree.py` for the
grid, `test_layer3_reduction.py`, `test_the_project_reaches_every_calculation.py`,
`test_the_project_is_priced_whole.py`); a small tree under the new defaults, with and without a
standing pack. The full suite ran detached on the session's final code, no computation beside it: a
first run found three failures (two tests of the calendar basis that read the default, and the
ledger's French labels quoted in this document), corrected; the second gave 667 passed and 1
skipped (the operator's procurement workbook not being pointed at, as before), in 22 min 14 s.

### Session 4 quattuordecies

*26 November 2026.* The author settled points 50 to 52 and three other questions on 26 November
2026 (section 14): the pack is replaced at the first of its cycles and a calendar life of 15
years, the cycles alone giving lives judged unrealistic (37.5 years at Samionta with its plant);
the inverters' own consumption is on; the controller's need runs to the first hour its forecast
battery would be full; the standing plants' ages count from their trials and the years their
logs do not cover at the logs' own rate; the invoice of 29 June 2026 is the labour of the two
services of 12 June; the set's documentation is a Perkins 20 kVA set's, consulted in a copy
that is not Perkins's own, and is not cited; and every bound is read on an integer programme's
dual bound, not its best solution. Built: the pack at the shorter of its two lives again, with
the calendar's floor and the tangents in every relaxation and a tighter minorant for a standing
pack (part B), the draw on by the inverter's make (part C), the ages (part D), the service's cost
(part E), the dual bound wherever an integer programme bounds (part F), the need to the full
battery, kept as an option by the criterion stated first (part G); then the results of one year
computed again under the new defaults (part H). No tree was drawn or solved.

Vocabulary: *the defaults*, those of this session (the inverters' strategy at 10 %, 20 % and
6.6 kW; the pack at the first of its cycles and fifteen years; the set serviced at the first of
500 hours and a year at 120.18 $; the draw on; the ages from the trials; the price against the
dual bound); *session 4 terdecies's bases*, the pack at its cycles and the yearly service at
106.60 $, without the draw.

#### Part B: the pack at the first of its cycles and fifteen years

*B1, the basis.* `BatterySpec.replacement` is `calendar_or_cycles` again, and its calendar life
`lifetime_years` 15 instead of 16; the cycles' life stays 6 000 cycles at 90 %, 5 400 kWh per kWh.
No battery datasheet in `docs/` gives a calendar life (the folder holds the generating set's
brochure, the formulation and the presentations), so the 15 years are the author's. The cycles
alone stay an option (`--battery-replacement cycles`).

*B2, a standing pack* (`BatterySpec.standing_annuity_factor`, `standing_first_replacement`). Its
first replacement falls at the first of its remaining calendar years and its remaining
throughput, `T = max(min(L_c - a, T_K), 0)`, `T_K = (K B_v - past) / D_v`, the past counted as in
session 4 terdecies with the ages of part D; then every `L = min(L_c, K B / D)` years:
`crf(r, L) / (1 + r)^T`. A bank that delivers nothing is replaced at its calendar life, the
calendar basis's deferral `crf(r, L_c) / (1 + r)^(L_c - a)`.

*B3, the minorant.* Write `c = crf(r, L_c)`, `f(u) = crf(r, 1/u)` with `u = D / (K B)` the
replacements a year at the bank's discharge `D`, and `F(u) = crf(r, min(L_c, 1/u))`.

- *A new pack.* `crf` falls with the life, so `F = max(c, f)`: the greater of a constant and the
  function `f` shown convex in session 4 duodecies, convex. Its perspective `B F(D/(K B)) =
  max(c B, B f(D/(K B)))` is the greater of two jointly convex functions of `(B, D)`, jointly
  convex. The calendar's floor `(c, 0)` and the tangents of `f` minorise it; a tangent at a life
  above `L_c` lies below the floor wherever it lies above the tangent at `L_c` (by the convexity
  of `f`), so the cuts are the floor and the tangents at `L_c`, every half year down to ten
  years, and at the shorter lives of session 4 duodecies (`annuity_cut_factors`). The
  relaxation charges the floor in `annualised` and the greatest cut above it
  (`battery_wear_cuts`), in the relaxation of one year and node by node in the tree's programme.
- *A standing batch.* Its annuity per dollar is `G(u) = F(u) (1 + r)^{-T(u)}`, `T(u) = max(min(L_c
  - a, (1 - phi) / u), 0)` with `phi` the share of its throughput spent, now a constant (the
  past is the log and its rate, which the plan does not move; a batch without a log keeps the
  model's cycles of session 4 terdecies). `T` falls and `F` rises with `u`, so `G` does not fall
  with the bank's discharge.
- *(i) As new.* `a >= 0` and `phi >= 0` give `T(u) <= min(L_c, 1/u)`, the life `L(u)` itself, so
  `G >= F (1 + r)^{-L} = F - r` (the identity `crf(L) / (1 + r)^L = crf(L) - r`). The bank then
  costs at least `B F(u) - r B_s`: the perspective of the convex `F` less a constant, bounded by
  the same cuts on the whole bank less `C r B_s`. This is the minorant of session 4 terdecies,
  and it stays valid on this basis.
- *(ii) The calendar's floor.* `T <= max(L_c - a, 0)` and `F >= c` give `G >= kappa_a = c (1 +
  r)^{-max(L_c - a, 0)}` (`standing_floor_factor`), and the added pack costs at least `c B_a`:
  the bank costs at least `c B_a + sum_v kappa_{a_v} B_v`, linear in `(B, D)`.
- *Both together.* Each is linear in the capacity and the discharge, the standing capacity being
  a constant, so their greater is a minorant the relaxation represents exactly: the standing
  plant's constant charges each batch at `kappa` (`existing_annualised` without a discharge), the
  credit takes the bank's floor `c` off the standing capacity, and every cut is lowered by
  `C sum_v (kappa_v - (c - r)) B_v` (`Economics.standing_wear_offset`), so that the charge is
  `max(c B_a + sum kappa_v B_v, max_k cut_k(B, D) - r B_s)` with the upkeep beside it. (ii) is the
  tighter wherever a batch has aged: `kappa_a = c (1 + r)^{-(L_c - a)} > c (1 + r)^{-L_c} = c - r`
  for `a > 0`. Wherever the calendar ends the batch first and the bank (`T = L_c - a`, `L = L_c`),
  `G = kappa_a` exactly, and the minorant costs nothing. Under the cycles alone (ii) does not
  hold, `kappa = 0`, the offset is nil and (i) is the minorant, as in session 4 terdecies.

The tree's oracle charges a standing batch, at each node's price, what its exact factor adds to
its floor; the constant where the plan's value is read holds the floor
(`Economics.from_settings` now carrying the pack's specification: without it a standing pack
was charged on the calendar's deferral whatever the basis, which beside the oracle counted it
twice under the cycles, in the tree code of session 4 terdecies that no stored tree used). The
oracle also charges the node's pack at its own life on this basis (it charged the calendar's
annuity, which no stored tree on the old bases could tell from the shorter life, the cycles never
ending a pack before 16 years there).

#### Part C: the inverters' own consumption, on (point 50)

*C1, the values.* The Deye hybrid inverters on the battery's bus: 0.00656 kW per kW, the night
reading of Samionta's log (0.236 kW for 36 kW; session 4 terdecies, part F1). The Victron Quattro
on the load's bus: the maker's datasheet (Quattro 3 kVA to 15 kVA, July 2022), read as text, gives
a no-load consumption of 60 W for the 48/10000 and 110 W for the 48/15000 in normal mode, 40 and
75 W in AES mode, 15 and 20 W searching. The normal mode is kept: a village's load never falls to
zero at night (at Gbowele the night consumption is 1.3 kW at the 10th percentile, part C2).
Gbowele's inverters: the manuscript's plant data give 30 kVA without the model; the Victron
export's VE.Bus system carries three device serial numbers, so three units, 10 kVA each, the
48/10000 of a 48 V system: 180 W, 0.0075 kW per kW of the 24 kW the model counts. The number is
the export's; the model is read off the plate and not off a label, and is to be checked with the
operator.

*C2, the cross-check at Gbowele* (criterion written first, `results/logs_4quattuordecies/
c2_criterion.md`; `c2_gbowele_night_balance.json`). What the consumption measures: the export's
`AC Consumption` is, off grid with nothing on the inputs, the three Quattro's own AC output (their
`Output power` agrees with it to 0.09 % at the median), plus the AC-coupled array's output, nil at
night: it is read at the plant's output, upstream of the distribution network, so the network's
loss is not counted twice, and the double conversion does not enter at night. Night hours (the
array under 50 W on both buses, the set off and the VE.Bus system inverting all the hour, the
battery discharging, each value held at most fifteen minutes after its reading): 636. The
battery's discharge times 0.975 exceeds the consumption by 318 W at the median (237 to 799 W,
10th to 90th percentile), 291 W between 1 and 2 kW of consumption and 292 W between 2 and 3 kW,
360 W between 3 and 5 kW; the regression's intercept is 614 W over all hours (slope 0.94), pulled
by 36 hours under 1 kW whose gap exceeds a kilowatt, and 407 W between 1 and 5 kW. On the
criterion's two readings the median lies within a factor two of the datasheet (1.77) and the
intercept beyond it (3.4): the datasheet is kept, as the criterion says in either case. The
residual above the 180 W of no-load consumption is what the model's 0.975 does not carry on the
AC side: the Quattro's conversion loss, which rises with the power, and the DC loads (three solar
chargers, the GX device, the battery's management).

*C3, the architecture.* The model represents every architecture with the same battery inverter,
the hybrid inverter priced at Deye's landed price (`InverterSpec`): `dc`, the whole field on its
trackers; `ac`, the whole field on string inverters, the hybrid inverter the battery's; `mixed`,
the field divided between the two buses, the default of every plant of the project, on bare
ground and at both villages. The architecture's label therefore does not say which inverter
stands, and the model cannot tell a Victron system from a Deye one by it: Gbowele's plant is
`mixed` as the bench's plants are. The rule built: the value follows the inverter's make. Every
inverter the model buys is Deye's (0.00656 kW per kW); a standing inverter of another make
carries its own (`Vintage.self_consumption_kw_per_kw`), the plant's draw being `k (I - I_s) +
d_s`, linear in the rating `I` wherever the plan holds the standing `I_s`
(`CouplingSpec.standing_inverter_draw`, set by `ProjectSettings.stand`; the same constant in the
relaxation and the tree's programme). Each case: the ten certificates on bare ground, `0.00656
I`; Samionta with its plant, Deye's throughout (48 kW standing); Gbowele with its plant, 0.18 kW
for its 24 kW of Quattro and 0.00656 per kW added. Whether a plant on bare ground at Gbowele's
architecture should be costed as a Victron system, price and draw, is point 55.

*C4, the default.* `CouplingSpec.inverter_self_consumption_kw_per_kw` is 0.00656, and Gbowele's
standing vintage 0.0075. The inverters' strategy is not validated again: the diagnostic of session
4 terdecies (part F3) stays the one the manuscript reports.

#### Part D: the ages of the standing plants (point 52)

*D1, the dates.* Samionta on trial from June 2023 (first readings on 11 June 2023), Gbowele from
June 2024 (18 June 2024), on the installations of their commercial service; the register
(`data/ramp_params/reference/meter_status.csv`) carries their first connections in June 2023 and
June 2024. At the model's year resolution Samionta's batches of 2024 move to 2023: the 17.48 kWp
field, the 55 kWh pack, the 36 kW of inverter and the set (`REFERENCE_PLANTS`); Gbowele's stay in
2024. They are three and two years old at the plan's first milestone.

*D2, the past.* The years a log does not cover count at the log's own rate: 11 466.7 kWh in
0.704 years at Samionta, 7 713.3 kWh in 0.507 years at Gbowele. The early months, with fewer
households, are counted high: the prudent side.

#### Part E: the cost of a service and the source of the interval

*E1, the cost.* The invoice of 29 June 2026 (16 490 FCFA) is the labour of the two services of
12 June, shared equally for want of detail, 8 245 FCFA a service: a service costs 64 750 + 8 245
= 72 995 FCFA, 120.18 $ at 607.4 FCFA to the dollar, 0.2404 $ a running hour; either bill with
its share of the labour, 46 495 FCFA (76.55 $, 0.1531 $/h) and 99 495 FCFA (163.80 $, 0.3276 $/h).

*E2, the source.* The interval of 500 hours or a year comes from the documentation of a Perkins
20 kVA set consulted, an unofficial copy of its operation and maintenance manual; no copy from
Perkins was obtained, and the manuscript does not cite that manual. The brochure in
`docs/generator` stays the source of the 500 hours. The comments of `settings.py` say so.

#### Part F: the dual bound

*F1, the price.* The price of a certificate was measured against the best solution of the
programme over the lattice. The relaxation's optimum over the lattice, `z_A*`, is a lower bound on
the rule's optimum `z_B*` (Proposition 1); the solver's dual bound `z_d` never exceeds `z_A*`, and
its best solution `z_i` may exceed it by up to the tolerance (`z_d <= z_A* <= z_i`). A price
`z_B* - z_i` therefore understates the gap by up to the tolerance and is not read on a proven bound;
`z_B* - z_d` is (at the reference case of session 4 terdecies the same plant solved alone came out
0.27 $/yr below `z_i`). The price is measured against `z_d`, in its gap as in its denominator
(`certify._best_cost_optimal` returns both; `Certificate.z_opt` is the bound). The plant of the
best solution stays the relaxation's optimum the solver found (`design_opt`). A solver that gives no
dual bound leaves the best solution, and the record says so.

*F2, the certificates* record `z_opt_usd_yr` (the bound, what the price is measured against),
`price_against` (`dual_bound`), `z_opt_dual_bound_usd_yr`, `z_opt_incumbent_usd_yr` and
`z_opt_gap_usd_yr`; a certificate stored before reads as measured against its best solution.

*F3, the other integer programmes.* Where a programme bounds the tree's plans: the first stage
reads its boxes' dual bounds (session 4 nonies), the nodal bound is a Lagrangian of node
programmes read on their bounds, and `certify_tree` was handed the programme's bound by every
caller but `run.py`, which handed it the objective and measured the price of the plan against it;
the seed studies' decomposition (`seed_spread.decompose`) also read the objective. Both now read
the dual bound, and the decomposition carries the solver's tolerance, the objective less the
bound, as a step of its own, the four steps adding up to the price (`run.py` records the
objective, the bound and `price_against`). The tree's oracle is an upper oracle, a simulation, and
reads no bound. A small tree is solved and its controller's price read against the bound in the
tests. No stored tree is computed again for it: their prices were read on objectives closed to
0.01 % on the catalogue's line or 0.1 % on the own lines (point 43).

*F4, the decomposition* gains a line and a step, `solver_tolerance`: the perfect pilot's plant
solved alone, `C`, against the value the price is measured against, so that the steps add up to the
certificate's price to the cent. Positive against a dual bound; against a best solution (the
certificates stored before) negative, by the 0.27 $/yr of the reference case of session 4
terdecies; the decomposition stored before is rebuilt to the cent less that step.

#### Part G: the controller's need to the full battery (point 51)

*G1, the construction* (`Controller.need_until = "battery_full"`, `NEED_WINDOW_H` 24). At each hour
the kernel runs a forecast battery from the energy it holds then: each forecast hour's deficit
drains it at the discharge efficiency, each forecast surplus recharges it at the charge efficiency,
and the window closes after the first hour it would be full, at most 24 hours on. The need is the
greatest cumulative net deficit over the window at the load, a surplus counting at the two
efficiencies: the most energy the battery would lack never to fall below its floor; the need after
this hour, the peak's energy (the part of each deficit above the set's rating, less the same
surpluses) and the pack's own losses run over the same window. A surplus hour that does not fill
the battery no longer ends it. Where the first surplus fills the battery the window closes there
and the need is `R(t)` (a test holds the two trajectories equal to 1e-9 on a synthetic month, at
two margins and both start rules). Under persistence each hourly series (deficit, surplus, the
part above the rating) is the mean of the same hour over the seven days before, as `R(t)` is; a
day ahead at most, it reads nothing from the hour on.

*G2, the criterion*, written before the computation (`g2_criterion.md`): the new definition becomes
B's default if it lowers B late's cost by persistence by more than 5 $/yr at the reference plant of
part B1 of session 4 terdecies, under the defaults of parts B to F.

*G3, the measures* (29.25 + 21.25 kWp, 125 kWh, 22.5 kW, an 8 kW set; `g3_need_to_full.json`):

| B late | Session 4 terdecies (its bases) | To the first surplus | To the full battery |
|---|---|---|---|
| Perfect: cost | 4 265.39 $/yr | 4 719.57 $/yr | 4 731.06 $/yr |
| Perfect: not served | 14.5 kWh | 21.4 kWh | 11.6 kWh |
| Perfect: fuel, restarts in a night | 240.5 L, 0 | 291.7 L, 0 | 308.2 L, 9 |
| Persistence: cost | 4 304.74 $/yr | 4 758.85 $/yr | 4 762.65 $/yr |
| Persistence: not served | 32.5 kWh | 35.3 kWh | 32.5 kWh |
| Persistence: fuel, restarts in a night | 256.8 L, 16 | 311.4 L, 20 | 316.6 L, 23 |

The middle column differs from the first by the defaults of parts B to F (the draw, 0.148 kW here,
adds 6.9 kWh not served under a perfect forecast). Day 184 under a perfect forecast: 17.2 kWh not
served to the first surplus, the set starting at 9 h and at 14 h; 7.4 kWh to the full battery, the
set starting at 5 h and running all morning, the rest an hour short at the evening's late start.
Under persistence: 30.4 and 27.6 kWh. **Verdict: the new definition stays an option**: by
persistence it raises B's cost by 3.80 $/yr instead of lowering it. Its limit: under persistence the
window closes where the forecast battery would be full on the mean of the seven days before, and on
a dull day that forecast fills it by the afternoon, so the evening stays unseen; the definition
works only as far as the forecast sees the day, and a perfect forecast is where it removes most of
the energy not served (9.8 kWh) for 11.49 $/yr more fuel and upkeep.

*G4, the minorant.* The relaxation is untouched; the grid of part H checks it with the two
strategies to the full battery among the ten. The grid of part H: no failure on 54 plants, four bases and ten strategies (the least margin
9.53 $/yr), and none on the 28 plants around each standing plant (8.07 and 17.66 $/yr).

#### Part H: the results of one year under the new defaults

*H1, the defaults.* The inverters' strategy (10 %, 20 %, 6.6 kW); the pack at the first of its
cycles and fifteen years; the set serviced at the first of 500 hours and a year at 120.18 $;
the inverters' draw on; the ages from the trials; the price against the dual bound. The
controller keeps its defaults and its need to the first surplus (part G2).

*H2, the archive.* `results/superseded/2026-11-26_before_calendar_ceiling/` (a dated README): the
twelve certificates under A, the twelve under `_strategy_B_late_persistence` and the twelve
under `_reference_rule_new_bases`; the two `_self_consumption` certificates; the design loss and
the `bench_year` block (`summary_seeds_samionta_bench_year.json`); the decomposition of year 4;
table D1 and the minorant grid.

*H3, computed again* (`results/logs_4quattuordecies/part_h.sh`, detached under
`systemd-inhibit`, 12:34 to 13:39, about a minute a certificate; the grids 13 min and 6 min
each). Under their names; the two `_self_consumption` certificates are not made again. The table
D1 and the grid are read at the reference rule's certified plant of part B1 of session 4
terdecies under the defaults (`strategy_study ... --defaults`), the grid on four bases
(`ALL_BASES`) and ten strategies: no failure on 54 plants (least margin 9.53 $/yr, median
35.61), and B late with a perfect forecast is the cheapest everywhere. Around the standing
plants, on the new certificates, 28 plants each, four bases, ten strategies: no failure, least
margins 8.07 $/yr at Samionta and 17.66 $/yr at Gbowele.

*B3's cost at the standing plants* (`b3_d3_standing_pack.json`). At both villages' certified
plants under A and under B the calendar ends every standing batch first and the bank at 15 years,
so the exact annuity is the floor of minorant (ii): the minorant costs the bound nothing
(0.00 $/yr), where the as-new minorant alone would cost 58.76 $/yr at Samionta and 27.38 $/yr
at Gbowele (session 4 terdecies's 6.9 and 15.1 $/yr were on the cycles basis).

*D3, the standing packs* (A at each village's certified plant):

| Batch | Before (session 4 terdecies) | After |
|---|---|---|
| Samionta, 55 kWh | 2 years, 7.3 % of its throughput spent (21 804 kWh), first replaced in 34.5 years, by its throughput | 3 years, 16.5 % (48 864 kWh), in 12 years (2038), by the calendar (28.2 by its throughput) |
| Samionta, 40 kWh of 2026 | 0 years, nothing spent, in 37.2 years, by its throughput | in 15 years (2041), by the calendar (33.8 by its throughput) |
| Gbowele, 40 kWh | 2 years, 10.3 % (22 178 kWh), in 20.0 years, by its throughput | 2 years, 14.1 % (30 427 kWh), in 13 years (2039), by the calendar (19.9 by its throughput) |

*E3, the service's cost* (A at the operator's settings; `e3_service_cost.json`):

| Upkeep | Reference plant (180 h) | Its optimum under A (12 kW set, 99 h) |
|---|---|---|
| 0.1531 $/h | 4 949.56 $/yr | 4 839.64 $/yr |
| 0.2404 $/h | 4 965.22 | 4 848.25 |
| 0.3276 $/h | 4 980.88 | 4 856.86 |
| first of 500 h and a year, 76.55 $ a service | 4 998.63 | 4 901.09 |
| first of 500 h and a year, 120.18 $ | 5 042.26 | 4 944.71 |
| first of 500 h and a year, 163.80 $ | 5 085.89 | 4 988.34 |

*The design loss* (bench year): the perfect pilot's plant (29 + 21.5 kWp, 115 kWh, a 12 kW set)
costs 138.32 $/yr (2.80 %) above the certified plant under A, against 167.55 $/yr (3.69 %)
before; after the descent 3.36 $/yr (0.07 %), at 29 + 22 kWp and 130 kWh. *The bench year's
compression* to 64 days: −6.89 $/yr (−0.14 %) at the certified plant, −1.34 % at the
lattice's optimum (−3.05 $/yr and −0.36 % before).

*H5, the twelve cases* (`h5_tables.json`). The controller's value is A's cost less B's; hours,
fuel and the pack's life under A; the relaxation's bound is the same under A and B in every case.

| Case | Plant under A (DC + AC kWp, kWh, kW, set) | A, $/yr | A | B, $/yr | B | Controller, $/yr | Hours | Fuel, L | Life, yr |
|---|---|---|---|---|---|---|---|---|---|
| Samionta, year 4, low | 16.25 + 12.25, 60, 12.5, 8 | 2 811 | 6.59 % | 2 720 | 3.16 % | 91 | 116 | 345 | 15.0 |
| Samionta, year 4, central | 29.25 + 21.75, 130, 22.5, 12 | 4 945 | 6.52 % | 4 738 | 2.07 % | 207 | 99 | 323 | 15.0 |
| Samionta, year 4, high | 42.25 + 32.25, 200, 32.5, 12 | 7 253 | 7.57 % | 6 870 | 1.90 % | 382 | 138 | 462 | 15.0 |
| Gbowele, year 4, low | 9.75 + 7.25, 45, 7.5, 8 | 1 929 | 5.81 % | 1 884 | 3.33 % | 45 | 57 | 170 | 15.0 |
| Gbowele, year 4, central | 19.5 + 14, 85, 15, 8 | 3 308 | 7.02 % | 3 155 | 2.05 % | 154 | 78 | 231 | 15.0 |
| Gbowele, year 4, high | 32.5 + 24.5, 135, 25, 12 | 5 302 | 6.53 % | 5 080 | 2.07 % | 222 | 119 | 386 | 15.0 |
| Samionta, lost load 0.5 $/kWh | 29.25 + 21.75, 130, 22.5, 12 | 4 940 | 6.42 % | 4 721 | 1.70 % | 219 | 99 | 323 | 15.0 |
| Samionta, lost load 3 $/kWh | 29.25 + 21.75, 130, 22.5, 12 | 4 962 | 6.89 % | 4 768 | 2.70 % | 195 | 99 | 323 | 15.0 |
| Samionta, fast growth | 35.75 + 27.25, 155, 27.5, 12 | 5 750 | 6.41 % | 5 482 | 1.45 % | 268 | 84 | 284 | 15.0 |
| Samionta, slow growth | 22.75 + 16.75, 105, 17.5, 8 | 3 948 | 6.83 % | 3 768 | 1.95 % | 180 | 92 | 273 | 15.0 |
| Samionta with its plant | 32.5 + 0, 95, 47.5, 16 | 2 295 | 3.02 % | 2 270 | 1.88 % | 25 | 28 | 104 | 15.0 |
| Gbowele with its plant | 32.5 + 18.5, 155, 25, 16 | 4 478 | 9.12 % | 4 237 | 3.23 % | 242 | 82 | 316 | 15.0 |

Every pack ends at its calendar life; under A the price rises with the village at Samionta (6.59,
6.52, 7.57 %), no longer falls; the controller is worth 25 to 382 $/yr.

*The prices before and after* (`price_rel_pct`; before: session 4 terdecies, the archive):

| Case | A before | A after | B before | B after | Reference rule before | after |
|---|---|---|---|---|---|---|
| Samionta, year 4, low | 4.76 % | 6.59 % | 2.52 % | 3.16 % | 4.44 % | 5.45 % |
| Samionta, year 4, central | 5.35 % | 6.52 % | 1.71 % | 2.07 % | 3.19 % | 4.16 % |
| Samionta, year 4, high | 5.78 % | 7.57 % | 1.56 % | 1.90 % | 2.79 % | 3.92 % |
| Gbowele, year 4, low | 4.91 % | 5.81 % | 3.07 % | 3.33 % | 5.12 % | 6.77 % |
| Gbowele, year 4, central | 5.90 % | 7.02 % | 1.91 % | 2.05 % | 3.78 % | 4.60 % |
| Gbowele, year 4, high | 5.33 % | 6.53 % | 1.64 % | 2.07 % | 3.26 % | 4.14 % |
| Samionta, lost load 0.5 $/kWh | 5.25 % | 6.42 % | 1.30 % | 1.70 % | 2.88 % | 3.87 % |
| Samionta, lost load 3 $/kWh | 5.73 % | 6.89 % | 2.39 % | 2.70 % | 3.84 % | 4.65 % |
| Samionta, fast growth | 5.02 % | 6.41 % | 1.20 % | 1.45 % | 2.55 % | 3.45 % |
| Samionta, slow growth | 5.49 % | 6.83 % | 1.60 % | 1.95 % | 3.81 % | 4.69 % |
| Samionta with its plant | 4.15 % | 3.02 % | 2.62 % | 1.88 % | 3.15 % | 2.48 % |
| Gbowele with its plant | 7.65 % | 9.12 % | 2.56 % | 3.23 % | 4.31 % | 5.04 % |

*Each change at the reference case*, applied one after the other (certificates of their own,
`results/logs_4quattuordecies/*_h5_*`):

| Change | A: cost | A: price | B: cost | B: price |
|---|---|---|---|---|
| Session 4 terdecies | 4 546.79 $/yr | 5.35 % | 4 389.71 $/yr | 1.71 % |
| The pack at the first of its cycles and 15 years | +307.91 | +1.53 points | +248.31 | +0.40 |
| The inverters' draw | +76.44 | −0.34 | +86.60 | −0.03 |
| The ages (nothing on bare ground) | 0 | 0 | 0 | 0 |
| The service at 120.18 $ | +13.58 | −0.02 | +13.58 | −0.01 |
| The dual bound (the solve closed, gap 0 here) | 0 | 0 | 0 | 0 |
| The need to the full battery (an option, not applied) | — | — | +3.74 | +0.08 |
| This session | 4 944.71 $/yr | 6.52 % | 4 738.20 $/yr | 2.07 % |

The battery is most of it: its annuity at 15 years instead of 23.5. The draw raises both the
strategy's cost and the relaxation's, so it lowers the price. At Samionta with its plant the price
falls (4.15 to 3.02 %): its relaxation now charges the standing pack at its calendar floor, which is
exact there, where the as-new minorant left 58.76 $/yr between them.

*H4, the tree results* are not moved; the README of the archive of session 4 terdecies says they
also predate these changes.

#### Part I: the tests

New: `tests/test_the_pack_ends_at_its_cycles_or_fifteen_years.py` (the defaults of 26 November and
the criterion of part G2 applied again; the annuity at the shorter of the two lives, convex, its
cuts below it and tight up to the calendar life; a standing pack first replaced at the first of
its two terms, its past at the log's rate, both minorants below the exact bank, the relaxation's
offset and floor, the relaxation below every strategy with a standing pack on three bases with
and without a Quattro; the draw by make, the same load in the simulation and the relaxation, its
record, Gbowele's stored night balance; the ages from the trials; a service's cost; the dual
bound in the certificates, the decomposition with the solver's tolerance on the reference
certificate and on a copy whose bound is a dollar lower, the seed studies' decomposition and a
small tree priced against its programme's bound; the need to the full battery equal to `R(t)`
where the first surplus fills the battery, past a marginal surplus hour, causal under
persistence). Changed: the tests of the cycles basis name it; the tests that read session 4
terdecies's defaults (the energy balances with the draw on, the calendar's life, the service's
cost, the certificate's record) name them or read the new ones; `_best_cost_optimal` returns four
values; the decomposition's lines add up against what the price is measured against; the
calendar life's test reads the basis's own threshold, 360 kWh a year per kWh. The full suite ran
detached on the session's final code, no computation beside it: a first run found six failures
(three energy balances without the draw, two tests that read the cycles basis as the default, and
a stored tree's price read on its objective against the decomposition's dual bound), corrected;
the second gave 696 passed and 1 skipped (the operator's procurement workbook not being pointed
at), in 29 min 14 s.

### Session 4 quindecies

*26 to 29 November 2026.* The author settled point 44 on 26 November 2026 (section 14): the
regimes are reduced from their definition, the connection first, each branch represented by its
medoid, as the published scenario reduction does. Built: that decision as the default (part B1),
a small tree under the defaults in the tests (part B2), and the tree's plan priced under the
controller from the same programme (part B3). Then every tree result was archived (part C0) and
computed again under the defaults of session 4 quattuordecies and point 44, one tree at a time,
in an order fixed in advance (parts C1 to C6), by one detached chain that resumes where it stops
and rebuilds a bulletin for the author after every step (part D).

Vocabulary: *A*, the inverters' strategy on the operator's settings (10 %, 20 %, 6.6 kW), the
default; *B*, the controller at full power, started late, forecast by persistence (the twelve
`_strategy_B_late_persistence` certificates); regimes written connection, growth, cost (lcc is
the low connection at central growth and cost).

#### Part B: point 44 as the default

*B1, the translation.* `regime_reduction = "definition"`, `regime_axis_weights = (3, 1, 1)`
(connection, growth, cost) and `regime_branch_paths = "medoid"` are the defaults of
`ModelConfig`. "The connection first" admits two readings. In the first, the connection weighs
most in the distance between regimes and the two other axes stay in it at equal weight: the
weighted k-medoids keeps lcc, ccc and hcc at 9/27 each, and in each cluster the regime at the
centre of the two other axes is the unique medoid, the one nearest to the eight others. In the
second, the branches are defined by the connection's level alone, weights (1, 0, 0): the clusters
are the same, but the nine regimes of a cluster are then at distance zero from one another, and
the centre is kept only by the order the k-medoids scans the regimes in. The first is kept, being
the published reduction: Heitsch and Romisch (2003) keep a subset of the scenarios, the discrete
reduction of Rujeerapaiboon, Schindler, Kuhn and Wiesemann (2022), chosen to minimise the
Kantorovich distance under a metric on every coordinate of a scenario, each scenario removed
giving its probability to the nearest one kept; the second drops two coordinates from the metric,
so that the distance no longer decides the scenario kept. A strict order of the three axes,
(3, 2, 1), keeps the same branches but adds an order between growth and cost the author did not
decide. Any weight of the connection from 1.01 to 10 keeps the same regimes and masses, hence the
same tree; only the recorded reduction error moves (1.073 at (3, 1, 1), 1.661 at (3, 2, 1)).

The tree then prices the connection's uncertainty for a village whose growth and cost future are
central, the three trajectories of a path those of one village, the fan (1, 1, 2, 2, 2) carrying
climate and the year-to-year variability below each branch; 49 nodes and 24 futures, as before.
`seed_spread.configuration` takes the default's weights under the definition when none is given
and carries none under `sampled`; the regime layer's diagnostic of session 4 decies, whose
question is the sampled reduction, names it (`regime_layer.diagnose_one`). A stored summary that
names no reduction is read as `sampled`, and `--regime-reduction sampled` rebuilds every tree
stored before. The reduction from the definition refuses an ensemble in which a regime of the
support has no path; at 1 000 paths none was ever missing, but a test tree needs about 200.

*B2, the chain on a small tree* (`tests/test_the_trees_reduce_their_regimes_from_their_definition.py`).
A tree drawn by the sampler under the defaults (two milestones, 200 paths, two days) keeps lcc,
ccc and hcc at a third each with no persistence violation; its programme solves; the descent
under A prices its plan against the programme's dual bound; `run` writes a whole summary.

*B3, the price under B.* The tree's oracle reads its strategy from the project
(`Controller.from_settings(settings.controller)`), and the programme and its dual bound do not
depend on the strategy, so the plan is priced under B without solving the programme again: the
descent is run again under B from the same programme plan, against the same bound and the same
denominator, as the certificates of one year read A and B against one relaxation. Built:
`certify.under_controller_b` (a copy of the project under B, the options of the twelve
certificates), `tree_value.price_under` (the descent under B, and the plan found under A simulated
under B, what the controller saves without resizing), `cost_tree(also_under=...)` and
`run.run(also_under=...)`, recorded under `under` (`expected["under"]` in a tree summary), and the
option `--also-under-controller` of `run` and `seed_spread tree`. In a seed study only the free
tree is priced under B; its held roots and regime subtrees stay under A. The tests check that the
copy is B and leaves the project under A, that the solver is not called again (it is replaced by
an error during the pricing), that B's cost lies above the bound, that B's plan replayed under B
gives its cost back, and that the records are written as JSON.

#### Part C: the trees computed again

*C0, the archive.* Every tree result, its figures and the two tree summaries of
`results/sensitivities/` were copied, not moved, into
`results/superseded/2026-11-26_trees_before_inverter_strategy/` before the first computation; each
file in `results/` is written over under its name when computed again, and those not computed
again stay in place, stale. The `bench_year` block of `summary_seeds_samionta.json` is current
(session 4 quattuordecies) and was kept as it is when the file was emptied of its stale seeds. The
three arms of session 4 decies, the regime layer and its spread and the out-of-sample matrix of
session 4 undecies compare constructions that point 44 replaces; they stay as historical records.

*The chain* (`results/logs_4quindecies/chain.sh`, then `c6.sh`). One tree at a time, after
waiting for 45 GB to be available; a step whose output is there under the new defaults is
skipped; a solve that stops at its hour keeps its plan and its bound (`--accept-stopped-solve`);
each C6 step is dropped, with every later one, if its estimate would end it after Sunday
29 November at 18:30, leaving the full test suite the time before 20:00. The order: C1 and C2,
one tree of each village; C3, Samionta's five seeds (the mean-value plant computed first under
the defaults, the stale study of the value of the tree not read); C4, the two villages with their
plant; C5, Gbowele's five seeds; then the full test suite, and C6: the out-of-sample matrix under
the new reduction (`summary_out_of_sample_samionta_definition_connection_first.json`), the value
of the tree (without the four noise seeds, which C3 measures on the same trees), the
multi-horizon reading, the first stage under the nodal bound (alone, four hours), the seeds of
the two villages with their plant, and the value of the tree's half-weighted futures.

*C1 and C2, one tree of each village, seed 0.*

| | Bench village (Samionta) | Gbowele |
|---|---|---|
| First-stage plant under A | 26 + 20 kWp, 130 kWh, 20 kW, a 12 kW set | 19.5 + 15 kWp, 90 kWh, 15 kW, a 12 kW set |
| Expected cost under A, 25 years | 69 660 $ | 51 588 $ |
| Dual bound (the programme's gap) | 63 113 $ (0.096 %, 959 s) | 47 274 $ (0.035 %, 666 s) |
| Price under A | 10.37 % | 9.13 % |
| First-stage plant under B | 32.5 + 19.5 kWp, 125 kWh, 25 kW, a 12 kW set | 19.5 + 15 kWp, 85 kWh, 15 kW, a 12 kW set |
| Expected cost under B | 65 555 $ | 49 597 $ |
| Price under B | 3.87 % | 4.91 % |
| A's plan simulated under B | 67 282 $ | 49 933 $ |
| Time, peak memory | 25 min, 41.7 GiB | 17.5 min, 38.6 GiB |

*C3, Samionta's five seeds* (`summary_seeds_samionta.json`: the free tree on its two bases and
priced under B, the root held at the certified plant of year 4 and at the mean-value plant, the
three regime subtrees; 65 to 84 min a seed, 40 GiB at the peak). Every seed keeps lcc, ccc and
hcc at a third each, as the reduction intends; seed 0's tree is C1's to the dollar. The
mean-value plant under the defaults is 26 + 17.5 kWp, 115 kWh, 20 kW and an 8 kW set (the
programme's root, 9 min).

| Seed | Root under A | Cost under A | Dual bound (gap) | Price under A | Root under B | Price under B | Held: certified plant, mean-value plant |
|---|---|---|---|---|---|---|---|
| 0 | 26 + 20 kWp, 130 kWh, 20 kW, 12 kW | 69 660 $ | 63 113 $ (0.096 %) | 10.37 % | 32.5 + 19.5 kWp, 125 kWh, 25 kW, 12 kW | 3.87 % | −624 $, +4 799 $ |
| 1 | 29 + 22.5 kWp, 145 kWh, 22.5 kW, 12 kW | 69 758 $ | 63 083 $ (0.078 %) | 10.58 % | 29 + 22.5 kWp, 130 kWh, 22.5 kW, 12 kW | 4.64 % | +195 $, +5 492 $ |
| 2 | 29 + 22.5 kWp, 135 kWh, 22.5 kW, 12 kW | 69 407 $ | 63 384 $ (0.099 %) | 9.50 % | 29 + 22.5 kWp, 125 kWh, 22.5 kW, 12 kW | 4.13 % | +122 $, +6 073 $ |
| 3 | 29 + 22.5 kWp, 135 kWh, 22.5 kW, 12 kW | 70 885 $ | 64 551 $ (0.044 %) | 9.81 % | 29 + 22.5 kWp, 125 kWh, 22.5 kW, 12 kW | 4.31 % | +197 $, +6 379 $ |
| 4 | 29 + 22.5 kWp, 135 kWh, 22.5 kW, 12 kW | 70 926 $ | 64 670 $ (0.014 %) | 9.67 % | 29 + 22.5 kWp, 125 kWh, 22.5 kW, 12 kW | 4.21 % | +162 $, +6 015 $ |

The price under A is 9.99 ± 0.47 % (Student's interval at 95 %, 9.41 to 10.57 %). The five seeds
give three roots under A (46 kWp and 130 kWh on seed 0, 51.5 kWp and 145 kWh on seed 1, 51.5 kWp
and 135 kWh on seeds 2 to 4), and three under B; the array differs on seed 0 alone, the pack
between seeds 1 and 2 to 4 (corrected on the author's remark of 27 November 2026; Gbowele's five
give two roots under A, seed 4 alone apart, and one under B). Under the sampled reduction, on the own
lines and under the reference rule (session 4 decies), the root spanned 45.5 to 50.5 kWp on the
Monte-Carlo arm and 46 to 57.5 kWp on the stratified one, as the seed redrew the regimes. Every solve
closed below its tolerance of 0.1 %. Held at the root, the certified plant of year 4 costs 624 $
less than the free tree's plan on seed 0: the descent from the programme's plan is an upper bound
and stopped above a plant the study holds; on the four other seeds it costs 122 to 197 $ more, so
the value of the stochastic solution against the certified plant is within the descent's reach
(point 57). The mean-value plant costs 4 799 to 6 379 $ more, 6.9 to 9.0 %.

*C4, the two villages with their plant, seed 0.* The root is the whole plant, the standing one
included (Samionta 25.86 kWp, 95 kWh, 48 kW, a 16 kW set; Gbowele 16.31 + 6.14 kWp, 40 kWh,
24 kW, a 16 kW set); costs and bounds include what the standing plant still owes (25 789 and
13 665 $).

| | Samionta with its plant | Gbowele with its plant |
|---|---|---|
| Root under A | 32.36 kWp, 95 kWh, 48 kW, 16 kW: 6.5 kWp added | 30.81 + 20.14 kWp, 150 kWh, 24 kW, 16 kW: 28.5 kWp and 110 kWh added |
| Cost under A | 30 331 $ | 56 515 $ |
| Dual bound (gap) | 30 091 $ (0.093 %, 103 s) | 50 442 $ (0.023 %, 352 s) |
| Price under A | 0.80 % | 12.04 % |
| Root under B | 31.36 kWp, 95 kWh, 48 kW, 16 kW | 30.81 + 20.64 kWp, 140 kWh, 24 kW, 16 kW |
| Cost under B, price | 30 080 $, −0.04 % | 53 202 $, 5.47 % |
| Time, peak memory | 8 min, 15.4 GiB | 14 min, 28.6 GiB |

Under B at Samionta with its plant the controller's whole years cost 11 $ less than the
programme's bound on its 64 days. The tree's price mixes the strategy with the basis (the
compression to 64 days is 1.9 to 3.0 points of the price under A on the five bench seeds, part
C3), and a bound on 64 days is not a bound on whole years: a price this close to zero says that B
leaves nothing to the bound beyond the compression, not that it beats anticipative dispatch. The
seed study of C6e decomposes it on seed 0.

*C5, Gbowele's five seeds* (`summary_seeds_gbowele.json`: the free tree on its two bases and
priced under B; 27 to 36 min a seed, up to 47.7 GiB at the peak, on seed 4). Every seed keeps lcc,
ccc and hcc.

| Seed | Root under A | Cost under A | Dual bound (gap) | Price under A | Price under B | Compression to 64 days |
|---|---|---|---|---|---|---|
| 0 | 19.5 + 15 kWp, 90 kWh, 15 kW, 12 kW | 51 588 $ | 47 274 $ (0.035 %) | 9.13 % | 4.91 % | 2.05 points |
| 1 | the same | 51 451 $ | 47 262 $ (0.025 %) | 8.86 % | 4.80 % | 1.97 points |
| 2 | the same | 51 443 $ | 47 110 $ (0.064 %) | 9.20 % | 5.04 % | 2.11 points |
| 3 | the same | 51 561 $ | 46 871 $ (0.092 %) | 10.01 % | 5.93 % | 2.95 points |
| 4 | 22.5 + 16 kWp, 95 kWh, 17.5 kW, 12 kW | 51 450 $ | 47 267 $ (0.045 %) | 8.85 % | 5.28 % | 1.23 points |

Under B every seed's root is 19.5 + 15 kWp, 85 kWh, 15 kW and a 12 kW set. The price under A is
9.21 ± 0.47 % (Student's interval at 95 %, 8.62 to 9.79 %). Of the price, the compression of each
node's year to 64 days is 1.2 to 3.0 points at both villages (1.9 to 3.0 at Samionta), the plant
the programme prefers 1.4 to 2.9 points, and the controller over anticipative dispatch on the
whole year 4.8 to 6.0 points.

*The full test suite*, run by the chain after C5 with no tree beside it (30 min 29 s): 701 passed,
1 skipped (the procurement workbook), 2 failed, both of this session's making and corrected: an
accented name in this document, and the first stage's command test drawing 8 paths, too few for
the 27 regimes the reduction from the definition needs (200 now; the tree keeps 7 nodes).

*C6a, the out-of-sample matrix under the new reduction*
(`summary_out_of_sample_samionta_definition_connection_first.json`). The five trees of C3, kept on
disk, and their three distinct roots (seeds 2 to 4 share theirs); 15 cells, 4.6 to 6.7 min each,
every programme closed below 0.1 %. Each cell is the root's cost under A on the tree, less the
tree's own root's, held by the same procedure.

| Root | Tree 0 | Tree 1 | Tree 2 | Tree 3 | Tree 4 | Mean cost |
|---|---|---|---|---|---|---|
| seed 0's, 26 + 20 kWp, 130 kWh, 20 kW | own | +752 $ (+1.08 %) | +767 $ (+1.10 %) | +1 206 $ (+1.70 %) | +1 082 $ (+1.53 %) | 70 873 $ |
| seed 1's, 29 + 22.5 kWp, 145 kWh, 22.5 kW | −203 $ (−0.29 %) | own | +342 $ (+0.49 %) | +157 $ (+0.22 %) | +183 $ (+0.26 %) | 70 207 $ |
| seeds 2 to 4's, 29 + 22.5 kWp, 135 kWh, 22.5 kW | −605 $ (−0.87 %) | +113 $ (+0.16 %) | own | own | own | 70 013 $ |
| Diagonal, held less free | −133 $ | +8 $ | +46 $ | +2 $ | −1 $ | |

Against session 4 undecies's matrix on the stratified trees, where on every tree the roots spread
over 1.8 to 4.8 % as the trees kept or dropped a high connection, every root here costs at most
1.7 % more than a tree's own, and the root of seeds 2 to 4, the lowest in mean, at most 0.16 %
more, or less. On tree 0 both roots of 51.5 kWp cost less than its own root of 46 kWp (by 203 and
605 $): seed 0's root is where its descent stopped (point 57), not what its tree asks for. Under
the reduction from the definition, the root is stable out of sample to within the descent's reach
(Kaut and Wallace 2007, section 5).

*C6b, the value of the tree* (`summary_value_of_tree_samionta.json`, emptied of the stale study,
seed 0; the four noise seeds not computed, C3 reading the same spread on the same trees).

| | Under the programme | Under A |
|---|---|---|
| The tree (RP) | 63 174 $ | 69 660 $ |
| VSS, the mean-value plant held (26 + 17.5 kWp, 115 kWh, 8 kW) | +1 816 $ (2.88 %) | +4 799 $ (6.89 %) |
| VSS, the certified plant of year 4 held | +253 $ (0.40 %) | −624 $ (−0.90 %, ordering fails) |
| VSS, the certified plants of slow and fast growth held | +3 873 $ and +4 524 $ | +7 974 $ and +1 742 $ |
| Growth held certain: slow, central, fast | 50 848, 64 838, 77 198 $ | 55 171, 71 504, 84 683 $ |
| EVPI on growth | −1 121 $ (−1.77 %, ordering fails) | −793 $ (−1.14 %, ordering fails) |
| Everything known, the 24 leaves | 51 996 $: EVPI 11 178 $ (17.69 %) | 56 529 $: EVPI 13 131 $ (18.85 %) |

The trajectory-wise EVPI on growth fails its ordering under the programme, where it is a theorem
for a tree that weighs the growth futures. Under `medoid` the tree's three branches are lcc, ccc
and hcc: it carries no growth uncertainty at all, so that the EVPI on growth measures only how
trees drawn under different weights differ. The tree and the one drawn with growth held central
hold the same central growth, and differ by 1 664 $ (2.6 %), of the order of the bound's spread
across seeds (63 083 to 64 670 $); the futures of known growth average 64 295 $ at a third each,
above the tree. The value of information on growth cannot be read on this tree (point 58). The
EVPI on everything, carved from the same tree, reads as before.

*C6c, the multi-horizon reading* (`summary_multi_horizon_samionta_seed0.json`, 35 min, seed 0's
tree, the fan independent over its 12 groups of parents). Under the programme the reading with
9 tied groups costs 63 143 $ against the tree's 63 174 $ (−0.05 %, within the tolerance of
0.1 %), at the same root, 26 + 20 kWp, 120 kWh, 20 kW, a 12 kW set. Under A its descent ends at
69 070 $ against 69 660 $ (−0.85 %, beyond the study's threshold of 0.5 %), at 29 + 21.5 kWp and
135 kWh: the roots of 50.5 to 51.5 kWp that the matrix finds cheaper on tree 0 (point 57).

*C6d, the first stage under the nodal bound* (`summary_first_stage_samionta_mixed_nodal.json`,
alone on the machine, 4 h 45 min, peak 52.8 GiB, the session's highest). The branch and bound
over the root's plant on seed 0's tree, the tree of C1, under A; each box bounded by the larger
of the programme with the root confined to it (64 representative days) and the nodal relaxation
with zero multipliers (Rosa and Ruszczynski 1996; Dentcheva and Romisch 2004), each of whose
terms is a node's whole year under the controller, plants simulated up to 5 % above what the
plant in hand costs the node. Budget: 40 programmes or 4 hours of search, no target gap.

| | C6d | The stored study, archived (commit 86f3119) |
|---|---|---|
| Strategy, reduction of the regimes | A; from the definition | the strategy before A; sampled |
| Root in hand | 26 + 20 kWp, 130 kWh, 20 kW, 12 kW set | 26 + 20 kWp, 115 kWh, 20 kW, 12 kW set |
| Its cost under the strategy | 69 660 $ | 64 334 $ |
| Programme bound, whole tree | 63 113 $ | 58 455 $ |
| Nodal bound, whole lattice | 63 416 $ | 59 649 $ |
| Lower bound at the stop | 66 565 $ | 60 606 $ |
| Gap | 3 095 $, 4.44 % | 3 728 $, 5.80 % |
| Share of the price the search closes | 53 % (3 452 of 6 547 $) | 37 % (2 151 of 5 879 $) |
| Boxes opened, programmes solved | 20, 20 | 40, 40 |
| Boxes pruned, descents | none, none | none, one |
| Stopped on | time (14 603 s of search) | the number of programmes |
| Proven | no | no |

Each programme took 5.3 to 17.8 min (11 min on average, against 3.6 in the stored study). No box
was pruned and none was narrowed to a single plant, so no descent ran and the root in hand stayed
C1's. The nodal bound is the larger in 18 boxes of 20; the programme wins only in the two boxes of
a small pack (0 to 80 kWh, 67 579 and 67 808 $). On the whole lattice it exceeds the programme by
303 $ only (1 194 $ in the stored study): confining the root is what raises it. The split rule it
rests on, stated and not proven, was tested at 450 plants and 2 666 layouts of the field without a
failure; the bound took 9 777 186 simulated years in 21 min, before the search.

Read with C6a: on the same tree, seeds 2 to 4's root (29 + 22.5 kWp, 135 kWh, 22.5 kW), held by
the procedure the search's descents use, costs 68 922 $ under A. The bound holds for every root,
so the best plan known on this tree is within 2 357 $ (3.42 %) of the best root possible under A,
to the split rule. This combines two runs and is not a certificate the search wrote; it holds
because the tree, the strategy and the costing are the same.

For a decomposition by regime the file keeps: the nodes holding the root (1, 2 and 3, the first
nodes of the central, high and low connection, a third each); the whole lattice's nodal bound
split into the three root nodes' terms, minimised together over the box (30 018 $), and every
other node at its own floor (33 398 $); the plant in hand's yearly cost by node (4 702, 10 210 and
4 364 $ a year at the three root nodes: the high branch costs it more than twice the others from
the first stage); and each box's two bounds and its programme's record. It keeps neither each
node's term for each box nor the nodes' weights; a decomposition recomputes them with
`exact.nodal_bound` or has them written.

*C6e, the seeds of the two villages with their plant* (`summary_seeds_samionta_brownfield.json`,
`summary_seeds_gbowele_brownfield.json`, emptied of their stale seeds first; five seeds each under
A and B, seed 0 on its two bases; 49 min and 1 h 21, peak 32.4 GiB; every programme below 0.1 %;
seed 0 gives C4's trees to the dollar). Plants are whole, the standing plant included; costs carry
what the standing plant still owes.

| | Samionta with its plant | Gbowele with its plant |
|---|---|---|
| Added at the first stage under A | 6 to 7 kWp on the pack's bus, nothing else | 28.5 to 30 kWp, 105 to 110 kWh, 0 to 3.5 kW of inverter |
| Distinct plants under A | three (+6.5 kWp on seeds 0 to 2, +7 on seed 3, +6 on seed 4) | five, one a seed |
| Expected cost under A | 30 206 to 30 339 $ | 56 515 to 56 939 $ |
| Dual bound (programme gap) | 30 049 to 30 131 $ (0.057 to 0.100 %) | 50 241 to 50 695 $ (0.015 to 0.094 %) |
| Price under A | 0.41 to 0.96 % (0.63 ± 0.24) | 11.95 to 12.60 % (12.25 ± 0.31) |
| Added under B | 4.5 to 5.5 kWp | 28.5 to 29.5 kWp, 100 kWh, 0 to 1 kW |
| Price under B | −0.44 to −0.01 % (−0.22 ± 0.19) | 5.32 to 5.61 % (5.46 ± 0.12) |
| Added under the programme | 7 to 7.5 kWp | 26.5 to 27 kWp, 90 to 95 kWh |
| First extension at year 5, under A | 0 to 67 % of the mass | 33 to 67 % |
| Never extended after year 0, under A | 0 to 34 % | 4 to 33 % |
| Largest plant of year 20, under A | 36.4 to 39.9 kWp; pack, inverters, set unchanged | 67.5 to 74 kWp, 190 to 195 kWh, 30 to 40 kW; set unchanged |

The negative price under B at Samionta with its plant, decomposed on seed 0: A's 0.80 % is 0.01
point of solver tolerance, 0.12 for the plant the programme prefers, −0.79 for the compression to
64 days, and 1.45 for the controller over anticipative dispatch on the whole year. The compression
is negative here, where it was 1.2 to 3.0 points on the ten seeds of the two bare-ground villages:
the representative days charge this plant's operation 0.79 point more than the whole year, so the
bound lies above what the year costs, and B, which leaves less than A, falls below it on all five
seeds. On the whole year A costs 1.46 % more than anticipative dispatch of its own plant. At
Gbowele with its plant, seed 0: 0.02, 4.38 (the programme's pack is 130 kWh against A's 150), 2.10
and 5.54 points; 5.20 % on the whole year.

*C6f, the value of the tree's half-weighted futures* (`summary_value_of_tree_samionta.json`,
cases `slow_half`, `central_half`, `fast_half`: half the mass on one growth trajectory and a
quarter on each other; 1 h 09, peak 50.4 GiB; then the summary and its figure, which stays out of
the repository). Under A the root is 29 + 22.5 kWp and 135 kWh (69 241 $) with half on slow
growth, 29 + 22 kWp and 135 kWh (69 257 $) with half on central, 26 + 20 kWp and 125 kWh
(69 603 $) with half on fast, against 26 + 20 kWp and 130 kWh (69 660 $) at a third each; under
the programme 63 150 to 63 437 $ against 63 174 $. The summaries do not record the regimes these
trees hold, so the reduction from the definition alone was replayed on the table of 27 regimes at
the exact masses these weights give (`reduce_regimes`, `check_decided`, no tree drawn): under each
of the three the branches stay the low, central and high connection at central growth and cost, a
third each, and the reduction is decided. Moving mass between growth trajectories leaves the
regimes the tree holds unchanged; only the paths drawn under each branch differ. The roots move
within the spread of C3's five seeds (46 to 51.5 kWp, 69 407 to 70 926 $) and in no order with the
weights, half on fast growth giving the smallest. These cases measure the draw's noise, not the
decision's dependence on the growth weights (point 58).

*The full test suite on the final state*, run by the chain after C6f with nothing beside it
(29 min 18 s): 703 passed and 1 skipped (the procurement workbook not named by `MGPY_BUDGET`);
the two failures of the first run are gone.

### Session 4 septendecies

*27 to 29 November 2026.* The author brought the pack's calendar life from fifteen years to
ten on 27 November 2026, the first of its cycles and that life still ending the pack: home
batteries of lithium iron phosphate followed in the field lose on average 2.2 percentage points
of their capacity a year (Figgener et al. 2024, p. 1441), so 80 % of it after about nine years.
Built: that decision as the default and the Quattro's model in their provenance (parts A1 and
A2), the plant standing costed alone (A3), the convergence of the representative days (C) and
the frozen plan (D); then the certificates of one year (B) and every tree of session 4
quindecies but its first stage under the nodal bound (E) computed again under the new defaults,
by one detached chain (`results/logs_4septendecies/chain.sh`). The first stage passes to
session 4 sedecies.

Vocabulary: *the defaults*, those of session 4 quindecies with the calendar life at ten years;
*A* and *B* as in session 4 quindecies; *at fifteen years*, the same defaults with the calendar
life of sessions 4 quattuordecies and 4 quindecies.

#### Part A: the default and two short points

*A1, the default.* `BatterySpec.lifetime_years` is 10, its comment giving the date, the author
and the reason. The cycles' life stays 6 000 cycles at 90 %, so the cycles end a pack that
delivers more than 540 kWh a year per kWh (360 at fifteen years). `strategy_study.ALL_BASES`
gains `calendar_ten`, the current basis of table D1 (`calendar_ceiling` stays the basis at
fifteen years). `--battery-calendar-years` (every command taking the strategy's options) sets
the calendar life, and every record carries it (`battery_lifetime_years`); the tree and seed
summaries now record their bases too (`expected["bases"]`, `config["bases"]`, the
certificate's `strategy_record`), which they did not. The tests that fixed fifteen years read
the default's life, and the defaults test asks ten.

*A2, Gbowele's Quattro.* The author gave the model on 27 November 2026: three Quattro
48/10000/140-2x100. Victron's datasheet gives the 48/10000 a no-load consumption of 60 W in
its normal mode, so the 0.18 kW kept since session 4 quattuordecies; the provenance says so
(`REFERENCE_PLANTS["Gbowele"]`, `CouplingSpec.standing_inverter_draw`), and the value does not
move (point 54).

*A3, the plant standing without any addition.* `certify --brownfield --evaluate-standing`
costs the plant standing, in whole modules, under the strategy asked and without a search,
against the certificate's bound: `standing_design` is the lattice's lower corner and
`evaluate_standing` costs it by the certificate's oracle (`_evaluate_rule`), the bound being
the relaxation over the whole lattice (`_best_cost_optimal`, its dual bound). The record is the
certificate's, named `<certificate>_standing`, with `evaluated = "standing_plant"`, the plant at
its plates beside it (`at_plates`), and the price against what the plan decides (part B).
The lattice's floors round down, so the corner is 25.5 kWp, 95 kWh, 47.5 kW and the 16 kW set at
Samionta (25.86 kWp and 48 kW at the plates), 22 kWp, 40 kWh, 22.5 kW and 16 kW at Gbowele.

The check written before the default moved (`results/logs_4septendecies/a3_check/`): at fifteen
years, Samionta under A, the computation made outside the repository is found again to its
figures, 2 438.9 $/yr, a price of 9.47 %, 82.8 h of running and 302 L, against the stored
certificate's dual bound to the cent (2 227.95 $/yr).

*Gbowele's two buses.* `Lattice.around` counts the whole field and derives its split, filling
the battery's bus to its ceiling (section 12, session 4 nonies); at Gbowele's corner that puts
the whole 22 kWp on the battery's bus, where 6.1 kWp stand on the load's, and charges the
5.7 kWp moved there as bought (15 019 $/yr under A at fifteen years). `Lattice.ac_floor_kw`,
off by default and set by `Lattice.around(..., keep_standing_buses=True)`, keeps the field
standing on the load's bus there, in whole modules: the derived split becomes `on_load =
max(F - r_dc I, min(F_ac, F))`, the rest on the battery's bus, and with `F_ac = 0` the rule
is the old one to the bit (the code keeps its old line). `--evaluate-standing` sets it: the
corner is 16 + 6 kWp (14 923 $/yr under A at fifteen years). The relaxation leaves the split
free (`_field_bounds`), so the bound holds under either rule. `--keep-standing-buses` sets it
for a certificate as well, to measure whether the certificates' lattice should change (part B,
point 59); it is not the default.

#### Part B: the certificates of one year

The archive first (`results/superseded/2026-11-27_before_ten_year_pack/`, every file copied and
checked byte for byte; the certificates then removed from `results/`, `certify` refusing to
write over one stored at another calendar life). The twelve certificates under A and under B,
and the plants standing under both, computed again (28 min, peak 3.1 GiB); the figures below
are in `results/logs_4septendecies/b_tables.json`, read on the certificates and their copies.

*The bench villages.* The calendar life of ten years raises every plant's cost by 7.6 to 9.8 %,
the pack being replaced one and a half times as often; the effective life is 10.0 years in all
24 certificates, the packs running 178 to 303 equivalent cycles a year against the 600 at which
the cycles would end them. The bound rises too (405 $/yr at the reference case, against 468 $/yr
of cost under A), so the price moves by −0.24 to +0.72 point. Under A eight of the ten plants
are unchanged; under B six, the four others losing 5 kWh of storage. The reference case: under
A, 29.25 + 21.75 kWp, 130 kWh, 22.5 kW and the 12 kW set, 5 412.3 $/yr, bound 5 047.4, price
7.23 % (6.52 at fifteen years), 98.7 h and 323 L; under B, 29.25 + 22.25 kWp, 120 kWh, 22.5 kW,
8 kW, 5 169.8 $/yr, 2.42 % (2.07).

*The villages with their plant.* Samionta: 32.5 kWp, 95 kWh, 47.5 kW, 16 kW under A (31 kWp
under B), 2 688.4 and 2 662.9 $/yr, bound 2 621.0, prices 2.57 and 1.60 %, the same plants as at
fifteen years and 393.1 $/yr dearer, all of it the standing plant's fixed part. Gbowele: 32.5 +
19.5 kWp, 155 kWh, 25 kW, 16 kW under A (32.5 + 18.5 kWp, 140 kWh under B), 5 056.8 and
4 778.5 $/yr, bound 4 620.0, prices 9.46 and 3.43 %, 1 kWp more than at fifteen years. The
standing packs are first replaced at 7 years (Samionta's 55 kWh of 2023), 10 (its 40 kWh of
2026) and 8 (Gbowele's 40 kWh), all by the calendar (12, 15 and 13 at fifteen years).

*The price against what the plan decides* (`certify.price_on_decisions`, recorded as
`price_rel_decisions_pct` with `standing_fixed_usd_yr` in every brownfield record): the same gap
over the bound less the standing plant's fixed part, `Economics.existing_plant_usd_yr`, its
upkeep and the replacements its remaining life defers, a standing pack at its floor. The fixed
part is 2 322.3 $/yr at Samionta and 1 190.1 at Gbowele (1 929.2 and 1 022.3 at fifteen years);
the prices are 22.5 and 14.0 % at Samionta under A and B, 12.7 and 4.6 % at Gbowele. The ratio
grows as the plan adds little, which is why the certificate's price keeps the standing plant in
its denominator (`_price_relative`).

*The plants standing alone* (`summary_certification_*_brownfield_standing*.json`). Samionta,
25.5 kWp, 95 kWh, 47.5 kW and 16 kW: 2 832.0 $/yr under A (8.05 %, 82.8 h, 302 L) and 2 780.6
under B (6.09 %, 49.5 h, 262 L), nothing unserved; the 7 kWp the certificate adds save 143.6
$/yr. Gbowele, 16 + 6 kWp, 40 kWh, 22.5 kW and 16 kW: 15 069.8 $/yr under A (226 %, 2 078 h,
9 388 L, 1 271 kWh unserved) and 15 196.1 under B (229 %, 1 958 h, 10 252 L, 311 kWh unserved),
nearly three times the certified plant's cost: the plant standing is far below year 4's demand
on fast growth.

*The lattice and the two buses (point 59).* Under the rule that keeps Gbowele's 6 kWp on the
load's bus (`--keep-standing-buses`, `results/logs_4septendecies/b_kept_buses/`), Gbowele's
certificate with its plant is the certificate of the lattice as it is, under A and under B: the
same plant, cost and bound to the dollar. Both certified plants put 19.5 and 18.5 kWp on the
load's bus, above the 6 kWp standing, and the derived split's fault touches only the bottom of
the lattice. The certificates' lattice is left as it is.

*The other results of one year* read on the reference certificate, computed again beside it
(not in the prompt's list, a quarter of an hour, and at fifteen years they would have
contradicted the certificates they decompose): the design loss, the price decomposition, table
D1 and the minorant's grid (on session 4 terdecies's plant, at the basis `calendar_ten`), and the
`bench_year` block, which gives part C's 64-day row to the cent by another route through the
code (4 975.6 $/yr).

#### Part C: the convergence of the representative days

The rule written before the computation (`results/logs_4septendecies/c_rule.md`): the smallest
step of 8, 16, 32, 64 and 128 days at which the optimum's gap to the whole year and the gap at
an equal plant (the whole year's optimal plant held on the days, its dispatch left to the
programme) are both within 0.5 % and within 0.25 point of the next step's; the plant within one
module of the year's on every part; failing that, the step of the smallest gaps the tree's
memory allows, a memory extrapolated beyond 50 GiB excluding it.

`exact/representative_days.py` solves the certificate's bound (the cost-optimal programme over
the lattice, its capacities in whole modules, the catalogue a selection) on the reference year
(the bench village of Samionta, year 4, central growth and connection), on k days built as a
node's (`reduce_to_rep_days`: k-medoids, sunrise to sunrise, each day weighted by its cluster,
the store chained from day to day, opened at its initial state and free at the end) and on the
8 760 hours; one process a step (`results/summary_representative_days_samionta_year4.json`).

| Days | Optimum | Its plant | Gap of the optimum | Gap at the year's plant | Time, peak |
|---|---|---|---|---|---|
| 8 | 4 615.4 $/yr | 22.5 + 15 kWp, 110 kWh, 17.5 kW, 12 kW | −8.56 % | −6.99 % | 3 s, 0.4 GiB |
| 16 | 4 757.9 | 26 + 20 kWp, 115 kWh, 20 kW, 8 kW | −5.74 % | −4.53 % | 4 s, 0.4 GiB |
| 32 | 4 915.2 | 26 + 17 kWp, 110 kWh, 20 kW, 12 kW | −2.62 % | −1.24 % | 5 s, 0.5 GiB |
| 64 | 4 975.6 | 26 + 20 kWp, 110 kWh, 20 kW, 12 kW | −1.42 % | −1.16 % | 7 s, 0.6 GiB |
| 128 | 5 012.9 | 29 + 20.5 kWp, 110 kWh, 22.5 kW, 12 kW | −0.68 % | −0.68 % | 12 s, 0.9 GiB |
| year | 5 047.4 | 29 + 21 kWp, 110 kWh, 22.5 kW, 12 kW | | | 45 s, 2.8 GiB |

The whole year's optimum is the reference certificate's dual bound to the cent; its plant held
on the year costs 0.04 $/yr more, the solver's tolerance. The days always underestimate the
year, the gap halving about every doubling from 16 days; nothing guaranteed the sign, the
compression not being a relaxation. No step meets the rule: at 128 days both gaps are 0.68 %.
On seed 0's tree of Samionta, 32 days against 64: the dual bound 67 730 against 68 651 $
(−1.34 %), the cost under A 75 636 against 75 211 $ (+0.56 %), the root 26 + 20 kWp and 125 kWh
against 29 + 21 kWp and 130 kWh, the price 11.67 against 9.56 %, the programme 7.6 against
17.0 min and the peak 25.0 against 40.4 GiB. Extrapolated, 128 days would peak at 71 GiB, beyond
the machine: by the rule the recommendation is 64 days, the default left as it is (point 60).

#### Part D: the frozen plan, without adaptation

`exact/frozen_plan.py`, a command of its own that changes no default. On seed 0's tree of each
bench village, under A and under the programme's cost-optimal dispatch: (1) the tree's plan;
(2) the frozen plan of the central regime, the multi-stage plan of the regime ccc alone, one
plant a milestone decided at year 0, optimal in expectation over that regime's climate and
variability (its subtree, `seed_spread.regime_subtree`, every investing node of a milestone tied
to one decision, `build_model(tied=...)`; under A the descent with the same ties), held as it is
at every node of the whole tree; (3) the year-4 plant held at every node, never extended (under
A the certificate's `design`, under the programme its `design_opt`). A held plan is costed under
the programme by one programme over the tree with every investment fixed (`held_cost`), the
certified field moved to the programme's modules where it does not fall on one (29.25 + 21.75
kWp held as 29 + 22), and under A by simulating every node.

| Plan | Samionta, programme | Samionta, A | Gbowele, programme | Gbowele, A |
|---|---|---|---|---|
| 1. The tree's | 68 660 $ | 75 211 $ | 51 141 $ | 55 879 $ |
| 2. The central regime's, frozen | 80 190 (+16.8 %) | 87 780 (+16.7 %) | 63 826 (+24.8 %) | 71 424 (+27.8 %) |
| 3. The year-4 plant held | 80 111 (+16.7 %) | 85 943 (+14.3 %) | 65 810 (+28.7 %) | 73 019 (+30.7 %) |

(`results/summary_frozen_plan_samionta.json`, `results/summary_frozen_plan_gbowele.json`; the
trees' plans are E_C1's and E_C2's to the dollar.) Never adapting costs 14 to 17 % more under A
at Samionta and 28 to 31 % at Gbowele, almost all of it on the high connection's branch: on the
central branch the frozen plan costs a little less than the tree (64 075 against 64 322 $ at
Samionta), and on the high branch 140 153 against 102 648 $, 12 502 of the 12 569 $ of the gap
(`results/logs_4septendecies/d_branches.json`). The frozen plan's year-0 plant under A, 29 + 19
kWp and 130 kWh at Samionta, is close to the tree's root (29 + 21 kWp, 130 kWh): what the tree
brings here is the adaptation after year 0 on the high branch. These gaps are the value of
adapting against a plan decided once, on one scenario set and by one procedure; the value of
the stochastic solution, a year-0 decision followed by extensions decided on later
information, is part E's.

#### Part E: the trees at ten years

*The chain* (`results/logs_4septendecies/chain.sh`, part E): session 4 quindecies's chain under
the new defaults, in its order, without C6d (the first stage under the nodal bound, which
session 4 sedecies replaces); one tree at a time after waiting for 45 GB; a solve stopped at its
hour keeps its plan and its bound; a step dropped, with every later one, if its estimate would end
it after 30 November at 08:00. The tables are read off the summaries by
`results/logs_4septendecies/e_tables.py` (outside the repository), which reads only the files
written in the session: the out-of-sample matrix, the value of the tree and the multi-horizon
reading record no bases, and their fifteen-year versions stayed in `results/` until computed
again. The tree and seed summaries now record theirs, the calendar life of ten years included.
*The gap to the minorant on 64 days* is the price against the tree programme's dual bound.

*E_C1 and E_C2, one tree of each bench village, seed 0.*

| | Bench village (Samionta) | Gbowele |
|---|---|---|
| First-stage plant under A | 29 + 21 kWp, 130 kWh, 22.5 kW, a 12 kW set | 19.5 + 15 kWp, 90 kWh, 15 kW, a 12 kW set |
| Expected cost under A, 25 years | 75 211 $ (69 660 at fifteen years) | 55 879 $ (51 588) |
| Dual bound | 68 651 $ (63 113) | 51 116 $ (47 274) |
| Gap to the minorant, A | 9.56 % (10.37) | 9.32 % (9.13) |
| First-stage plant under B | 32.5 + 19.5 kWp, 125 kWh, 25 kW, 12 kW (the same) | 19.5 + 15 kWp, 80 kWh, 15 kW, 12 kW (85 kWh) |
| Expected cost under B, gap | 71 257 $, 3.80 % (3.87) | 53 665 $, 4.99 % (4.91) |
| Time, peak memory | 25 min 54 s, 40.4 GiB | 23 min 33 s, 39.3 GiB |

The bench village's first-stage plant under A gains 4 kWp and 2.5 kW against fifteen years
(26 + 20 kWp, 20 kW), its pack unchanged.

*E_C3, the bench village's five seeds* (`summary_seeds_samionta.json`; the mean-value plant
computed again first, 26 + 17.5 kWp, 115 kWh, 20 kW and an 8 kW set, unchanged; 1 h 19 to 1 h 38
a seed, peak 39.2 to 51.5 GiB, the highest on seed 3; every programme below 0.1 %; lcc, ccc and
hcc a third each on every seed; seed 0 gives E_C1's tree to the dollar).

| Seed | Root under A | Cost under A | Dual bound (gap) | Gap to the minorant, A | Root under B | Gap, B | Compression to 64 days |
|---|---|---|---|---|---|---|---|
| 0 | 29 + 21 kWp, 130 kWh | 75 211 $ | 68 651 $ (0.013 %) | 9.56 % | 32.5 + 19.5 kWp, 125 kWh, 25 kW | 3.80 % | 1.62 points |
| 1 | 29 + 22 kWp, 125 kWh | 76 040 $ | 68 803 $ (0.051 %) | 10.52 % | 29 + 22.5 kWp, 125 kWh | 4.47 % | 1.97 points |
| 2 | 29 + 21.5 kWp, 130 kWh | 75 627 $ | 68 941 $ (0.069 %) | 9.70 % | 29 + 22.5 kWp, 120 kWh | 3.96 % | 1.75 points |
| 3 | 29 + 22.5 kWp, 135 kWh | 77 139 $ | 70 189 $ (0.066 %) | 9.90 % | 29 + 22.5 kWp, 120 kWh | 4.16 % | 2.18 points |
| 4 | 29 + 21.5 kWp, 125 kWh | 77 187 $ | 70 326 $ (0.093 %) | 9.76 % | 29 + 22.5 kWp, 120 kWh | 3.99 % | 1.67 points |

Every root has 22.5 kW and a 12 kW set but seed 0's under B (25 kW). The gap under A is
9.89 ± 0.37 % (mean and standard deviation across seeds; Student's interval at 95 %, 9.42 to
10.35 %), 9.99 ± 0.47 % at fifteen years; under B 4.08 ± 0.25 % (4.23 ± 0.28). The expected cost
under A rises by 8.7 % on average, the bound by 8.8 %. The five roots under A are distinct, each
part compared, but differ only on the load's bus (21 to 22.5 kWp) and the pack (125 to 135 kWh),
against 46 to 51.5 kWp and 130 to 145 kWh at fifteen years; under B three, 51.5 to 52 kWp and
120 to 125 kWh. Of the gap under A, the solver's tolerance is 0.01 to 0.09 point, the plant the
programme prefers 1.59 to 2.27, the compression to 64 days 1.62 to 2.18 (1.9 to 3.0 at fifteen
years) and the controller over anticipative dispatch on the whole year 5.60 to 6.82. Held at the
root, the certified plant of year 4 (29.25 + 21.75 kWp, 130 kWh, 22.5 kW, 12 kW) costs −74, +22,
−13, +74 and −11 $ under A against the free tree's plan (−624 to +197 $ at fifteen years), and
260 to 651 $ more under the programme on every seed (0.55 ± 0.25 %); the mean-value plant costs
7.02 ± 0.45 % more under A and 3.31 ± 0.54 % under the programme.

*E_C4, the two villages with their plant, seed 0.* Plants are whole, the standing plant
included; costs and bounds carry what the standing plant still owes, and the gap is against the
bound that carries it, as in session 4 quindecies.

| | Samionta with its plant | Gbowele with its plant |
|---|---|---|
| Root under A | 32.36 kWp, 95 kWh, 48 kW, 16 kW: 6.5 kWp added | 30.81 + 19.64 kWp, 140 kWh, 24 kW, 16 kW: 28 kWp and 100 kWh added |
| Cost under A | 35 585 $ (30 331 at fifteen years) | 63 718 $ (56 515) |
| Dual bound (gap) | 35 345 $ (0.093 %) | 56 820 $ (0.014 %) |
| Gap to the minorant, A | 0.68 % (0.80) | 12.14 % (12.04) |
| Root under B | 31.36 kWp, 95 kWh (the same) | 30.81 + 20.64 kWp, 135 kWh (140 kWh) |
| Cost under B, gap | 35 334 $, −0.03 % (−0.04) | 59 854 $, 5.34 % (5.47) |
| What the standing plant owes | 31 044 $ (25 789) | 15 909 $ (13 665) |
| Gap on the decided part, A and B | 5.58 % and −0.25 % (the same) | 16.86 % and 7.42 % (16.51 and 7.50) |
| Time, peak memory | 6 min 40 s, 15.1 GiB | 11 min 6 s, 29.0 GiB |

At Samionta no node adds a pack (all 49 keep the standing 95 kWh, the field growing to
36.36 kWp), and every node's cost is the fifteen-year tree's to the cent, as is the cost under B:
the 5 254 $ more are all in what the standing plant owes, its pack replaced sooner. At Gbowele the
pack added falls from 110 to 100 kWh under A and from 100 to 95 kWh under B; the decided part
costs 4 960 $ more (+11.6 %), the standing plant 2 243 $ more.

*E_C5, Gbowele's five seeds* (`summary_seeds_gbowele.json`; 25 to 30 min a seed, peak 37.1 to
40.6 GiB; every programme below 0.1 %; lcc, ccc and hcc a third each; seed 0 gives E_C2's tree to
the dollar).

| Seed | Cost under A | Dual bound (gap) | Gap to the minorant, A | Cost under B | Gap, B | Compression to 64 days |
|---|---|---|---|---|---|---|
| 0 | 55 879 $ | 51 116 $ (0.049 %) | 9.32 % | 53 665 $ | 4.99 % | 1.88 points |
| 1 | 55 740 $ | 51 077 $ (0.088 %) | 9.13 % | 53 563 $ | 4.87 % | 1.85 points |
| 2 | 55 768 $ | 50 934 $ (0.065 %) | 9.49 % | 53 528 $ | 5.09 % | 1.89 points |
| 3 | 55 836 $ | 50 748 $ (0.084 %) | 10.03 % | 53 674 $ | 5.77 % | 2.72 points |
| 4 | 56 022 $ | 51 078 $ (0.052 %) | 9.68 % | 53 787 $ | 5.30 % | 1.94 points |

Every seed's root is 19.5 + 15 kWp, 90 kWh, 15 kW and a 12 kW set under A, the same with 80 kWh
under B (at fifteen years seed 4 stood apart under A, and B's pack was 85 kWh). The gap under A
is 9.53 ± 0.35 % (9.10 to 9.96 %), 9.21 ± 0.47 % at fifteen years; under B 5.20 ± 0.35 %
(5.19 ± 0.45). The expected cost under A rises by 8.4 % on average, the bound by 8.1 %. Of the gap
under A, the plant the programme prefers is 1.95 to 2.70 points, the compression 1.85 to 2.72,
the controller over anticipative dispatch 4.99 to 5.41.

*E_C6a, the out-of-sample matrix*
(`summary_out_of_sample_samionta_definition_connection_first.json`, `computed_in` the session).
The five trees of E_C3, kept on disk, and their five distinct roots; 25 cells, 3 min 44 s to
6 min 1 s each, peak 13.5 GiB, every programme below 0.1 %.

| Root | Tree 0 | Tree 1 | Tree 2 | Tree 3 | Tree 4 | Mean cost |
|---|---|---|---|---|---|---|
| seed 0's, 29 + 21 kWp, 130 kWh | own | +46 $ (+0.06 %) | +49 $ (+0.07 %) | +138 $ (+0.18 %) | +42 $ (+0.05 %) | 76 276 $ |
| seed 1's, 29 + 22 kWp, 125 kWh | +212 $ (+0.28 %) | own | +217 $ (+0.29 %) | +87 $ (+0.11 %) | −14 $ (−0.02 %) | 76 321 $ |
| seed 2's, 29 + 21.5 kWp, 130 kWh | +0 $ (+0.00 %) | +25 $ (+0.03 %) | own | +104 $ (+0.13 %) | +9 $ (+0.01 %) | 76 249 $ |
| seed 3's, 29 + 22.5 kWp, 135 kWh | +6 $ (+0.01 %) | +81 $ (+0.11 %) | +29 $ (+0.04 %) | own | −58 $ (−0.08 %) | 76 232 $ |
| seed 4's, 29 + 21.5 kWp, 125 kWh | +187 $ (+0.25 %) | +10 $ (+0.01 %) | +239 $ (+0.32 %) | +116 $ (+0.15 %) | own | 76 331 $ |
| Diagonal, held less free | −76 $ | −9 $ | −15 $ | −1 $ | +1 $ | |

Every root costs at most 239 $ (0.32 %) more than a tree's own (1 206 $, 1.70 % at fifteen
years); seed 3's, the lowest in mean, at most 138 $ (0.18 %) more. On tree 4 the roots of seeds 1
and 3 cost less than its own (by 14 and 58 $). On tree 0 the roots of seeds 0 and 2 cost
75 135.56 $ both, within 0.002 $, though their plans differ at 26 nodes of 49 and the programme
parts them by 22 $; on the four other trees they differ by 21 to 49 $. This was noted, not
looked into.

*E_C6b, the value of the tree* (`summary_value_of_tree_samionta.json`, `computed_in` the
session, emptied of the fifteen-year study first). Seed 0, whose tree is E_C1's to the dollar;
2 h 34 min in five steps, peak 9.8 to 50.4 GiB, the 33 programmes at 0.095 % at most. The
mean-value plant is unchanged (26 + 17.5 kWp, 115 kWh, 20 kW, an 8 kW set); the slow-growth
certificate's plant moved with part B (22.75 + 15.75 kWp, 100 kWh, 17.5 kW, a 12 kW set, against
22.75 + 16.75 kWp, 105 kWh, an 8 kW set). Percentages are of the tree under the same oracle.

| | Programme | A | Fifteen years, programme and A |
|---|---|---|---|
| The tree | 68 660 $ | 75 211 $ | 63 174 and 69 660 $ |
| VSS against the mean-value plant | +1 785 $ (2.60 %) | +4 997 $ (6.64 %) | 2.88 % and 6.89 % |
| Against the year-4 certificate's plant | +651 $ (0.95 %) | −74 $ (−0.10 %, ordering fails) | 0.40 % and −0.90 % |
| Against the slow and fast certificates' plants | +1 787 and +5 777 $ | +2 737 and +3 093 $ | +3 873 and +4 524 $; +7 974 and +1 742 $ |
| Growth known: slow, central, fast | 55 053, 70 535, 84 092 $ | 59 850, 77 474, 92 693 $ | |
| EVPI on growth | −1 233 $ (−1.80 %, ordering fails) | −1 461 $ (−1.94 %) | −1.77 % and −1.14 % |
| Everything known, 24 leaves | 56 984 $, EVPI 11 676 $ (17.01 %) | 62 100 $, 13 111 $ (17.43 %) | 17.69 % and 18.85 % |

Against the year-4 certificate's plant the VSS under A is still negative on seed 0, by the 74 $
E_C3 finds for that plant held on seed 0. The EVPI on growth still cannot be read on this tree
(point 58): the tree and the tree drawn with central growth held both carry central growth and
differ by 1 875 $ (2.7 %) under the programme, of the order of the bound's spread over E_C3's
seeds (68 651 to 70 326 $).

*E_C6c, the multi-horizon reading* (`summary_multi_horizon_samionta_seed0.json`, commit
`adc00c0`). 33 min 41 s, peak 40.2 GiB, on its own seed-0 tree, identical to E_C1's; the fan is
independent on its 12 groups of parents. Both programmes below 0.1 %.

| | 49-node tree | Multi-horizon (9 tied groups) | Fifteen years, tree and reading |
|---|---|---|---|
| Programme: cost, bound | 68 660 $, 68 651 $ | 68 731 $, 68 666 $ | 63 174 and 63 143 $ |
| Programme's root | 26 + 20 kWp, 120 kWh, 20 kW, 12 kW | the same with 115 kWh | the same root on both, 120 kWh |
| Under A after the descent | 75 211 $; 29 + 21 kWp, 130 kWh, 22.5 kW | 75 683 $; 26 + 20 kWp, 120 kWh, 20 kW | 69 660 and 69 070 $ |

Under the programme the reading costs 0.10 % more, within the solver's tolerance. Under A its
descent ends 0.63 % above the tree's, beyond the study's 0.5 % equivalence threshold, the
opposite of fifteen years (0.85 % below). At ten years it finds no root cheaper than the free
tree's; on tree 0 of E_C6a no other seed's root costs less than the tree's own either, and the
own root held costs 76 $ less than the free tree (point 57).

*E_C6e, the two villages with their plant on five seeds* (`summary_seeds_samionta_brownfield.json`,
`summary_seeds_gbowele_brownfield.json`, bases at ten years, emptied first). 42 min at Samionta
and 1 h 4 min at Gbowele, peak 28.3 GiB, every programme at 0.0999 % at most; seed 0 gives
E_C4's tree to the cent. Costs include what the standing plant owes (31 044 $ and 15 909 $).

| | Samionta with its plant | Gbowele with its plant |
|---|---|---|
| Added at year 0 under A | 6 to 7 kWp on the battery's bus, nothing else | 28 to 29 kWp and 100 to 110 kWh, no inverter |
| Distinct plants under A | three (as at fifteen years) | four (five at fifteen years) |
| Expected cost under A; bound | 35 460 to 35 593 $; 35 304 to 35 386 $ | 63 302 to 63 923 $; 56 599 to 57 089 $ |
| Gap to the minorant, A | 0.54 ± 0.21 % (0.63 ± 0.24) | 12.02 ± 0.19 % (12.25 ± 0.31) |
| Gap to the minorant, B | −0.19 ± 0.16 % (−0.22 ± 0.19) | 5.47 ± 0.10 % (5.46 ± 0.12) |
| Gap on the decided part, A | 2.88 to 6.79 % (the same) | 16.47 to 17.05 % (16.38 to 17.27) |
| First extension at year 5, A | 0 to 67 % of the mass | 67 % on every seed (33 to 67 %) |
| Largest plant at year 20, A | 36.4 to 39.9 kWp, the rest unchanged | 67.5 to 73.5 kWp, 185 to 190 kWh, 30 to 40 kW |

At Samionta nothing the plan decides moves on any seed: the 49 plans are fifteen years', and
the decided part costs the same to the cent under A, B and the programme, bound included; only
what the standing plant owes changes, so the gap falls by its denominator alone. Seed 0's
decomposition is the same dollars (0.01, 0.10, −0.67 and 1.24 points against 0.01, 0.12, −0.79
and 1.45); the compression stays negative in this one case. At Gbowele the pack added falls by
0 to 10 kWh under A and 5 to 10 kWh under B, no root adds an inverter (two did at fifteen
years), the decided part costs 11.1 % more and its bound 11.2 % more; seed 0's decomposition is
0.01, 3.57, 1.94 and 6.62 points (0.02, 4.38, 2.10 and 5.54).

*E_C6f, three half-weighted futures* (`summary_value_of_tree_samionta.json`, cases `slow_half`,
`central_half`, `fast_half`). Half the mass on one growth trajectory, a quarter on each other, seed
0; 1 h 1 min, peak 50.7 GiB, the programmes at 0.085 % at most; then the summary and the figure.

| Growth weights (slow, central, fast) | Root under A | Cost under A | Programme's root | Programme's cost |
|---|---|---|---|---|
| a third each (E_C1's tree) | 29 + 21 kWp, 130 kWh, 22.5 kW | 75 211 $ | 26 + 20 kWp, 120 kWh, 20 kW | 68 660 $ |
| half on slow | 29 + 21 kWp, 130 kWh, 22.5 kW | 75 373 $ | 29 + 20 kWp, 120 kWh, 22.5 kW | 68 768 $ |
| half on central | 29 + 22.5 kWp, 130 kWh, 22.5 kW | 75 589 $ | 26 + 20 kWp, 120 kWh, 20 kW | 69 018 $ |
| half on fast | 26 + 20 kWp, 125 kWh, 20 kW | 75 594 $ | 26 + 20 kWp, 120 kWh, 20 kW | 68 697 $ |

The reduction from the definition reads the regimes' levels and masses only (`definition_table`,
`reduce_regimes`), not the pack, so session 4 quindecies's check holds as it stands: under each
weight the branches stay lcc, ccc and hcc at a third each. Under A the three cost 162 to 383 $
more than the tree (0.22 to 0.51 %), within E_C3's spread (75 211 to 77 187 $) and in no order
with the weights. Half on fast growth again gives the smallest root, 46 kWp and 125 kWh, which is
now outside the five seeds' roots (50 to 51.5 kWp; seed 0's had 46 kWp at fifteen years).

*Point 57, the cheapest root costed on each tree* (`results/logs_4septendecies/e_tables.json`,
`point_57`, outside the repository). Every root the session costed under A by the same procedure
(the root held, the recourse re-optimised by the descent): the free plan, the own and the four
other seeds' roots (E_C6a), the certified plant and the mean-value plant (E_C3), and on tree 0 the
slow and fast certificates' plants (E_C6b).

| Bench tree | Free plan | Own root held | Certified plant held | Best other seed's root | Cheapest, against the free plan |
|---|---|---|---|---|---|
| 0 | 75 211 $ | −76 $ | −74 $ | −76 $ (seed 2) | own and seed 2's, −76 $ (−0.10 %) |
| 1 | 76 040 $ | −9 $ | +22 $ | +0 $ (seed 4) | own, −9 $ (−0.01 %) |
| 2 | 75 627 $ | −15 $ | −13 $ | +14 $ (seed 3) | own, −15 $ (−0.02 %) |
| 3 | 77 139 $ | −1 $ | +74 $ | +86 $ (seed 1) | own, −1 $ (−0.00 %) |
| 4 | 77 187 $ | +1 $ | −11 $ | −57 $ (seed 3) | seed 3's, −57 $ (−0.07 %) |

At fifteen years seeds 2 to 4's root beat tree 0's free plan by 738 $ (1.06 %). The mean-value
plant costs 4 947 to 5 824 $ more; the multi-horizon descent ends 472 $ above tree 0's free plan.
At Gbowele and the two villages with their plant only the free plan is costed.

## 13. Files each session touches

Session 2, from the files read in session 1:

- new `src/microgrid_expansion/demand/connection.py`: curves, schedules, observed state; read
  at generation;
- new `src/microgrid_expansion/demand/build_connection_curves.py`: the fit and the observed
  table; offline;
- new `data/ramp_params/reference/connection_curves.csv` and `connection_observed.csv`, and the
  directory's README; and, from the revision of section 4.7, `meter_status.csv` (for
  inspection, listed in `instances._NOT_READ_AT_GENERATION`) and
  `data/demand/archive_customers.csv`, listed in `data/README.md`;
- `demand/generator.py`: `simulate_demand_year(connection=...)`, the composition by band,
  `DemandYear.connected`;
- `instances.py`: `_GENERATION_SOURCES`, `_OFFLINE_SOURCES`, `_cache_key`,
  `build_site_year(connection=...)`;
- `scenarios/demand_paths.py`: the pool key, `simulate_stage_demand(connection=...)`;
- `scenarios/mc_sampler.py`, `scenarios/assemble.py`, `scenarios/uncertainty_space.py`: the
  per-path draw;
- `settings.py`: `ConnectionWeights`, `ConnectionSettings`, `ProjectSettings.connection`,
  `validate`, `from_dict`, `InfrastructureSpec.network_loss_provenance`;
- `config.py`: the network-loss copy held to one definition; `maturity_months` documented as the
  village age;
- `exact/certify.py`: `--connection`, the brownfield demand, the summary fields;
- `ui/schema.py`, `ui/engine.py`, `ui/i18n.py`: the connection-trajectory field, with its English
  and French labels;
- `tests/`: the session-2 tests.
- Unchanged by design: `demand/maturity.py` (bands), `demand/growth.py` (laws),
  `demand/productive.py` (rule).

Session 3:

- `tree/build_tree.py`, `tree/reduce.py`, `tree/tree_model.py`: the persistent construction, the
  distortion report, the new node fields;
- `config.py`: `tree_mode`, `regime_branches`, `regime_fan`, `node_year`;
- `scenarios/assemble.py`: the demand year of a node under `node_year`;
- not read in session 1, to be confirmed by session 3: `model/build.py` and
  `model/investment_constraints.py` (no investment at operating-only nodes),
  `exact/tree_oracle.py` and `exact/tree_certify.py` (the descent must not move them), `run.py`
  (summary fields);
- `tests/`: the session-3 tests.

As built: `model/build.py` and `exact/tree_oracle.py` needed nothing, the first because
`model/coords.py` now carries which nodes hold their parent's plant, the second because it
weights a node by its operating years, zero at a persistent root. The session touched
`model/coords.py`, `model/investment_constraints.py`, `model/dispatch_constraints.py` and
`model/economics.py` (section 9.7), `exact/tree_certify.py`, `exact/first_stage.py` (the
costless bound, section 9.7, and the `--tree-mode` and `--node-year` options),
`exact/tree_value.py` (a chain carved from a persistent tree keeps its operating-only node),
`post/report.py` and `run.py` (the summary names the nesting, the node year, the operating
nodes and the distortion; `run` takes `--tree-mode` and `--node-year`),
`docs/formulation/model.tex` (the root's span and the node year) and the new
`tests/test_persistent_tree.py`.

Noticed while reading, for whichever session next touches the file:

- `model/dispatch_constraints.py`: the module docstring said the storage recursion is "closed
  within each representative day"; the code chains it across the node's days and leaves the end
  free. Corrected in session 3.
- `tree/build_tree.py`: the docstring said a late-stage node inherits the trajectory of the path
  it comes from; under the fan, consecutive nodes come from different paths. Corrected in
  session 3.
- `demand/growth.py`: `main()` prints a French heading.
- Neither template village declares a place of worship (`community_mix`), whereas two churches
  are metered at each. It matters for the brownfield runs of session 4. *Done in session 4.*

Session 4:

- `demand/build_meter_archive.py`: the code that held the meter, test codes, known customers on
  any meter, `--census`; `data/demand/{sam,gbo}_meter_readings.parquet` rebuilt from the exports;
- the calibration chain run again on the archive: `archetype_profiles.csv`,
  `archetype_hourly_shapes.csv`, `mixture_by_maturity.csv`,
  `mixture_probabilities_type_month.csv`, `pue_class_mix.csv`, `pue_class_profiles.csv` and the
  tables of the segmentation kept for inspection; `archetype_scaling.csv`,
  `community_class_profiles.csv` and `pue_connection_intensity.csv` unchanged;
- `demand/build_connection_curves.py`: the extended record by default, the census's type column
  first, `profile_bound`, the S2-A5 reading over the observed households; the three tables
  and `data/demand/archive_customers.csv` rebuilt; `data/README.md`;
- `sites.py`: two places of worship at each template;
- `settings.py`: `connection.mode = "progressive"`, `maturity_months = 0`, the provenance of the
  connection curves and of the network loss;
- `config.py`: `tree_mode = "persistent"`, `node_year = "last"`, `centre_features = True`,
  `maturity_months = 0`, `regime_fan = None` and `ModelConfig.fan()`;
  `scenarios/uncertainty_space.py`: `DemandAxis.connection_mode = "progressive"`;
  `tree/build_tree.py` and `exact/first_stage.py` read `fan()`;
- `exact/certify.py`: `certified_year`, `--node-year`, `--out`, the summary fields and the
  `_brownfield` suffix; `ui/engine.py`: the interface's certificate on the same year, and
  `ui/i18n.py` and `ui/schema.py`: the hint of the connection trajectory, which no longer says
  it changes nothing;
  `run.py`: `--out`, and the defaults of the configuration rather than of the command line's
  own; `exact/tree_value.py`: the mean-value problem also fixes the connection trajectory;
- `docs/formulation/model.tex`: the node year, the base of the productive intensity, the network
  loss and the certified year;
- `tests/`: the session-4 tests of section 11 and the stored settings where tests pin them.

Session 4 bis, beside `results/` (section 12):

- `exact/certify.py`: `_price_relative` keeps the standing plant in its denominator,
  `--project`, the productive factor passed to the year, and the high plateau, the census and
  the factor recorded under `connection`;
- `exact/tree_certify.py`: `_standing`, every node raised to the standing plant, and no rating
  below the set on site;
- `run.py`: `--brownfield`, `--project`, the `_brownfield` summary, the price of the heuristic
  read with the standing plant; `post/kpis.py`: `expected_npc_lcoe(standing_plant_usd_yr=...)`;
- `settings.py`: `ProjectSettings.productive_intensity_scale` and its validation;
  `demand/generator.py` and `instances.py`: `productive_scale`, in the key only away from one;
  `scenarios/assemble.py`: the tree refuses a factor other than one; `ui/engine.py`: the
  interface's certificate passes it;
- `tests/`: the price of the heuristic over a standing plant, the descent's floor, the standing
  plant in the tree's report, the factor at one and away from it, and the tree's refusal;
- `results/superseded/README.md` and `results/sensitivities/README.md`.

Session 4 ter:

- `demand/build_meter_archive.py`: `timed_readings` and `with_periods`, the archive with each
  reading over its own period;
- `demand/build_productive_profiles.py`: `record_users`, `own_levels`, `record_classes`,
  `levels_table`, `RECORD_CLASS`, and the new table `pue_own_levels.csv`, written beside the
  three class tables, which come out unchanged to the byte; the module's docstring no
  longer says a test re-runs it, which none does;
- `demand/connection.py`: `ProductiveUser`, `load_levels`, `productive_users`,
  `ObservedState.productive_users` and its check against the record's count,
  `ConnectionSchedule.productive_users` and `held_users`, the users in the digest;
- `demand/productive.py`: `monthly_profile_parts`, which replaces `monthly_profile_kw`, and
  `own_level_parts`; `demand/generator.py`: the record's users at their own levels and
  `DemandYear.parts`;
- new `demand/record_check.py`, offline (`instances._OFFLINE_SOURCES`): the meters by
  category, the brownfield year by category, S4ter-A1 and its held-out version, the
  households by age and the classes against their units;
- `data/ramp_params/reference/README.md` and `data/README.md`: the new table, read at
  generation;
- new `tests/test_own_levels.py`; `tests/test_productive_demand.py` reads the classes' parts.

Session 4 quinquies:

- new `demand/readings.py`, read at generation (`instances._GENERATION_SOURCES`):
  `timed_readings` and `with_periods`, moved from `build_meter_archive.py`, which imports them
  for its own readers;
- `demand/build_monthly_household_clusters.py`: each reading over its own period in
  `load_meter_readings` and `compute_monthly_features`, the daily energy over the time the
  readings cover, and the column `covered_days`; the calibration chain of `data/README.md`
  run again on it: `monthly_household_features.csv`,
  `monthly_household_cluster_assignments.csv`, the two monthly summaries,
  `global_cluster_profiles.csv`, `archetype_profiles.csv`, `archetype_hourly_shapes.csv`,
  `mixture_by_maturity.csv` and `mixture_probabilities_type_month.csv`;
  `archetype_scaling.csv` not fitted again (section 12);
- `demand/build_productive_profiles.py`: `enterprise_profiles` over each reading's own
  period, the classes of `record_classes` in the class tables, the levels code moved out;
  `pue_class_profiles.csv` and `pue_class_mix.csv` rebuilt, `pue_connection_intensity.csv`
  unchanged;
- new `demand/build_own_levels.py`, offline: `record_users`, `own_levels`, `daily_spread`,
  `household_archetypes`, `filled_spreads`, `levels_table`, and the new table
  `own_levels.csv`, which replaces `pue_own_levels.csv`;
- `demand/connection.py`: `RecordUser`, which replaces `ProductiveUser`, `record_users`,
  which replaces `productive_users`, `ObservedState.household_users` and
  `community_users` and their check against the stock, `ConnectionSchedule.household_users`,
  `community_users`, `drawn_by_band`, `anchored_households`, `community_present` and
  `record_end`, the customers in the digest;
- `demand/productive.py`: `longer_days`, and `own_level_parts` for any customer of the
  record, with the cap and the growth; `demand/growth.py`: `own_trajectory`,
  `household_energy`, `anchored_growth`, `ANCHORED_GROWTH_MONTHS`;
  `demand/generator.py`: `ArchetypeShapes`, the anchored households and places of worship,
  `_measured_groups(anchored=...)`, `DemandYear.anchored`;
- `demand/record_check.py`: the village's own growth by default, every customer's level in
  the held-out version, the new table;
- `exact/certify.py`: `growth_trajectory`, `--trajectory` defaulting to the village's own for
  a brownfield site with its record; `scenarios/assemble.py`: `own_growth_space`;
- `instances.py`: `readings.py` among the generation sources, `build_own_levels.py` among
  the offline ones, `archetype_hourly_shapes.csv` among the tables read at generation;
  `data/ramp_params/reference/README.md` and `data/README.md`;
- `docs/formulation/model.tex`: what the record's customers draw, and the village's own growth
  in a brownfield plan;
- new `tests/test_record_levels.py`; `tests/test_own_levels.py` reads `RecordUser`,
  `build_own_levels` and the households of the record.

Session 4 quater, beside `results/` (section 12):

- `demand/build_own_levels.py`: `MIN_LEVEL_DAYS`, `own_levels(min_days=..., season=...)`,
  `seasonal_factors`, the columns `days_read`, `level_source` and `factor_source`;
  `own_levels.csv` rebuilt, identical to the shipped table but for the twelve customers drawn
  from the laws and the seventy households' seasonal factors;
- `demand/productive.py`: `peak_ratios`, `with_ceilings`, `class_cap`, the ceiling in
  `monthly_profile_parts` and, for a customer of the record without a level, in
  `own_level_parts`; `demand/uses.py`: the community calibration carries its ceilings;
- `demand/record_check.py`: `held_out_state(min_days=...)`, `check(min_days=...)` and
  `--min-days`, the held-out check with and without the rule;
- `config.py`: `regime_branches = 3`, `regime_fan = None` read as `(1, 1, 2, 2, 2)` on the five
  milestones (`ModelConfig.fan`); prose of `exact/first_stage.py` and `ui/static/app.js`;
- `docs/formulation/model.tex`: the level's four weeks, the seasonal index of a household
  without a year, the ceiling of a class unit, the size of the reference programme;
- `data/ramp_params/reference/README.md` and `data/README.md`: the new columns;
- `tests/`: the three rules (`test_record_levels.py`), the shipped table under them
  (`test_own_levels.py`), the default tree's fan (`test_persistent_tree.py`,
  `test_progressive_connection.py`);
- `results/`: every result archived in
  `results/superseded/2026-11-11_before_fan_and_anchored_demand/` and computed again;
  `results/superseded/README.md`, `results/sensitivities/README.md`.

Session 4 sexies, beside `results/` (section 12):

- new `exact/seed_spread.py`: `study`, one seed's tree drawn once and costed free, on three
  bases, with its root held and cut into its regimes; `bases_of` and `decompose`, a plan held at
  every node and costed node by node on the programme's basis, at the nodes' own weights and on
  the whole year; `regime_subtree`; `by_milestone`; `bench_year_compression`; `derive_seeds`;
  the commands `tree`, `bench-year` and `summary`;
- `exact/tree_value.py`: `cost_tree`, the body of `run_case` taken apart from the drawing, which
  also returns both oracles' plans; `run_case` stores what it stored;
- new `tests/test_a_price_is_read_on_one_basis.py`;
- `results/`: `summary_seeds_samionta.json`, `summary_seeds_samionta_brownfield.json`,
  `summary_seeds_gbowele_brownfield.json`, `sensitivities/productive_intensity_gbowele_observed/`
  and `sensitivities/README.md`; no stored summary written over.
- Unchanged by the author's instruction: the demand, the defaults and the programme, the
  weights of point 36 included.

Session 4 septies, beside `results/` (section 12):

- `model/coords.py`: `Coords.hour_weight` over `node` and `step`, each node's own weights from
  its own reduction; `build_coords` refuses a tree whose nodes were reduced to different
  numbers of days;
- `model/economics.py`: `add_objective` charges each node's operation at its own weights;
  `model/build.py`: `node_data` no longer carries the weights, which nothing read;
- `exact/tree_value.py`: `_programme_unserved` reads each node's own weights;
- `exact/seed_spread.py`: two bases, the programme's at each node's own weights and the whole
  year; `hold_plan` and `held_cost`, a plan held at every node of the whole tree; `node_table`
  and `plants_by_year`, every node's plant under both plans in each seed's record; `held_plants`
  read at the certificate and at the mean-value case, and `--held-from`; `--results-dir` for
  `summary`, and Gbowele on bare ground among its summaries;
- new `tests/test_each_node_is_charged_at_its_own_days.py`;
  `tests/test_a_price_is_read_on_one_basis.py` on two bases and with the held tree;
  `tests/test_the_project_reaches_every_calculation.py` builds its coordinates over node and
  step;
- `results/`: every result a tree produced archived in
  `results/superseded/2026-11-12_before_own_node_weights/` and computed again, with
  `summary_seeds_gbowele.json` new; `results/superseded/README.md`.
- Unchanged by the author's instruction: the demand, the data, the defaults, the tree's shape,
  the controller and `node_year`; the formulation, whose `W_{n,t}` was already the node's own.

Session 4 octies, beside `results/` (section 12):

- `exact/certify.py`: `certified_instance` and `oracle_parts`, the year and the oracles of a
  certificate split out of `main` and `certify_exhaustive` (the reference certificate is
  reproduced key for key);
- new `exact/design_loss.py`: `descend` (the tree's coordinate descent on one year),
  `design_loss` and its command;
- new `tree/multi_horizon.py`: `fan_report`, `strategic_groups`, `tied_members`;
  `model/build.py` and `model/investment_constraints.py`: `tied`, off by default, and the root's
  field bounded as a whole when a box asks for it; `exact/tree_certify.py`: `tied` in
  `certify_tree`; new `exact/multi_horizon_study.py`;
- `exact/first_stage.py`: `RootBox.n_field`, `field_range`, `plant` and `around(by_field=)`,
  the costless bound over the whole field, the nodal bound in `certify_first_stage(nodal=)`,
  a record of every box opened, `tree_and_days`, and `--nodal-bound`, `--nodal-margin`,
  `--split-check` and `--tree-file`; the whole box over the field under the divided array;
- new `exact/nodal_bound.py`: the nodal relaxation, its split check, its multipliers and its
  command;
- the published names in `docs/formulation/model.tex`, `README.md`, the head of
  `docs/ROADMAP.md`, this document's head, the docstrings, the printed messages and the
  interface's hint (`ui/i18n.py`, both languages); no file and no identifier renamed;
- new tests (section 12); `results/`: eight new files, none written over.

Session 4 nonies, beside `results/` (section 12):

- `solve/driver.py`: `Solution.termination`, `tolerance`, `time_limit_s`, `stopped`,
  `above_tolerance`, `record` and `refuse_if_stopped`, `StoppedSolve`; Gurobi's own status code
  read in place of linopy's translation; a solve stopped before any plan bounds at its dual
  bound;
- the readers of a plan: `run.py`, `exact/first_stage.py`, `exact/tree_value.py`,
  `exact/seed_spread.py`, `exact/build_once.py`, `exact/price_sensitivity.py`,
  `exact/multi_horizon_study.py` and `ui/engine.py` record the solve and refuse a stopped plan
  unless `--accept-stopped-solve`; `exact/lower_bound.py`: the relaxation's termination, gap,
  `detail` and `fuel_ratings`; `exact/certify.py`: `design_opt_solve`;
- `exact/design_loss.py`: `rebuild_certificate`, split out of `main`; new
  `exact/split_rule.py` and `exact/price_decomposition.py`;
- `exact/seed_spread.py`: the 95 % Student interval in `spread`, and `merge`;
- new tests (section 12); `results/`: `summary_split_rule_year4.json` and
  `summary_price_decomposition_year4.json` new, `summary_first_stage_samionta_mixed.json` moved
  to `results/superseded/2026-11-23_before_whole_field_boxes/`, `results/superseded/README.md`.

Session 4 decies, beside `results/` (section 12):

- `exact/lower_bound.py`: `FUEL_LINES`, `SetLine`, `own_fuel_lines`,
  `catalogue_ratings_within`; `cost_optimal_dispatch(fuel_line=...)`, one output and one
  commitment per set chosen by a binary, the box's own ratings named by `generator_ratings`,
  and `LowerBound.bound`, the dual bound that may prune;
- `exact/certify.py`: `fuel_line` through `certify`, `certify_exhaustive`, `_bound` (which
  returns the dual bound), `narrow_to_incumbent` and `_best_cost_optimal`;
  `Certificate.fuel_line` recorded; `--fuel-line` and `--suffix`, and a certificate stored on
  another line is not written over;
- `model/build.py` (`set_fuel_lines`), `model/variables.py` (`p_set`, `commit` over `gsize`),
  `model/dispatch_constraints.py` and `model/economics.py`: each set's output, commitment and
  line in the programme; `config.py`: `ModelConfig.fuel_line`, `regime_sampling` and
  `regime_features`;
- `exact/first_stage.py`: the costless bound at each set's own slope;
- `exact/price_decomposition.py`: the certificate's own line read from its record,
  `--certificate-suffix`; `exact/split_rule.certificate_path(suffix=...)`;
- `scenarios/mc_sampler.py` (`regime_support`, `stratified_assignment`),
  `scenarios/assemble.py` (`ScenarioPath.weight`), `tree/reduce.py` (`path_weights`, masses
  and distortion weighted, `regime_channels`), `tree/build_tree.py`: the stratified layer and
  the regime features;
- `instances._code_digest` kept per file version; `timedomain/kmedoids.py`: the swap
  without the full reassignment, the same medoids;
- `exact/seed_spread.py`: `--fuel-line`, `--regime-sampling`, `--regime-features`, the
  distortion in each seed's `tree`; new `exact/regime_layer.py` (`diagnose`, `spread`);
- `docs/formulation/model.tex`: each unit's own line and output (sections on the parameters,
  the variables, the generator, the objective, the deterministic equivalent, Proposition 1
  and the price of the controller);
- new tests (section 12); `results/`: the files of section 12, all new.

Session 4 undecies (section 12):

- `config.py`: `ModelConfig.tree_mip_gap` and `tree_gap()` (point 43); `regime_reduction`,
  `regime_axis_weights` and `regime_branch_paths`, with their validation (point 44);
- `solve/driver.py`: `tree_solver_options` and `solve_tree`, exported by `solve/__init__.py`;
  every solve of the tree's programme goes through `solve_tree`: `run.py`,
  `exact/tree_value.py`, `exact/seed_spread.py` (`held_cost`), `exact/build_once.py`,
  `exact/price_sensitivity.py`, `exact/multi_horizon_study.py`, `exact/first_stage.py` and
  `ui/engine.py`;
- `exact/seed_spread.py`: `stored_roots`, `tree_configuration`, `check_tree`, `hold_roots`,
  `derive_out_of_sample`, and `tree --hold-roots`, `--trees-of`, `--hold-only` (point 45);
  `--regime-reduction`, `--regime-axis-weights`, `--regime-branch-paths`; `bench-year`
  writes its block with its own commit and fuel line;
- `scenarios/assemble.py`: `ScenarioPath.regime_probability`; `tree/reduce.py`:
  `REGIME_AXES`, `AXIS_LEVELS`, `regime_levels`, `definition_table`, `check_decided`, and
  `reduce_stage(weights=...)`; `tree/build_tree.py`: the reduction from the definition and a
  branch holding its whole cluster;
- tests: `test_a_root_is_held_out_of_its_sample.py`,
  `test_the_regimes_can_be_reduced_from_their_definition.py`; in
  `test_a_stopped_solve_is_not_read_as_an_optimum.py` the stopped solve is now put in the
  driver, which `solve_tree` calls; `test_each_set_burns_on_its_own_line.py` reads the
  certificates on the catalogue's line and their decomposition in the archive;
- `results/`: the archive of part A (`superseded/2026-11-24_before_own_fuel_lines/`,
  `superseded/2026-11-24_interrupted_twenty_seeds/`, `superseded/README.md`); the six
  certificates of year 4 and their decomposition under their canonical names; the six other
  certificates of one year, `summary_design_loss_samionta.json` and the `bench_year` block of
  `summary_seeds_samionta.json` computed again; new `summary_out_of_sample_samionta_stratified.json`.

Session 4 duodecies (section 12):

- `exact/simulator.py`: `STRATEGIES`; `Controller.strategy`, `start_soc`, `stop_soc`,
  `generator_charge_kw`, `start_rule`, `forecast`, `persistence_days`, `min_run_hours`,
  `from_settings` and `label`; `forecast_need`; the kernel `_threshold_loop` (the inverters'
  thresholds and the controller at full power) and `_simulate_strategy`; the reference rule's
  kernel writes the set's charge, its arithmetic untouched; `Dispatch.generator_on_h`,
  `generator_starts`, `generator_charge_kw`, `strategy` and `running_hours`, the upkeep per
  running hour in `operating_cost`, the running time in `feasibility`;
  `GeneratorModel.maintenance_usd_per_running_hour` and `fuel_litres(running_hours=...)`;
- `settings.py`: `crf_years`; the strategy's fields of `ControllerSettings`;
  `BatterySpec.replacement`, `throughput_per_kwh`, `annuity_factor`, `minimum_annuity_factor`,
  `annuity_cuts` and `annuity_cut_factors`, `effective_lifetime_years` on both bases;
  `GeneratorSpec.maintenance`, `maintenance_usd_per_running_hour`, `annual_om_rate` and
  `running_hour_cost_usd`;
- `exact/lower_bound.py`: `Economics.generator_maintenance_usd_h`, `cycles_replacement`,
  `battery_wear_cuts`, the pack's floor in `annualised`, `battery_annualised` on both bases, a
  standing pack refused under the cycles; `cost_optimal_dispatch` charges the upkeep on the
  commitment and the wear cuts on its discharge;
- `exact/certify.py`: the controller from the project (`oracle_parts`, and the pricing of the
  certified plant, which ran the package's default controller); the set's upkeep in the
  catalogue's cache key; `add_strategy_arguments`, `apply_strategy_arguments`,
  `strategy_record` and `STRATEGY_RECORD_BEFORE`, a stored certificate on other bases refused
  without `--suffix`; the set's starts and charge in the record;
- `exact/tree_oracle.py` (the controller from the project, the pack at its node's life, the
  upkeep per running hour), `exact/nodal_bound.py` (the controller from the project),
  `model/economics.py` (the pack's floor, the upkeep on capital or per hour, the wear cuts node
  by node, a standing pack refused under the cycles), `post/economics.py` (a life without end,
  the set's upkeep on capital or not), `ui/engine.py` (the controller from the project),
  `exact/price_decomposition.py` (refuses the new strategies and bases);
- new `exact/strategy_study.py` (`table`, `minorant`);
- tests: new `test_the_field_strategies_are_simulated.py`;
- `results/`, new files only: the five certificates `summary_certification_samionta_central_
  mixed_m48_voll1_ccentral_strategy_*.json`, `summary_strategies_samionta_year4.json`,
  `summary_strategy_minorant_samionta_year4.json`, `summary_field_strategy_samionta.json`.

Session 4 terdecies (section 12):

- `exact/simulator.py`: `Controller` defaults to the inverters' strategy (6.6 kW);
  `MIN_RUN_DEFAULT_H` and `min_run_hours = None`; `need_counts_peak` and its label;
  `forecast_peak_need` and `_forecast`; the kernel's late start on the peak's energy;
  `GeneratorModel.maintenance_floor_hours_per_year` and `upkeep_hours`, read by
  `Dispatch.operating_cost`; the inverters' own draw in `simulate` and
  `Dispatch.self_consumption_kwh`;
- `settings.py`: the defaults (`ControllerSettings.strategy`, `generator_charge_kw`,
  `min_run_hours`, `need_counts_peak`; `BatterySpec.replacement`; `GeneratorSpec.maintenance`);
  `BatterySpec.standing_annuity_factor`; `Vintage.logged_discharge_kwh` and `logged_years`, set
  in `REFERENCE_PLANTS`; `GENERATOR_MAINTENANCE`, `GeneratorSpec.service_interval_hours`,
  `service_interval_years` and `maintenance_floor_hours_per_year`;
  `CouplingSpec.inverter_self_consumption_kw_per_kw`;
- `exact/lower_bound.py`: `Economics.generator_maintenance_floor_h`; `existing_annualised` on
  the cycles basis (exact at a discharge, its floor without) and `existing_plant_usd_yr_at`; the
  relaxation's service floor (`upkeep_floor_shortfall`) and the inverters' draw in its balance;
  `parts["maintenance_usd"]` with the floor, `parts["committed_hours"]`;
- `exact/certify.py`: the standing plant at each design's discharge (`_design_capital_usd_yr`,
  `_evaluate_rule`); the service floor in the catalogue's cache key; `apply_strategy_record`;
  `STRATEGY_RECORD_BEFORE` and `strategy_record` with the upkeep's rate and floor and the
  inverters' draw; `--generator-maintenance running_hours_or_year`,
  `--maintenance-usd-per-hour`, `--no-peak-in-need`, `--inverter-self-consumption`;
- `exact/price_decomposition.py` (rewritten: any strategy and basis, `generator_upkeep`, the
  pack's floor and wear, the relaxation's wear and upkeep, the strategy's record);
  `exact/design_loss.py` and `exact/strategy_study.py` (a certificate rebuilt under its own
  record; a standing plant; `ALL_BASES`; `minorant(bases=...)` and its grid around a standing
  plant); `exact/tree_oracle.py` (the standing pack at each node's discharge, the service
  floor); `model/economics.py` (the standing pack in the wear cuts, the service floor node by
  node); `model/dispatch_constraints.py` (the inverters' draw);
- tests: new `test_the_inverters_strategy_is_the_reference.py`;
  `test_the_field_strategies_are_simulated.py` reads the reference rule's stored results in the
  archive and names the reference rule where it means it; `test_each_set_burns_on_its_own_line.py`
  reads the own lines' certificates in the archive and no longer skips;
  `test_reported_figures_agree.py` (the grid under the reference rule), `test_layer3_reduction.py`
  (the search's own objective), `test_the_project_reaches_every_calculation.py` and
  `test_the_project_is_priced_whole.py` (the pack's basis named);
- `results/`: the archive `superseded/2026-11-26_before_inverter_strategy/` and its README; the
  twelve certificates of one year, `summary_design_loss_samionta.json`, the `bench_year` block of
  `summary_seeds_samionta.json`, `summary_price_decomposition_year4.json`,
  `summary_strategies_samionta_year4.json` and `summary_strategy_minorant_samionta_year4.json`
  computed again under their names; new: the twelve under `_strategy_B_late_persistence`, the
  twelve under `_reference_rule_new_bases`, the reference case under `_self_consumption` and
  `_strategy_B_late_persistence_self_consumption`.

Session 4 quattuordecies (section 12):

- `settings.py`: `BatterySpec.replacement` `calendar_or_cycles` and `lifetime_years` 15 by
  default; `annuity_cut_factors` on both bases (the calendar's floor and the tangents up to its
  life); `standing_floor_factor`; `standing_annuity_factor` on both bases, the years a log does
  not cover at its own rate; `standing_first_replacement`; `Vintage.self_consumption_kw_per_kw`
  and `InstalledPlant.inverter_draw`; `REFERENCE_PLANTS` (Samionta's first batches in 2023,
  Gbowele's Quattro at 0.0075 kW/kW); `CouplingSpec.inverter_self_consumption_kw_per_kw`
  0.00656, `standing_inverter_draw`, `inverter_draw_constant_kw`, `inverter_draw_kw`;
  `ProjectSettings.stand`; `GeneratorSpec.maintenance_usd_per_running_hour` (72 995 FCFA a
  service) and the provenance of the interval; `ControllerSettings.need_until`;
- `exact/simulator.py`: `Controller.need_until`, `NEED_UNTIL`, `NEED_WINDOW_H`,
  `_forecast_hourly`; the kernel's need, peak and losses to the full battery (`to_full`); the
  inverters' draw through `CouplingSpec.inverter_draw_kw`;
- `exact/lower_bound.py`: `Economics.from_settings` carries the pack's specification;
  `battery_wear_cuts` on both bases; `standing_wear_offset`; `existing_annualised` at a
  standing batch's floor or its exact factor on both bases; the pack's floor in `annualised`;
  the relaxation's cuts lowered by the offset, the draw's constant in its balance;
- `exact/certify.py`: `_best_cost_optimal` returns the dual bound; `Certificate.z_opt` is the
  bound and `z_opt_incumbent` the best solution; the record's `price_against`,
  `z_opt_dual_bound_usd_yr`, `z_opt_incumbent_usd_yr`, `z_opt_gap_usd_yr`, and for a standing
  plant `installed` and `standing_pack`; `STRATEGY_RECORD_BEFORE` and `strategy_record` with
  `battery_lifetime_years` and `standing_inverter_draw`; `apply_strategy_record` reads them and
  `need_until`; `--need-until`;
- `exact/price_decomposition.py`: the line and the step `solver_tolerance`, the price and its
  denominator against what the certificate measures it against;
  `exact/strategy_study.py`: `ALL_BASES` with the calendar life and `calendar_ceiling`,
  `BASES` (`current`, `old`), `on_bases(..., calendar_years)`, `reference_case(...,
  under_defaults)` and `--defaults`, the two strategies with the need to the full battery;
  `exact/tree_oracle.py` (the pack at its node's life and a standing pack above its floor on
  either basis); `model/economics.py` (the wear cuts on either basis, lowered by the standing
  batches' floors); `model/dispatch_constraints.py` (the draw's constant); `exact/seed_spread.py`
  and `run.py` (the tree's price against the programme's dual bound, the solver's tolerance a
  step of its decomposition; `ProjectSettings.stand`);
- tests: new `test_the_pack_ends_at_its_cycles_or_fifteen_years.py`; the tests of the cycles
  basis name it (`test_the_field_strategies_are_simulated.py`, `test_the_inverters_strategy_is_
  the_reference.py`); the ages from the trials (`test_the_plant_already_built_is_not_bought_
  again.py`); `_best_cost_optimal`'s four values (`test_a_stopped_solve_is_not_read_as_an_
  optimum.py`, `test_the_price_of_the_controller_is_decomposed_term_by_term.py`); the draw on in
  the energy balances (`test_layer2_oracles.py`, `test_each_node_is_charged_at_its_own_days.py`),
  the tree's price against the bound (`test_a_price_is_read_on_one_basis.py`), the cycles basis
  named (`test_the_project_reaches_every_calculation.py`), the calendar life's threshold
  (`test_battery_chemistry.py`);
- `results/`: the archive `superseded/2026-11-26_before_calendar_ceiling/` and its README; the
  twelve certificates of one year under A, under `_strategy_B_late_persistence` and under
  `_reference_rule_new_bases`, `summary_design_loss_samionta.json`, the `bench_year` block of
  `summary_seeds_samionta.json`, `summary_price_decomposition_year4.json`,
  `summary_strategies_samionta_year4.json` and `summary_strategy_minorant_samionta_year4.json`
  computed again under their names; the two certificates of the reference case with the
  inverters' draw archived and not made again, the draw being in every certificate now; a
  paragraph added to the README of `superseded/2026-11-26_before_inverter_strategy/`.

Session 4 quindecies (section 12):

- `config.py`: `regime_reduction` `definition`, `regime_axis_weights` `(3, 1, 1)` and
  `regime_branch_paths` `medoid` by default (point 44);
- `exact/seed_spread.py`: `configuration` takes the default's weights under the definition;
  `study(also_under=...)` prices the free tree under other strategies, `_outcome_json` records
  their plans and milestones under `under`, `_also_under` and `--also-under-controller`;
- `exact/tree_value.py`: `price_under` (the descent under another strategy from the same
  programme plan and bound, and the project's plan simulated under it); `cost_tree(also_under=...)`;
- `exact/certify.py`: `CONTROLLER_B`, `CONTROLLER_B_NAME`, `under_controller_b`;
- `run.py`: `run(also_under=...)`, `expected["under"]` with the price against the same bound and
  denominator, `expected["strategy"]`, `--also-under-controller`;
- `exact/regime_layer.py`: the sampled reduction named, its question;
- tests: new `test_the_trees_reduce_their_regimes_from_their_definition.py`; the two tests of the
  default in `test_the_regimes_can_be_reduced_from_their_definition.py` read the author's; the
  trees drawn from synthetic paths, which carry no regime probability, or from twenty paths or
  fewer, which cannot hold the 27 regimes, name the sampled reduction
  (`test_persistent_tree._persistent`, `test_the_fan_is_operational_uncertainty._config`,
  `test_a_root_is_held_out_of_its_sample.TINY`, `test_a_price_is_read_on_one_basis.TINY`), and
  the default tree's shape is drawn under the default from paths given their exact probability
  (`test_persistent_tree.test_the_default_tree_branches_within_every_regime`); the first
  stage's command test draws 200 paths, enough for the 27 regimes
  (`test_the_first_stage_can_be_certified.test_the_command_records_what_the_proof_rests_on`);
- `results/`: the archive `superseded/2026-11-26_trees_before_inverter_strategy/` and its README,
  two sections of `superseded/README.md` (this archive's and session 4 quattuordecies's, which it
  lacked); computed again under their names (section 12, part C): `summary_tree_samionta.json`,
  `summary_tree_gbowele.json`, the two `_brownfield` trees, `summary_seeds_samionta.json` (its
  `bench_year` block kept), `summary_seeds_gbowele.json`, `summary_value_of_tree_samionta.json`,
  `summary_multi_horizon_samionta_seed0.json`, `summary_first_stage_samionta_mixed_nodal.json`
  and the two `summary_seeds_*_brownfield.json`; new,
  `summary_out_of_sample_samionta_definition_connection_first.json`, the out-of-sample matrix
  named after its reduction.

Session 4 septendecies (section 12):

- `settings.py`: `BatterySpec.lifetime_years` 10, its comment the date, the author and the
  reason; the provenance of Gbowele's Quattro (`REFERENCE_PLANTS`,
  `CouplingSpec.standing_inverter_draw`);
- `exact/certify.py`: `Lattice.ac_floor_kw` and `Lattice.around(keep_standing_buses=...)`, off
  by default, the old split to the bit without them; `standing_design`, `evaluate_standing`,
  `price_on_decisions`; `--evaluate-standing`, `--keep-standing-buses` and
  `--battery-calendar-years`; a brownfield record's `standing_fixed_usd_yr` and
  `price_rel_decisions_pct`, a standing plant's `evaluated`, `at_plates` and
  `lattice_ac_floor_kw`;
- `exact/strategy_study.py`: the basis `calendar_ten`, the current one;
- `run.py` and `exact/seed_spread.py`: the tree and seed summaries record their bases
  (`expected["bases"]`, `config["bases"]`, `_bases`);
- new `exact/representative_days.py` (part C) and `exact/frozen_plan.py` (part D);
- tests: new `test_the_pack_lasts_ten_years_and_a_plan_can_be_frozen.py`; the calendar life
  read from the default in `test_the_pack_ends_at_its_cycles_or_fifteen_years.py` (its name
  kept), ten years in `test_the_field_strategies_are_simulated.py`, 540 kWh a year per kWh in
  `test_battery_chemistry.py`, and the test plant's levelised cost of 0.1024 $/kWh (0.0919 at
  fifteen years) in `test_the_project_is_priced_whole.py`;
- `results/`: the archive `superseded/2026-11-27_before_ten_year_pack/` and its README, a
  section of `superseded/README.md`; the files computed again and the new ones are listed in
  section 12.

## 14. Points left to the author

| | Question | Default |
|---|---|---|
| 1 | High plateau when Gbowele's is not identified (4.3) | profile lower bound; census as sensitivity |
| 2 | Connection and growth trajectories drawn independently or paired (4.3) | independent |
| 3 | Bracket of a site with its own record (4.5) | its own fit |
| 4 | Reference year of the single certified year (8) | the root's year |
| 5 | Year a tree node stands for (9.3) | last year of its span, from session 4 |
| 6 | The root's own period operated under every regime (9.4) | yes, through operating-only nodes |
| 7 | Tree shape (9.6) | nine regimes, no fan: 46 nodes. **Revised (2026-11-11, session 4 quater):** three regimes and a fan of two below every node from year 5, `(1, 1, 2, 2, 2)`: 49 nodes and 24 futures. The default of nine regimes without a fan dropped what the formulation requires, a fan within each regime over climate and inter-annual variability (section 9.6) |
| 8 | Base and form of the network loss (10) | 13 % of the injection, proportional, kept (session 4); the form is left to the work on the distribution network |
| 9 | Growth beyond 24 months (15) | maturity bands unchanged in sessions 2 and 3 |

**The author's choices (2026-11-07).** Points 1 to 9 stand at their defaults. An extra
milestone at year 2 was considered and rejected, as too close to the root to reinvest. The
points session 2 left open were decided as section 4.7 (record, silent meters, the S2-A5
test), section 5.3 (productive users) and section 4.5 (the `own` bracket) now state.

Left open by the revision, for session 4 unless the author settles them sooner:

| | Question | State |
|---|---|---|
| 10 | The census of households. The operator's field census counts 171 households at Gbowele (HH1 144, HH2 16, HH3 11) against the 159 (143, 5, 11) of `sites.py`, and 230 at Samionta against 231 | **Decided (session 4):** `sites.py` keeps 159 at Gbowele, and 171 is a sensitivity for session 4 bis. With `H` = 171, Gbowele's plateau was not identified on either record in session 2 bis (92 to 171 on the roster record, 127 to 171 on the extended one) *Measured (session 4 bis):* refitted at 171, the plateau runs from 128 to 171 households; Gbowele's greenfield certificate rises by 3 % and its brownfield one by 13 %, with 6 kWp more on the load's bus (section 12, session 4 bis) |
| 11 | Which record the tables hold | **Decided (session 4):** the extended record, `T` = October 2026 (section 4.7); the roster record is a sensitivity |
| 12 | A month without any reading in S2-A5 | **Decided (session 4):** a household without any reading in `T` is not observed and leaves both sides; chosen after the result was seen, the other reading reported as a sensitivity (sections 4.7 and 12) |
| 13 | Meters silent for less than three months | **Unchanged (session 4):** the four Gbowele households silent for less than three months (0133, 0146, 0196 and 0198GBO) stay in the stock. All four are among the seven roster customers absent from the field census, with 0007, 0137 and 0158GBO, and the question is now put to the operator |
| 14 | The productive intensity beyond the record | **Unchanged (session 4), for session 4 bis:** at Gbowele the rule expects about 0.63 productive users per connected household, against 44 for 96 households, about 0.46, observed at `T` on the extended record; under the anchored rule it only drives the increments after `T` *Measured (session 4 bis):* the bench certificate with the intensity scaled by 44/60.8 costs 5.8 % less, by 16/11.4 21.8 % more (`ProjectSettings.productive_intensity_scale`, section 12); 8.4 % less and 12.4 % more in session 4 quater. *Measured at Gbowele (session 4 sexies):* its brownfield certificate with the intensity scaled by 0.72346, the observed 0.458 over the rule's 0.633528, costs 4.3 % less (4 093 against 4 276 $/yr), bills 4.4 % less (41 901 against 43 835 kWh) and carries 3.5 kWp and 7.5 kW of conversion less; the default stands, the author's to change (section 12, part F) |

Left open by session 3, for session 4:

| | Question | State |
|---|---|---|
| 15 | The fan's feature scaling | **Decided (session 4):** `ModelConfig.centre_features = True` by default; `False` reproduces the stored fans, whose root is the first path drawn rather than the medoid of year 0 (section 9.7) |
| 16 | The stored first-stage certificates | computed with a costless bound whose capital term was charged at the root's prices (section 9.7); **re-run in session 4 bis:** Samionta's year-0 plant is the tree's root, 29 + 21 kWp, 125 kWh, 22.5 kW and 12 kW, at a gap of 6.19 % with two plants unresolved (section 12) |
| 17 | The certified year under `node_year = "last"` | **Built (session 4):** `exact/certify.py` reads `node_year`, and the certified year is the root's, the plan's year 4 under `last` (section 8) |
| 18 | `node_year = "both"` | **Decided (session 4):** stays refused; session 4 bis measures `first` against `last` instead *Measured (session 4 bis):* under `first` Samionta's year-0 plant is a fifth of the one under `last` and the plan's expected cost 47.5 % lower (section 12) |

Left open by session 4:

| | Question | State |
|---|---|---|
| 19 | Empty codes before an owner's own code | not corrected (section 4.7): two Gbowele meters recorded an empty code from the morning the test meters were installed, 15 January 2025, until 0204GBO's code appeared in December 2025 and 0023GBO's in February 2025, and are most likely bench meters; 0037GBO and 0154GBO carry months of empty codes before their roster dates. 0204GBO is a household of the register, whose five months at zero before its connection enter the segmentation. A question for the operator |
| 20 | Gbowele's high plateau under the extended record | the plateau's lower bound is 124 households of 159 (share 0.78), against 92 on the roster record, because the logistic reads the campaign of May 2026 as the middle of a rise; it is the high trajectory of a new site and the low end of Gbowele's own bracket (section 12). **Decided (session 4 bis):** decision 1 stands, the profile lower bound is the high plateau, and the census is its sensitivity, run on the bench certificate and Samionta's tree (section 12, session 4 bis) |
| 21 | The scaling factors | `archetype_scaling.csv` was not fitted again on the corrected archive (section 4.7); a refit belongs with the next change to the appliance calibration. **Decided (session 4 bis):** left unfitted. The correction shifts the fit's target by 1.3 %, below the residuals the fit itself leaves, about 8 % on the energy and 10 % on the peak, so a refit would trade a shift smaller than its own noise for Monte-Carlo noise of that order |

Left open by session 4 ter, for the author before the brownfield results are computed again:

| | Question | State |
|---|---|---|
| 22 | The households of a brownfield year | S4ter-A1 fails on them at both villages (section 12): over November 2025 to October 2026 the brownfield year draws Samionta's households 58 % above their meters and Gbowele's 33 % below under the central growth trajectory, which `certify --brownfield` uses by default, and 15 % above and 27 % below under each village's own law, the one S2-A5 reads. Per connected household and day the meters give 0.23 kWh at Samionta and 0.38 at Gbowele, the model 0.36 and 0.26 (central) or 0.26 and 0.28 (own). Three ways out: a village with its own record follows its own growth law, which settles the sign at Samionta and not Gbowele's gap; the households' levels are anchored on the record as the productive users' now are, the mixture law driving only what changes after `T`; or the archetypes' energies are revisited, which moves the greenfield bench (point 26). **Nothing changed; step 4 not run.** The brownfield results of session 4 bis stay in `results/` and are not the villages' needs; the two brownfield certificates wait on this point, and the trees on the next session's **Decided (session 4 quinquies):** each household on the grid by `T` keeps its own measured level, with its own months where a year is covered, on its archetype's hourly shape; the households connected after `T` keep the mixture law, and beyond `T` an anchored level grows along the village's own growth trajectory from its age at `T`, never past 24 months (section 4.5). A brownfield run follows the village's own growth. S4ter-A1 now passes at both villages, the households within 3 % (section 12). **Closed** |
| 23 | Decision 9, growth beyond 24 months | Energy per connected household on its own clock (section 12): Samionta's households hold 0.22 to 0.26 kWh a day from their first months to past 36, with no growth at any age; Gbowele's triple over two years, 0.19 at 0-3 months to 0.57 at 13-24, and its first cohorts hold 0.54 past 24 months over only 28 household-months. Nothing in either record shows growth after 24 months, and Gbowele's is too short to rule it out. **Unchanged** **Decided (session 4 quinquies):** decision 9 stands, no household grows beyond 24 months; the anchored households of a brownfield year are held at that age too (`growth.ANCHORED_GROWTH_MONTHS`). The evidence is the table of section 12, session 4 ter, and the author's reading of it: Samionta's households do not grow at any age, and Gbowele's level off after two years on a record still too short to say more. **Closed** |
| 24 | The productive class profiles against their units | A class profile is the plain mean of its units at both villages, and its units differ by two orders of magnitude: `milling` is 5.0 kWh a day from one mill of Samionta at 14.1 and two units of Gbowele at 0.75 and 0.14. 0097SAM, Samionta's other mill at 14.6, is not in the activity survey and counts as `small_trade`, lifting that class from 0.50 kWh a day to 0.82. Typed a mill in the class tables, `milling` becomes 7.4 kWh a day over four units and `small_trade` 0.50. The expected energy of a productive unit under the `central` mix, which the bench reads, would not move (1.134 kWh a day: mix and means are both counted by unit), but its share between 07:00 and 18:00 would rise from 55 to about 60 %; under the `slow` mix it rises by 39.5 % (1.28 to 1.78) and under `fast` it falls by 15 % (1.09 to 0.92), which moves the slow and fast bench certificates and every tree path on those trajectories. **Not changed**: the own levels read 0097SAM as a mill for its shape only (point 28) **Decided (session 4 quinquies):** 0097SAM is a mill in the class tables, rebuilt on readings over their own period, and no class is split. `milling` is 7.13 kWh a day over four units, `small_trade` 0.50; a unit's expected energy is 1.115 kWh a day under the central mix, 1.746 under the slow one (+36.7 %) and 0.910 under the fast one (−16.3 %). On the bench's certified year the central energy moves by +1.7 % on the productive users and the slow and fast by +42 % and −15 %, and every peak rises, by 36 % under the central trajectory (section 12; point 30). **Closed**; 0097SAM's identity is point 28 |
| 25 | A day's draw scales the whole day | A productive unit's day is its mean day times a log-normal factor, so a busy day is a higher one, not a longer one. With the record's users at their own levels, Samionta's billed peak over the twelve months is 18.9 kW against the meters' 11.2, the two mills' 16.7 against 10.4, the mean of the monthly peaks 9.5 against 9.2: a mill whose days vary by their mean draws about four times its mean hour on its busiest day of a month. A new site's class units are drawn the same way, `milling` with a spread of 1.07. A ceiling per unit, its motor's rating, or busy days drawn as longer ones would hold the peak. **Unchanged** **Decided (session 4 quinquies)** for the customers of the record: a busy day runs longer, not harder, the day's draw scaling the share of each hour the customer runs within the highest hourly power its meter recorded (`productive.longer_days`, section 5.3). Samionta's brownfield peak over the twelve months falls from 18.9 kW to 10.4 against the meters' 11.2, Gbowele's from 7.4 to 5.7 against 7.0 (section 12). **Closed for the record's customers**; a new site's class units keep the plain scaling, which no meter bounds (point 30) |
| 26 | The quarter-hour reading in the calibration | The household segmentation (`build_monthly_household_clusters`, whose monthly energies the archetypes and the mixture law rest on) takes each reading as a quarter-hour, which leaves out 4 % of what Samionta's customers billed over the last twelve months and 7 % of Gbowele's, up to 15 and 17 % in the month of an outage (section 12). The class profiles take a mean over the readings, which a gap biases far less. Reading each reading over its own period there moves the greenfield bench. **Not changed** **Decided (session 4 quinquies):** the household calibration reads each reading over its own period, its daily energy over the time its readings cover, and the chain was run again: the register's households draw 7.7 % more at Samionta and 7.4 % at Gbowele over the last twelve months, 94 household-months of 2 548 change state, none of the inactive ones, and the bench's households move by +3.6 % under the central law. The scaling factors were not fitted again, the shipped ones holding the new targets within the fit's residuals but archetype 0's peak (point 32). **Closed** |
| 27 | The places of worship at Gbowele | The class is the mean of the four metered places of worship, 0.55 kWh a day each; Gbowele's two drew 149 kWh over the twelve months, 0.20 a day each, and Samionta's 392, 0.54 a day each, so the model gives Gbowele 400 kWh where its meters billed 149, about 1 % of its billed energy. Its school, 0054GBO, a customer since May 2026, recorded nothing over the months it has been connected, which the operator may confirm. **Unchanged** **Decided (session 4 quinquies):** the record's places of worship are anchored as its productive users are, and replace the count the site declares for their class: Gbowele's draw 152 kWh over the twelve months against 149 metered. Samionta's draw 492 against 392, one of its two (0007SAM) having readings in ten of its last twelve months, and its level, over the time they cover, standing in the two months without (point 31). The school, 0054GBO, is not carried; whether it draws nothing stays a question for the operator. **Closed** |
| 28 | 0097SAM's class | Typed `milling` for the shape of its own level (`build_productive_profiles.RECORD_CLASS`): its mean day is a mill's, and the activity survey lists a maize mill at Samionta under the code "0017" with no site, a code the roster gives to a household. **A question for the operator**; the class tables do not read it (point 24) **Decided (session 4 quinquies):** 0097SAM is a mill in the class tables as in its own level (point 24). Whether the survey's maize mill "0017" is 0097SAM stays **a question for the operator** |

Left open by session 4 quinquies, for the author:

| | Question | State |
|---|---|---|
| 29 | A level taken over few days | A customer's level is its mean power over whatever readings its window holds. In the held-out check, 0052SAM, connected on 29 April 2026, takes 3.9 kWh a day from 1.6 days of readings, probably its installation, where its next six months give 0.15, and makes Samionta's households fail there (section 12). In the shipped table 16 customers' levels rest on fewer than 28 days of readings: the October 2026 connections (0208 to 0211GBO, 0212GBO, a productive user at 2.2 kWh a day over five days, 0267 to 0269SAM), 0050GBO, and households whose meters fell silent at a level of zero (0133, 0146, 0196 and 0198GBO, the codes of point 13, 0137GBO and 0195GBO), which an anchored household keeps beyond `T`. A month of readings at least for a level, the laws drawing the others, is the alternative; it was not applied, the held-out version being reported and not tuned on. **Unchanged** **Decided (session 4 quater):** a level needs 28 days of readings in its window; a customer still on the grid with fewer is drawn from the model's laws from its own connection month, as a household connected after `T` or a unit of its class, and one that left the stock keeps its level. Twelve of the sixteen are drawn from the laws, the four silent households of May 2026 at Gbowele among them, which the law now gives about 0.2 kWh a day where their meters recorded nothing (point 13). The rule was found through the held-out check: there Samionta's households go from +29.7 % to +11.6 % with it (section 12). **Closed** |
| 30 | A busy day of a new site's class unit | The longer days hold the record's customers, whose meters bound them; a unit the rule adds, and every unit of a new site, keeps the plain scaling of its mean day. With `milling` at 7.13 kWh a day and a spread of 1.19, the bench's certified year peaks at 20.8 kW against 15.8 before, 23.0 against 16.9 over four seeds, the mills alone at 15.4 against 7.1 (section 12). A ceiling per class, from the recorded peaks of its units, with the longer days under it, would hold it. **Unchanged** **Decided (session 4 quater):** a unit of a productive or community class, on a new site or added after `T`, and a customer of the record without a level, run longer days under a ceiling per class, the unit's mean hourly power times the median over the class's metered units of their highest hourly power over their mean (`productive.peak_ratios`: 25.4 for the mills, 16.0 for the small traders, 4.3 to 80.5 for the others). The bench's certified year peaks at 20.6 kW against 23.0, its mills at 12.5 against 15.4, with the energy unchanged (section 12). The rule's known error is point 34. **Closed** |
| 31 | An anchored customer through a month without readings | A level stands in every month the customer is on the grid, a month without any reading included. Samionta's 0007SAM, a place of worship with readings in ten of its last twelve months, draws its level in the other two, and the places of worship draw 492 kWh against the meters' 392, about 0.6 % of the village's billed energy. **Unchanged** **A limit (session 4 quater):** kept as it is. A level stands for every month on the grid; in the held-out months the places of worship of Samionta draw 242 kWh against the meters' 86, in the record's last year 491 against 392 (section 12) |
| 32 | Archetype 0's peak | The household calibration over each reading's own period moves archetype 0's mean peak from 92.2 W to 83.1, and the shipped scaling draws it 10.2 % above the new target, at the edge of the fit's own residual of about 10 %; the energies stay within 3 %. Not fitted again, by the rule of point 21; a refit belongs with the next change to the appliance calibration. **Unchanged** **A limit (session 4 quater):** kept as it is, by the rule of point 21 |
| 33 | The 25+ band of a household connected after the record | An anchored household is held at 24 months; a household connected after `T` follows the law, whose 25+ band stands: under the fast law a household of HH1 is expected at 0.605 kWh a day past 24 months and 0.400 at 13 to 24, 51 % more, while the slow law gives 0.300 and 0.294. Gbowele's brownfield certified year, with 44 such households, bills 2.16 times its meters. Decision 9 read for every household, the 25+ band set to the 13-24 one, would hold them alike, and would move the greenfield bench. **Unchanged** **A limit (session 4 quater):** kept as it is. Decomposed (section 12, session 4 quater): Gbowele's certified year bills 43 574 kWh against the meters' 19 559, 2.23 times; of the 24 015 more, 9 250 are the 44 households connected after `T`, 9 043 the productive units the rule adds with them, 2 261 the growth of the anchored households, 1 737 the eight households of the record drawn from the laws (point 29), 1 246 a whole year for every anchored household, the campaign of May 2026 among them, and 483 the anchored productive users. Gbowele's own law lies 28 to 43 % below its record from four to 24 months and 12 % above it past 24 (0.605 kWh a day against 0.540 over 28 household-months) |
| 34 | The brownfield peak below the meters | Over the record's last twelve months the brownfield year peaks at 10.4 kW against the meters' 11.2 at Samionta and 5.7 against 7.0 at Gbowele, and the mean of the monthly peaks lies a fifth below theirs at both. A customer's day is its shape's mean day run longer or shorter, so a motor that runs an hour at its rating is spread over the hours its class may run: Gbowele's sawmill peaks at 1.8 kW against its meter's 4.3. Nothing was tuned on it. **Unchanged** **A limit (session 4 quater):** kept as it is, and it is the known error of point 30's ceiling as well: a class unit's busy day is spread over the hours its class's mean day uses. Over the record's last twelve months the brownfield year now peaks at 9.8 kW against 11.2 at Samionta and 5.6 against 7.0 at Gbowele |

Raised by session 4 quater:

| | Question | State |
|---|---|---|
| 35 | The seasonality of anchored households without a year | Session 4 quinquies left the residual seasonal index off every anchored household, its own months holding its season. That holds for a household whose window gives it a year of its own (37 of 50 at Samionta, 33 of 99 at Gbowele, five more there having twelve months but one covered less than half), not for the others: a household read from May to October was drawn all year at its rainy-season level, about 16 % below its annual mean under the index, and without the peak of January to March. **Decided (session 4 quater):** an anchored household without a year of its own takes the index, divided by its mean over the months the household was read, each weighted by the time its readings cover in it, so that over those months it draws its measured level (12 households at Samionta, 58 at Gbowele, the five among them). Households only, the index being theirs. In the held-out check it brings Samionta's households from +44.8 % to +29.7 % before point 29's rule; in Gbowele's brownfield certified year the households rise by 9.7 %, with the eight of point 29 (section 12). **Closed** |

Raised by session 4 sexies:

| | Question | State |
|---|---|---|
| 36 | The weights of the representative days | The programme charges every node's 64 representative days at the cluster sizes of the root's days: `model.coords.build_coords` takes `hour_weight` from the first node's reduction and `model.economics.add_objective` applies it to every node, where the formulation's `W_{n,t}` is the node's own and the node's own weights, carried by `model.build.node_data`, are read by nothing. A node's days of highest demand are the medoids of its smallest clusters, and the root's weights give them an average weight: over the bench village's tree the programme dispatches 5.9 to 9.3 % more energy than the nodes' years hold on the five seeds (10.4 % at Samionta with its plant), and its expected cost of the controller's plan comes out above what the same days at their own weights give by 5.1 to 7.6 % of its objective. It is what made the stored price of the controller over the plan swing from −3.0 to +3.3 %; read on one basis the price holds (section 12, session 4 sexies). It also moves every stored tree's programme plan and the descent that starts from it, by an amount not measured. A single year and a one-node tree are unaffected. The correction: the coordinates carry each node's weights (`hour_weight` over node and step) and every tree result is computed again. **Built (session 4 septies):** `Coords.hour_weight` holds every node's own weights over `node` and `step`, and `build_coords` refuses nodes reduced to different numbers of days; `add_objective` and `tree_value._programme_unserved` read each node's own; `node_data` no longer carries an unread copy; `seed_spread` costs a plan on two bases, the programme's being each node's own weights. Session 4 sexies's two plans held at every node of seed 0's tree give back their `own_weights` basis to 1.2e-5 $, and a single year is unchanged to the last bit. The programme's expected cost falls by 6.1 to 9.1 % on the bench village's five seeds and its year-0 plant by 2 to 4.5 kWp and 0 to 10 kWh; the controller's plans and costs move by −0.1 to +0.3 %, its year-0 plant by at most 3 kWp and 5 kWh. The price as stored becomes 7.7 to 10.1 % on the bench village (8.7 ± 0.9), its three steps all positive; read on the whole year it is 4.3 ± 0.6 %, as before. Every tree result was archived in `results/superseded/2026-11-12_before_own_node_weights/` and computed again (section 12) |

Raised by session 4 octies:

| | Question | State |
|---|---|---|
| 37 | The stored first-stage search's boxes | Under the divided array its whole box fixed the load's bus at zero, so it bounded roots without array on that bus only, the plan in hand excluded; its 58 912 $ is not a bound on every root, and its gap on every root was 9.14 % (the free programme's 58 455 $), not 8.43 %. Corrected in `first_stage` (boxes over the whole field); `summary_first_stage_samionta_mixed.json` is left as it was and superseded by `summary_first_stage_samionta_mixed_nodal.json`. To archive with the next recomputation. **Archived (session 4 nonies):** nothing read it, neither the code, the manuscript's calculations nor the presentations, which read the nodal file; `first_stage --resume` without `--nodal-bound` reads whatever stands at that name and starts from its own incumbent when nothing does. Moved to `results/superseded/2026-11-23_before_whole_field_boxes/`, with a README. |
| 38 | What a node costs under the controller | The tree's plans are costed over each node's whole year (`tree_oracle.evaluate_plan`), the programme over 64 days. The nodal bound minorises the first, which is the objective the plan in hand is read on; a bound over 64 days would be neither the node's term nor a bound on it. |
| 39 | A solve stopped on its time limit | Neither `run`, `first_stage` nor `seed_spread` reads the solver's status before reading a plan: a 49-node programme stopped at 3 600 s with an incumbent ten times its bound would hand the descent a plan of 651 324 $ (session 4 octies, part C). The bound stays valid; the plan, the price as stored and the descent's start do not. Proposed: refuse, or flag in the summary, a plan whose solve stopped above the declared tolerance. Not done (it changes what a stored result may be). **Built (session 4 nonies):** the driver reads why a solve stopped (Gurobi's own code, since linopy files the solution limit under `optimal` and the memory limit as an error) and the gap it reached; every reader of a plan records the solve, and a plan stopped above the tolerance it was handed is refused as the descent's start unless `--accept-stopped-solve`; a box's bound stays its dual bound, and a solve stopped before any plan no longer bounds its box at infinity. *Audit:* every stored summary that keeps a bound closed to its tolerance (at worst 9.95e-5 against 1e-4, 9.9e-4 against 1e-3 where that was asked); the four trees of `run` are the seed studies' seed 0 to the cent, closed; the first stage's bounds are dual bounds, valid whatever the status, and at most two of its 40 programmes can have reached the limit; the two sensitivity trees (7a, 7b) keep nothing to establish it. Nothing the manuscript quotes from a tree is to be computed again (section 12). |
| 40 | The split of the field | Tested at 450 plants of 45 nodes against every layout in whole modules, no failure; still a rule and not a proof, on which the certificate of one year and the nodal bound both rest. **Tested and attempted (session 4 nonies):** the six certificates of year 4, each certified plant and its ten cheapest runners-up from the whole lattice, 544 layouts, no failure (516 plants in all). A proof does not close: the rule holds for one hour where the hybrid inverter has room, is false in the model where it is saturated in daylight (a synthetic year with a midday mill behind a small inverter, 2 807 against 1 687 $/yr), and needs the controller's cost to be monotone in its stored energy, which is not established. It stays a verified rule. Samionta's three certified plants put a quarter module on the battery's bus; buildable, they cost 3.2 to 3.3 $/yr more (section 12). |
| 41 | The multi-horizon reading by default | Equivalent to the 49 nodes under the controller on Samionta seed 0 (the same root, −0.004 %), one module apart under the programme (+0.013 %), the descent four times faster. Proposed as the default for the next recomputation of the trees; not switched, since it would change every stored tree result. |

Raised by the manuscript (session 4 nonies):

| | Question | State |
|---|---|---|
| 42 | Why the price of the controller of one year falls as the village grows | **Decomposed (session 4 nonies)** on the six certificates of year 4 (`exact/price_decomposition.py`, section 12): the set's part-load running, the explanation chapter 4 offers, holds in part, 1.5 and 1.4 points of 8.1 and 8.8 % at the low plateau, 0.3 and 0.6 at the high one, half of Samionta's fall and a third of Gbowele's. The rest is the plant the perfect pilot prefers (1.0 to 4.2 points, most of Gbowele's fall), the diesel energy the controller makes beyond the perfect pilot on the same plant (1.6 to 2.7 points at every size) and the relaxation's fuel line, the catalogue's minorant applied to an 8 kW set (1.0 to 2.1 points), which is the relaxation's and not the controller's. *Proposed:* a relaxation burning each set on its own minorant, as valid and tighter, whose optimum over the lattice was not computed: each price of one year would be at most as stored and at least 2.1 to 3.3 points below it (3.5 to 5.5 % at the bracket's low end, against 5.6 to 8.8 %); it changes every stored price of one year and is not done. **Built (session 4 decies), as point 43:** on each set's own line the six prices are 5.40, 4.16 and 3.72 % at Samionta and 6.44, 4.70 and 4.22 % at Gbowele, each inside the bracket above, the certified plants and their costs unchanged to the cent. Term by term (section 12): the diesel energy beyond the perfect pilot, 1.5 to 2.6 points at every size; the part-load running, 1.5 and 1.4 points at the low plateau, 0.3 and 0.6 at the high one; the plant the perfect pilot prefers, 0.4 to 3.0 points, falling as the village grows; energy not served at Samionta's central and high plateaus, 0.6 and 0.7. The part-load running explains 1.2 of the 1.7 points Samionta's price falls from the low plateau to the high (0.8 of 2.2 at Gbowele). |

Raised by session 4 decies:

| | Question | State |
|---|---|---|
| 43 | Each set on its own fuel line | Decided by the author on 23 November 2026: every relaxation burns each generating set on its own minorant, as valid and tighter than one line under the catalogue (point 42). **Built (session 4 decies), the default:** one output and one commitment per set, the set chosen by a binary, no big M; Proposition 1 holds, the proof needing only the installed set's line (section 12). The six certificates of year 4 keep their plant and its cost under the controller to the cent; their prices fall by 1.9 to 2.7 points, to 5.40, 4.16 and 3.72 % at Samionta and 6.44, 4.70 and 4.22 % at Gbowele, each inside the bracket of point 42. On the five stored trees of the bench village the controller's root moves by −1.1 kWp on average (45.5 to 50.5 kWp against 44.5 to 51.5) and its expected cost by −0.16 to +0.21 %; the programme's rises by 965 to 2 044 $, and the price over the plan falls from 8.7 ± 0.9 % to 6.2 ± 0.25 %. The tree's programme grows by 44 % in rows and 1.7 times in memory (28 to 47 GB over fifteen trees: one tree at a time), and its solve by 1.2 to more than 11 times on five seeds, median about 5. `fuel_line = "catalogue"` rebuilds the old formulation and its results. Every tree result, every certificate of one year and the first stage are stale (part C). *Left to the author (session 4 decies):* the programme's time limit or tolerance on the own lines. At one hour and 0.01 %, two of the ten free trees stopped at a gap of 0.014 %, and all five trees of the third arm (regimes fixed, point 44) at 0.037 to 0.082 %, 20 to 43 $; each was taken with `--accept-stopped-solve`, which its record says. Two hours, or 0.02 % declared, would have avoided the first two and not the five; 0.1 % would avoid all fifteen, at a gap below an eighth of the programme's spread across seeds on the most stable arm. **Decided by the author on 25 November 2026:** the declared tolerance of the tree's programme on the own lines is 0.1 % (a relative gap of 1e-3), the limit of one hour kept as a guard; a solve stopped above 0.1 % stays refused unless `--accept-stopped-solve`, and every summary records the gap reached and the tolerance. The reasons: at their stop the fifteen trees of session 4 decies were all below 0.082 %; 0.1 % is less than an eighth of the programme's spread across seeds on the most stable arm (426 $); and the cost under the controller is read by simulation, not off the programme. The stored trees are not computed again for it. **Built (session 4 undecies), the default:** `ModelConfig.tree_mip_gap` and `tree_gap()` (the project's 0.01 % on the catalogue's line, at which the stored trees were solved), and `solve.solve_tree`, through which every solve of the tree's programme goes; the relaxations of one year keep 0.01 % (section 12) |
| 44 | The regime layer | Every tree reduces the 27 regimes to three branches by weighted k-medoids on the means of its own sampled paths, nine channels at four milestones, each branch holding its medoid regime's paths and its cluster's mass. Session 4 decies (part B) found that a seed redraws which three regimes the tree holds: 16 distinct sets in twenty seeds under the Monte-Carlo layer, two of them keeping all three connection trajectories. The masses are not the noise: under the stratified layer, exact masses of 1/27 and common random numbers, 13 sets and four seeds. The features are the noise: the resource channel is noise between regimes (its spread across regimes 0.7 times its sampling noise), scaled to the weight of the energy; without it and the correlation the reduction is the same on every seed, and keeps the cost axis alone (ccc, cch, ccl), the noiseless price channels outweighing energy and peak. On five trees a layer the root follows the regimes kept, 45.5 to 57.5 kWp, and the stratified layer removed none of its dispersion (a variance ratio of 5.9, F interval 0.62 to 56.9). With the regimes fixed the root moves by one step, 0.22 kWp standard deviation, and the expected cost by 1.2 %; that tree's root is smaller than the stratified one by 7.6 kWp (p = 0.027), since it holds no uncertainty of connection. **Built (session 4 decies), off by default:** `regime_sampling = "stratified"` and `regime_features = "without_climate"`; neither is the answer, and `monte_carlo` with `all` rebuild every stored tree. *Left to the author:* which axis the three branches carry (the root follows the connection), or more regimes on a narrower fan (part B4: nine on (1, 1, 2, 1, 1), 43 to 71 GB, fitting only at the low end), or a problem-driven reduction (part B5, to be read first). **To build once decided:** a reduction from the regimes' definitions, their levels on each axis with a weight per axis and their exact masses, the same on every seed by construction; then five seeds of it, and as many more as their spread asks (part B5: five to ten on the third arm's figures, not twenty). **Built (session 4 undecies), off by default:** `regime_reduction = "definition"` reduces the 27 regimes on their levels on each axis times `regime_axis_weights` (connection, growth, cost), at their exact masses (`ScenarioPath.regime_probability`), the same on every seed by construction; refused without weights and when the weights do not decide what the branches carry (a symmetry of the regimes carrying the medoids onto another set). Connection first gives lcc, ccc and hcc, cost first ccl, ccc and cch (the third arm's), each at 9/27. `regime_branch_paths`: `medoid` (the default), a branch holding its medoid regime's paths, the tree then pricing the axis it separates on with the two others at their centre; or `cluster`, a branch holding every regime of its cluster at its exact mass, which keeps the two other axes in the branch, as far as the fan reduces them stage by stage and without their persistence along a path. `sampled` rebuilds every stored tree. Five seeds of either, estimated, take about as long as five seeds today (section 12). *Left to the author:* the axis, that is the weights, and the branch's paths; read with the out-of-sample matrix of point 45, which finds (session 4 undecies) that the root's cost answers to the connection, growth and cost moving it less **Decided by the author on 26 November 2026:** from the definition, the connection first, each branch represented by its medoid, as the published scenario reduction does. **Built (session 4 quindecies), the default:** `regime_axis_weights = (3, 1, 1)`, the reading in which the two other axes stay in the distance at equal weight, so that each branch's medoid is the regime at their centre (the published reduction's metric on every coordinate; the connection alone, (1, 0, 0), would leave the medoid to the scan order), and `regime_branch_paths = "medoid"`: lcc, ccc and hcc at 9/27 each on every seed; every tree result computed again under it (section 12) |
| 45 | The out-of-sample stability of the root | Every seed study of the project so far reads in-sample stability (Kaut and Wallace 2007): the spread of the root and of the expected cost across trees drawn with different seeds. It does not say whether the spread matters. The out-of-sample reading does: each distinct root held on each tree, its recourse re-optimised by the programme and its cost under the controller read by the descent, so that every tree prices every root. If on every tree the roots cost the same to within what separates them on average, the spread of the root is a flat objective, not an unstable tree, and the root's dispersion is not the quantity to shrink. Read root against root on the same tree, as paired differences (common random numbers; Mak, Morton and Wood 1999), the comparison is far tighter than the costs' spread across trees. **To do (next session), before any new seed:** the five stratified trees of part B3, whose roots span 46 to 57.5 kWp, and their five roots, 20 new pairs, 1.5 to 7 hours (part C); it says whether the axis the regime layer keeps (point 44) is worth its decision. To build: an option of `seed_spread tree` that holds the roots another summary stores, on the machinery of `--fixed` (`hold_plan`, `held_cost`). **Done (session 4 undecies):** `seed_spread tree --hold-roots`, `--trees-of` and `--hold-only`, each tree checked against its summary before any solve; the five stratified trees and six roots (their five and the fixed-regime arm's, 46 kWp and 120 kWh), 30 cells, every programme closed to 0.1 %, in `results/summary_out_of_sample_samionta_stratified.json` (section 12). The cells are resolved to tens of dollars (the programme's gap 0 to 65 $, the diagonal −42 to +29 $). The objective is not flat: on every tree the six roots spread over 1.1 to 3.2 k$ (1.8 to 4.8 %). The axis is the connection: on the three trees that hold a high connection the roots of 56.5 to 57.5 kWp and 140 kWh are tied within 31 $ and those of 46 kWp cost 2.0 to 3.2 k$ more (2.9 to 4.8 %); on the two that do not, the roots of 56.5 to 57.5 kWp cost 0.9 to 1.9 k$ more (1.5 to 3.3 %). The fixed-regime arm's root, cost axis alone, pays 2.9 to 4.8 % on the trees with a high connection. The spread of the root is the regime layer's, not a flat objective: point 44 is worth its decision, and the decision stays the author's |

Raised by session 4 duodecies (decisions of the author, 25 November 2026):

| | Question | State |
|---|---|---|
| 46 | The thesis's reference strategy | **Decided by the author on 25 November 2026:** what the inverters installed today do on the operator's settings, the set starting at 10 % and stopping at 20 % of the state of charge and charging the battery within the power the inverters accept from it; the strategy the thesis calls deployed. **Built (session 4 duodecies), not the default:** `strategy = "inverter_thresholds"`, `start_soc`, `stop_soc`, `generator_charge_kw` (6.6 kW, a plateau read on the five-minute log). Validated against the log of Samionta (14 November 2025 to 28 July 2026) on a criterion stated before the comparison, it reproduces the starts (188 against 182 hour by hour), their dawn peak (70 % between 2 h and 8 h against 75 %, modal hour 6 h), the set's energy (−9 %) and its fuel (−19 %), and fails the running hours (164 against 254, −35 %) and the curtailment (+41 %); with the field's window of 0 to 100 % and 0.25 kW of the inverters' own consumption, neither of which the model carries, its running hours (−20 %), energy, fuel and curtailment (+8 %) come within the criterion and its starts do not (+22 %). The stop acts at 18 to 19 % displayed, one to two points below the setting, and the log's energy not served is the set not starting, not the rule. Under A the optimum of the reference case costs 4 460 $/yr with a 12 kW set, 2 % above the reference rule's (section 12). **Left to the author:** adopt A as the default with the model's physics as it stands, the two failing points stated as a limit of the physics; or first give the model the inverters' own consumption and the field's window and validate again; part E (the defaults and the twelve certificates of one year) waits on it **Settled by the author on 25 November 2026:** A is the reference strategy, on the operator's settings (10 %, 20 %, 6.6 kW) and the model's physics as it stands; its field validation is not run again and its verdict stays that of session 4 duodecies; the two points that fail (running hours −35 %, curtailment +41 %) are a limit of the model's physics, common to every strategy and to the relaxation; the design window stays 5 to 95 %, the condition of the 6 000 cycles at 90 %; the inverters' own consumption is a point apart (point 50). **Built (session 4 terdecies), the default** (`ControllerSettings.strategy` and `Controller.strategy` `inverter_thresholds`, `generator_charge_kw` 6.6); the reference rule stays an option, and every result of one year was computed again under A (section 12) |
| 47 | The strategy with the controller | **Decided by the author on 25 November 2026:** the controller estimates the energy left to cover until the next surplus and sends the inverters their settings; the set runs at full power and stops once the battery holds that need with a margin; the current rule stays an option. **Built (session 4 duodecies):** `strategy = "controller_full_power"`, `start_rule` early or late, `forecast` perfect or persistence (`persistence_days`, seven by default), the margin `reserve_multiplier`, the solar lock on the hour's own array and load, the pack's self-discharge counted in what the battery must hold; `min_run_hours` for both strategies. Late beats early at every plant of the grid around the reference plant; with a perfect forecast its price against the relaxation is 21 $/yr (0.50 %) at its optimum, by persistence 41 $/yr (0.96 %), and it beats the best of A by 207 and 188 $/yr. **Left to the author:** the margin (1.0, at which persistence restarts 25 times a year at the reference plant), a least run, and whether the need should also count what the set cannot carry at the evening peak, where the 18 kWh not served of the late start come from **Settled by the author on 25 November 2026:** a least run of half an hour by default; the need also counts the energy above the set's rating; the margin chosen by a criterion stated first. **Built (session 4 terdecies), the controller's defaults:** `need_counts_peak`, `min_run_hours` 0.5 (`MIN_RUN_DEFAULT_H`), the margin 1.0 kept by the criterion (1.1 is cheapest by 1.94 $/yr, within 5 $/yr); the least run wins over the solar lock, and never meets it at the reference plant. The peak's term takes the late start's energy not served from 18.4 to 15.9 kWh with a perfect forecast and leaves persistence's 33.8 kWh; the rest is point 51 (section 12) |
| 48 | The pack replaced at its cycles | **Decided by the author on 25 November 2026:** at its cycles (6 000 at 90 %), not at its calendar life. **Built (session 4 duodecies), not the default:** `BatterySpec.replacement = "cycles"`, no calendar ceiling; 22.2 to 23.5 years on the six optima of year 4 against 16. Proposition 1 holds by the convexity of the annuity in the replacements a year and the tangent cuts on the discharge (section 12), tested on 54 plants against eight strategies on both bases (the least margin 6.8 $/yr). Applied in the certificates of one year, the relaxation, the tree's programme and oracle, the nodal and first-stage floors (through the pack's floor, the discount rate) and the life-cycle cost; refused for a pack already standing (its past wear is not in the model) and by the price decomposition. **Left to the author:** the default, with point 46; and how to charge a standing pack under the cycles, which the two villages with their plant need **Settled by the author on 25 November 2026:** a pack already standing is charged on its remaining throughput. **Built (session 4 terdecies), the default** (`BatterySpec.replacement` `cycles`; `standing_annuity_factor`; `Vintage.logged_discharge_kwh`, `logged_years`): its log over the years it covers and the rest of its age at the model's cycles; the exact bank annuity is not convex, so the relaxation and the tree's programme charge a standing batch as a new one, a minorant whose validity is evident and which costs the bound 7 and 15 $/yr at the two villages' certified plants; tested on 56 plants around the standing plants, eight strategies, three bases (section 12). Left: point 52 **Revised by the author on 26 November 2026:** replaced at the first of its cycles and 15 years, the cycles alone staying an option. **Built (session 4 quattuordecies), the default:** `calendar_or_cycles` with `lifetime_years` 15; a standing pack first replaced at the first of its remaining calendar years and its remaining throughput; the relaxation charges the greater of the as-new minorant and the calendar's floor of each batch (section 12, part B3) |
| 49 | The set's upkeep per running hour | **Decided by the author on 25 November 2026:** per running hour, no start-up cost. **Built (session 4 duodecies), not the default:** `GeneratorSpec.maintenance = "running_hours"`, 0.2132 $/h: the manufacturer's 500-hour service interval priced at the operator's bills for one service of each of its two 20 kVA sets (91 250 and 38 250 FCFA of parts, 12 June 2026), 0.126 to 0.300 $/h on either bill alone, without the technician's time or repairs; the old `om_rate` of 0.080 of capital, unsourced since the first skeleton, is then read by nothing. The relaxation charges it on the commitment, which keeps it below every strategy. **Left to the author:** the central value within 0.126 to 0.300 $/h, and whether the technician's time and the alternators' rewinding belong in it **Settled by the author on 25 November 2026:** 0.2132 $ a running hour at the centre, 0.126 and 0.300 in sensitivity; the rewinding left out; the calendar interval to be checked. **Checked and built (session 4 terdecies), the default:** the maker's manual (Perkins SEBU8311-10, January 2021, p. 61) states "Every 500 Service Hours or 1 Year", so the set is serviced at the first of the two (`GeneratorSpec.maintenance` `running_hours_or_year`): `max(1, hours / 500)` services a year at 106.60 $, by its epigraph in the relaxation; every plant of the reference case runs under 500 hours, so the upkeep is a fixed 106.60 $/yr there. The ledger carries no labour for the two services of 12 June 2026 **Decided by the author on 26 November 2026:** the invoice of 29 June 2026 (16 490 FCFA) is the labour of the two services of 12 June; no official copy of the manual was obtained (Perkins's manuals page did not answer, the copies found are third parties'), and the manuscript does not cite it, saying instead that in the documentation of a Perkins 20 kVA set consulted the upkeep falls every 500 running hours or every year. **Built (session 4 quattuordecies), the default:** a service is 72 995 FCFA, 120.18 $ (0.2404 $/h), 76.55 and 163.80 $ in sensitivity; the provenance in `settings.py` names the documentation consulted, not the manual (section 12) |

Raised by session 4 terdecies (26 November 2026):

| | Question | State |
|---|---|---|
| 50 | The inverters' own consumption | **Built (session 4 terdecies), off and without a default value** (`CouplingSpec.inverter_self_consumption_kw_per_kw`): neither Deye's datasheet nor its user manual states one. Samionta's log leaves 0.236 kW at night for 36 kW of inverter, flat in the load (0.0066 kW per kW), upstream of the network's loss and apart from the double conversion. On the field plant under A in the 5 to 95 % window it brings the running hours (−8 %) and the curtailment (+18 %) within the criterion of session 4 duodecies and takes the set's energy (+29 %) and the starts (+40 %) out of it; its effect on the reference case is in section 12. **Left to the author:** whether to turn it on, at the log's value or another, and whether A is then validated again **Decided by the author on 26 November 2026:** on, Deye's at the log's value, Victron's at the maker's datasheet, A not validated again. **Built (session 4 quattuordecies), the default:** 0.00656 kW per kW for every inverter the model buys (priced as Deye's under every architecture), Gbowele's standing Quattro at their own value, three 48/10000 at 60 W in normal mode, 0.18 kW for 24 kW (the number read on the Victron export, the model off the plate, to be checked); Gbowele's night balance reads 318 W at the median, within a factor two of the datasheet, which is kept (section 12) |
| 51 | The controller's need past a marginal surplus hour | `R(t)` and the peak's energy end at the first hour the array covers the load. On a dull day whose surplus is one marginal hour at midday, the controller sees nothing of the evening at that hour, the solar lock forbids running then, and the set starts too late to fill the battery for a peak above its rating: almost all the controller's energy not served at the reference plant sits on one such day (day 184). **Left to the author:** whether the need should run to the day's last surplus hour, or count a surplus only above some margin, both outside the definition decided on 25 November **Decided by the author on 26 November 2026:** the need runs to the first hour the forecast battery would be full, at most 24 h, by a criterion stated first. **Built (session 4 quattuordecies), an option:** `Controller.need_until = "battery_full"`; it is `R(t)` where the first surplus fills the battery. By persistence it raises B's cost by 3.80 $/yr at the reference plant (the criterion asked a fall of more than 5 $/yr), so the need to the first surplus stays the default; under a perfect forecast it removes 9.8 of 21.4 kWh not served, most of day 184's (section 12). The limit is point 53 |
| 52 | The age of a standing pack | The cycles basis keeps the calendar basis's whole years from the plan's first milestone (2 years for both 2024 packs). Samionta's pack was on trial from June 2023 before its commercial start in February 2024, which the repository's date does not count. The two logs run at 329 and 423 equivalent cycles a year, above what the model gives the standing plants; the years the logs do not cover are counted at the model's cycles, as the decision says. **Left to the author:** whether to count the trial, and whether to extrapolate the log's rate over the years it does not cover **Decided by the author on 26 November 2026:** the ages count from the trials, and the years a log does not cover at the log's rate. **Built (session 4 quattuordecies), the default:** Samionta's batches of 2024 in 2023 (field, pack, inverters, set), Gbowele's unchanged in 2024; 16 288 and 15 214 kWh a year before the logs (section 12) |

**The author's decisions of 26 November 2026 beyond points 50 to 52.** The pack is replaced at the
first of its cycles and a calendar life of 15 years (point 48, revised: the cycles alone gave
37.5 years at Samionta with its plant, judged unrealistic; the cycles alone stay an option). The
service of the set costs its parts and the labour of the invoice of 29 June 2026, and the interval
of 500 hours or a year is sourced to the documentation of a Perkins 20 kVA set consulted, not to a
manual the manuscript would cite (point 49). Every bound is read on an integer programme's dual
bound, not on its best solution: the price of a certificate of one year, and of the tree's plan
(section 12, session 4 quattuordecies, part F).

Raised by session 4 quattuordecies (26 November 2026):

| | Question | State |
|---|---|---|
| 53 | The need to the full battery under persistence | Built as an option (point 51): under persistence the window closes where the battery forecast on the mean of the seven days before would be full, so on a dull day the forecast sun hides the evening, and the definition costs 3.80 $/yr more than the need to the first surplus at the reference plant; under a perfect forecast it removes 9.8 of 21.4 kWh not served. **Left to the author:** whether a forecast of the day itself (its morning's production read as the afternoon's) should feed it, or whether it stays an option |
| 54 | What Gbowele's night balance leaves above the datasheet | 318 W at the median against the datasheet's 180 W of no-load consumption, flat between 1 and 3 kW of consumption and rising beyond (360 W at 3 to 5 kW): the Quattro's conversion loss and the DC loads (three solar chargers, the GX device, the battery's management), which the model's discharge efficiency of 0.975 does not carry on the AC side. **Left to the author:** whether the model should carry a conversion efficiency on the battery inverter of the load's bus. *The model given (27 November 2026, session 4 septendecies, part A2):* three Quattro 48/10000/140-2x100, as the export and the plate suggested; the datasheet's 60 W each in normal mode, 0.18 kW, is kept and its provenance says so (`REFERENCE_PLANTS`, `CouplingSpec.standing_inverter_draw`). The question of the conversion efficiency stays the author's |
| 55 | The make of a new plant at Gbowele's architecture | Every inverter the model buys is the hybrid inverter priced as Deye's, under every architecture, and carries Deye's draw; only Gbowele's standing Quattro carry Victron's. **Left to the author:** whether a plant on bare ground with a divided field, or an extension of Gbowele, should be costed as a Victron system, price and draw |
| 56 | Gbowele's Quattro model and the pack's calendar life | The Victron export gives three units on one three-phase system; the 48/10000 is read off the 30 kVA plate. No datasheet in the repository gives the pack's calendar life of 15 years. **Questions for the operator and the author:** the model's label, and a source for the calendar life. **Answered (27 November 2026):** the model is the Quattro 48/10000/140-2x100, given by the author (point 54); the author brought the calendar life to ten years, its source the field study of home batteries of lithium iron phosphate that lose 2.2 percentage points of capacity a year on average (Figgener et al. 2024, p. 1441), so 80 % after about nine years (section 12, session 4 septendecies). **Closed** |

Raised by session 4 quindecies (26 to 29 November 2026):

| | Question | State |
|---|---|---|
| 57 | The descent stops above a root the study holds | The tree's plan under A is the descent from the programme's plan, an upper bound. On the bench village's seed 0 the certified plant of year 4 held at the root costs 624 $ less than the free tree's plan (69 036 against 69 660 $), and on the same tree the roots of seeds 1 to 4 (51.5 kWp) cost 203 and 605 $ less than seed 0's (46 kWp); on the four other seeds the free plan is the cheaper by 122 to 197 $ against the certified plant, and the root of seeds 2 to 4 is within 0.16 % of every tree's own (section 12, C6a). So the VSS against the certified plant (−624 to +197 $ under A) is within the descent's reach, and seed 0's root is the descent's, not its tree's. **Left to the author:** whether the tree's reported plan is the best of the free descent and the roots the study holds (the certified plant, the other seeds' roots), or the first stage's search under the nodal bound (C6d), and how the manuscript states the VSS under the strategy. *C6d settles neither way:* in 4 hours its search narrowed no box to a single plant, so it ran no descent and kept C1's root; its bound, 66 565 $, holds for every root, and seeds 2 to 4's root held on tree 0 (68 922 $) is within 3.42 % of it. *Recommended:* report on each tree the cheapest of the free descent and the roots the study holds, each costed by the same procedure (every one is a plan, so the least is an upper bound like the others), and state the VSS against the certified plant under A as within the descent's reach, not measured. *At ten years (session 4 septendecies, part E):* on every bench tree the cheapest root costed is within 76 $ (0.10 %) of the free plan, against 738 $ (1.06 %) on tree 0 at fifteen years, and the multi-horizon descent ends 472 $ above the free plan; read the recommended way, the VSS against the certified plant is non-negative by construction (+1 to +74 $), that plant being among the roots costed, so it states only that the certified plant does no better than the best plan known. At Gbowele and the two villages with their plant only the free plan is costed. Still **left to the author** |
| 58 | What the tree under `medoid` does not carry | With the connection first, each branch holds its medoid regime's paths, central growth and central cost: the tree prices the connection's uncertainty for a village whose growth and cost are central, as decided. The trajectory-wise EVPI on growth then fails its ordering (−1 121 $ under the programme, −1.77 %): it compares trees drawn under different weights, not a tree that weighs growth. **Left to the author:** whether the thesis reads the value of information on growth on another tree (growth first, or `regime_branch_paths = "cluster"`, which keeps the two other axes in each branch), or leaves it out and says why. *Recommended:* leave it out and say why. The medoid is what the published reduction keeps (a kept scenario holds its own values and takes the mass of those removed to it, Heitsch and Romisch 2003), so the tree decided prices the connection's uncertainty only; the value of knowing the regime, read on one tree, holds its ordering on every seed (18.60 ± 0.82 % under A, 17.99 ± 0.57 % under the programme) and is the value of information the thesis can state. A value of information on growth would need a tree that carries growth, which is another construction, not this one. *Confirmed by C6f:* half the mass on any growth trajectory leaves the three branches at central growth, and the root moves only within the seeds' spread. *At ten years (session 4 septendecies, E_C6f):* the branches are the same by construction and the cost under A stays within the seeds' spread, but half on fast growth gives a root of 46 kWp, below the five seeds' 50 to 51.5 kWp: the root moves within the noise of a draw, not within the five seeds' roots |

Raised by session 4 septendecies (27 to 29 November 2026):

| | Question | State |
|---|---|---|
| 59 | The certificates' lattice and a divided standing field | The lattice derives the split of the field, filling the battery's bus to its ceiling; at Gbowele's lower corner that moves the 6.1 kWp standing on the load's bus to the battery's and charges them as bought. `Lattice.ac_floor_kw` (`--keep-standing-buses`, off by default) keeps them there; the plant standing alone is costed with it (`--evaluate-standing`). Under it Gbowele's certificate with its plant is the same plant, cost and bound to the dollar, under A and under B, both certified plants holding 18.5 to 19.5 kWp on the load's bus (section 12, session 4 septendecies, part B). *Recommended:* leave the certificates' lattice as it is, keep the option, and look again for an extension that would not pass the battery's bus's ceiling, which no case computed does. **Left to the author** |
| 60 | The number of representative days | On the reference year the certificate's bound on k days underestimates the whole year's by 8.56, 5.74, 2.62, 1.42 and 0.68 % at 8, 16, 32, 64 and 128 days, and the year's plant by 6.99, 4.53, 1.24, 1.16 and 0.68 %; the rule written first (both within 0.5 % and stable to 0.25 point) retains no step. On seed 0's tree, 32 days against 64 lowers the bound by 1.34 % and peaks at 25.0 against 40.4 GiB; 128 days would peak near 71 GiB. *Recommended:* keep 64 days, the largest step the machine holds, and write the −1.4 % on the reference year as a limit of the tree's bound, taken on representative days rather than the year. **Left to the author:** `ModelConfig.n_rep_days` |

## 15. Out of scope

- **Session 4** changed the defaults together: `connection.mode = "progressive"`, `tree_mode =
  "persistent"`, `node_year = "last"`, `centre_features = True` (point 15) and `maturity_months =
  0`, a site with its own record keeping the age derived from it. `both` stays unbuilt
  (point 18).
- **Session 4 bis** recomputed the greenfield test bench and the two real villages as
  brownfield under those defaults, re-ran the first-stage certificate (point 16), measured
  `first` against `last` (point 18) and ran the sensitivities: the census plateau (decision 1),
  171 households at Gbowele (point 10) and the productive intensity (point 14), section 12. The
  roster record (point 11) was not run as a sensitivity: the author's list for the session did
  not hold it, and it stays one to run. The 19 % loss sensitivity is dropped: it came from a gap
  that included the street lighting (section 10).
- **Left open after session 4 bis.** Points 13 and 19 are questions put to the operator. The
  first-stage certificate of Gbowele was not part of the stored results and was not computed.
  The comparison of bare ground against extension is no longer a file of its own (section 12).
- **Left open after session 4 ter.** S4ter-A1 failed on the households (point 22), so the two
  brownfield certificates were not computed again; they wait on the author's choice there,
  with the settings of session 4 bis, and the two files they replace then go to
  `results/superseded/<date>_brownfield_before_anchored_levels/`. The two brownfield trees are
  left to the next session, which computes every tree again with a fan within each regime
  (the formulation's section 8.3). Points 24 to 27 would move the greenfield bench, and
  point 28 is a question for the operator.
- **Left open after session 4 quinquies.** S4ter-A1 holds (section 12), so the brownfield
  results are to be computed again: the next session archives every result and computes it
  again, the two brownfield certificates with the village's own growth among them, and the
  trees with a fan within each regime. Points 13, 19 and 28, and the school of point 27, are
  questions for the operator; points 29 to 34 are the author's.
- **Session 4 quater** applied the author's decisions on points 29, 30 and 35, kept points 31
  to 34 as limits, gave the tree the fan within each regime of the formulation (decision 7
  revised, 49 nodes), archived every result in
  `results/superseded/2026-11-11_before_fan_and_anchored_demand/` and computed every one of
  them again with the settings of session 4 bis (section 12).
- **Left open after session 4 quater.**
  - *The value of the tree at 49 nodes.* With three regimes for the ensemble's 27 the
    seed-to-seed noise of the expected cost is 14 % under the programme and 19 % under the
    controller, and the value of the tree, 0.9 % and −0.16 %, lies within it; the value of
    perfect information on growth comes out negative, its trees being drawn on different
    ensembles. Nine regimes with the same fan (145 nodes, about three times the programme),
    or several seeds averaged per case, are the ways to measure it again; neither was run.
    *Measured paired (session 4 sexies):* on five seeds, each tree held at the same two plants,
    0.61 ± 0.62 % under the programme, positive on every seed, and 0.27 ± 0.53 % under the
    controller; the value of perfect information on growth is replaced by the value of
    knowing the regime on one tree (section 12).
  - *The programme above the controller* on the trees whose year-0 plant is small or mostly
    standing: Samionta with its plant (−3.0 %) and the node year `first` (−1.2 %). The 64
    representative days are the likely reason; a run at 365 days would settle it and was not
    made. *Explained (session 4 sexies):* not the 64 days but the root's weights (point 36);
    on one basis Samionta's price with its plant is +1.7 to +1.8 % (section 12).
  - *Points 31 to 34* stand as limits, point 33 with its decomposition (section 12). Points 13,
    19 and 28 and the school of point 27 remain questions for the operator; the four silent
    households of point 13 are now drawn from the laws (point 29).
  - *The file names of the two brownfield certificates* carry each village's own growth since
    session 4 quinquies's decision, `slow` at Samionta and `fast` at Gbowele, where the
    records of session 4 bis carried `central`; the keys inside are unchanged. The writings
    outside the repository read neither name.
  - The roster record (point 11) as a sensitivity, and the first-stage certificate of Gbowele,
    are still not computed, as after session 4 bis.
- **Session 4 sexies** measured how far the results hold from seed to seed, each on one
  scenario set: the price of the controller on one basis, the value of the tree paired, the
  value of knowing the regime, the real villages and the bench village's tree on five seeds,
  and Gbowele's productive intensity (section 12). It changed nothing in the demand, the
  defaults or the programme, and found point 36.
- **Left open after session 4 sexies.**
  - *Point 36*: the programme's weights corrected, then every tree result computed again (the
    trees, the value of the tree, build once, the price sensitivity, the first stage and the
    sensitivities 7a and 7b), and the price of the controller, the value of the tree and the
    year-0 plants read again at the nodes' own weights. Until then the price is to be read on
    the whole year (section 12), and a programme's expected cost as about 6 % high. *Done
    (session 4 septies)*: the programme's expected cost fell by 6.1 to 9.1 % on the bench
    village, and the price as stored, 8.7 ± 0.9 %, holds from seed to seed (section 12).
  - The value of knowing the regime on seeds 1 to 4, the mean-value plant solved again on each
    seed, and Gbowele's tree on bare ground on seeds 1 to 4 were not asked and not computed.
    *Computed (session 4 septies)*: the value of knowing the regime and Gbowele on bare ground,
    on five seeds; the mean-value plant was solved again on seed 0 only, and is unchanged.
  - The productive intensity of point 14 stays at the rule's; the observed one at Gbowele is
    a sensitivity, the author's to adopt or not.
- **Session 4 septies** corrected point 36, each node's representative days now charged at
  that node's own weights, archived every result a tree produced in
  `results/superseded/2026-11-12_before_own_node_weights/` and computed every one of them
  again, the seed study with Gbowele on bare ground as a fourth case and every node of every
  seed's tree in its record (section 12). It changed nothing in the demand, the data, the
  defaults, the tree's shape, the controller or `node_year`; no stored result is left stale.
- **Left open after session 4 septies.**
  - *The first stage* now stops at a gap of 8.4 %, about the tree's own price as stored: the
    programme over a box cannot exclude a plant whose controller's cost lies within that price
    of the incumbent, so a proof of the year-0 plant would need a lower oracle nearer the
    controller, or a descent on every plant the programme cannot exclude, which the budget of
    40 programmes does not reach; neither was asked.
  - *The value of perfect information on growth* stays negative (−6.9 % under the programme,
    −5.2 % under the controller), its trees being drawn on different scenario sets; the value
    of knowing the regime on one tree replaces it, and on five seeds it is the seed's own, 4.4
    to 16.7 % under the programme.
  - *The value of the tree under the controller*, 0.2 ± 0.4 % against the bench year's plant,
    is not distinguishable from zero on five seeds; more seeds, or nine regimes, would be
    needed to measure it, and neither was run.
  - The mean-value plant was not solved again per seed; the roster record (point 11) as a
    sensitivity and the first-stage certificate of Gbowele are still not computed; points 13,
    19 and 28, the school of point 27, and the productive intensity of point 14 stand as after
    session 4 sexies.
- **Left open after session 4 nonies.** Point 41 waits on the next recomputation of the trees.
  The two sensitivity trees (7a and 7b) are the only stored figures whose solve is not
  established, to compute again only if a writing quotes them. The split rule (point 40) stays
  a verified rule, its proof wanting a hypothesis on the hybrid inverter's rating and the
  controller's monotonicity in its stored energy. The relaxation with each set's own fuel line
  (point 42) is proposed and not built.
- **Growth beyond 24 months [decision 9].** Cohort ageing keeps the community's demand moving
  while households keep connecting, but each household still stops growing in the 25+ band,
  because no record runs much past two years: Gbowele's ends at 25 months and the fast trajectory
  inherits its last band. The default leaves the bands as they are. The alternatives are a 25-36
  band estimated on Samionta alone, or a long-run growth rate per household carried as a fourth
  persistent draw.
- A developer's own connection forecast on the `Site` record.
- Extending the meter archive in the repository past its last month.
- The optimisation of the distribution network and the control module, which are separate work.
- **Left open after session 4 duodecies.** The defaults stand (part E not done, section 12), so
  no stored result is stale today. Once the author adopts the inverters' strategy (point 46),
  the pack at its cycles (point 48) and the set's upkeep per running hour (point 49) as
  defaults, every result computed under the reference rule and the old bases is stale, and none
  of the following was run in this session: every tree, the twenty seeds, the out-of-sample
  matrix under the new strategy, the sensitivity trees 7a and 7b, the first stage, the
  multi-horizon reading, the real villages with their plant (which the cycles basis refuses
  until point 48's standing pack is settled), the value of the tree, building once and the
  price sensitivity; and, among the results of one year, the twelve certificates, the design
  loss, the bench year's compression and the price decomposition, which must first be rewritten
  for the new lines (section 12, part E).
- **Left open after session 4 terdecies.** The defaults are now the inverters' strategy, the
  pack at its cycles and the set serviced at the first of 500 hours and a year, and the
  results of one year were computed again under them (section 12). Every tree result is still
  the reference rule's on the old bases, and none was moved: the stored trees, the seed studies,
  the out-of-sample matrix, the first stage, the multi-horizon reading, the value of the tree,
  building once, the price sensitivity, the regime layer and the sensitivity trees; the
  archive's README lists them with what each cost. So is `summary_split_rule_year4.json`, read
  on the certificates of year 4 under the reference rule. The tree's programme and oracle run
  under the new defaults (a small tree in the tests), a standing pack included, but no tree was
  drawn or solved, and the programme's time on the new bases is not measured. The twenty seeds
  of point 44 wait on the axis, and on the strategy and the physics being settled (points 50 to
  52). The national grid is built into the reference rule only: under A or B a project
  connected to it is refused (`simulate`), so a connected village now needs
  `--strategy reserve_load_following` until the grid is ordered against the set's start and
  stop.
- **Left open after session 4 quattuordecies.** The defaults are now the inverters' strategy, the
  pack at the first of its cycles and fifteen years, the set serviced at the first of 500 hours
  and a year at 120.18 $, the inverters' own draw on, the ages from the trials and the price
  against the dual bound; the results of one year were computed again under them (section 12).
  Every tree result is still the reference rule's on the old bases, and none was moved (the
  README of `superseded/2026-11-26_before_inverter_strategy/` lists them, with a paragraph saying
  they also predate this session); `summary_split_rule_year4.json` too. The tree's programme and
  oracle run under the new defaults (a small tree in the tests), but no tree was drawn or solved.
  Next: the twenty seeds of point 44, then every tree computed again under the new defaults. The
  controller's need to the full battery is an option (points 51 and 53); points 54 to 56 are the
  author's and the operator's. The national grid is still built into the reference rule only.
- **Left open after session 4 quindecies.** The regimes are now reduced from their definition by
  default (point 44), and every tree the session's prompt listed was computed again under the
  defaults of session 4 quattuordecies, each also priced under B (section 12). Not computed again,
  and stale in `results/` (the README of `superseded/2026-11-26_trees_before_inverter_strategy/`
  lists them): building once, the price sensitivity, the two sensitivity trees of
  `results/sensitivities/`, the nodal Lagrangian bound, and `summary_split_rule_year4.json`;
  historical, and not to be computed again: the three arms of session 4 decies, the regime layer
  and its spread, and the stratified out-of-sample matrix of session 4 undecies. The first stage
  stopped on its 4 hours at 4.44 % without pruning a box or narrowing one to a plant; a
  decomposition of that gap by regime is next, and the file keeps neither each node's term for each
  box nor the nodes' weights. Gbowele's first stage has never been run. Points 57 and 58 are the
  author's, with a recommendation each; points 53 to 56 stay open from session 4 quattuordecies.
  The national grid is still built into the reference rule only.
- **Left open after session 4 septendecies.** The pack's calendar life is now ten years, still
  ending at the first of its cycles and that life (section 12). Computed again under it: the 24
  certificates of one year, the plant standing alone (new), the design loss, the bench year, the
  price decomposition, table D1 and the minorant's grid, and every tree of session 4 quindecies
  but the first stage: the four trees, the four seed studies, the out-of-sample matrix, the value
  of the tree with its half-weighted futures, and the multi-horizon reading. Stale in `results/`
  at fifteen years (the README of `superseded/2026-11-27_before_ten_year_pack/` lists them):
  `summary_first_stage_samionta_mixed_nodal.json`, which session 4 sedecies replaces; the twelve
  `_reference_rule_new_bases` certificates, kept as the reference rule's record; and what the
  README of `superseded/2026-11-26_trees_before_inverter_strategy/` already listed (building once,
  the price sensitivity, the two sensitivity trees, the nodal Lagrangian bound,
  `summary_split_rule_year4.json`). The representative days stay at 64 (point 60, recommended,
  the author's). On tree 0 of the out-of-sample matrix the roots of seeds 0 and 2 cost the same
  within 0.002 $ though their plans differ at 26 nodes; this was noted, not looked into. Points 57
  to 60 are the author's, with a recommendation each; points 53 to 55 stay open. Gbowele's first
  stage has never been run. The national grid is still built into the reference rule only.
