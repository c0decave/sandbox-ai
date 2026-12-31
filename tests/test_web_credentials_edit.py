"""The web interface's routes for editing credentials and giving them to sandboxes that run (2026-11-19): each asks
first (its policy key), checks every value before anything runs, and passes values as --flag=VALUE or after "--" so
none is read as another option. Through the real Service and Api down to the command line (test_web_matrix: only the
process is faked); the command lines that work are in test_web_matrix.ACTIONS."""
import json
import shutil

import pytest

from test_web import FAKE_DOM, run_driver
from test_web_matrix import Web, home  # noqa: F401 - the isolated XDG folders of the web's tests


def post(path, body, host="local"):
    web = Web()
    status, _, data = web.request("POST", f"/api/hosts/{host}{path}", body, web.headers("full"))
    return status, json.loads(data), web.processes.args()


@pytest.mark.parametrize("path, body, key", [
    ("/git-logins/edit", {"url": "https://github.com", "user": "bob"}, "login-edit"),
    ("/publish-logins/pypi/edit", {"secret": "PYPI2"}, "login-edit"),
    ("/secrets/GH_TOKEN/rename", {"new": "GH_PUSH"}, "secret-rename"),
    ("/secrets/GH_TOKEN/send", {"host": "ct1"}, "secret-send"),
    ("/session-logins/give", {"run": "web", "fingerprint": "abcdef12"}, "login-give"),
    ("/vpn/mv/set", {"settings": {"provider": "office"}}, "vpn-replace"),
])
def test_each_change_is_refused_until_it_is_confirmed_and_names_its_policy_key(path, body, key):
    status, answer, ran = post(path, body)
    assert status == 400 and answer.get("confirm") == key and ran == [], answer
    status, answer, ran = post(path, {**body, "confirm": True})
    assert status == 200 and len(ran) == 1, answer


def test_a_secret_that_replaces_one_on_the_other_host_is_asked_about_twice():
    """`secrets send --replace` replaces a value on another machine: its own key (secret-replace) on top of the
    send's - both are the one {"confirm": true} of the page's second question, which names it."""
    status, answer, ran = post("/secrets/GH_TOKEN/send", {"host": "ct1", "replace": True, "confirm": True})
    assert status == 200 and ran == [("local", ["secrets", "send", "GH_TOKEN", "ct1", "--yes", "--replace"])]
    status, answer, ran = post("/secrets/GH_TOKEN/send", {"host": "ct1", "replace": True})
    assert status == 400 and ran == []


@pytest.mark.parametrize("path, body, reason", [
    ("/git-logins/edit", {"url": "https://github.com", "confirm": True}, "nothing to change"),
    ("/git-logins/edit", {"url": "https://github.com", "new_url": "ftp://x", "confirm": True}, ""),
    ("/git-logins/edit", {"url": "https://github.com", "user": "a b", "confirm": True}, "user is"),
    ("/git-logins/edit", {"url": "https://github.com", "secret": "--keep", "confirm": True}, ""),
    ("/git-logins/edit", {"url": "--help", "user": "bob", "confirm": True}, ""),
    ("/publish-logins/pypi/edit", {"confirm": True}, "nothing to change"),
    ("/publish-logins/nokind/edit", {"secret": "X", "confirm": True}, ""),
    ("/publish-logins/pypi/edit", {"url": "http://plain.example.org", "confirm": True}, ""),
    ("/secrets/GH_TOKEN/rename", {"new": "GH_TOKEN", "confirm": True}, "another name"),
    ("/secrets/GH_TOKEN/rename", {"new": "9bad", "confirm": True}, ""),
    ("/secrets/GH_TOKEN/rename", {"confirm": True}, ""),
    ("/secrets/GH_TOKEN/send", {"host": "local", "confirm": True}, "another host"),
    ("/secrets/GH_TOKEN/send", {"host": "--yes", "confirm": True}, ""),
    ("/secrets/GH_TOKEN/send", {"host": "ct1", "as": "bad name", "confirm": True}, ""),
    ("/session-logins/give", {"run": "web", "confirm": True}, "fingerprint"),
    ("/session-logins/give", {"run": "web", "fingerprint": "nothex!!", "confirm": True}, "fingerprint"),
    ("/session-logins/give", {"run": "web", "agent": "bash", "fingerprint": "abcdef12", "confirm": True}, ""),
    ("/session-logins/give", {"run": "--host", "fingerprint": "abcdef12", "confirm": True}, ""),
    ("/session-logins/give", {"run": "web", "from_session": "a b", "fingerprint": "abcdef12", "confirm": True}, ""),
    ("/vpn/mv/set", {"settings": {}, "confirm": True}, "settings is"),
    ("/vpn/mv/set", {"settings": {"wireguard": "x"}, "confirm": True}, "settings is"),
    ("/vpn/mv/set", {"settings": {"provider": "two\nlines"}, "confirm": True}, "one line"),
    ("/vpn/mv/set", {"settings": {"exit-node": ""}, "confirm": True}, "one line"),
])
def test_a_value_that_is_none_is_refused_before_anything_runs(path, body, reason):
    status, answer, ran = post(path, body)
    assert status == 400 and ran == [], (answer, ran)
    assert reason in json.dumps(answer), answer


