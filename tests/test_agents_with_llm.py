"""Other agents in a run: a team's member on a workspace whose project file is for the lead's agent, a member that
reaches the lead's model server past Tor the way the lead does (2026-11-28, a Tor research run with a local model),
and other agents in a run with its own model server (--llm): helpers and companions on that server, or - the human's
choice, asked first - with their own provider.
"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pytest

from live_fakes import Host, ROOT


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_agents_with_llm", "agent_sandbox.py")
team = load("team_agents_with_llm", "team.py")


# --- a member of another agent than the project file's -------------------------------------------------------------

PROJECT = {"version": 1, "agent": "opencode", "mode": "low", "options": [
    "--dns", "--allow-host", "example.org", "--model", "big-model", "--opencode2-enable", "updates",
    "--no-provider-defaults"], "agent_args": ["--continue"], "rules": {"version": 1, "http": []}}


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    work = tmp_path / "work"
    work.mkdir()
    path = work / s.CONFIG_NAME
    path.write_text(json.dumps(PROJECT))
    s.trust_config(path)
    return work


def test_a_plain_start_of_another_agent_is_refused_with_what_helps(project):
    with pytest.raises(ValueError) as refused:
        s.load_project_config(s.parse_args(["codex", "--workspace", str(project)]))
    text = str(refused.value)
    assert "is for opencode" in text and "sandbox-ai opencode" in text and "sandbox-ai codex --no-config" in text
    assert "sandbox-ai team add-member TEAM codex" in text


def test_a_member_of_another_agent_takes_the_project_settings_and_leaves_the_agents_own(project, capsys):
    a = s.parse_args(["codex", "--workspace", str(project), "--team-member", "t1"])
    _path, document = s.load_project_config(a)
    assert document["agent"] == "codex" and document["agent_args"] == []
    assert document["mode"] == "low" and document["rules"] == PROJECT["rules"]
    kept = document["options"]
    assert "--dns" in kept and "--no-provider-defaults" in kept and "example.org" in " ".join(kept)
    assert "--model" not in " ".join(kept) and "--opencode2-enable" not in " ".join(kept)
    said = capsys.readouterr().err
    assert "team member codex" in said and "project file of opencode" in said
    assert "--model big-model" in said and "its agent arguments" in said


def test_a_member_never_gets_more_than_the_file_gives_its_own_agent(project):
    """The member's merged options are the lead's without the agent's own: the mode, the rules, the network."""
    lead = s.parse_args(["opencode", "--workspace", str(project)])
    _p, lead_doc = s.load_project_config(lead)
    member = s.parse_args(["codex", "--workspace", str(project), "--team-member", "t1"])
    _p, member_doc = s.load_project_config(member)
    merged_lead = s.parse_args(s.merge_config(["opencode", "--workspace", str(project)], lead, lead_doc))
    merged_member = s.parse_args(s.merge_config(["codex", "--workspace", str(project), "--team-member", "t1"],
                                                member, member_doc))
    for key in ("dns", "allow_host", "no_provider_defaults", "allow_tcp", "allow_host_port", "offline", "vpn",
                "llm", "egress_all_allow", "presets"):
        assert getattr(merged_member, key) == getattr(merged_lead, key), key
    assert member_doc["mode"] == lead_doc["mode"] and member_doc["rules"] == lead_doc["rules"]
    assert set(member_doc["options"]) <= set(lead_doc["options"])


def test_the_team_marks_every_members_start_and_no_project_file_sets_the_mark():
    data = {"name": "t1", "lead": "opencode", "members": ["opencode", "codex"], "workspace": "/w", "options": [],
            "roles": {}, "member_options": {}}
    for agent in data["members"]:
        argv = team.launcher_argv(data, agent)
        assert argv[argv.index("--team-member") + 1] == "t1"
    assert "--team-member" in s.CONFIG_FORBIDDEN and "--team-member" in team.TEAM_CHOSEN


# --- what a member takes from its lead's run -----------------------------------------------------------------------

def lead_record(*options):
    return {"start_options": list(options)}


