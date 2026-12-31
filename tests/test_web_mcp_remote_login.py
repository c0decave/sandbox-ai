"""The web has no dead end for a remote MCP server's login (same as the app and the CLI): its row says whether it is
logged in and has Log in…, a check's or a start's fix that says `sandbox-ai mcp login NAME` is that button, the
doctor's fix "login" of "mcp-NAME" opens it (not an agent's login), and its terminal runs `sandbox-ai mcp login NAME` -
for another host's server here with --host (the browser where you are, the tokens there)."""
import shutil

import pytest

from test_web import FAKE_DOM, home, logged_in, run_driver  # noqa: F401 - the fixtures
import test_web as tw

w = tw.w
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
APP = tw.ROOT / "sandbox" / "web" / "app.js"

DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const opened = []; context.__opened = opened;
  vm.runInContext('openTerminal = (params, title, onClose) => { globalThis.__opened.push([params, title]); if (onClose) onClose(); };', context);
  let again = 0;
  answer = () => ({ output: "" });
  const mcpFix = vm.runInContext('mcpFix', context);
  const nodes = mcpFix("", "ct1", () => { again++; }, "MCP server elevenlabs needs your login at its provider: sandbox-ai mcp login elevenlabs");
  const buttons = nodes.flatMap(n => n.all()).filter(n => n.tagName === "button");
  result.buttons = buttons.map(n => n.textContent);
  buttons[0].fire("click"); await settle();
  result.opened = opened.slice(); result.again = again;
  const terminal = vm.runInContext('doctorFixTerminal', context);
  const fix = (kind, name, command) => ({ check: "c", fix: { kind, name, commands: [command], verdict: "offered" } });
  result.doctor = terminal(fix("login", "mcp-elevenlabs", ["sandbox-ai", "mcp", "login", "elevenlabs"]), "ct1");
  result.agent = terminal(fix("login", "codex", ["sandbox-ai", "login", "codex"]), "ct1");
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_login_fix_is_a_button_and_the_doctors_fix_opens_the_mcp_login(tmp_path):
    result = run_driver(tmp_path, DRIVER, "mcp-remote-login")
    assert result["buttons"] == ["Log in…"], result
    assert result["opened"] == [[{"kind": "mcp-login", "host": "ct1", "server": "elevenlabs"}, "log in to elevenlabs"]]
    assert result["again"] == 1, "the check runs again after the login's terminal"
    assert result["doctor"] == {"host": "ct1", "kind": "mcp-login", "server": "elevenlabs"}, result
    assert result["agent"] == {"host": "ct1", "kind": "login", "agent": "codex"}, "an agent's login stays the agent's"


def test_the_row_of_a_remote_server_says_its_login_and_offers_it():
    script = APP.read_text()
    row = script[script.index("const login = x.kind === \"remote\""):]
    row = row[:row.index("return el(\"tr\"")]
    assert "mcpLoginButton(x.name, host" in row and 't("needs login")' in row and 't("logged in")' in row


def test_the_mcp_login_terminal_runs_here_with_the_host_for_its_tokens(logged_in, monkeypatch):
    monkeypatch.setattr(w.module("hosts"), "load", lambda path=None: {"ct1": {"target": "dev@ct1.example.org"}})
    host, argv = w.terminal_command({"host": "local", "kind": "mcp-login", "server": "elevenlabs"})
    assert host == "local" and argv[-3:] == ["mcp", "login", "elevenlabs"], argv
    host, argv = w.terminal_command({"host": "ct1", "kind": "mcp-login", "server": "elevenlabs"})
    assert host == "local" and argv[-5:] == ["mcp", "login", "elevenlabs", "--host", "ct1"], argv
    assert "ssh" not in argv[0], "the login runs here: the browser is where you are"
    for bad in ({"server": "-x"}, {"server": "a b"}, {}, {"server": "x" * 40}):
        with pytest.raises(w.Refused):
            w.terminal_command({"host": "local", "kind": "mcp-login", **bad})
    with pytest.raises(w.Refused):
        w.terminal_command({"host": "nohost", "kind": "mcp-login", "server": "elevenlabs"})
