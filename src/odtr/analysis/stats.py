"""Statistics for the full study (PLAN.md Phase 8). Owner: WS-D.

Paired comparisons take one `Correctness` mapping per run, {query_id: correct}, built by
`scoring.correctness_by_query` (or {query_id: hit} from `scoring.hits_by_query` for the
retrieval stage). The baseline is always the `d0` condition with the same selector, pool
type, and retriever. Both runs must cover exactly the same queries.

Written in plain Python (`random`, `math`) so the formulas stay visible and the core install
needs no numerical library. Tests with hand-computed answers: `tests/test_stats.py`.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from statistics import NormalDist

# {query_id: True if the query was answered correctly (or retrieved)} for one run.
Correctness = dict[str, bool]

# --- Pairing ---------------------------------------------------------------------------------


def paired_queries(baseline: Correctness, variant: Correctness) -> list[str]:
    """The query IDs of a paired comparison, sorted.

    Raise ValueError if the two runs do not cover exactly the same queries: comparing runs
    on different queries would not be a paired test.
    """
    if baseline.keys() != variant.keys():
        only_base = len(baseline.keys() - variant.keys())
        only_variant = len(variant.keys() - baseline.keys())
        raise ValueError(
            f"not a paired comparison: {only_base} queries only in the baseline, "
            f"{only_variant} only in the variant"
        )
    return sorted(baseline)


def accuracy_delta(baseline: Correctness, variant: Correctness) -> float:
    """acc(variant) - acc(baseline) on the paired queries. Positive means the variant view
    is better than `d0`."""
    queries = paired_queries(baseline, variant)
    return sum(variant[q] - baseline[q] for q in queries) / len(queries)


# --- Paired bootstrap ------------------------------------------------------------------------


def paired_bootstrap_ci(
    baseline: Correctness,
    variant: Correctness,
    seed: int,
    n_resamples: int = 10_000,
    level: float = 0.95,
) -> tuple[float, float]:
    """Percentile confidence interval for `accuracy_delta` (PLAN.md Phase 8).

    Algorithm, with rng = random.Random(seed):
        queries = paired_queries(baseline, variant)
        repeat n_resamples times:
            sample = len(queries) query IDs drawn from `queries` with replacement
            delta  = mean of variant[q] over sample - mean of baseline[q] over sample
        return the (1 - level) / 2 and (1 + level) / 2 percentiles of the deltas

    "Paired" means each resample uses the same drawn queries for both runs, so a resample's
    delta is the mean, over the drawn queries, of variant[q] - baseline[q] (each -1, 0 or 1).
    Pass the `global_seed` from configs/base.yaml as `seed`, so the same logs give the same
    interval.
    """
    queries = paired_queries(baseline, variant)
    diffs = [int(variant[q]) - int(baseline[q]) for q in queries]
    n = len(diffs)
    rng = random.Random(seed)
    deltas = [sum(rng.choices(diffs, k=n)) / n for _ in range(n_resamples)]
    tail = (1 - level) / 2 * 100
    return percentile(deltas, tail), percentile(deltas, 100 - tail)


def percentile(values: Sequence[float], q: float) -> float:
    """The q-th percentile (0-100) of `values`, by linear interpolation.

    Sort the values; the percentile sits at position q/100 * (n - 1), between two sorted
    values, and is interpolated between them. This is numpy.percentile's default method, so
    our intervals are computed the same way as WS-B's retrieval intervals (`retrieval.py`).
    """
    if not values:
        raise ValueError("percentile of no values")
    ordered = sorted(values)
    position = q / 100 * (len(ordered) - 1)
    below = math.floor(position)
    above = min(below + 1, len(ordered) - 1)
    weight = position - below
    return ordered[below] + weight * (ordered[above] - ordered[below])


# --- McNemar and fixed/broken counts ---------------------------------------------------------


@dataclass(frozen=True)
class FixedBroken:
    """How a variant changes per-query outcomes compared with the baseline."""

    fixed: int  # wrong in the baseline, right in the variant
    broken: int  # right in the baseline, wrong in the variant
    both_right: int
    both_wrong: int


def fixed_broken(baseline: Correctness, variant: Correctness) -> FixedBroken:
    """Count the four outcome pairs over the paired queries.

    Applied at three stages (PLAN.md Phase 8): retrieval (hits), oracle selection, and end
    to end. `fixed` and `broken` are also the two discordant counts McNemar uses.
    """
    pairs = [(baseline[q], variant[q]) for q in paired_queries(baseline, variant)]
    return FixedBroken(
        fixed=pairs.count((False, True)),
        broken=pairs.count((True, False)),
        both_right=pairs.count((True, True)),
        both_wrong=pairs.count((False, False)),
    )


def mcnemar_exact(baseline: Correctness, variant: Correctness) -> float:
    """Two-sided exact McNemar p-value for "the variant changes accuracy".

    Only queries whose outcome changed carry information. With b = fixed, c = broken and
    n = b + c, under the null hypothesis each changed query is equally likely to go either
    way, so min(b, c) follows Binomial(n, 0.5):

        p = min(1, 2 * sum_{i=0}^{min(b, c)} C(n, i) / 2**n)

    Return 1.0 when n = 0 (nothing changed). `math.comb` gives C(n, i).
    """
    counts = fixed_broken(baseline, variant)
    n = counts.fixed + counts.broken
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(counts.fixed, counts.broken) + 1))
    return min(1.0, 2 * tail / 2**n)  # integers until the division, so no overflow


# --- Decomposition of the end-to-end change --------------------------------------------------


@dataclass(frozen=True)
class Decomposition:
    """ΔAcc_ret = ΔR·A_hit(d0) + R(d0)·ΔA_hit + ΔR·ΔA_hit (PLAN.md §2).

    R is Recall@10 and A_hit is accuracy on the queries whose gold tool was retrieved
    (`scoring.recall_at_k`, `scoring.hit_accuracy`). Since Acc_ret = R · A_hit, the three
    terms add up exactly to the change in Acc_ret.
    """

    retrieval_term: float  # ΔR · A_hit(d0): the change explained by retrieval alone
    selection_term: float  # R(d0) · ΔA_hit: the change explained by selection alone
    interaction_term: float  # ΔR · ΔA_hit: both changing together

    @property
    def total(self) -> float:
        """ΔAcc_ret, the sum of the three terms."""
        return self.retrieval_term + self.selection_term + self.interaction_term


def decompose(r_base: float, a_hit_base: float, r_new: float, a_hit_new: float) -> Decomposition:
    """The three terms for one view against `d0` (same selector and retriever).

        ΔR     = r_new - r_base
        ΔA_hit = a_hit_new - a_hit_base
        retrieval_term   = ΔR · a_hit_base
        selection_term   = r_base · ΔA_hit
        interaction_term = ΔR · ΔA_hit

    Check: total == r_new · a_hit_new - r_base · a_hit_base (exactly, up to float rounding).
    """
    delta_r = r_new - r_base
    delta_a_hit = a_hit_new - a_hit_base
    return Decomposition(
        retrieval_term=delta_r * a_hit_base,
        selection_term=r_base * delta_a_hit,
        interaction_term=delta_r * delta_a_hit,
    )


# --- Trend -----------------------------------------------------------------------------------


def ranks(values: Sequence[float]) -> list[float]:
    """1-based ranks of `values`, in input order. Tied values share the average of the
    ranks they span: [10, 20, 20, 30] -> [1.0, 2.5, 2.5, 4.0]."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    result = [0.0] * len(values)
    start = 0
    while start < len(order):
        end = start  # the tie group is order[start..end]
        while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
            end += 1
        mean_rank = (start + end) / 2 + 1  # positions are 0-based, ranks 1-based
        for i in order[start : end + 1]:
            result[i] = mean_rank
        start = end + 1
    return result


