"""Dead-end round R15 (0.2.90 gate, second pass): network, approvals, security modes, secrets, Git and publish logins,
the Claude setup token, the kill switch and VPN profiles - the refusals of this area that ended in a line to type,
now offered and done in place (a terminal asks once; the block of fixes.refusal and the dry run's {"refused",
"fixes"} line for the app and the web UI)."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


fixes = load("sandbox_ai_fixes_r15", "sandbox/fixes.py")


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    env = {"XDG_CONFIG_HOME": str(tmp_path / "cfg"), "XDG_DATA_HOME": str(tmp_path / "data"),
           "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_CACHE_HOME": str(tmp_path / "cache"),
           "SANDBOX_AI_SECRETS": "file", "SANDBOX_AI_SECRETS_PLAIN": "1"}
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("SANDBOX_AI_FIX", raising=False)
    (tmp_path / "ws").mkdir()
    return {**os.environ, **env}, tmp_path / "ws"


def sandbox_ai(env, cwd, *args, data=None):
    return subprocess.run([str(ROOT / "sandbox-ai"), *args], cwd=cwd, env=env, input=data,
                          stdin=None if data is not None else subprocess.DEVNULL, capture_output=True, text=True,
                          timeout=120)


# --- a start with --auth-setup-token and no token kept: the token asked for and kept in place ---------------------

def test_no_setup_token_kept_is_a_fix_of_the_start():
    """Was: "--auth-setup-token: no Claude setup token is kept; keep one with: sandbox-ai login claude --setup-token"
    - a line to type, no fix: the start's terminal asked nothing, the app's and the web's checks offered nothing."""
    said = ("--auth-setup-token: no Claude setup token is kept; keep one with: sandbox-ai login claude --setup-token "
            "(it asks for the token claude setup-token printed)")
    found = fixes.recognised(said)
    assert [item["id"] for item in found] == ["login:claude-setup-token"]
    item = found[0]
    assert item["commands"] == [["sandbox-ai", "login", "claude", "--setup-token"]]
    assert item["terminal"] and item["verdict"] == "offered" and item["needed"]
    # in every mode: it adds nothing unsigned and opens no network
    assert fixes.judge(found, "paranoid")[0]["verdict"] == "offered"


def test_a_start_without_the_token_carries_the_fix_for_the_app_and_the_web(isolated):
    env, ws = isolated
    done = sandbox_ai(env, ws, "claude", "--auth-setup-token", "--dry-run")
    assert done.returncode != 0 and "no Claude setup token is kept" in done.stderr
    line = next(json.loads(text) for text in done.stdout.splitlines() if text.startswith("{"))
    assert "no Claude setup token is kept" in line["refused"]
    assert [item["id"] for item in line["fixes"]] == ["login:claude-setup-token"]
    assert line["fixes"][0]["commands"] == [["sandbox-ai", "login", "claude", "--setup-token"]]


# --- login claude --setup-token --from-secret NAME that is not kept: kept right there, then taken -------------------

def test_from_a_secret_not_kept_asks_for_it_and_takes_it(tmp_path, monkeypatch, capsys):
    """Was: "no secret NAME; keep one with: sandbox-ai secrets set NAME" and exit status 1."""
    login = load("sandbox_ai_login_r15", "sandbox/login.py")
    kept = {}

    class Store:
        @staticmethod
        def get(name):
            return kept.get(name)

        @staticmethod
        def name_offered(name, nothing=""):  # (a valid name: as it is - secret_store.name_offered)
            return name

    offered = []

    def secret_offered(name, what="", **_kw):
        offered.append((name, what))
        kept[name] = "fake-setup-token-0123456789abcdef"
        return True

    taken = []

    class Token:
        @staticmethod
        def central():
            return None

        @staticmethod
        def keep(value):
            taken.append(value)
            return {"fingerprint": "0123abcd"}

    fake = type("L", (), {"load_secret_store_module": staticmethod(lambda: Store),
                          "printable": staticmethod(str),
                          "chosen_login": staticmethod(lambda agent: None),  # (no named login: the default one)
                          "FIXES": type("F", (), {"secret_offered": staticmethod(secret_offered)})})
    monkeypatch.setattr(login, "launcher", lambda: fake)
    monkeypatch.setattr(login, "claude_token", lambda: Token)
    args = type("A", (), {"logout": False, "from_secret": "MY_TOKEN"})
    lines = []
    assert login.setup_token(args, out=lines.append) == 0
    assert offered and offered[0][0] == "MY_TOKEN"
    assert taken == ["fake-setup-token-0123456789abcdef"]
    assert "Kept the Claude setup token" in lines[-1]
    # declined (or no terminal): the refusal as before
    kept.clear()
    monkeypatch.setattr(fake.FIXES, "secret_offered", staticmethod(lambda name, what="", **_kw: False))
    with pytest.raises(ValueError, match="no secret MY_TOKEN; keep one with: sandbox-ai secrets set MY_TOKEN"):
        login.setup_token(args, out=lines.append)