@pytest.fixture
def llm_store(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    llm = load("llm_agents_with_llm", "llm.py")
    store = {"version": 1, "endpoints": {
        "macbook": {"kind": "lmstudio", "url": "http://192.168.50.20:1234", "model": "qwen3-coder"},
        "local": {"kind": "ollama", "url": "http://127.0.0.1:11434", "model": "qwen3"}}}
    llm.save_store(store)
    return llm


def test_a_member_takes_the_way_past_tor_to_the_same_server_and_nothing_more(llm_store):
    data = {"name": "t1", "lead": "opencode", "members": ["opencode"], "options": ["--mode", "medium"],
            "vpn": "tor-test", "sessions": {"opencode": "tor-ransom-research"}}
    record = lead_record("--llm", "macbook", "--vpn", "tor-test", "--vpn-bypass-tcp", "192.168.50.20:1234",
                         "--vpn-bypass-tcp", "192.168.50.5:22", "--allow-host", "lead.example", "--model", "x")
    taken = team.lead_inherited(data, record)
    # What the lead's work needs is carried (--allow-host); the lead agent's own (--model) is not; of its ways past
    # Tor exactly the one to its LLM server.
    assert taken == ["--llm", "macbook", "--allow-host", "lead.example", "--vpn-bypass-tcp", "192.168.50.20:1234"]
    words = team.inherited_words(data, taken, "tor-ransom-research")
    assert "--vpn tor-test" in words and "--vpn-bypass-tcp 192.168.50.20:1234" in words
    assert "one more sandbox that can use it" in words


def test_a_member_of_a_loopback_server_takes_the_host_ports_way_and_the_lead_s_parameters(llm_store):
    data = {"name": "t1", "lead": "claude", "members": ["claude"], "options": [], "vpn": "tor",
            "sessions": {"claude": "lead"}}
    record = lead_record("--llm=local", "--llm-param", "temperature=0.2", "--vpn-bypass-host-ports",
                         "--no-provider-defaults")
    assert team.lead_inherited(data, record) == ["--llm", "local", "--llm-param", "temperature=0.2",
                                                 "--no-provider-defaults", "--vpn-bypass-host-ports"]
    # What the team's options give already is not given twice; a member's own --llm decides the way past Tor.
    data["options"] = ["--llm", "local"]
    assert team.lead_inherited(data, record) == ["--llm-param", "temperature=0.2", "--no-provider-defaults",
                                                 "--vpn-bypass-host-ports"]
    record = lead_record("--llm", "macbook", "--vpn-bypass-tcp", "192.168.50.20:1234")
    assert team.lead_inherited({**data, "options": []}, record, llm="local") == ["--llm", "macbook"]


# --- end to end: the user's session, a team made of it, a member added ---------------------------------------------

@pytest.fixture
def research(monkeypatch):
    """A running session "tor-ransom-research" of OpenCode on a workspace whose trusted project file is for
    OpenCode, led a team "trr" made of it (as team from-session leaves it); HOST's user, the fakes on PATH."""
    short = Path(tempfile.mkdtemp(prefix="awl-", dir="/tmp"))
    host = Host(short)
    host.add_image(*[f"localhost/{agent}-sandbox:latest" for agent in ("opencode", "codex", "opencode2")])
    state = host.home / ".local/state/sandbox-ai/sessions/tor-ransom-research"
    for folder in ("home", "tmux", "session"):
        (state / folder).mkdir(parents=True)
    supervisor = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", "agent_sandbox.py",
                                   "--tmux-socket-dir", str(state / "tmux")])
    options = ["--backend", "podman", "--no-provider-defaults"]
    (state / "session.json").write_text(json.dumps({
        "agent": "opencode", "options": options, "agent_args": [], "backend": "podman",
        "workspace": str(host.workspace), "cwd": str(host.workspace), "created": "2026-11-28T01:00:00Z",
        "pod": "agent-session-tor-ransom-research", "name": "tor-ransom-research", "pid": supervisor.pid,
        "started": "2026-11-28T01:00:01Z"}))
    run = host.runtime / "sandbox-ai/runs/session-tor-ransom-research"
    run.mkdir(parents=True)
    host.lead_run = run
    host.write_run = lambda start_options: (run / "run.json").write_text(json.dumps({
        "run": "session-tor-ransom-research", "agent": "opencode", "kind": "agent", "backend": "podman",
        "name": "tor-ransom-research", "pid": supervisor.pid, "start": "tor-ransom-research",
        "workspace": str(host.workspace), "session": "agent-session-tor-ransom-research",
        "session_dir": str(state / "session"), "agent_home": str(state / "home"), "mcp_live": True,
        "mcp_servers": ["team-trr"], "mode": {"name": "medium", "refuses": []}, "companions": [],
        "start_options": start_options}))
    host.write_run(options)
    project = host.workspace / s.CONFIG_NAME
    project.write_text(json.dumps({"version": 1, "agent": "opencode", "options": ["--no-provider-defaults"]}))
    monkeypatch.setenv("XDG_CONFIG_HOME", host.env["XDG_CONFIG_HOME"])
    s.trust_config(project)
    teams = host.home / ".local/state/sandbox-ai/teams/trr"
    (teams / "board").mkdir(parents=True)
    (teams / "team.json").write_text(json.dumps({
        "version": 1, "name": "trr", "members": ["opencode"], "lead": "opencode", "workspace": str(host.workspace),
        "options": ["--mode", "medium"], "vpn": None, "member_vpn": {}, "shared_openvpn": False, "roles": {},
        "member_options": {}, "created": "2026-11-28T01:00:02Z", "live_members": True,
        "sessions": {"opencode": "tor-ransom-research"}, "from_session": "tor-ransom-research"}))
    (teams / "board" / "members.json").write_text(json.dumps({"team": "trr", "lead": "opencode",
                                                              "members": ["opencode"]}))
    yield host
    supervisor.kill()
    supervisor.wait()
    shutil.rmtree(short, ignore_errors=True)


def test_e2e_a_codex_member_joins_on_a_workspace_whose_project_file_is_for_opencode(research):
    done = research.run("team", "add-member", "trr", "codex", "--dry-run", "--json",
                        env={"SANDBOX_AI_NO_AUTO_BUILD": "1"})
    assert "Traceback" not in done.stderr, done.stderr
    assert done.returncode == 0, done.stdout + done.stderr
    assert "is for opencode" not in done.stdout + done.stderr
    assert json.loads(done.stdout)["dry_run"] is True


