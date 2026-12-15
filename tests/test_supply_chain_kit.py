"""The built-in kit `supply-chain`: sandbox-ai's own (nothing vendored), off unless a start names it, a skill for every
agent, its SKILL.md valid and short, pinned by kit.json, and named in the skills review as not third-party."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sandbox"))
sys.path.insert(0, str(ROOT / "tests"))
import kits as k  # noqa: E402

SPEC = importlib.util.spec_from_file_location("sandbox_agent_for_supply_chain_kit", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)

AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot",
          "letta", "pi", "omp", "vibe", "zcode")
KIT = k.BUILTIN_KITS / "supply-chain"
SKILL = KIT / "skills/supply-chain/SKILL.md"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    home = tmp_path / "host"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for name in ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "CODEX_HOME",
                 "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)
    return home


def args(tmp_path, agent, *options):
    a = s.parse_args([agent, "--workspace", str(tmp_path / "work"), "--no-auth", *options])
    s.validate(a)
    return a


def test_kit_json_says_it_is_sandbox_ais_own_and_off_by_default():
    document = json.loads((KIT / "kit.json").read_text())
    assert document["name"] == "supply-chain" and document["origin"] == "sandbox-ai"
    assert "upstream" not in document                        # nothing is vendored
    assert document["agents"] == list(AGENTS) and document["default"] == "off"
    assert document["skills"] == {"supply-chain": "skills/supply-chain"}
    assert "supply-chain" not in k.default_kits()
    assert (KIT / "README.md").read_text().strip().startswith("supply-chain (sandbox-ai's own")


def test_the_skill_is_pinned_by_its_hash_and_nothing_else_is_in_the_kit():
    document = json.loads((KIT / "kit.json").read_text())
    assert set(document["files"]) == {"skills/supply-chain/SKILL.md"}
    assert document["files"]["skills/supply-chain/SKILL.md"]["sha256"] == hashlib.sha256(SKILL.read_bytes()).hexdigest()
    present = {path.relative_to(KIT).as_posix() for path in KIT.rglob("*") if path.is_file()}
    markers = {f"{agent}/{k.SHARED_SKILLS_MARKER}" for agent in AGENTS}
    assert present == set(document["files"]) | {"kit.json", "README.md", "NOTICE"} | markers
    assert not [path for path in KIT.rglob("*") if path.is_symlink()]


def test_the_skill_is_valid_short_and_says_what_matters():
    text = SKILL.read_text()
    match = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", text)
    assert match and match.group(1) == "supply-chain" and 0 < len(match.group(2)) <= 1024
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", match.group(1))
    assert len(text.splitlines()) < 200
    for word in ("lockfile", "provenance", "GitHub Actions", "install script", "typosquat", "maintainer", "vendored",
                 "reproducib", "sandbox-ai supply-chain check", "package guard", "pull_request_target", "40-hex"):
        assert word.lower() in text.lower(), word
    assert "cannot" in text and "host" in text                # the agent cannot run the host command
    assert not re.search(r"[\U0001F300-\U0001FAFF☀-➿]", text)   # no emojis


def test_every_agent_gets_the_skill_when_the_kit_is_named(tmp_path):
    for agent in AGENTS:
        assert (KIT / agent / k.SHARED_SKILLS_MARKER).is_file(), agent
        assert k.shared_skills(KIT / agent) == KIT / "skills"
        plan = s.kit_plan(args(tmp_path, agent, "--kit", "supply-chain"))
        assert "supply-chain" in plan["entries"]["skills"], agent


def test_the_kit_is_not_in_a_start_that_does_not_name_it(tmp_path):
    for agent in AGENTS:
        plan = s.kit_plan(args(tmp_path, agent))
        assert "supply-chain" not in plan["entries"]["skills"], agent
        assert "supply-chain" in k.available_kits(agent) and "supply-chain" in k.builtin_kits(agent)


def test_the_kit_stays_unchanged_for_the_hidden_text_exemption():
    import kits_live
    entry = KIT / "skills/supply-chain"
    assert kits_live.is_builtin_entry(entry) and kits_live.builtin_unchanged(entry)


def test_the_review_names_it_as_sandbox_ais_own():
    review = (ROOT / "docs/skills-review.md").read_text()
    assert "## supply-chain" in review
    row = next(line for line in review.splitlines() if line.startswith("| supply-chain |"))
    assert "sandbox-ai's own" in row and "not third-party" in row
