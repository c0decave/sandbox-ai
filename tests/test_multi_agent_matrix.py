"""Several agents, check 1 of 2 (2026-11-28, docs/reviews/multi-agent-2026-11-28/check-1-matrix.md): the matrix of
every way to have several agents (a start with --with, --helper, --cairn-workers, team start, a preset; one added to
a running start: agents add, team from-session, team add-member) by agent and by configuration, driven through the
real entry points where a fake host can (./sandbox-ai with live_fakes.Host: Podman faked, every start a dry run or a
fake Podman run) and through the real functions where it cannot (a team made of a running start needs its board's
sandbox, which the fake Podman does not run).

Each cell says what should happen. Where that is what happens the test passes; where it is not, it is marked
xfail(strict=True) with its finding (F1...; R1-R3 are the three cases of the user's report, fixed on another branch)
and turns red once the finding is fixed - then the mark goes and the cell stays as the regression test.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_fakes  # noqa: E402
import test_mcp as tm  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sa, mcp = tm.s, tm.m
AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot",
          "letta", "pi")
NO_LOGIN = ("opencode2", "goose", "openhands", "nanobot", "letta")
LAN_SERVER = "192.168.50.20:1234"  # the user's model server (LM Studio on another machine of the LAN)
WIREGUARD = ("[Interface]\nPrivateKey = aGVsbG9oZWxsb2hlbGxvaGVsbG9oZWxsb2hlbGxvaGU=\nAddress = 10.64.0.2/32\n"
             "DNS = 10.64.0.1\n[Peer]\nPublicKey = aGVsbG9oZWxsb2hlbGxvaGVsbG9oZWxsb2hlbGxvaGU=\n"
             "Endpoint = 198.51.100.9:51820\nAllowedIPs = 0.0.0.0/0\n")
TOR = json.dumps([[[1, 50, "Loading relay descriptors"], [3, 100, "Done"]]])


def finding(number, why=""):
    return pytest.mark.xfail(strict=True, reason=f"finding {number}" + (f": {why}" if why else ""))


def words(text):
    return " ".join(str(text).split())


# --- 1. every pair, plain: the start's own checks (in-process, the launcher's functions) -------------------------------

PAIRS = [(lead, other) for lead in AGENTS for other in AGENTS]


@pytest.mark.parametrize("lead, other", PAIRS)
def test_with_every_pair_plain(lead, other, tmp_path):
    """--with OTHER for LEAD: every pair joins, but the lead itself and OpenCode beside OpenCode 2 (one HOME's
    folders), each refused with its reason; the image is the team image that holds both."""
    a = sa.parse_args([lead, "--with", other])
    a.workspaces = [str(tmp_path)]
    if other == lead:
        with pytest.raises(ValueError, match="that is the agent of this start"):
            sa.check_companions(a)
    elif {lead, other} == {"opencode", "opencode2"}:
        with pytest.raises(ValueError, match="one of them per sandbox; give the other a sandbox of its own"):
            sa.check_companions(a)
    else:
        sa.check_companions(a)
        assert sa.team(a) == [lead, other]
        assert set(sa.team_image_agents(a.image)) >= {lead, other}, a.image


@pytest.mark.parametrize("lead, other", PAIRS)
def test_helper_every_pair_plain(lead, other, tmp_path):
    """--helper OTHER for LEAD: every pair is a helper (the same agent too: a second opinion of its own kind); an
    agent without a login (OpenCode 2, Goose, OpenHands, nanobot, Letta Code) only with the start's --api-key, said
    with both ways out."""
    a = sa.parse_args([lead, "--helper", other])
    a.workspaces, a.project_document = [str(tmp_path)], {}
    if other in NO_LOGIN:
        with pytest.raises(ValueError, match=r"has no login.*--api-key.*or take a helper with a login"):
            sa.add_helpers(a)
        keyed = sa.parse_args([lead, "--helper", other, "--api-key", "api.openai.com=OPENAI_API_KEY"])
        keyed.workspaces, keyed.project_document = [str(tmp_path)], {}
        sa.add_helpers(keyed)
        assert list(keyed.helper_definitions.values())[0]["api_keys"] == ["api.openai.com=OPENAI_API_KEY"]
    else:
        sa.add_helpers(a)
        (definition,) = a.helper_definitions.values()
        assert definition["helper"] == other and a.mcp == list(a.helper_definitions)


# --- 2. the ways by configuration: the real ./sandbox-ai, dry runs on a fake host ---------------------------------------

@pytest.fixture(scope="module")
def host():
    """A user with the configurations of the matrix: LLM servers of every kind sandbox-ai knows (the user's LM Studio
    in the LAN among them), a WireGuard and a Tor profile, trusted project files for each agent, the user's own project
    file (opencode, --llm in the LAN, Tor and the bypass), an identity."""
    directory = Path(tempfile.mkdtemp(prefix="mam-", dir=os.environ.get("TMPDIR") or "/tmp"))
    made = live_fakes.Host(directory)
    made.env["SANDBOX_AI_SECRETS_PLAIN"] = "1"

    def ok(*args):
        done = made.run(*args)
        assert done.returncode == 0, (args, done.stderr)
    for name, kind, url in (("macbook", "lmstudio", f"http://{LAN_SERVER}"), ("loc", "ollama", "http://127.0.0.1:11434"),
                            ("lcpp", "llamacpp", "http://192.168.50.140:8080"),
                            ("vl", "vllm", "http://192.168.50.141:8000"),
                            ("remote", "openai-compatible", "https://llm.example.com/v1")):
        ok("llm", "add", name, "--kind", kind, "--url", url, "--model", "qwen3-coder")
    conf = made.directory / "wg.conf"
    conf.write_text(WIREGUARD)
    conf.chmod(0o600)
    ok("vpn", "add", "wg1", "--wireguard", conf)
    ok("vpn", "add", "tor1", "--tor")
    for agent in AGENTS:
        folder = made.directory / f"pf-{agent}"
        folder.mkdir()
        (folder / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": agent}))
        ok("wizard", "trust", "--yes", folder / ".sandbox-ai.json")
    users = made.directory / "pf-user"
    users.mkdir()
    (users / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "opencode", "options": [
        "--llm", "macbook", "--vpn", "tor1", "--vpn-bypass-tcp", LAN_SERVER]}))
    ok("wizard", "trust", "--yes", users / ".sandbox-ai.json")
    ok("identities", "add", "work", "--name", "Work Person", "--email", "work@example.com")
    yield made
    shutil.rmtree(directory, ignore_errors=True)


USERS = ["--llm", "macbook", "--vpn", "tor1", "--vpn-bypass-tcp", LAN_SERVER]


def start_words(way, lead, other, options, workspace=None):
    """The command of WAY (with, helper, cairn, team) for LEAD and OTHER with the lead's OPTIONS, as a dry run."""
    if way == "team":
        return ["team", "start", f"t{abs(hash((lead, other, tuple(options)))) % 10 ** 6}", "--agents",
                f"{lead},{other}", *(["-w", workspace] if workspace else []), "--dry-run", "--json",
                "--no-login-question", "--", *options]
    given = {"with": ["--with", other], "helper": ["--helper", other],
             "cairn": ["--cairn", "--with", other, "--cairn-workers", f"{lead},{other}"]}[way]
    return [lead, *options, *given, *(["-w", workspace] if workspace else []), "--dry-run"]


