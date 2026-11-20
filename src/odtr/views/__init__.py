"""Description views (S-3). Owner: WS-A. PLAN.md Phase 3.

Every view is a tool's ToolRet JSON document (`d0`) plus extra keys, serialized the way Tool-REX
serializes its released documents (DEC-7). How each view is built lives in the `views` section of
`configs/base.yaml`.

- Static views (Phase 3a), `views build`: `d0`, `d0_func`, `d0_tags`, `d0_whenlim`, `dfull`
  add Tool-REX `tool_profile` fields; `d0_pad` adds neutral filler up to `dfull`'s length (DEC-8).
- Generated views (Phase 3b), `views generate`: `d0_queries` adds LLM-written example queries;
  `dcon` and `d_errfb` replace the description with an LLM rewrite. Generation reads tool
  documentation only, and a guard refuses any prompt holding a query ID or query text (Rule 3).
  Until the full-catalog run, generated views may cover only some tools (the Rule 8 pilot
  exception); validation reports coverage.

Data built from the test fixtures (`data build --source`) gets placeholder generated views, so
the fixture pipeline has all nine files. Real data never does.
"""

from odtr.views.generation import (
    Generator,
    LeakError,
    LeakGuard,
    MockGenerator,
    assemble,
    failure_cases,
    generate,
    guidelines_prompt,
    parse_description,
    parse_example_queries,
    render,
    rewritten_doc,
    tool_prompt,
    view_text,
)
from odtr.views.static import (
    GENERATED_VIEWS,
    PROFILE_KEYS,
    STATIC_VIEWS,
    build_static_views,
    build_views,
    check_same_tools,
    check_views,
    filler,
    n_words,
    pad_to,
    placeholder_generated_views,
    profile,
    stats_table,
    view_stats,
    with_keys,
)

__all__ = [
    "GENERATED_VIEWS",
    "PROFILE_KEYS",
    "STATIC_VIEWS",
    "Generator",
    "LeakError",
    "LeakGuard",
    "MockGenerator",
    "assemble",
    "build_static_views",
    "build_views",
    "check_same_tools",
    "check_views",
    "failure_cases",
    "filler",
    "generate",
    "guidelines_prompt",
    "n_words",
    "pad_to",
    "parse_description",
    "parse_example_queries",
    "placeholder_generated_views",
    "profile",
    "render",
    "rewritten_doc",
    "stats_table",
    "tool_prompt",
    "view_stats",
    "view_text",
    "with_keys",
]
