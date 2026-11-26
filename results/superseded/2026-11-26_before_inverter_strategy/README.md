# The results of one year under the reference rule and the old bases, before the inverters' strategy

Set aside on 26 November 2026, in session 4 terdecies, when the author's decisions of
25 November 2026 (points 46 to 49 of the design document) became the defaults.

| File | What it held |
|---|---|
| `summary_certification_samionta_central_mixed_m48_voll1_c{low,central,high}.json` | the three certificates of year 4 at Samionta |
| `summary_certification_gbowele_central_mixed_m48_voll1_c{low,central,high}.json` | the three at Gbowele |
| `summary_certification_samionta_central_mixed_m48_voll{0.5,3}_ccentral.json` | the bench year at a value of lost load of 0.5 and 3 $/kWh |
| `summary_certification_samionta_{fast,slow}_mixed_m48_voll1_ccentral.json` | the bench year under fast and slow growth |
| `summary_certification_samionta_slow_mixed_m79_voll1_ccentral_brownfield.json` | Samionta's year 4 with its plant |
| `summary_certification_gbowele_fast_mixed_m67_voll1_ccentral_brownfield.json` | Gbowele's year 4 with its plant |
| `summary_design_loss_samionta.json` | the design loss of the perfect pilot on the bench year |
| `summary_seeds_samionta_bench_year.json` | the `bench_year` block of `results/summary_seeds_samionta.json` (the bench year's compression to 64 days); the file itself stays in `results/` with its trees |
| `summary_price_decomposition_year4.json` | the price of the six certificates of year 4, term by term |
| `summary_strategies_samionta_year4.json` | session 4 duodecies' table D1: every strategy at the reference plant, the controller without the peak in its need and without a least run |
| `summary_strategy_minorant_samionta_year4.json` | session 4 duodecies' minorant grid, the same controller |
| `summary_certification_samionta_central_mixed_m48_voll1_ccentral_strategy_B_late_{perfect,persistence}.json` | session 4 duodecies' two certificates of the reference case under that controller |

**Why.** Every certificate here was computed under the reference rule (`reserve_load_following`:
the set follows the load under a reserve read off the year itself until the next surplus), the
pack replaced at the shorter of its calendar life and its cycles, and the set's upkeep at 8 % of
its capital a year. The author decided on 25 November 2026 that the thesis's reference strategy
is what the inverters installed at Samionta do on the operator's settings (the set started at
10 % of the state of charge and stopped at 20 %, charging the battery at 6.6 kW), that the pack
is replaced at its cycles, and that the set's upkeep is charged by its running hours; the
maker's manual then gave the year beside the hours, so the set is serviced at the first of
500 running hours and a year (106.60 $ a service). The controller with a forecast (B) gained the
peak in its need and a least run of half an hour, which makes session 4 duodecies' controller
files stale too. Two other things move the villages with their plant: a pack already standing is
now charged on what remains of its throughput.

**What replaces them.** The files of the same names in `results/`, computed again by the same
commands under the new defaults (`results/logs_4terdecies/part_g.sh`); the table D1 and the
minorant grid at the same plant as before (this archive's reference certificate), the
controller completed. Beside them, new: the twelve certificates under the controller (B late,
persistence) under `_strategy_B_late_persistence`, and under the reference rule on the new
bases under `_reference_rule_new_bases`, the step that separates the strategy's share of the
change in price from the bases'.

**To read them again.** `certify --strategy reserve_load_following --battery-replacement
calendar_or_cycles --generator-maintenance capital` rebuilds the old strategy and bases and gives
these numbers back (each file states its commit); `price_decomposition`, `design_loss` and
`strategy_study` rebuild a stored certificate under the strategy and bases it records
(`certify.apply_strategy_record`), and a file without a record under these.

**The prices, before and after** (`price_rel_pct`). Before: the reference rule on the old bases
(the files here). After: the inverters' strategy on the new bases (the files of the same names in
`results/`). Between: the reference rule on the new bases (`_reference_rule_new_bases`). The
relaxation does not depend on the strategy, so the bases' share of the change is the middle
price less the price before, the strategy's the price after less the middle one; the two add up
to the change, in points of price.