# --- several sandboxes run and none is named: asked which one on a terminal -----------------------------------------

net = load("sandbox_ai_net_r15", "sandbox/net.py")


def two_runs():
    return {"r-a": {"run": "r-a", "name": "beta", "workspace": "/home/alice/one"},
            "r-b": {"run": "r-b", "name": "alpha", "workspace": "/home/alice/two"}}


def test_several_running_ask_which_one_on_a_terminal(monkeypatch, capsys):
    """Was: "several sandboxes run; name one: beta, alpha" - the command typed again with a name, for every live
    command (net allow/show/cut, mode, secrets give, git-logins give, approvals blocked, rules reload ...)."""
    monkeypatch.setattr(net, "label", lambda run, record: record["name"])
    asked = []
    record = net.choose(two_runs(), None, cwd="/home/alice/elsewhere", command="net allow", terminal=True,
                        read=lambda prompt: asked.append(prompt) or "1")
    assert record["run"] == "r-b"  # (listed A-Z: alpha first)
    shown = capsys.readouterr().err
    assert "1) alpha" in shown and "2) beta" in shown and "net allow" in asked[0]
    # nothing chosen, or no terminal: the refusal as before, with the names
    def ended(prompt):
        raise EOFError  # (Ctrl-D)
    for read in (lambda prompt: "", lambda prompt: "7", lambda prompt: "x", ended):
        with pytest.raises(ValueError, match="several sandboxes run; name one: beta, alpha"):
            net.choose(two_runs(), None, cwd="/home/alice/elsewhere", command="net allow", terminal=True, read=read)
    with pytest.raises(ValueError, match="several sandboxes run; name one"):
        net.choose(two_runs(), None, cwd="/home/alice/elsewhere", command="net allow", terminal=False)
    # this folder's one is taken without a question, as before
    assert net.choose(two_runs(), None, cwd="/home/alice/one", terminal=True,
                      read=lambda prompt: pytest.fail("asked"))["run"] == "r-a"


# --- a login's check that finds a secret missing: kept right there (terminal; the web's value field) ----------------

def test_git_logins_check_keeps_a_missing_secret_after_the_question(isolated, monkeypatch):
    """Was: "URL: the secret NAME is missing" and exit status 1 - the secret to keep with a command of its own."""
    env, ws = isolated
    added = sandbox_ai(env, ws, "git-logins", "add", "https://git.example.org", "--secret", "GITEA_TOKEN")
    assert added.returncode == 0, added.stderr
    gl = load("sandbox_ai_git_logins_r15", "sandbox/git_logins.py")
    store = gl.launcher().load_secret_store_module()
    asked = []

    def secret_offered(name, what="", **_kw):
        asked.append((name, what))
        store.store().set(name, "ghp_" + "a" * 36, plain=True)  # (as `secrets set NAME` keeps it: the files)
        return True
    monkeypatch.setattr(gl.launcher().FIXES, "secret_offered", secret_offered)
    lines = []
    assert gl.main(["check"], out=lines.append) == 0, lines
    assert asked == [("GITEA_TOKEN", "the Git login for https://git.example.org")]
    assert [line.split() for line in lines] == [["SERVER", "SECRET", "STATE"],
                                                ["https://git.example.org", "GITEA_TOKEN", "ok"]]
    # without a terminal: said as before (the web's Check offers the value field for it)
    done = sandbox_ai(env, ws, "publish-logins", "add", "pypi", "--secret", "PYPI_TOKEN")
    assert done.returncode == 0, done.stderr
    checked = sandbox_ai(env, ws, "publish-logins", "check")
    assert checked.returncode == 1 and "sandbox-ai secrets set PYPI_TOKEN" in checked.stdout


try:
    from test_web import FAKE_DOM, run_driver  # noqa: E402 - the web page's node driver
