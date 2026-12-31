"""The web page's lists and long texts (app.js bounded(), app.css .bounded): a notice with a long list, a question, the
folders of an MCP copy and the hosts of an LLM server shared show a few rows and scroll - the page, a card or a toast
never grows with the length of what it lists (user 2026-12-28; the app's widgets.bounded)."""
from pathlib import Path
import re
import shutil

import pytest

from test_web import FAKE_DOM, run_driver

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "sandbox" / "web" / "app.css").read_text()
APP = (ROOT / "sandbox" / "web" / "app.js").read_text()
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def rule(selector):
    found = re.search(r"(?m)^" + re.escape(selector) + r" \{([^}]*)\}", CSS)
    assert found, selector
    return found[1]


def test_the_bounded_room_and_the_question_have_a_height_and_scroll():
    for selector in (".bounded", ".confirm"):
        body = rule(selector)
        assert "max-height:" in body and "overflow: auto" in body, (selector, body)
    assert "white-space: pre-line" in rule(".bounded.text"), "a long text keeps its lines"


def test_the_lists_of_the_mcp_copy_and_the_llm_share_are_bounded():
    assert "const copyPaths = bounded()" in APP, "the folders of a copied MCP server"
    assert re.search(r"targets\.length \? bounded\(table\(\[t\(\"Host\"\)", APP), "the hosts of a shared LLM server"


@NODE
def test_a_notice_with_a_long_list_scrolls_and_a_short_one_does_not(tmp_path):
    source = FAKE_DOM + r"""
const result = {};
const long = vm.runInContext(`notice(${JSON.stringify(Array.from({ length: 40 }, (_, i) => `/workspaces/folder-${i}: not readable`).join("\n"))}, "error")`, context);
result.longRoom = long.children.map(c => c.className || c.tagName);
result.longText = long.textContent.includes("folder-39");
const short = vm.runInContext(`notice("Saved.", "ok")`, context);
result.shortRoom = short.children.map(c => c.className || c.tagName);
console.log(JSON.stringify(result));
"""
    result = run_driver(tmp_path, source, "bounded-notice")
    assert result["longRoom"] == ["bounded text"], result
    assert result["longText"], "the whole list is there, it scrolls"
    assert "bounded text" not in result["shortRoom"], result
