# The results of one year of session 4 terdecies, before the calendar ceiling

Set aside on 26 November 2026, in session 4 quattuordecies, when the author's decisions of the
same day (points 48 to 52 of the design document, section 14) became the defaults.

| File | What it held |
|---|---|
| `summary_certification_samionta_central_mixed_m48_voll1_c{low,central,high}.json` | the three certificates of year 4 at Samionta, under the inverters' strategy (A) |
| `summary_certification_gbowele_central_mixed_m48_voll1_c{low,central,high}.json` | the three at Gbowele |
| `summary_certification_samionta_central_mixed_m48_voll{0.5,3}_ccentral.json` | the bench year at a value of lost load of 0.5 and 3 $/kWh |
| `summary_certification_samionta_{fast,slow}_mixed_m48_voll1_ccentral.json` | the bench year under fast and slow growth |
| `summary_certification_samionta_slow_mixed_m79_voll1_ccentral_brownfield.json` | Samionta's year 4 with its plant |
| `summary_certification_gbowele_fast_mixed_m67_voll1_ccentral_brownfield.json` | Gbowele's year 4 with its plant |
| the same twelve names with `_strategy_B_late_persistence` | the twelve under the controller (B late, persistence) |
| the same twelve names with `_reference_rule_new_bases` | the twelve under the reference rule on session 4 terdecies's bases |
| `summary_certification_samionta_central_mixed_m48_voll1_ccentral_self_consumption.json`, `..._strategy_B_late_persistence_self_consumption.json` | the reference case with the inverters' draw read on Samionta's log (0.00655 kW per kW), under A and B |
| `summary_design_loss_samionta.json` | the design loss of the perfect pilot on the bench year, under A |
| `summary_seeds_samionta_bench_year.json` | the `bench_year` block of `results/summary_seeds_samionta.json` (commit 0752b51); the file itself stays in `results/` with its trees |
| `summary_price_decomposition_year4.json` | the price of the six certificates of year 4 under A, term by term |
| `summary_strategies_samionta_year4.json` | table D1: every strategy at the reference plant of part B1 of session 4 terdecies |
| `summary_strategy_minorant_samionta_year4.json` | the minorant grid at the same plant, eight strategies, two bases |

**Why.** Every file here was computed in session 4 terdecies (commit `a9d26a9`, its result files
stating `0752b51` or uncommitted), on its bases: the pack replaced at its cycles alone, without
a calendar ceiling; the set serviced at the first of 500 hours and a year at 106.60 $ a service,
its parts alone; the inverters' own consumption off (but in the two `_self_consumption`
files); the standing plants' ages counted from their commercial start, and the years their logs
do not cover at the model's cycles; the price of the controller measured against the best
solution of the programme over the lattice. The author decided on 26 November 2026:

- the pack is replaced at the first of its cycles and a calendar life of 15 years (it was 16
  before session 4 terdecies), the cycles alone giving lives judged unrealistic (37.5 years at
  Samionta with its plant);
- the inverters' own consumption is on: 0.00656 kW per kW for the Deye hybrid inverters the model
  buys, read at night on Samionta's log, and Victron's datasheet for Gbowele's three standing
  Quattro 48/10000 (60 W each, 0.18 kW for 24 kW);