def outcome(done):
    """(ok, the refusal's words): a team's JSON answer, else the launcher's last line."""
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        answer = None
    if isinstance(answer, dict) and "ok" in answer:
        return bool(answer["ok"]) and done.returncode == 0, words(answer.get("error") or "")
    lines = [line for line in done.stderr.splitlines() if line.strip()]
    return done.returncode == 0, words(lines[-1] if lines else "")


# (id, way, lead, other, the lead's options, workspace (a pf-* folder), expected: "works" or a pattern of the refusal)
CELLS = [
    # plain: every way works
    ("plain", "with", "claude", "codex", [], None, "works"),
    ("plain", "helper", "codex", "opencode", [], None, "works"),
    ("plain", "cairn", "opencode", "claude", [], None, "works"),
    ("plain", "team", "claude", "codex", [], None, "works"),
    ("plain-pi-lead", "with", "pi", "codex", [], None, "works"),
    ("plain-letta-added", "with", "claude", "letta", [], None, "works"),
    ("plain-opencode2", "with", "opencode", "opencode2", [], None, r"one of them per sandbox; give the other a "
                                                                   r"sandbox of its own \(--helper, or a team member\)"),
    ("plain-opencode2-team", "team", "opencode", "opencode2", [], None, "works"),
    ("plain-goose-helper", "helper", "claude", "goose", [], None, r"Goose has no login.*--api-key"),
    # project files
    ("pf-lead", "with", "codex", "opencode", [], "pf-codex", "works"),
    ("pf-lead", "helper", "codex", "opencode", [], "pf-codex", "works"),
    ("pf-lead-no-config", "team", "codex", "opencode", ["--no-config"], "pf-codex", "works"),
    pytest.param("pf-lead", "team", "claude", "codex", [], "pf-claude", "works"),
    pytest.param("pf-member", "team", "claude", "codex", [], "pf-codex", "works"),
    # (0.2.41: the refusal says the problem and every way out)
    ("pf-added", "with", "claude", "codex", [], "pf-codex", r"is for codex \(the project file's \"agent\"\), and this "
                                                            r"start runs claude"),
    # --llm: every kind of server
    ("llm-team-lmstudio", "team", "opencode", "codex", ["--llm", "macbook"], None, "works"),
    ("llm-team-ollama", "team", "opencode", "codex", ["--llm", "loc"], None, "works"),
    ("llm-team-llamacpp", "team", "claude", "opencode", ["--llm", "lcpp"], None, "works"),
    ("llm-team-vllm", "team", "codex", "opencode", ["--llm", "vl", "--use-case", "coding"], None, "works"),
    ("llm-team-remote-claude", "team", "claude", "codex", ["--llm", "remote", "--llm-translate", "never"], None,
     "works"),  # (a gap of the translation switched off is said as a WARNING and the start goes on: a1b9563f1)
    pytest.param("llm-lmstudio", "with", "opencode", "codex", ["--llm", "macbook"], None, "works",
                 marks=finding("R3", "a companion on the run's model server is refused")),
    pytest.param("llm-ollama", "helper", "opencode", "codex", ["--llm", "loc"], None, "works"),
    pytest.param("llm-models", "cairn", "claude", "codex", ["--llm", "loc", "--llm-models", "all"], None, "works"),
    # VPN and Tor
    ("wg", "helper", "claude", "codex", ["--vpn", "wg1"], None, "works"),
    ("wg", "with", "opencode", "claude", ["--vpn", "wg1"], None, "works"),
    ("wg-team", "team", "claude", "codex", ["--vpn", "wg1"], None,
     r"a WireGuard key works in one sandbox at a time.*--member-vpn AGENT=PROFILE"),
    ("tor", "with", "claude", "codex", ["--vpn", "tor1"], None, "works"),
    ("tor", "helper", "opencode", "claude", ["--vpn", "tor1"], None, "works"),
    ("users-case-team", "team", "opencode", "codex", USERS, None, "works"),
    ("tor-lan-no-bypass-team", "team", "opencode", "codex", ["--llm", "macbook", "--vpn", "tor1"], None,
     r"t\d+-opencode: --llm macbook: .*lies in your local network.*--vpn-bypass-tcp 192\.168\.50\.20:1234"),
    ("tor-loopback-team", "team", "opencode", "qwen", ["--llm", "loc", "--vpn", "tor1", "--vpn-bypass-host-ports"],
     None, "works"),
    pytest.param("users-case", "with", "opencode", "codex", USERS, None, "works",
                 marks=finding("R3", "the user's configuration: no companion")),
    pytest.param("users-case", "helper", "opencode", "codex", USERS, None, "works"),
    # security modes
    ("mode-lax", "helper", "claude", "codex", ["--mode", "lax"], None, "works"),
    ("mode-low", "with", "codex", "claude", ["--mode", "low"], None, "works"),
    ("mode-medium", "cairn", "claude", "codex", ["--mode", "medium"], None, "works"),
    ("mode-high", "with", "claude", "codex", ["--mode", "high"], None,
     r"--with codex widens the security mode high \(--mode\): another agent in the sandbox reaches its own provider"),
    ("mode-high", "helper", "claude", "codex", ["--mode", "high"], None, r"--helper codex widens the security mode high"),
    ("mode-high-team", "team", "claude", "codex", ["--mode", "high"], None, "works"),
    pytest.param("mode-paranoid-team", "team", "claude", "codex", ["--mode", "paranoid"], None,
                 r"^(?!.*--session \S+ widens)(?!.*leave it out).*paranoid"),
    pytest.param("mode-at-least", "with", "claude", "codex", ["--mode-at-least", "high"], None,
                 r"--mode-at-least high"),
    # the other configurations
    ("offline", "with", "claude", "codex", ["--offline"], None, r"--with codex: this run is --offline - no network "
                                                               r"at all, so no model for another agent"),
    ("offline", "helper", "claude", "codex", ["--offline"], None, r"--helper codex: this run is --offline - no "
                                                                 r"network at all"),
    ("no-proxy", "helper", "claude", "codex", ["--no-proxy"], None, "works"),
    ("no-proxy", "with", "claude", "opencode", ["--no-proxy"], None, "works"),
    ("ask-off", "with", "codex", "opencode", ["--ask", "off"], None, "works"),
    ("ask-allow", "helper", "codex", "claude", ["--ask", "allow"], None, "works"),
    ("bwrap", "with", "claude", "codex", ["--backend", "bwrap"], None, "works"),
    ("bwrap", "helper", "opencode", "codex", ["--backend", "bwrap"], None, "works"),
    ("bwrap", "cairn", "claude", "codex", ["--backend", "bwrap"], None, r"--cairn needs the Podman backend"),
    ("identity", "helper", "claude", "codex", ["--identity", "work"], None, "works"),
    ("identity", "team", "claude", "codex", ["--identity", "work"], None, "works"),
]


