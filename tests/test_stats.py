"""Tests for odtr.analysis.stats on small hand-made examples with answers worked out by hand."""

from __future__ import annotations

from fractions import Fraction

import pytest

from odtr.analysis.stats import (
    FixedBroken,
    accuracy_delta,
    decompose,
    fixed_broken,
    mcnemar_exact,
    paired_bootstrap_ci,
    paired_queries,
    percentile,
    ranks,
    spearman,
)

# One query of each outcome pair: q1 both right, q2 fixed, q3 both wrong, q4 broken.
BASELINE = {"q1": True, "q2": False, "q3": False, "q4": True}
VARIANT = {"q1": True, "q2": True, "q3": False, "q4": False}


def outcomes(fixed: int, broken: int) -> tuple[dict[str, bool], dict[str, bool]]:
    """A (baseline, variant) pair with the given numbers of fixed and broken queries."""
    base = {f"f{i}": False for i in range(fixed)} | {f"b{i}": True for i in range(broken)}
    new = {f"f{i}": True for i in range(fixed)} | {f"b{i}": False for i in range(broken)}
    return base, new


# --- Pairing ---------------------------------------------------------------------------------


def test_paired_queries_are_sorted():
    assert paired_queries({"b": True, "a": False}, {"a": True, "b": True}) == ["a", "b"]


def test_paired_queries_refuse_different_query_sets():
    with pytest.raises(ValueError):
        paired_queries({"q1": True}, {"q2": True})


def test_accuracy_delta():
    assert accuracy_delta(BASELINE, VARIANT) == pytest.approx(0.0)  # 2/4 vs 2/4
    base, new = outcomes(fixed=3, broken=1)
    assert accuracy_delta(base, new) == pytest.approx(0.5)  # 1/4 -> 3/4


# --- Bootstrap -------------------------------------------------------------------------------


def test_bootstrap_of_identical_runs_is_zero():
    assert paired_bootstrap_ci(BASELINE, BASELINE, seed=1) == (0.0, 0.0)


def test_bootstrap_is_deterministic_and_contains_the_delta():
    base, new = outcomes(fixed=6, broken=2)
    low, high = paired_bootstrap_ci(base, new, seed=1, n_resamples=2_000)
    assert (low, high) == paired_bootstrap_ci(base, new, seed=1, n_resamples=2_000)
    assert low <= accuracy_delta(base, new) <= high


def test_percentile_interpolates_linearly():
    # numpy.percentile's default ("linear"), which WS-B's retrieval CIs use: position
    # q/100 * (n - 1) in the sorted values, interpolated between its two neighbours.
    assert percentile([4, 1, 3, 2], 25) == pytest.approx(1.75)  # position 0.75
    assert percentile([4, 1, 3, 2], 50) == pytest.approx(2.5)
    assert percentile([4, 1, 3, 2], 0) == 1 and percentile([4, 1, 3, 2], 100) == 4


# --- McNemar and fixed/broken ----------------------------------------------------------------


def test_fixed_broken_counts():
    assert fixed_broken(BASELINE, VARIANT) == FixedBroken(
        fixed=1, broken=1, both_right=1, both_wrong=1
    )


def test_mcnemar_five_fixed_none_broken():
    base, new = outcomes(fixed=5, broken=0)
    assert mcnemar_exact(base, new) == pytest.approx(0.0625)  # 2 * (1/2)**5


def test_mcnemar_is_symmetric():
    base, new = outcomes(fixed=7, broken=2)
    assert mcnemar_exact(base, new) == pytest.approx(mcnemar_exact(new, base))


def test_mcnemar_no_change_gives_one():
    assert mcnemar_exact(BASELINE, BASELINE) == 1.0


def test_mcnemar_is_capped_at_one():
    base, new = outcomes(fixed=1, broken=1)  # 2 * (C(2,0) + C(2,1)) / 4 = 1.5 -> 1
    assert mcnemar_exact(base, new) == 1.0


def test_mcnemar_known_value():
    base, new = outcomes(fixed=8, broken=2)  # 2 * (C(10,0) + C(10,1) + C(10,2)) / 2**10
    assert mcnemar_exact(base, new) == pytest.approx(112 / 1024)


# --- Decomposition ---------------------------------------------------------------------------


def test_decomposition_terms_sum_exactly():
    # Fractions make "exactly" literal: no float rounding anywhere.
    r0, a0, r1, a1 = Fraction(1, 2), Fraction(3, 5), Fraction(4, 5), Fraction(1, 2)
    d = decompose(r0, a0, r1, a1)
    assert d.retrieval_term == Fraction(9, 50)  # ΔR = 3/10, times A_hit(d0) = 3/5
    assert d.selection_term == Fraction(-1, 20)  # R(d0) = 1/2, times ΔA_hit = -1/10
    assert d.interaction_term == Fraction(-3, 100)  # 3/10 * -1/10
    assert d.total == r1 * a1 - r0 * a0 == Fraction(1, 10)  # Acc_ret 3/10 -> 4/10


# --- Trend -----------------------------------------------------------------------------------


def test_ranks_average_ties():
    assert ranks([10, 20, 20, 30]) == [1.0, 2.5, 2.5, 4.0]


def test_spearman_known_value():
    # rank differences 0, -1, 1, 0: rho = 1 - 6 * 2 / (4 * 15) = 0.8
    assert spearman([1, 2, 3, 4], [1, 3, 2, 4]) == pytest.approx(0.8)


def test_spearman_perfect_negative():
    assert spearman([1, 2, 3], [30, 20, 10]) == pytest.approx(-1.0)


def test_spearman_rejects_constant_input():
    with pytest.raises(ValueError):
        spearman([1, 2, 3], [5, 5, 5])


@pytest.mark.parametrize(("x", "y"), [([1, 2, 3], [1, 2]), ([1], [1])])
def test_spearman_rejects_unequal_or_too_short_input(x, y):
    with pytest.raises(ValueError):
        spearman(x, y)
