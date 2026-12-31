"""Split out of test_web.py: test_web_hosts_reviews."""
import contextlib  # noqa: F401
import http.client  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import shutil  # noqa: F401
import socket  # noqa: F401
import ssl  # noqa: F401
import sys  # noqa: F401
import tempfile  # noqa: F401
import threading  # noqa: F401
import time  # noqa: F401
from pathlib import Path  # noqa: F401
from test_web import (  # noqa: F401
    FAKE_DOM, FakeRunner, HEADERS, LoopbackHTTPS, ROOT, WEB, add_user, code, cookie_of, home, https, logged_in, login,
    private_key, run_driver, server, service, w, websocket,
)


def bare(posts):
    """POSTS ([path, body]) without "open_only" (what the page adds for a row it shows open: approvals --open-only,
    r3 M6), for the comparisons of the rest."""
    return [[path, {k: v for k, v in body.items() if k != "open_only"}] for path, body in posts]


def test_adding_and_testing_a_host_makes_its_key_private(logged_in, home):
    key = private_key(home / "home/.ssh/id_ct1")
    logged_in.runner.answers[("--version",)] = (0, "sandbox-ai 0.1.66\n", "")
    logged_in.runner.answers[("doctor",)] = (0, "[]", "")
    status, out = logged_in("POST", "/api/hosts", {"name": "ct1", "ssh": "root@192.0.2.10", "identity": str(key)})
    assert status == 200 and out["fixed"] == [{"path": str(key), "was": "0644", "now": "0600"}], out
    assert out["connection"] == {"ok": True, "version": "sandbox-ai 0.1.66", "error": None}
    assert key.stat().st_mode & 0o777 == 0o600
    key.chmod(0o604)
    status, result = logged_in("POST", "/api/hosts/ct1/test")
    assert result["ssh"] and result["fixed"][0]["was"] == "0604" and key.stat().st_mode & 0o777 == 0o600
    status, out = logged_in("POST", "/api/hosts", {"name": "ct2", "ssh": "root@192.0.2.11", "identity": str(key),
                                                   "update_sudo": True})
    assert status == 200 and out["fixed"] == [] and "connection" not in out and out["update_sudo"] is True


def test_the_hosts_update_and_their_versions(home):
    secret = add_user()
    asked, statuses = [], []

    def updater(host, version=None, sudo=None, from_here=False):
        asked.append((host, version, sudo, True) if from_here else (host, version, sudo))
        if host == "gone":
            raise ValueError("no host gone; see: sandbox-ai hosts list")
        return {"name": host, "before": "0.1.60", "after": "0.1.66", "changed": True, "error": None}

    def status_of(names, refresh=False):
        statuses.append((names, refresh))
        return {name: {"version": "0.1.60", "available": "0.1.66", "update": True, "ssh": "x", "port": 22}
                for name in names}
    svc = w.Service({"localhost:8443"}, api=w.Api(FakeRunner(), updater=updater, statuses=status_of))
    _, headers, body = login(svc, secret)
    ok = {**HEADERS, "Cookie": cookie_of(headers), "X-CSRF-Token": body["csrf"]}

    def call(method, path, data=None):
        status, _, out = svc.handle(method, path, ok, json.dumps(data).encode() if data is not None else b"",
                                    "192.0.2.1")
        return status, json.loads(out)
    assert call("POST", "/api/hosts", {"name": "ct1", "ssh": "root@192.0.2.10"})[0] == 200
    status, out = call("POST", "/api/hosts/ct1/update", {})
    assert status == 200 and out["after"] == "0.1.66" and asked[-1] == ("ct1", None, None)
    assert call("POST", "/api/hosts/ct1/update", {"sudo": True, "version": "0.1.67"})[0] == 200
    assert asked[-1] == ("ct1", "0.1.67", True)
    for data in ({"sudo": "yes"}, {"version": "1.2; id"}, {"version": ["0.1.67"]}):
        assert call("POST", "/api/hosts/ct1/update", data)[0] == 400, data
    assert call("POST", "/api/hosts/gone/update", {})[0] == 404
    assert call("POST", "/api/hosts/x;y/update", {})[0] == 400
    # from this machine's copy (hosts update --from-here): asked first like an install, never with a version
    status, out = call("POST", "/api/hosts/ct1/update", {"from_here": True})
    assert status == 400 and out.get("confirm") == "host-install" and "root@192.0.2.10" in out["error"]
    assert call("POST", "/api/hosts/ct1/update", {"from_here": True, "confirm": True, "version": "0.1.67"})[0] == 400
    assert call("POST", "/api/hosts/ct1/update", {"from_here": "yes", "confirm": True})[0] == 400
    assert call("POST", "/api/hosts/local/update", {"from_here": True, "confirm": True})[0] == 400
    assert call("POST", "/api/hosts/ct1/update", {"from_here": True, "confirm": True, "sudo": True})[0] == 200
    assert asked[-1] == ("ct1", None, True, True)
    status, found = call("GET", "/api/hosts-status")
    assert status == 200 and found == {"ct1": {"version": "0.1.60", "available": "0.1.66", "update": True}}
    assert statuses[-1] == (["ct1"], False)
    assert call("POST", "/api/hosts-status", {})[0] == 200 and statuses[-1] == (["ct1"], True)


def test_the_update_terminal(home, monkeypatch):
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"})})
    seen = []
    monkeypatch.setattr(hosts, "update_terminal", lambda host, version=None: seen.append((host, version)) or ["ssh"])
    assert w.terminal_command({"host": "ct1", "kind": "update"}) == ("ct1", ["ssh"]) and seen == [("ct1", None)]
    assert w.terminal_command({"host": "ct1", "kind": "update", "version": "0.1.67"})[0] == "ct1"
    # (this machine updates in a terminal too since 0.2.87: its own installation, test_web_direct_fix)
    for query in ({"host": "local", "kind": "update", "installation": "user"}, {"host": "ct1", "kind": "update", "version": "x"}):
        with pytest.raises(w.Refused):
            w.terminal_command(query)


INSTALLS = [
    # (what the page sends, the arguments of this machine's sandbox-ai)
    ({"mode": "user"}, ["--user", "--from-here"]),
    ({"mode": "user", "source": "download"}, ["--user", "--download"]),
    ({"mode": "user", "source": "download", "version": "0.1.80"}, ["--user", "--download", "--version=0.1.80"]),
    ({"mode": "user", "sudo": False}, ["--user", "--no-sudo", "--from-here"]),
    # review 6 L-11: a user's installation never uses sudo; a retry that names it (from here) is not refused for that
    ({"mode": "user", "sudo": True}, ["--user", "--from-here"]),
    ({"mode": "system"}, ["--system", "--from-here"]),
    ({"mode": "system", "sudo": True}, ["--system", "--sudo", "--from-here"]),
    ({"mode": "system", "sudo": False}, ["--system", "--no-sudo", "--from-here"]),
    ({"mode": "system", "sudo": None, "prefix": "/opt/sandbox-ai"}, ["--system", "--prefix=/opt/sandbox-ai", "--from-here"]),
    ({"mode": "system", "prefix": "/usr/local", "sudo": True, "source": "download", "version": "0.1.79"},
     ["--system", "--prefix=/usr/local", "--sudo", "--download", "--version=0.1.79"]),
    ({"mode": "system", "prefix": "", "version": "", "source": ""}, ["--system", "--from-here"]),
    ({}, ["--from-here"]),  # the host decides: for every user when the SSH user is root, else for that user
]


@pytest.mark.parametrize("sent, args", INSTALLS, ids=[" ".join(a) for _, a in INSTALLS])
def test_a_host_install_is_one_fixed_command_on_this_machine(home, sent, args):
    """sandbox-ai hosts install NAME, run by this machine's sandbox-ai (it copies itself, or install.sh, there over
    SSH): each choice as its option, with room for its steps (up to 15 minutes each); its answer as it came."""
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "admin@192.0.2.10"})})
    secret = add_user()
    seen = []
    answer = {"name": "ct1", "before": None, "after": "0.1.80", "changed": True, "mode": sent.get("mode") or "user",
              "prefix": None, "sudo": False, "root": False, "source": sent.get("source") or "here", "error": None,
              "needs_password": False, "output": "", "notes": []}

    def runner(host, argv, timeout=120, input=None):
        seen.append((host, argv, timeout))
        return 0, json.dumps(answer), ""
    svc = w.Service({"localhost:8443"}, api=w.Api(runner))
    _, headers, body = login(svc, secret)
    ok = {**HEADERS, "Cookie": cookie_of(headers), "X-CSRF-Token": body["csrf"]}
    status, _, out = svc.handle("POST", "/api/hosts/ct1/install", ok, json.dumps({**sent, "confirm": True}).encode(),
                                "192.0.2.1")
    assert status == 200 and json.loads(out) == answer, out
    assert seen == [("local", ["hosts", "install", "ct1", *args, "--json"], w.install_route_timeout())]
    assert w.install_route_timeout() >= 2 * 900, "the copy and install.sh may each take 15 minutes"


def test_a_host_install_runs_once_at_a_time_and_says_how_it_ended(home):
    """A second install while one runs is refused (409); GET …/install says whether one runs and how the last one
    ended (a page whose own answer was cut off asks it); sudo that wants a password comes back as needs_password,
    and the terminal that asks for it runs hosts install there, asked first as the route is."""
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "admin@192.0.2.10"})})
    secret = add_user()
    wanted = {"name": "ct1", "before": None, "after": None, "changed": False, "mode": "system", "prefix": "/usr/local",
              "sudo": True, "root": False, "source": "here", "needs_password": True, "output": "", "notes": [],
              "error": "sudo on ct1 wants a password: install it in a terminal (sandbox-ai hosts install ct1 --system "
                       "there), or allow sudo without one"}
    runner = FakeRunner({("hosts", "install"): (1, json.dumps(wanted), "")})
    api = w.Api(runner)
    svc = w.Service({"localhost:8443"}, api=api)
    _, headers, body = login(svc, secret)
    ok = {**HEADERS, "Cookie": cookie_of(headers), "X-CSRF-Token": body["csrf"]}

    def call(method, path, data=None):
        status, _, out = svc.handle(method, path, ok, json.dumps(data).encode() if data is not None else b"",
                                    "192.0.2.1")
        return status, json.loads(out)
    assert call("GET", "/api/hosts/ct1/install") == (200, {"running": False, "seconds": None, "last": None})
    api.installing["ct1"] = time.monotonic() - 5
    status, out = call("POST", "/api/hosts/ct1/install", {"mode": "system", "confirm": True})
    assert status == 409 and "being installed on ct1" in out["error"] and runner.calls == []
    status, out = call("GET", "/api/hosts/ct1/install")
    assert status == 200 and out["running"] and out["seconds"] >= 5
    del api.installing["ct1"]
    # unconfirmed: refused, naming why and how
    status, out = call("POST", "/api/hosts/ct1/install", {"mode": "system"})
    assert status == 400 and out["confirm"] == "host-install" and "ct1 (admin@192.0.2.10): for every user in " \
        "/usr/local, with sudo unless the SSH user is root, from this machine's copy" in out["error"] \
        and runner.calls == [], "whether the SSH user is root is the host's to say, never guessed from the entry"
    status, out = call("POST", "/api/hosts/ct1/install", {"mode": "system", "confirm": True})
    assert status == 200 and out == wanted and out["needs_password"]
    assert runner.calls == [("local", ["hosts", "install", "ct1", "--system", "--from-here", "--json"])]
    status, out = call("GET", "/api/hosts/ct1/install")
    assert status == 200 and not out["running"] and out["last"]["result"] == wanted and out["last"]["error"] is None
    assert out["last"]["choice"] == {"mode": "system", "prefix": None, "sudo": None, "source": "here", "version": None}
    # an answer that is no install's: a 502 with what it said, kept for the page that asks afterwards
    runner.answers[("hosts", "install")] = (2, "", "usage: sandbox-ai hosts [-h] {list,add,remove,test,update}")
    status, out = call("POST", "/api/hosts/ct1/install", {"mode": "user", "confirm": True})
    assert status == 502 and "usage:" in out["error"]
    assert "usage:" in call("GET", "/api/hosts/ct1/install")[1]["last"]["error"]
    # the terminal where sudo asks: hosts install without --json, in a tty; confirmed like the route
    query = {"host": "ct1", "kind": "install", "mode": "system", "prefix": "/opt/sai", "sudo": "1", "source": "here",
             "confirm": "1"}
    host, argv = w.terminal_command(query)
    assert host == "ct1" and argv[:3] == [sys.executable, "-I", str(ROOT / "sandbox" / "launcher" / "main.py")]
    assert argv[3:] == ["hosts", "install", "ct1", "--system", "--prefix=/opt/sai", "--sudo", "--from-here"]
    assert w.terminal_command({**query, "source": "download", "version": "0.1.80", "sudo": "0"})[1][3:] == [
        "hosts", "install", "ct1", "--system", "--prefix=/opt/sai", "--no-sudo", "--download", "--version=0.1.80"]
    # review 6 L-11: the from-here retry of a user's installation in a terminal (the page sent sudo=1 with it)
    assert w.terminal_command({"host": "ct1", "kind": "install", "mode": "user", "sudo": "1", "source": "here",
                               "confirm": "1"})[1][3:] == ["hosts", "install", "ct1", "--user", "--from-here"]
    for change in ({"confirm": None}, {"confirm": "yes"}, {"host": "local"}, {"host": "nowhere"}, {"sudo": "yes"},
                   {"prefix": "/opt/../etc"}, {"mode": "root"}, {"version": "0.1.80"}, {"mode": "user"}):
        with pytest.raises(w.Refused):
            w.terminal_command({k: v for k, v in {**query, **change}.items() if v is not None})


def test_an_older_doctor_answers_with_text(logged_in):
    """A host whose sandbox-ai has no doctor --json yet: its plain doctor, as text (the page shows it as it is); a
    doctor that answers nothing at all is a 502 with why."""
    logged_in.runner.answers[("doctor", "--json")] = (2, "", "sandbox-ai: error: unrecognized arguments: --json")
    logged_in.runner.answers[("doctor",)] = (1, "FAIL  Podman  not found\n      -> install podman\n", "")
    status, out = logged_in("GET", "/api/hosts/ct1/doctor")
    assert status == 200 and out == "FAIL  Podman  not found\n      -> install podman"
    assert [args for _, args in logged_in.runner.calls] == [["doctor", "--json"], ["doctor"]]
    logged_in.runner.answers[("doctor",)] = (2, "", "no doctor here")
    assert logged_in("GET", "/api/hosts/ct1/doctor")[0] == 502


def test_the_hosts_page_updates_and_shows_versions():
    script = (ROOT / "sandbox/web/app.js").read_text()
    for needed in ('"/api/hosts-status"', "/update`", '"Update all"', 'kind: "update"', "update_sudo", "keyNotices"):
        assert needed in script, needed


def test_an_mcp_server_is_attached_to_a_start(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/demo/attach", {"start": "web", "restart": True,
                                                                        "confirm": True})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["mcp", "attach", "demo", "web", "--json",
                                                                    "--restart"])
    # attaching (and restarting) is asked first: the reason names the restart when there is one
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/demo/attach", {"start": "web", "restart": True})
    assert status == 400 and out["confirm"] == "mcp-restart" and "demo to web" in out["error"]
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/demo/attach", {"start": "web"})
    assert status == 400 and out["confirm"] == "mcp-attach"
    assert logged_in("POST", "/api/hosts/local/mcp/demo/attach", {"start": "web", "confirm": True})[0] == 200
    assert logged_in.runner.calls[-1] == ("local", ["mcp", "attach", "demo", "web", "--json"])
    count = len(logged_in.runner.calls)
    # A name with a leading "-" would be an option of mcp attach there.
    for path, data in (("/api/hosts/ct1/mcp/de mo/attach", {"start": "web"}), ("/api/hosts/ct1/mcp/demo/attach", {}),
                       ("/api/hosts/ct1/mcp/-h/attach", {"start": "web"}),
                       ("/api/hosts/ct1/mcp/--restart/attach", {"start": "web"}),
                       ("/api/hosts/ct1/mcp/_x/attach", {"start": "web"}),
                       ("/api/hosts/ct1/mcp/demo/attach", {"start": "--all"}),
                       ("/api/hosts/ct1/mcp/demo/attach", {"start": "web", "restart": "yes", "confirm": True})):
        assert logged_in("POST", path, data)[0] == 400, (path, data)
    assert len(logged_in.runner.calls) == count, "nothing refused reaches a host"
    script = (ROOT / "sandbox/web/app.js").read_text()
    assert "attachControls" in script and "/attach`" in script and "Attach to…" in script


# --- review findings: logins, sessions, the audit log, terminals, the service's connections -------------------

def test_a_known_user_name_cannot_lock_its_user_out():
    """Failed logins wait per address and per address with user; the wait of the user from every address keeps
    the right password with its code from no one: else whoever knows the name keeps the account locked. While that
    one waits, each failure locks its own address at once (one guess per address, not FREE)."""
    secret = add_user()
    clock = [1000.0]
    svc = service(limiter=w.Limiter(free=3, first=30, maximum=900, clock=lambda: clock[0]))

    def attempt(address, password="wrong password!!", offset=0):
        body = json.dumps({"user": "admin", "password": password, "code": code(secret, offset)}).encode()
        return svc.handle("POST", "/api/login", HEADERS, body, address)[0]
    for _ in range(3):
        assert attempt("198.51.100.66") == 401
    assert attempt("198.51.100.66", "correct horse battery") == 429, "the guessing address waits"
    assert svc.limiter.wait("user:admin") > 0, "and so does the user, from every address"
    assert attempt("192.0.2.1", "correct horse battery") == 200, "yet its owner gets in from elsewhere"
    for _ in range(3):  # the user waits again
        assert attempt("198.51.100.7") == 401
    assert attempt("198.51.100.8") == 401
    assert attempt("198.51.100.8", "correct horse battery", offset=1) == 429, "one failure locked that address"
    assert attempt("192.0.2.2", "correct horse battery", offset=1) == 200
    events = [json.loads(line) for line in (w.state_dir() / "audit.jsonl").read_text().splitlines()]
    assert [e["event"] for e in events].count("login") == 2
    assert any(e.get("user_throttled") for e in events if e["event"] == "login-failed")


def test_the_pages_polls_do_not_keep_its_session_alive():
    """A tab left open polls every 5 s with X-Background: 1: that is no use of the page, its session still reaches
    its idle limit. A request without it (the user's) counts."""
    secret = add_user()
    clock = [0.0]
    svc = service(FakeRunner({("approvals", "list"): (0, "[]", "")}),
                  sessions=w.Sessions(idle=60, lifetime=3600, clock=lambda: clock[0]))
    _, headers, _ = login(svc, secret)
    used = {**HEADERS, "Cookie": cookie_of(headers)}
    polled = {**used, "X-Background": "1"}
    path = "/api/hosts/local/approvals"
    for _ in range(3):
        clock[0] += 25
        assert svc.handle("GET", path, used, b"", "192.0.2.1")[0] == 200, "the user's requests keep it"
    for _ in range(2):
        clock[0] += 25
        assert svc.handle("GET", path, polled, b"", "192.0.2.1")[0] == 200
    clock[0] += 25  # 75 s since the user's last request
    assert svc.handle("GET", path, polled, b"", "192.0.2.1")[0] == 401
    assert svc.handle("GET", path, used, b"", "192.0.2.1")[0] == 401, "gone"


