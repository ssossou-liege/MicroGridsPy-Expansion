# Superseded certificates

These six certificates are kept for one reason and should be read for one reason: they
record the comparison between the two pure coupling architectures, and nothing else in the
repository does.

| instance | winner | runner-up | margin |
|---|---|---|---|
| Gbowele, central | direct | alternating | 1 096 $/yr |
| Samionta, slow | direct | alternating | 969 $/yr |
| Samionta, central (VOLL 0.5 / 1 / 3) | direct | alternating | 1 640 / 1 638 / 1 632 $/yr |
| Samionta, fast | direct | alternating | 2 210 $/yr |

**Their costs are wrong.** They were produced on 31 August 2026 and predate three
corrections that landed afterwards:

- the storage double charge, which recovered the pack's capital over its calendar life
  *and* charged its throughput at the cycle-life price. Removing it lowered the levelised
  cost by fifteen to sixteen per cent;
- the cost boundary, which stopped at the plant and left out the low-voltage network, the
  connections, the civil works and the development — about half the capital of a mini-grid;
- the operating quantities, which were reported in writing and archived nowhere.

You can tell them apart from the current certificates without opening them: a corrected one
carries `battery_life_years`, `infrastructure_usd`, `collection_rate` and the operating
record (`generator_hours`, `solar_penetration_pct`, `equivalent_full_cycles_per_year`,
`storage_throughput_kwh`, `inverter_peak_fraction`). These carry none of them.

**They cannot be regenerated.** The tool settled on the divided array, so
`settings.coupling.architectures()` returns `("mixed",)` and there is no command-line
switch to ask for another. A certificate under direct coupling would need that setting
changed and the run repeated — which is worth doing if the architecture comparison is ever
to be restated on the corrected pricing, and is the only way these figures become citable
again.

Until then: the margins above are the finding; the costs beside them are not.

## The nine records of 2026-11-03, set aside before the demand was recalibrated

`2026-11-03_before_recalibration/` holds the six certificates, the two tree summaries and
the value-of-the-tree study as they stood when the meter archive was extended from 1 June
to 1 November 2026 and the whole calibration chain was re-run on it. They were in the
working tree and uncommitted, so they existed nowhere else; the recalibration overwrites
the files they were written to. The study's figure is beside it, uncommitted as every
figure in this repository is, so that the record it was drawn from is not alone.

They are kept because they are the last state computed on the shorter record, and a reader
comparing the certificates before and after wants both halves of that comparison. They are
not citable on their own: they predate the extended archive, they predate the correction
that attached each measured hourly shape to the archetype whose appliances it belongs to,
and the trees among them predate the landed equipment prices.

## The two one-off studies of September 2026

`2026-09_one_off_studies/` holds the first-stage certification of 28 September and the
descent study of 29 September. Both were computed at commit 424a09b by calculations run
once, by hand, and both were written into `results/` where every other file is produced by
a command.

They are set aside for two reasons. They predate the recalibration of 3 November 2026 and
the landed equipment prices of 4 November, so their costs describe a plant priced and a
demand measured differently: the plan they cost at 167 381 $ is the same object the current
record costs at 87 556 $, which is not a correction of five per cent but a different study.
And the figure the first one is cited for -- a bound of 159 009 $ against a descent at
167 381 $, a gap of five per cent -- can now be produced again:
`python -m microgrid_expansion.exact.first_stage` runs that search and writes
`summary_first_stage_<site>_<architecture>.json`, which is where the citable version of it
belongs.

The descent study has no command, and it does not need one: its two halves are expressible
with the parameters `certify_tree` already takes. The neighbourhood variants are its
`scales` and `max_rounds`; the restarts are the `plans` argument itself, called with the
programme's plan scaled up in storage or in array. What was done once in a script can be
done again in a script, and the finding it reached -- that enlarging the neighbourhood
changes nothing and restarting from a larger plant finds 166 165 $ -- is the part worth
carrying forward. Its figures are not citable on the current prices.

## The twenty-two records of 2026-11-07, set aside before progressive connection

