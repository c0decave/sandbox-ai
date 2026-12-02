"""Every agent --with in a terminal of its own (0.2.53). The user 2026-11-29 (/work/new-todos.txt): "gibt es eine
moeglichkeit merhere agents einer session hinzuzufuegen ohne das sie ein team sind, sondern so das ich mehrere
unterschiedliche agents z.b. codex, claude + qwen 27b in einer session/projekt habe und sie alle seperat in terminal
bedienen kann und sie gleichzeitig zugriff z.b. auf alle daten haben?" - each companion runs interactively in a tmux
session of its own in the same sandbox (agent-AGENT, as one added while it runs), started by the guard with the lead:
the same /work, rules, MCP servers and HOME; `sandbox-ai attach NAME --agent AGENT` (the app: a tab) reaches it. The
lead still calls it in its one-shot mode; --no-companion-tabs keeps it so alone."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

import test_feature_matrix as fm
from test_feature_matrix import m  # noqa: F401  (fixture)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

ROOT = Path(__file__).resolve().parents[1]
s = fm.s
rt = s.RUNTIME
EVERY = ("claude", "codex", "opencode", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta",
         "opencode2", "pi")


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def session_args(*argv, socket_dir="/tmp/sai-tabs-test"):
    a = s.parse_args(list(argv))
    a.tmux_socket_dir = Path(socket_dir)
    return a


# --- which agents, with what command -----------------------------------------------------------------------------

@pytest.mark.parametrize("agent", EVERY)
def test_every_agent_with_gets_its_interactive_program_in_a_terminal_of_its_own(agent):
    lead = "codex" if agent == "claude" else "claude"
    a = session_args(lead, "--with", agent)
    (found,) = s.companion_tabs(a)
    assert found[0] == agent
    command = found[1]
    assert command and all(isinstance(word, str) for word in command)
    # its own program (Hermes' and others' start wrappers name it), never the lead's
    assert agent in " ".join(command) and command[0] != lead


def test_codex_in_its_terminal_has_its_telemetry_off_and_the_runs_mcp_servers():
    a = session_args("claude", "--with", "codex", "--mcp", "demo", "-D")
    command = dict(s.companion_tabs(a))["codex"]
    words = command[command.index("codex"):] if command[0] == "/bin/sh" else command
    assert words[0] == "codex"
    assert any(word.startswith("mcp_servers.demo.") for word in words)
    assert "--dangerously-bypass-approvals-and-sandbox" in words or "--sandbox" in words
    assert any("analytics" in word or "otel" in word for word in words), words


def test_claude_in_its_terminal_gets_the_runs_mcp_servers():
    a = session_args("codex", "--with", "claude", "--mcp", "demo")
    command = dict(s.companion_tabs(a))["claude"]
    config = json.loads(command[command.index("--mcp-config") + 1])
    assert list(config["mcpServers"]) == ["demo"]


def test_no_terminal_without_tmux_with_the_switch_or_for_a_probe():
    assert s.companion_tabs(s.parse_args(["claude", "--with", "codex", "--no-tmux"])) == []
    assert s.companion_tabs(session_args("claude", "--with", "codex", "--no-companion-tabs")) == []
    assert s.companion_tab_agents(session_args("claude")) == []
    assert s.SHORT_OPTIONS["--no-companion-tabs"] == "-wt"
    assert len(set(s.SHORT_OPTIONS.values())) == len(s.SHORT_OPTIONS)


def test_the_start_says_how_to_reach_each():
    a = session_args("claude", "--with", "codex,qwen")
    a.start_name = "web"
    note = s.companion_tabs_note(a)
    assert "sandbox-ai attach web --agent codex" in note and "sandbox-ai attach web --agent qwen" in note
    plain = s.parse_args(["claude", "--with", "codex", "--tmux"])
    assert "Ctrl-b n" in s.companion_tabs_note(plain)


# --- the guard's tmux ------------------------------------------------------------------------------------------------

def test_a_session_starts_each_companion_in_a_tmux_session_of_its_own():
    script = rt.tmux_command(["claude"], detached=True, sealed=(3, 4),
                             companions=[["codex", ["codex", "--sandbox", "danger-full-access"]]])[2]
    first = script.splitlines()[0]
    assert "new-session -d -s agent-codex -n codex -c /work" in first
    assert "'codex --sandbox danger-full-access; printf" in first
    assert first.rstrip().endswith("3<&- 4<&- || exit $?"), "its tmux has no relay socket either"
    # the guard waits for the agent's session alone: a companion never keeps the sandbox
    assert "while tmux has-session -t sandbox 2>/dev/null" in script


def test_in_this_terminal_each_companion_is_a_window_of_the_agents_session():
    argv = rt.tmux_command(["claude"], companions=[["qwen", ["qwen"]]])
    at = argv.index("-t")
    assert argv[at - 2:at + 4] == ["new-window", "-d", "-t", "sandbox:", "-n", "qwen"]
    assert argv[-1].startswith("qwen; printf") and argv[-1].endswith("exec bash")


def test_damaged_entries_of_the_config_are_left_out():
    lines = rt.companion_lines([["codex", ["codex"]], ["bad name", ["x"]], ["qwen", []], ["pi", "pi"], "x",
                                ["claude", ["claude", 1]]])
    assert [name for name, _ in lines] == ["codex"]
    assert rt.tmux_command(["claude"], companions=None) == rt.tmux_command(["claude"])


# --- a whole start -----------------------------------------------------------------------------------------------------

def test_e2e_a_session_start_gives_the_guard_and_its_record_the_terminals(m, tmp_path):  # noqa: F811
    others = [agent for agent in ("claude", "codex", "opencode") if agent != m.agent]
    run = m.run("--tmux-socket-dir", str(tmp_path / "tmux"), *[w for agent in others for w in ("--with", agent)])
    assert [agent for agent, _ in run.config["companion_tabs"]] == others
    assert run.run_record["companion_tabs"] == others
    off = m.run("--tmux-socket-dir", str(tmp_path / "tmux2"), "--no-companion-tabs", "--with", others[0])
    assert off.config["companion_tabs"] == [] and off.run_record["companion_tabs"] == []


# --- with the run's own LLM server -------------------------------------------------------------------------------------

@pytest.fixture
def served(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    llm = s.load_llm_module()
    store = llm.load_store()
    store["endpoints"]["macbook"] = {"kind": "lmstudio", "url": "http://192.168.50.20:1234", "model": "qwen3-coder",
                                     "models": ["qwen3-coder", "qwen3.6-27b"]}
    llm.save_store(store)
    work = tmp_path / "w"
    work.mkdir()
    return work


def test_codex_on_the_runs_server_joins_in_its_terminal_with_its_profile(served, capsys):
    """Before, Codex --with on a run's --llm was refused (its --profile is on its command line only); in a terminal
    of its own its command carries it - the lead's one-shot call is told to give it too."""
    a = session_args("claude", "--llm", "macbook", "--with", "codex", "--workspace", str(served), "--yes")
    s.check_companions(a)
    command = dict(s.companion_tabs(a))["codex"]
    assert command[command.index("--profile") + 1] == "sandbox-ai-llm"
    assert "a one-shot call of it from claude's shell needs that option too" in capsys.readouterr().err
    without = s.parse_args(["claude", "--llm", "macbook", "--with", "codex", "--workspace", str(served),
                            "--no-companion-tabs"])
    without.tmux_socket_dir = Path("/tmp/x")
    with pytest.raises(ValueError, match="--profile"):
        s.check_companions(without)