def test_the_audit_log_names_what_changed_but_no_secrets(logged_in):
    """Secrets are left out by their field's name, not by a search for "key": a defaults change says which key."""
    assert logged_in("POST", "/api/hosts/ct1/defaults", {"key": "telemetry", "value": "strict"})[0] == 200
    logged_in("POST", "/api/hosts/ct1/llm", {"name": "a", "kind": "lmstudio", "url": "http://x", "api_key": "sk-1",
                                             "token": "t-2", "password": "p-3", "code": "123456",
                                             "client-secret": "c-4", "github_token": "g-5"})
    text = (w.state_dir() / "audit.jsonl").read_text()
    for secret in ("sk-1", "t-2", "p-3", "123456", "c-4", "g-5"):
        assert secret not in text, secret
    bodies = [json.loads(line)["body"] for line in text.splitlines() if json.loads(line)["event"] == "action"]
    assert bodies[0] == {"key": "telemetry", "value": "strict"}
    assert bodies[1]["name"] == "a" and bodies[1]["api_key"] == "***" and bodies[1]["github_token"] == "***"
    assert w.redacted({"key": "mode", "monkey": 1, "keyboard": [{"Password": "x", "kind": "k"}]}) == {
        "key": "mode", "monkey": 1, "keyboard": [{"Password": "***", "kind": "k"}]}


def test_the_audit_log_says_what_a_terminal_starts():
    """A start in a terminal is logged with its agent, workspace and options, not only its name."""
    import urllib.parse
    secret = add_user()
    svc = service(terminal=lambda query: ("local", ["true"]))
    _, headers, body = login(svc, secret)
    query = {"host": "local", "csrf": body["csrf"], "kind": "start", "agent": "codex", "name": "n1",
             "workspace": "/srv/app", "options": json.dumps(["--mode", "high", "--allow-pypi"])}
    svc.websocket("/api/terminal?" + urllib.parse.urlencode(query), {**HEADERS, "Cookie": cookie_of(headers)},
                  "192.0.2.1")
    events = [json.loads(line) for line in (w.state_dir() / "audit.jsonl").read_text().splitlines()]
    (event,) = [e for e in events if e["event"] == "terminal"]
    assert {k: event.get(k) for k in ("user", "kind", "name", "agent", "workspace", "options")} == {
        "user": "admin", "kind": "start", "name": "n1", "agent": "codex", "workspace": "/srv/app",
        "options": ["--mode", "high", "--allow-pypi"]}


def test_a_users_file_readable_by_others_is_a_clear_error_not_a_dropped_connection():
    secret = add_user()
    svc = service()
    _, headers, body = login(svc, secret)
    ok = {**HEADERS, "Cookie": cookie_of(headers), "X-CSRF-Token": body["csrf"]}
    w.users_file().chmod(0o644)
    for method, path, data in (("GET", "/api/me", b""), ("POST", "/api/login", json.dumps(
            {"user": "admin", "password": "correct horse battery", "code": code(secret, 1)}).encode()),
            ("POST", "/api/hosts/local/starts/web/stop", b"{}")):
        status, _, out = svc.handle(method, path, ok, data, "192.0.2.1")
        error = json.loads(out)["error"]
        assert status == 503 and "cannot read its logins" in error and str(w.config_dir()) not in error, path
    with pytest.raises(w.Refused) as refused:
        svc.websocket("/api/terminal?host=local&kind=attach&name=web&csrf=" + body["csrf"], ok, "192.0.2.1")
    assert refused.value.status == 503
    events = [json.loads(line) for line in (w.state_dir() / "audit.jsonl").read_text().splitlines()]
    assert any(e["event"] == "users-unreadable" and "readable by others" in e["why"] for e in events)


def test_a_refused_terminal_says_why_in_its_close_frame(server, monkeypatch):
    """Logged in from the page, but no terminal (too many open, a query that is not one): the WebSocket opens only to
    close with 1008 and the reason, which the page shows (a refused handshake is 1006 and nothing more there). Not
    logged in: no WebSocket at all."""
    status, headers, body = https(server, "POST", "/api/login", {"user": "admin", "password": "correct horse battery",
                                                                 "code": code(server["secret"])})
    cookie, csrf = headers["Set-Cookie"].split(";")[0], json.loads(body)["csrf"]
    monkeypatch.setattr(w, "TERMINALS_PER_SESSION", 0)
    sock, head, rest, _ = websocket(server, f"host=local&kind=attach&name=web&csrf={csrf}", cookie)
    assert head.startswith("HTTP/1.1 101"), head
    # (a refusal the page has a fix or words of its own for: its code, host and value - dead-end round 2, W13)
    reason = b"refused:too-many-terminals::0"
    sock.settimeout(10)
    received = bytes(rest)
    with contextlib.suppress(ConnectionError, socket.timeout, ssl.SSLError):
        while reason not in received:
            chunk = sock.recv(4096)
            if not chunk:
                break
            received += chunk
    assert bytes([0x88, 2 + len(reason)]) + b"\x03\xf0" + reason in received, received
    sock.close()
    sock, head, _, _ = websocket(server, f"host=local&kind=attach&name=web&csrf={csrf}", "x=y")
    assert head.startswith("HTTP/1.1 401"), head
    sock.close()


def test_logins_are_throttled_by_the_socket_address_not_a_header(server):
    """No X-Forwarded-For is believed (no trusted proxy is configured): a client cannot choose the address its
    failures count for."""
    for index in range(5):
        status, _, _ = https(server, "POST", "/api/login", {"user": "admin", "password": "wrong password!!",
                                                            "code": "000000"},
                             headers={"X-Forwarded-For": f"203.0.113.{index}", "X-Real-IP": f"203.0.113.{index}"})
        assert status == 401
    status, _, _ = https(server, "POST", "/api/login", {"user": "admin", "password": "correct horse battery",
                                                        "code": code(server["secret"])},
                         headers={"X-Forwarded-For": "203.0.113.200"})
    assert status == 429


def test_the_service_serves_a_bounded_number_of_connections(server):
    """Each connection is a thread: past the limit one more is closed at once (the accept loop never waits), and a
    place that frees serves the next."""
    srv = server["server"]
    srv.limit = 2
    silent = [socket.create_connection(("127.0.0.1", server["port"]), timeout=30) for _ in range(2)]
    try:
        deadline = time.monotonic() + 10
        while srv.active < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert srv.active == 2
        with pytest.raises((ConnectionError, ssl.SSLError, http.client.HTTPException, OSError)):
            https(server, "GET", "/")
    finally:
        for sock in silent:
            sock.close()
    deadline = time.monotonic() + 10
    while srv.active and time.monotonic() < deadline:
        time.sleep(0.05)
    assert srv.active == 0
    assert https(server, "GET", "/")[0] == 200


class SyncThread:
    """threading.Thread's stand-in for Server.thread: its target runs at start(), in the caller."""

    def __init__(self, target=None, args=(), kwargs=None, daemon=None, name=None):
        self.target, self.args, self.kwargs = target, args, kwargs or {}

    def start(self):
        self.target(*self.args, **self.kwargs)


class HeldTimer:
    """threading.Timer's stand-in for Server.timer: start() and cancel() are noted, fire() runs it (unless
    cancelled) when the test says the time has come."""

    def __init__(self, interval, function, args=None, kwargs=None):
        self.interval, self.function, self.started, self.cancelled, self.daemon = interval, function, False, False, None

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True

    def fire(self):
        if self.started and not self.cancelled:
            self.function()


def refused_events():
    path = w.state_dir() / "audit.jsonl"
    return [e for e in map(json.loads, path.read_text().splitlines()) if e["event"] == "connection-refused"] \
        if path.is_file() else []


def test_a_connection_refused_for_want_of_a_place_says_why_in_the_log(server):
    """A connection past the limit was closed without a word: the browser shows a dropped connection, the human found
    nothing anywhere. The audit log (and the service's output) says why - the limit or the address's share - at most
    every REFUSED_EVERY seconds with the count since, from a thread of its own (the accept loop never waits)."""
    said, timers = [], []
    srv = server["server"]
    srv.out = said.append
    srv.timer = lambda interval, function: timers.append(HeldTimer(interval, function)) or timers[-1]
    srv.limit = 2
    silent = [socket.create_connection(("127.0.0.1", server["port"]), timeout=30) for _ in range(2)]
    try:
        deadline = time.monotonic() + 10
        while srv.active < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        for _ in range(3):
            with pytest.raises((ConnectionError, ssl.SSLError, http.client.HTTPException, OSError)):
                https(server, "GET", "/")
        deadline = time.monotonic() + 10  # (its thread writes the audit log first, then the output line)
        while not (refused_events() and said) and time.monotonic() < deadline:
            time.sleep(0.05)
        (event,) = refused_events()
        assert event["address"] == "127.0.0.1" and event["refused_since_last"] == 1, event
        assert event["why"] == "2 connections open already (at most 2 at once; most from 127.0.0.1: 2)", event
        assert "counted_as" not in event, event
        assert said == ["sandbox-ai web: refused a connection from 127.0.0.1: 2 connections open already "
                        "(at most 2 at once; most from 127.0.0.1: 2)"], said
        # the two refused within REFUSED_EVERY are said when it ends (one timer for them), with their count
        # (a connection is closed first and counted then: the third request's error can reach this thread before
        # the accept loop counted it - fired at once, the timer said 1, on a busy machine)
        deadline = time.monotonic() + 30
        while srv.refused < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        (timer,) = timers
        assert timer.started and 0 < timer.interval <= w.REFUSED_EVERY, timer.interval
        timer.fire()
        assert [e["refused_since_last"] for e in refused_events()] == [1, 2], refused_events()
    finally:
        for sock in silent:
            sock.close()
    # one address other than this machine's past its share
    srv.limit, srv.per_address, srv.by_address["192.0.2.7"] = 64, 1, 1
    first, second = socket.socketpair()
    srv.process_request(first, ("192.0.2.7", 40000))
    assert second.recv(1) == b"", "closed"
    second.close()
    timers[-1].fire()
    assert refused_events()[2]["why"] == "192.0.2.7 holds 1 connection already (at most 1 for one address)", \
        refused_events()
    assert refused_events()[2]["counted_as"] == "192.0.2.7", refused_events()


@pytest.fixture
def refusing(home):
    """A Server (not serving) that refuses every connection (limit 0), on a clock, threads and timers of the test's:
    refuse(ADDRESS) hands it one connection from ADDRESS."""
    srv = w.Server(("127.0.0.1", 0), None)
    now, timers, said = [1000.0], [], []

    def timer(interval, function):
        timers.append(HeldTimer(interval, function))
        return timers[-1]
    srv.clock, srv.thread, srv.timer, srv.out, srv.limit = (lambda: now[0]), SyncThread, timer, said.append, 0

    def refuse(address="127.0.0.1"):
        first, second = socket.socketpair()
        srv.process_request(first, (address, 40000))
        assert second.recv(1) == b"", "closed"
        second.close()
    try:
        yield type("Refusing", (), {"server": srv, "now": now, "timers": timers, "said": said, "refuse": refuse})
    finally:
        srv.server_close()


def test_the_refusals_of_a_window_are_said_at_its_end_and_at_the_services_end(refusing):
    """Review of 3dfa422fd: the count of a window was said only with the next refusal after it - a flood of 10,000 in
    59 seconds wrote `connections: 1`, the rest maybe never (the service stopped, nothing more came). Now one timer
    says them when the window ends, and server_close() what is left; the accept loop never waits for either."""
    r = refusing
    r.refuse()
    assert [e["refused_since_last"] for e in refused_events()] == [1]
    for _ in range(200):
        r.now[0] += 0.25
        r.refuse()
    assert len(refused_events()) == 1, "not before the window ends"
    (timer,) = r.timers  # one for the whole window: bounded
    assert timer.started and timer.interval == pytest.approx(w.REFUSED_EVERY - 0.25), timer.interval
    r.now[0] = 1000.0 + w.REFUSED_EVERY
    timer.fire()
    assert [e["refused_since_last"] for e in refused_events()] == [1, 200]
    assert r.said[-1] == ("sandbox-ai web: refused a connection from 127.0.0.1: 0 connections open already (at most 0 "
                          "at once) (200 connections refused since the last such line)"), r.said
    # stopped within the next window: what was refused since is said by server_close()
    r.now[0] += 1
    r.refuse()
    assert len(refused_events()) == 2 and len(r.timers) == 2
    r.server.server_close()
    assert r.timers[1].cancelled
    assert [e["refused_since_last"] for e in refused_events()] == [1, 200, 1]
    r.server.server_close()
    assert len(refused_events()) == 3, "nothing left to say"


def test_a_refused_connection_names_its_own_address_and_what_it_was_counted_as(refusing):
    """Review of 3dfa422fd: the address was the one counted (an IPv6 /64, an IPv4-mapped address unmapped), unlike
    every other event of the audit log (the connection's own); the count since the last line read as that address's,
    and past the limit of all nothing said who held the places."""
    r = refusing
    srv = r.server
    srv.limit, srv.per_address = 64, 2
    srv.by_address.update({"2001:db8:1:2::/64": 2, "192.0.2.7": 2})
    r.refuse("2001:db8:1:2::99")
    r.now[0] += w.REFUSED_EVERY
    r.refuse("::ffff:192.0.2.7")
    first, second = refused_events()
    assert first["address"] == "2001:db8:1:2::99" and first["counted_as"] == "2001:db8:1:2::/64", first
    assert first["why"] == "2001:db8:1:2::/64 holds 2 connections already (at most 2 for one address)", first
    assert second["address"] == "::ffff:192.0.2.7" and second["counted_as"] == "192.0.2.7", second
    # past the limit of all: the three addresses that hold the most, and no counted_as
    srv.limit = srv.active = 4
    srv.by_address = {"192.0.2.7": 5, "192.0.2.8": 3, "127.0.0.1": 9, "192.0.2.9": 1, "192.0.2.10": 3}
    r.now[0] += w.REFUSED_EVERY
    r.refuse("192.0.2.11")
    third = refused_events()[2]
    assert third["address"] == "192.0.2.11" and "counted_as" not in third, third
    assert third["why"] == ("4 connections open already (at most 4 at once; most from 127.0.0.1: 9, 192.0.2.7: 5, "
                            "192.0.2.10: 3)"), third
    assert set(third) == {"time", "event", "address", "why", "refused_since_last"}, "nothing else (no secrets)"


def test_a_refusal_whose_line_found_no_thread_is_counted_in_the_next(refusing):
    """Review of 3dfa422fd: Thread.start() failed (RuntimeError: can't start new thread, under a flood) - the window's
    count was gone and the exception reached the accept loop. Now the count stays for the next line."""
    class NoThread(SyncThread):
        def start(self):
            raise RuntimeError("can't start new thread")
    r = refusing
    r.server.thread = NoThread
    r.refuse()
    assert refused_events() == []
    r.server.thread = SyncThread
    r.now[0] += 1
    r.refuse()
    assert [e["refused_since_last"] for e in refused_events()] == [2]
    # the window's timer that cannot start: its count is said by the next one
    made = r.server.timer

    def no_timer(interval, function):
        timer = made(interval, function)
        timer.start = NoThread.start.__get__(timer)
        return timer
    r.server.timer = no_timer
    r.now[0] += 1
    r.refuse()
    r.server.timer = made
    r.now[0] += 1
    r.refuse()
    r.timers[-1].fire()
    assert [e["refused_since_last"] for e in refused_events()] == [2, 2]


def ipv6_loopback():
    with contextlib.suppress(OSError), socket.socket(socket.AF_INET6) as probe:
        probe.bind(("::1", 0))
        return True
    return False


@pytest.mark.parametrize("address", ["127.0.0.1", "[::1]"])
def test_web_serve_names_the_loopback_by_its_address_not_localhost(home, address):
    """Review of 0.2.84 (MEDIUM): the service listens on 127.0.0.1 but said https://localhost:PORT/ - a browser tries
    ::1 first, so whatever another local user had listening on [::1]:PORT got the human's password and TOTP code (a
    certificate warning only, clicked through for a self-signed service). It names the address it listens on now,
    which its certificate names (IP:127.0.0.1) and which is one of its Host names (a login from there works)."""
    if not shutil.which("openssl"):
        pytest.skip("needs openssl")
    if address == "[::1]" and not ipv6_loopback():
        pytest.skip("no IPv6 loopback here")
    secret = add_user()
    said, started, holder = [], threading.Event(), {}

    def ready(srv):
        holder["server"] = srv
        started.set()
    thread = threading.Thread(target=w.serve, kwargs={"listen": f"{address}:0", "out": said.append, "ready": ready},
                              daemon=True)
    thread.start()
    assert started.wait(30)
    srv = holder["server"]
    try:
        port = srv.server_address[1]
        assert said[0] == f"sandbox-ai web: https://{address}:{port}/", said
        context = ssl.create_default_context(cafile=str(w.cert_files()[0]))
        connection = http.client.HTTPSConnection(address.strip("[]"), port, context=context, timeout=30)
        connection.request("POST", "/api/login", body=json.dumps({"user": "admin", "password": "correct horse battery",
                                                                  "code": code(secret)}),
                           headers={"Origin": f"https://{address}:{port}", "Content-Type": "application/json"})
        response = connection.getresponse()
        response.read()
        connection.close()
        assert response.status == 200, response.status
    finally:
        srv.shutdown()
        thread.join(30)


def test_a_request_that_trickles_in_is_cut_off_and_one_address_cannot_take_every_place(server, monkeypatch):
    """Review 5 L10 (PoC poc_slowloris.py): the timeout was per read, so clients sending a header byte every few
    seconds held all 64 places for minutes. The headers must now arrive within HEAD_DEADLINE of the request line,
    and an address other than this machine's holds at most MAX_PER_ADDRESS places."""
    monkeypatch.setattr(w, "HEAD_DEADLINE", 1.0)
    context = ssl.create_default_context()
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    slow = context.wrap_socket(socket.create_connection(("127.0.0.1", server["port"]), timeout=30),
                               server_hostname="localhost")
    started = time.monotonic()
    slow.sendall(b"GET / HTTP/1.1\r\n")
    closed = False
    for _ in range(20):
        time.sleep(0.4)
        try:
            slow.sendall(b"X: y\r\n")
            slow.settimeout(0.05)
            if slow.recv(1024) == b"":
                closed = True
                break
        except (ssl.SSLError, socket.timeout):
            continue
        except OSError:
            closed = True
            break
    slow.close()
    assert closed and time.monotonic() - started < 5
    # the count per address: a remote one is capped, this machine's own is not
    srv = w.Server.__new__(w.Server)
    srv.limit, srv.per_address, srv.active, srv.active_lock, srv.by_address = 64, 2, 0, threading.Lock(), {}
    refused = []
    monkeypatch.setattr(w.http.server.ThreadingHTTPServer, "process_request", lambda self, request, address: None)
    monkeypatch.setattr(w.Server, "shutdown_request", lambda self, request: refused.append(request))
    for index in range(3):
        srv.process_request(f"r{index}", ("192.0.2.9", 1000 + index))
    for index in range(3):
        srv.process_request(f"l{index}", ("127.0.0.1", 2000 + index))
    assert refused == ["r2"] and srv.by_address == {"192.0.2.9": 2, "127.0.0.1": 3}
    srv.finished("192.0.2.9")
    srv.process_request("r3", ("192.0.2.9", 1003))
    assert refused == ["r2"]