def test_a_login_is_shown_without_a_question_and_given_only_with_the_fingerprint_shown():
    """check_only runs the dry run (it changes nothing: no question); the give carries --yes and --expect, so only
    the login that was shown is given - on the host of the page."""
    status, _, ran = post("/session-logins/give", {"run": "web", "agent": "codex", "check_only": True}, host="ct1")
    assert status == 200 and ran == [("ct1", ["login", "give", "web", "codex", "--dry-run", "--json"])]
    status, _, ran = post("/session-logins/give", {"run": "web", "agent": "codex", "fingerprint": "0123abcd",
                                                   "confirm": True}, host="ct1")
    assert status == 200 and ran == [("ct1", ["login", "give", "web", "codex", "--yes", "--expect=0123abcd",
                                              "--json"])]


def test_a_session_gets_the_setup_token_with_the_fingerprint_shown_on_the_page_host():
    """Login... on a start's row: the setup token is offered (dry run, no question), then given with --yes, --expect
    and --restart (sandbox-ai login give RUN claude --setup-token) - on the page's host, never another agent's."""
    status, _, ran = post("/session-logins/give", {"run": "web", "agent": "claude", "setup_token": True,
                                                   "check_only": True}, host="ct1")
    assert status == 200 and ran == [("ct1", ["login", "give", "web", "claude", "--setup-token", "--dry-run",
                                              "--json"])]
    status, _, ran = post("/session-logins/give", {"run": "web", "agent": "claude", "setup_token": True,
                                                   "fingerprint": "0123abcd", "restart": True, "confirm": True},
                          host="ct1")
    assert status == 200 and ran == [("ct1", ["login", "give", "web", "claude", "--setup-token", "--yes",
                                              "--expect=0123abcd", "--restart", "--json"])]
    for body in ({"run": "web", "agent": "codex", "setup_token": True},
                 {"run": "web", "agent": "claude", "setup_token": True, "from_session": "other"}):
        status, answer, ran = post("/session-logins/give", {**body, "check_only": True}, host="ct1")
        assert status == 400 and ran == [] and "setup_token" in json.dumps(answer), answer