def test_qwen_27b_on_the_runs_server_in_its_terminal_reaches_its_own_model(served):
    """The user's case: codex, claude + qwen 27b in one session - Qwen Code --with on the run's LM Studio with a
    model of its own (--llm-for qwen=MODEL): its terminal's Qwen Code is configured for that model."""
    a = session_args("claude", "--llm", "macbook", "--with", "qwen", "--llm-for", "qwen=qwen3.6-27b",
                     "--workspace", str(served), "--yes")
    s.check_companions(a)
    assert a.other_agents_llm["qwen"] == {"on": "server", "llm": "macbook:qwen3.6-27b", "model": "qwen3.6-27b"}
    view = s.companion_tab_view(a, "qwen")
    assert view.llm == "macbook:qwen3.6-27b" and view.binary is None
    command = dict(s.companion_tabs(a))["qwen"]
    assert command[0] == "qwen" and "--append-system-prompt" in command, "the loop guard of its model, as its own start"
    # the sandbox's environment (which its terminal's tmux has) and its managed settings name its own model
    assert s.companion_llm_environment(a)["OPENAI_MODEL"] == "qwen3.6-27b"
    settings = json.loads(s.companion_files(a)["qwen/settings.json"])
    assert settings["model"]["name"] == "qwen3.6-27b"


# --- agents list / attach ----------------------------------------------------------------------------------------------

def test_agents_live_knows_the_companions_with_a_terminal():
    al = load("agents_live_tabs_test", "agents_live.py")
    record = {"companions": ["codex", "qwen"], "companion_tabs": ["codex", "nobody", "pi"], "companions_live": ["opencode"]}
    assert al.tab_companions(record) == ["codex"], "only known agents of its start"
    assert al.terminal_companions(record) == ["codex", "opencode"]
    assert al.tab_companions({"companion_tabs": "codex"}) == []


def test_list_json_names_the_agents_with_a_terminal():
    starts = load("starts_tabs_test", "starts.py")
    records = {"r1": {"companions": ["codex", "qwen"], "companion_tabs": ["codex", "qwen", "x"],
                      "companions_live": ["opencode", 7]}}
    found = starts.grouping({"run": "r1", "name": "web", "kind": "session"}, records)
    assert found["agent_tabs"] == ["codex", "qwen", "opencode"]
    assert starts.grouping({"run": "r2", "name": "x"}, records)["agent_tabs"] == []
