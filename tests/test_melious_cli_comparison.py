"""The Melious CLI compared with sandbox-ai's Melious preset (docs/design/melious-cli-comparison.md): what was adopted
(Claude Code's ANTHROPIC_SMALL_FAST_MODEL; the routing flavors :speed, :price and :eco of a Melious model id read the
plain model's window and listing) and that the comparison names every agent of the Melious CLI with a verdict for each
difference. Recorded answers only: no network, no key."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import test_llm_loop_live as live  # noqa: E402 - its llm module, loaded as the other llm tests do

llm = live.llm
DOC = ROOT / "docs/design/melious-cli-comparison.md"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()


def melious(name="mel"):
    assert llm.main(["add", name, "--provider", "melious", "--model", "gpt-oss-120b"], out=lambda line: None) == 0
    return llm.endpoint(name)


def test_claude_code_gets_every_slot_the_model_pinned_small_fast_model_too():
    """The Melious CLI pins ANTHROPIC_MODEL, the opus, sonnet and haiku slots and ANTHROPIC_SMALL_FAST_MODEL (the name
    older Claude Code releases read for background and agent-spawn calls: left unset it routes to whatever the server
    maps to haiku, a 404 where the server has no such model). sandbox-ai had all but the last."""
    found = melious()
    env = llm.claude_environment(found, "gpt-oss-120b")
    slots = ("ANTHROPIC_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL",
             "ANTHROPIC_DEFAULT_HAIKU_MODEL", "ANTHROPIC_SMALL_FAST_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL")
    assert {env[name] for name in slots} == {"gpt-oss-120b"}
    # unchanged: the base URL without /v1, the token and an explicitly empty key, no non-essential traffic
    assert env["ANTHROPIC_BASE_URL"] == "https://api.melious.ai" and env["ANTHROPIC_API_KEY"] == ""
    assert env["ANTHROPIC_AUTH_TOKEN"] == llm.PLACEHOLDER and env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] == "1"


def test_listed_name_strips_a_melious_routing_flavor_and_only_there():
    found = melious()
    assert llm.listed_name(found, "gpt-oss-120b") == "gpt-oss-120b"
    for flavor in ("speed", "price", "eco"):
        assert llm.listed_name(found, f"gpt-oss-120b:{flavor}") == "gpt-oss-120b"
    # not a flavor: a model id of another provider's own colon (Ollama's tag, OpenRouter's :free) is the id
    assert llm.listed_name(found, "qwen2.5-coder:7b") == "qwen2.5-coder:7b"
    assert llm.listed_name(found, "gpt-oss-120b:high") == "gpt-oss-120b:high"
    assert llm.listed_name(found, ":eco") == ":eco" and llm.listed_name(found, None) is None
    assert llm.main(["add", "box", "--kind", "ollama", "--url", "http://127.0.0.1:11434"], out=lambda line: None) == 0
    local = llm.endpoint("box")
    assert llm.listed_name(local, "llama3:eco") == "llama3:eco", "only Melious has routing flavors"
    assert llm.main(["add", "orx", "--provider", "openrouter", "--model", "meta-llama/llama:free"],
                    out=lambda line: None) == 0
    assert llm.listed_name(llm.endpoint("orx"), "meta-llama/llama:free") == "meta-llama/llama:free"


def test_a_flavored_model_is_told_the_window_of_the_plain_one(monkeypatch):
    """`--llm mel:glm-5.3:eco`: the listing holds glm-5.3 only, so the agent was told no window at all (the Pi page of
    the Melious docs warns of the same: a flavored id borrows another entry's numbers)."""
    found = melious()
    a = argparse.Namespace(llm="mel:gpt-oss-120b:eco", agent="opencode", no_provider_defaults=True, llm_addresses=[])
    listing = (["gpt-oss-120b"], {"gpt-oss-120b": 128000}, "server")
    monkeypatch.setattr(llm, "server_models", lambda a_, f_: listing)
    monkeypatch.setattr(llm, "context_window", lambda *args, **kwargs: None)
    monkeypatch.setattr(llm, "loaded_context", lambda *args, **kwargs: None)
    assert llm.start_context(a, found, "gpt-oss-120b") == 128000
    assert llm.start_context(a, found, "gpt-oss-120b:eco") == 128000
    contexts, _outputs = llm.model_limits(a, found, ["gpt-oss-120b:eco", "gpt-oss-120b"])
    assert contexts["gpt-oss-120b:eco"] == contexts["gpt-oss-120b"] == 128000


def test_the_comparison_is_there_and_says_adopted_or_why_not():
    text = DOC.read_text()
    for agent in ("Claude Code", "Codex", "OpenCode", "Pi", "Mistral Vibe"):
        assert f"## {agent}" in text, agent
    assert "Not adopted" in text and "Adopted" in text and "melious.ai/docs/cli" in text
    for item in ("ANTHROPIC_SMALL_FAST_MODEL", "API_TIMEOUT_MS", "supportsDeveloperRole", "temperature = 0.2",
                 "wire_api", "VIBE_HOME", "routing flavor", "billing_cost"):
        assert item in text, item
    assert not re.search(r"sk-mel-[A-Za-z0-9]{8}", text), "no key, not even a shaped one"
