"""The FP4 study tables (PLAN.md Phase 8): H1-H3 and the analyses behind them. Owner: WS-D.

Every table is a list of S-7 `ResultRow`s (long format). `report.write_study_tables` writes
each one as `<table>.csv` and `<table>.md`, and `make analyze` calls it. Everything comes
from the run records alone (Rule 7).

Comparisons are paired: both runs have the same selector and the same queries. A view's
baseline is the `d0` run with the same selector and pool (and the same retriever, for a
retrieved pool). A paired row has the difference as `value`, a 95% paired-bootstrap interval
(`ci_low`, `ci_high`, seeded) and an exact McNemar `p_value` (`stats.py`).

Tables:
- view_effects (H1, RQ1), per selector: each view against d0, as delta_acc_orc on the
  oracle pool, and as delta_acc_ret and delta_recall_at_10 on each retriever's pool.
- length_control: oracle dfull against oracle d0_pad (delta_acc_orc_vs_d0_pad), to see
  whether `dfull`'s content matters beyond its length.
- size_effects (H2, RQ2): delta_acc_orc per view for every selector, on the API subset's
  queries only, so the API model and the Qwen3 sizes are compared on the same queries.
- split_grid (H3, RQ3): the 2x3 grid on the split cells' retriever (the DEC-3 pool): acc_ret
  and mean_prompt_tokens per cell, and each split cell against every unified condition on
  that retriever (delta_acc_ret_vs_unified_<view>, delta_prompt_tokens_vs_unified_dfull).
- fixed_broken: each view against d0 at three stages: retrieval (gold in the top 10),
  oracle selection, and end to end (<stage>_fixed, _broken, _both_right, _both_wrong).
- decomposition: delta_acc_ret = retrieval_term + selection_term + interaction_term, per
  unified view against d0 on the same retriever (`stats.decompose`).
- trend: per selector, Spearman between Acc_orc and Recall@10 (and MRR), over the
  (view, retriever) points that have both a unified run and an oracle run.
- gap: Acc_orc - Acc_ret for each unified run, paired with the oracle run of its view.
- injected: Acc_orc on the queries whose gold tool was injected into the oracle pool, and on
  those whose gold tool the dense d0 ranking had found (`gold_injected`).
- sensitivity (E-D1): for each oracle view against d0, the share of queries whose outcome
  flips (discordant_rate), and the smallest difference in Acc_orc that the exact McNemar
  test detects with 80% power at the 5% level (mde_n<N>, plus mde_n<N>_approx). N is the
  run's own number of queries here; E-D1 (`report.write_ed1`) asks for N = 600.

Recall@10 here is on the run's own queries (from `gold_ranks`). Retrieval results over all
ToolRet queries are WS-B's (`retrieval.py`). Tests: `tests/test_tables.py`.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from odtr.analysis.scoring import (
    accuracy,
    block_of,
    correctness_by_query,
    hit_accuracy,
    hits_by_query,
    mean_reciprocal_rank,
    mean_tokens,
    recall_at_k,
)
from odtr.analysis.stats import (
    Correctness,
    accuracy_delta,
    approx_minimum_detectable_difference,
    decompose,
    fixed_broken,
    mcnemar_exact,
    minimum_detectable_difference,
    paired_bootstrap_ci,
    spearman,
)
from odtr.config import SPLIT_INDEX_VIEWS, make_condition_id
from odtr.contracts import ResultRow, RunManifest, RunRecord

TABLES = (
    "view_effects",
    "length_control",
    "size_effects",
    "split_grid",
    "fixed_broken",
    "decomposition",
    "trend",
    "gap",
    "injected",
    "sensitivity",
)
BASE_VIEW = "d0"
FULL_VIEW = "dfull"
PAD_VIEW = "d0_pad"

# (selector, condition_id) -> that run's records.
Runs = dict[tuple[str, str], list[RunRecord]]


def oracle_id(view: str) -> str:
    return make_condition_id("oracle", None, view, None)


def unified_id(view: str, retriever: str) -> str:
    return make_condition_id("retrieved", view, view, retriever)


def index_runs(runs: Sequence[tuple[RunManifest, list[RunRecord]]]) -> Runs:
    """Key complete runs by (selector, condition_id). The study has one trial per condition,
    so a second run of the same key is an error."""
    index: Runs = {}
    for manifest, records in runs:
        if not records:
            continue
        key = (manifest.selector, manifest.condition_id)
        if key in index:
            raise ValueError(f"two complete runs of {key}: expected one trial per condition")
        index[key] = records
    return index


@dataclass(frozen=True)
class Study:
    """The indexed runs plus the bootstrap settings; one method per table."""

    runs: Runs
    seed: int
    n_resamples: int = 10_000

    # --- helpers --------------------------------------------------------------------------

    def runs_in(self, block: str) -> list[tuple[str, str, list[RunRecord]]]:
        """(selector, condition_id, records) for every run in `block`, in sorted order."""
        return [(s, c, recs) for (s, c), recs in sorted(self.runs.items()) if block_of(c) == block]

    def baseline(self, selector: str, records: list[RunRecord]) -> list[RunRecord] | None:
        """The d0 run a view is compared with, or None if the run is d0 or has no d0 run."""
        first = records[0]
        if first.prompt_view == BASE_VIEW:
            return None
        if first.pool_type == "oracle":
            return self.runs.get((selector, oracle_id(BASE_VIEW)))
        return self.runs.get((selector, unified_id(BASE_VIEW, first.retriever)))

    def paired(
        self,
        table: str,
        selector: str,
        condition_id: str,
        metric: str,
        base: Correctness,
        variant: Correctness,
    ) -> ResultRow:
        """One paired comparison: the difference, its bootstrap CI, and McNemar's p."""
        low, high = paired_bootstrap_ci(base, variant, self.seed, self.n_resamples)
        return ResultRow(
            table=table,
            selector=selector,
            condition_id=condition_id,
            metric=metric,
            value=accuracy_delta(base, variant),
            ci_low=low,
            ci_high=high,
            p_value=mcnemar_exact(base, variant),
            n=len(base),
        )

    # --- H1 and its controls --------------------------------------------------------------

    def view_effects(self) -> list[ResultRow]:
        rows = []
        for selector, cid, records in self.runs_in("oracle") + self.runs_in("unified"):
            base = self.baseline(selector, records)
            if base is None:
                continue
            if block_of(cid) == "oracle":
                metrics = [("delta_acc_orc", correctness_by_query)]
            else:
                metrics = [
                    ("delta_acc_ret", correctness_by_query),
                    ("delta_recall_at_10", hits_by_query),
                ]
            for metric, outcome in metrics:
                rows.append(
                    self.paired(
                        "view_effects", selector, cid, metric, outcome(base), outcome(records)
                    )
                )
        return rows

    def length_control(self) -> list[ResultRow]:
        rows = []
        for selector, cid, records in self.runs_in("oracle"):
            pad = self.runs.get((selector, oracle_id(PAD_VIEW)))
            if cid != oracle_id(FULL_VIEW) or pad is None:
                continue
            base, variant = correctness_by_query(pad), correctness_by_query(records)
            rows.append(
                self.paired(
                    "length_control", selector, cid, "delta_acc_orc_vs_d0_pad", base, variant
                )
            )
        return rows

    # --- H2 ---------------------------------------------------------------------------------

    def size_effects(self) -> list[ResultRow]:
        """Every selector's oracle view effects, restricted to the API subset's queries. A
        selector whose runs miss some of those queries is left out."""
        subset = {
            r.query_id
            for records in self.runs.values()
            if records[0].split == "api_subset"
            for r in records
        }
        rows: list[ResultRow] = []
        if not subset:
            return rows
        for selector, cid, records in self.runs_in("oracle"):
            base = self.baseline(selector, records)
            if base is None:
                continue
            b, v = correctness_by_query(base), correctness_by_query(records)
            if not (subset <= b.keys() and subset <= v.keys()):
                continue
            b = {q: b[q] for q in subset}
            v = {q: v[q] for q in subset}
            rows.append(self.paired("size_effects", selector, cid, "delta_acc_orc", b, v))
        return rows

    # --- H3 ---------------------------------------------------------------------------------

    def split_grid(self) -> list[ResultRow]:
        rows: list[ResultRow] = []
        grids = sorted({(s, recs[0].retriever) for s, _, recs in self.runs_in("split")})
        for selector, retriever in grids:
            splits = [
                (c, recs)
                for s, c, recs in self.runs_in("split")
                if s == selector and recs[0].retriever == retriever
            ]
            unified = {
                recs[0].prompt_view: (c, recs)
                for s, c, recs in self.runs_in("unified")
                if s == selector and recs[0].retriever == retriever
            }
            cells = [unified[v] for v in SPLIT_INDEX_VIEWS if v in unified] + splits
            for cid, recs in sorted(cells):
                rows.append(
                    self.value("split_grid", selector, cid, "acc_ret", accuracy(recs), recs)
                )
                tokens = mean_tokens(recs, "prompt_tokens")
                if tokens is not None:
                    rows.append(
                        self.value("split_grid", selector, cid, "mean_prompt_tokens", tokens, recs)
                    )
            for cid, recs in splits:
                for view, (_, unified_recs) in sorted(unified.items()):
                    rows.append(
                        self.paired(
                            "split_grid",
                            selector,
                            cid,
                            f"delta_acc_ret_vs_unified_{view}",
                            correctness_by_query(unified_recs),
                            correctness_by_query(recs),
                        )
                    )
                if FULL_VIEW in unified:
                    split_tokens = mean_tokens(recs, "prompt_tokens")
                    full_tokens = mean_tokens(unified[FULL_VIEW][1], "prompt_tokens")
                    if split_tokens is not None and full_tokens is not None:
                        rows.append(
                            self.value(
                                "split_grid",
                                selector,
                                cid,
                                "delta_prompt_tokens_vs_unified_dfull",
                                split_tokens - full_tokens,
                                recs,
                            )
                        )
        return rows

    # --- Cross-cutting analyses --------------------------------------------------------------

    def fixed_broken(self) -> list[ResultRow]:
        rows = []
        for selector, cid, records in self.runs_in("oracle") + self.runs_in("unified"):
            base = self.baseline(selector, records)
            if base is None:
                continue
            if block_of(cid) == "oracle":
                stages = [("oracle", correctness_by_query)]
            else:
                stages = [("retrieval", hits_by_query), ("end_to_end", correctness_by_query)]
            for stage, outcome in stages:
                counts = fixed_broken(outcome(base), outcome(records))
                for field in ("fixed", "broken", "both_right", "both_wrong"):
                    value = getattr(counts, field)
                    rows.append(
                        self.value("fixed_broken", selector, cid, f"{stage}_{field}", value, base)
                    )
        return rows

    def decomposition(self) -> list[ResultRow]:
        rows = []
        for selector, cid, records in self.runs_in("unified"):
            base = self.baseline(selector, records)
            if base is None:
                continue
            r_base, a_base = recall_at_k(base), hit_accuracy(base)
            r_new, a_new = recall_at_k(records), hit_accuracy(records)
            if None in (r_base, a_base, r_new, a_new):
                continue  # no retrieval hits in one of the runs: A_hit is undefined
            d = decompose(r_base, a_base, r_new, a_new)
            for metric, value in (
                ("retrieval_term", d.retrieval_term),
                ("selection_term", d.selection_term),
                ("interaction_term", d.interaction_term),
                ("delta_acc_ret", d.total),
            ):
                rows.append(self.value("decomposition", selector, cid, metric, value, records))
        return rows

    def trend(self) -> list[ResultRow]:
        points: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
        for selector, _, records in self.runs_in("unified"):
            oracle = self.runs.get((selector, oracle_id(records[0].prompt_view)))
            recall, mrr = recall_at_k(records), mean_reciprocal_rank(records)
            if oracle is None or recall is None or mrr is None:
                continue
            points[selector].append((recall, mrr, accuracy(oracle)))
        rows = []
        for selector, pts in sorted(points.items()):
            acc_orc = [p[2] for p in pts]
            for metric, xs in (
                ("spearman_recall_at_10_vs_acc_orc", [p[0] for p in pts]),
                ("spearman_mrr_vs_acc_orc", [p[1] for p in pts]),
            ):
                try:
                    rho = spearman(xs, acc_orc)
                except ValueError:  # fewer than two points, or one side does not vary
                    continue
                rows.append(
                    ResultRow(
                        table="trend",
                        selector=selector,
                        condition_id=None,
                        metric=metric,
                        value=rho,
                        n=len(pts),
                    )
                )
        return rows

    def gap(self) -> list[ResultRow]:
        rows = []
        for selector, cid, records in self.runs_in("unified"):
            oracle = self.runs.get((selector, oracle_id(records[0].prompt_view)))
            if oracle is None:
                continue
            base, variant = correctness_by_query(records), correctness_by_query(oracle)
            rows.append(self.paired("gap", selector, cid, "acc_orc_minus_acc_ret", base, variant))
        return rows

    def injected(self) -> list[ResultRow]:
        rows = []
        for selector, cid, records in self.runs_in("oracle"):
            groups = (
                ("acc_orc_injected", [r for r in records if r.gold_injected]),
                ("acc_orc_retrieved", [r for r in records if not r.gold_injected]),
            )
            for metric, group in groups:
                if group:
                    rows.append(
                        self.value("injected", selector, cid, metric, accuracy(group), group)
                    )
        return rows

    def sensitivity(self, n_target: int | None = None) -> list[ResultRow]:
        """Flip rate and smallest detectable difference for each oracle view against d0, at
        `n_target` paired queries (default: the run's own n). The mde rows are left out when
        no difference reaches 80% power at that size. Each row's n is the number of queries
        the flip rate was measured on."""
        rows = []
        for selector, cid, records in self.runs_in("oracle"):
            base = self.baseline(selector, records)
            if base is None:
                continue
            counts = fixed_broken(correctness_by_query(base), correctness_by_query(records))
            rate = (counts.fixed + counts.broken) / len(base)
            rows.append(self.value("sensitivity", selector, cid, "discordant_rate", rate, base))
            target = n_target or len(base)
            exact = minimum_detectable_difference(target, rate) if rate > 0 else None
            if exact is None:
                continue
            approx = approx_minimum_detectable_difference(target, rate)
            rows.append(self.value("sensitivity", selector, cid, f"mde_n{target}", exact, base))
            rows.append(
                self.value("sensitivity", selector, cid, f"mde_n{target}_approx", approx, base)
            )
        return rows

    # --- one unpaired number ------------------------------------------------------------------

    @staticmethod
    def value(
        table: str, selector: str, condition_id: str, metric: str, value: float, records: Sequence
    ) -> ResultRow:
        return ResultRow(
            table=table,
            selector=selector,
            condition_id=condition_id,
            metric=metric,
            value=value,
            n=len(records),
        )


def study_tables(
    runs: Sequence[tuple[RunManifest, list[RunRecord]]], seed: int, n_resamples: int = 10_000
) -> dict[str, list[ResultRow]]:
    """Every study table, keyed by name in TABLES order. Pass `global_seed` as `seed`."""
    study = Study(index_runs(runs), seed, n_resamples)
    return {
        "view_effects": study.view_effects(),
        "length_control": study.length_control(),
        "size_effects": study.size_effects(),
        "split_grid": study.split_grid(),
        "fixed_broken": study.fixed_broken(),
        "decomposition": study.decomposition(),
        "trend": study.trend(),
        "gap": study.gap(),
        "injected": study.injected(),
        "sensitivity": study.sensitivity(),
    }