def spearman(x: Sequence[float], y: Sequence[float]) -> float:
    """Spearman's rank correlation between two equal-length sequences.

    Compute the Pearson correlation of ranks(x) and ranks(y). (The shortcut
    1 - 6·Σd² / (n(n² - 1)) is only correct when there are no ties.)

    Used for the trend analysis (PLAN.md Phase 8): one point per (view, retriever) for a
    selector, x = Recall@10 or MRR, y = selection accuracy. Raise ValueError if the lengths
    differ, n < 2, or either sequence is constant.
    """
    if len(x) != len(y):
        raise ValueError(f"spearman needs equal lengths, got {len(x)} and {len(y)}")
    if len(x) < 2:
        raise ValueError("spearman needs at least two points")
    rx, ry = ranks(x), ranks(y)
    mean_x, mean_y = sum(rx) / len(rx), sum(ry) / len(ry)
    dx = [r - mean_x for r in rx]
    dy = [r - mean_y for r in ry]
    spread_x = math.sqrt(sum(d * d for d in dx))
    spread_y = math.sqrt(sum(d * d for d in dy))
    if spread_x == 0 or spread_y == 0:
        raise ValueError("spearman is undefined when a sequence is constant")
    return sum(a * b for a, b in zip(dx, dy, strict=True)) / (spread_x * spread_y)