def test_e2e_a_member_takes_the_leads_way_past_tor_to_its_model_server(research):
    assert research.run("vpn", "add", "tor-test", "--tor").returncode == 0
    assert research.run("llm", "add", "macbook", "--kind", "lmstudio", "--url", "http://192.168.50.20:1234",
                        "--model", "qwen3-coder").returncode == 0
    research.add_image("localhost/sandbox-ai-tor:latest")
    record = json.loads((research.home / ".local/state/sandbox-ai/teams/trr/team.json").read_text())
    record["vpn"] = "tor-test"
    (research.home / ".local/state/sandbox-ai/teams/trr/team.json").write_text(json.dumps(record))
    research.write_run(["--backend", "podman", "--llm", "macbook", "--vpn", "tor-test", "--vpn-bypass-tcp",
                        "192.168.50.20:1234", "--no-provider-defaults"])
    done = research.run("team", "add-member", "trr", "opencode2", "--dry-run", "--json",
                        env={"SANDBOX_AI_NO_AUTO_BUILD": "1"})
    assert "Traceback" not in done.stderr, done.stderr
    assert done.returncode == 0, done.stdout + done.stderr
    result = json.loads(done.stdout)
    assert result["inherited"] == ["--backend", "podman", "--llm", "macbook", "--no-provider-defaults",
                                   "--vpn-bypass-tcp", "192.168.50.20:1234"]
    assert "takes from its lead tor-ransom-research: --vpn tor-test --backend podman --llm macbook " \
           "--no-provider-defaults --vpn-bypass-tcp 192.168.50.20:1234" in " ".join(result["notes"])
    assert "lies in your local network" not in done.stdout + done.stderr


def test_e2e_a_member_that_cannot_start_says_whose_start_it_is(research):
    research.write_run(["--backend", "podman", "--allow-tcp", "nonsense"])
    record = json.loads((research.home / ".local/state/sandbox-ai/teams/trr/team.json").read_text())
    record["options"] = ["--mode", "medium", "--allow-tcp", "nonsense"]
    (research.home / ".local/state/sandbox-ai/teams/trr/team.json").write_text(json.dumps(record))
    done = research.run("team", "add-member", "trr", "codex", "--dry-run", env={"SANDBOX_AI_NO_AUTO_BUILD": "1"})
    assert done.returncode != 0
    assert "the new member trr-codex would not start" in done.stdout + done.stderr
    assert "the lead tor-ransom-research runs on unchanged" in done.stdout + done.stderr


def test_e2e_a_team_of_two_agents_starts_on_a_workspace_whose_project_file_is_for_one_of_them(research):
    done = research.run("team", "start", "--dry-run", "t2", "--agents", "opencode,codex", "-w",
                        str(research.workspace), env={"SANDBOX_AI_NO_AUTO_BUILD": "1"})
    assert "Traceback" not in done.stderr, done.stderr
    assert done.returncode == 0, done.stdout + done.stderr
    assert "t2-codex would start" in done.stdout


# --- item 1: a helper on the run's LLM server ------------------------------------------------------------------------

HELPER_PLAN = Path(__file__).resolve().parent / "helper_plan.py"
AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta",
          "pi", "omp", "vibe", "zcode")


@pytest.fixture
def served(tmp_path):
    """A fake host with every agent's image, an LM Studio on this host's loopback (lm) and one at an address of the
    local network (macbook), a Tor profile (tor) and an OpenAI-compatible server without the Messages API (plain)."""
    host = Host(tmp_path)
    host.add_image(*[f"localhost/{agent}-sandbox:latest" for agent in AGENTS], "localhost/sandbox-ai-tor:latest")
    for name, kind, url in (("lm", "lmstudio", "http://127.0.0.1:1234"),
                            ("macbook", "lmstudio", "http://192.168.50.20:1234"),
                            ("plain", "openai-compatible", "http://127.0.0.1:8000")):
        # (plain: no API translation either - Claude Code is not usable there: the refusals these tests are for)
        done = host.run("llm", "add", name, "--kind", kind, "--url", url, "--model", "qwen3-coder",
                        *(["--translate", "never"] if name == "plain" else []))
        assert done.returncode == 0, done.stderr
    assert host.run("vpn", "add", "tor", "--tor").returncode == 0
    return host


def helper_plans(host, *argv, lead="opencode", debug=False):
    """The start's dry run (in a process of its own, its arguments kept) and each helper's sandbox as its MCP server
    starts it, as a dry run: {"lead": plan, "helpers": {name: {"argv", "status", "stderr", "plan"}}}. DEBUG: in debug
    mode (the notes of what worked said too: a risk you chose)."""
    done = subprocess.run([sys.executable, str(HELPER_PLAN), str(ROOT), json.dumps(
        [lead, "--dry-run", "--workspace", str(host.workspace), *argv]), str(host.directory / "helpers")],
        env={**host.env, "SANDBOX_AI_NO_AUTO_BUILD": "1", **({"SANDBOX_AI_DEBUG": "1"} if debug else {})},
        capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout), done.stderr


def test_a_helper_uses_the_runs_server_and_reaches_no_provider_of_its_own(served):
    found, said = helper_plans(served, "--llm", "lm", "--helper", "codex")
    lead = found["lead"]
    (helper,) = found["helpers"].values()
    assert helper["status"] == 0, helper["stderr"]
    plan, argv = helper["plan"], helper["argv"]
    assert argv[argv.index("--llm") + 1] == "lm:qwen3-coder" and "--no-provider-defaults" in argv
    assert argv[-4:] == ["--agent-option", "--profile", "--agent-option", "sandbox-ai-llm"]
    # The same network as the lead's own start on that server, without the lead's provider: no provider host at all.
    assert plan["host_ports"] == lead["host_ports"] == [1234]
    assert plan["allow_tcp"] == lead["allow_tcp"] == []
    assert plan["https_hosts"] == [] and "api.openai.com" not in json.dumps(plan["https_hosts"])
    assert plan["auth_mode"] == "none" and plan["auth_copies"] == []
    assert plan["telemetry"]["level"] == "off"
    assert plan["llm"]["model"] == "qwen3-coder" and plan["llm"]["config"].endswith("sandbox-ai-llm.config.toml")
    assert [item["where"] for item in lead["agents_models"]] == ["local: lm:qwen3-coder", "local: lm:qwen3-coder"]