def trickled_until_closed(sock, data, pause=0.3, limit=20):
    """Send DATA one byte at a time, PAUSE seconds apart, until the server closes SOCK: whether it did (and when)."""
    started = time.monotonic()
    for byte in data[:limit]:
        try:
            sock.sendall(bytes([byte]))
            sock.settimeout(pause)
            if sock.recv(1024) == b"":
                return True, time.monotonic() - started
        except (ssl.SSLWantReadError, socket.timeout):
            continue
        except OSError:
            return True, time.monotonic() - started
    return False, time.monotonic() - started


def test_the_request_line_and_the_handshake_have_a_deadline_in_all(server, monkeypatch):
    """Review 6 L-5 (PoC l10_request_line.py): HEAD_DEADLINE started after the request line, and each read had its own
    timeout, so a request line, a header line or a TLS handshake sent one byte every few seconds held its place for
    hours. From the first byte (the handshake's too), the whole head must arrive within HEAD_DEADLINE."""
    monkeypatch.setattr(w, "HEAD_DEADLINE", 1.0)
    context = ssl.create_default_context()
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    request_line = context.wrap_socket(socket.create_connection(("127.0.0.1", server["port"]), timeout=30),
                                       server_hostname="localhost")
    closed, took = trickled_until_closed(request_line, b"GET /" + b"a" * 100)
    request_line.close()
    assert closed and took < 5, took
    header_line = context.wrap_socket(socket.create_connection(("127.0.0.1", server["port"]), timeout=30),
                                      server_hostname="localhost")
    header_line.sendall(b"GET / HTTP/1.1\r\n")
    closed, took = trickled_until_closed(header_line, b"X-Long: " + b"y" * 100)
    header_line.close()
    assert closed and took < 5, took
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    hello = context.wrap_bio(incoming, outgoing, server_hostname="localhost")
    with pytest.raises(ssl.SSLWantReadError):
        hello.do_handshake()
    handshake = socket.create_connection(("127.0.0.1", server["port"]), timeout=30)
    closed, took = trickled_until_closed(handshake, outgoing.read())
    handshake.close()
    assert closed and took < 5, took
    assert https(server, "GET", "/")[0] == 200


def test_one_ipv6_client_counts_as_its_64():
    """Review 6 L-5: an IPv6 client has a /64 (and any address in it): its connections count together."""
    assert w.address_key("2001:db8:1:2::1") == w.address_key("2001:db8:1:2:ffff::9") == "2001:db8:1:2::/64"
    assert w.address_key("2001:db8:1:3::1") != w.address_key("2001:db8:1:2::1")
    assert w.address_key("::ffff:192.0.2.9") == w.address_key("192.0.2.9") == "192.0.2.9"
    assert w.address_key("::1") == "::1" and w.loopback_address(w.address_key("::1"))
    srv = w.Server.__new__(w.Server)
    srv.limit, srv.per_address, srv.active, srv.active_lock, srv.by_address = 64, 2, 0, threading.Lock(), {}
    refused = []
    srv.shutdown_request = refused.append
    original = w.http.server.ThreadingHTTPServer.process_request
    w.http.server.ThreadingHTTPServer.process_request = lambda self, request, address: None
    try:
        for index in range(3):
            srv.process_request(f"r{index}", (f"2001:db8:1:2::{index + 1}", 1000 + index, 0, 0))
    finally:
        w.http.server.ThreadingHTTPServer.process_request = original
    assert refused == ["r2"] and srv.by_address == {"2001:db8:1:2::/64": 2}


def test_a_connection_without_a_session_is_kept_only_briefly(server, monkeypatch):
    """An idle connection that never showed a session is closed after GUEST_KEEPALIVE seconds; one whose request
    carried a session (or made one: a login) is kept KEEPALIVE seconds."""
    monkeypatch.setattr(w, "GUEST_KEEPALIVE", 1)
    origin = {"Origin": f"https://localhost:{server['port']}"}
    guest = LoopbackHTTPS(server["port"], server["context"])
    guest.request("GET", "/", headers=origin)
    assert guest.getresponse().read() and guest.sock is not None
    time.sleep(2.5)
    with pytest.raises((ConnectionError, ssl.SSLError, http.client.HTTPException, OSError)):
        guest.request("GET", "/", headers=origin)
        guest.getresponse().read()
    guest.close()
    user = LoopbackHTTPS(server["port"], server["context"])
    user.request("POST", "/api/login", body=json.dumps({"user": "admin", "password": "correct horse battery",
                                                        "code": code(server["secret"])}),
                 headers={**origin, "Content-Type": "application/json"})
    response = user.getresponse()
    response.read()
    assert response.status == 200
    cookie = response.getheader("Set-Cookie").split(";")[0]
    time.sleep(2.5)
    user.request("GET", "/api/me", headers={**origin, "Cookie": cookie})
    response = user.getresponse()
    assert response.status == 200 and json.loads(response.read())["user"] == "admin", "the same connection"
    user.close()

APPROVALS_DRIVER = FAKE_DOM + r"""
const rows = () => body.all().filter(n => n.attributes["data-id"]);
const key = (r) => `${r.attributes["data-host"]} ${r.attributes["data-id"]}`;
const row = (k) => rows().find(r => key(r) === k);
const cell = (r, cls) => r.all().find(n => (n.className || "").split(" ").includes(cls));
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local";', context);
  const q = (host, id, question, extra) => Object.assign({ host, id, run: "claude-web", sandbox: "claude-web", kind: "connect", question,
    always: "Allow always: pypi.org", seconds_left: 45, max_scope: "always" }, extra || {});
  let open = [q("local", "1-1", "connect to pypi.org:443"), q("local", "1-2", "look up example.org"),
    q("ct1", "1-1", "open the login page", { kind: "browser", url: "https://login.example.org/device?code=1", seconds_left: 15, max_scope: "run" }),
    q("ct1", "1-4", "open this", { kind: "browser", url: "javascript:alert(1)", seconds_left: 8, max_scope: "once" })];
  let errors = {};
  answer = (method, path, sent) => {  // an answered question is no longer open
    if (method === "GET") return open instanceof Error ? open : { questions: open, errors };
    open = open.filter(x => path !== `/api/hosts/${x.host}/approvals/${x.id}`);
    return { output: `sandbox-ai approvals: ${sent}` };
  };
  await vm.runInContext("pages.approvals(__main)", context);
  result.first = rows().map(key);
  result.title = document.title;
  result.countdown = rows().map(r => [cell(r, "countdown").textContent, cell(r, "countdown").className]);
  const browser = row("ct1 1-1"), bad = row("ct1 1-4");
  const link = browser.all().find(n => n.tagName === "a");
  result.link = link && [link.getAttribute("href"), link.getAttribute("target"), link.getAttribute("rel"), link.textContent];
  result.badLink = bad.all().some(n => n.tagName === "a") || Boolean(button(bad, "Open here and allow")) || Boolean(button(bad, "Allow"));
  result.badText = bad.textContent;
  const allows = (r) => r.all().filter(n => n.tagName === "button" && n.attributes["data-scope"]).map(b => [b.attributes["data-scope"], b.textContent, "disabled" in b.attributes]);
  result.options = [allows(row("local 1-1")), allows(browser), allows(bad)];
  result.selects = rows().some(r => r.all().some(n => n.tagName === "select"));
  result.block = ["local 1-1", "ct1 1-1", "ct1 1-4"].map(k => Boolean(button(row(k), "Block always")));
  result.tabs = main.all().filter(n => n.attributes.role === "tab").map(n => n.textContent);
  // one second at a time, here: no request for it
  const before = calls.length;
  vm.runInContext("__now += 10000; tickApprovals();", context);
  result.later = rows().map(r => cell(r, "countdown").textContent);
  result.expired = [cell(bad, "countdown").className, bad.textContent.includes("timed out - still answerable"), Boolean(button(bad, "Allow")), Boolean(button(bad, "Deny once"))];
  result.tickRequests = calls.length - before;
  // kept between polls
  const kept = row("local 1-1");
  open = open.filter(x => x.id !== "1-2").concat([q("local", "1-3", "connect to 192.0.2.9:5432")]);
  await vm.runInContext("poll()", context); await settle();
  result.polled = rows().map(key);
  result.sameRow = row("local 1-1") === kept;
  result.background = calls.filter(c => c.method === "GET").map(c => [c.path, c.headers["X-Background"] || null]);
  // Allow answers at once (no question in the row, not for "always" either); the note says it, with Undo
  result.alwaysTitle = button(kept, "Allow always").getAttribute("title") || button(kept, "Allow always").title;
  result.alwaysLines = kept.all().filter(n => n.className === "hint" && n.textContent.includes("Allow always:")).length;
  button(kept, "Allow always").fire("click"); await settle();
  result.asked = Boolean(kept.all().find(n => n.className === "confirm"));
  result.postedAtOnce = calls.filter(c => c.method === "POST").length;
  const note = main.all().find(n => (n.className || "").includes("approval-note"));
  result.note = note.textContent;
  result.undo = Boolean(button(note, "Undo"));
  // the browser question of ct1: opened here, allowed there without opening a browser (no plain Allow for it)
  result.browserButtons = browser.all().filter(n => n.tagName === "button").map(b => b.textContent);
  button(browser, "Open here and allow").fire("click"); await settle();
  result.opened = opened;
  // Deny: for the run; Block always: at once too
  const other = row("local 1-3");
  result.postsBeforeBlock = calls.filter(c => c.method === "POST").length;
  button(other, "Block always").fire("click"); await settle();
  open.push(q("ct1", "2-1", "look up x.org", { max_scope: "always" }));
  await vm.runInContext("poll()", context); await settle();
  result.denyLabels = [button(row("ct1 2-1"), "Deny for this run") ? "run" : null, button(row("ct1 2-1"), "Deny once") ? "once" : null];
  button(row("ct1 2-1"), "Deny for this run").fire("click"); await settle();
  result.posts = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  result.toast = toasts().filter(t => t.includes("sandbox-ai approvals:"));
  result.noteAfter = main.all().find(n => (n.className || "").includes("approval-note")).textContent;
  // a host that cannot be asked keeps its rows and is named; the others are shown
  open = [q("ct1", "1-4", "open this", { seconds_left: 30 }), q("local", "5-1", "connect to a.org:443")];
  errors = {};
  await vm.runInContext("poll()", context); await settle();
  result.revived = [Boolean(button(row("ct1 1-4"), "Deny once")), cell(row("ct1 1-4"), "countdown").textContent];
  open = [q("local", "5-1", "connect to a.org:443")];
  errors = { ct1: "ssh: connect to host ct1 port 22: No route to host" };
  await vm.runInContext("poll()", context); await settle();
  result.partly = [rows().map(key), main.all().filter(n => (n.className || "").includes("notice")).map(n => n.textContent), document.title];
  // the whole check failed: "?", never 0, and the rows stay
  open = new Error("the service could not be reached");
  await vm.runInContext("poll()", context); await settle();
  const badge = nav.children.find(n => (n.className || "").includes("badge"));
  result.badge = badge ? [badge.textContent, badge.getAttribute("aria-label")] : null;
  result.count = vm.runInContext("state.approvals", context);
  result.notice = main.all().filter(n => (n.className || "").includes("notice")).map(n => n.textContent);
  result.rowsAfterError = rows().map(key);
  // elsewhere in the page: a new question is a toast that stays until it is answered or gone
  vm.runInContext('state.page = "logs";', context);
  open = [q("local", "5-1", "connect to a.org:443"), q("ct1", "6-1", "connect to b.org:443")];
  errors = {};
  await vm.runInContext("poll()", context); await settle();
  result.newToasts = toasts().filter(t => t.includes("sandbox-ai asks"));
  open = [q("local", "5-1", "connect to a.org:443")];
  await vm.runInContext("poll()", context); await settle();
  result.toastsAfter = toasts().filter(t => t.includes("sandbox-ai asks"));
  result.close = [vm.runInContext('closeText({ code: 1008, reason: "refused: at most 8 terminals at once\u001b[2J" }, true)', context),
    vm.runInContext('closeText({ code: 1006, reason: "" }, false)', context)];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_approvals_table_is_kept_between_polls(tmp_path):
    """app.js in node with a small stand-in for the DOM: the questions of every host in one table, keyed by host and
    id (a poll adds and removes rows, the others stay with the scope chosen in them), each counting down its time
    left (amber below 20 s, red below 10 s) without a request; Allow asks in the row first, naming the host, the
    sandbox, what it asks and the scope, and the answer goes to the question's own host; a browser question's link
    (http(s) only) and "Open here and allow" (no_open); every answer goes at once (user 2026-11-17: no second window
    after a click), its note offering Undo; a question whose time ran out is still answerable; the tabs count the
    states; Deny is for the run, Block always at once too; scopes wider than the question allows are disabled; the
    tab's title has the count; a host that cannot be asked keeps its rows and is named; a failed check shows "?",
    never 0; a new question elsewhere is a toast until it is gone."""
    result = run_driver(tmp_path, APPROVALS_DRIVER, "approvals")
    assert result["first"] == ["local 1-1", "local 1-2", "ct1 1-1", "ct1 1-4"] and result["title"] == "(4) sandbox-ai"
    assert result["countdown"] == [["45 s", "countdown"], ["45 s", "countdown"], ["15 s", "countdown warn"],
                                   ["8 s", "countdown bad"]]
    assert result["link"] == ["https://login.example.org/device?code=1", "_blank", "noopener noreferrer",
                              "https://login.example.org/device?code=1"]
    assert result["badLink"] is False, "a javascript: URL is no link, and offers no Allow of any kind"
    assert "not opened anywhere" in result["badText"]
    labels = [["once", "Allow once"], ["run", "Allow for this run"], ["always", "Allow always"]]
    # (a connection's first answer is Allow for this run, primary - user 2026-11-27; a page to open keeps once first)
    assert result["options"] == [[[*labels[1], False], [*labels[0], False], [*labels[2], False]],
                                 [["once", "Open here and allow", False], [*labels[1], True], [*labels[2], True]],
                                 []], "one button per scope; what the question cannot get is off; a bad link has none"
    assert not result["selects"], "no scope box any more: one button per scope (user 2026-11-19)"
    assert result["block"] == [True, False, False], "Block always only where an always is possible"
    assert result["later"] == ["35 s", "35 s", "5 s", "timed out - still answerable"] and result["tickRequests"] == 0
    assert result["expired"] == ["countdown warn", True, False, True], "timed out: still answerable (Deny stays)"
    assert result["tabs"] == ["Open (4)", "Allowed (0)", "Refused (0)", "Timed out (0)", "All (4)"]
    # (a new one where it belongs, not at the end: this machine's first, the oldest first - as the app; user 2026-12-26:
    # "die einträge ... schwanken in ihrer position", tests/test_web_approvals_order.py)
    assert result["polled"] == ["local 1-1", "local 1-3", "ct1 1-1", "ct1 1-4"]
    assert result["sameRow"], "an unchanged row stays"
    assert result["background"][:2] == [["/api/approvals", None], ["/api/approvals/all", "1"]], \
        "the page's own load counts; every state is read in the background"
    assert not result["asked"] and result["postedAtOnce"] == 1, "no question first: the click answers"
    assert "Allowed always (this project, later starts too): connect to pypi.org:443" in result["note"] and result["undo"]
    assert "Allow always: pypi.org" not in result["note"] and result["alwaysLines"] == 0, \
        "what an always keeps is said once: in its button's tooltip (r3 M5)"
    assert "Allow always: pypi.org" in result["alwaysTitle"]
    assert result["browserButtons"] == ["Open here and allow", "Allow for this run", "Allow always",
                                        "Deny for this run", "Deny once"], "never a plain Allow (it opens there)"
    assert result["opened"] == [["https://login.example.org/device?code=1", "_blank", "noopener,noreferrer"]]
    assert result["denyLabels"] == ["run", "once"], "the Deny button says what it does"
    assert result["postsBeforeBlock"] == 2
    assert result["posts"][0][1].get("open_only") is True, "an open row: --open-only (r3 M6)"
    assert bare(result["posts"]) == [
        ["/api/hosts/local/approvals/1-1", {"decision": "allow", "scope": "always"}],
        ["/api/hosts/ct1/approvals/1-1", {"decision": "allow", "scope": "once", "no_open": True}],
        ["/api/hosts/local/approvals/1-3", {"decision": "deny", "scope": "always"}],
        ["/api/hosts/ct1/approvals/2-1", {"decision": "deny", "scope": "run"}]]
    assert "Denied for the rest of this run: look up x.org" in result["noteAfter"], result["noteAfter"]
    assert result["revived"] == [True, "30 s"], "a question the host still has open is answerable again"
    rows, notices, title = result["partly"]
    assert rows == ["local 5-1", "ct1 1-4"], "the rows of a host that could not be asked stay"
    assert any("Could not check ct1" in n and "No route to host" in n for n in notices) and title == "(1) sandbox-ai"
    assert result["badge"] == ["?", "could not check"] and result["count"] is None
    assert any("Could not check" in text and "could not be reached" in text for text in result["notice"])
    assert result["rowsAfterError"] == ["local 5-1", "ct1 1-4"], "a failed check takes no row away"
    assert len(result["newToasts"]) == 1 and "on ct1" in result["newToasts"][0]
    assert result["toastsAfter"] == [], "the toast of a question goes with it"
    assert "code 1008" in result["close"][0] and "at most 8 terminals" in result["close"][0]
    assert "\u001b" not in result["close"][0] and "could not connect" in result["close"][1]


STATES_DRIVER = FAKE_DOM + r"""
const rows = () => body.all().filter(n => n.attributes["data-id"]);
const key = (r) => `${r.attributes["data-host"]} ${r.attributes["data-id"]}`;
const row = (k) => rows().find(r => key(r) === k);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local"; var __timers = []; setTimeout = (f, ms) => { __timers.push(ms); return 0; };', context);
  const q = (id, extra) => Object.assign({ host: "local", id, run: "r1", sandbox: "web", kind: "connect", question: `connect to ${id}`, max_scope: "always" }, extra);
  const open = [q("1-1", { seconds_left: 30, state: "open" })];
  const all = [...open, q("1-2", { state: "timeout", answerable: true, seconds_left: null, actions: ["allow", "deny", "deny-once", "block"] }),
    q("1-3", { state: "allowed", answerable: false, result: { decision: "allow", scope: "run" }, actions: ["deny", "ask-again"] }),
    q("1-4", { state: "refused", answerable: false, result: { decision: "deny", scope: "run" }, actions: ["allow", "ask-again"] }),
    q("1-5", { kind: "dns", question: "look up proxy.example.org", state: "timeout", answerable: true, seconds_left: null, max_scope: "run" })];
  answer = (method, path, sent) => {
    if (method === "GET" && path === "/api/approvals") return { questions: open, errors: {} };
    if (method === "GET" && path === "/api/approvals/all") return { questions: all, errors: {} };
    if (method === "GET") return {};
    if (path.endsWith("/1-5")) return { __status: 400, __error: "sandbox-ai approvals: proxy.example.org has no address (on this host: No address associated with hostname): there is nothing to allow" };
    return { output: "done" };
  };
  await vm.runInContext("pages.approvals(__main)", context); await settle();
  const tabs = () => main.all().filter(n => n.attributes.role === "tab");
  result.tabs = tabs().map(n => n.textContent);
  result.shown = rows().filter(r => !r.hidden).map(key);
  tabs().find(t => t.textContent.startsWith("Timed out")).fire("click");
  result.timedOut = rows().filter(r => !r.hidden).map(key);
  result.timedOutButtons = row("local 1-2").all().filter(n => n.tagName === "button").map(b => b.textContent);
  tabs().find(t => t.textContent.startsWith("Refused")).fire("click");
  result.refusedButtons = row("local 1-4").all().filter(n => n.tagName === "button").map(b => b.textContent);
  button(row("local 1-4"), "Allow for this run").fire("click"); await settle();
  tabs().find(t => t.textContent.startsWith("Allowed (")).fire("click");
  result.allowedButtons = row("local 1-3").all().filter(n => n.tagName === "button").map(b => b.textContent);
  button(row("local 1-3"), "Ask again").fire("click"); await settle();
  // the timed-out lookup whose name has no address: a short notice that closes by itself, and the note line
  tabs().find(t => t.textContent.startsWith("Timed out")).fire("click");
  button(row("local 1-5"), "Allow for this run").fire("click"); await settle();
  result.errorToast = toasts().filter(t => t.includes("has no address"));
  result.timers = vm.runInContext("__timers", context);
  result.note = main.all().find(n => (n.className || "").includes("approval-note")).textContent;
  // several at once: Deny for the selected rows (the open and the timed-out connection)
  tabs().find(t => t.textContent.startsWith("All (")).fire("click");
  for (const k of ["local 1-1", "local 1-2"]) { const box = row(k).box; box.checked = true; box.fire("change"); }
  const bulk = main.all().find(n => (n.className || "").includes("bulk"));
  result.bulk = bulk.all().filter(n => n.tagName === "button").map(b => b.textContent);
  const before = calls.filter(c => c.method === "POST").length;
  button(bulk, "Deny for this run (2)").fire("click"); await settle();
  result.posts = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  result.bulkPosts = result.posts.slice(before);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_approvals_tabs_every_state_answers_and_errors_in_passing(tmp_path):
    """User 2026-11-17: one table with tabs (Open, Allowed, Refused, Timed out, All); a question that timed out is
    still answered, an answered one changed (Allow for the run, Deny, Ask again), several rows at once; an answer's
    error ("... has no address ...") is a toast that closes by itself (at least about a second, longer for a longer
    text) and stays in the note line - never a box with OK."""
    result = run_driver(tmp_path, STATES_DRIVER, "states")
    assert result["tabs"] == ["Open (1)", "Allowed (1)", "Refused (1)", "Timed out (2)", "All (5)"]
    assert result["shown"] == ["local 1-1"]
    assert result["timedOut"] == ["local 1-5", "local 1-2"], "the newest first, as the app (of one second: the higher id)"
    assert result["timedOutButtons"] == ["Allow for this run", "Allow once", "Allow always",
                                         "Deny for this run", "Deny once", "Block always",
                                         # Release more, last in a connection's row (a bare address: only Add a
                                         # release… is on): tests/test_web_release_from_question.py
                                         "All addresses of the name", "The domain and every name below it",
                                         "Add a release…"]
    assert result["refusedButtons"] == ["Allow for this run", "Allow always", "Ask again"]
    assert result["allowedButtons"] == ["Deny for this run", "Ask again"]
    assert ["/api/hosts/local/approvals/1-4", {"decision": "allow", "scope": "run"}] in result["posts"]
    assert ["/api/hosts/local/approvals/1-3/ask-again", {}] in result["posts"]
    assert len(result["errorToast"]) == 1 and "Not done" in result["errorToast"][0]
    assert any(1500 <= ms <= 12000 for ms in result["timers"]), result["timers"]
    assert "has no address" in result["note"]
    assert result["bulk"][:5] == ["Allow once (2)", "Allow for this run (2)", "Allow always (2)",
                                  "Deny for this run (2)", "Ask again (0)"]
    assert sorted(path for path, _ in result["bulkPosts"]) == ["/api/hosts/local/approvals/1-1",
                                                              "/api/hosts/local/approvals/1-2"]
    assert all(body == {"decision": "deny", "scope": "run"} for _, body in bare(result["bulkPosts"]))