def named(cells):
    """Each cell with its id: CELL|WAY|LEAD+OTHER (its marks kept)."""
    out = []
    for cell in cells:
        values, marks = (cell.values, cell.marks) if hasattr(cell, "values") else (cell, ())
        out.append(pytest.param(*values, marks=marks, id=f"{values[0]}|{values[1]}|{values[2]}+{values[3]}"))
    return out


@pytest.mark.parametrize("cell, way, lead, other, options, workspace, expected", named(CELLS))
def test_ways_by_configuration(host, cell, way, lead, other, options, workspace, expected):
    folder = str(host.directory / workspace) if workspace else None
    done = host.run(*start_words(way, lead, other, options, folder), cwd=folder)
    ok, said = outcome(done)
    assert "Traceback" not in done.stderr, done.stderr[-2000:]
    if expected == "works":
        assert ok, said
    else:
        assert not ok and re.search(expected, said), said


# --- presets that bring several agents ---------------------------------------------------------------------------------

PRESETS = [
    ("claude", ["--preset", "sand-chess"], "works"),
    ("opencode", ["--preset", "sand-chess"], "works"),
    ("hermes", ["--preset", "hermes-claude"], "works"),
    ("codex", ["--preset", "showcase-second-opinion"], "works"),  # (its default helper codex: the lead's own kind)
    ("claude", ["--preset", "showcase-second-opinion", "--preset-value", "helper=goose"], r"Goose has no login"),
    ("claude", ["--preset", "cairn-local-llm", "--preset-value", "llm=loc", "--preset-value", "origin=o",
                "--preset-value", "goal=g", "--preset-value", "hint=h"], "works"),
    pytest.param("claude", ["--preset", "cairn-local-llm", "--preset-value", "llm=loc", "--preset-value", "origin=o",
                            "--preset-value", "goal=g", "--preset-value", "hint=h", "--with", "codex"], "works"),
    pytest.param("claude", ["--preset", "showcase-second-opinion", "--llm", "loc"], "works"),
]


