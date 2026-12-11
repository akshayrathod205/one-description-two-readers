"""`d_errfb` (PLAN.md Phase 3b): the DEC-6 run's dev failures become rewriting guidelines.
This is the one generation step that reads queries (Rule 3): dev only. See `odtr.views`."""

from __future__ import annotations

from odtr.contracts import RunRecord, SplitRow, ViewRow
from odtr.views.generation import LeakError, render

# --- Error-feedback guidelines (Phase 3b, d_errfb) --------------------------------------------


def failure_cases(
    records: list[RunRecord], dev: list[SplitRow], d0: dict[str, ViewRow], locked_ids: set[str]
) -> list[dict[str, str]]:
    """The DEC-6 run's failures, as (request, chosen tool, correct tool) cases. Rule 3: only dev
    records from the `d0` prompt view on the oracle pool; refuses any test or api_subset query."""
    texts = {r.query_id: r.text for r in dev}
    cases = []
    for rec in records:
        if rec.split != "dev" or rec.query_id in locked_ids or rec.query_id not in texts:
            raise LeakError(f"{rec.query_id} is not a dev query; d_errfb reads dev only (Rule 3)")
        if rec.prompt_view != "d0" or rec.pool_type != "oracle":
            raise ValueError(f"{rec.run_id}: DEC-6 failures come from d0 on the oracle pool")
        if rec.correct:
            continue
        chosen = d0.get(rec.parsed_tool_id) if rec.parsed_tool_id else None
        gold = d0[rec.gold_ids[0]]
        cases.append(
            {
                "request": texts[rec.query_id],
                "chosen": chosen.text if chosen else "(no valid tool chosen)",
                "correct": gold.text,
                "category": rec.category,
            }
        )
    return cases


def balanced_cases(cases: list[dict[str, str]], n: int) -> list[dict[str, str]]:
    """At most `n` cases, taken in turn from each category (categories in name order, cases in
    their given order), so no category fills the prompt because of how query IDs sort. A
    category that runs out leaves its turns to the others."""
    by_cat: dict[str, list[dict[str, str]]] = {}
    for c in cases:
        by_cat.setdefault(c["category"], []).append(c)
    queues = [by_cat[k] for k in sorted(by_cat)]
    shown: list[dict[str, str]] = []
    i = 0
    while len(shown) < n and any(i < len(q) for q in queues):
        shown += [q[i] for q in queues if i < len(q)][: n - len(shown)]
        i += 1
    return shown


def guidelines_prompt(template: str, cases: list[dict[str, str]], max_cases: int = 50) -> str:
    """The one step that reads queries (Rule 3): dev failures only, at most `max_cases`, balanced
    across categories (`balanced_cases`)."""
    blocks = [
        f"Case {i}\nRequest: {c['request']}\nPicked: {c['chosen']}\nCorrect: {c['correct']}"
        for i, c in enumerate(balanced_cases(cases, max_cases), 1)
    ]
    return render(template, failures="\n\n".join(blocks))