def test_a_setup_token_typed_on_the_page_goes_on_standard_input_never_in_the_command_line():
    """Logins, Claude setup token: kept on that host with the token on its standard input (no argument, no log of
    the command shows it); a value that is no token is refused before anything runs."""
    web = Web()
    token = "sk-ant-oat01-" + "t" * 40  # (no real token: a made-up one of the shape claude setup-token prints)
    status, _, data = web.request("POST", "/api/hosts/ct1/claude-setup-token", {"token": token},
                                  web.headers("full"))
    assert status == 200, data
    kept = [entry for entry in web.processes.log if entry["args"][:3] == ["login", "claude", "--setup-token"]]
    assert [entry["args"] for entry in kept] == [["login", "claude", "--setup-token"]]
    assert kept[0]["host"] == "ct1" and kept[0]["input"] == token + "\n"
    assert not any(token in json.dumps(entry["args"]) for entry in web.processes.log)
    for bad in ("", "short", "two words in it here", {"x": 1}):
        status, answer, ran = post("/claude-setup-token", {"token": bad, "confirm": True}, host="ct1")
        assert status == 400 and ran == [], answer
    status, _, ran = post("/claude-setup-token", {"from_secret": "MY_SETUP_TOKEN", "confirm": True}, host="ct1")
    assert status == 200 and ran == [("ct1", ["login", "claude", "--setup-token", "--from-secret=MY_SETUP_TOKEN"])]


def test_vpn_settings_go_in_a_fixed_order_and_the_name_after_two_dashes():
    status, _, ran = post("/vpn/mv/set", {"settings": {"hostname": "box", "provider": "office",
                                                       "bootstrap-attempts": "default"}, "confirm": True})
    assert status == 200 and ran == [("local", ["vpn", "set", "--provider=office", "--hostname=box",
                                                "--bootstrap-attempts=default", "--", "mv"])]


SEND_DRIVER = FAKE_DOM + r"""
const confirmText = (node) => { const c = node.all().find(n => n.className === "confirm"); return c ? c.textContent : null; };
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const labelled = (text) => main.all().find(n => n.tagName === "button" && (n.attributes["aria-label"] || "").startsWith(text));
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "local"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  // the service's refusal as Api.failed makes it: the code command-failed, the command's own words as the message
  const kept = { __status: 502, __code: "command-failed", __params: { host: "local", command: "sandbox-ai secrets", status: "1" },
    __error: "sandbox-ai secrets on local: exit status 1: sandbox-ai secrets: ct1 keeps a secret GITEA_TOKEN already: add --replace to replace its value there (everything that names it on that host gets the new one), or send it under another name (--as NAME)" };
  answer = (method, path, sent) => {
    if (method === "GET") return path.endsWith("/vault") ? { backend: "file" } : [{ name: "GITEA_TOKEN", store: "file" }];
    return path.endsWith("/send") && !JSON.parse(sent).replace ? kept : { output: "GITEA_TOKEN sent to ct1" };
  };
  vm.runInContext('state.page = "secrets";', context);
  await vm.runInContext("pages.secrets(__main)", context); await settle();
  labelled("Send to another host…").fire("click"); await settle();
  main.all().find(n => n.tagName === "input" && !["secret-name", "secret-value"].includes(n.attributes.id)).value = "ct1";
  button(main, "Save…").fire("click"); await settle();
  result.first = confirmText(main);
  button(main, "Yes, send it").fire("click"); await settle();
  result.second = confirmText(main);
  const yes = button(main, "Yes, replace it");
  if (yes) { yes.fire("click"); await settle(); }
  result.posts = posts();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_asks_about_the_replace_when_the_other_host_keeps_that_secret_already(tmp_path):
    """Review 0.2.81 d: the page looked for the command's "already ... --replace" in its own words for the refusal's
    code ("sandbox-ai secrets failed on local (exit status 1).") - never there - so the second question never came,
    and the notice said to add --replace, which the page has no other way to do."""
    result = run_driver(tmp_path, SEND_DRIVER, "send-replace")
    assert result["first"].startswith("Send the secret GITEA_TOKEN from local to ct1?")
    assert result["second"] and result["second"].startswith("ct1 keeps a secret GITEA_TOKEN already: replace its value there?")
    assert result["posts"] == [["/api/hosts/local/secrets/GITEA_TOKEN/send", {"host": "ct1", "confirm": True}],
                               ["/api/hosts/local/secrets/GITEA_TOKEN/send", {"host": "ct1", "confirm": True, "replace": True}]]
