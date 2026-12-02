"""The agent drives Firefox and Tor Browser too (--browser firefox|torbrowser --browser-control agent|both): through
the browser's own WebDriver BiDi (its Remote Agent on 127.0.0.1:9222 in the pod, browser_runtime.py) and the MCP
server sandbox-browser (browser_mcp.py), which every harness gets as a stdio server. User (2026-11-29): 'warum kann
nicht firefox oder tor-browser vom agent gesteuert werden??' after '--browser-control agent needs Chromium: the agent
drives the browser through the Chrome DevTools Protocol, which Firefox no longer speaks'.

What holds for every kind as for Chromium (review 2026-11-28): the agent reaches only the control port, never the
display or the VNC socket; no privileged ("chrome") access (no --remote-allow-system-access); with control human
nothing listens at all. Tor Browser: said plainly, never refused - its connections pass the proxy by, so what the agent
sends there is not inspected; it can change settings; sites can tell it is driven."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("launcher_for_firefox_agent_tests", "sandbox/agent_sandbox.py")
b = load("browser_for_firefox_agent_tests", "sandbox/browser.py")
sv = load("services_for_firefox_agent_tests", "sandbox/services.py")
rt = load("browser_runtime_for_firefox_agent_tests", "sandbox/browser_runtime.py")
vpn = load("vpn_for_firefox_agent_tests", "sandbox/vpn.py")
intro = load("intro_for_firefox_agent_tests", "sandbox/intro.py")
st = load("starts_for_firefox_agent_tests", "sandbox/starts.py")
b._launcher = s
sv._launcher = s
sv._browser = b
BIDI = "ws://127.0.0.1:9222/session"


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "state" / "sandbox-ai").mkdir(parents=True)
    (tmp_path / "state" / "sandbox-ai" / "exposed.json").write_text("[]")
    monkeypatch.setattr(s, "load_browser_module", lambda: b)
    monkeypatch.setattr(s, "load_services_module", lambda: sv)
    monkeypatch.setattr(s, "on_machine", lambda a: False)
    return tmp_path


def start(*options, tor=False, agent="claude"):
    a = s.parse_args([agent, *options])
    a.vpn_profile = {"type": "tor", "name": "anon", "tor": {}} if tor else None
    a.vpn = "anon" if tor else None
    a.run_id = "claude-1234abcd"
    a.keep_home = False
    a.services = []
    return a


def checked(*options, **kwargs):
    a = start(*options, **kwargs)
    b.check(a, s)
    return a


KINDS = [("firefox", False), ("torbrowser", True)]


# -- the launcher's check: accepted, with the port of its control -------------------------------------------------

@pytest.mark.parametrize("kind, tor", KINDS)
@pytest.mark.parametrize("control", ["agent", "both"])
def test_the_agent_may_drive_firefox_and_tor_browser(kind, tor, control):
    a = checked("--browser", kind, "--browser-control", control, tor=tor)
    found = a.browser_container
    assert found["control"] == control and found["ports"] == [9222] and found["ready"] == 9222
    config = b.config(a)
    assert config["cdp_port"] == 9222 and config["kind"] == kind


@pytest.mark.parametrize("kind, tor", KINDS)
def test_with_control_human_nothing_listens(kind, tor):
    a = checked("--browser", kind, tor=tor)
    assert a.browser_container["ports"] == [] and b.config(a)["cdp_port"] is None
    assert "SANDBOX_AI_BROWSER_BIDI" not in b.agent_environment(a)
    assert b.browser_mcp(a) is False


def test_a_server_of_the_agents_own_cannot_take_the_mcp_servers_name():
    with pytest.raises(ValueError, match="sandbox-browser"):
        checked("--browser", "firefox", "--browser-control", "agent", "--mcp", "sandbox-browser")


def test_tor_browser_driven_by_the_agent_is_said_plainly_never_refused():
    """The user's rule: a note, no gate. What it means is said before it runs."""
    a = checked("--browser", "torbrowser", "--browser-control", "agent", tor=True)
    said = " ".join(b.notes(a))
    for words in ("the agent drives Tor Browser", "not inspected", "the privacy check", "can change its settings",
                  "navigator.webdriver", "Keep its security level", "weaken"):
        assert words in said, words
    assert "the agent can neither reach nor drive it" not in said