`2026-11-07_before_progressive_connection/` holds every result `results/` carried when the
defaults were switched to progressive connection and the persistent tree (commit c710e03):
the six single-year certificates, the bare-ground-against-extension comparison of the two
villages, the two trees, the first-stage certificate, the value of the tree, the two
build-once studies and the two price sensitivities, with the seven figures that stood
beside them. The summaries were computed at commits 9a05453, d526ae9 and 61638c7, from 4 to
6 November 2026, and the comparison was written by hand at ca6ee85; the figures, untracked
as every figure in this repository is, are kept with the records they were drawn from.

They are superseded by six changes, each of which moves the plant:

- **The whole census at year 0.** Every household of the census, 231 at Samionta and 159 at
  Gbowele, was connected from the plan's first month, all of them twelve months old
  (`maturity_months = 12`), and the demand was stationary from the fifth year. The two
  villages connected a fifth and three fifths of theirs in two and a half years. Under
  progressive connection the households join on a logistic curve bracketed by the two
  villages, in monthly cohorts that each age on their own clock, and a village with a plant
  starts from its own record.
- **The fan tree.** The scenario tree nested the stage medoids as a fan, so a path of the
  tree did not keep its growth trajectory or its cost future: no path of the stored trees
  holds one regime from year 5 to year 20. The persistent tree branches over regimes and
  holds each along its path.
- **A root that was the first path drawn.** A feature channel that does not vary was divided
  by its rounding spread, which made every distance zero at year 0, where every cost future
  starts from the same prices: the root of every stored tree was path 0 rather than the
  medoid of year 0.
- **A first-stage bound that could prune the optimum.** The costless bound of
  `summary_first_stage_samionta_mixed.json` charged the box's capital at the root's prices
  with the whole tree's weight, more than the programme charges, since every cost future
  of the shipped settings has the prices fall.
- **The meter archive as the roster indexed it.** The calibration rested on the archive
  read by the customer roster's codes. It is now rebuilt from the operator's exports by the
  code that held each meter at each reading, the connection record runs to October 2026,
  and the calibration chain was run again on it.
- **No places of worship.** Neither village declared the two churches metered at each, so
  every plan left them out.

You can tell the records apart without opening them. A current certificate carries a
`connection` block (`mode` `progressive`, the `node_year`, the `plan_year`, the village age
and the households connected) and is named after the age of the year it certifies, `_m48_`
for a new site, with `_ccentral` for its connection trajectory and `_brownfield` for a
village with its plant; these are `_m12_` and carry no such block. A current tree carries
`tree_mode` `persistent`, its `node_year`, its `operating_nodes` and its `distortion`, and
has 9 leaves; these have 24 and none of those fields. The studies built on a tree record
the commit they were computed at and their tree's leaves, 24 here.

The comparison of bare ground against extension has no command and is not regenerated as a
file: its current counterpart is the pair of certificates and the pair of trees of each
village, greenfield and brownfield. Its own premise no longer holds either, since a
village with its record now starts from that record and a new site from the curve, so the
two halves of a pair no longer share a demand.

## The records of 2026-11-11, set aside before the fan and the anchored demand

`2026-11-11_before_fan_and_anchored_demand/` holds every result `results/` carried after
session 4 bis, the sensitivities under its own `sensitivities/`. Its README says why they are
superseded: the tree of those defaults built no fan within a regime, and the demand changed in
sessions 4 ter, 4 quinquies and 4 quater, greenfield and brownfield alike.

## The records of 2026-11-12, set aside before each node's own weights

`2026-11-12_before_own_node_weights/` holds every result `results/` carried that a scenario
tree produced, after session 4 sexies (commit aedf56d): the four trees, the value of the tree,
the two build-once studies, the two price sensitivities, the first-stage certificate of
Samionta, the three seed studies, the trees of the sensitivities 7a and 7b under
`sensitivities/`, and the five figures drawn from them. Its README lists the command that wrote
each and says why they are superseded: the programme charged every node's representative days
at the weights of the root's days (point 36 of section 14 of the design), where each node's are
its own. The single-year certificates, which no tree produced, are not among them and stay in
`results/`.

## The first-stage search of 2026-11-12, set aside before boxes over the whole field