@pytest.mark.parametrize("agent", AGENTS)
def test_every_harness_can_help_on_an_lm_studio(served, agent):
    lead = "opencode" if agent != "opencode" else "claude"
    found, _said = helper_plans(served, "--llm", "lm", "--helper", agent, lead=lead)
    (helper,) = found["helpers"].values()
    assert helper["status"] == 0, helper["stderr"]
    assert helper["plan"]["auth_mode"] == "none" and helper["plan"]["https_hosts"] == []
    assert helper["plan"]["llm"]["name"] == "lm"


def test_a_helper_behind_the_runs_tor_reaches_the_server_the_way_the_lead_does(served):
    found, _said = helper_plans(served, "--llm", "macbook", "--vpn", "tor", "--vpn-bypass-tcp", "192.168.50.20:1234",
                                "--vpn-bypass-tcp", "192.168.50.5:22", "--helper", "codex")
    (helper,) = found["helpers"].values()
    argv = helper["argv"]
    assert argv[argv.index("--vpn") + 1] == "tor" and argv[argv.index("--vpn-check") + 1] == "stop"
    bypass = [argv[i + 1] for i, word in enumerate(argv) if word == "--vpn-bypass-tcp"]
    assert bypass == ["192.168.50.20:1234"], "exactly the server's address, nothing more of the lead's"
    assert helper["status"] == 0, helper["stderr"]
    assert "lies in your local network" not in helper["stderr"]


def test_a_helper_takes_the_runs_mode_and_model_and_its_own_model_when_named(served):
    found, said = helper_plans(served, "--llm", "lm", "--mode", "low", "--helper", "qwen", "--llm-for",
                               "qwen=gemma-3", "--yes")
    assert "LM Studio unloads qwen3-coder when gemma-3 loads" in said and "(--yes)" in said
    (helper,) = found["helpers"].values()
    argv = helper["argv"]
    assert argv[argv.index("--mode") + 1] == "low" and argv[argv.index("--llm") + 1] == "lm:gemma-3"
    assert [item["where"] for item in found["lead"]["agents_models"]] == ["local: lm:qwen3-coder", "local: lm:gemma-3"]


@pytest.mark.parametrize("mode", ["high", "paranoid"])
def test_the_strict_modes_refuse_the_server_itself(served, mode):
    done = served.run("opencode", "--dry-run", "--workspace", str(served.workspace), "--mode", mode, "--llm", "lm",
                      "--helper", "codex", env={"SANDBOX_AI_NO_AUTO_BUILD": "1"})
    assert done.returncode != 0 and "--llm lm" in done.stderr


def test_another_model_on_a_one_model_server_is_not_loaded_without_your_word(served):
    done = subprocess.run([sys.executable, str(HELPER_PLAN), str(ROOT), json.dumps(
        ["opencode", "--dry-run", "--workspace", str(served.workspace), "--llm", "lm", "--helper", "qwen",
         "--llm-for", "qwen=gemma-3"]), str(served.directory / "helpers")],
        env={**served.env, "SANDBOX_AI_NO_AUTO_BUILD": "1"}, capture_output=True, text=True, timeout=600)
    assert done.returncode != 0
    assert "LM Studio unloads qwen3-coder when gemma-3 loads" in done.stderr
    assert "the run's model qwen3-coder (--helper qwen), or gemma-3 anyway with --yes" in done.stderr


# --- item 1b: the human decides - a helper with its own provider ----------------------------------------------------

@pytest.fixture
def chosen(llm_store, tmp_path, monkeypatch):
    """In this process: the LLM store of llm_store (plain: an OpenAI-compatible server without /v1/messages), the
    terminal's answers ANSWERS (None: no terminal), what was asked and warned."""
    store = llm_store.load_store()
    store["endpoints"]["plain"] = {"kind": "openai-compatible", "url": "http://127.0.0.1:8000", "model": "qwen3",
                                   "translate": "never"}  # (no API translation: Claude Code cannot use it)
    llm_store.save_store(store)
    work = tmp_path / "w"
    work.mkdir()
    state = {"answers": [], "asked": [], "warned": []}

    def question(text, choices):
        state["asked"].append((text, dict(choices)))
        return state["answers"].pop(0) if state["answers"] else None
    monkeypatch.setattr(s, "OTHER_AGENT_QUESTION", question)
    monkeypatch.setattr(s, "warner", lambda warn=None: state["warned"].append)

    def parse(*argv):
        return s.parse_args([*argv, "--workspace", str(work)])
    state["parse"] = parse
    return state


def test_claude_that_cannot_use_the_server_is_refused_without_a_terminal_with_every_way_out(chosen):
    a = chosen["parse"]("opencode", "--llm", "plain", "--helper", "claude")
    with pytest.raises(ValueError) as refused:
        s.other_agent_llm(a, "claude", "helper")
    text = str(refused.value)
    assert text.startswith("Claude Code cannot be added to this run: the run uses the LLM server plain (--llm) and "
                           "keeps every cloud provider out; Claude Code speaks only the Anthropic Messages API")
    assert "What works: an agent that can (codex, qwen, goose, pi, omp, vibe, zcode): --helper codex" in text
    assert "Claude Code with its own provider, your choice: --helper claude --llm-for claude=provider" in text