except Exception:  # noqa: BLE001 - (no web test helpers: the node test is skipped)
    FAKE_DOM = run_driver = None
NODE = pytest.mark.skipif(not shutil.which("node") or FAKE_DOM is None, reason="needs node")

CHECK_DRIVER = (FAKE_DOM or "") + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  answer = () => ({ output: "" });
  const box = vm.runInContext('el("div", {})', context);
  main.append(box);
  let again = 0;
  vm.runInContext('checkResult', context)(box, { ok: false, output: "https://git.example.org: the secret GITEA_TOKEN is missing" }, "ct1", () => { again++; });
  result.buttons = box.all().filter(n => n.tagName === "button").map(n => n.textContent);
  result.labels = box.all().filter(n => n.tagName === "label").map(n => n.textContent);
  const fine = vm.runInContext('el("div", {})', context);
  vm.runInContext('checkResult', context)(fine, { ok: true, output: "https://git.example.org: ok" }, "ct1", () => { again++; });
  result.fine = fine.all().filter(n => n.tagName === "button").length;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_web_check_of_a_login_offers_the_missing_secret(tmp_path):
    result = run_driver(tmp_path, CHECK_DRIVER, "check-r15")
    assert result["buttons"][-1] == "Keep on ct1 and go on" and result["labels"] == ["GITEA_TOKEN"], result
    assert result["fine"] == 0


# --- a name taken already: replaced after one question (No first) instead of "add --force / --replace" -------------

def answering(yes):
    """A fixes module whose questions are answered YES (choice_asked) and that offers nothing else."""
    return type("Fixes", (), {"choice_asked": staticmethod(lambda question, *a, **k: asked.append(question) or yes),
                              "next_offered": staticmethod(lambda *a, **k: None),
                              "recognised": staticmethod(lambda text: []),
                              "secret_offered": staticmethod(lambda *a, **k: False)})


asked = []


def test_vpn_add_of_a_name_there_replaces_it_after_the_question(isolated, monkeypatch, tmp_path):
    """Was: "a VPN profile NAME exists already; add --force to replace it" - the whole command typed again."""
    env, ws = isolated
    vpn_test = load("sandbox_ai_test_vpn_r15", "tests/test_vpn.py")
    conf = tmp_path / "wg0.conf"
    conf.write_text(vpn_test.WIREGUARD)
    first = sandbox_ai(env, ws, "vpn", "add", "home", "--wireguard", str(conf), "--provider", "first")
    assert first.returncode == 0, first.stderr
    again = sandbox_ai(env, ws, "vpn", "add", "home", "--wireguard", str(conf), "--provider", "second")
    assert again.returncode != 0 and "exists already; add --force" in again.stderr  # (no terminal: as before)
    v = vpn_test.v
    asked.clear()
    monkeypatch.setattr(v, "fixes_module", lambda: answering(True))
    lines = []
    assert v.main(["add", "home", "--wireguard", str(conf), "--provider", "second"], out=lines.append) == 0, lines
    assert asked and "exists already: replace it" in asked[0]
    assert v.load_profile("home")["provider"] == "second"
    monkeypatch.setattr(v, "fixes_module", lambda: answering(False))
    with pytest.raises(ValueError, match="add --force to replace it"):
        v.main(["add", "home", "--wireguard", str(conf), "--provider", "third"], out=lines.append)
    assert v.load_profile("home")["provider"] == "second"


def test_secrets_rename_and_move_onto_a_name_kept_ask_and_replace(isolated, monkeypatch):
    """Was: "a secret NEW is kept already: choose another name, or delete it first (sandbox-ai secrets delete NEW)"
    and "NAME is kept in the keyring already: add --replace" - each a second command to type."""
    env, ws = isolated
    for name, value in (("OLD_KEY", "old-value"), ("NEW_KEY", "new-value")):
        assert sandbox_ai(env, ws, "secrets", "set", name, data=value + "\n").returncode == 0
    refused = sandbox_ai(env, ws, "secrets", "rename", "OLD_KEY", "NEW_KEY")
    assert refused.returncode != 0 and "is kept already" in refused.stderr  # (no terminal: as before)
    store = load("sandbox_ai_secret_store_r15", "sandbox/secret_store.py")
    asked.clear()
    monkeypatch.setattr(store, "fixes_module", lambda: answering(True))
    lines = []
    assert store.main(["rename", "OLD_KEY", "NEW_KEY"], out=lines.append) == 0, lines
    assert asked and "replace its value with OLD_KEY's" in asked[0]
    assert store.get("NEW_KEY") == "old-value" and store.get("OLD_KEY") is None
    # declined: nothing changes
    assert sandbox_ai(env, ws, "secrets", "set", "OLD_KEY", data="again\n").returncode == 0
    monkeypatch.setattr(store, "fixes_module", lambda: answering(False))
    with pytest.raises(ValueError, match="is kept already: choose another name"):
        store.rename(store.store(), "OLD_KEY", "NEW_KEY", lines.append)
    assert store.get("NEW_KEY") == "old-value" and store.get("OLD_KEY") == "again"