def test_tor_browser_driven_by_the_agent_names_everything_it_skips_and_the_lists_that_do_not_hold():
    """review 2026-12-02 r4-1: the agent's Tor Browser speaks SOCKS5 to tor itself - the connection proxy's allow-list,
    the DNS stub and the DNS blocklists, the secret guard, canaries and the privacy check are all skipped. The start's
    note says each of them, and with DNS lists in force says that they do not hold for this browser."""
    a = checked("--browser", "torbrowser", "--browser-control", "agent", tor=True)
    a._dns_lists_plan = {"settings": {"lists": [{"id": "x"}]}, "ids": ["hagezi-pro"], "missing": [], "unknown": [],
                         "exceptions": [], "stale": [], "ticked": ["hagezi-pro"]}
    said = " ".join(b.notes(a))
    for words in ("allow-list", "DNS blocklists", "secret guard", "do not hold for this browser", "hagezi-pro",
                  "canaries", "privacy check"):
        assert words in said, words
    plain = checked("--browser", "torbrowser", "--browser-control", "both", tor=True)
    plain._dns_lists_plan = {"settings": None, "ids": [], "missing": [], "unknown": [], "exceptions": [], "stale": [],
                             "ticked": []}
    said = " ".join(b.notes(plain))
    assert "allow-list" in said and "secret guard" in said and "do not hold for this browser" not in said
    human = checked("--browser", "torbrowser", tor=True)
    human._dns_lists_plan = a._dns_lists_plan
    assert "do not hold for this browser" not in " ".join(b.notes(human))  # (yours alone: the human's own browser)


def test_firefox_driven_by_the_agent_is_said_with_its_endpoint_and_server():
    a = checked("--browser", "firefox", "--browser-control", "agent")
    said = " ".join(b.notes(a))
    assert BIDI in said and "sandbox-browser" in said and "WebDriver BiDi" in said
    assert "DevTools" not in said


# -- the runtime: the Remote Agent on the port, never system access -----------------------------------------------

def test_firefox_starts_with_its_remote_agent_only_when_the_agent_drives():
    cfg = {"kind": "firefox", "screen": "1280x800x24", "cdp_port": 9222}
    argv = rt.command(cfg, Path("/p"))
    assert argv[argv.index("--remote-debugging-port") + 1] == "9222"
    assert not any("system-access" in word for word in argv)
    assert "--remote-debugging-port" not in rt.command({**cfg, "cdp_port": None}, Path("/p"))


def test_tor_browser_starts_with_its_remote_agent_only_when_the_agent_drives():
    cfg = {"kind": "torbrowser", "screen": "1280x800x24", "cdp_port": 9222, "security": "safer"}
    argv = rt.command(cfg, Path("/p"))
    assert argv[argv.index("--remote-debugging-port") + 1] == "9222"
    assert not any("system-access" in word for word in argv)
    assert "--remote-debugging-port" not in rt.command({**cfg, "cdp_port": None}, Path("/p"))


def test_the_remote_agent_leaves_the_browsers_own_settings():
    """The Remote Agent would set its 'recommended preferences' at its start (the pop-up blocker off and more): not
    in the human's Firefox, never in Tor Browser (its settings stay Tor Browser's own)."""
    assert rt.firefox_prefs({"cdp_port": 9222})["remote.prefs.recommended"] is False
    prefs = rt.tor_browser_prefs({"cdp_port": 9222, "security": "safer"})
    assert prefs["remote.prefs.recommended"] is False
    assert "remote.prefs.recommended" not in rt.tor_browser_prefs({"security": "safer"})


# -- what the agent is told, and its MCP server ----------------------------------------------------------------------

@pytest.mark.parametrize("kind, tor", KINDS)
def test_the_agents_environment_names_the_bidi_endpoint_and_its_server(kind, tor):
    a = checked("--browser", kind, "--browser-control", "agent", tor=tor)
    env = b.agent_environment(a)
    assert env["SANDBOX_AI_BROWSER_BIDI"] == BIDI and env["SANDBOX_AI_BROWSER_MCP"] == "sandbox-browser"
    assert "SANDBOX_AI_BROWSER_CDP" not in env
    chromium = checked("--browser", "chromium", "--browser-control", "agent")
    assert b.agent_environment(chromium)["SANDBOX_AI_BROWSER_CDP"] == "http://127.0.0.1:9222"
    assert "SANDBOX_AI_BROWSER_BIDI" not in b.agent_environment(chromium)