def test_on_a_terminal_claude_that_cannot_use_the_server_is_offered_its_own_provider(chosen):
    a = chosen["parse"]("opencode", "--llm", "plain", "--helper", "claude")
    chosen["answers"] = ["p"]
    assert s.other_agent_llm(a, "claude", "helper") == {"on": "provider"}
    text, choices = chosen["asked"][-1]
    assert set(choices) == {"p", "c"}, "no way on the server it cannot use"
    assert "would use its own provider (api.anthropic.com" in text and "although this run uses the local LLM server "                                                                       "plain" in text
    assert any("(you chose it)" in line for line in chosen["warned"])


@pytest.mark.parametrize("answer, expected", [("p", {"on": "provider"}),
                                              ("l", {"on": "server", "llm": "lm:qwen3-coder", "model": "qwen3-coder"}),
                                              ("c", "cancelled")])
def test_the_three_answers_to_the_provider_question(chosen, answer, expected):
    store = s.load_llm_module().load_store()
    store["endpoints"]["lm"] = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen3-coder"}
    s.load_llm_module().save_store(store)
    a = chosen["parse"]("opencode", "--llm", "lm", "--helper", "codex", "--llm-for", "codex=provider")
    chosen["answers"] = [answer]
    if expected == "cancelled":
        with pytest.raises(ValueError, match="Codex was not added \\(cancelled\\)"):
            s.other_agent_llm(a, "codex", "helper")
    else:
        assert s.other_agent_llm(a, "codex", "helper") == expected
    text, choices = chosen["asked"][-1]
    assert set(choices) == {"p", "l", "c"} and "add it on lm instead" in choices["l"]
    assert "Codex would use its own provider (api.openai.com, chatgpt.com, auth.openai.com): what it reads of this " \
           "workspace and what you tell it goes to that provider" in text


def test_without_a_terminal_the_explicit_option_is_the_choice_and_behind_tor_it_says_what_the_login_means(chosen):
    a = chosen["parse"]("opencode", "--llm", "local", "--helper", "codex", "--llm-for", "codex=provider")
    a.vpn = "tor"
    assert s.other_agent_llm(a, "codex", "helper") == {"on": "provider"}
    (said,) = [line for line in chosen["warned"] if "its own provider" in line]
    assert "with your account's login" in said and "no longer anonymous towards it" in said
    assert "refuses Tor exits will not work" in said and "(--llm-for: your choice)" in said


def test_a_companion_never_brings_its_provider_into_the_leads_sandbox(chosen):
    a = chosen["parse"]("opencode", "--llm", "local", "--with", "claude", "--llm-for", "claude=provider")
    with pytest.raises(ValueError) as refused:
        s.other_agent_llm(a, "claude", "companion")
    text = str(refused.value)
    assert "lives in the lead's own sandbox, which this run keeps closed to every cloud provider" in text
    assert "--helper claude --llm-for claude=provider" in text and "--with claude" in text


def test_a_companion_whose_model_needs_an_option_of_its_command_is_sent_to_a_sandbox_of_its_own(chosen):
    a = chosen["parse"]("opencode", "--llm", "local", "--with", "codex")
    with pytest.raises(ValueError, match="--profile.*What works: Codex as a helper in a sandbox of its own on local: "
                                         "--helper codex"):
        s.other_agent_llm(a, "codex", "companion")
    assert s.other_agent_llm(a, "claude", "companion")["llm"] == "local:qwen3"


def test_offline_says_there_is_no_model_at_all(chosen):
    a = chosen["parse"]("opencode", "--offline", "--helper", "codex")
    a.helper_definitions = {}
    with pytest.raises(ValueError, match="this run is --offline - no network at all, so no model for another agent"):
        s.add_helpers(a)


def test_llm_for_needs_a_run_with_its_server_and_an_agent_of_it(chosen):
    with pytest.raises(ValueError, match="this start has no --llm"):
        s.check_llm_for(chosen["parse"]("opencode", "--helper", "codex", "--llm-for", "codex=x"))
    with pytest.raises(ValueError, match="codex is no agent --with or --helper of this start"):
        s.check_llm_for(chosen["parse"]("opencode", "--llm", "local", "--llm-for", "codex=x"))
    with pytest.raises(ValueError, match="--llm-for AGENT=MODEL\\|provider"):
        s.llm_for(chosen["parse"]("opencode", "--llm-for", "nobody=x"))


def test_the_strict_modes_refuse_a_helper_with_its_own_provider():
    modes = s.MODES
    a = s.parse_args(["opencode", "--llm", "lm", "--helper", "codex", "--llm-for", "codex=provider"])
    found = [given for given, _why in modes.widening(s.launcher_namespace(), a, "high")]
    assert "--llm-for codex=provider" in found


def test_a_helper_with_its_own_provider_gets_its_hosts_and_login_in_its_own_sandbox_only(served):
    found, said = helper_plans(served, "--llm", "lm", "--no-provider-defaults", "--helper", "codex", "--llm-for",
                               "codex=provider", "--yes", debug=True)  # (the provider you chose: a note, debug mode)
    (helper,) = found["helpers"].values()
    assert "--llm" not in helper["argv"] and helper["status"] == 0, helper["stderr"]
    assert "api.openai.com" in json.dumps(helper["plan"]["https_hosts"])
    assert helper["plan"]["auth_mode"] != "none"
    assert found["lead"]["https_hosts"] == [], "the lead's sandbox reaches no provider, as before"
    assert [item["where"] for item in found["lead"]["agents_models"]] == [
        "local: lm:qwen3-coder", "its provider: api.openai.com, chatgpt.com, auth.openai.com"]
    assert "would use its own provider" in said and "(--yes)" in said