CLOSED_DRIVER = FAKE_DOM + r"""
const rows = () => body.all().filter(n => n.attributes["data-id"]);
const key = (r) => `${r.attributes["data-host"]} ${r.attributes["data-id"]}`;
const row = (k) => rows().find(r => key(r) === k);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local";', context);
  let open = [{ host: "local", id: "1-7", run: "r1", sandbox: "web", kind: "dns", question: "look up gone.example.org",
    state: "open", seconds_left: 30, max_scope: "always" }];
  answer = (method, path, sent) => {
    if (method === "GET" && path === "/api/approvals") return { questions: open, errors: {} };
    if (method === "GET" && path === "/api/approvals/all") return { questions: open, errors: {} };
    if (method === "GET") return {};
    open = [];
    return { output: "r1: deny (run): lookup of gone.example.org\n  denied for the run: gone.example.org does not exist (Name or service not known) - nothing was opened and the question is closed",
      closed: "gone.example.org does not exist (Name or service not known) - nothing was opened and the question is closed" };
  };
  await vm.runInContext("pages.approvals(__main)", context); await settle();
  button(row("local 1-7"), "Allow for this run").fire("click"); await settle();
  result.note = main.all().find(n => (n.className || "").includes("approval-note")).textContent;
  result.toasts = (document.getElementById("toasts") || new Node("x")).children.map(t => [t.className, t.textContent]);
  result.rows = rows().filter(r => !r.hidden).map(key);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_an_allow_that_closes_the_question_of_a_name_that_does_not_exist_is_said_in_one_line(tmp_path):
    """User 2026-11-20: allowing a lookup whose name does not exist closes its question (denied for the run): the
    page says so in its note line and a notice that goes by itself - never as "allowed", never as an error."""
    result = run_driver(tmp_path, CLOSED_DRIVER, "closed")
    assert "Closed, not allowed: gone.example.org does not exist (Name or service not known)" in result["note"]
    assert "Allowed for this run" not in result["note"] and "Allowed always" not in result["note"]
    assert [c for c, _ in result["toasts"]] == ["toast info"], result["toasts"]
    assert result["rows"] == [], "the question is gone from the list"


def test_the_service_says_when_an_allow_closed_the_question_through_the_real_command(tmp_path, monkeypatch):
    """POST /api/hosts/local/approvals/ID through ./sandbox-ai (a fake resolver): the name does not exist - the
    answer succeeds with "closed" (the line to show); a lookup that failed for now is an error that says try again."""
    sys.path.insert(0, str(ROOT / "tests"))
    from live_fakes import Host
    short = Path(tempfile.mkdtemp(prefix="webna-", dir="/tmp"))
    try:
        host = Host(short / "h")
        host.fake_resolver({"flaky.example.org": "AGAIN"})
        runs = host.runtime / "sandbox-ai" / "runs" / "claude-1"
        (runs / "approvals").mkdir(parents=True)
        (runs / "run.json").write_text(json.dumps({"run": "claude-1", "agent": "claude", "pid": os.getpid(),
                                                   "workspace": str(host.workspace), "session_dir": str(short),
                                                   "started": "2026-11-20T04:00:00Z", "ask_timeout": 60}))
        when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        for ident, name in (("1763600000-1-1", "gone.example.org"), ("1763600000-1-2", "flaky.example.org")):
            (runs / "approvals" / f"{ident}.json").write_text(json.dumps({"id": ident, "kind": "dns", "name": name,
                                                                          "time": when, "timeout": 60}))

        def runner(where, args, timeout=120, input=None):
            assert where == "local"
            done = host.run(*args, timeout=timeout)
            return done.returncode, done.stdout, done.stderr
        secret = add_user()
        svc = service(runner)
        _, headers, body = login(svc, secret)
        ok = {**HEADERS, "Cookie": cookie_of(headers), "X-CSRF-Token": body["csrf"]}

        def call(path, data):
            status, _, out = svc.handle("POST", path, ok, json.dumps(data).encode(), "192.0.2.1")
            return status, json.loads(out)
        status, out = call("/api/hosts/local/approvals/1763600000-1-1", {"decision": "allow", "scope": "run"})
        assert status == 200, out
        assert out["closed"].startswith("gone.example.org does not exist (Name or service not known)")
        assert json.loads((runs / "approvals" / "1763600000-1-1.answer").read_text())["decision"] == "deny"
        status, out = call("/api/hosts/local/approvals/1763600000-1-2", {"decision": "allow", "scope": "run"})
        assert status != 200 and "try again" in json.dumps(out), out
        assert not (runs / "approvals" / "1763600000-1-2.answer").exists()
    finally:
        shutil.rmtree(short, ignore_errors=True)


BUTTONS_DRIVER = FAKE_DOM + r"""
const rows = () => body.all().filter(n => n.attributes["data-id"]);
const key = (r) => `${r.attributes["data-host"]} ${r.attributes["data-id"]}`;
const row = (k) => rows().find(r => key(r) === k);
const allows = (r) => r.all().filter(n => n.tagName === "button" && n.attributes["data-scope"]).map(b => [b.textContent, "disabled" in b.attributes, b.attributes.title || ""]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local";', context);
  const q = (id, extra) => Object.assign({ host: "local", id, run: "r1", sandbox: "web", kind: "connect", question: `connect to ${id}`, seconds_left: 40, max_scope: "always", state: "open" }, extra);
  let open = [q("1-1"), q("1-2"), q("1-3"), q("1-4", { kind: "http", question: "POST https://x.org/", max_scope: "run" }),
    q("1-5", { kind: "canary", question: "canary aws: a decoy file was read" }), q("1-6"), q("1-7")];
  const past = [q("2-1", { state: "refused", answerable: false, result: { decision: "deny", scope: "run" }, actions: ["allow", "ask-again"] }),
    q("2-2", { kind: "http", state: "refused", answerable: false, max_scope: "run", result: { decision: "deny", scope: "run" }, actions: ["allow", "ask-again"] })];
  answer = (method, path) => {
    if (method === "GET" && path === "/api/approvals") return { questions: open, errors: {} };
    if (method === "GET" && path === "/api/approvals/all") return { questions: [...open, ...past], errors: {} };
    if (method === "GET") return {};
    open = open.filter(x => path !== `/api/hosts/local/approvals/${x.id}`);
    return { output: "done" };
  };
  await vm.runInContext("pages.approvals(__main)", context); await settle();
  result.connect = allows(row("local 1-1"));
  result.http = allows(row("local 1-4"));
  result.canary = allows(row("local 1-5"));
  result.row = [row("local 1-1").getAttribute("aria-keyshortcuts"), row("local 1-1").getAttribute("title")];
  // one click each, with its scope
  button(row("local 1-1"), "Allow once").fire("click"); await settle();
  result.notes = [main.all().find(n => (n.className || "").includes("approval-note")).textContent];
  button(row("local 1-2"), "Allow for this run").fire("click"); await settle();
  result.notes.push(main.all().find(n => (n.className || "").includes("approval-note")).textContent);
  button(row("local 1-3"), "Allow always").fire("click"); await settle();
  result.notes.push(main.all().find(n => (n.className || "").includes("approval-note")).textContent);
  // keys in a focused row: r always allows, p also for later sessions; p where it is off sends nothing
  const before = calls.filter(c => c.method === "POST").length;
  row("local 1-4").fire("keydown", { key: "p" }); await settle();
  result.offKey = calls.filter(c => c.method === "POST").length - before;
  row("local 1-6").fire("keydown", { key: "r" }); await settle();
  row("local 1-7").fire("keydown", { key: "p" }); await settle();
  result.posts = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  // an answered one: Allow for this run or Allow always (off where it is kept for the run only)
  const tabs = () => main.all().filter(n => n.attributes.role === "tab");
  tabs().find(t => t.textContent.startsWith("Refused")).fire("click");
  result.past = [allows(row("local 2-1")), allows(row("local 2-2"))];
  // several at once: each scope counts the rows it fits
  tabs().find(t => t.textContent.startsWith("All (")).fire("click");
  for (const k of ["local 1-4", "local 1-5", "local 2-1"]) { const box = row(k).box; box.checked = true; box.fire("change"); }
  const bulk = main.all().find(n => (n.className || "").includes("bulk"));
  result.bulk = bulk.all().filter(n => n.tagName === "button").map(b => b.textContent);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_approvals_rows_have_one_button_per_scope(tmp_path):
    """User 2026-11-19 (as in the app): Allow once, Allow for this run and Allow always
    (remembered for the project) - each its own button, one click; a scope the question cannot get is off and says
    why (a request at most for the run, a canary's alarm once); keys a, r, p; the note names the scope; an answered
    one offers the two that keep; the bulk buttons count the rows each fits."""
    result = run_driver(tmp_path, BUTTONS_DRIVER, "buttons")
    assert [[text, off] for text, off, _ in result["connect"]] == [
        ["Allow for this run", False], ["Allow once", False], ["Allow always", False]]
    assert result["connect"][1][2].endswith("(a)") and result["connect"][0][2].endswith("(r)") \
        and result["connect"][2][2].endswith("(p)"), "each says its key"
    assert [off for _, off, _ in result["http"]] == [False, False, True]
    assert "at most for the rest of this run" in result["http"][2][2]
    assert [off for _, off, _ in result["canary"]] == [False, True, True] and "canary" in result["canary"][1][2]
    assert result["row"] == ["Enter a r p d Escape", "Enter: the highlighted answer, a: allow once, r: allow for this run, "
                             "p: allow always, d: deny for this run, Esc: clear the selection"]
    assert [note.split(":")[0] for note in result["notes"]] == [
        "Allowed once", "Allowed for this run (until this sandbox stops)", "Allowed always (this project, later starts too)"]
    assert result["offKey"] == 0, "a key of a button that is off sends nothing"
    assert bare(result["posts"]) == [["/api/hosts/local/approvals/1-1", {"decision": "allow", "scope": "once"}],
                               ["/api/hosts/local/approvals/1-2", {"decision": "allow", "scope": "run"}],
                               ["/api/hosts/local/approvals/1-3", {"decision": "allow", "scope": "always"}],
                               ["/api/hosts/local/approvals/1-6", {"decision": "allow", "scope": "run"}],
                               ["/api/hosts/local/approvals/1-7", {"decision": "allow", "scope": "always"}]]
    assert [[text, off] for text, off, _ in result["past"][0]] == [["Allow for this run", False],
                                                                   ["Allow always", False]]
    assert [[text, off] for text, off, _ in result["past"][1]] == [["Allow for this run", False],
                                                                   ["Allow always", True]]
    assert result["bulk"][:5] == ["Allow once (2)", "Allow for this run (2)", "Allow always (1)",
                                  "Deny for this run (2)", "Ask again (1)"]


KIND_DRIVER = FAKE_DOM + r"""
const rows = () => body.all().filter(n => n.attributes["data-id"]);
const row = (id) => rows().find(r => r.attributes["data-id"] === id);
const kinds = (r) => r.all().filter(n => n.tagName === "button" && n.attributes["data-all-of-kind"]).map(b => [b.attributes["data-all-of-kind"], b.textContent, "disabled" in b.attributes, b.attributes.title || ""]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local";', context);
  const q = (id, extra) => Object.assign({ host: "local", id, run: "r1", sandbox: "web", kind: "http", question: `download ${id}`, seconds_left: 40, max_scope: "run", state: "open" }, extra);
  const choices = [{ decision: "allow", scope: "run", enabled: true, why: "", category: "young-packages", all_of_kind: true },
                   { decision: "deny", scope: "run", enabled: true, why: "", category: "young-packages", all_of_kind: true }];
  let open = [q("1-1", { category: "young-packages", kind_choices: choices }), q("1-2"),
    q("1-3", { category: "pushes", kind_choices: [{ ...choices[0], enabled: false, why: "the administrator's policy approves at most once" }, choices[1]] })];
  answer = (method, path) => {
    if (method === "GET" && path === "/api/approvals") return { questions: open, errors: {} };
    if (method === "GET" && path === "/api/approvals/all") return { questions: open, errors: {} };
    if (method === "GET") return {};
    open = open.filter(x => path !== `/api/hosts/local/approvals/${x.id}`);
    return { output: "done" };
  };
  await vm.runInContext("pages.approvals(__main)", context); await settle();
  result.kinds = kinds(row("1-1")); result.none = kinds(row("1-2")); result.held = kinds(row("1-3"));
  button(row("1-1"), "Allow all of this kind in this run").fire("click"); await settle();
  button(row("1-3"), "Deny all of this kind in this run").fire("click"); await settle();
  result.posts = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  result.note = main.all().filter(n => (n.className || "").includes("approval-note")).map(n => n.textContent);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_question_of_a_kind_offers_to_answer_the_whole_kind_for_the_run(tmp_path):
    """Allow all of this kind in this run / Deny all of this kind in this run, on a question the list says is of a
    kind (young-packages, new-packages, pushes); off, saying why, under a policy that approves once; none on a question
    of no kind (a known malicious package, a connection); one click sends decision, scope run and all_of_kind."""
    result = run_driver(tmp_path, KIND_DRIVER, "kinds")
    assert [[d, text, off] for d, text, off, _ in result["kinds"]] == [
        ["allow", "Allow all of this kind in this run", False], ["deny", "Deny all of this kind in this run", False]]
    assert result["none"] == []
    assert [[d, off] for d, _, off, _ in result["held"]] == [["allow", True], ["deny", False]]
    assert "administrator's policy" in result["held"][0][3]
    assert bare(result["posts"]) == [["/api/hosts/local/approvals/1-1", {"decision": "allow", "scope": "run", "all_of_kind": True}],
                               ["/api/hosts/local/approvals/1-3", {"decision": "deny", "scope": "run", "all_of_kind": True}]]
    assert any(note.startswith("Denied all of this kind for this run") for note in result["note"])


HOST_KIND_DRIVER = FAKE_DOM + r"""
const rows = () => body.all().filter(n => n.attributes["data-id"]);
const row = (id) => rows().find(r => r.attributes["data-id"] === id);
const hostButtons = (r) => r.all().filter(n => n.tagName === "button" && n.attributes["data-all-of-kind-host"]).map(b => [b.attributes["data-all-of-kind-host"], b.textContent, "disabled" in b.attributes, b.attributes.title || ""]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local";', context);
  const q = (id, extra) => Object.assign({ host: "local", id, run: "r1", sandbox: "web", kind: "push", question: `push ${id}`, seconds_left: 40, max_scope: "run", state: "open", category: "pushes" }, extra);
  const plain = [{ decision: "allow", scope: "run", enabled: true, why: "", category: "pushes", all_of_kind: true },
                 { decision: "deny", scope: "run", enabled: true, why: "", category: "pushes", all_of_kind: true }];
  const hostChoice = (host, extra) => Object.assign({ decision: "allow", scope: "run", enabled: true, why: "kept in the project file", category: `pushes@${host}`, all_of_kind: true, host, keep: true }, extra || {});
  let open = [q("1-1", { kind_choices: [...plain, hostChoice("github.com")] }), q("1-2", { kind_choices: plain }),
    q("1-3", { kind_choices: [...plain, hostChoice("github.com", { enabled: false, why: "the administrator's policy approves at most for the run" })] }),
    q("1-4", { kind_choices: [...plain, hostChoice("evil<b>.example")] })];
  answer = (method, path) => {
    if (method === "GET" && path === "/api/approvals") return { questions: open, errors: {} };
    if (method === "GET" && path === "/api/approvals/all") return { questions: open, errors: {} };
    if (method === "GET") return {};
    open = open.filter(x => path !== `/api/hosts/local/approvals/${x.id}`);
    return { output: "done" };
  };
  await vm.runInContext("pages.approvals(__main)", context); await settle();
  result.offered = hostButtons(row("1-1")); result.none = hostButtons(row("1-2")); result.held = hostButtons(row("1-3"));
  result.bad = hostButtons(row("1-4"));
  button(row("1-1"), "Allow pushes to github.com without asking (this project)").fire("click"); await settle();
  result.posts = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  result.note = main.all().filter(n => (n.className || "").includes("approval-note")).map(n => n.textContent);
  result.undo = main.all().filter(n => n.tagName === "button" && /Undo/.test(n.textContent || "")).length;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_push_offers_to_allow_its_host_without_asking_and_keeps_it_for_the_project(tmp_path):
    """Allow pushes to HOST without asking (this project): the third of the question's kind buttons, where the list gives
    one (kind_choices with host and keep); off, saying why, under a policy that keeps nothing; none on a question
    without; none for a host that is no name; one click sends all_of_kind, host and keep, and has no Undo (the project
    file keeps it)."""
    result = run_driver(tmp_path, HOST_KIND_DRIVER, "hostkinds")
    assert [[h, text, off] for h, text, off, _ in result["offered"]] == [
        ["github.com", "Allow pushes to github.com without asking (this project)", False]]
    assert "pushes@github.com=allow" in result["offered"][0][3] and "Blocking findings" in result["offered"][0][3]
    assert result["none"] == [] and result["bad"] == []
    assert [[h, off] for h, _, off, _ in result["held"]] == [["github.com", True]]
    assert "administrator's policy" in result["held"][0][3]
    assert bare(result["posts"]) == [["/api/hosts/local/approvals/1-1", {"decision": "allow", "scope": "run",
                                                                   "all_of_kind": True, "host": True, "keep": True}]]
    assert any(note.startswith("Allowed: every push to github.com") for note in result["note"])
    assert result["undo"] == 0


def test_a_default_decision_for_a_host_is_checked_by_name(logged_in):
    logged_in.runner.answers[("defaults", "show")] = (0, json.dumps({"values": {}}), "")
    for bad in ({"pushes@GitHub.com": "allow"}, {"pushes@https://github.com": "allow"}, {"pushes@": "allow"},
                {"young-packages@github.com": "allow"}, {"pushes@github.com": "maybe"}):
        status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "decide", "value": bad})
        assert status == 400 and "pushes@HOST" in out["error"], bad
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "decide", "value": {"pushes@github.com": "deny"}})
    assert status == 200, out


