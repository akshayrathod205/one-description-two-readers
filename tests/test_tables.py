"""Tests for odtr.analysis.tables on synthetic runs whose answers are worked out by hand.

Every synthetic condition walks the same shuffled order of the 30 queries (positions 0-29),
so each run's outcomes are blocks of positions (`odtr.analysis.synthetic`, steps 1-4).
For DEFAULT_CONDITIONS:

    run                        correct    hits       other
    unified/d0/bm25            1-12       0-17       error at 0
    unified/dfull/bm25         0-10       0-21
    unified/d0/qwen3-emb       0-12       0-18
    unified/dfull/qwen3-emb    0-11       0-20
    split/d0+dfull/qwen3-emb   0-14       0-19
    oracle/d0                  1-20                  parse failure at 0; injected 22-29
    oracle/dfull               0-16
    oracle/d0_pad              0-18

The counts below follow from this table, whatever the seed.
"""

from __future__ import annotations

import math

import pytest

from odtr.analysis.scoring import load_complete_runs
from odtr.analysis.stats import approx_minimum_detectable_difference, minimum_detectable_difference
from odtr.analysis.synthetic import DEFAULT_CONDITIONS, SyntheticCondition, write_synthetic_runs
from odtr.analysis.tables import TABLES, Study, index_runs, study_tables

SEED = 1
RESAMPLES = 2_000  # enough for the interval tests, and fast


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    runs_dir = tmp_path_factory.mktemp("runs")
    write_synthetic_runs(runs_dir, DEFAULT_CONDITIONS, seed=SEED)
    return study_tables(load_complete_runs(runs_dir), seed=SEED, n_resamples=RESAMPLES)


def get(rows, condition_id, metric, selector="synthetic"):
    [row] = [
        r
        for r in rows
        if (r.selector, r.condition_id, r.metric) == (selector, condition_id, metric)
    ]
    return row


def test_every_table_is_returned(study):
    assert tuple(study) == TABLES


# --- H1: view effects ------------------------------------------------------------------------


def test_view_effect_on_the_oracle_pool(study):
    row = get(study["view_effects"], "oracle/dfull", "delta_acc_orc")
    assert row.value == pytest.approx(-0.1)  # 17/30 - 20/30: 1 fixed, 4 broken
    assert row.p_value == pytest.approx(0.375)  # 2 * (C(5,0) + C(5,1)) / 2**5
    assert row.n == 30
    assert row.ci_low <= row.value <= row.ci_high


def test_view_effects_on_the_retrieved_pool(study):
    acc = get(study["view_effects"], "unified/dfull/bm25", "delta_acc_ret")
    assert acc.value == pytest.approx(-1 / 30)  # 1 fixed, 2 broken
    assert acc.p_value == pytest.approx(1.0)
    recall = get(study["view_effects"], "unified/dfull/bm25", "delta_recall_at_10")
    assert recall.value == pytest.approx(4 / 30)  # hits 0-17 -> 0-21: 4 fixed, 0 broken
    assert recall.p_value == pytest.approx(0.125)  # 2 / 2**4


def test_view_effects_compare_on_the_same_retriever(study):
    recall = get(study["view_effects"], "unified/dfull/qwen3-emb", "delta_recall_at_10")
    assert recall.value == pytest.approx(2 / 30)  # against unified/d0/qwen3-emb, not BM25


def test_d0_is_the_baseline_not_a_row(study):
    conditions = {r.condition_id for r in study["view_effects"]}
    assert "oracle/d0" not in conditions and "unified/d0/bm25" not in conditions


def test_length_control(study):
    row = get(study["length_control"], "oracle/dfull", "delta_acc_orc_vs_d0_pad")
    assert row.value == pytest.approx(-2 / 30)  # 0-16 against 0-18: 2 broken
    assert row.p_value == pytest.approx(0.5)


# --- Fixed/broken and the decomposition ------------------------------------------------------


def test_fixed_broken_at_each_stage(study):
    rows = study["fixed_broken"]
    oracle = {m: get(rows, "oracle/dfull", f"oracle_{m}").value for m in ("fixed", "broken")}
    assert oracle == {"fixed": 1, "broken": 4}
    assert get(rows, "oracle/dfull", "oracle_both_right").value == 16
    assert get(rows, "oracle/dfull", "oracle_both_wrong").value == 9
    assert get(rows, "unified/dfull/bm25", "end_to_end_fixed").value == 1
    assert get(rows, "unified/dfull/bm25", "end_to_end_broken").value == 2
    assert get(rows, "unified/dfull/bm25", "retrieval_fixed").value == 4
    assert get(rows, "unified/dfull/bm25", "retrieval_broken").value == 0


def test_decomposition(study):
    rows = study["decomposition"]
    terms = {
        m: get(rows, "unified/dfull/bm25", m).value
        for m in ("retrieval_term", "selection_term", "interaction_term", "delta_acc_ret")
    }
    # R 18/30 -> 22/30, A_hit 12/18 -> 11/22
    assert terms["retrieval_term"] == pytest.approx(4 / 30 * 12 / 18)
    assert terms["selection_term"] == pytest.approx(18 / 30 * (11 / 22 - 12 / 18))
    assert terms["interaction_term"] == pytest.approx(4 / 30 * (11 / 22 - 12 / 18))
    assert terms["delta_acc_ret"] == pytest.approx(-1 / 30)
    parts = terms["retrieval_term"] + terms["selection_term"] + terms["interaction_term"]
    assert parts == pytest.approx(terms["delta_acc_ret"])


# --- Trend, gap, injected gold ----------------------------------------------------------------


