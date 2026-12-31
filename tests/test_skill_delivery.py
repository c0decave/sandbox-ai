"""The sandbox-ai skill reaches every agent sandbox-ai starts - current, at the place that agent reads its skills (user
2026-12-29: "verifizieren dass der sandbox-ai skill ... korrekt an alle agents ausgeliefert wird"; memory
skill-always-current). Through the real entry point (./sandbox-ai, live_fakes.Host: Podman faked, the sandbox's
read-only HOME mounts copied out by FAKE_PODMAN_KEEP): what each agent finds there is the text scripts/gen_skills.py
writes from the source now.

READS is where each harness itself looks, from its own source at the version sandbox-ai builds (not from kits.LAYOUT:
a LAYOUT that moved away from it fails here). The skill audit found the agents beside the lead (--with) without a skill
of their own; each now gets its own as sandbox-ai-AGENT (kits.stage_companion_skills), at a start and when added live
where its folder is mounted. A resumed session gets the skill of the sandbox-ai that resumes it (a fresh read-only
mount over its kept HOME, never a copy left in it); a start on an older host says so and offers that host's update."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_fakes  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gen = load("gen_skills_for_delivery", "scripts/gen_skills.py")
kits = load("kits_for_skill_delivery", "sandbox/kits.py")

# Where each harness reads its user (global) skills - each from its own source at the version its Containerfile pins
# (skill audit 2026-12-29; the Mac's images checked live for claude, codex and qwen).
READS = {
    "claude": ".claude/skills",            # Claude Code: personal skills ~/.claude/skills
    "codex": ".agents/skills",             # Codex 0.174.0: user skills $HOME/.agents/skills
    "opencode": ".config/opencode/skills",  # OpenCode 1.19.6 docs/skills: global ~/.config/opencode/skills
    "opencode2": ".config/opencode/skills",  # OpenCode 2.5.1: the same global configuration folders
    "hermes": ".agents/skills",            # Hermes 0.23.6: skills.external_dirs, sandbox-ai's managed config (hermes.py)
    "dsh": ".agents/skills",               # @deepseek-ai/dsh-skill-filesystem 0.3.0-rc.1: join(agentsHome, "skills")
    "qwen": ".qwen/skills",                # Qwen Code 0.29.5 docs/features/skills.md: ~/.qwen/skills (wins over ~/.agents)
    "goose": ".agents/skills",             # Goose 1.62.0 crates/goose/src/skills/mod.rs global_skills_dir()
    "openhands": ".agents/skills",         # openhands-sdk 1.69.0 skills/skill.py USER_SKILLS_DIRS[0]
    "nanobot": ".nanobot/workspace/skills",  # nanobot-ai 0.5.0: its workspace's skills/ (sandbox-ai's workspace)
    "letta": ".letta/skills",              # Letta Code 0.34.93 getGlobalSkillsDir(): ~/.letta + "skills"
    "pi": ".agents/skills",                # Pi 1.8.0: user skills ~/.agents/skills
    "omp": ".agents/skills",               # oh-my-pi 19.4.7 src/discovery/agents.ts: .agents/skills, user home
    "vibe": ".agents/skills",              # mistral-vibe 3.2.1 vibe/core/paths/_agents_home.py: ~/.agents/skills
    "zcode": ".agents/skills",             # ZCode v4.0.0 adapters/src/skills/roots.ts: ~/.zcode and ~/.agents skills
}


def current(agent):
    """The skill AGENT gets, as scripts/gen_skills.py writes it from the source now."""
    return gen.render(agents=[agent])[f"sandbox/builtin/{agent}/skills/sandbox-ai/SKILL.md"]


@pytest.fixture(scope="module")
def host(tmp_path_factory):
    made = live_fakes.Host(tmp_path_factory.mktemp("delivery") / "host")
    made.add_image(*(f"localhost/{agent}-sandbox:latest" for agent in kits.AGENTS))
    return made


def kept_start(host, tmp_path, agent, *options, env=None):
    """The HOME mounts the sandbox of `sandbox-ai AGENT OPTIONS` got (FAKE_PODMAN_KEEP's home/) and the podman run."""
    kept = tmp_path / f"kept-{agent}-{len(list(tmp_path.iterdir()))}"
    done = host.run(agent, "--no-tmux", "--no-auth", *options,
                    env={"FAKE_PODMAN_RUN": "0:0", "FAKE_PODMAN_KEEP": str(kept), **(env or {})})
    assert done.returncode == 0, done.stderr[-3000:]
    live_fakes.wait_kept(kept)
    return kept / "home"


def test_every_agent_has_a_place_it_reads():
    assert set(READS) == set(kits.AGENTS), "an agent sandbox-ai starts without the place its harness reads skills"


@pytest.mark.parametrize("agent", sorted(READS))
def test_every_agent_reads_the_current_skill_where_its_harness_looks(host, tmp_path, agent):
    home = kept_start(host, tmp_path, agent)
    skill = home / READS[agent] / "sandbox-ai" / "SKILL.md"
    assert skill.is_file(), sorted(str(p.relative_to(home)) for p in home.glob("**/SKILL.md"))
    assert skill.read_text(encoding="utf-8") == current(agent)
    assert f"## {kits.AGENT_NAMES[agent]} in this sandbox" in skill.read_text(encoding="utf-8")


COMPANIONS = [("claude", other) for other in sorted(READS) if other != "claude"] + [
    ("goose", "codex"),     # one folder (~/.agents/skills) for both
    ("codex", "claude"),
    ("opencode", "claude"),  # OpenCode reads ~/.claude/skills too
]


@pytest.mark.parametrize("lead, other", COMPANIONS)
def test_an_agent_beside_the_lead_reads_its_own_current_skill(host, tmp_path, lead, other):
    """--with OTHER: OTHER finds its own skill (sandbox-ai-OTHER, named and described as its) where it reads, the lead
    its own `sandbox-ai` as before - never one name twice where an agent reads more than its own folder."""
    home = kept_start(host, tmp_path, lead, "--with", other)
    assert (home / READS[lead] / "sandbox-ai" / "SKILL.md").read_text(encoding="utf-8") == current(lead)
    found = home / READS[other] / f"sandbox-ai-{other}" / "SKILL.md"
    assert found.is_file(), sorted(str(p.relative_to(home)) for p in home.glob("**/SKILL.md"))
    text = found.read_text(encoding="utf-8")
    assert text == kits.companion_skill_text(current(other), other)
    assert text.startswith(f"---\nname: sandbox-ai-{other}\ndescription: For {kits.AGENT_NAMES[other]} ")
    assert f"## {kits.AGENT_NAMES[other]} in this sandbox" in text
    assert not (home / READS[other] / "sandbox-ai" / "SKILL.md").is_file() or READS[other] == READS[lead]


def test_without_the_default_kit_no_agent_gets_it(host, tmp_path):
    """--no-default-kit leaves the built-in skill out (docs/guide/reference.md): the companions' too."""
    home = kept_start(host, tmp_path, "claude", "--no-default-kit", "--with", "codex")
    assert not list(home.glob("**/sandbox-ai*/SKILL.md")) if home.is_dir() else True


def podman_runs(host):
    return [call for call in host.calls() if call[:1] == ["run"] and "--pod" in call]


def test_a_resumed_session_reads_the_current_skill_not_a_copy_in_its_kept_home(host, tmp_path):
    """A kept HOME may hold an old copy (a file the agent or an older sandbox-ai left at the place): the resume mounts
    the current skill read-only over it - after the HOME's own mount, so it lies on top."""
    stale = {".claude/skills/sandbox-ai/SKILL.md": "---\nname: sandbox-ai\ndescription: stale\n---\nold\n"}
    kept_start(host, tmp_path, "claude", "--name", "kept-one", env={"FAKE_PODMAN_WRITE_HOME": json.dumps(stale)})
    kept = tmp_path / "resumed"
    done = host.run("resume", "kept-one", env={"FAKE_PODMAN_RUN": "0:0", "FAKE_PODMAN_KEEP": str(kept)})
    # (the fakes' tmux runs no terminal: the resumed session ends at once, after its sandbox got its mounts)
    assert "restarting stopped session kept-one" in done.stderr, done.stderr[-3000:]
    assert "added    .claude/skills/sandbox-ai/SKILL.md" in done.stderr, "the planted copy is shown to the human"
    live_fakes.wait_kept(kept)
    assert (kept / "home/.claude/skills/sandbox-ai/SKILL.md").read_text(encoding="utf-8") == current("claude")
    run = podman_runs(host)[-1]
    mounts = [arg for arg in run if arg.startswith("type=bind,")]
    home_mount = next(i for i, arg in enumerate(mounts) if ",dst=/root," in arg)
    skills = next(i for i, arg in enumerate(mounts) if ",dst=/root/.claude/skills," in arg)
    assert home_mount < skills and ",ro" in mounts[skills]
    home_source = mounts[home_mount].split("src=", 1)[1].split(",dst=", 1)[0]
    assert (Path(home_source) / ".claude/skills/sandbox-ai/SKILL.md").read_text() == stale[
        ".claude/skills/sandbox-ai/SKILL.md"], "the kept HOME's copy is there, under the mount"


# --- an agent added to a running sandbox (agents add) -------------------------------------------------------------

def run_record(tmp_path, lead, kinds):
    session = tmp_path / "session"
    staging = session / "kits"
    for kind in kinds:
        (staging / kind).mkdir(parents=True)
    (staging / "skills" / "sandbox-ai").mkdir(parents=True, exist_ok=True)
    return {"agent": lead, "session_dir": str(session),
            "kits_live": {"agent": lead, "staging": str(staging),
                          "kinds": {kind: f"/root/{kits.LAYOUT[lead][kind]}" for kind in kinds}}}


def test_an_agent_added_live_gets_its_skill_where_the_run_mounts_its_folder(tmp_path):
    agents_live = load("agents_live_for_skill_delivery", "sandbox/agents_live.py")
    record = run_record(tmp_path / "a", "goose", ["skills"])
    assert agents_live.companion_skill_live(record, "codex") == "live"
    text = (Path(record["kits_live"]["staging"]) / "skills/sandbox-ai-codex/SKILL.md").read_text()
    assert text == kits.companion_skill_text(current("codex"), "codex")
    # Claude Code reads ~/.claude/skills, which a Goose run does not mount: its restart with --with claude gives it.
    assert agents_live.companion_skill_live(record, "claude") == "restart"
    assert not (Path(record["kits_live"]["staging"]) / "companion-claude").exists()
    # A run without kit folders (--no-default-kit, an older sandbox-ai): nothing.
    assert agents_live.companion_skill_live({"agent": "goose", "session_dir": str(tmp_path)}, "codex") is None
    planted = run_record(tmp_path / "b", "goose", ["skills"])
    planted["kits_live"]["staging"] = str(tmp_path / "elsewhere")
    assert agents_live.companion_skill_live(planted, "codex") is None, "only the run's own kit folder"


# --- a start on another host ----------------------------------------------------------------------------------------

def test_a_start_on_an_older_host_says_its_skill_is_that_versions_and_offers_its_update(tmp_path):
    """hosts run HOST -- AGENT ... (the app's and the web's start there too): the host's own sandbox-ai stages the
    skill. One older than this one is said before the start - nobody to ask (no terminal): one line, the start goes
    on; on a terminal its update is asked (update_offered, as for the other features an older host lacks)."""
    here = live_fakes.Host(tmp_path / "here")
    assert here.run("hosts", "add", "nas", "u@nas").returncode == 0
    status = Path(here.env.get("XDG_CACHE_HOME") or here.home / ".cache") / "sandbox-ai" / "hosts-status.json"
    status.parent.mkdir(parents=True, exist_ok=True)
    status.write_text(json.dumps({"nas": {"name": "nas", "version": "0.2.80", "kind": "user",
                                          "checked": int(time.time()), "ssh": "u@nas", "port": 22}}))
    done = here.run("hosts", "run", "nas", "--", "claude", "--dry-run")
    said = " ".join(done.stderr.split())
    assert "nas: sandbox-ai 0.2.80 there is older than this machine's" in said, done.stderr[-2000:]
    assert "the sandbox gets the sandbox-ai skill and the features of 0.2.80" in said
    assert "sandbox-ai hosts update nas" in said
    other = here.run("hosts", "run", "nas", "--", "list", "--json")  # not a start: nothing said
    assert "older than this machine's" not in other.stderr


def test_the_older_host_check_offers_the_update_on_a_terminal(monkeypatch):
    hosts = load("hosts_for_skill_delivery", "sandbox/hosts.py")
    monkeypatch.setattr(hosts, "older_than", lambda name, since, *a, **k: "0.2.80")
    asked, said = [], []
    monkeypatch.setattr(hosts, "update_offered", lambda name, message, **k: asked.append(message) or True)
    fixes = hosts.FIXES()
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    assert hosts.skill_older("nas", ["claude", "--mode", "high"], out=said.append) is True
    assert "sandbox-ai skill" in asked[0] and not said
    assert hosts.skill_older("nas", ["resume", "web"], out=said.append) is True
    assert hosts.skill_older("nas", ["net", "allow", "web"], out=said.append) is False and len(asked) == 2
    assert hosts.skill_older("local", ["claude"], out=said.append) is False
    monkeypatch.setattr(hosts, "older_than", lambda name, since, *a, **k: None)  # the same or newer: nothing
    assert hosts.skill_older("nas", ["claude"], out=said.append) is False and len(asked) == 2 and not said
    assert set(hosts.agent_commands()) == set(kits.AGENTS)


def test_the_skill_source_is_what_the_agents_get():
    """The generated files the starts copy are the source's (gen_skills --check): what this file compares with."""
    assert gen.differing(gen.render()) == []
    assert all((kits.BUILTIN / agent / "skills/sandbox-ai/SKILL.md").read_text(encoding="utf-8") == current(agent)
               for agent in kits.AGENTS)
    assert os.access(ROOT / "scripts/gen_skills.py", os.R_OK)


def test_an_mcp_servers_sandbox_gets_no_skill_and_a_helper_does():
    """An MCP server's sandbox runs no agent (kits_apply: no kits, no skill); a helper (--helper) is an agent in a
    sandbox of its own and gets its skill as any start."""
    from types import SimpleNamespace
    s = load("sandbox_for_skill_delivery", "sandbox/agent_sandbox.py")
    assert not s.kits_apply(SimpleNamespace(probe=False, mcp_socket_dir="/run/mcp", helper_of=None))
    assert s.kits_apply(SimpleNamespace(probe=False, mcp_socket_dir="/run/mcp", helper_of="web"))
    assert not s.kits_apply(SimpleNamespace(probe=True, mcp_socket_dir=None, helper_of=None))