def test_a_default_decision_for_the_url_guard_asks_an_older_host_to_be_updated(logged_in):
    """Review 3 of the test actions: the URL guard's decisions came with 0.2.76 (URL_GUARD_SINCE). A host that names an older
    version is told to update - for the default decide that names one of them, and for approvals kinds - and not sent them
    (the older launcher would answer "no decision"); the three older kinds still go (0.2.54), and 0.2.76 takes them all."""
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"}), "ct2": hosts.check("ct2", {"ssh": "root@192.0.2.11"})})
    hosts.save_statuses({"ct1": {"version": "0.2.75", "ssh": "root@192.0.2.10", "port": 22, "checked": 1},
                         "ct2": {"version": "0.2.76", "ssh": "root@192.0.2.11", "port": 22, "checked": 1}})
    assert w.URL_GUARD_SINCE == (0, 2, 76)
    logged_in.runner.answers[("defaults", "show")] = (0, json.dumps({"values": {}}), "")
    for value in ({"relays": "ask"}, {"sqli@app.example.org": "allow"}, {"pushes": "ask", "proxy-requests": "deny"},
                  {"test-actions": "none"}, {"exfil": "ask"}):
        status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "decide", "value": value})
        assert status == 409 and out["code"] == "host-too-old", (value, out)
        assert out["params"]["version"] == "0.2.75" and "does not know" in out["error"] and "page Hosts" not in out["error"]
    assert not [call for call in logged_in.runner.calls if call[1][:2] == ["defaults", "set"]], "nothing was sent"
    assert logged_in("POST", "/api/hosts/ct1/defaults", {"key": "decide", "value": {"pushes": "deny"}})[0] == 200
    assert logged_in("POST", "/api/hosts/ct2/defaults", {"key": "decide", "value": {"relays": "ask"}})[0] == 200
    assert logged_in("POST", "/api/hosts/local/defaults", {"key": "decide", "value": {"relays": "ask"}})[0] == 200
    # the live command the app and a script run: told the same way
    for args in (["approvals", "kinds", "web", "relays@r.example.org=allow"], ["approvals", "kinds", "web", "--keep",
                                                                              "xss=report"],
                 ["approvals", "kinds", "web", "test-actions=all"]):
        refused = w.newer_needed("ct1", args)
        assert refused is not None and refused.code == "host-too-old", args
        assert w.newer_needed("ct2", args) is None
    assert w.newer_needed("ct1", ["approvals", "kinds", "web", "pushes=allow"]) is None  # (0.2.54 knows pushes)


QUESTIONS_DRIVER = FAKE_DOM + r"""
const rows = () => body.all().filter(n => n.attributes["data-id"]);
const key = (r) => `${r.attributes["data-host"]} ${r.attributes["data-id"]}`;
const row = (k) => rows().find(r => key(r) === k);
const cell = (r, cls) => r.all().find(n => (n.className || "").split(" ").includes(cls));
const asks = () => toasts().filter(t => t.includes("sandbox-ai asks"));
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "logs"; state.host = "local";', context);
  const q = (host, id, question, extra) => Object.assign({ host, id, run: "r1", sandbox: "web", kind: "connect", question,
    seconds_left: 45, max_scope: "always" }, extra || {});
  let open = [q("local", "1-1", "connect to a.org:443"), q("ct1", "2-1", "connect to b.org:443")], errors = {}, age = {};
  let held = null;  // a poll fetched before an answer, arriving after it
  answer = (method, path, sent) => {
    if (method === "GET" && path === "/api/approvals") return held ? held : { questions: open, errors, age };
    if (method === "GET") return {};
    open = open.filter(x => path !== `/api/hosts/${x.host}/approvals/${x.id}`);
    return { output: "done" };
  };
  // W1: two questions in one poll elsewhere: one toast for both; one answered or gone leaves it for the other
  await vm.runInContext("poll()", context); await settle();
  result.together = asks();
  open = open.filter(x => x.id !== "2-1");
  await vm.runInContext("poll()", context); await settle();
  result.oneLeft = asks();
  open = [];
  await vm.runInContext("poll()", context); await settle();
  result.noneLeft = asks();
  // a closed toast stays closed for its questions
  open = [q("local", "3-1", "connect to c.org:443")];
  await vm.runInContext("poll()", context); await settle();
  document.getElementById("toasts").children[0].all().find(n => n.tagName === "button" && n.getAttribute("aria-label") === "Close").fire("click");
  await vm.runInContext("poll()", context); await settle();
  result.closedStays = asks();
  // the approvals page: countdowns from when each host's list was read; no deadline; what cannot be allowed
  vm.runInContext('state.page = "approvals";', context);
  open = [q("local", "4-1", "connect to d.org:443", { seconds_left: 30 }), q("ct1", "4-2", "connect to e.org:443", { seconds_left: 30 }),
    q("ct1", "4-3", "open the page", { kind: "browser", url: "https://bank.example@evil.example/x", url_host: "evil.example", seconds_left: null, timeout: null, max_scope: "once" }),
    q("ct1", "4-4", "look up f.org", { kind: "dns", max_scope: null, allow_refused: "a lookup is allowed for the run or not at all" }),
    q("ct1", "4-5", "open the docs", { kind: "browser", url: "https://docs.example.org/a@b", url_host: "docs.example.org", url_truncated: true, seconds_left: null, max_scope: "run" })];
  age = { local: 0.5, ct1: 12 };
  await vm.runInContext("pages.approvals(__main)", context); await settle();
  result.countdowns = rows().map(r => [key(r), cell(r, "countdown").textContent]);
  const userinfo = row("ct1 4-3"), refused = row("ct1 4-4"), docs = row("ct1 4-5");
  result.userinfo = [userinfo.all().some(n => n.tagName === "a"), userinfo.all().filter(n => n.tagName === "button").map(b => b.textContent), userinfo.textContent.includes("opens evil.example")];
  result.refused = [refused.all().filter(n => n.tagName === "button").map(b => b.textContent), refused.all().some(n => n.tagName === "select"), refused.textContent.includes("cannot be allowed: a lookup is allowed for the run or not at all")];
  result.refusedOff = refused.all().filter(n => n.tagName === "button" && n.attributes["data-scope"]).map(b => "disabled" in b.attributes && (b.attributes.title || "").includes("a lookup is allowed for the run or not at all"));
  const link = docs.all().find(n => n.tagName === "a");
  result.docs = [link && link.getAttribute("href"), docs.textContent.includes("the URL was cut"), docs.textContent.includes("opens docs.example.org")];
  // spoken at 20 and 10 seconds, once each
  const spoken = [];
  for (let i = 0; i < 25; i++) { vm.runInContext("__now += 1000; tickApprovals();", context); if (live.textContent && !spoken.includes(live.textContent)) spoken.push(live.textContent); }
  result.spoken = spoken;
  // keys in a focused row: a allows at once (no question first, user 2026-11-17), d denies (for the run)
  const local = row("local 4-1"), other = row("ct1 4-2");
  result.focusable = local.getAttribute("tabindex");
  other.fire("keydown", { key: "a" }); await settle();
  result.keyAsk = Boolean(other.all().find(n => n.className === "confirm"));
  result.keyAllowed = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  const posted = calls.filter(c => c.method === "POST").length;
  // W10: the answer is given; a poll fetched before it arrives after: its row does not come back
  const before = { questions: open.slice(), errors: {}, age: {} };
  local.fire("keydown", { key: "d" }); await settle();
  result.denied = calls.filter(c => c.method === "POST").slice(posted).map(c => [c.path, JSON.parse(c.body)]);
  held = before;
  await vm.runInContext("poll()", context); await settle();
  result.afterStalePoll = [rows().map(key).includes("local 4-1"), vm.runInContext("state.approvals", context)];
  held = null;
  await vm.runInContext("poll()", context); await settle();
  result.answeredKept = vm.runInContext('state.answered.has("local 4-1")', context);  // that list is older than the answer
  age = {};
  await vm.runInContext("poll()", context); await settle();
  result.answeredForgotten = !vm.runInContext('state.answered.has("local 4-1")', context);
  // W5: the session's end, two minutes before; Stay logged in is a request of the user's
  sessionLeft = 100;
  await vm.runInContext('api("GET", "/api/hosts/local/doctor", undefined, { background: true })', context);
  const banner = document.getElementById("session-banner");
  result.banner = banner && banner.textContent;
  calls.length = 0;
  sessionLeft = 1800;
  button(banner, "Stay logged in").fire("click"); await settle();
  result.stay = [calls.map(c => [c.method, c.path, c.headers["X-Background"] || null]), Boolean(document.getElementById("session-banner"))];
  // a 401: the login says the session ended, and what was open where
  vm.runInContext('state.questions = [{ host: "local", id: "9-1" }, { host: "ct1", id: "9-2" }, { host: "ct1", id: "9-3" }];', context);
  answer = () => ({ __status: 401 });
  await vm.runInContext('api("GET", "/api/hosts/local/doctor").catch(() => {})', context); await settle();
  result.login = [vm.runInContext("state.me", context), app.textContent];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_questions_toasts_countdowns_keys_and_the_sessions_end(tmp_path):
    """W1: one toast for the questions that came, drawn anew from what is still open (an answer to one leaves it for
    the other), closed for good by the user; countdowns from when each host's list was read (age), none without a
    deadline; a URL with a user part is no link and gets no Allow; max_scope null: no Allow, no scope, why; spoken at
    20 and 10 s; a and d in a focused row, at once; W10: an answered question never comes back from an older poll; W5: the
    banner before the session ends, Stay logged in, and the login that says what was open."""
    result = run_driver(tmp_path, QUESTIONS_DRIVER, "questions")
    assert len(result["together"]) == 1 and "and 1 more" in result["together"][0]
    assert len(result["oneLeft"]) == 1 and "on local" in result["oneLeft"][0] and "more" not in result["oneLeft"][0]
    assert result["noneLeft"] == [] and result["closedStays"] == []
    assert result["countdowns"] == [["local 4-1", "30 s"], ["ct1 4-2", "18 s"], ["ct1 4-3", "no time limit"],
                                    ["ct1 4-4", "33 s"], ["ct1 4-5", "no time limit"]], "a slow host's age is taken off"
    assert result["userinfo"] == [False, ["Deny for this run", "Deny once"], True], "a user part makes no link, the real host is named"
    assert result["refused"][0] == ["Allow once", "Allow for this run", "Allow always",
                                    "Deny for this run", "Deny once"] and result["refused"][1] is False
    assert result["refused"][2] and result["refusedOff"] == [True, True, True], "no allow: each off, saying why"
    assert result["docs"] == ["https://docs.example.org/a@b", True, True], "an @ in the path is fine"
    assert any("20 seconds left: connect to d.org:443 (web on local)" in s for s in result["spoken"])
    assert any("10 seconds left" in s for s in result["spoken"]) and len([s for s in result["spoken"] if "seconds left" in s]) <= 8
    assert result["focusable"] == "0" and not result["keyAsk"]
    assert bare(result["keyAllowed"]) == [["/api/hosts/ct1/approvals/4-2", {"decision": "allow", "scope": "once"}]]
    assert bare(result["denied"]) == [["/api/hosts/local/approvals/4-1", {"decision": "deny", "scope": "run"}]]
    assert result["afterStalePoll"] == [False, 3], "an older poll does not bring the answered question back"
    assert result["answeredKept"] is True and result["answeredForgotten"] is True, "forgotten once a newer list lacks it"
    assert result["banner"] and "Session ends in 1:40" in result["banner"] and "Stay logged in" in result["banner"]
    assert result["stay"] == [[["GET", "/api/me", None]], False], "a real request: the session is used, the banner goes"
    me, login = result["login"]
    assert me is None and "The session ended" in login
    assert "When it ended, 3 questions were open: 1 on local, 2 on ct1." in login


ARGUMENTS_DRIVER = FAKE_DOM + r"""
const rows = () => body.all().filter(n => n.attributes["data-id"]);
const row = (k) => rows().find(r => `${r.attributes["data-host"]} ${r.attributes["data-id"]}` === k);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local";', context);
  const q = (id, extra) => Object.assign({ host: "ct1", id, run: "r1", sandbox: "web", kind: "mcp", seconds_left: 45,
    question: "call the MCP tool post of bsky with ...", max_scope: "run" }, extra);
  const open = [q("1-1", { details: '{\n  "text": "<b>ENDE</b>"\n}', details_whole: false }),
    q("1-2", { details: '{"t": 1}', details_whole: true }), q("1-3", {})];
  answer = (method, path) => (method === "GET" && path === "/api/approvals" ? { questions: open, errors: {}, age: {} } : {});
  await vm.runInContext("pages.approvals(__main)", context); await settle();
  const details = (k) => row(k).all().find(n => n.tagName === "details");
  const pre = (k) => details(k).all().find(n => n.tagName === "pre");
  result.long = [details("ct1 1-1").attributes.open, pre("ct1 1-1").textContent, pre("ct1 1-1").children.map(c => c.tagName),
    details("ct1 1-1").all().find(n => n.tagName === "summary").textContent, pre("ct1 1-1").getAttribute("tabindex")];
  result.short = [details("ct1 1-2").attributes.open === undefined, pre("ct1 1-2").textContent];
  result.none = details("ct1 1-3") === undefined;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_tool_calls_arguments_in_full_are_in_its_row(tmp_path):
    """A tool call's arguments in full (approvals list --json "details") in a details element of its row: as text
    (markup in them stays text), scrollable and focusable, open by itself where the question's line shortens them."""
    result = run_driver(tmp_path, ARGUMENTS_DRIVER, "arguments")
    assert result["long"] == ["", '{\n  "text": "<b>ENDE</b>"\n}', ["#text"], "The call's arguments in full", "0"]
    assert result["short"] == [True, '{"t": 1}'] and result["none"] is True


EXPERIMENTAL_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "presets"; state.host = "local";', context);
  const list = [{ id: "coding-goose", title: "Coding with Goose", origin: "built-in",
                  experimental: { names: ["goose"] } },
                { id: "coding-claude", title: "Coding with Claude Code", origin: "built-in" }];
  answer = (method, path) => (method === "GET" && path.endsWith("/presets") ? list : method === "GET" && path.endsWith("/preset-dirs") ? { dirs: [] } : {});
  await vm.runInContext("pages.presets(__main)", context); await settle();
  const rows = body.all().filter(n => n.tagName === "tr");
  const row = (id) => rows.find(r => r.all().some(n => n.tagName === "td" && n.textContent === id));
  const badge = (id) => row(id) && row(id).all().find(n => n.tagName === "span" && String(n.className).includes("experimental"));
  result.listed = [!!row("coding-goose"), !!row("coding-claude")];
  result.marked = [badge("coding-goose") || null, badge("coding-claude") || null].map(n => n && n.textContent);
  result.texts = [row("coding-goose") && row("coding-goose").textContent, row("coding-claude") && row("coding-claude").textContent];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_presets_are_listed_without_a_not_live_tested_badge(tmp_path):
    """The user, 2026-11-22: no "not live-tested yet" badge any more. Every preset is listed by its title alone - also
    one an older sandbox-ai on another host still lists with "experimental" (presets list --json)."""
    result = run_driver(tmp_path, EXPERIMENTAL_DRIVER, "experimental")
    assert result["listed"] == [True, True] and result["marked"] == [None, None]
    assert not any("live-tested" in text.lower() for text in result["texts"]), result["texts"]
    assert "Coding with Goose" in result["texts"][0]