| Certificate | Before: plant | Before: cost, price | Reference rule, new bases | After (A): plant | After: cost, price | Bases | Strategy |
|---|---|---|---|---|---|---|---|
| Samionta, year 4, low connection | 16.25 + 12.25 kWc, 60 kWh, 12.5 kW, 8 kW | 2 700 $/yr, 5.40 % | 4.44 % | 19.5 + 10 kWc, 60 kWh, 15 kW, 8 kW | 2 595 $/yr, 4.76 % | -0.96 | +0.32 |
| Samionta, year 4, central connection | 29.25 + 21.25 kWc, 125 kWh, 22.5 kW, 8 kW | 4 691 $/yr, 4.16 % | 3.19 % | 29.25 + 19.75 kWc, 130 kWh, 22.5 kW, 12 kW | 4 547 $/yr, 5.35 % | -0.97 | +2.16 |
| Samionta, year 4, high connection | 42.25 + 31.75 kWc, 185 kWh, 32.5 kW, 8 kW | 6 808 $/yr, 3.72 % | 2.79 % | 42.25 + 32.25 kWc, 205 kWh, 32.5 kW, 12 kW | 6 639 $/yr, 5.78 % | -0.92 | +2.99 |
| Gbowele, year 4, low connection | 13 + 5.5 kWc, 45 kWh, 10 kW, 8 kW | 1 887 $/yr, 6.44 % | 5.12 % | 13 + 4 kWc, 45 kWh, 10 kW, 8 kW | 1 787 $/yr, 4.91 % | -1.32 | -0.22 |
| Gbowele, year 4, central connection | 19.5 + 11.5 kWc, 85 kWh, 15 kW, 8 kW | 3 139 $/yr, 4.70 % | 3.78 % | 19.5 + 12 kWc, 90 kWh, 15 kW, 8 kW | 3 038 $/yr, 5.90 % | -0.91 | +2.11 |
| Gbowele, year 4, high connection | 32.5 + 24 kWc, 130 kWh, 25 kW, 8 kW | 5 035 $/yr, 4.22 % | 3.26 % | 32.5 + 24.5 kWc, 140 kWh, 25 kW, 12 kW | 4 877 $/yr, 5.33 % | -0.96 | +2.07 |
| Samionta, value of lost load 0.5 $/kWh | 29.25 + 21.25 kWc, 125 kWh, 22.5 kW, 8 kW | 4 678 $/yr, 3.86 % | 2.88 % | 29.25 + 19.75 kWc, 130 kWh, 22.5 kW, 12 kW | 4 543 $/yr, 5.25 % | -0.98 | +2.37 |
| Samionta, value of lost load 3 $/kWh | 29.25 + 21.25 kWc, 125 kWh, 22.5 kW, 8 kW | 4 745 $/yr, 5.34 % | 3.84 % | 29.25 + 19.75 kWc, 130 kWh, 22.5 kW, 12 kW | 4 563 $/yr, 5.73 % | -1.50 | +1.89 |
| Samionta, fast growth | 35.75 + 25.75 kWc, 145 kWh, 27.5 kW, 8 kW | 5 408 $/yr, 3.36 % | 2.55 % | 35.75 + 25.75 kWc, 150 kWh, 27.5 kW, 12 kW | 5 304 $/yr, 5.02 % | -0.81 | +2.47 |
| Samionta, slow growth | 22.75 + 15.75 kWc, 100 kWh, 17.5 kW, 8 kW | 3 758 $/yr, 4.83 % | 3.81 % | 22.75 + 17.25 kWc, 105 kWh, 17.5 kW, 8 kW | 3 595 $/yr, 5.49 % | -1.03 | +1.69 |
| Samionta with its plant | 28 + 0 kWc, 95 kWh, 47.5 kW, 16 kW | 2 221 $/yr, 2.15 % | 3.15 % | 31.5 + 0 kWc, 95 kWh, 47.5 kW, 16 kW | 1 787 $/yr, 4.15 % | +1.00 | +1.00 |
| Gbowele with its plant | 42.25 + 10.75 kWc, 145 kWh, 32.5 kW, 16 kW | 4 276 $/yr, 5.45 % | 4.31 % | 32.5 + 19.5 kWc, 155 kWh, 25 kW, 16 kW | 3 977 $/yr, 7.65 % | -1.14 | +3.34 |

On bare ground the bases take about a point off every price, and the inverters' strategy adds 1.7
to 3.3 points wherever the village is past its low connection. Samionta with its plant moves the
other way on the bases: its relaxation charges the standing pack as a new one (a minorant whose
validity is evident, the exact annuity not being convex), and its optimum falls from 2 174 to
1 716 $/yr. Under the controller (B late, persistence) the same twelve prices are 1.20 to 3.07 %
(`_strategy_B_late_persistence`), the controller being worth 26 to 265 $/yr.