@pytest.mark.parametrize("lead, options, expected", PRESETS)
def test_presets_with_several_agents(host, lead, options, expected):
    done = host.run(lead, *options, "--dry-run")
    ok, said = outcome(done)
    if expected == "works":
        assert ok, said
    else:
        assert not ok and re.search(expected, said), said


# --- 3. what the added agent gets of the lead's options (K3) ---------------------------------------------------------

@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(mcp, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()


def helper_argv(tmp_path, *options):
    """The launcher's command line of the helper codex of a Claude Code start with OPTIONS (mcp.helper_command, what
    the start runs for it)."""
    a = sa.parse_args(["claude", "--backend", "podman", "--helper", "codex", *options])
    a.workspaces, a.project_document = [str(tmp_path)], {}
    sa.add_helpers(a)
    (name,) = a.helper_definitions
    return mcp.helper_command(name, mcp.server_network(name, a.helper_definitions[name]), a, mcp.state_dir(name),
                              sa.mcp_socket_dir(name), None)


# (the lead's option, what the helper's command must hold for it - None: rightly not given)
HELPER_INHERITS = [
    (["--mode", "low"], ["--mode", "low"]),
    (["--workspace-ro"], ["--workspace-ro"]),
    (["--no-auth"], ["--no-auth"]),
    (["--telemetry", "strict"], ["--telemetry", "strict"]),
    (["--dangerously-skip-permissions"], ["--dangerously-skip-permissions"]),
    (["--allow-host", "pypi.org"], None),  # widened for the lead: the helper's own request is asked
    (["--no-proxy"], None),  # the helper keeps its proxy: stricter
    (["--kit", "egm"], None),  # its own kits
    pytest.param(["--hide", ".env"], ["--hide", ".env"]),
    pytest.param(["--ask", "off"], ["--ask", "off"]),
    pytest.param(["--budget", "5"], ["--budget", "5"]),
    pytest.param(["--identity", "work"], ["--identity", "work"]),
    pytest.param(["--git-identity"], ["--git-identity"]),
    pytest.param(["--privacy-check", "always"], ["--privacy-check", "always"]),
    pytest.param(["--toolchain", "go"], ["--toolchain", "go"]),
]


@pytest.mark.parametrize("option, wanted", HELPER_INHERITS)
def test_what_a_helper_gets_of_the_leads_options(isolated, tmp_path, option, wanted):
    argv = helper_argv(tmp_path, *option)
    options = argv[:argv.index("--internal-mcp-serve")]
    present = any(options[i:i + len(option)] == option for i in range(len(options)))
    if wanted is None:
        assert not present
    else:
        assert any(options[i:i + len(wanted)] == wanted for i in range(len(options))), options


def calls_of(host, kind):
    return [call for call in host.calls() if call[:1] == [kind] or call[:2] == ["pod", kind]]


def test_e2e_a_helper_sees_the_file_its_lead_hides(tmp_path):
    """claude --hide .env --helper claude through ./sandbox-ai (fake Podman runs every container): the lead's
    container gets an empty file over /work/.env; its helper's container, on the same /work, must too."""
    host = live_fakes.Host(Path(tempfile.mkdtemp(prefix="mah-", dir=os.environ.get("TMPDIR") or "/tmp")))
    try:
        (host.workspace / ".env").write_text("SECRET=1\n")
        lead = host.run("claude", "--hide", ".env", "--no-tmux", env={"FAKE_PODMAN_RUN": "0:0"})
        assert lead.returncode == 0, lead.stderr[-1500:]
        hidden = [call for call in calls_of(host, "run") if any("dst=/work/.env" in word for word in call)]
        assert hidden, "the lead alone: its /work/.env is hidden"
        if host.log_path.exists():
            host.log_path.unlink()
        host.run("claude", "--hide", ".env", "--helper", "claude", "--no-tmux", env={"FAKE_PODMAN_RUN": "0:2"})
        helper = [call for call in calls_of(host, "run") if any("agent-mcp-helper-claude" in word for word in call)
                  and any("dst=/work," in word for word in call)]
        assert helper, "the helper's container was made"
        assert any("dst=/work/.env" in word for word in helper[0]), [w for w in helper[0] if "/work" in w]
    finally:
        for name in [d.name for d in (host.home / ".local/state/sandbox-ai/mcp").glob("helper-*")]:
            host.run("mcp", "stop", name)
        live_fakes.end_processes(host.leftovers(wait=1))
        shutil.rmtree(host.directory, ignore_errors=True)


# --- 4. a team made of a running start: what a member added later gets (K3) ------------------------------------------

from test_agents_live import al, attached, running, team  # noqa: E402,F401  (fixtures and the modules they use)


@pytest.fixture
def lead_isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(team._loaded["mcp_for_team"], "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir(exist_ok=True)
    monkeypatch.setattr(team._loaded["mcp_for_team"].launcher(), "load_policy", lambda path=None: {})


def member_argv(running, monkeypatch, options, record=None):  # noqa: F811
    """The launcher's command line of codex added to the team made of the running start "web" (Claude Code with
    OPTIONS): team from-session, then team add-member (its start's argv, nothing started)."""
    running.make(options=("--backend", "podman", *options), record=record)
    attached(monkeypatch)
    team.from_session("web", out=lambda line: None)
    started = []
    monkeypatch.setattr(team, "existing_sessions", lambda name, agents: [])
    monkeypatch.setattr(team, "login_missing", lambda data, agents=None: [])
    team.add_member("web", "codex", out=lambda line: None,
                    run=lambda argv, **kw: started.append(argv) or subprocess.CompletedProcess(argv, 0, "", ""))
    argv = started[-1]
    return argv[:argv.index("--")]


MEMBER_INHERITS = [
    (["--mode", "high"], {"mode": {"name": "high", "refuses": []}}, ["--mode", "high"]),
    pytest.param(["--offline"], None, ["--offline"]),
    pytest.param(["--hide", ".env"], None, ["--hide", ".env"]),
    pytest.param(["--ask", "off"], None, ["--ask", "off"]),
    pytest.param(["--identity", "work"], None, ["--identity", "work"]),
    # (R2, fixed in 0.2.41: the server known on this host, the member takes the bypass to exactly it)
    pytest.param(["--llm", "macbook", "--vpn-bypass-tcp", LAN_SERVER], None, ["--vpn-bypass-tcp", LAN_SERVER]),
]


@pytest.mark.parametrize("options, record, wanted", MEMBER_INHERITS)
def test_what_a_member_added_to_a_team_made_of_a_running_start_gets(lead_isolated, running, monkeypatch,  # noqa: F811
                                                                   options, record, wanted):
    if "--llm" in options:  # (the user's model server, known on this host as at the lead's start)
        monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
        monkeypatch.setenv("SANDBOX_AI_LLM_NO_CONTEXT_FETCH", "1")
        assert sa.load_llm_module().main(["add", "macbook", "--kind", "lmstudio", "--url", f"http://{LAN_SERVER}",
                                          "--model", "qwen3-coder"], out=lambda line: None) == 0
    argv = member_argv(running, monkeypatch, options, record)
    assert any(argv[i:i + len(wanted)] == wanted for i in range(len(argv))), argv


@pytest.mark.parametrize("record, why", [
    ({"image_agents": None}, "the run was started by an older sandbox-ai, which does not say which agents its image "
                             "holds"),
    ({"backend": "bwrap"}, "is added while a sandbox runs only with Podman"),
    ({"rule_hooks": True}, "rules hold for the agent's own tools in this run"),
])
def test_a_run_that_cannot_take_a_companion_live_offers_the_restart(lead_isolated, running, record, why):  # noqa: F811
    """A run of an older sandbox-ai, one with Bubblewrap, one whose rules have hooks: the companion only with a
    restart, said with why and the command (agents add --restart does it)."""
    running.make(record=record)
    with pytest.raises(al.Refused) as refused:
        al.companion_plan("web", "codex")
    assert refused.value.code == "restart" and why in str(refused.value)
    assert refused.value.restart == ["resume", "web", "--restart", "--with", "codex"]


# --- 5. adding to a running start through ./sandbox-ai (a fake Podman run that lasts) --------------------------------

def short_host():
    return live_fakes.Host(Path(tempfile.mkdtemp(prefix="mal-", dir="/tmp")))


def running_start(host, name, *options, seconds=240):
    """A start NAME that runs (the fake Podman's sandbox runs SECONDS), as `sandbox-ai list` sees it: its process."""
    env = {"FAKE_PODMAN_RUN": f"0:{seconds}", "FAKE_TOR_SCHEDULE": TOR, "FAKE_TOR_SPEED": "20"}
    process = host.popen(*options, "--name", name, "--no-tmux", env=env)
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        listed = host.run("list", "--json")
        try:
            rows = [row for row in json.loads(listed.stdout) if row.get("name") == name]
        except ValueError:
            rows = []
        run = rows[0].get("run_dir") if rows else None
        if rows and rows[0].get("state") == "running" and run and (Path(run) / "run.json").exists():
            return process
        if process.poll() is not None:
            raise AssertionError(f"{name} ended: {process.stderr.read()[-1500:]}")
        time.sleep(0.5)
    raise AssertionError(f"{name} did not run")


def ended(host, process, name):
    process.terminate()
    try:
        process.communicate(timeout=60)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
    host.run("stop", name)
    live_fakes.end_processes(host.leftovers(wait=1))
    shutil.rmtree(host.directory, ignore_errors=True)


def answer(host, *args):
    done = host.run(*args, "--json")
    assert "Traceback" not in done.stderr, done.stderr[-2000:]
    return done.returncode, json.loads(done.stdout)


def test_e2e_a_running_plain_start_takes_a_helper_now_and_a_companion_with_a_restart():
    host = short_host()
    process = running_start(host, "p1", "claude")
    try:
        status, helper = answer(host, "agents", "add", "p1", "codex", "--helper", "--dry-run")
        assert status == 0 and helper["would"] == "live" and helper["kind"] == "helper"
        status, companion = answer(host, "agents", "add", "p1", "codex", "--dry-run")
        assert status == 0 and companion["would"] == "restart"
        assert companion["restart"] == ["resume", "p1", "--restart", "--with", "codex"]
        assert "the sandbox's image holds claude, not Codex" in companion["why"]
        status, refused = answer(host, "agents", "add", "p1", "claude", "--dry-run")
        assert status == 1 and "is the agent of p1 already" in refused["error"]
        status, refused = answer(host, "agents", "add", "p1", "goose", "--helper", "--dry-run")
        assert status == 1 and "Goose has no login" in refused["error"] and "--api-key" in refused["error"]
    finally:
        ended(host, process, "p1")


def test_e2e_a_start_with_a_companion_takes_another_live_and_says_how_to_drop_its_own():
    host = short_host()
    process = running_start(host, "p2", "claude", "--with", "codex")
    try:
        status, plan = answer(host, "agents", "add", "p2", "opencode", "--dry-run")
        assert status == 0 and plan["would"] == "live" and plan["opened"] == ["opencode.ai"]
        status, refused = answer(host, "agents", "add", "p2", "codex", "--dry-run")
        assert status == 1 and refused["code"] == "exists"
        status, refused = answer(host, "agents", "remove", "p2", "codex")
        assert status == 1 and refused["restart"] == ["resume", "p2", "--restart", "--drop-option", "with=codex"]
    finally:
        ended(host, process, "p2")


def test_e2e_a_run_without_a_kept_start_says_what_an_agent_needs():
    """claude --no-keep: agents add, agents add --helper and team from-session answered "keeps nothing to check the
    server against; ... start anew with --mcp NAME" (code not-running, while it runs) - mcp attach's words."""
    host = short_host()
    process = running_start(host, "p3", "claude", "--no-keep")
    try:
        texts = []
        for args in (("agents", "add", "p3", "codex", "--dry-run"), ("agents", "add", "p3", "codex", "--helper",
                                                                    "--dry-run"), ("team", "from-session", "p3")):
            status, refused = answer(host, *args)
            texts.append(refused.get("error") or "")
        assert not any("--mcp NAME" in text or "check the server" in text for text in texts), texts
        assert all("--with codex" in text or "team" in text for text in texts), texts
    finally:
        ended(host, process, "p3")


def test_e2e_a_live_add_in_mode_high_names_the_way_for_a_running_start():
    host = short_host()
    process = running_start(host, "p4", "claude", "--mode", "high")
    try:
        status, refused = answer(host, "agents", "add", "p4", "codex", "--dry-run")
        assert status == 1 and "widens the security mode high" in refused["error"]
        # A running start's mode is changed with `sandbox-ai mode` (or a restart with another --mode), not "--mode
        # medium (or set "mode" in the project file ...)".
        assert "sandbox-ai mode" in refused["error"] or "resume p4 --restart" in refused["error"], refused["error"]
    finally:
        ended(host, process, "p4")


def test_e2e_the_users_running_start_takes_another_agent():
    """The user's run (opencode --llm in the LAN, Tor, --vpn-bypass-tcp): a companion, a helper and a restart with
    one were all refused with one sentence and no way out (R3, being fixed on feature/agents-with-llm). Wanted: at
    least one way works (on the run's model server, or its own provider after the human's yes)."""
    host = short_host()
    host.env["SANDBOX_AI_SECRETS_PLAIN"] = "1"
    assert host.run("llm", "add", "macbook", "--kind", "lmstudio", "--url", f"http://{LAN_SERVER}", "--model",
                    "qwen3-coder").returncode == 0
    assert host.run("vpn", "add", "tor1", "--tor").returncode == 0
    process = running_start(host, "p5", "opencode", *USERS)
    try:
        answers = [answer(host, "agents", "add", "p5", *args)
                   for args in (("codex", "--dry-run"), ("codex", "--helper", "--dry-run"))]
        texts = [given.get("error") or "" for _, given in answers]
        assert any(status == 0 for status, _ in answers) or all(given.get("restart") for _, given in answers), texts
    finally:
        ended(host, process, "p5")


def test_e2e_add_restart_to_a_stopped_session_says_how_to_start_it_with_the_agent():
    host = short_host()
    try:
        made = host.run("claude", "--name", "p6", "--no-tmux", env={"FAKE_PODMAN_RUN": "0:0"})
        assert made.returncode == 0, made.stderr[-1500:]
        status, refused = answer(host, "agents", "add", "p6", "codex", "--restart")
        assert status == 1
        assert "--live" not in refused["error"] and "server" not in refused["error"], refused["error"]
        assert "resume p6 --with codex" in refused["error"], refused["error"]
    finally:
        live_fakes.end_processes(host.leftovers(wait=1))
        shutil.rmtree(host.directory, ignore_errors=True)


# --- 6. logins of the agents added at a start (K6) -------------------------------------------------------------------

def fix_ids(host, *args):
    done = host.run(*args, "--fix-plan")
    assert done.returncode == 0, done.stderr[-1500:]
    return [fix["id"] for fix in json.loads(done.stdout)["fixes"]]


def test_a_team_names_every_members_missing_login(host):
    done = host.run("team", "start", "tl", "--agents", "claude,codex", "--dry-run", "--json", "--no-login-question")
    logins = {row["agent"] for row in json.loads(done.stdout)["logins"]}
    assert logins == {"claude", "codex"}


@pytest.mark.parametrize("given", [
    pytest.param(["--with", "codex"]),
    pytest.param(["--helper", "codex"]),
])
def test_a_start_names_the_missing_login_of_each_of_its_agents(host, given):
    ids = fix_ids(host, "claude", *given)
    assert "login:claude" in ids and "login:codex" in ids, ids


@pytest.mark.parametrize("options", [
    pytest.param(["opencode", "--with", "opencode2"], id="opencode-beside-opencode2"),
    pytest.param(["opencode", "--llm", "loc", "--with", "codex"], id="companion-on-llm"),
    pytest.param(["claude", "--cairn", "--with", "codex", "--offline"], id="cairn-offline"),
])
def test_the_fix_plan_refuses_what_the_dry_run_refuses(options):
    """On a host where the team image is not built yet, --fix-plan (what the app and the web ask about before a start)
    answered with the image to build - minutes - for a start its own checks refuse once it is built. A refusal that
    carries its ways on (dead-end R02: --offline beside another agent - without --offline, without --with) is in the
    plan with them, the one question before the builds."""
    host = live_fakes.Host(Path(tempfile.mkdtemp(prefix="maf-", dir=os.environ.get("TMPDIR") or "/tmp")))
    try:
        assert host.run("llm", "add", "loc", "--kind", "ollama", "--url", "http://127.0.0.1:11434", "--model",
                        "qwen3-coder").returncode == 0
        dry = host.run(*options, "--dry-run")
        if dry.returncode == 0:
            pytest.skip("the start is not refused any more (R3 fixed): nothing for the plan to say")
        plan = host.run(*options, "--fix-plan")
        if plan.returncode == 0:  # (else refused, as the dry run)
            fixes = json.loads(plan.stdout)["fixes"]
            ways = [item for item in fixes if item["kind"] == "option" and item.get("choice")]
            assert ways and fixes.index(ways[-1]) < min(
                (index for index, item in enumerate(fixes) if item["kind"] == "image"), default=len(fixes)), fixes
            assert any(way["missing"] in dry.stderr for way in ways), (ways, dry.stderr)
    finally:
        shutil.rmtree(host.directory, ignore_errors=True)


# --- 7. noise ------------------------------------------------------------------------------------------------------

def test_e2e_agents_list_says_nothing_of_agents_nobody_adds():
    host = short_host()
    process = running_start(host, "p7", "claude")
    try:
        done = host.run("agents", "list", "p7")
        assert done.returncode == 0
        assert "has no login; it reaches a model" not in done.stderr, done.stderr[-800:]
    finally:
        ended(host, process, "p7")


# --- 8. what `agents list` says each agent can (the API the app, the Board and the web build their offers on) -------

@pytest.mark.parametrize("options", [
    pytest.param(["opencode", "--offline"], id="offline"),
    pytest.param(["claude", "--mode", "high"], id="mode-high"),
    pytest.param(["claude", "--no-keep"], id="no-kept-start"),
])
def test_e2e_agents_list_offers_only_what_an_add_takes(options):
    host = short_host()
    process = running_start(host, "p8", *options)
    try:
        status, listed = answer(host, "agents", "list", "p8")
        assert status == 0
        offered_helpers = [agent for agent in listed["can"]["helper"] if agent in ("codex", "claude")]
        refused = [agent for agent in offered_helpers if answer(host, "agents", "add", "p8", agent, "--helper",
                                                                "--dry-run")[0] != 0]
        assert refused == [], f"offered as helpers but refused: {refused}"
        if listed["can"]["team"]:
            made = host.run("team", "from-session", "p8", "--json")
            assert "keeps nothing to check" not in made.stdout, made.stdout
    finally:
        ended(host, process, "p8")