PAGE_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  // the free-form options of a new start, split as a shell does
  const split = (text) => { try { return vm.runInContext(`shellWords(${JSON.stringify(text)})`, context); } catch (e) { return `error: ${e.message}`; } };
  result.words = [split("--mode high\n-m sonnet\n--allow-pypi"), split("--preset-value repo='my repo' -m \"opus 4\""),
    split("a\\ b c\\\nd 'it''s' \"x\\\"y\""), split("--name 'open"), split("  \n ")];
  result.sizes = vm.runInContext("[exactSize(8 * 2 ** 30), exactSize(512 * 2 ** 20), exactSize(1000), readableSize(7.5 * 2 ** 30)]", context);
  // one rule for confirmations: asked in place, Cancel puts back what was there, nothing sent before Yes
  answer = (method, path) => (method === "GET" ? [] : { output: "done" });
  const cellNode = new Node("td"); body.append(cellNode);
  const original = new Node("button"); original.append("Delete"); cellNode.append(original);
  context.__cell = cellNode;
  vm.runInContext('confirmIn(__cell, "Delete web on ct1?", "Yes, delete it", () => api("POST", "/api/x", { confirm: true }))', context);
  result.asking = [cellNode.textContent, globalThis.focused && globalThis.focused.textContent];
  cellNode.all().find(n => n.tagName === "button" && n.textContent === "Cancel").fire("click");
  result.cancelled = [cellNode.children[0] === original, calls.length];
  vm.runInContext('confirmIn(__cell, "Delete web on ct1?", "Yes, delete it", () => api("POST", "/api/x", { confirm: true }))', context);
  cellNode.all().find(n => n.tagName === "button" && n.textContent === "Yes, delete it").fire("click"); await settle();
  result.yes = [calls.map(c => [c.method, c.path, c.body]), cellNode.children[0] === original];
  // the starts page: rows by name; an unchanged one stays (with a Stop being asked), MCP rows have no Pause,
  // Network or Resources, Stop names the host and the HOME
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "starts"; state.host = "ct1";', context);
  let starts = [{ name: "web", agent: "claude", kind: "session", state: "running", keep: true, home: "kept", directory: "/d", attachable: true },
    { name: "mcp-files", kind: "mcp", state: "running", serves: [] },
    { name: "old", agent: "codex", kind: "session", state: "stopped", keep: true, home: "kept", directory: "/e" }];
  answer = (method, path) => (path.endsWith("/starts") ? starts : path.endsWith("/presets") ? [] : { output: "ok" });
  await vm.runInContext("pages.starts(__main)", context);
  const rowOf = (name) => body.all().find(n => n.attributes["data-name"] === name);
  const buttons = (r) => r.all().filter(n => n.tagName === "button").map(b => b.textContent);
  result.buttons = ["web", "mcp-files", "old"].map(n => buttons(rowOf(n)));
  const web = rowOf("web");
  web.all().find(n => n.tagName === "button" && n.textContent === "Stop").fire("click");
  result.stopAsk = web.all().find(n => n.className === "confirm").textContent;
  calls.length = 0;
  starts = starts.map(s => (s.name === "old" ? Object.assign({}, s, { state: "running" }) : s)).concat([{ name: "new", agent: "opencode", kind: "session", state: "running", keep: false, home: "discarded", directory: "/f" }]);
  await vm.runInContext("refreshStarts(__main)", context); await settle();
  result.refreshed = [rowOf("web") === web, Boolean(web.all().find(n => n.textContent === "Yes, stop it")), body.all().filter(n => n.attributes["data-name"]).map(n => n.attributes["data-name"]),
    calls.map(c => [c.path, c.headers["X-Background"] || null])];
  rowOf("new").all().find(n => n.tagName === "button" && n.textContent === "Stop").fire("click");
  result.stopAskDiscarded = rowOf("new").all().find(n => n.className === "confirm").textContent;
  web.all().find(n => n.textContent === "Yes, stop it").fire("click"); await settle();
  result.stopPost = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


KITS_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "kits"; state.host = "ct1";', context);
  const kits = { kits_dir: "/h/kits", kits: [{ name: "default", kind: "default", agents: { claude: { plugins: ["sandcastle@sandbox-ai"], disabled: ["egm@sandbox-ai"], skills: [] } } },
    { name: "team", kind: "user", agents: { claude: { plugins: ["lint@acme"], skills: [] } } }] };
  const state = (kit, enabled) => ({ kit, kind: kit === "default" ? "default" : "user", enabled });
  const markets = { version: 1, store: "/s", errors: [{ kit: "broken", agent: "claude", error: "bad file" }],
    kits: [{ name: "default", kind: "default", editable: true, agents: ["claude"] }, { name: "egm", kind: "builtin", editable: false, agents: ["claude"] },
      { name: "team", kind: "user", editable: true, agents: ["claude", "opencode"] }],
    agents: { claude: { marketplaces: true, kits: true, config: "/h/.claude", about: null, notes: ["/h/.claude/settings.json: not valid JSON; left out"] },
      codex: { marketplaces: true, kits: false, config: "/h/.codex/config.toml", about: "x", notes: [] },
      opencode: { marketplaces: false, kits: true, config: null, about: "y", notes: [], modules: ["/h/.config/opencode/plugin/g.js"],
        plugins: [{ name: "oc-foo", id: "oc-foo", importable: true, kits: [], agent: { configured: true } }] } },
    marketplaces: [
      { name: "acme", agent: "claude", builtin: false, origins: ["kit", "claude"], description: "Acme plugins", source_value: "acme/plugins", importable: true, problem: null, import: null,
        kits: [{ kit: "team", kind: "user", source: "acme/plugins" }], store: { fetched: false }, agent_config: { known: true, settings: false, fetched: true }, listed_from: "claude",
        plugins: [{ name: "lint", id: "lint@acme", listed: true, description: "Lints", kits: [state("team", true)], store: { installed: false }, agent: { installed: true, enabled: true } },
          { name: "fmt", id: "fmt@acme", listed: true, description: "Formats", kits: [state("team", false)], store: { installed: true, version: "2" }, agent: {} },
          { name: "new", id: "new@acme", listed: true, description: "New", kits: [], store: { installed: false }, agent: {} }] },
      { name: "team-mk", agent: "claude", builtin: false, origins: ["claude"], description: null, source_value: "https://git.example.org/t.git", importable: true, problem: null, import: null,
        kits: [], store: { fetched: false }, agent_config: { known: false, settings: true, fetched: false }, listed_from: null,
        plugins: [{ name: "x", id: "x@team-mk", listed: false, description: "", kits: [state("default", true)], store: { installed: false }, agent: { enabled: true } }] },
      { name: "localdir", agent: "claude", builtin: false, origins: ["claude"], source_value: null, importable: false, problem: "it is a folder", import: null, kits: [], store: { fetched: false }, agent_config: { known: true }, listed_from: null, plugins: [] },
      { name: "cx", agent: "codex", builtin: false, origins: ["codex"], source_value: "https://github.com/a/cx.git", importable: true, problem: null,
        import: { name: "cx-claude", source: {}, source_value: "a/cx" }, kits: [], store: null, agent_config: { known: true }, listed_from: "codex",
        plugins: [{ name: "tool", id: "tool@cx", listed: true, description: "A tool", kits: [], store: null, agent: { installed: true, enabled: true } }] }] };
  let older = false;
  answer = (method, path) => {
    if (method === "GET" && path === "/api/hosts/ct1/kits") return kits;
    if (method === "GET" && path === "/api/hosts/ct1/marketplaces") return older ? { __status: 409, __error: "sandbox-ai 0.1.77 on ct1 does not know plugins marketplaces: update it on the page Hosts", __code: "host-too-old", __params: { host: "ct1", version: "0.1.77", what: "plugins marketplaces" } } : markets;
    if (method === "GET") return {};
    return { output: "kit changed" };
  };
  const section = () => body.all().find(n => n.id === "kit-marketplaces");
  const rowOf = (text) => section().all().find(n => n.tagName === "tr" && n.children[1] && n.children[1].textContent.startsWith(text));
  const buttons = (r) => r.all().filter(n => n.tagName === "button").map(b => b.textContent);
  const posts = () => calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  const yes = async () => { const b = section().all().find(n => n.tagName === "button" && /^Yes, /.test(n.textContent)); b.fire("click"); await settle(); };
  await vm.runInContext("pages.kits(__main)", context); await settle();
  result.kitChoice = section().all().find(n => n.id === "market-kit").children.map(o => [o.value, o.textContent]);
  result.markets = ["acme", "team-mk", "localdir", "cx"].map(n => buttons(rowOf(n)));
  result.localdir = rowOf("localdir").textContent;
  result.notes = section().all().filter(n => n.tagName === "li").map(n => n.textContent);
  result.offInTable = body.all().some(n => n.textContent === " (off)");
  // the plugins of acme, for the kit team (chosen: a kit of yours first)
  button(rowOf("acme"), "Plugins").fire("click"); await settle();
  const pluginRow = (id) => section().all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent.startsWith(id));
  result.acme = ["lint", "fmt", "new"].map(id => [buttons(pluginRow(id)), pluginRow(id).children[2].textContent]);
  calls.length = 0;
  button(pluginRow("new"), "Add to the kit").fire("click");
  result.askedAdd = section().all().find(n => n.className === "confirm").textContent;
  result.beforeYes = posts().length;
  await yes();
  button(pluginRow("lint"), "Disable").fire("click"); await yes();
  button(pluginRow("fmt"), "Enable").fire("click"); await yes();
  button(pluginRow("fmt"), "Remove").fire("click"); await yes();
  button(rowOf("acme"), "Remove from the kit").fire("click"); await yes();
  button(rowOf("cx"), "Import for Claude").fire("click"); await yes();
  button(rowOf("team-mk"), "Add to the kit").fire("click"); await yes();
  // a plugin of a marketplace the kit does not declare: added with its source; one the default kit enables: off here
  button(rowOf("team-mk"), "Plugins").fire("click"); await settle();
  result.teamMk = buttons(pluginRow("x"));
  button(pluginRow("x"), "Add to the kit").fire("click"); await yes();
  button(pluginRow("x"), "Disable").fire("click"); await yes();
  // OpenCode's npm plugin
  const ocRow = section().all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === "oc-foo");
  button(ocRow, "Add to the kit").fire("click"); await yes();
  // the default kit chosen
  const choice = section().all().find(n => n.id === "market-kit");
  choice.value = "default"; choice.fire("change"); await settle();
  button(rowOf("acme"), "Add to the kit").fire("click"); await yes();
  result.posts = posts();
  // an older host: the section says to update it, the rest of the page is there
  older = true;
  await vm.runInContext("pages.kits(__main)", context); await settle();
  result.older = [section().textContent.includes("update it on the page Hosts"), body.all().some(n => n.tagName === "h2" && n.textContent === "New kit")];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_kits_page_is_a_marketplace_browser(tmp_path):
    """The Kits page's marketplace browser (app.js in node): every marketplace with what can be done with it for the
    kit chosen (yours first, or the default kit), a marketplace picked shows its plugins with their state; adding,
    enabling, disabling, removing and importing ask first, naming the kit and the host, and send the kit commands of
    that host; a plugin of a marketplace the kit does not declare goes with its source; an older host's refusal
    stays in that section."""
    result = run_driver(tmp_path, KITS_DRIVER, "kits")
    assert result["kitChoice"] == [["default", "the default kit (every sandbox)"], ["team", "team"]]
    assert result["markets"] == [["Plugins", "Remove from the kit"],
                                 ["Plugins", "Add to the kit", "Import with Claude's plugins"], ["Plugins"],
                                 ["Plugins", "Import for Claude"]]
    assert "not for a kit: it is a folder" in result["localdir"]
    assert any("settings.json: not valid JSON" in n for n in result["notes"])
    assert any("broken (claude): bad file" in n for n in result["notes"]) and result["offInTable"]
    assert result["acme"] == [[["Disable", "Remove"], "on in team · the agent has it installed · the agent enables it"],
                              [["Enable", "Remove"], "off in team · installed (2)"], [["Add to the kit"], "in no kit"]]
    assert "Add new@acme to the kit team on ct1?" in result["askedAdd"] and result["beforeYes"] == 0
    assert result["teamMk"] == ["Add to the kit", "Disable"]
    k = "/api/hosts/ct1/kits/"
    assert result["posts"] == [
        [k + "team/add-plugin", {"plugin": "new@acme", "agent": "claude", "confirm": True}],
        [k + "team/disable-plugin", {"plugin": "lint@acme", "agent": "claude", "confirm": True}],
        [k + "team/enable-plugin", {"plugin": "fmt@acme", "agent": "claude", "confirm": True}],
        [k + "team/remove-plugin", {"plugin": "fmt@acme", "agent": "claude", "confirm": True}],
        [k + "team/remove-marketplace", {"marketplace": "acme", "with_plugins": True, "confirm": True}],
        [k + "team/import-marketplace", {"marketplace": "cx", "from": "codex", "confirm": True}],
        [k + "team/add-marketplace", {"marketplace": "team-mk", "source": "https://git.example.org/t.git", "confirm": True}],
        [k + "team/add-plugin", {"plugin": "x@team-mk", "agent": "claude", "source": "https://git.example.org/t.git",
                                 "confirm": True}],
        [k + "team/disable-plugin", {"plugin": "x@team-mk", "agent": "claude", "confirm": True}],
        [k + "team/add-plugin", {"plugin": "oc-foo", "agent": "opencode", "confirm": True}],
        [k + "default/add-marketplace", {"marketplace": "acme", "source": "acme/plugins", "confirm": True}]]
    assert result["older"] == [True, True]