# --- `agents add` while a run with --llm goes on --------------------------------------------------------------------

@pytest.fixture
def llm_run(monkeypatch):
    """A running session "web" of OpenCode with --llm lm (an LM Studio on this host's loopback) on HOST, as the
    research fixture makes one; plain: an OpenAI-compatible server without the Messages API."""
    short = Path(tempfile.mkdtemp(prefix="awr-", dir="/tmp"))
    host = Host(short)
    host.add_image(*[f"localhost/{agent}-sandbox:latest" for agent in AGENTS])
    for name, kind, url in (("lm", "lmstudio", "http://127.0.0.1:1234"), ("plain", "openai-compatible",
                                                                          "http://127.0.0.1:8000")):
        assert host.run("llm", "add", name, "--kind", kind, "--url", url, "--model", "qwen3-coder",
                        *(["--translate", "never"] if name == "plain" else [])).returncode == 0
    state = host.home / ".local/state/sandbox-ai/sessions/web"
    for folder in ("home", "tmux", "session"):
        (state / folder).mkdir(parents=True)
    supervisor = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", "agent_sandbox.py",
                                   "--tmux-socket-dir", str(state / "tmux")])
    run = host.runtime / "sandbox-ai/runs/session-web"
    run.mkdir(parents=True)

    def make(server="lm"):
        options = ["--backend", "podman", "--llm", server, "--session", "web"]
        (state / "session.json").write_text(json.dumps({
            "agent": "opencode", "options": options, "agent_args": [], "backend": "podman",
            "workspace": str(host.workspace), "cwd": str(host.workspace), "created": "2026-11-28T01:00:00Z",
            "pod": "agent-session-web", "name": "web", "pid": supervisor.pid, "started": "2026-11-28T01:00:01Z"}))
        (run / "run.json").write_text(json.dumps({
            "run": "session-web", "agent": "opencode", "kind": "agent", "backend": "podman", "name": "web",
            "pid": supervisor.pid, "start": "web", "workspace": str(host.workspace), "session": "agent-session-web",
            "session_dir": str(state / "session"), "agent_home": str(state / "home"), "mcp_live": True,
            "mcp_servers": [], "mode": {"name": "medium", "refuses": []}, "companions": [], "llm": server,
            "image_agents": ["claude", "codex", "opencode"], "rule_hooks": False, "start_options": options,
            "agents_models": [{"agent": "opencode", "kind": "lead", "where": f"local: {server}:qwen3-coder",
                               "llm": f"{server}:qwen3-coder"}]}))
    host.make = make
    make()
    yield host
    supervisor.kill()
    supervisor.wait()
    shutil.rmtree(short, ignore_errors=True)


def agents(host, *argv):
    done = host.run("agents", *argv, env={"SANDBOX_AI_NO_AUTO_BUILD": "1"})
    assert "Traceback" not in done.stderr, done.stderr
    return done, json.loads(done.stdout) if done.stdout.strip().startswith("{") else None


def test_e2e_agents_add_a_helper_on_the_runs_server_its_dry_run_says_where_its_model_runs(llm_run):
    done, answer = agents(llm_run, "add", "web", "codex", "--helper", "--dry-run", "--json")
    assert done.returncode == 0 and answer["where"] == "local: lm:qwen3-coder", done.stdout + done.stderr
    assert "(its model: local: lm:qwen3-coder)" in answer["message"]
    # (the provider you chose: a note of what worked - said with --debug)
    done, answer = agents(llm_run, "add", "web", "codex", "--helper", "--provider", "--dry-run", "--json", "--debug")
    assert done.returncode == 0 and answer["where"].startswith("its provider: api.openai.com"), done.stdout
    assert "would use its own provider" in done.stderr and "(--llm-for: your choice)" in done.stderr


def test_e2e_agents_add_another_model_on_lm_studio_is_asked_or_refused_with_yes_named(llm_run):
    done, answer = agents(llm_run, "add", "web", "qwen", "--helper", "--model", "gemma-3", "--dry-run", "--json")
    assert done.returncode == 1 and "LM Studio unloads qwen3-coder when gemma-3 loads" in answer["error"]
    assert "sandbox-ai agents add web qwen --helper" in answer["error"] and "--yes" in answer["error"]
    done, answer = agents(llm_run, "add", "web", "qwen", "--helper", "--model", "gemma-3", "--yes", "--dry-run",
                          "--json")
    assert done.returncode == 0 and answer["where"] == "local: lm:gemma-3", done.stdout


def test_e2e_agents_add_claude_on_a_server_it_cannot_use_names_every_way_out(llm_run):
    llm_run.make("plain")
    done, answer = agents(llm_run, "add", "web", "claude", "--helper", "--dry-run", "--json")
    assert done.returncode == 1
    text = answer["error"]
    # (a dry run never asks, 0.2.48: it says why the server does not do, the question a start would ask, and the
    # options that answer it)
    assert "Claude Code cannot use plain: " in text and "Anthropic Messages API" in text
    assert "Claude Code would use its own provider" in text and "a dry run asks nothing" in text
    assert "sandbox-ai agents add web codex --helper" in text
    assert "sandbox-ai agents add web claude --helper --provider" in text
    listed = agents(llm_run, "list", "web", "--json")[1]
    offer = listed["can"]["llm"]
    assert offer["server"] == "plain" and offer["model"] == "qwen3-coder" and offer["models"][0] == "qwen3-coder"
    assert "claude" not in offer["helper"] and "codex" in offer["helper"]
    assert "Anthropic Messages API" in offer["why"]["claude"]
    assert listed["agents"][0]["where"] == "local: plain:qwen3-coder"


