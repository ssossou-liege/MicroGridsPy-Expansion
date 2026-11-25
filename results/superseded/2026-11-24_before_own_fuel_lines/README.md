# The results of one year on the catalogue's fuel line, before each set burnt on its own

Set aside on 25 November 2026, after session 4 decies (24 November 2026), and completed the
same day in session 4 undecies with the six other certificates of one year, the design loss
of the perfect pilot and the bench year's compression.

| File | What it held |
|---|---|
| `summary_certification_samionta_central_mixed_m48_voll1_c{low,central,high}.json` | the three certificates of year 4 at Samionta |
| `summary_certification_gbowele_central_mixed_m48_voll1_c{low,central,high}.json` | the three at Gbowele |
| `summary_price_decomposition_year4.json` | the price of the controller of these six, term by term |
| `summary_certification_samionta_central_mixed_m48_voll{0.5,3}_ccentral.json` | the bench year at a value of lost load of 0.5 and 3 $/kWh |
| `summary_certification_samionta_{fast,slow}_mixed_m48_voll1_ccentral.json` | the bench year under fast and slow growth |
| `summary_certification_samionta_slow_mixed_m79_voll1_ccentral_brownfield.json` | Samionta's year 4 with its plant |
| `summary_certification_gbowele_fast_mixed_m67_voll1_ccentral_brownfield.json` | Gbowele's year 4 with its plant |
| `summary_design_loss_samionta.json` | the design loss of the perfect pilot on the bench year, before and after the descent |
| `summary_seeds_samionta_bench_year.json` | the `bench_year` block of `results/summary_seeds_samionta.json`, the bench year's compression to 64 days; the file itself stays in `results/` with its trees |

**Why.** Their relaxation burnt every set on one line under the whole catalogue: the 12 kW
set's intercept and slope, with the commitment scaled to the 16 kW set. That relaxes the fuel
model as well as the information. At each certificate of year 4's own plant, that line took
0.98 to 2.09 points off the price (the old decomposition's `catalogue_fuel_line` step, the
certified plant held). Session 4 decies burns each set on its own minorant (design document,
section 14, point 43). Every certified plant and its cost under the controller are unchanged
to the cent; `z_opt` rises and the prices of year 4 fall by 1.9 to 2.7 points, as the table
below shows. The fall is larger than the step: on its own line the perfect pilot also gains
less by re-sizing its plant (the decomposition's `plant` step shrinks, from 51 to 98 $/yr to
26 to 62 $/yr), and the price's denominator, `z_opt`, rises.

**The prices, before and after** (`price_rel_pct`, the controller over the perfect pilot's
optimum over the lattice):

| Certificate | Catalogue's line | Own lines |
|---|---|---|
| Samionta, year 4, low connection | 8.09 % | 5.40 % |
| Samionta, year 4, central connection | 6.36 % | 4.16 % |
| Samionta, year 4, high connection | 5.65 % | 3.72 % |
| Gbowele, year 4, low connection | 8.78 % | 6.44 % |
| Gbowele, year 4, central connection | 6.63 % | 4.70 % |
| Gbowele, year 4, high connection | 6.35 % | 4.22 % |
| Samionta, value of lost load 0.5 $/kWh | 6.06 % | 3.86 % |
| Samionta, value of lost load 3 $/kWh | 7.57 % | 5.34 % |
| Samionta, fast growth | 5.00 % | 3.36 % |
| Samionta, slow growth | 6.98 % | 4.83 % |
| Samionta with its plant | 2.15 % | 2.15 % |
| Gbowele with its plant | 5.45 % | 5.45 % |

The two villages with their plant do not move: their lattice holds the standing 16 kW set
alone, and a box of one set was already costed on that set's own line.

**The design loss of the perfect pilot** (bench year, Samionta, central): the perfect pilot's
plant moves from 29 + 20 kWp and 110 kWh to 29 + 21 kWp and 115 kWh; its cost under the
controller above the certified plant falls from 148.71 $/yr (3.17 %) to 61.13 $/yr (1.30 %).
After the descent the loss is 3.26 $/yr (0.07 %) on both lines, at the same plant
(29 + 21.5 kWp, 125 kWh), reached in 63 evaluations instead of 85.

**The bench year's compression to 64 days**: the certified plant's is unchanged
(−10.15 $/yr, −0.22 %), its set being held; the lattice optimum's goes from −1.12 % to
−0.69 %, the 64 days now choosing 29 + 20 kWp and 110 kWh, against 26 + 20 kWp and 105 kWh.

**What replaces them.** The files of the same names in `results/`. The six of year 4 were
computed by `certify --suffix _own_fuel_line` and `price_decomposition --certificate-suffix
_own_fuel_line` and renamed to these names when these were moved here; the decomposition was
then run again on the renamed certificates and came back to the bit, naming them. The six
others, the design loss and the bench year were computed again under their names
(`certify`, `design_loss`, `seed_spread bench-year`), the bench year's block now stating its
own commit and fuel line.

**To read them again.** `certify --fuel-line catalogue` rebuilds the old relaxation and gives
these numbers back; each file states its commit.
