"""Statistics for the full study (PLAN.md Phase 8). Owner: WS-D.

Status: skeleton. These analyses are deferred until after FP3 (the FP3 sprint section of
`workstreams/WS-D_analysis_split.md`), so every function raises NotImplementedError. The
expected behaviour is pinned down by hand-computed examples in `tests/test_stats.py`.

Paired comparisons take one `Correctness` mapping per run, {query_id: correct}, built by
`scoring.correctness_by_query` (or {query_id: hit} from `scoring.hits_by_query` for the
retrieval stage). The baseline is always the `d0` condition with the same selector, pool
type, and retriever. Both runs must cover exactly the same queries.

Written in plain Python (`random`, `math`) so the formulas stay visible and CI needs no
new library.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

# {query_id: True if the query was answered correctly (or retrieved)} for one run.
Correctness = dict[str, bool]

# --- Pairing ---------------------------------------------------------------------------------


def paired_queries(baseline: Correctness, variant: Correctness) -> list[str]:
    """The query IDs of a paired comparison, sorted.

    Raise ValueError if the two runs do not cover exactly the same queries: comparing runs
    on different queries would not be a paired test.
    """
    raise NotImplementedError("TODO: check the key sets are equal, return them sorted")


def accuracy_delta(baseline: Correctness, variant: Correctness) -> float:
    """acc(variant) - acc(baseline) on the paired queries. Positive means the variant view
    is better than `d0`."""
    raise NotImplementedError("TODO: difference of the two means over paired_queries")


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

    "Paired" means each resample uses the same drawn queries for both runs. Pass the
    `global_seed` from configs/base.yaml as `seed`, so the same logs give the same interval.
    """
    raise NotImplementedError("TODO: resample queries with replacement, take percentiles")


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
    raise NotImplementedError("TODO: count (baseline[q], variant[q]) pairs over the queries")


def mcnemar_exact(baseline: Correctness, variant: Correctness) -> float:
    """Two-sided exact McNemar p-value for "the variant changes accuracy".

    Only queries whose outcome changed carry information. With b = fixed, c = broken and
    n = b + c, under the null hypothesis each changed query is equally likely to go either
    way, so min(b, c) follows Binomial(n, 0.5):

        p = min(1, 2 * sum_{i=0}^{min(b, c)} C(n, i) / 2**n)

    Return 1.0 when n = 0 (nothing changed). `math.comb` gives C(n, i).
    """
    raise NotImplementedError("TODO: binomial tail on the discordant counts")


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
    raise NotImplementedError("TODO: compute the three terms from the formulas above")


# --- Trend -----------------------------------------------------------------------------------


def ranks(values: Sequence[float]) -> list[float]:
    """1-based ranks of `values`, in input order. Tied values share the average of the
    ranks they span: [10, 20, 20, 30] -> [1.0, 2.5, 2.5, 4.0]."""
    raise NotImplementedError("TODO: sort indices by value, give each tie group its mean rank")


def spearman(x: Sequence[float], y: Sequence[float]) -> float:
    """Spearman's rank correlation between two equal-length sequences.

    Compute the Pearson correlation of ranks(x) and ranks(y). (The shortcut
    1 - 6·Σd² / (n(n² - 1)) is only correct when there are no ties.)

    Used for the trend analysis (PLAN.md Phase 8): one point per (view, retriever) for a
    selector, x = Recall@10 or MRR, y = selection accuracy. Raise ValueError if the lengths
    differ, n < 2, or either sequence is constant.
    """
    raise NotImplementedError("TODO: Pearson correlation of the two rank lists")