def test_send_from_another_host_onto_a_name_there_asks_and_replaces():
    """Was: "dst keeps a secret API_KEY already: add --replace ..." on a terminal too - the send from this machine
    asked and replaced (round R06), the send from another host did not."""
    relay = load("sandbox_ai_relay_test_r15", "tests/test_session_transfer_relay_secret.py")
    hosts, said, questions = relay.Hosts(there={"API_KEY"}), [], []
    assert relay.ss.send("API_KEY", "dst", said.append, hosts=hosts, source="src", popen=hosts.popen,
                         ask=lambda question: questions.append(question) or True) == 0, said
    assert "the secret of that name there is replaced" in questions[0]
    assert any("relay" in argv for argv, _ in hosts.started)
    # --yes alone never replaces
    with pytest.raises(ValueError, match="add --replace"):
        relay.ss.send("API_KEY", "dst", said.append, yes=True, hosts=relay.Hosts(there={"API_KEY"}), source="src")


def test_secrets_move_onto_a_name_kept_there_asks_and_replaces(isolated, monkeypatch):
    env, ws = isolated
    store = load("sandbox_ai_secret_store_move_r15", "sandbox/secret_store.py")
    ring = {"API_KEY": "from-the-keyring"}

    class Ring:
        name = "keyring"

        def get(self, name):
            return ring.get(name)

        def set(self, name, value):
            ring[name] = value

        def delete(self, name):
            return ring.pop(name, None) is not None
    monkeypatch.setattr(store, "keychain_usable", lambda: False)
    monkeypatch.setattr(store, "keyring_usable", lambda: True)
    monkeypatch.setattr(store, "KeyringStore", Ring)
    store.FileStore().set("API_KEY", "from-the-files", plain=True)
    asked.clear()
    monkeypatch.setattr(store, "fixes_module", lambda: answering(False))
    with pytest.raises(ValueError, match="add --replace"):
        store.move("API_KEY", "keyring", [].append)
    monkeypatch.setattr(store, "fixes_module", lambda: answering(True))
    assert store.move("API_KEY", "keyring", [].append) == 0
    assert "kept in the keyring already: replace it with the one from the file" in asked[-1]
    assert ring["API_KEY"] == "from-the-files" and store.FileStore().get("API_KEY") is None


# --- net revoke of a name its start opened: what opened it, and the restart without it ------------------------------

from test_net import fake_resolver, net as tnet, no_login_runtime, sandbox  # noqa: E402,F401 - the fixtures


def started_with(sandbox, reach, **more):
    record = json.loads((sandbox["run"] / "run.json").read_text())
    (sandbox["run"] / "run.json").write_text(json.dumps({**record, "reach": reach, **more}))


def test_revoke_of_a_name_its_start_opened_offers_the_restart_without_it(sandbox, capsys):
    """Was: "start.example was not allowed during this run" - true, and nothing said of what opened it or how it
    goes; the app's and the web's revoke got a bare refusal."""
    started_with(sandbox, [{"kind": "https", "what": "start.example", "source": "option"}], start="web")
    lines = []
    assert tnet.main(["revoke", "--allow-host", "start.example", "--json"], out=lines.append,
                     resolver=fake_resolver) == 1
    refusal = json.loads(lines[-1])
    assert "start.example was opened by its start (start.example: its options)" in refusal["error"]
    assert refusal["code"] == "restart"
    assert refusal["restart"] == ["resume", "web", "--restart", "--drop-option", "--allow-host=start.example"]
    # on a terminal: the restart asked once (No first) - here declined, the refusal stands
    assert tnet.main(["revoke", "--allow-host", "start.example"], out=lines.append, resolver=fake_resolver) == 1
    assert "a restart without it takes it away" in capsys.readouterr().err
    # its project file: said so (the file is where it goes)
    started_with(sandbox, [{"kind": "https", "what": "start.example", "source": "project"}], start="web")
    assert tnet.main(["revoke", "--allow-host", "start.example"], out=lines.append, resolver=fake_resolver) == 1
    assert "start.example: its project file" in capsys.readouterr().err
    # a name nothing opened: as before
    assert tnet.main(["revoke", "--allow-host", "never.example"], out=lines.append, resolver=fake_resolver) == 1
    assert "never.example was not allowed during this run" in capsys.readouterr().err


