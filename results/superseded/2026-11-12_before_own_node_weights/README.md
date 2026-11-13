# The records of 2026-11-12, set aside before each node's own weights

This directory holds every result `results/` carried that a scenario tree produced, as it
stood after session 4 sexies (commit aedf56d, 12 November 2026): the four trees (both villages
on bare ground and with their plant), the value of the tree with its figure, the two build-once
studies and the two price sensitivities with their figures, the first-stage certificate of
Samionta, the three seed studies of session 4 sexies, and the trees of the sensitivities 7a
and 7b under `sensitivities/`, each in the directory it had there. The tree summaries, the
value of the tree, build once, the price sensitivities and the first stage were computed on
the working tree of commit 7afbffd with the changes commit a293919 holds; the seed studies on
the working tree of a293919 with the changes aedf56d holds. The figures, untracked as every
figure in this repository is, are kept with the records they were drawn from.

| File | Command that wrote it |
|---|---|
| `summary_tree_samionta.json`, `summary_tree_gbowele.json` | `python -m microgrid_expansion.run --site <site>` |
| `summary_tree_samionta_brownfield.json`, `summary_tree_gbowele_brownfield.json` | `python -m microgrid_expansion.run --site <site> --brownfield` |
| `summary_value_of_tree_samionta.json`, `value_of_tree_samionta.png` | `python -m microgrid_expansion.exact.tree_value --question noise --seeds 0 1 2 3 4`, then `weights`, `mean-value`, `fixed` (the three certified years and the mean-value plant) and `wait-and-see` at `--mip-gap 0.001 --nodefile-gb 8`, then `summary` and `figure` |
| `summary_build_once_<site>.json`, `build_once_<site>.png` | `python -m microgrid_expansion.exact.build_once --site <site>` |
| `summary_price_sensitivity_<site>.json`, `price_sensitivity_<site>.png` | `python -m microgrid_expansion.exact.price_sensitivity --site <site>` |
| `summary_first_stage_samionta_mixed.json` | `python -m microgrid_expansion.exact.first_stage --site Samionta --max-programmes 40 --max-seconds 14400 --target-gap 0.01`, alone |
| `summary_seeds_samionta.json`, `summary_seeds_samionta_brownfield.json`, `summary_seeds_gbowele_brownfield.json` | `python -m microgrid_expansion.exact.seed_spread tree ...`, `bench-year` and `summary` (section 12, session 4 sexies) |
| `sensitivities/node_year_first/summary_tree_samionta.json` | `python -m microgrid_expansion.run --site Samionta --node-year first` |
| `sensitivities/high_plateau_census/summary_tree_samionta.json` | `python -m microgrid_expansion.run --site Samionta --project high_plateau_census.yaml` |

They are superseded by one change, in the programme alone. **Every node's representative days
were charged at the weights of the root's days.** `model.coords.build_coords` took the hours'
weights from the first node's reduction and `model.economics.add_objective` charged every node's
operation with them, where the formulation's `W_{n,t}` is the weight of day `t` in node `n`'s
own year (point 36 in section 14 of `docs/design/progressive_connection_and_persistence.md`).
A node's days of highest demand are the medoids of its smallest clusters, and the root's weights
gave them an average weight: over the bench village's tree the programme dispatched 5.9 to 9.3 %
more energy than the nodes' years hold on five seeds, 10.4 % at Samionta with its plant. The
programme's plans moved with it, and so did the controller's, whose descent starts from the
programme's plan. A single year and a one-node tree were not affected, so the single-year
certificates, which no tree produced, stay in `results/`, as do the two figures of the lattice,
drawn from a single year.

The records are told apart by what they record. The studies here record commit 7afbffd or
a293919; the ones that replace them record aedf56d, on whose working tree session 4 septies
computed them. A seed study here costs each plan on three bases (`programme`, `own_weights`,
`whole_year`), the one that replaces it on two (`programme`, `whole_year`), the programme's
basis being now each node's own weights. The tree summaries record no commit, and section 12
of the design (session 4 septies) sets each of these records against the one that replaces it.
