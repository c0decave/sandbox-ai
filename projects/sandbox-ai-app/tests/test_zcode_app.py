"""ZCode in the app: in the agent choice (no model list, no effort, no thinking switch), --zcode-enable on the Board's
agent node (a problem for another agent, its reach in the capabilities: account and packages warned), its words in both
languages, the help section ZCode (exported to the web page too), its presets in the category Agents."""
import json
import os
from pathlib import Path

import pytest

from sandbox_ai_app import backend, board as B, guide, help_content, i18n, labels, terminal_text as T, thinking, ui
from sandbox_ai_app import operator_agents
from sandbox_ai_app import web_browser as W

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture(scope="module")
def sai():
    return backend.SandboxAI()


def test_zcode_is_an_agent(sai):
    assert "zcode" in sai.agents and "zcode" in backend.AGENTS and "zcode" in B.AGENTS
    assert "zcode" in backend.TEAM_AGENTS and "zcode" in B.ONE_MODEL_AGENTS
    question = next(q for q in guide.questions("agent") if q.key == "agent")
    assert ("zcode", "ZCode") in question.choices
    assert guide.AGENT_EFFORTS["zcode"] == sai.launcher.AGENT_EFFORTS["zcode"] == ()
    assert T.PROVIDERS["zcode"] == sai.launcher.PROVIDERS["zcode"] == ["api.z.ai"]
    assert ui.HELPER_TITLES["zcode"] == "ZCode" and W.AGENT_NAMES["zcode"] == "ZCode"
    assert operator_agents.COMPANION_COMMANDS["zcode"] == sai.launcher.COMPANION_COMMANDS["zcode"]


def test_zcode_has_no_thinking_switch(sai):
    """--show-thinking is refused for it (the launcher's THINKING_NONE): the app offers no choice and says why."""
    assert "zcode" in sai.launcher.THINKING_NONE and not thinking.available("zcode")
    assert "no setting" in thinking.reason("zcode")


def test_zcode_enable_on_the_board(sai):
    assert "--zcode-enable" in B.KINDS["agent"].options and B.OWNER["--zcode-enable"] == "agent"
    assert labels.OPTION_LABELS["--zcode-enable"][1].startswith("ZCode:")
    assert "--zcode-enable" in backend.GROUPS["Agent"]

    def errors(agent, argv):
        return [p.text for p in B.problems(sai, B.from_argv(sai, agent, argv)) if p.level == "error"]
    assert any("for ZCode only" in text for text in errors("claude", ["--zcode-enable", "catalog"]))
    assert not any("for ZCode only" in text for text in errors("zcode", ["--zcode-enable", "catalog"]))
    board = B.from_argv(sai, "zcode", ["--zcode-enable", "catalog", "--zcode-enable", "packages"])
    assert B.values(board, sai)[1]["--zcode-enable"] == ["catalog", "packages"]
    assert B.to_argv(sai, board).count("--zcode-enable") == 2
    reach = {c.text: c.level for c in B.capabilities(board) if c.area == "reach" and c.text.startswith("ZCode:")}
    assert reach == {"ZCode: catalog turned on (their hosts open)": "info",
                     "ZCode: packages turned on (their hosts open)": "warn"}
    board = B.from_argv(sai, "zcode", ["--zcode-enable", "account"])
    assert any(c.level == "warn" and c.text.startswith("ZCode:") for c in B.capabilities(board) if c.area == "reach")


def test_the_new_words_have_german():
    for key in ("ZCode", "--zcode-enable is for ZCode only.", "ZCode: {features} turned on (their hosts open)"):
        assert key in i18n.TEXTS and i18n.TEXTS[key]["de"]


def test_the_help_has_zcode_in_both_languages():
    sections = {s.id: s for s in help_content.SECTIONS}
    zcode = sections["zcode"]
    for name in ("catalog", "account", "packages", "default-zcode", "coding-zcode", "zcode-local-llm",
                 "docs/ZCODE_REVIEW.md", "api.z.ai=ZAI_API_KEY", "zai-org/ZCode", "--mode yolo"):
        assert name in zcode.body.en and name in zcode.body.de, name
    exported = json.loads((REPO / "sandbox/web/help.json").read_text())
    assert "zcode" in {section["id"] for section in exported["sections"]}


def test_the_presets_are_agents(sai):
    presets = sai.launcher.load_presets_module()
    catalog = presets.catalog()
    for name in ("default-zcode", "coding-zcode", "zcode-local-llm"):
        assert catalog[name]["category"] == "agents" and catalog[name]["agents"] == ["zcode"]
