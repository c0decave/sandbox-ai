"""Dead-end round R20 on the web page: a remote MCP server (hosted on the internet: `mcp add NAME --url URL`, or a
preset such as elevenlabs) could not be added from the page at all - only with that command on the host. The MCP
page has its card now: the service runs `mcp add` on the host, a name it has is replaced only when confirmed, and the
OAuth login follows right away in a terminal of the page (mcp-login)."""
import json
import shutil

import pytest

import test_web as tw
from test_web import home, logged_in  # noqa: F401  (fixtures)


def test_the_api_adds_a_remote_server_and_says_its_login_follows(logged_in):
    logged_in.runner.answers[("mcp", "list")] = (0, "[]", "")
    logged_in.runner.answers[("mcp", "add")] = (0, "sandbox-ai mcp: hosted added: remote https://mcp.example.org/mcp, "
                                                   "OAuth login\nsandbox-ai mcp: log in to it once (your browser "
                                                   "opens): sandbox-ai mcp login hosted\n", "")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp-remote", {"name": "hosted", "url": "https://mcp.example.org/mcp",
                                                                  "scope": "read  write", "client_id": "mine"})
    assert status == 200 and out["server"] == "hosted" and out["login"] is True, out
    assert logged_in.runner.calls[-1][1][-6:] == ["mcp", "add", "--url=https://mcp.example.org/mcp",
                                                  "--oauth-client-id=mine", "--oauth-scope=read write", "hosted"]
    # a preset: no URL; no login: none follows
    logged_in.runner.answers[("mcp", "add")] = (0, "sandbox-ai mcp: open added\n", "")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp-remote", {"name": "open", "url": "https://o.example.org/",
                                                                  "no_login": True})
    assert status == 200 and out["login"] is False
    assert logged_in.runner.calls[-1][1][-4:] == ["add", "--url=https://o.example.org/", "--no-login", "open"]
    status, out = logged_in("POST", "/api/hosts/ct1/mcp-remote", {"name": "elevenlabs"})
    assert status == 200 and logged_in.runner.calls[-1][1][-3:] == ["mcp", "add", "elevenlabs"]


def test_the_api_refuses_what_is_no_remote_server_and_asks_before_a_replace(logged_in):
    for body in ({"name": "-x", "url": "https://a.example.org/"}, {"name": "a", "url": "http://a.example.org/"},
                 {"name": "a", "url": "https://a.example.org/ --x"}, {"name": "a", "client_id": "x"},
                 {"name": "a", "url": "https://a.example.org/", "scope": 'a"b'}):
        status, out = logged_in("POST", "/api/hosts/ct1/mcp-remote", body)
        assert status == 400, (body, out)
    logged_in.runner.answers[("mcp", "list")] = (0, json.dumps([{"name": "hosted"}]), "")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp-remote", {"name": "hosted", "url": "https://a.example.org/"})
    assert status == 400 and out.get("confirm") == "mcp-replace", out
    assert not any(call[1][-3:-1] == ["mcp", "add"] for call in logged_in.runner.calls)


DRIVER = tw.FAKE_DOM + r"""
(async () => {
  const result = {}, terminals = [];
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "mcp"; state.host = "ct1";', context);
  context.__terminals = terminals;
  vm.runInContext('openTerminal = (params, title, done) => { __terminals.push([params, title]); };', context);
  let replaceAsked = false;
  answer = (method, path, body) => {
    if (method === "GET") return [];
    if (path.endsWith("/mcp-catalog")) return { entries: [], problems: [], output: "" };
    if (path.endsWith("/mcp-remote")) {
      const sent = JSON.parse(body);
      result.sent = (result.sent || []).concat([sent]);
      if (sent.name === "taken" && !sent.confirm) { replaceAsked = true; return { __status: 400, __error: "taken: replace", __confirm: "mcp-replace" }; }
      return { output: "added", server: sent.name, login: !sent.no_login };
    }
    return {};
  };
  await vm.runInContext("pages.mcp(__main)", context); await settle();
  const field = (id) => main.all().find(n => n.id === id);
  field("mcp-remote-name").value = "hosted"; field("mcp-remote-url").value = "https://mcp.example.org/mcp";
  field("mcp-remote-no-login").checked = false; field("mcp-remote-sse").checked = false;
  field("mcp-remote-client-id").value = ""; field("mcp-remote-scope").value = "";
  button(main, "Add the remote server").fire("click"); await settle();
  result.terminals = terminals.map(([params]) => params);
  field("mcp-remote-name").value = "taken";
  button(main, "Add the remote server").fire("click"); await settle();
  result.replaceAsked = replaceAsked;
  const yes = button(main, "Yes, replace it");
  result.question = !!yes;
  if (yes) { yes.fire("click"); await settle(); }
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_adds_a_remote_server_then_opens_its_login(tmp_path):
    result = tw.run_driver(tmp_path, DRIVER, "mcp-remote")
    assert result["sent"][0] == {"name": "hosted", "url": "https://mcp.example.org/mcp", "no_login": False,
                                 "sse": False, "client_id": "", "scope": ""}
    assert result["terminals"] == [{"kind": "mcp-login", "host": "ct1", "server": "hosted"}]
    assert result["replaceAsked"] and result["question"], "a name it has: asked in place"
    assert result["sent"][-1]["name"] == "taken" and result["sent"][-1]["confirm"] is True