def test_e2e_a_companion_added_live_on_the_runs_server_opens_no_provider_host(llm_run):
    done, answer = agents(llm_run, "add", "web", "claude", "--dry-run", "--json")
    assert done.returncode == 0 and answer["opened"] == [], done.stdout + done.stderr
    # Codex's model is an option of its command: its own terminal's command carries it (a call from the lead's shell
    # at a start would not: --with codex is sent to a helper there).
    done, answer = agents(llm_run, "add", "web", "codex", "--dry-run", "--json")
    assert done.returncode == 0 and answer["opened"] == [], done.stdout + done.stderr
    done, answer = agents(llm_run, "add", "web", "codex", "--model", "x", "--json")
    assert done.returncode == 1 and "add --helper" in answer["error"]


# --- a team's member: on the lead's server, or its own provider -----------------------------------------------------

def test_a_member_with_its_own_provider_leaves_the_teams_server_and_its_way_past_tor():
    data = {"name": "t1", "lead": "opencode", "members": ["opencode", "codex"], "workspace": "/w",
            "options": ["--mode", "medium", "--llm", "macbook", "--llm-param", "temperature=0.2", "--no-llm-profile",
                        "--vpn-bypass-tcp", "192.168.50.20:1234", "--vpn-bypass-host-ports", "--dns"],
            "roles": {}, "member_options": {}, "member_provider": ["codex"]}
    assert team.member_launcher_options(data, "codex") == ["--mode", "medium", "--dns"]
    assert team.member_launcher_options(data, "opencode") == data["options"]


def test_e2e_a_member_with_its_own_provider_is_said_and_takes_nothing_of_the_leads_server(research):
    assert research.run("llm", "add", "macbook", "--kind", "lmstudio", "--url", "http://192.168.50.20:1234",
                        "--model", "qwen3-coder").returncode == 0
    research.write_run(["--backend", "podman", "--llm", "macbook", "--no-provider-defaults"])
    done = research.run("team", "add-member", "trr", "codex", "--provider", "--dry-run", "--json",
                        env={"SANDBOX_AI_NO_AUTO_BUILD": "1"})
    assert "Traceback" not in done.stderr, done.stderr
    assert done.returncode == 0, done.stdout + done.stderr
    result = json.loads(done.stdout)
    assert result["inherited"] == ["--backend", "podman"], "nothing of the lead's server, nor its " \
                                                            "--no-provider-defaults"
    assert result["where"] == "its provider: api.openai.com, chatgpt.com, auth.openai.com"
    notes = " ".join(result["notes"])
    assert "codex would use its own provider" in notes and "uses the local LLM server macbook" in notes
    assert "(--provider: your choice)" in notes
    plain = research.run("team", "add-member", "trr", "codex", "--dry-run", "--json",
                         env={"SANDBOX_AI_NO_AUTO_BUILD": "1"})
    assert json.loads(plain.stdout)["where"] == "local: macbook"


def test_a_live_companions_command_carries_what_its_model_needs():
    al = load("agents_live_for_llm_test", "agents_live.py")
    text = al.script_text("codex", {}, "web", (), ["--profile", "sandbox-ai-llm"])
    assert text.rstrip().endswith("exec codex --profile sandbox-ai-llm")


def test_a_member_is_never_less_restricted_than_its_lead_and_takes_what_its_work_needs(llm_store, tmp_path):
    """The rule (team.NOT_CARRIED): every narrowing option of the lead's run is carried; what its work needs too;
    the lead agent's own, its logins, its own parts, the team's own choice and one start's words are not."""
    rules = tmp_path / "rules.json"
    narrowing = ["--workspace-ro", "--hide", ".env", "--offline", "--rules", str(rules), "--budget", "5",
                 "--telemetry", "strict", "--privacy-check", "always", "--no-config", "--no-auth", "--canaries",
                 "credentials", "--mode-at-least", "high"]
    needed = ["--allow-host", "git.lan.example", "--mount", "/data:/data:ro", "--memory", "16g",
              "--dangerously-skip-permissions", "--mcp", "fetch"]
    not_carried = ["--model", "gpt-x", "--with", "claude", "--helper", "qwen", "--api-key", "api.x=K",
                   "--state-dir", "/lead/home", "--session", "web", "--dry-run", "--qwen-enable", "web",
                   "--vpn", "tor", "--mode", "low"]
    data = {"name": "t1", "lead": "opencode", "members": ["opencode"], "options": [], "sessions": {}}
    taken = team.lead_inherited(data, lead_record(*narrowing, *needed, *not_carried), agent="codex")
    assert taken == [*narrowing, *needed]
    assert set(team.NOT_CARRIED_OPTIONS) & set(team.TEAM_CHOSEN) <= set(team.TEAM_CHOSEN)
    assert "--workspace-ro" not in team.TEAM_CHOSEN, "a team may have a read-only workspace"


# --- team start and add-member: refused before any member starts, in whole words -------------------------------------