MCP_ADD_DRIVER = FAKE_DOM + r"""
const byId = (id) => document.getElementById(id);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "mcp"; state.host = "ct1";', context);
  const catalog = { problems: [], entries: [
    { entry: "mcp:telegram", prefix: "mcp", name: "telegram", network: "full", title: "Telegram", published: true, signature: "good", catalog: "sandbox-ai-mcp",
      env: [{ name: "TELEGRAM_BOT_TOKEN", description: "the bot's token", secret: true, required: true },
            { name: "TELEGRAM_ALLOWED_CHATS", description: "chat ids, comma-separated", secret: false, required: false }] },
    { entry: "hub:binwalk", prefix: "hub", name: "binwalk", network: "none", title: "binwalk", published: true, signature: "good", catalog: "axross-mcp-hub", env: [] }] };
  answer = (method, path) => (method === "GET" ? [] : path.endsWith("/mcp-catalog") ? catalog : { output: "added" });
  await vm.runInContext("pages.mcp(__main)", context); await settle();
  result.help = byId("mcp-env-help").textContent;
  button(main, "Show the catalog").fire("click"); await settle();
  const rowOf = (entry) => main.all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === entry);
  button(rowOf("mcp:telegram"), "Add…").fire("click"); await settle();
  result.entry = byId("mcp-entry").value;
  result.prefilled = byId("mcp-env").value;
  result.variables = byId("mcp-env-help").all().filter(n => n.tagName === "li").map(n => n.textContent);
  // another entry: its own variables (none), what was filled in for the last one cleared
  byId("mcp-env").value = "TELEGRAM_BOT_TOKEN@typed";
  button(rowOf("hub:binwalk"), "Add…").fire("click"); await settle();
  result.other = [byId("mcp-env").value, byId("mcp-env-help").all().filter(n => n.tagName === "li").length];
  button(rowOf("mcp:telegram"), "Add…").fire("click"); await settle();
  byId("mcp-env").value = "TELEGRAM_BOT_TOKEN@my_bot\n  TELEGRAM_ALLOWED_CHATS=1, 2  \n\n";
  for (const id of ["mcp-as", "mcp-memory", "mcp-pids", "mcp-catalogs", "mcp-add-vpn", "mcp-mounts"]) byId(id).value = "";
  calls.length = 0;
  button(main, "Add the server").fire("click"); await settle();
  result.sent = calls.filter(c => c.method === "POST").map(c => JSON.parse(c.body).env);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
function __main_of() { return main; }
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_mcp_add_form_takes_values_and_secrets_and_shows_the_catalogs_variables(tmp_path):
    """The MCP page's add form (app.js in node): Add… on a catalog entry shows the variables its catalog declares,
    each with its description, whether it is required and whether it is a secret, and fills in the required ones by
    name; the variables go one per line - NAME, NAME=VALUE (a value with spaces too), NAME@SECRET - as `mcp add
    --env` takes them."""
    result = run_driver(tmp_path, MCP_ADD_DRIVER, "mcp-add")
    assert "NAME=VALUE" in result["help"] and "NAME@SECRET" in result["help"]
    assert result["entry"] == "mcp:telegram" and result["prefilled"] == "TELEGRAM_BOT_TOKEN"
    assert result["variables"] == [
        "TELEGRAM_BOT_TOKEN - the bot's token (required, a secret: NAME or NAME@SECRET, never a value)",
        "TELEGRAM_ALLOWED_CHATS - chat ids, comma-separated (optional, a value with NAME=VALUE)"]
    assert result["sent"] == [["TELEGRAM_BOT_TOKEN@my_bot", "TELEGRAM_ALLOWED_CHATS=1, 2"]]
    assert result["other"] == ["", 0]


GIVE_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1" }]; state.giveTo = { host: "ct1", name: "api" };', context);
  answer = (method, path) => (path === "/api/hosts/ct1/starts" ? [{ name: "web", state: "running", kind: "session" }, { name: "api", state: "running", kind: "run" }, { name: "files", state: "running", kind: "mcp" }] : { output: "given" });
  const giving = vm.runInContext('giveCredentialsCard("ct1")', context);
  main.append(giving.box); await settle();
  const run = document.getElementById("give-run");
  result.runs = [run.children.map(o => o.value !== undefined ? o.value : o.attributes.value), run.value, vm.runInContext("state.giveTo", context)];
  giving.fill("https://git.example.org", "GITEA");
  document.getElementById("give-key-host").value = "API.example.com";
  document.getElementById("give-key-secret").value = "EXAMPLE_KEY";
  button(giving.box, "Give…").fire("click");
  result.ask = giving.box.all().find(n => n.className === "confirm").textContent;
  result.before = calls.filter(c => c.method === "POST").length;
  button(giving.box, "Yes, give it").fire("click"); await settle();
  result.post = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]).pop();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_git_login_and_an_api_key_are_given_to_a_running_sandbox_on_the_logins_page(tmp_path):
    """Proposal D (2026-11-24): Git logins and API keys during a run come from one place, the page Logins (Give to a
    running sandbox); a start's Network card leads there with that start chosen. The same request as before (net
    allow RUN --git-token-* / --api-key), asked first; an MCP server is not offered."""
    result = run_driver(tmp_path, GIVE_DRIVER, "give")
    assert result["runs"] == [["api", "web"], "api", None]  # (running A-Z: session-dropdown-order; R09)
    for part in ("a Git login for https://git.example.org", "the secret EXAMPLE_KEY as the API key EXAMPLE_KEY",
                 "api on ct1", "at once"):
        assert part in result["ask"], (part, result["ask"])
    assert result["before"] == 0
    assert result["post"] == ["/api/hosts/ct1/net/api", {
        "op": "allow", "allow_host": [], "allow_tcp": [], "host_ports": [], "dns": False,
        "git_login": {"url": "https://git.example.org", "kind": "secret", "ref": "GITEA"},
        "api_key": {"host": "api.example.com", "name": "EXAMPLE_KEY", "secret": "EXAMPLE_KEY"}, "confirm": True}]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_splits_options_confirms_in_place_and_keeps_the_starts_table(tmp_path):
    result = run_driver(tmp_path, PAGE_DRIVER, "page")
    assert result["words"] == [["--mode", "high", "-m", "sonnet", "--allow-pypi"],
                               ["--preset-value", "repo=my repo", "-m", "opus 4"],
                               ["a b", "cd", "its", 'x"y'], "error: a single quote is not closed", []]
    assert result["sizes"] == ["8g", "512m", "1000", "7.5g"]
    assert result["asking"] == ["Delete web on ct1?Yes, delete itCancel", "Cancel"], "Cancel has the focus"
    assert result["cancelled"] == [True, 0], "Cancel puts back what was there, nothing is sent"
    assert result["yes"] == [[["POST", "/api/x", '{"confirm":true}']], True]
    assert result["buttons"] == [["Attach", "Shell", "Pause", "Stop", "Network…", "Resources…", "Security mode…",
                                  # (Delete of a running kept session: one Delete, stopped first after one question - R28)
                                  "Pentest Mode", "Login…", "Delete", "Rename…", "Export",
                                  "Duplicate…", "New from…", "Saved options…", "More…", "History", "Parts…", "Logs…",
                                  "Checkpoints…", "Memory…", "Session files…", "Storage…"],
                                 ["Stop", "Attach to…", "History", "Logs…"],
                                 ["Resume", "Delete", "Rename…", "Export", "Duplicate…", "New from…", "Saved options…",
                                  "More…", "History", "Why…", "Logs…", "Checkpoints…", "Memory…", "Session files…",
                                  "Storage…"]], \
        "an MCP server has no Pause, Network, Resources, Rename, New from or Saved options (1a37dff0c); a running " \
        "Claude start has Login… (5ce97eea6: which login it uses, another given)"
    assert "Stop web on ct1?" in result["stopAsk"] and "its HOME is kept" in result["stopAsk"]
    same, asking, names, polled = result["refreshed"]
    assert same and asking, "an unchanged row stays, its Stop still asked"
    assert names == ["web", "mcp-files", "old", "new"] and polled == [["/api/hosts/ct1/starts", "1"]]
    assert "Stop new on ct1?" in result["stopAskDiscarded"] and "not kept" in result["stopAskDiscarded"]
    assert result["stopPost"] == [["/api/hosts/ct1/starts/web/stop", {"confirm": True}]]


STARTS_DRIVER = FAKE_DOM + r"""
const rowOf = (name) => body.all().find(n => n.attributes["data-name"] === name);
const buttonsOf = (r) => r.all().filter(n => n.tagName === "button");
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.page = "settings"; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1" }];', context);
  // W2/W3: the defaults page: one prompt at a time, compared with what the host has now
  let defaults = { values: { mode: "high" }, canary_categories: ["credentials", "home", "workspace"], canary_default: ["credentials", "home"] };
  answer = (method, path, sent) => (method === "GET" && path.endsWith("/defaults") ? defaults : { output: "ok" });
  await vm.runInContext("pages.settings(__main)", context); await settle();
  const mode = document.getElementById("mode"), modeAsk = mode.parent.children[mode.parent.children.indexOf(mode) + 2];
  mode.value = "lax"; mode.fire("change");
  result.first = modeAsk.textContent;
  mode.value = "low"; mode.fire("change");
  result.second = [modeAsk.all().filter(n => n.className === "confirm").length, modeAsk.textContent];
  button(modeAsk, "Cancel").fire("click");
  result.cancelled = [modeAsk.textContent, mode.value, calls.filter(c => c.method === "POST").length, globalThis.focused === mode];
  mode.value = "paranoid"; mode.fire("change"); await settle();
  result.stricter = [modeAsk.textContent, calls.filter(c => c.method === "POST").map(c => JSON.parse(c.body))];
  mode.value = "high"; mode.fire("change"); await settle();
  result.stepDown = modeAsk.textContent.includes("Make high instead of paranoid");
  button(modeAsk, "Yes, lower it").fire("click"); await settle();
  result.lowered = calls.filter(c => c.method === "POST").map(c => JSON.parse(c.body)).pop();
  const telemetry = document.getElementById("telemetry");
  telemetry.value = "strict"; telemetry.fire("change"); await settle();
  telemetry.value = "off"; telemetry.fire("change"); await settle();
  result.telemetryDown = telemetry.parent.textContent.includes("instead of strict");

  // the starts of ct1; a listing that fails leaves the rows as last seen, greyed, their buttons off
  calls.length = 0;
  vm.runInContext('state.page = "starts"; state.startsHost = "ct1";', context);
  let starts = [{ name: "web", agent: "claude", kind: "session", state: "running", keep: true, home: "kept", directory: "/d", attachable: true, run: "claude-1" }];
  let pending = null;
  answer = (method, path) => {
    if (path === "/api/hosts/ct1/starts") return pending ? pending.promise : starts;
    if (path.endsWith("/net/web")) return { https: [], taint: { tainted: true, since: "2026-11-08T10:00:00Z" } };
    if (path.endsWith("/presets")) return [];
    return { output: "ok" };
  };
  await vm.runInContext("pages.starts(__main)", context); await settle();
  result.address = vm.runInContext("addressFor('starts')", context);
  button(rowOf("web"), "Network…").fire("click"); await settle();
  const card = document.getElementById("network-card");
  result.cardOpen = Boolean(card) && !button(card, "Allow…").disabled;
  // W4: Allow widens at once: asked first, naming what
  for (const id of ["net-tcp", "net-ports"]) document.getElementById(id).value = "";
  // D (2026-11-24): a Git login or an API key is given on the page Logins; the card leads there, this start chosen
  result.netNoLogins = ["net-git-url", "net-git-ref", "net-key-host", "net-key-secret"].map(id => document.getElementById(id) === null);
  result.netGiveLink = Boolean(button(card, "Git login or API key…"));
  document.getElementById("net-dns").checked = true;
  document.getElementById("net-hosts").value = "*.example.org";
  button(card, "Allow…").fire("click");
  result.netAsk = card.all().find(n => n.className === "confirm").textContent;
  result.netPostsBefore = calls.filter(c => c.method === "POST").length;
  button(card, "Yes, allow it").fire("click"); await settle();
  result.netPost = calls.filter(c => c.method === "POST").map(c => JSON.parse(c.body)).pop();
  result.untaint = Boolean(button(card, "Untaint…"));
  starts = new Error("ssh: connect to host ct1 port 22: No route to host");
  vm.runInContext("__now += 7000;", context);
  await vm.runInContext("refreshStarts(__main)", context); await settle();
  const web = rowOf("web");
  result.stale = [web.className, buttonsOf(web).every(b => b.disabled), web.textContent.includes("(last seen 7 s ago)"), main.textContent.includes("No route to host")];
  result.cardWhileStale = !button(card, "Allow…").disabled;
  // W10: a refresh asked for while one runs is queued, not dropped
  starts = [{ name: "web", agent: "claude", kind: "session", state: "running", keep: true, home: "kept", directory: "/d", attachable: true, run: "claude-1" }];
  let release; pending = { promise: new Promise(r => { release = r; }) };
  calls.length = 0;
  const first = vm.runInContext("refreshStarts(__main)", context); await settle();
  vm.runInContext("refreshStarts(__main, true)", context); await settle();
  result.whileLoading = calls.filter(c => c.path === "/api/hosts/ct1/starts").length;
  pending = null; release(starts); await first; await settle();
  result.queued = calls.filter(c => c.path === "/api/hosts/ct1/starts").map(c => c.headers["X-Background"] || null);
  result.fresh = [rowOf("web").className, buttonsOf(rowOf("web")).some(b => b.disabled)];
  // W11: the start stopped: its card is switched off, with why
  starts = [Object.assign({}, starts[0], { state: "stopped", attachable: false })];
  await vm.runInContext("refreshStarts(__main, true)", context); await settle();
  result.cardRetired = [button(card, "Allow…").disabled, card.textContent.includes("web on ct1 is stopped now"), !button(card, "Close").disabled];
  starts = [];
  await vm.runInContext("refreshStarts(__main, true)", context); await settle();
  result.gone = rowOf("web") === undefined;

  // every host at once: a host column, the asking badge, a failing host's rows greyed
  vm.runInContext('state.startsHost = "all"; state.questions = [{ host: "ct1", id: "1-1", run: "r9" }];', context);
  let fleet = { starts: [{ host: "local", name: "a", agent: "claude", kind: "session", state: "running" },
    { host: "ct1", name: "b", agent: "codex", kind: "session", state: "running", run: "r9" }], errors: {}, seen: { local: 5, ct1: 5 }, age: { local: 7, ct1: 7 } };
  answer = (method, path) => (path === "/api/starts" ? fleet : path.endsWith("/presets") ? [] : { output: "ok" });
  await vm.runInContext("pages.starts(__main)", context); await settle();
  result.fleet = ["a", "b"].map(n => [rowOf(n).attributes["data-host"], rowOf(n).children[0].textContent]);
  result.badge = [Boolean(rowOf("b").all().find(n => (n.className || "").includes("asking"))), Boolean(rowOf("a").all().find(n => (n.className || "").includes("asking")))];
  result.fleetAddress = vm.runInContext("addressFor('starts')", context);
  // the service's own clock is far off (seen): only the ages it sends count, from when the answer came
  fleet = { starts: [fleet.starts[0]], errors: { ct1: "no answer within 20 seconds" }, seen: { local: 99999999 }, age: { local: 0 } };
  vm.runInContext("__now = 1012000;", context);
  await vm.runInContext("refreshStarts(__main)", context); await settle();
  result.fleetStale = [rowOf("a").className, rowOf("b").className, rowOf("b").textContent.includes("(last seen 12 s ago)")];
  // the first visit: no start, no other host: the checklist
  vm.runInContext('state.hosts = [{ name: "local", kind: "local" }]; state.startsHost = "local"; state.host = "local";', context);
  answer = (method, path) => (path.endsWith("/starts") ? [] : path.endsWith("/doctor") ? [{ status: "fail" }, { status: "warn" }] : path.endsWith("/presets") ? [] : {});
  await vm.runInContext("pages.starts(__main)", context); await settle();
  const checklist = main.all().find(n => (n.className || "").includes("first-run"));
  result.firstRun = checklist ? checklist.textContent : null;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


BRIDGES_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.page = "bridges"; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh" }, { name: "ct2", kind: "ssh" }];', context);
  const bridges = [{ id: "aaaa0005", host: null, state: "active", a: "ct1:x", b: "ct2:y", a_to_b: "message", b_to_a: "-", relay: true, pentest: true },
    { id: "bbbb0002", host: "ct1", state: "suspended", a: "ct1:p", b: "ct1:q", a_to_b: "watch", b_to_a: "message" }];
  const fleet = { starts: [{ host: "local", name: "alpha", agent: "claude", kind: "session", state: "running" },
    { host: "ct1", name: "web", agent: "codex", kind: "session", state: "running" },
    { host: "ct2", name: "docs", agent: "claude", kind: "session", state: "running" },
    { host: "ct2", name: "sleepy", agent: "claude", kind: "session", state: "paused" },
    { host: "ct2", name: "fetch", kind: "mcp", state: "running" },
    { host: "ct1", name: "helper", agent: "codex", kind: "run", state: "running", helper_of: "web" }], errors: {} };
  answer = (method, path, sent) => {
    if (method === "GET" && path === "/api/hosts/local/bridges") return bridges;
    if (method === "GET" && path === "/api/starts") return fleet;
    if (method === "POST" && path === "/api/hosts/local/bridges") {
      const body = JSON.parse(sent);
      return body.dry_run ? { id: null, state: "planned", warnings: ["data can flow from ct1:web (more restricted) to ct2:docs"], notes: ["both sessions run on other hosts: relayed"] }
        : { id: "cccc0003", state: "active", relay: true, notes: [] };
    }
    if (method === "GET" && path.startsWith("/api/hosts/local/bridges/")) return { id: "bbbb0002", state: "suspended" };
    return { output: "ok" };
  };
  await vm.runInContext("pages.bridges(__main)", context); await settle();
  const rows = main.all().filter(n => n.tagName === "tr" && n.children.length && n.children[0].tagName === "td");
  result.rows = rows.map(r => r.children.slice(0, 5).map(c => c.textContent));
  result.resumeOffered = rows.map(r => Boolean(button(r, "Resume")));
  const a = document.getElementById("bridge-a"), b = document.getElementById("bridge-b");
  result.sessions = a.children.map(o => o.value);
  a.value = "ct1:web"; b.value = "ct2:docs"; a.fire("change");
  result.note = main.all().find(n => n.tagName === "p" && n.textContent.includes("each host runs its half")) ? true : false;
  document.getElementById("bridge-message").checked = true;
  document.getElementById("bridge-read").value = "src\n\ndocs";
  const create = button(main, "Check and create…");
  create.fire("click"); await settle();
  result.posts = calls.filter(c => c.method === "POST").map(c => JSON.parse(c.body));
  result.warned = main.textContent.includes("⚠ data can flow from ct1:web");
  button(main, "Yes, create it").fire("click"); await settle();
  result.posts2 = calls.filter(c => c.method === "POST").map(c => JSON.parse(c.body));
  result.toast = toasts().join("|");
  // revoke and resume of a host's bridge: asked first, then sent to where it is (HOST:ID)
  calls.length = 0;
  await vm.runInContext("pages.bridges(__main)", context); await settle();
  const second = main.all().filter(n => n.tagName === "tr" && n.children.length && n.children[0].tagName === "td")[1];
  button(second, "Resume").fire("click"); await settle();
  result.resumeAsk = second.textContent.includes("Resume bridge ct1:bbbb0002 between ct1:p and ct1:q?");
  result.beforeYes = calls.filter(c => c.method === "POST").length;
  button(second, "Yes, resume it").fire("click"); await settle();
  button(second, "Revoke").fire("click"); await settle();
  button(second, "Yes, revoke it").fire("click"); await settle();
  result.acted = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_bridges_page_lists_makes_resumes_and_revokes_bridges_of_every_host(tmp_path):
    result = run_driver(tmp_path, BRIDGES_DRIVER, "bridges")
    # (both sessions in Pentest Mode - bridge list's "pentest" - is one short mark: 0.2.91, review P4 E3)
    assert result["rows"] == [["aaaa0005", "ct1:x → ct2:y", "message", "-", "active · Pentest Mode"],
                              ["ct1:bbbb0002", "ct1:p ⇄ ct1:q", "watch", "message", "suspended"]]
    assert result["resumeOffered"] == [False, True], "Resume only for a suspended bridge"
    assert result["sessions"] == ["alpha", "ct1:web", "ct2:docs"], \
        "running agent sessions only, this machine's first, a host's as HOST:NAME (no MCP server, helper, paused one)"
    assert result["note"], "two sessions of two other hosts: relayed through this machine, said"
    dry = {"a": "ct1:web", "b": "ct2:docs", "allow": ["message", "files:ro:src", "files:ro:docs"], "both": False,
           "until": "", "ask": "first", "observer_actions": None, "dry_run": True}
    assert result["posts"] == [dry], "the dry run first, nothing made"
    assert result["warned"]
    made = {**dry, "confirm": True}
    del made["dry_run"]
    assert result["posts2"] == [dry, made] and "Bridge cccc0003 is active" in result["toast"]
    assert result["resumeAsk"] and result["beforeYes"] == 0
    assert result["acted"] == [["/api/hosts/local/bridges/ct1%3Abbbb0002/resume", {"confirm": True}],
                               ["/api/hosts/local/bridges/ct1%3Abbbb0002/revoke", {"confirm": True}]]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_prompts_stale_rows_queued_refreshes_retired_cards_and_the_fleet(tmp_path):
    result = run_driver(tmp_path, STARTS_DRIVER, "starts")
    # W2: never a prompt on top of a prompt; Cancel puts back what was there, the focus back on the control
    assert "Make lax instead of high" in result["first"]
    count, second = result["second"]
    assert count == 1 and "Make low instead of high" in second and "lax" not in second.split("instead")[0]
    assert result["cancelled"] == ["", "high", 0, True]
    # W3: a step up is saved at once; a step down from what the host has now is asked
    assert result["stricter"] == ["", [{"key": "mode", "value": "paranoid"}]]
    assert result["stepDown"] and result["lowered"] == {"key": "mode", "value": "high", "confirm": True}
    assert result["telemetryDown"], "strict to off is a step down"
    assert result["address"] == "#starts@ct1"
    # W4: the network's Allow asks first, naming what it widens
    assert result["cardOpen"] and result["netPostsBefore"] == 0
    for part in ("*.example.org", "real DNS", "web on ct1", "at once"):
        assert part in result["netAsk"], (part, result["netAsk"])
    assert result["netPost"] == {"op": "allow", "allow_host": ["*.example.org"], "allow_tcp": [], "host_ports": [],
                                 "dns": True, "confirm": True}
    assert result["untaint"], "a tainted run offers Untaint…"
    assert result["netNoLogins"] == [True] * 4 and result["netGiveLink"], "Git logins and API keys: on Logins"
    # W9: the rows of a listing that failed: as last seen, greyed, buttons off
    assert result["stale"] == ["stale", True, True, True]
    assert result["cardWhileStale"], "a host that did not answer is no news about its start"
    # W10: queued, not dropped
    assert result["whileLoading"] == 1 and result["queued"] == ["1", None]
    assert result["fresh"] == ["", False]
    # W11: the card of a start that stopped is switched off (its Close stays)
    assert result["cardRetired"] == [True, True, True] and result["gone"]
    # the fleet: the host in a column of its own, the asking badge, a failing host's rows greyed
    assert result["fleet"] == [["local", "local"], ["ct1", "ct1 · remote"]], "the host on every row, a remote one says so"
    assert result["badge"] == [True, False] and result["fleetAddress"] == "#starts@all"
    assert result["fleetStale"] == ["", "stale", True]
    for part in ("First steps", "problems: 1, warnings: 1", "Add a host", "Start one below"):
        assert part in result["firstRun"], (part, result["firstRun"])