@pytest.mark.parametrize("agent", ["claude", "codex", "qwen"])
def test_the_harness_gets_the_server_as_a_stdio_command(agent):
    a = checked("--browser", "firefox", "--browser-control", "agent", agent=agent)
    assert s.stdio_mcp_names(a) == ["sandbox-browser"]
    assert s.mcp_bridge_args("sandbox-browser") == ["-I", "/sandbox/session/browser_mcp.py"]
    words = " ".join(s.mcp_agent_args(a))
    assert "sandbox-browser" in words and "/sandbox/session/browser_mcp.py" in words
    assert s.mcp_tool_timeouts(a)["sandbox-browser"] >= 120


def test_every_other_harness_gets_it_in_its_configuration():
    for agent in ("opencode", "hermes", "goose", "openhands", "nanobot", "dsh", "pi", "letta", "opencode2"):
        a = checked("--browser", "torbrowser", "--browser-control", "both", tor=True, agent=agent)
        text = json.dumps(s.agent_environment(a)) + json.dumps(s.hermes_files(a) if agent == "hermes" else
                                                               s.agent_files(a) if s.agent_managed(a) else {})
        assert "/sandbox/session/browser_mcp.py" in text, agent


def test_chromium_and_human_control_add_no_server():
    assert s.stdio_mcp_names(checked("--browser", "chromium", "--browser-control", "agent")) == []
    assert s.stdio_mcp_names(checked("--browser", "firefox")) == []


def test_the_server_is_in_the_session_folder(tmp_path):
    a = checked("--browser", "firefox", "--browser-control", "agent")
    files = s.browser_session_files(a)
    assert files["browser_mcp.py"] == (ROOT / "sandbox" / "browser_mcp.py").read_text()
    assert s.browser_session_files(checked("--browser", "firefox")) == {}


def test_the_intro_says_how_to_drive_it():
    for kind in ("firefox", "torbrowser"):
        item = intro.browser_item({"kind": kind, "control": "agent"})
        assert item["bidi"] == BIDI and item["cdp"] is None and item["mcp"] == "sandbox-browser"
        text = intro.text({"folders": [], "browser": item})
        assert "sandbox-browser" in text and BIDI in text and "browser_mcp.py --call" in text
    tor = intro.text({"folders": [], "browser": intro.browser_item({"kind": "torbrowser", "control": "both"})})
    assert "not inspected" in tor and "security level" in tor and "do not try" not in tor
    human = intro.text({"folders": [], "browser": intro.browser_item({"kind": "torbrowser", "control": "human"})})
    assert "do not try" in human


def test_run_json_records_the_bidi_endpoint():
    a = checked("--browser", "firefox", "--browser-control", "both")
    record = b.record(a, "agent-claude-1234abcd")
    assert record["bidi"] == BIDI and record["cdp"] is None
    found = st.record_browser({"browser": record})
    assert found["bidi"] == BIDI and found["cdp"] is None
    assert st.record_browser({"browser": {**record, "bidi": "ws://evil:1/x"}})["bidi"] is None


def test_a_host_port_relay_never_takes_the_control_port():
    net = load("net_for_firefox_agent_tests", "sandbox/net.py")
    with pytest.raises(ValueError, match="9222"):
        net.own_port({"run": "x", "browser": {"kind": "firefox", "control": "agent", "bidi": BIDI}}, [9222])


# -- Tor Browser's firewall: its group answers on its control port, and nothing more ----------------------------

def test_tor_browsers_group_answers_the_agent_on_its_control_port_only():
    """Every packet of Tor Browser's group but those to its SocksPort is refused (vpn.tor_browser_rules): the answers
    of its Remote Agent to the agent's connections would be too. Only answers (conntrack's reply direction) from port
    9222 to the pod's loopback pass - never a connection Tor Browser opens itself."""
    rules = vpn.tor_browser_rules()
    answer = "ip saddr 127.0.0.1 ip daddr 127.0.0.1 tcp sport 9222 ct direction reply meta skgid 951 accept"
    assert answer in rules
    assert rules.index(answer) < rules.index("meta skgid 951 reject with icmpx type admin-prohibited")