def test_revoke_of_a_name_an_approval_always_opened_offers_to_forget_it(sandbox, capsys, monkeypatch):
    """Was (first fix of this round): "... forget it for the later starts: sandbox-ai approvals remembered, approvals
    forget" - commands to copy. Now asked once and forgotten in place; the run itself keeps it until it ends."""
    started_with(sandbox, [{"kind": "https", "what": "start.example", "source": "approved"}], start="web",
                 workspace="/home/alice/project")
    asked, ran = [], []

    class Fixes:
        @staticmethod
        def choice_asked(question, **_kw):
            asked.append(question)
            return True

        @staticmethod
        def run_one(command, terminal=False):
            ran.append(command)
            return 0, []
    monkeypatch.setattr(tnet, "fixes_module", lambda: Fixes)
    assert tnet.main(["revoke", "--allow-host", "start.example"], out=[].append, resolver=fake_resolver) == 1
    assert asked and "forget the approval \"always\" of start.example for /home/alice/project" in asked[0]
    assert ran == [["sandbox-ai", "approvals", "forget", "/home/alice/project", "start.example"]]
    err = capsys.readouterr().err
    assert "its later starts ask again" in err and "approvals remembered" not in err


# --- the web's kill switch: on the network card, and a cut, a taint, an answer lifted from its Blocked list ---------

from test_web import logged_in  # noqa: E402,F401 - the fixture


def test_the_web_cuts_and_lifts_the_kill_switch(logged_in):
    """Was: no kill switch in the web interface at all; its Blocked list said "sandbox-ai net cut RUN off lifts the
    cut" to type on that host."""
    for mode in ("remote", "local", "api", "all", "off"):
        status, out = logged_in("POST", "/api/hosts/ct1/net/web/cut", {"mode": mode})
        assert status == 200, out
        assert logged_in.runner.calls[-1] == ("ct1", ["net", "cut", "web", mode, "--json"])
    for body in ({}, {"mode": "--all-runs"}, {"mode": "on"}):
        assert logged_in("POST", "/api/hosts/ct1/net/web/cut", body)[0] == 400
    assert logged_in("POST", "/api/hosts/ct1/net/--all/cut", {"mode": "all"})[0] == 400


