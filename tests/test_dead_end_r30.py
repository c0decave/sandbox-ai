"""Dead-end round R30 (MCP, pass 3): where `mcp allow`, `mcp login` and `mcp burp` stopped with a command to type,
the fix is offered and done right there - asked once on a terminal, and for the app and the web page (no terminal,
--json) the refusal carries the commands as its fix block, which they run in a terminal of the host."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "ghcr.io/x/calc@sha256:" + "a" * 64


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load("sandbox_mcp_r30", "mcp.py")
F = m.launcher().FIXES


@pytest.fixture()
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "rt"))
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    return tmp_path


WANTED = {"allow_tcp": ["192.168.1.33:27042"], "allow_private": [], "allow_hosts": []}


# -- mcp allow of an offline server -------------------------------------------------------------------------------------

def test_mcp_allow_of_an_offline_server_gives_it_the_targets_when_asked(home, monkeypatch):
    """It refused with "sandbox-ai mcp set NAME --network targets --allow-tcp IP:PORT gives it what you release" to
    type. Asked on a terminal (No first: it widens every later start), the network targets with the target are kept,
    and its running instance is restarted with it after a second question."""
    m.write_definition("calc", {"image": IMAGE, "network": "none"})
    monkeypatch.setattr(m, "instances", lambda name, include_stopped=False: ["calc"])
    asked, ran = [], []
    monkeypatch.setattr(F, "choice_asked", lambda question, **_: asked.append(question) or True)
    monkeypatch.setattr(F, "next_offered", lambda what, command, **_: ran.append(command) or 0)
    said = []
    result = m.allow_running("calc", WANTED, out=said.append, runs={})
    definition = m.read_config()[1]["calc"]
    assert definition["network"] == "targets" and definition["allow_tcp"] == ["192.168.1.33:27042"]
    assert len(asked) == 1 and "offline" in asked[0] and "192.168.1.33:27042" in asked[0]
    assert ran == [["sandbox-ai", "mcp", "restart", "calc"]]
    assert result["kept"] and result["instances"] == ["calc"] and "reaches 192.168.1.33:27042 now" in said[-1]
    assert "sandbox-ai mcp set" not in said[-1]


def test_mcp_allow_of_an_offline_server_without_a_terminal_carries_its_fix(home, monkeypatch):
    """The app and the web page (--json, no terminal): the refusal's fix block - mcp set with the targets, and the
    restart of what runs - which they run in a terminal of that host, then release it again. Nothing is changed."""
    m.write_definition("calc", {"image": IMAGE, "network": "none"})
    monkeypatch.setattr(m, "instances", lambda name, include_stopped=False: ["calc"])
    monkeypatch.setattr(F, "choice_asked", lambda question, **_: False)
    with pytest.raises(ValueError) as refused:
        m.allow_running("calc", WANTED, out=lambda line: None, runs={})
    text = str(refused.value)
    assert text.startswith("MCP server calc is offline")
    web = load("sandbox_webui_r30", "webui.py")
    ident, commands = web.said_fix(text)
    assert commands == [["sandbox-ai", "mcp", "set", "calc", "--network", "targets", "--allow-tcp",
                         "192.168.1.33:27042"], ["sandbox-ai", "mcp", "restart", "calc"]]
    assert m.read_config()[1]["calc"]["network"] == "none"
    # (and the command it names is one mcp set takes as it is)
    a = m.parser().parse_args(commands[0][2:])
    assert m.set_changes(a) == {"network": "targets", "allow_tcp": ["192.168.1.33:27042"]}


def test_mcp_allow_of_an_offline_server_end_to_end_without_a_terminal(home):
    env = {**os.environ, "XDG_STATE_HOME": str(home / "state"), "XDG_CONFIG_HOME": str(home / "cfg"),
           "XDG_RUNTIME_DIR": str(home / "rt"), "XDG_DATA_HOME": str(home / "data")}
    m.write_definition("calc", {"image": IMAGE, "network": "none"})
    done = subprocess.run([str(ROOT / "sandbox-ai"), "mcp", "allow", "calc", "--allow-tcp", "10.0.0.5:3000",
                           "--json"], capture_output=True, text=True, env=env, timeout=120, stdin=subprocess.DEVNULL)
    assert done.returncode != 0
    assert "What fixes it (copy these lines), then release it again:" in done.stderr, done.stderr
    assert "  sandbox-ai mcp set calc --network targets --allow-tcp 10.0.0.5:3000" in done.stderr
    assert "mcp restart" not in done.stderr, "nothing of it runs: no restart"


# -- mcp allow --keep of a command server -------------------------------------------------------------------------------

def test_mcp_allow_keep_of_a_command_server_keeps_it_in_its_options(home, monkeypatch):
    """It refused --keep with "open it there with sandbox-ai net allow mcp-NAME", which keeps nothing."""
    m.write_definition("tool", {"command": ["tool-mcp"], "options": ["--offline"]})
    ran = []
    monkeypatch.setattr(F, "run_one", lambda command, terminal=False: ran.append(command) or
                        (1, ["sandbox-ai net: no start named mcp-tool"]))
    result = m.allow_running("tool", {"allow_tcp": ["10.0.0.5:8080"], "allow_private": ["10.1.0.0/16"],
                                      "allow_hosts": []}, keep=True, out=lambda line: None, runs={})
    assert m.read_config()[1]["tool"]["options"] == ["--offline", "--allow-tcp", "10.0.0.5:8080", "--allow",
                                                       "10.1.0.0/16"]
    m.allow_running("tool", {"allow_tcp": [], "allow_private": ["10.1.0.0/16"], "allow_hosts": []}, keep=True,
                    out=lambda line: None, runs={})
    assert result["kept"] and result["instances"] == [] and "from its next start" in result["message"]
    m.allow_running("tool", {"allow_tcp": ["10.0.0.5:8080"], "allow_private": [], "allow_hosts": []}, keep=True,
                    out=lambda line: None, runs={})
    assert m.read_config()[1]["tool"]["options"].count("10.0.0.5:8080") == 1, "kept once"
    with pytest.raises(ValueError, match="TCP 443 only") as refused:
        m.allow_running("tool", {"allow_tcp": [], "allow_private": [], "allow_hosts": ["git.example.org:3000"]},
                        out=lambda line: None, runs={})
    assert "sandbox-ai net allow" not in str(refused.value)


# -- mcp burp / mcp endpoint of a server that is not added -----------------------------------------------------------

def test_mcp_burp_of_one_not_added_adds_it_when_asked_and_goes_on(home, monkeypatch):
    """It refused with "no Burp server burp: sandbox-ai mcp add burp" to type."""
    ran, defined = [], {}
    monkeypatch.setattr(m, "definitions", lambda: dict(defined))
    monkeypatch.setattr(F, "step_offered", lambda what, command, **_: ran.append((what, command)) or defined.update(
        burp={"image": IMAGE, "burp": {"mode": "container", "edition": "community"}}) or 0)
    monkeypatch.setattr(m.burp_module(), "is_burp", lambda definition: isinstance(definition, dict)
                        and "burp" in definition)
    assert m.cli(["burp", "check"]) == 0
    (what, command), = ran
    assert command == ["sandbox-ai", "mcp", "add", "burp"] and "host mode" in what


def test_mcp_burp_json_of_one_not_added_carries_the_add_as_its_fix(home):
    with pytest.raises(ValueError) as refused:
        m.cli(["burp", "extension", "--as", "burp2", "--json"])
    web = load("sandbox_webui_r30b", "webui.py")
    _ident, commands = web.said_fix(str(refused.value))
    assert commands == [["sandbox-ai", "mcp", "add", "burp", "--as", "burp2"]]


def test_mcp_endpoint_of_one_not_added_asks_its_address_and_adds_it(home, monkeypatch):
    """It refused with "sandbox-ai mcp add x64dbg --endpoint http://ADDRESS:9094/" to type."""
    asked_for = m.endpoint_asked
    monkeypatch.setattr(F, "on_terminal", lambda: True)
    monkeypatch.setattr(m, "endpoint_asked", lambda name, read=None: "http://192.168.56.10:9094/")
    ran = []
    monkeypatch.setattr(F, "run_one", lambda command, terminal=False: ran.append(command) or (1, []))
    with pytest.raises(ValueError, match="it was not added"):
        m.cli(["endpoint", "dbg", "check"])
    assert ran == [["sandbox-ai", "mcp", "add", "x64dbg", "--as", "dbg", "--endpoint", "http://192.168.56.10:9094/"]]
    asked = []
    assert asked_for("x64dbg", read=lambda prompt: asked.append(prompt) or "  ") is None
    assert "its address on your machine" in asked[0]


def test_mcp_set_of_a_catalog_server_not_added_adds_it_when_asked_then_sets_it(home, monkeypatch):
    """It refused with "add it with sandbox-ai mcp add NAME" to type, the change lost."""
    added = []
    fix = F.fix("mcp", "duckdb", "MCP server duckdb is not added", "add it from its catalog",
                [["sandbox-ai", "mcp", "add", "duckdb"]])
    monkeypatch.setattr(m, "adding_fixes", lambda a, names: ([fix], "medium"))
    monkeypatch.setattr(m.launcher(), "offer_fixes", lambda exc, **_: added.append(exc.fixes) or m.write_definition(
        "duckdb", {"image": IMAGE, "network": "none"}))
    assert m.cli(["set", "duckdb", "--memory", "2g"]) == 0
    assert added == [[fix]] and m.read_config()[1]["duckdb"]["memory"] == "2g"
    with pytest.raises(ValueError, match="defined nowhere") as refused:
        m.cli(["set", "other", "--memory", "2g", "--json"])
    assert refused.value.fixes == [fix]


# -- the web page: Change… (mcp set) ------------------------------------------------------------------------------------

import shutil  # noqa: E402

import test_web as tw  # noqa: E402
from test_web import home as web_home, logged_in  # noqa: E402,F401  (fixtures)


def test_the_web_api_changes_a_server_and_asks_first_for_what_widens_it(logged_in):
    """Dead-end round R30: the page had no way to change a server (limits, network, variables, folders, VPN) but
    `sandbox-ai mcp set` on that host."""
    logged_in.runner.answers[("mcp", "set")] = (0, json.dumps({"server": "frida", "message": "set"}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/frida/set", {"memory": "2g", "cpus": "1.5", "pids": "256",
                                                                     "tool_timeout": "600", "env": ["TOKEN@GH"]})
    assert status == 200, out
    assert logged_in.runner.calls[-1][1][-8:] == ["mcp", "set", "frida", "--memory=2g", "--cpus=1.5", "--pids=256",
                                                  "--tool-timeout=600", "--env=TOKEN@GH"][-7:] + ["--json"]
    for body, action in (({"network": "lan"}, "mcp-lan"), ({"allow_tcp": ["10.0.0.5:22"]}, "mcp-allow"),
                         ({"mounts": [{"target": "/data", "host": "/home/alice/data", "mode": "rw"}]},
                          "mcp-writable-mount"), ({"stop": True}, "mcp-stop")):
        status, out = logged_in("POST", "/api/hosts/ct1/mcp/frida/set", body)
        assert status == 400 and out.get("confirm") == action, (body, out)
        status, out = logged_in("POST", "/api/hosts/ct1/mcp/frida/set", {**body, "confirm": True})
        assert status == 200, (body, out)
    assert logged_in.runner.calls[-1][1][-2:] == ["--stop", "--json"]
    for body in ({}, {"memory": "2g; rm -rf /"}, {"network": "everything"}, {"allow_hosts": ["x y"], "confirm": True},
                 {"pids": "-1"}):
        status, out = logged_in("POST", "/api/hosts/ct1/mcp/frida/set", body)
        assert status == 400, (body, out)


SET_DRIVER = tw.FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "mcp"; state.host = "ct1";', context);
  const servers = [
    { name: "frida", kind: "image", status: "running", command: "x", serves: [], catalog: "mcp", limits: { memory: "1g", cpus: 2, pids: 512, tmp: "64m" }, definition: {} },
    { name: "demo", kind: "command", status: "stopped", command: "y", serves: [], catalog: "built-in", definition: {} }];
  answer = (method, path) => (method === "GET" ? servers : { server: "frida", message: "MCP server frida: memory set" });
  await vm.runInContext("pages.mcp(__main)", context); await settle();
  const rowOf = (name) => main.all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === name);
  result.demoButtons = rowOf("demo").all().filter(n => n.tagName === "button").map(n => n.textContent);
  button(rowOf("frida"), "Change…").fire("click"); await settle();
  const byId = (id) => main.all().find(n => n.id === id);
  result.placeholder = byId("mcp-set-frida-memory").getAttribute("placeholder");
  byId("mcp-set-frida-memory").value = "2g";
  byId("mcp-set-frida-targets").value = "192.168.1.33:27042, gitea.example.org:443 10.1.0.0/16";
  byId("mcp-set-frida-env").value = "TOKEN@GH\nMODE=fast";
  byId("mcp-set-frida-mounts").value = "/data=/home/alice/data:rw";
  calls.length = 0;
  button(rowOf("frida"), "Change").fire("click"); await settle();
  result.before = calls.filter(c => c.method === "POST").length;
  button(main, "Yes, change it").fire("click"); await settle();
  result.sent = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_web_page_changes_a_server_asked_first(tmp_path):
    result = tw.run_driver(tmp_path, SET_DRIVER, "mcp-set")
    assert "Change…" not in result["demoButtons"], "a built-in server is in no mcp.json"
    assert result["placeholder"] == "1g" and result["before"] == 0
    assert result["sent"] == [["/api/hosts/ct1/mcp/frida/set", {
        "memory": "2g", "allow_tcp": ["192.168.1.33:27042"], "allow_hosts": ["gitea.example.org:443"],
        "allow_private": ["10.1.0.0/16"], "env": ["TOKEN@GH", "MODE=fast"],
        "mounts": [{"target": "/data", "host": "/home/alice/data", "mode": "rw"}], "confirm": True}]]


LOGIN_DRIVER = tw.FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "mcp"; state.host = "ct1";', context);
  const servers = [
    { name: "plain", kind: "remote", status: "stopped", command: "remote https://a.example.org/mcp", serves: [], catalog: "remote", endpoint: true, login: { logged_in: null, needed: false }, definition: {} },
    { name: "keyed", kind: "remote", status: "stopped", command: "remote https://b.example.org/mcp, API key (Bearer)", serves: [], catalog: "remote", endpoint: true, login: { logged_in: false, needed: true, kind: "key" }, definition: {} }];
  answer = (method, path) => servers;
  await vm.runInContext("pages.mcp(__main)", context); await settle();
  const rowOf = (name) => main.all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === name);
  for (const name of ["plain", "keyed"]) result[name] = rowOf(name).all().filter(n => n.tagName === "button").map(n => n.textContent);
  result.plainState = rowOf("plain").children[1].textContent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_web_page_offers_the_login_of_every_remote_server_and_a_keys_own_button(tmp_path):
    """A server added without a login may want one after all (its relay says so): its row has Log in… too; one with
    an API key has API key… (its key typed in a terminal)."""
    result = tw.run_driver(tmp_path, LOGIN_DRIVER, "mcp-logins")
    assert "Log in…" in result["plain"] and "needs login" not in result["plainState"]
    assert "API key…" in result["keyed"] and "Change…" not in result["keyed"]