# --- Power and the smallest detectable difference (E-D1) --------------------------------------


# Two views can only differ on the queries whose outcome flips between them. If a fraction
# `discordant_rate` of queries flips, and the variant is better by `delta` in accuracy, then
# of the flipped queries a share q = (rate + delta) / (2 * rate) are "fixed" and the rest
# "broken", so that E[fixed - broken] = n * delta. E-D1 uses the flip rate observed between
# two real dev runs to find the smallest delta the test split (n = 600) can detect.


def mcnemar_power(n: int, discordant_rate: float, delta: float, alpha: float = 0.05) -> float:
    """Probability that `mcnemar_exact` (two-sided, level `alpha`) detects a true difference
    `delta` in accuracy on `n` paired queries, when a fraction `discordant_rate` flips.

    The number of flips is D ~ Binomial(n, discordant_rate). Given D = d, the fixed count is
    b ~ Binomial(d, q), and the test rejects when min(b, d - b) <= k_d, the largest k whose
    p-value 2 * P(Binomial(d, 1/2) <= k) is at most alpha. So

        power = sum_d P(D = d) * (P(b <= k_d) + P(b >= d - k_d))
    """
    _check_rate(discordant_rate)
    if not 0 <= delta <= discordant_rate:
        raise ValueError("delta must lie between 0 and the discordant rate")
    q = (discordant_rate + delta) / (2 * discordant_rate)
    total = 0.0
    for d in range(n + 1):
        weight = _binomial_pmf(d, n, discordant_rate)
        k = _critical_count(d, alpha)
        if weight < 1e-15 or k < 0:  # negligible, or no outcome of d flips is significant
            continue
        lower = sum(_binomial_pmf(b, d, q) for b in range(k + 1))
        upper = sum(_binomial_pmf(b, d, q) for b in range(d - k, d + 1))
        total += weight * (lower + upper)
    return total


def minimum_detectable_difference(
    n: int, discordant_rate: float, alpha: float = 0.05, power: float = 0.8
) -> float | None:
    """The smallest difference in accuracy that `mcnemar_exact` detects with probability
    `power` on `n` paired queries with this flip rate, found by bisection on `mcnemar_power`
    (to within 1e-4). None if even delta = discordant_rate (every flip one way) falls short.
    """
    _check_rate(discordant_rate)
    if mcnemar_power(n, discordant_rate, discordant_rate, alpha) < power:
        return None
    low, high = 0.0, discordant_rate
    while high - low > 1e-4:
        middle = (low + high) / 2
        if mcnemar_power(n, discordant_rate, middle, alpha) >= power:
            high = middle
        else:
            low = middle
    return high


def approx_minimum_detectable_difference(
    n: int, discordant_rate: float, alpha: float = 0.05, power: float = 0.8
) -> float:
    """The usual normal approximation of `minimum_detectable_difference`:

        delta = (z_{1 - alpha/2} + z_{power}) * sqrt(discordant_rate / n)

    It ignores the delta**2 term in the variance and the test's discreteness: a check on the
    exact value, not a replacement for it.
    """
    _check_rate(discordant_rate)
    z = NormalDist().inv_cdf
    return (z(1 - alpha / 2) + z(power)) * math.sqrt(discordant_rate / n)


def _check_rate(discordant_rate: float) -> None:
    if not 0 < discordant_rate <= 1:
        raise ValueError(f"the discordant rate must be in (0, 1], got {discordant_rate}")


def _binomial_pmf(k: int, n: int, p: float) -> float:
    """P(Binomial(n, p) = k), computed in log space so large n does not overflow."""
    if p in (0.0, 1.0):
        return float(k == (n if p == 1.0 else 0))
    log_comb = math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
    return math.exp(log_comb + k * math.log(p) + (n - k) * math.log1p(-p))


@cache
def _critical_count(d: int, alpha: float) -> int:
    """The largest k with 2 * P(Binomial(d, 1/2) <= k) <= alpha, or -1 if there is none:
    with d flips, the exact McNemar test rejects when min(fixed, broken) <= k."""
    cumulative = 0
    for k in range(d + 1):
        cumulative += math.comb(d, k)
        if 2 * cumulative / 2**d > alpha:
            return k - 1
    return d  # unreachable for alpha < 1