- the ages count from the trials (Samionta from June 2023, so its first batches move from 2024
  to 2023; Gbowele from June 2024, unchanged at the year's resolution), and the years a log does
  not cover at the log's own rate;
- a service costs its parts and its share of the labour of the invoice of 29 June 2026, 72 995
  FCFA, 120.18 $;
- every bound is read on the programme's dual bound, not its best solution.

The controller's need to the full battery (point 51) was built and stays an option, the criterion
stated before its computation not being met; B keeps its need to the first surplus.

**What replaces them.** The files of the same names in `results/`, computed again by the same
commands under the new defaults (`results/logs_4quattuordecies/part_h.sh`); the table D1 and the
minorant grid at the same plant as before (the reference rule's certified plant of the reference
case, archived in `superseded/2026-11-26_before_inverter_strategy/`), under the new defaults
(`strategy_study ... --defaults`), the grid on four bases and ten strategies. The two
`_self_consumption` certificates are not made again: the draw is in every certificate now.

**To read them again.** Each certificate states the strategy and the bases it was computed under,
and `certify.apply_strategy_record` rebuilds them (a record without a calendar life reads as 16
years, without a standing draw as none, and its price as measured against its best solution).
`certify --battery-replacement cycles --inverter-self-consumption 0 --maintenance-usd-per-hour
0.2132` gives session 4 terdecies's bases back on bare ground; the ages of its standing plants
are no longer the repository's.

**The prices, before and after** (`price_rel_pct`). Before: the files here, session 4 terdecies's
bases, the price against the best solution. After: the files of the same names in `results/`,
the new defaults, the price against the dual bound (the two coincide in 24 of the 36 new
certificates, and differ by at most 0.50 $/yr).

| Certificate | A before: plant | A before: cost, price | A after: plant | A after: cost, price | B: before, after | Reference rule: before, after |
|---|---|---|---|---|---|---|
| Samionta, year 4, low connection | 19.5 + 10 kWp, 60 kWh, 15 kW, 8 kW | 2 595 $/yr, 4.76 % | 16.25 + 12.25 kWp, 60 kWh, 12.5 kW, 8 kW | 2 811 $/yr, 6.59 % | 2.52 %, 3.16 % | 4.44 %, 5.45 % |
| Samionta, year 4, central connection | 29.25 + 19.75 kWp, 130 kWh, 22.5 kW, 12 kW | 4 547 $/yr, 5.35 % | 29.25 + 21.75 kWp, 130 kWh, 22.5 kW, 12 kW | 4 945 $/yr, 6.52 % | 1.71 %, 2.07 % | 3.19 %, 4.16 % |
| Samionta, year 4, high connection | 42.25 + 32.25 kWp, 205 kWh, 32.5 kW, 12 kW | 6 639 $/yr, 5.78 % | 42.25 + 32.25 kWp, 200 kWh, 32.5 kW, 12 kW | 7 253 $/yr, 7.57 % | 1.56 %, 1.90 % | 2.79 %, 3.92 % |
| Gbowele, year 4, low connection | 13 + 4 kWp, 45 kWh, 10 kW, 8 kW | 1 787 $/yr, 4.91 % | 9.75 + 7.25 kWp, 45 kWh, 7.5 kW, 8 kW | 1 929 $/yr, 5.81 % | 3.07 %, 3.33 % | 5.12 %, 6.77 % |
| Gbowele, year 4, central connection | 19.5 + 12 kWp, 90 kWh, 15 kW, 8 kW | 3 038 $/yr, 5.90 % | 19.5 + 14 kWp, 85 kWh, 15 kW, 8 kW | 3 308 $/yr, 7.02 % | 1.91 %, 2.05 % | 3.78 %, 4.60 % |
| Gbowele, year 4, high connection | 32.5 + 24.5 kWp, 140 kWh, 25 kW, 12 kW | 4 877 $/yr, 5.33 % | 32.5 + 24.5 kWp, 135 kWh, 25 kW, 12 kW | 5 302 $/yr, 6.53 % | 1.64 %, 2.07 % | 3.26 %, 4.14 % |
| Samionta, value of lost load 0.5 $/kWh | 29.25 + 19.75 kWp, 130 kWh, 22.5 kW, 12 kW | 4 543 $/yr, 5.25 % | 29.25 + 21.75 kWp, 130 kWh, 22.5 kW, 12 kW | 4 940 $/yr, 6.42 % | 1.30 %, 1.70 % | 2.88 %, 3.87 % |
| Samionta, value of lost load 3 $/kWh | 29.25 + 19.75 kWp, 130 kWh, 22.5 kW, 12 kW | 4 563 $/yr, 5.73 % | 29.25 + 21.75 kWp, 130 kWh, 22.5 kW, 12 kW | 4 962 $/yr, 6.89 % | 2.39 %, 2.70 % | 3.84 %, 4.65 % |
| Samionta, fast growth | 35.75 + 25.75 kWp, 150 kWh, 27.5 kW, 12 kW | 5 304 $/yr, 5.02 % | 35.75 + 27.25 kWp, 155 kWh, 27.5 kW, 12 kW | 5 750 $/yr, 6.41 % | 1.20 %, 1.45 % | 2.55 %, 3.45 % |
| Samionta, slow growth | 22.75 + 17.25 kWp, 105 kWh, 17.5 kW, 8 kW | 3 595 $/yr, 5.49 % | 22.75 + 16.75 kWp, 105 kWh, 17.5 kW, 8 kW | 3 948 $/yr, 6.83 % | 1.60 %, 1.95 % | 3.81 %, 4.69 % |
| Samionta with its plant | 31.5 + 0 kWp, 95 kWh, 47.5 kW, 16 kW | 1 787 $/yr, 4.15 % | 32.5 + 0 kWp, 95 kWh, 47.5 kW, 16 kW | 2 295 $/yr, 3.02 % | 2.62 %, 1.88 % | 3.15 %, 2.48 % |
| Gbowele with its plant | 32.5 + 19.5 kWp, 155 kWh, 25 kW, 16 kW | 3 977 $/yr, 7.65 % | 32.5 + 18.5 kWp, 155 kWh, 25 kW, 16 kW | 4 478 $/yr, 9.12 % | 2.56 %, 3.23 % | 4.31 %, 5.04 % |

The pack's calendar ceiling is most of the change: at the reference case under A it adds
307.91 $/yr and 1.53 points, the inverters' draw 76.44 $/yr and −0.34 points (it raises the
relaxation as well), the service at 120.18 $ 13.58 $/yr, the ages nothing on bare ground and the
dual bound nothing there (the solve closed). Every pack now ends at its calendar life. With their
plant the villages move most: Samionta's cost rises from 1 787 to 2 295 $/yr, its standing pack
charged at its calendar floor rather than near nothing, and its price falls from 4.15 to 3.02 %,
the relaxation charging that floor exactly where the as-new minorant left 58.76 $/yr.

**The design loss** (bench year, Samionta, central, under A): 138.32 $/yr (2.80 %) at the perfect
pilot's plant, against 167.55 $/yr (3.69 %) here; after the descent 3.36 $/yr (0.07 %), against
3.26 $/yr. **The bench year's compression**: −6.89 $/yr (−0.14 %) at the certified plant and
−1.34 % at the lattice's optimum, against −3.05 $/yr (−0.07 %) and −0.36 % here.

