# The tree results of 2026-11-26, before the inverters' strategy and the regimes reduced from their definition

Copied here on 26 November 2026 at 18:10, in session 4 quindecies, before any of them was
computed again. They were copied, not moved: each file in `results/` is then written over under
its own name when it is computed again, and the ones not computed again stay there, stale, as
listed below.

| File | What it holds | Recorded time |
|---|---|---|
| `summary_tree_samionta.json`, `summary_tree_gbowele.json` | the bench village's trees, seed 0 | not recorded |
| `summary_tree_samionta_brownfield.json`, `summary_tree_gbowele_brownfield.json` | the two villages with their plant | not recorded |
| `summary_seeds_samionta.json`, `summary_seeds_gbowele.json` | five seeds of each | 5.2 h and 3.1 h |
| `summary_seeds_samionta_brownfield.json`, `summary_seeds_gbowele_brownfield.json` | five seeds with the plant standing | 0.7 h and 1.3 h |
| `summary_seeds_samionta_own_fuel_line.json`, `..._stratified.json`, `..._stratified_without_climate.json` | the three arms of session 4 decies on the own lines (Monte-Carlo, stratified, regimes fixed) | 11.1 h, 4.2 h and 15.6 h |
| `summary_out_of_sample_samionta_stratified.json` | 30 cells, six roots on five stratified trees (session 4 undecies) | 7.1 h |
| `summary_first_stage_samionta_mixed_nodal.json` | the first stage under the nodal bound | 0.1 h (a budget in time, alone on the machine) |
| `summary_multi_horizon_samionta_seed0.json` | the multi-horizon reading | 0.3 h |
| `summary_value_of_tree_samionta.json`, `value_of_tree_samionta.png` | the value of the tree | 1.5 h |
| `summary_build_once_samionta.json`, `summary_build_once_gbowele.json`, `build_once_*.png` | building once | 0.1 h each |
| `summary_price_sensitivity_samionta.json`, `summary_price_sensitivity_gbowele.json`, `price_sensitivity_*.png` | the price sensitivity | 0.4 h each |
| `summary_regime_layer_samionta.json`, `summary_regime_layer_spread_samionta.json`, `..._without_climate.json` | the regime layer and its spread | 1.0 h, 5.0 h and 8.8 h |
| `summary_nodal_lagrangian_samionta.json` | the nodal Lagrangian bound | seconds |
| `sensitivities/node_year_first/`, `sensitivities/high_plateau_census/` | the two tree summaries of `results/sensitivities/` (the certificates there are of one year) | see that folder's README |

The recorded times are those each summary records, summed over its parts, on the code it was
computed with (`results/superseded/2026-11-26_before_inverter_strategy/README.md`).

**Why.** Every tree result here was computed:

- under the reference rule (`reserve_load_following`: the set follows the load under a reserve
  read off the year itself until the next surplus), not the inverters' strategy the author made
  the reference on 25 November 2026 (point 46 of the design document);
- on the old bases: the pack at the shorter of its calendar life (16 years) and its cycles, the
  set's upkeep at 8 % of its capital a year, no draw of the inverters themselves, the standing
  plants' ages from their commercial start; most of them also on the fuel line under the whole
  catalogue (before session 4 decies);
- its price read against the programme's best plan rather than its dual bound (session 4
  quattuordecies, part F3);
- its 27 regimes reduced to three on the means of the tree's own sampled paths, so that a seed
  redraws which three regimes the tree keeps (point 44; 16 sets in twenty seeds in session 4
  decies).

The author decided on 26 November 2026 (point 44) that the regimes are reduced from their
definition, the connection first, each branch represented by its medoid, as the published
scenario reduction keeps a subset of the scenarios and gives each one removed to its nearest
(Heitsch and Romisch 2003). Session 4 quindecies made it the default
(`regime_reduction = "definition"`, `regime_axis_weights = (3, 1, 1)`,
`regime_branch_paths = "medoid"`): every tree then holds the low, central and high connection,
each at central growth and cost and at 9/27, on every seed.

**What replaces them.** The files of the same names in `results/`, computed again by the chain of
session 4 quindecies under the defaults of session 4 quattuordecies and point 44, in the order
its prompt fixes: the two bench trees, Samionta's five seeds, the two villages with their plant,
Gbowele's five seeds, then, time allowing, the out-of-sample matrix under the new reduction (under
a name that says so), the value of the tree, the multi-horizon reading, the first stage under the
nodal bound and the seeds of the two villages with their plant. Every tree of the first four steps
is also priced under the controller (B late, persistence), from the same programme and against the
same bound. The report of the session (`results/logs_4quindecies/rapport_4quindecies.md`, kept out
of the repository) says which were computed again.

`summary_seeds_samionta.json` also carries the `bench_year` block, the bench year's compression to
64 days, which session 4 quattuordecies computed again and which is current, not stale. The copy
here holds it as it stood; in `results/` the file was emptied of its stale seeds and tables when
its five seeds were computed again, and its `bench_year` block was kept as it is.

**Not computed again.** The three arms of session 4 decies (Monte-Carlo, stratified, regimes fixed,
about 31 hours) compare constructions of the regime layer that point 44 replaces; they stay in
`results/` as historical records of that comparison, under the old rule and bases. So do the regime
layer and its spread, which describe the sampled reduction, and the out-of-sample matrix of session
4 undecies on the stratified trees.

**To read them again.** `seed_spread tree --regime-reduction sampled` reduces the regimes as these
trees were (a stored summary that names no reduction is read so by `seed_spread.tree_configuration`);
`certify.apply_strategy_record` and the options `--strategy reserve_load_following
--battery-replacement calendar_or_cycles --generator-maintenance capital
--inverter-self-consumption 0` give the old strategy and bases back on bare ground (the lifetime of
16 years apart); `--fuel-line catalogue` gives the catalogue's line back.
