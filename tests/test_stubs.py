"""Unit tests for stub behaviour that the real implementations must preserve."""

import pytest

from odtr.contracts import ToolRexRow, ToolRow, ViewRow
from odtr.selection import parse_output
from odtr.views import build_views, check_same_tools

CANDIDATES = [("t1", "get_weather"), ("t2", "search_news"), ("t3", "Search_News_v2")]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("get_weather", "t1"),  # exact match
        ("  `get_weather`\n", "t1"),  # backticks and whitespace
        ('"search_news"', "t2"),  # quoted
        ("GET_WEATHER", "t1"),  # unique case-insensitive match
        ("send_email", None),  # not a candidate
        ("", None),  # empty output
        ("get_weather or search_news", None),  # names two tools
    ],
)
def test_parse_output_proposed_dec9_rule(raw, expected):
    assert parse_output(raw, CANDIDATES)[1] == expected


def test_views_keep_tool_set_identical():
    tools = [
        ToolRow(tool_id="t1", name="a", category="web", d0_text="Does a."),
        ToolRow(tool_id="t2", name="b", category="code", d0_text="Does b. More."),
    ]
    rex = [
        ToolRexRow(tool_id="t1", function_desc="f", tags=["x"], when_to_use="w", limitations=None)
    ]
    views = build_views(tools, rex)
    assert len(views) == 9
    pad = {r.tool_id: r.n_words for r in views["d0_pad"]}
    full = {r.tool_id: r.n_words for r in views["dfull"]}
    assert pad == full  # d0_pad is length-matched to dfull


def test_rule8_detects_renamed_tool():
    a = [ViewRow(tool_id="t1", name="a", text="x", n_words=1)]
    b = [ViewRow(tool_id="t1", name="renamed", text="x", n_words=1)]
    with pytest.raises(ValueError, match="Rule 8"):
        check_same_tools({"d0": a, "dfull": b})