ROUND3_DRIVER = FAKE_DOM + r"""
const rowOf = (name) => body.all().find(n => n.attributes["data-name"] === name);
const confirmText = (node) => { const c = node.all().find(n => n.className === "confirm"); return c ? c.textContent : null; };
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.method, c.path, JSON.parse(c.body)]);
const byId = (id) => document.getElementById(id);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  // a malformed address is the default page, not an exception
  result.address = vm.runInContext('location.hash = "#starts@%"; const a = addressOf(); location.hash = ""; [a.page, a.host]', context);

  // secrets: Yes sends the name that was asked about, or nothing
  let secretAnswer = null;
  answer = (method, path, sent) => (method === "GET" ? [{ name: "GITEA_TOKEN", store: "file" }] : secretAnswer ? secretAnswer(path, sent) : { output: "ok" });
  vm.runInContext('state.page = "secrets";', context);
  await vm.runInContext("pages.secrets(__main)", context); await settle();
  byId("secret-name").value = "GITEA_TOKEN"; byId("secret-value").value = "v1";
  button(main, "Add").fire("click");
  result.secretAsk = confirmText(main);
  byId("secret-name").value = "OTHER";
  button(main, "Yes, replace it").fire("click"); await settle();
  result.secretChanged = [posts().length, main.textContent.includes("The name is OTHER now, not GITEA_TOKEN as asked: nothing was sent.")];
  // a secret that came meanwhile: the service's refusal names its confirmation, and the page asks for it
  calls.length = 0;
  let first = true;
  secretAnswer = (path, sent) => { if (first) { first = false; return { __status: 400, __error: 'NEW_ONE: a secret of that name exists: its value is replaced: send {"confirm": true}', __confirm: "secret-replace" }; } return { output: "kept" }; };
  byId("secret-name").value = "NEW_ONE"; byId("secret-value").value = "v2";
  button(main, "Add").fire("click"); await settle();
  result.reasked = confirmText(main);
  button(main, "Yes, replace it").fire("click"); await settle();
  result.secretPosts = posts();

  // gc: the previewed days and list, or nothing
  calls.length = 0;
  let gcAnswer = { output: "ok" };
  answer = (method, path) => (method === "GET" ? { removed: [{ name: "old", id: "old-1", last_used: "2026-01-01T00:00:00Z" }], leftovers: ["gone"], histories: [] } : gcAnswer);
  vm.runInContext('gcCard(__main, "ct1")', context);
  byId("gc-days").value = "7";
  button(main, "Preview").fire("click"); await settle();
  button(main, "Remove these…").fire("click");
  byId("gc-days").value = "8";
  button(main, "Yes, remove them").fire("click"); await settle();
  result.gcChanged = [posts().length, main.textContent.includes("The days were changed after the preview: nothing was removed.")];
  byId("gc-days").value = "7";
  button(main, "Preview").fire("click"); await settle();
  button(main, "Remove these…").fire("click");
  button(main, "Yes, remove them").fire("click"); await settle();
  result.gcPost = posts();
  gcAnswer = { __status: 409, __error: "the clean-up would now remove more than the preview showed (removed new-2): nothing was removed; preview it again" };
  button(main, "Preview").fire("click"); await settle();
  button(main, "Remove these…").fire("click");
  button(main, "Yes, remove them").fire("click"); await settle();
  result.gc409 = byId("gc-card").textContent.includes("would now remove more than the preview showed");
  byId("gc-card").remove();

  // the starts: buttons named with start and host, states in the page's language, cards that follow a rename
  calls.length = 0;
  let starts = [{ name: "web", id: "web-1", agent: "claude", kind: "session", state: "running", keep: true, home: "kept", directory: "/d", attachable: true },
    { name: "mcp-files", id: "mcp-files", kind: "mcp", state: "running", serves: [] }];
  answer = (method, path, sent) => (path === "/api/hosts/ct1/starts" ? starts : path.endsWith("/presets") ? [] : path.includes("/net/") && method === "GET" ? { https: [] } : { output: "ok", start: "web", attached: "at its next start" });
  vm.runInContext('state.page = "starts"; state.startsHost = "ct1";', context);
  await vm.runInContext("pages.starts(__main)", context); await settle();
  result.labels = rowOf("web").all().filter(n => n.tagName === "button").map(b => b.getAttribute("aria-label"));
  result.state = rowOf("web").children[3].textContent;
  vm.runInContext('setLanguage("de")', context);
  await vm.runInContext("pages.starts(__main)", context); await settle();
  result.german = [rowOf("web").children[3].textContent, rowOf("web").all().find(n => n.tagName === "button" && n.textContent === "Stoppen").getAttribute("aria-label")];
  vm.runInContext('setLanguage("en")', context);
  await vm.runInContext("pages.starts(__main)", context); await settle();
  // attaching an MCP server is asked first, with what was chosen then
  rowOf("mcp-files").all().find(n => n.tagName === "select").value = "web";  // a browser's select: its first option
  rowOf("mcp-files").all().find(n => n.tagName === "input").checked = false;
  button(rowOf("mcp-files"), "Attach to…").fire("click");
  result.attachAsk = confirmText(rowOf("mcp-files"));
  result.attachBefore = posts().length;
  button(rowOf("mcp-files"), "Yes, attach it").fire("click"); await settle();
  result.attachPost = posts();
  await vm.runInContext("pages.starts(__main)", context); await settle();
  button(rowOf("web"), "Network…").fire("click"); await settle();
  const card = byId("network-card");
  starts = [Object.assign({}, starts[0], { name: "web-2" }), starts[1]];
  await vm.runInContext("refreshStarts(__main, true)", context); await settle();
  calls.length = 0;
  button(card, "Refresh").fire("click"); await settle();
  result.renamed = [Boolean(rowOf("web-2")), rowOf("web") === undefined, card.isConnected && !button(card, "Allow…").disabled,
    card.children[0].textContent, calls.map(c => c.path)];

  // another page: its heading has the focus
  answer = (method, path) => (path.endsWith("/doctor") ? [{ status: "warn", check: "x", detail: "y" }] : {});
  vm.runInContext('show("doctor")', context); await settle();
  result.focus = [globalThis.focused && globalThis.focused.tagName, globalThis.focused && globalThis.focused.getAttribute("tabindex"), globalThis.focused && globalThis.focused.textContent];
  result.doctorState = main.all().find(n => (n.className || "").includes("status-warn")).textContent;

  // the hosts page: each host's starts and open questions, from what was asked before
  answer = (method, path) => (path === "/api/hosts-activity" ? { local: { starts: 2, running: 1, questions: 0, age: 3 }, ct1: { starts: null, running: null, questions: 3, age: 1 } } : path === "/api/hosts-status" ? { ct1: null } : {});
  vm.runInContext('state.page = "hosts"; clear(__main);', context);
  await vm.runInContext("pages.hosts(__main)", context); await settle();
  const hostRows = main.all().filter(n => n.tagName === "tr");
  result.hosts = hostRows.slice(1).map(r => [r.children[0].textContent, r.children[3].textContent, r.children[4].textContent]);
  result.activityBackground = calls.filter(c => c.path === "/api/hosts-activity").map(c => c.headers["X-Background"] || null);

  // LLM: the API key's secret by name
  calls.length = 0;
  answer = (method, path) => (method === "GET" ? [] : { output: "ok" });
  vm.runInContext('state.page = "llm"; clear(__main);', context);
  await vm.runInContext("pages.llm(__main)", context); await settle();
  byId("llm-name").value = "gw"; byId("llm-url").value = "https://gw.example.org"; byId("llm-key-secret").value = "sk-the-key";
  byId("llm-model").value = ""; byId("llm-kind").value = "lmstudio";
  button(main, "Add").fire("click"); await settle();
  result.llmBad = [posts().length, main.textContent.includes("A secret's name")];
  byId("llm-key-secret").value = "GW_KEY";
  button(main, "Add").fire("click"); await settle();
  result.llmPost = posts();
  result.llmSecrets = Boolean(button(main, "Open Secrets"));

  // kits: what widens every later start of a kit is asked first
  calls.length = 0;
  answer = (method, path) => (method === "GET" ? { kits: [{ name: "mine", kind: "user", agents: {} }] } : { output: "ok" });
  vm.runInContext('state.page = "kits"; clear(__main);', context);
  await vm.runInContext("pages.kits(__main)", context); await settle();
  byId("kit-plugin").value = "egm@sandbox-ai"; byId("kit-plugin-source").value = ""; byId("kit-plugin-agent").value = "claude";
  byId("kit-target").value = "mine";
  button(main, "Add plugin").fire("click"); await settle();
  result.kitAsk = [confirmText(main), posts().length];
  button(main, "Yes, add it").fire("click"); await settle();
  result.kitPost = posts();

  // defaults: a stricter value the host refuses as lowering (it changed meanwhile): asked there
  calls.length = 0;
  let refuse = true;
  answer = (method, path, sent) => (method === "GET" ? { values: { mode: "high" }, canary_categories: ["credentials", "home", "workspace"] }
    : refuse ? (refuse = false, { __status: 400, __error: 'mode paranoid instead of x: this lowers the protection of every later start on that host: send {"confirm": true}', __confirm: "defaults-lower" }) : { output: "ok" });
  vm.runInContext('state.page = "settings"; clear(__main);', context);
  await vm.runInContext("pages.settings(__main)", context); await settle();
  const mode = byId("mode");
  mode.value = "paranoid"; mode.fire("change"); await settle();
  result.defaultsAsk = confirmText(main);
  button(main, "Yes, do it").fire("click"); await settle();
  result.defaultsPosts = posts();

  // the approvals page drawn while the poll asks: no second request
  calls.length = 0;
  vm.runInContext('state.page = "approvals"; state.polling = true;', context);
  await vm.runInContext("pages.approvals(__main)", context); await settle();
  result.approvalsWhilePolling = calls.length;
  vm.runInContext("state.polling = false;", context);

  // the host edit: where the commands go is asked first
  calls.length = 0;
  answer = (method, path) => (path === "/api/me" ? { user: "admin", csrf: "c" } : path === "/api/hosts" ? [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }]
    : path === "/api/approvals" ? { questions: [], errors: {} } : path === "/api/policy" ? null : method === "GET" ? [] : { name: "ct1", warnings: [] });
  vm.runInContext('state.page = "logs"; hostEditCard(__main, state.hosts[1]);', context);
  byId("edit-port").value = "2222"; byId("edit-description").value = "rack";
  button(byId("host-edit-card"), "Save").fire("click");
  result.editAsk = [confirmText(byId("host-edit-card")), posts().length];
  button(byId("host-edit-card"), "Yes, change it").fire("click"); await settle();
  result.editPost = posts()[0];

  // the session ended: the tab's title and a desktop notification (asked for before)
  const notes = [];
  context.__notes = notes;
  vm.runInContext('localStorage.getItem = (k) => (k === "sandbox-ai-notify" ? "1" : null); window.Notification = function (title, opts) { __notes.push([title, opts.tag]); }; window.Notification.permission = "granted"; state.questions = []; sessionEnded();', context);
  await settle();
  result.ended = [document.title, notes];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_confirmations_are_bound_to_what_was_asked_and_the_page_reads_well(tmp_path):
    """Round 3: Yes sends what the question named (a secret's name, the previewed days and list) or nothing; a refusal
    that names its confirmation is asked in place; attach and kit additions are asked first; a malformed address
    falls back; row buttons say what and where; states in the page's language; cards follow a rename; the heading
    gets the focus on another page; the hosts' counts; the API key's secret; the session's end in the title."""
    result = run_driver(tmp_path, ROUND3_DRIVER, "round3")
    assert result["address"] == [None, None]
    assert "Replace the value of GITEA_TOKEN on ct1?" in result["secretAsk"]
    assert result["secretChanged"] == [0, True], "a name changed after the question: nothing sent"
    assert result["reasked"].startswith("A secret NEW_ONE exists on ct1 now: replace its value?"), result["reasked"]
    assert result["secretPosts"] == [["POST", "/api/hosts/ct1/secrets/NEW_ONE", {"secret": "v2"}],
                                     ["POST", "/api/hosts/ct1/secrets/NEW_ONE", {"secret": "v2", "confirm": True}]]
    assert result["gcChanged"] == [0, True]
    assert result["gcPost"] == [["POST", "/api/hosts/ct1/gc", {"older_than": 7, "confirm": True, "expected": {
        "removed": ["old-1"], "leftovers": ["gone"], "histories": [], "servers": []}}]]
    assert result["gc409"]
    assert result["labels"][:4] == ["Attach web on ct1", "Shell web on ct1", "Pause web on ct1", "Stop web on ct1"]
    assert "History web on ct1" in result["labels"] and result["state"] == "running"
    assert result["german"] == ["läuft", "Stoppen: web auf ct1"]
    assert "Attach the MCP server files to web on ct1?" in result["attachAsk"] and result["attachBefore"] == 0
    assert result["attachPost"] == [["POST", "/api/hosts/ct1/mcp/files/attach", {"start": "web", "restart": False,
                                                                                "confirm": True}]]
    has_new, old_gone, card_live, heading, paths = result["renamed"]
    assert has_new and old_gone and card_live and heading == "Network of web-2 on ct1", result["renamed"]
    assert paths == ["/api/hosts/ct1/net/web-2", "/api/hosts/ct1/blocked/web-2"], \
        "the card's requests (what it may reach, what it was refused) name the start as it is called now"
    assert result["focus"] == ["h1", "-1", "Doctor on ct1"]
    assert result["doctorState"] == "! Warning", "its status as an icon and a word"
    assert result["hosts"] == [["local", "2 (1 running)", "0"], ["ct1", "?", "3"]]
    assert result["activityBackground"] == ["1"]
    assert result["llmBad"] == [0, True] and result["llmSecrets"]
    assert result["llmPost"] == [["POST", "/api/hosts/ct1/llm", {"name": "gw", "kind": "lmstudio",
                                                                 "url": "https://gw.example.org", "model": "",
                                                                 "api_key_secret": "GW_KEY"}]]
    assert "Add egm@sandbox-ai to the kit mine on ct1?" in result["kitAsk"][0] and result["kitAsk"][1] == 0
    assert result["kitPost"] == [["POST", "/api/hosts/ct1/kits/mine/add-plugin", {
        "plugin": "egm@sandbox-ai", "agent": "claude", "source": "", "create": False, "confirm": True}]]
    assert result["defaultsAsk"].startswith("The service asks first: mode paranoid")
    assert result["defaultsPosts"] == [["POST", "/api/hosts/ct1/defaults", {"key": "mode", "value": "paranoid"}],
                                       ["POST", "/api/hosts/ct1/defaults", {"key": "mode", "value": "paranoid",
                                                                            "confirm": True}]]
    assert result["approvalsWhilePolling"] == 0, "the poll's answer is drawn, not asked again"
    ask, before = result["editAsk"]
    assert "Change how this service reaches ct1 (port: 22 → 2222)" in ask and before == 0
    assert result["editPost"] == ["POST", "/api/hosts/ct1", {"ssh": "root@ct1", "port": 2222, "identity": "",
                                                             "command": "", "description": "rack",
                                                             "update_sudo": False, "confirm": True}]
    assert result["ended"] == ["(session ended) sandbox-ai", [["sandbox-ai: the session ended", "sandbox-ai-session"]]]
    script = (WEB / "app.js").read_text()
    render = script.split("async function render()")[1].split("\n}")[0]
    # (then the terminal asked for before xterm.js was fetched and the page loaded again: openPendingTerminal)
    assert render.rstrip().endswith("poll();\n  show(state.page);\n  openPendingTerminal();"), "the poll first, the page takes its answer"


def test_the_page_never_uses_the_browsers_dialogs_or_markup_from_data():
    """Every confirmation is asked in the page (ask/confirmIn), never confirm(); nothing is set as markup."""
    import re
    script = (WEB / "app.js").read_text()
    code = re.sub(r"//[^\n]*", "", script)
    assert not re.search(r"(?<![\w.])confirm\(", code), "no window.confirm()"
    assert not re.search(r"\b(alert|prompt)\(", code)
    assert not re.search(r"\.(innerHTML|outerHTML)\s*=|insertAdjacentHTML|document\.write", code)
    assert "function confirmIn(container, text, yes, onYes, options)" in script
    for asked in ("Yes, stop it", "Yes, delete it", "Yes, remove it", "Yes, forget it", "Yes, no limit",
                  "Yes, lower it"):
        assert asked in script, asked
    assert 'rel: "noopener noreferrer"' in script and "^https?:" in script


def test_the_page_is_reachable_and_announced_sensibly():
    """#app is no live region (each new drawing would be read out); a toast is told through the one live region
    (say()), so neither it nor their box is one (a toast would be announced twice); the questions' count has its own; the nav says which page is current and the
    address keeps it and its host (#page@host); terminal tabs are tabs, their close button is outside the tablist;
    the boxes of open terminals outlive a new drawing of the frame; the tables have captions; a confirmation gives
    the focus back to what opened it."""
    html = (WEB / "index.html").read_text()
    script = (WEB / "app.js").read_text()
    assert '<div id="app"></div>' in html and 'id="live"' in html and '<div id="toasts" class="toasts"></div>' in html
    assert 'id: "toasts", class: "toasts" }' in script and '"aria-live"' not in script.split("function toast(")[1].split("\n}")[0]
    assert '"aria-current": state.page === key ? "page" : null' in script and 'setAttribute("aria-current", "page")' in script
    assert 'window.addEventListener("hashchange"' in script and "location.hash = addressFor(page)" in script
    assert "const where = addressOf();" in script and "useAddressHost(where)" in script
    assert script.count('el("caption", { class: "sr-only" }') >= 5 and "function returnFocus(trigger, container)" in script
    page = script.split("pages.terminals = ")[1].split("\n};")[0]
    assert '"aria-selected": current ? "true" : "false"' in page and 'role: "tablist"' in page
    assert 'el("div", { class: "terminal-close" })' in page and "terminalBoxes().append(t.box)" in page
    assert 'role: "tabpanel"' in script


def test_an_ended_terminal_keeps_its_tab_and_says_why():
    """The tab of a terminal that ended stays until it is closed, with the close code and the service's reason; its
    window listener goes with it. The page's polls are background requests."""
    script = (WEB / "app.js").read_text()
    handler = script.split("ws.onclose = (event) => {")[1].split("\n  };")[0]
    assert "setTimeout" not in handler, "no tab vanishes on its own"
    assert 'window.removeEventListener("resize", entry.fit)' in handler and "closeText(event, entry.opened)" in handler
    assert "event.code" in script.split("function closeText")[1] and "event.reason" in script.split("function closeText")[1]
    assert "function closeTerminal(entry)" in script and "onclick: () => closeTerminal(entry)" in script
    assert 'api("GET", "/api/approvals", undefined, { background: true })' in script
    assert 'hostPath("/starts"), undefined, { background: Boolean(background) }' in script
    assert 'refreshTerminalStarts(main, true)' in script and 'const main = document.getElementById("main")' in script
    assert 'headers["X-Background"] = "1"' in script
    approvals = script.split("const SCOPES")[1].split("pages.doctor")[0]
    assert "confirm(" not in approvals and "innerHTML" not in approvals, "asked in the page, as text"


def test_a_broken_handshake_from_anyone_gets_no_websocket(server):
    """A wrong version or key is refused as plain HTTP before anything else is looked at: not logged in, nobody ever
    gets a 101 (the switch to a WebSocket), not even to read a close frame."""
    raw = socket.create_connection(("127.0.0.1", server["port"]), timeout=30)
    with server["context"].wrap_socket(raw, server_hostname="localhost") as sock:
        sock.sendall((f"GET /api/terminal?start=x HTTP/1.1\r\nHost: localhost:{server['port']}\r\n"
                      f"Origin: https://localhost:{server['port']}\r\n"
                      "Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: not-base64!\r\n"
                      "Sec-WebSocket-Version: 13\r\n\r\n").encode())
        head = sock.recv(4096).decode(errors="replace")
    assert head.startswith("HTTP/1.1 400") and "101" not in head.split("\r\n")[0]