`2026-11-23_before_whole_field_boxes/` holds `summary_first_stage_samionta_mixed.json`, the
first-stage search of session 4 septies. Under the divided array its whole box fixed the
load's bus at zero, so its 58 912 $ bounded only the roots without array on that bus and its
gap on every root was 9.14 %, not the 8.43 % it records (point 37 of section 14 of the
design). Session 4 octies corrected the boxes and left the file; session 4 nonies moved it
here once nothing read it. Its current counterpart is
`results/summary_first_stage_samionta_mixed_nodal.json`.

## The certificates of year 4, set aside before each set burnt on its own line

`2026-11-24_before_own_fuel_lines/` holds the six certificates of year 4 and their decomposition
as session 4 nonies left them, on one fuel line under the whole catalogue. Session 4 decies
recomputed them on each set's own line; the certified plants are unchanged and the prices fall by
1.9 to 2.7 points. Session 4 undecies (25 November 2026) added the six other certificates of
one year, the design loss of the perfect pilot and the bench year's compression (the
`bench_year` block of `summary_seeds_samionta.json`, the file staying in `results/` with its
trees), each computed again in `results/` under its name. Its README gives both sets of prices.
The other results on the catalogue's line (every tree, the first stage) join it as each is
computed again.

## The twenty seeds of 2026-11-23, interrupted at the first

`2026-11-24_interrupted_twenty_seeds/` holds the one seed drawn of twenty before the run was
stopped. Not to be merged: its fuel line and its regime layer are not the next study's.

## The results of one year of 2026-11-26, before the inverters' strategy

`2026-11-26_before_inverter_strategy/` holds the twelve certificates of one year, the design loss,
the bench year's compression and the decomposition of year 4 as the reference rule left them on
the old bases (the pack at the shorter of its two lives, the set's upkeep on its capital), with
session 4 duodecies' table of strategies, minorant grid and two certificates of the controller.
Session 4 terdecies made the inverters' strategy, the pack at its cycles and the set serviced at
the first of 500 hours and a year the defaults, and computed each again under its name. Its README
gives both sets of prices, the strategy's share apart from the bases', and lists the tree results
left in `results/` under the old rule.

## The results of one year of session 4 terdecies, before the calendar ceiling

`2026-11-26_before_calendar_ceiling/` holds the 36 certificates of one year (under the inverters'
strategy, under the controller and under the reference rule), the design loss, the bench year's
block, the decomposition of year 4, table D1 and the minorant grid as session 4 terdecies left them:
the pack at its cycles alone, a service at 106.60 $, no draw of the inverters, the standing plants'
ages from their commercial start, the price against the programme's best solution. Session 4
quattuordecies (26 November 2026) made the pack's fifteen years, the inverters' draw, the ages from
the trials, a service at 120.18 $ and the dual bound the defaults, and computed each again under its
name. Its README gives both sets of prices. (Section added in session 4 quindecies.)

## The tree results of 2026-11-26, before the inverters' strategy and the regimes from their definition

`2026-11-26_trees_before_inverter_strategy/` holds a copy of every tree result as it stood before
session 4 quindecies: the trees, the seed studies, the out-of-sample matrix, the first stage, the
multi-horizon reading, the value of the tree, building once, the price sensitivity, the regime layer
and the nodal bound, with their figures and the two tree summaries of `sensitivities/`. All were
computed under the reference rule and the old bases, their regimes reduced on their own sampled
paths. Session 4 quindecies made point 44 the default (the regimes from their definition, the
connection first, each branch its medoid) and computed the trees again in `results/` under their
names, in a fixed order; those not computed again stay in `results/`, stale. Its README lists them
and says which are historical.

## The results of 2026-11-27, before the pack's calendar life of ten years

`2026-11-27_before_ten_year_pack/` holds a copy of every result session 4 septendecies computes
again: the twelve certificates of one year under the inverters' strategy and the twelve under the
controller, the other results of one year read on the reference certificate (the design loss, the
decomposition of the price, table D1, the minorant's grid), and the tree results of session 4
quindecies but its first stage. All were computed with the pack's calendar life at fifteen years.
The author brought it to ten on 27 November 2026 (Figgener et al. 2024, p. 1441), and session 4
septendecies computed them again in `results/` under their names. The certificates were removed
from `results/` once copied, since `certify` will not write over a certificate stored at another
calendar life. Its README lists what stays in `results/` at fifteen years.