def test_trend(study):
    # Points (Recall@10, Acc_orc): d0/bm25 (18, 20), dfull/bm25 (22, 17), d0/qwen (19, 20),
    # dfull/qwen (21, 17), all /30. Ranks x 1,4,2,3 and y 3.5,1.5,3.5,1.5: rho = -4/sqrt(20).
    row = get(study["trend"], None, "spearman_recall_at_10_vs_acc_orc")
    assert row.value == pytest.approx(-4 / math.sqrt(20))
    assert row.n == 4
    # With the gold tool ranked first on every hit, MRR equals Recall@10 here.
    assert get(study["trend"], None, "spearman_mrr_vs_acc_orc").value == pytest.approx(row.value)


def test_gap(study):
    row = get(study["gap"], "unified/d0/bm25", "acc_orc_minus_acc_ret")
    assert row.value == pytest.approx(8 / 30)  # oracle 1-20 against unified 1-12
    assert row.p_value == pytest.approx(2 / 2**8)
    qwen = get(study["gap"], "unified/d0/qwen3-emb", "acc_orc_minus_acc_ret")
    assert qwen.value == pytest.approx(7 / 30)  # 8 fixed (13-20), 1 broken (0)
    assert qwen.p_value == pytest.approx(2 * (1 + 9) / 2**9)


def test_injected_and_naturally_retrieved_gold(study):
    rows = study["injected"]
    injected = get(rows, "oracle/d0", "acc_orc_injected")
    retrieved = get(rows, "oracle/d0", "acc_orc_retrieved")
    assert (injected.value, injected.n) == (0.0, 8)
    assert retrieved.value == pytest.approx(20 / 22) and retrieved.n == 22
    # A run with no injected gold has only the second row.
    assert {r.metric for r in rows if r.condition_id == "oracle/dfull"} == {"acc_orc_retrieved"}


# --- H3: the 2x3 grid -------------------------------------------------------------------------


def test_split_grid(study):
    rows = study["split_grid"]
    assert get(rows, "split/d0+dfull/qwen3-emb", "acc_ret").value == pytest.approx(0.5)
    assert get(rows, "unified/d0/qwen3-emb", "acc_ret").value == pytest.approx(13 / 30)
    assert get(rows, "unified/dfull/qwen3-emb", "mean_prompt_tokens").value == 500
    vs_d0 = get(rows, "split/d0+dfull/qwen3-emb", "delta_acc_ret_vs_unified_d0")
    assert vs_d0.value == pytest.approx(2 / 30) and vs_d0.p_value == pytest.approx(0.5)
    vs_dfull = get(rows, "split/d0+dfull/qwen3-emb", "delta_acc_ret_vs_unified_dfull")
    assert vs_dfull.value == pytest.approx(3 / 30) and vs_dfull.p_value == pytest.approx(0.25)
    tokens = get(rows, "split/d0+dfull/qwen3-emb", "delta_prompt_tokens_vs_unified_dfull")
    assert tokens.value == 0  # synthetic prompts all have 500 tokens
    # BM25 cells are not in the grid: it is built on the split cells' retriever.
    assert not any(r.condition_id.endswith("/bm25") for r in rows)


# --- H2: model size on the API subset --------------------------------------------------------


def test_size_effects_need_api_subset_runs(study):
    assert study["size_effects"] == []


def test_size_effects_compare_every_selector_on_the_api_subset(tmp_path):
    write_synthetic_runs(tmp_path, DEFAULT_CONDITIONS, seed=SEED, selectors=("qwen",), split="test")
    api = (
        SyntheticCondition("oracle", prompt_view="d0", n_correct=9),
        SyntheticCondition("oracle", prompt_view="dfull", n_correct=7),
    )
    write_synthetic_runs(
        tmp_path, api, seed=SEED, n_per_category=5, selectors=("api",), split="api_subset"
    )
    rows = study_tables(load_complete_runs(tmp_path), seed=SEED, n_resamples=RESAMPLES)
    effects = [r for r in rows["size_effects"] if r.condition_id == "oracle/dfull"]
    assert {r.selector for r in effects} == {"api", "qwen"}
    assert all(r.n == 15 for r in effects)  # the Qwen3 run restricted to the API's 15 queries
    assert get(effects, "oracle/dfull", "delta_acc_orc", selector="api").value == pytest.approx(
        -2 / 15
    )


def test_tables_are_deterministic(tmp_path):
    write_synthetic_runs(tmp_path, DEFAULT_CONDITIONS, seed=SEED)
    runs = load_complete_runs(tmp_path)
    assert study_tables(runs, seed=SEED, n_resamples=500) == study_tables(
        runs, seed=SEED, n_resamples=500
    )


# --- Sensitivity (E-D1) ------------------------------------------------------------------------


def test_sensitivity_at_the_runs_own_size(study):
    rows = study["sensitivity"]
    rate = get(rows, "oracle/dfull", "discordant_rate")
    assert rate.value == pytest.approx(5 / 30) and rate.n == 30  # 1 fixed + 4 broken
    # At 30 queries no difference is detectable with 80% power, so there is no mde row.
    assert not any(r.metric.startswith("mde") for r in rows if r.condition_id == "oracle/dfull")


def test_sensitivity_at_a_target_size(tmp_path):
    write_synthetic_runs(tmp_path, DEFAULT_CONDITIONS, seed=SEED)
    rows = Study(index_runs(load_complete_runs(tmp_path)), seed=SEED).sensitivity(n_target=600)
    exact = get(rows, "oracle/dfull", "mde_n600")
    assert exact.value == pytest.approx(minimum_detectable_difference(600, 5 / 30))
    assert exact.n == 30  # the flip rate was measured on 30 queries
    approx = get(rows, "oracle/dfull", "mde_n600_approx")
    assert approx.value == pytest.approx(approx_minimum_detectable_difference(600, 5 / 30))
