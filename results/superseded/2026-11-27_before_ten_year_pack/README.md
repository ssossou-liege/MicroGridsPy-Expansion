# The results of 2026-11-27, before the pack's calendar life of ten years

Copied here on 27 November 2026, in session 4 septendecies, before any of them was computed
again, and checked byte for byte against the originals (`results/logs_4septendecies/archive.sh`).
The certificates of one year were then removed from `results/`, since `certify` refuses to write
over a certificate stored with another calendar life; every other file is written over under its
own name when it is computed again, or emptied first and filled again (the seed summaries, the
out-of-sample matrix, the value of the tree).

| Files | What they hold | Computed in |
|---|---|---|
| `summary_certification_*_m48_voll1_c{low,central,high}.json`, `..._voll0.5_ccentral.json`, `..._voll3_ccentral.json`, `..._samionta_{fast,slow}_..._ccentral.json` | the ten certificates of one year of the bench villages, under the inverters' strategy (A) | session 4 quattuordecies |
| `summary_certification_samionta_slow_mixed_m79_..._brownfield.json`, `summary_certification_gbowele_fast_mixed_m67_..._brownfield.json` | the two villages with their plant, under A | session 4 quattuordecies |
| the same twelve with `_strategy_B_late_persistence` | the same, under the controller (B: full power, late start, persistence) | session 4 quattuordecies |
| `summary_design_loss_samionta.json`, `summary_price_decomposition_year4.json`, `summary_strategies_samionta_year4.json`, `summary_strategy_minorant_samionta_year4.json` | the other results of one year read on the reference certificate: the perfect pilot's design loss, the decomposition of the price, table D1 and the minorant's grid | session 4 quattuordecies |
| `summary_tree_samionta.json`, `summary_tree_gbowele.json`, `summary_tree_samionta_brownfield.json`, `summary_tree_gbowele_brownfield.json` | one tree of each case, seed 0 | session 4 quindecies |
| `summary_seeds_samionta.json`, `summary_seeds_gbowele.json`, `summary_seeds_samionta_brownfield.json`, `summary_seeds_gbowele_brownfield.json` | five seeds of each case (and, in the first, the `bench_year` block of session 4 quattuordecies) | session 4 quindecies |
| `summary_out_of_sample_samionta_definition_connection_first.json` | the out-of-sample matrix under the reduction from the definition | session 4 quindecies |
| `summary_value_of_tree_samionta.json`, `value_of_tree_samionta.png` | the value of the tree | session 4 quindecies |
| `summary_multi_horizon_samionta_seed0.json` | the multi-horizon reading | session 4 quindecies |

**Why.** Every file here was computed with the pack replaced at the first of its cycles and a
calendar life of fifteen years (author, 26 November 2026). On 27 November 2026 the author
brought the calendar life to ten years, the first of the cycles and the calendar still ending
the pack: home batteries of lithium iron phosphate followed in the field lose on average 2.2
percentage points of their capacity a year (Figgener et al. 2024, p. 1441), so 80 % of it after
about nine years. Everything else is the defaults of session 4 quindecies.

**What replaces them.** The files of the same name in `results/`, computed again in session 4
septendecies under the defaults of that session (section 12 of
`docs/design/progressive_connection_and_persistence.md`). A file the session's chain did not
reach stays here only, and the session's report says so.

**What stays in `results/`, stale, at fifteen years.** Not computed again in session 4
septendecies, and not to be cited as a result at ten years:

- `summary_first_stage_samionta_mixed_nodal.json`, the first stage under the nodal bound (session
  4 quindecies, C6d), which session 4 sedecies replaces;
- the twelve certificates `_reference_rule_new_bases` (the reference rule on the bases of session
  4 quattuordecies), kept as the reference rule's record;
- the results already listed as stale by the README of
  `superseded/2026-11-26_trees_before_inverter_strategy/`: building once, the price sensitivity,
  the two sensitivity trees of `results/sensitivities/`, the nodal Lagrangian bound and
  `summary_split_rule_year4.json`.

**Rebuilding them.** A certificate of one year is rebuilt by its command of session 4
quattuordecies with `--battery-calendar-years 15` added. `run` takes a project file
(`--project`) in which `battery.lifetime_years` is 15. The seed studies, the value of the tree
and the multi-horizon reading read the shipped defaults, so they are rebuilt with
`BatterySpec.lifetime_years` set back to 15 in `settings.py`.
