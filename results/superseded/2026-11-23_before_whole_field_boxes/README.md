# The first-stage search of 2026-11-12, set aside before boxes over the whole field

This directory holds `summary_first_stage_samionta_mixed.json`, the first-stage search of
Samionta computed in session 4 septies (on the working tree of commit aedf56d, 12 November
2026) by

    python -m microgrid_expansion.exact.first_stage --site Samionta --max-programmes 40 \
        --max-seconds 14400 --target-gap 0.01

alone on the machine. It was left in `results/` by session 4 octies, which found its defect,
and moved here by session 4 nonies (point 37 of section 14 of
`docs/design/progressive_connection_and_persistence.md`), once nothing read it: neither the
code, the manuscript's calculations nor the presentations.

**It is superseded by one defect, in its boxes.** Under the divided array the search took the
lattice's `n_pv`, which counts the whole field, as the battery's bus alone, and its whole box
fixed the load's bus at zero (`RootBox.around` copied `n_pv_ac = (0, 0)`). No box held a plant
with array on the load's bus, the plan in hand (26 + 20 kWp) included, so its lower bound,
58 912 $, bounded only the roots without array on that bus. On every root the free
programme's 58 455 $ is the bound, and the gap the record shows as 8.43 % was 9.14 %.

`first_stage` now bounds the whole field under the divided array and leaves the split to the
programme. Its current counterpart is `results/summary_first_stage_samionta_mixed_nodal.json`
(session 4 octies): the same plan in hand, 64 334 $, against a bound of 60 606 $ that also
knows the controller, a gap of 5.80 %, not proven.

The record also predates point 39: it carries no solver status and no per-box duration. Its
boxes' bounds are dual bounds, which stay valid whatever a solve's status, and its 40
programmes took 4 272 s in all, so at most one of them can have reached the time limit of
3 600 s.

A run of the command without `--nodal-bound` writes this name in `results/` again, and its
`--resume` reads whatever stands there; with the file moved, such a run starts from its own
incumbent.
