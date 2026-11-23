"""A study on more seeds adds to the stored seeds without touching them.

The manuscript quotes the seed studies with 95 % Student intervals over five seeds; twenty
seeds narrow them. ``seed_spread merge`` copies the stored seeds into the new summary where
it does not hold them, notes where each came from, and derives the tables over all of them;
``spread`` gives the interval. What this holds:

* the interval is the mean plus or minus ``t`` at ``n - 1`` degrees of freedom times the
  standard error;
* a merge copies only the seeds the target lacks, never writes the sources, and records
  each copied seed's file.
"""
from __future__ import annotations

import json
import math

import pytest

from microgrid_expansion.exact import seed_spread


def test_the_interval_is_student_s_at_n_minus_one_degrees() -> None:
    values = [1.0, 2.0, 3.0, 4.0, 5.0]
    out = seed_spread.spread(values)
    assert out["mean"] == pytest.approx(3.0) and out["sd"] == pytest.approx(math.sqrt(2.5))
    assert out["t_95"] == pytest.approx(2.776445, rel=1e-5)
    assert out["ci95_half_width"] == pytest.approx(2.776445 * math.sqrt(2.5) / math.sqrt(5),
                                                   rel=1e-5)
    low, high = out["ci95"]
    assert low == pytest.approx(3.0 - out["ci95_half_width"])
    assert high == pytest.approx(3.0 + out["ci95_half_width"])
    assert seed_spread.spread([4.2])["n"] == 1 and "ci95" not in seed_spread.spread([4.2])
    assert seed_spread.spread(list(range(20)))["t_95"] == pytest.approx(2.093024, rel=1e-5)


def test_a_merge_copies_what_the_target_lacks_and_leaves_the_sources(tmp_path) -> None:
    stored = tmp_path / "summary_seeds_samionta.json"
    stored.write_text(json.dumps({"seeds": {"0": {"tree": {"seed": 0}},
                                            "1": {"tree": {"seed": 1}}}}))
    before = stored.read_text()
    target = tmp_path / "summary_seeds_samionta_20.json"
    target.write_text(json.dumps({"seeds": {"1": {"tree": {"seed": 1, "new": True}},
                                            "5": {"tree": {"seed": 5}}}}))

    assert seed_spread.main(["merge", "--sources", str(stored), "--out", str(target)]) == 0
    merged = json.loads(target.read_text())
    assert sorted(merged["seeds"], key=int) == ["0", "1", "5"]
    assert merged["seeds"]["1"]["tree"]["new"] is True, "a seed the target held was replaced"
    assert merged["seeds_copied_from"] == {"0": stored.name}
    assert merged["derived"]["seeds"] == [0, 1, 5]
    assert stored.read_text() == before, "the stored summary was written"