def test_team_start_checks_every_members_start_before_the_first_starts(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(team, "logins_first", lambda *a, **k: None)
    monkeypatch.setattr(team, "existing_sessions", lambda name, agents: [])
    started, said, asked = [], [], []

    def run(argv, **kw):
        if "--dry-run" in argv:
            refused = "codex" in argv[3:5]
            return subprocess.CompletedProcess(argv, 1 if refused else 0, "", "agent-sandbox: note: x\n"
                                               "agent-sandbox: 2 problems with it:\n- one\n- two\n" if refused else "")
        if "--fix-plan" in argv:  # (after a refusal: what the members lack is asked of each launcher; starts nothing)
            asked.append(argv)
            return subprocess.CompletedProcess(argv, 0, json.dumps({"fixes": [], "questions": "all",
                                                                    "mode": "medium"}), "")
        started.append(argv)
        return subprocess.CompletedProcess(argv, 0, "", "")
    (tmp_path / "w").mkdir()
    assert team.start("w3", ["claude", "codex"], tmp_path / "w", ["--no-config"], out=said.append, run=run,
                      check=run) == 1
    assert started == [], "no member started before every member's check"
    assert asked, "what the members lack is looked for before the refusal stands (nothing here: it stands)"
    assert "no member of w3 was started: w3-codex: 2 problems with it:\n- one\n- two" in said[-1]


def test_a_member_of_the_team_named_with_with_and_one_agents_words_for_the_lead_alone(tmp_path):
    with pytest.raises(team.MemberRefused, match="--with codex: codex is a member of this team already"):
        team.prepare("a2", ["opencode", "codex"], tmp_path, ["--with", "codex"], out=lambda line: None, taken=[])
    said = []
    data = team.prepare("a3", ["opencode", "codex"], tmp_path, ["--image", "x/y:1", "--no-config", "--",
                                                                 "--print-logs"], out=said.append, taken=[])
    lead, member = team.launcher_argv(data, "opencode"), team.launcher_argv(data, "codex")
    assert "--print-logs" in lead and "x/y:1" in lead
    assert "--print-logs" not in member and "--image" not in member and "--no-config" in member
    assert any("for the lead opencode alone" in line for line in said)


def test_agents_add_on_a_start_that_does_not_run_speaks_of_agents():
    al = load("agents_live_words_test", "agents_live.py")
    m = load("mcp_words_test", "mcp.py")
    entry = {"name": "web", "state": "stopped", "agent": "claude"}
    text, code, _ = al.agent_words(m.NotLive("web does not run (stopped): --live is for a running sandbox; without "
                                             "it the server is attached for its next start", "not-running",
                                             "stopped"), entry, "codex")
    assert "MCP server" not in text and "--live" not in text and "sandbox-ai resume web --with codex" in text
    assert code == "not-running"
    text, code, restart = al.agent_words(m.NotLive("web was started by a version of sandbox-ai that cannot take an "
                                                   "MCP server while it runs: restart it with the server (sandbox-ai "
                                                   "mcp attach NAME web --restart)", "too-old", "running"),
                                         {**entry, "state": "running"}, "codex")
    assert "MCP server" not in text and "NAME" not in text and "sandbox-ai agents add web codex --restart" in text
    assert code == "too-old" and restart == ["resume", "web", "--restart", "--with", "codex"]

def test_a_member_of_a_lead_that_is_paused_or_stopped_is_never_less_restricted_either(llm_store, tmp_path, monkeypatch):
    """Weekly review 2026-12-27, R2-B (B14): with the lead paused (by you or by a canary) or stopped, its run could
    not be read live (mcp.live_target refuses), and lead_inherited gave [] - the new member started with the team's
    options alone: without the lead's read-only workspace, --offline, --hide, --rules ... Its kept start's options
    are carried then."""
    narrowing = ["--workspace-ro", "--hide", ".env", "--offline"]
    data = {"name": "t1", "lead": "opencode", "members": ["opencode"], "options": [], "sessions": {"opencode": "web"}}

    def refused(start):
        raise ValueError("web is paused: resume it first (sandbox-ai resume web), then attach")
    monkeypatch.setattr(team.mcp_module(), "live_target", refused)
    monkeypatch.setattr(team.sessions_module(), "load", lambda name: {"options": [*narrowing, "--model", "x"]}
                        if name == "web" else {})
    assert team.lead_inherited(data, agent="codex") == narrowing


def test_a_member_of_a_lead_a_canary_paused_asks_the_canary_first(tmp_path, monkeypatch):
    """A new member on the workspace of a lead a canary paused starts a new run with its settings: the canary's
    question first (transfer_canary.fresh), refused without a terminal - as session new-from --start."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    sessions = team.sessions_module()
    directory = sessions.session_dir("web")
    directory.mkdir(parents=True)
    (directory / "canary-mark").write_text("canary\nthe canary aws-key was read by cat (pid 41)\n")
    (directory / "session.json").write_text(json.dumps({"name": "web", "agent": "opencode", "options": []}))
    monkeypatch.setattr(team, "load", lambda name: {"name": "t1", "lead": "opencode", "members": ["opencode"],
                                                    "options": [], "sessions": {"opencode": "web"},
                                                    "live_members": True})
    monkeypatch.setattr(team, "existing_sessions", lambda name, agents: [])
    started = []
    with pytest.raises(ValueError) as refused:
        team.add_member("t1", "codex", run=lambda argv, **kw: started.append(argv), out=lambda line: None)
    assert getattr(refused.value, "code", None) == "canary-paused" and "canaries resume web" in str(refused.value)
    assert started == []