**The design loss** (bench year, Samionta, central): under A the perfect pilot's plant, 29 + 21 kWp,
120 kWh and an 8 kW set, costs 167.55 $/yr (3.69 %) above the certified plant, against 61.13 $/yr
(1.30 %) before; after the descent 3.26 $/yr (0.07 %), as before, at 29 + 20 kWp, 130 kWh and a
12 kW set. **The bench year's compression**: −3.05 $/yr (−0.07 %) at the certified plant, against
−10.15 $/yr (−0.22 %) before; −0.36 % at the lattice's optimum, against −0.69 %.

## The tree results, left in `results/` and stale

Not moved, as session 4 terdecies asked: each was computed under the reference rule, the pack at
the shorter of its two lives and the set's upkeep on its capital (most of them also on the
catalogue's fuel line, as the design document's section 12 records). None is the defaults' any
longer. The times below are those each summary records, summed over its parts, on the code it
was computed with; on the new defaults the tree's programme carries one more family of cuts per
node (the pack's wear) and one more variable per node (the service's floor), and its time there
has not been measured. A tree on each set's own line took about 65 minutes and up to 47 GB, one
at a time (session 4 decies).

| File | What it holds | Recorded time |
|---|---|---|
| `summary_tree_samionta.json`, `summary_tree_gbowele.json` | the bench village's trees | not recorded |
| `summary_tree_samionta_brownfield.json`, `summary_tree_gbowele_brownfield.json` | the two villages with their plant | not recorded |
| `summary_seeds_samionta.json` (its trees; its `bench_year` block was computed again), `summary_seeds_gbowele.json` | five seeds of each | 5.2 h and 3.1 h |
| `summary_seeds_samionta_brownfield.json`, `summary_seeds_gbowele_brownfield.json` | five seeds with the plant standing | 0.7 h and 1.3 h |
| `summary_seeds_samionta_own_fuel_line.json`, `..._stratified.json`, `..._stratified_without_climate.json` | the three arms of session 4 decies on the own lines | 11.1 h, 4.2 h and 15.6 h |
| `summary_out_of_sample_samionta_stratified.json` | 30 cells, six roots on five trees | 7.1 h |
| `summary_first_stage_samionta_mixed_nodal.json` | the first stage under the nodal bound | 0.1 h (a budget in time, alone on the machine) |
| `summary_multi_horizon_samionta_seed0.json` | the multi-horizon reading | 0.3 h |
| `summary_value_of_tree_samionta.json` | the value of the tree | 1.5 h |
| `summary_build_once_samionta.json`, `summary_build_once_gbowele.json` | building once | 0.1 h each |
| `summary_price_sensitivity_samionta.json`, `summary_price_sensitivity_gbowele.json` | the price sensitivity | 0.4 h each |
| `summary_regime_layer_samionta.json`, `summary_regime_layer_spread_samionta.json`, `..._without_climate.json` | the regime layer and its spread | 1.0 h, 5.0 h and 8.8 h |
| `summary_nodal_lagrangian_samionta.json` | the nodal Lagrangian bound | seconds |
| `results/sensitivities/` | the sensitivity trees (7a, 7b and the others of session 4 bis) | see its README |

One result of one year stays too: `summary_split_rule_year4.json`, the split rule read on the six
certificates of year 4 under the reference rule (279 s); it was not asked for again.

Computing all of them again would take about 65 hours of machine time at the recorded rates,
one tree at a time, before the programme's time on the new bases is known. The twenty seeds of
point 44 wait on its axis and on points 50 to 52 of the design document.

**Also before session 4 quattuordecies (added on 26 November 2026).** Every tree result listed
above also predates the changes of session 4 quattuordecies: the pack replaced at the first of
its cycles and fifteen years, the inverters' own consumption on (0.00656 kW per kW, Gbowele's
standing Quattro at 0.0075), the ages of the standing plants counted from their trials and the
years their logs do not cover at the logs' rate, a service of the set at 120.18 $, and the
price of the tree measured against the programme's dual bound rather than its best plan. The
results of one year computed in session 4 terdecies are themselves archived in
`results/superseded/2026-11-26_before_calendar_ceiling/`.