KILL_DRIVER = (FAKE_DOM or "") + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "starts"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  let cut = null;
  const blocked = [{ time: "2026-12-29T10:00:00Z", run: "web", kind: "cut", what: "TCP to 192.0.2.9:443", why: "the kill switch cuts it" },
    { time: "2026-12-29T10:00:01Z", run: "web", kind: "taint", what: "x", why: "y" },
    { time: "2026-12-29T10:00:02Z", run: "web", kind: "denied", what: "pypi.org", why: "you denied it", question: "12-3-4", question_kind: "connect", actions: ["ask-again"] },
    { time: "2026-12-29T10:00:03Z", run: "web", kind: "mode", what: "y.example", why: "the mode refuses it" }];
  answer = (method, path, body) => {
    if (method === "POST") { sent.push([path, JSON.parse(body || "{}")]); if (/\/cut$/.test(path)) cut = JSON.parse(body).mode === "off" ? null : JSON.parse(body).mode; return { mode: "x", runs: [{ run: "web", ok: true }] }; }
    if (/\/blocked\//.test(path)) return blocked;
    return /\/net\/web$/.test(path) ? { cut } : { output: "" };
  };
  const main = document.createElement("main");
  context.__main = main;
  vm.runInContext('networkCard(__main, { name: "web", host: "ct1", state: "running" })', context);
  await settle(); await settle();
  const buttons = () => main.all().filter(n => n.tagName === "button").map(n => n.textContent);
  result.first = buttons();
  main.all().find(n => n.tagName === "select" && n.id === "net-cut-mode").value = "api";
  main.all().find(n => n.tagName === "button" && n.textContent === "Cut now").fire("click"); await settle(); await settle();
  result.after = buttons();
  result.text = main.textContent;
  main.all().filter(n => n.tagName === "button" && n.textContent === "Lift the cut")[0].fire("click"); await settle(); await settle();
  main.all().find(n => n.tagName === "button" && n.textContent === "Ask again").fire("click"); await settle(); await settle();
  result.sent = sent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_web_network_card_has_the_kill_switch_and_lifts_what_blocked_names(tmp_path):
    result = run_driver(tmp_path, KILL_DRIVER, "kill-r15")
    assert "Cut now" in result["first"], result
    # the Blocked list: each refusal with what lifts it here
    for button in ("Lift the cut", "Untaint…", "Ask again", "Security mode…"):
        assert button in result["first"], (button, result["first"])
    assert "Kill switch: cut (api)" in result["text"] and "Cut now" not in result["after"], result
    assert result["sent"] == [["/api/hosts/ct1/net/web/cut", {"mode": "api"}],
                              ["/api/hosts/ct1/net/web/cut", {"mode": "off"}],
                              ["/api/hosts/ct1/approvals/12-3-4/ask-again", {}]], result


def test_a_lift_another_starts_cut_still_holds_asks_to_lift_that_one_too(monkeypatch):
    """Was: "still cut (api): the cut of lead holds there too; lift it with: sandbox-ai net cut lead off"."""
    runs = {"mcp-1": {"run": "mcp-1", "name": "mcp-files", "directory": "/nonexistent"}}
    monkeypatch.setattr(net, "cut_one", lambda entry, mode, by, clear=False: {"cut": "api", "cuts": {"lead": "api"}})
    monkeypatch.setattr(net, "related_runs", lambda runs_, entry: [])
    asked_, ran = [], []
    fake = type("F", (), {"choice_asked": staticmethod(lambda q, *a, **k: asked_.append(q) or True),
                          "run_one": staticmethod(lambda command, terminal=False: ran.append(command) or (0, []))})
    monkeypatch.setattr(net, "fixes_module", lambda: fake)
    lines = []
    net.cut_runs(runs, runs["mcp-1"], "off", out=lines.append)
    assert any("still cut (api)" in line for line in lines), lines
    assert asked_ == ["lift the cut of lead as well (sandbox-ai net cut lead off)"]
    assert ran == [["sandbox-ai", "net", "cut", "lead", "off"]]
    # declined (or no terminal): nothing more is done
    asked_.clear(), ran.clear()
    fake.choice_asked = staticmethod(lambda q, *a, **k: False)
    net.cut_runs(runs, runs["mcp-1"], "off", out=lines.append)
    assert ran == []


# --- an answered question allowed once or denied once: what it can still get, asked and done ------------------------

def test_an_answered_question_once_is_offered_for_the_run(monkeypatch):
    """Was: "question ID was answered or refused already: allow it for the rest of the run (--scope run) ..." - the
    answer typed again with another scope."""
    ap = load("sandbox_ai_approvals_r15", "sandbox/approvals.py")
    decided = []
    monkeypatch.setattr(ap, "redecide", lambda ident, decision, out=print, mark=True: decided.append((ident, decision)))
    questions = []
    fake = type("F", (), {"choice_asked": staticmethod(lambda q, *a, **k: questions.append(q) or True),
                          "step_asked": staticmethod(lambda what, command, *a, **k: questions.append(what) or True)})
    monkeypatch.setattr(ap.net(), "fixes_module", lambda: fake)
    found = ("web", {"run": "r1"}, {"id": "12-3-4", "kind": "http"})
    assert ap.decide_again(found, "allow", "once", out=lambda line: None) == 0
    assert decided == [("12-3-4", "allow")] and "allow it for the rest of the run instead" in questions[-1]
    assert ap.decide_again(found, "deny", "once", out=lambda line: None) == 0
    assert decided[-1] == ("12-3-4", "deny") and "deny it for the rest of the run" in questions[-1]
    # declined, or no terminal: the refusal as before
    fake.choice_asked = staticmethod(lambda q, *a, **k: False)
    fake.step_asked = staticmethod(lambda *a, **k: False)
    with pytest.raises(ValueError, match="allow it for the rest of the run"):
        ap.decide_again(found, "allow", "once", out=lambda line: None)
    with pytest.raises(ValueError, match="deny it for the rest of the run"):
        ap.decide_again(found, "deny", "once", out=lambda line: None)
