"""Split out of test_web.py: test_web_logins."""
import base64  # noqa: F401
import hashlib  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import re  # noqa: F401
import subprocess  # noqa: F401
import sys  # noqa: F401
import time  # noqa: F401
import urllib.parse  # noqa: F401
from fake_agents import fake_agents  # noqa: F401
from pathlib import Path  # noqa: F401
from test_web import (  # noqa: F401
    FAST, FakeRunner, HEADERS, ROOT, add_user, cookie_of, home, logged_in, login, service, w,
)


# --- passwords and TOTP -------------------------------------------------------------------------------------

def test_rfc6238_vectors():
    """RFC 6238 appendix B, SHA1, 8 digits (the secret is ASCII 12345678901234567890)."""
    secret = base64.b32encode(b"12345678901234567890").decode()
    for when, expected in ((59, "94287082"), (1111111109, "07081804"), (1234567890, "89005924"),
                           (20000000000, "65353130")):
        assert w.totp(secret, when // 30, digits=8) == expected


def test_a_code_counts_once_and_only_near_now():
    secret = w.new_totp_secret()
    now = time.time()
    counter = w.check_totp(secret, w.totp(secret, int(now // 30)), None, now)
    assert counter == int(now // 30)
    assert w.check_totp(secret, w.totp(secret, counter), counter, now) is None, "the same code again"
    assert w.check_totp(secret, w.totp(secret, int(now // 30) - 2), None, now) is None, "too old"
    assert w.check_totp(secret, w.totp(secret, int(now // 30) + 1), None, now) == int(now // 30) + 1
    for bad in ("12345", "1234567", "abcdef", None, 123456):
        assert w.check_totp(secret, bad, None, now) is None


def test_passwords():
    record = w.hash_password("a long passphrase", **FAST)
    assert w.check_password("a long passphrase", record) and not w.check_password("a long passphrasE", record)
    assert not w.check_password("x" * 12, None), "an unknown user never logs in"
    assert not w.check_password("x", {"salt": "!!", "hash": "", "n": 2, "r": 1, "p": 1})
    assert "a long passphrase" not in json.dumps(record)


def test_otpauth_uri():
    assert w.otpauth_uri("ad min", "ABC") == ("otpauth://totp/sandbox-ai%3Aad%20min?secret=ABC&issuer=sandbox-ai"
                                             "&algorithm=SHA1&digits=6&period=30")


# --- the command line for logins ----------------------------------------------------------------------------

def run_cli(args, stdin):
    env = {**os.environ, "SANDBOX_AI_NO_DEPRECATION": "1"}
    return subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/main.py"), "web", *args], input=stdin,
                          capture_output=True, text=True, env=env, timeout=60)


def test_user_add_needs_a_matching_code(home):
    # The code is computed from the secret the command prints: what a TOTP app does with it.
    process = subprocess.Popen([sys.executable, "-I", str(ROOT / "sandbox/main.py"), "web", "user", "add", "admin",
                                "--stdin"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, env={**os.environ, "SANDBOX_AI_NO_DEPRECATION": "1"})
    process.stdin.write("correct horse battery\ncorrect horse battery\n")
    process.stdin.flush()
    secret = None
    while secret is None:
        line = process.stdout.readline()
        assert line, process.stderr.read()
        if "or the secret" in line:
            secret = line.split("secret ")[1].split()[0]
    out, err = process.communicate(w.totp(secret, int(time.time() // 30)) + "\n", timeout=60)
    assert process.returncode == 0, err
    users = w.load_users()
    assert set(users) == {"admin"} and users["admin"]["totp"] == secret
    assert "correct horse battery" not in w.users_file().read_text()
    assert oct(w.users_file().stat().st_mode & 0o777) == "0o600"
    again = run_cli(["user", "add", "admin", "--stdin"], "x\n")
    assert again.returncode == 2 and "exists" in again.stderr
    short = run_cli(["user", "add", "other", "--stdin"], "short\nshort\n")
    assert short.returncode == 2 and "12 characters" in short.stderr
    wrong = run_cli(["user", "add", "other", "--stdin"], "correct horse battery\ncorrect horse battery\n000000\n")
    assert wrong.returncode == 2 and "does not match" in wrong.stderr and set(w.load_users()) == {"admin"}
    bad = run_cli(["user", "add", "Root;rm", "--stdin"], "")
    assert bad.returncode == 2 and "user name" in bad.stderr
    assert run_cli(["user", "remove", "admin"], "").returncode == 0 and w.load_users() == {}
    audit = [json.loads(line)["event"] for line in (w.state_dir() / "audit.jsonl").read_text().splitlines()]
    assert audit == ["user-added", "user-removed"]


def test_a_login_without_totp_is_the_users_choice_with_warnings(home, capsys):
    """The user's wish (2026-11-16): "add no-totp option" - TOTP stays the default; `web user add NAME --no-totp` makes
    a login with the password only, said when it is made, in `web user list`, when the service starts (louder when it
    listens beyond this machine) and at each login (the page shows it); `reset` without --no-totp gives it TOTP."""
    added = run_cli(["user", "add", "bob", "--no-totp", "--stdin"], "correct horse battery\ncorrect horse battery\n")
    assert added.returncode == 0, added.stderr
    assert "without a second factor" in added.stdout + added.stderr
    record = w.load_users()["bob"]
    assert record.get("totp") is None and w.check_password("correct horse battery", record["password"])
    listed = run_cli(["user", "list"], "")
    assert "bob  since " in listed.stdout and "(no TOTP)" in listed.stdout
    svc = service()
    for code_ in ("", "123456"):  # no code needed (one given is not looked at)
        status, _, body = svc.handle("POST", "/api/login", HEADERS, json.dumps(
            {"user": "bob", "password": "correct horse battery", "code": code_}).encode(), "192.0.2.1")
        assert status == 200 and json.loads(body)["second_factor"] is False
    status, _, _ = svc.handle("POST", "/api/login", HEADERS, json.dumps(
        {"user": "bob", "password": "wrong password!!", "code": ""}).encode(), "192.0.2.3")
    assert status == 401, "the password still counts"
    secret = add_user("alice")
    status, _, _ = svc.handle("POST", "/api/login", HEADERS, json.dumps(
        {"user": "alice", "password": "correct horse battery", "code": ""}).encode(), "192.0.2.4")
    assert status == 401, "a login with TOTP still needs its code"
    status, _, body = login(svc, secret, user="alice")
    assert status == 200 and body["second_factor"] is True
    local = w.no_totp_warnings(w.load_users(), "127.0.0.1:8443")
    wide = w.no_totp_warnings(w.load_users(), "0.0.0.0:8443")
    assert len(local) == 1 and "bob" in local[0] and "alice" not in local[0]
    assert "beyond this machine" in wide[0] and "bob" in wide[0]
    assert w.no_totp_warnings({"alice": w.load_users()["alice"]}, "0.0.0.0:8443") == []
    events = [json.loads(line) for line in (w.state_dir() / "audit.jsonl").read_text().splitlines()]
    assert any(e["event"] == "login" and e.get("second_factor") is False for e in events)


def test_a_users_file_readable_by_others_is_refused(home):
    add_user()
    w.users_file().chmod(0o644)
    with pytest.raises(ValueError, match="readable by others"):
        w.load_users()


# --- logins, sessions, CSRF -------------------------------------------------------------------------------

def test_login_session_and_logout():
    secret = add_user()
    svc = service()
    status, headers, body = login(svc, secret)
    assert status == 200 and body["user"] == "admin" and len(body["csrf"]) > 30
    cookie = cookie_of(headers)
    me = svc.handle("GET", "/api/me", {**HEADERS, "Cookie": cookie}, b"", "192.0.2.1")
    assert me[0] == 200 and json.loads(me[2])["csrf"] == body["csrf"]
    assert svc.handle("GET", "/api/me", HEADERS, b"", "192.0.2.1")[0] == 401
    out = svc.handle("POST", "/api/logout", {**HEADERS, "Cookie": cookie, "X-CSRF-Token": body["csrf"]}, b"",
                     "192.0.2.1")
    assert out[0] == 200 and "Max-Age=0" in dict(out[1])["Set-Cookie"]
    assert svc.handle("GET", "/api/me", {**HEADERS, "Cookie": cookie}, b"", "192.0.2.1")[0] == 401
    events = [json.loads(line)["event"] for line in (w.state_dir() / "audit.jsonl").read_text().splitlines()]
    assert events == ["login", "logout"]


def wrong_code(secret):
    """A six-digit code that is valid in none of the periods the server accepts now (the one before, now, the one
    after): a fixed "000000" is the real code about 3 times in a million, which with hundreds of cases a run made
    the check of a wrong code fail now and then (0.1.187's CI: 200 == 401)."""
    current = int(time.time() // w.TOTP_PERIOD)
    valid = {w.totp(secret, counter) for counter in range(current - 2, current + 3)}
    return next(code for code in ("000000", "111111", "222222", "333333", "444444", "555555") if code not in valid)


def test_every_part_of_a_login_is_needed():
    secret = add_user()
    svc = service()
    assert login(svc, secret, password="wrong password!!")[0] == 401
    assert login(svc, secret, user="nobody")[0] == 401
    status, _, body = svc.handle("POST", "/api/login", HEADERS, json.dumps(
        {"user": "admin", "password": "correct horse battery", "code": wrong_code(secret)}).encode(),
        "192.0.2.9")
    assert status == 401 and body and json.loads(body)["error"] == "wrong user, password or code"
    assert login(svc, secret, offset=-3)[0] == 401, "an old code"
    status, _, body = login(svc, secret)
    assert status == 200
    assert login(service(), secret)[0] == 401, "a code is used once, also by another service"


def test_failed_logins_slow_down_per_address_and_user():
    secret = add_user()
    clock = [1000.0]
    svc = service(limiter=w.Limiter(free=3, first=30, maximum=900, clock=lambda: clock[0]))
    for _ in range(3):
        assert login(svc, secret, password="wrong password!!")[0] == 401
    status, headers, body = login(svc, secret)
    assert status == 429 and "Retry-After" in headers, "even the right password waits now"
    clock[0] += 31
    assert login(svc, secret, password="wrong password!!")[0] == 401
    assert login(svc, secret)[0] == 429, "the wait doubles"
    clock[0] += 61
    assert login(svc, secret)[0] == 200


def test_sessions_end_when_idle_and_after_their_lifetime():
    clock = [0.0]
    sessions = w.Sessions(idle=60, lifetime=300, clock=lambda: clock[0])
    token = sessions.new("admin", "192.0.2.1")
    for _ in range(5):
        clock[0] += 50
        assert sessions.get(token)
    clock[0] += 61
    assert sessions.get(token) is None, "idle"
    token = sessions.new("admin", "192.0.2.1")
    for _ in range(6):
        clock[0] += 50
    assert sessions.get(token) is None, "lifetime"
    assert sessions.get("") is None and sessions.get(None) is None


def test_changes_need_the_csrf_token_same_origin_json_and_a_known_host_name():
    secret = add_user()
    runner = FakeRunner()
    svc = service(runner)
    _, headers, body = login(svc, secret)
    cookie, csrf = cookie_of(headers), body["csrf"]
    ok = {**HEADERS, "Cookie": cookie, "X-CSRF-Token": csrf}
    path, sure = "/api/hosts/local/starts/web/stop", b'{"confirm": true}'
    assert svc.handle("POST", path, ok, sure, "192.0.2.1")[0] == 200
    assert runner.calls[-1] == ("local", ["stop", "web"])
    for changed, status in [({"X-CSRF-Token": "x"}, 403), ({"X-CSRF-Token": None}, 403),
                            ({"Origin": "https://evil.example"}, 403), ({"Origin": None}, 403),
                            ({"Content-Type": "text/plain"}, 415), ({"Host": "evil.example"}, 421),
                            ({"Cookie": None}, 401)]:
        sent = {k: v for k, v in {**ok, **changed}.items() if v is not None}
        assert svc.handle("POST", path, sent, sure, "192.0.2.1")[0] == status, changed
    assert len(runner.calls) == 1, "nothing refused reached a host"
    # A Referer of the same origin is enough when the browser sends no Origin.
    sent = {**{k: v for k, v in ok.items() if k != "Origin"}, "Referer": "https://localhost:8443/"}
    assert svc.handle("POST", path, sent, sure, "192.0.2.1")[0] == 200
    assert svc.handle("GET", "/", {"Host": "evil.example"}, b"", "192.0.2.1")[0] == 421, "DNS rebinding"


@pytest.mark.parametrize("method, path, data, args", [
    ("GET", "/api/hosts/local/starts", None, ["list", "--json"]),
    ("POST", "/api/hosts/ct1/starts/web/pause", {}, ["pause", "web"]),
    ("POST", "/api/hosts/ct1/starts/web/resume", {}, ["resume", "web"]),
    ("POST", "/api/hosts/ct1/starts/web/delete", {"confirm": True}, ["delete", "web", "--yes"]),
    ("POST", "/api/hosts/ct1/starts/web/stop", {"confirm": True}, ["stop", "web"]),
    ("GET", "/api/hosts/ct1/starts/web/review", None, ["resume", "web", "--review-home", "--json"]),
    ("GET", "/api/hosts/ct1/approvals", None, ["approvals", "list", "--json"]),
    ("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "allow", "scope": "run"},
     ["approvals", "allow", "12-3-4", "--scope", "run"]),
    ("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "deny"}, ["approvals", "deny", "12-3-4"]),
    ("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "deny", "scope": "run"},
     ["approvals", "deny", "12-3-4", "--scope", "run"]),
    ("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "deny", "scope": "always", "confirm": True},
     ["approvals", "deny", "12-3-4", "--scope", "always"]),
    # one answer for every question of its kind in the run (approvals allow|deny ID --all-of-kind)
    ("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "allow", "scope": "run", "all_of_kind": True},
     ["approvals", "allow", "12-3-4", "--scope", "run", "--all-of-kind"]),
    ("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "deny", "all_of_kind": True},
     ["approvals", "deny", "12-3-4", "--all-of-kind"]),
    # ... for the push's host only (pushes@HOST), kept in the project file (--decide pushes@HOST=allow)
    ("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "allow", "scope": "run", "all_of_kind": True,
                                                  "host": True, "keep": True},
     ["approvals", "allow", "12-3-4", "--scope", "run", "--all-of-kind", "--host", "--keep"]),
    ("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "allow", "all_of_kind": True, "host": True},
     ["approvals", "allow", "12-3-4", "--all-of-kind", "--host"]),
    # a browser question whose link the user opened: allowed without opening a browser on that host
    ("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "allow", "scope": "once", "no_open": True},
     ["approvals", "allow", "12-3-4", "--scope", "once", "--no-open"]),
    ("GET", "/api/hosts/ct1/doctor", None, ["doctor", "--json"]),
    ("GET", "/api/hosts/ct1/llm", None, ["llm", "list", "--json"]),
    ("POST", "/api/hosts/ct1/llm", {"name": "lmstudio", "kind": "lmstudio", "url": "http://192.0.2.20:1234",
                                    "model": "qwen3"},
     ["llm", "add", "lmstudio", "--kind", "lmstudio", "--url", "http://192.0.2.20:1234", "--model", "qwen3"]),
    ("POST", "/api/hosts/ct1/llm/lmstudio/check", {"agent": "opencode"}, ["llm", "check", "lmstudio", "--agent",
                                                                           "opencode"]),
    ("GET", "/api/hosts/ct1/llm/lmstudio/models", None, ["llm", "models", "lmstudio", "--json"]),
    # what the servers (or one) have loaded and use now: VRAM/RAM, KV cache, requests, as their APIs report it
    ("GET", "/api/hosts/ct1/llm-status", None, ["llm", "status", "--json"]),
    ("GET", "/api/hosts/ct1/llm/lmstudio/status", None, ["llm", "status", "lmstudio", "--json"]),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": "http://192.168.1.9:11434", "status": True},
     ["wizard", "models", "--kind=ollama", "--url=http://192.168.1.9:11434", "--status", "--json"]),
    # "Test connection": the models of a server that is not registered, by its whole URL; nothing is stored
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": "http://192.168.1.9:11434"},
     ["wizard", "models", "--kind=ollama", "--url=http://192.168.1.9:11434", "--json"]),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "openai-compatible", "url": "https://gw.example.org:8443/v1/openai"},
     ["wizard", "models", "--kind=openai-compatible", "--url=https://gw.example.org:8443/v1/openai", "--json"]),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "vllm", "url": "http://[2001:db8::5]:8000"},
     ["wizard", "models", "--kind=vllm", "--url=http://[2001:db8::5]:8000", "--json"]),
    # an https server with its own CA, and one that wants a key: the key is NAMED (read on that host), never sent
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "openai-compatible", "url": "https://gw.example.org",
                                            "ca": "/home/you/ca.pem", "api_key_secret": "GW_KEY"},
     ["wizard", "models", "--kind=openai-compatible", "--url=https://gw.example.org", "--ca=/home/you/ca.pem",
      "--api-key-secret=GW_KEY", "--json"]),
    # an edited server's own CA (the form cannot send it again): named, read on that host (review 5 M7)
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "openai-compatible", "url": "https://gw.example.org", "ca_of": "lan"},
     ["wizard", "models", "--kind=openai-compatible", "--url=https://gw.example.org", "--ca-of=lan", "--json"]),
    # review 5 M3: the key over plain http outside the local networks only when asked for and confirmed
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": "http://93.184.216.34:11434",
                                            "api_key_secret": "GW_KEY", "insecure_http": True, "confirm": True},
     ["wizard", "models", "--kind=ollama", "--url=http://93.184.216.34:11434", "--api-key-secret=GW_KEY",
      "--insecure-http", "--json"]),
    ("POST", "/api/hosts/ct1/llm", {"name": "gw", "kind": "openai-compatible", "url": "https://gw.example.org",
                                    "api_key_secret": "GW_KEY"},
     ["llm", "add", "gw", "--kind", "openai-compatible", "--url", "https://gw.example.org", "--api-key-secret=GW_KEY"]),
    # "_" in DNS names as they have it in practice (SRV-like and service names)
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": ["_sip._tcp.example.org", "my_host.lan"],
                                        "confirm": True},
     ["net", "allow", "web", "--allow-host=_sip._tcp.example.org", "--allow-host=my_host.lan"]),
    ("POST", "/api/hosts/ct1/remembered/forget", {"project": "/home/u/src/web", "entry": "_svc.my_host.lan:8443",
                                                  "confirm": True},
     ["approvals", "forget", "/home/u/src/web", "_svc.my_host.lan:8443"]),
    ("DELETE", "/api/hosts/ct1/llm/lmstudio", {"confirm": True}, ["llm", "remove", "lmstudio"]),
    ("GET", "/api/hosts/ct1/defaults", None, ["defaults", "show", "--json"]),
    ("POST", "/api/hosts/ct1/defaults", {"key": "telemetry", "value": "strict"},
     ["defaults", "set", "telemetry", '"strict"']),
    ("POST", "/api/hosts/ct1/defaults", {"key": "telemetry", "value": None}, ["defaults", "unset", "telemetry"]),
    ("POST", "/api/hosts/ct1/defaults", {"key": "mode", "value": "high"}, ["defaults", "set", "mode", '"high"']),
    ("POST", "/api/hosts/ct1/defaults", {"key": "mode", "value": "lax", "confirm": True},
     ["defaults", "set", "mode", '"lax"']),
    ("POST", "/api/hosts/ct1/defaults", {"key": "canaries", "value": False, "confirm": True},
     ["defaults", "set", "canaries", "false"]),
    # fewer canary categories than the host has now (its default: credentials and home) is lowering: confirmed;
    # more of them is not
    ("POST", "/api/hosts/ct1/defaults", {"key": "canaries", "value": ["home"], "confirm": True},
     ["defaults", "set", "canaries", '["home"]']),
    ("POST", "/api/hosts/ct1/defaults", {"key": "canaries", "value": ["credentials", "home", "workspace"]},
     ["defaults", "set", "canaries", '["credentials", "home", "workspace"]']),
    ("POST", "/api/hosts/ct1/defaults", {"key": "telemetry", "value": "strict"}, ["defaults", "set", "telemetry", '"strict"']),
    # the network of a running sandbox: every value as --flag=VALUE, the token never (only where it is)
    ("GET", "/api/hosts/ct1/net/web", None, ["net", "show", "web", "--json"]),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": ["pypi.org"], "allow_tcp": ["192.0.2.9:5432"],
                                        "host_ports": [3000], "dns": True, "confirm": True,
                                        "git_login": {"url": "http://localhost:3080", "kind": "secret", "ref": "GITEA"}},
     ["net", "allow", "web", "--allow-host=pypi.org", "--allow-tcp=192.0.2.9:5432", "--allow-host-port=3000", "--dns",
      "--git-token-secret=http://localhost:3080=GITEA"]),
    ("POST", "/api/hosts/ct1/net/web", {"op": "revoke", "host_ports": [3000]},
     ["net", "revoke", "web", "--allow-host-port=3000"]),
    # host wildcards as `net allow` takes them (*.DOMAIN.TLD), unchanged: the command refuses public suffixes
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": ["*.example.org", "*.api.Example.co.uk"],
                                        "confirm": True},
     ["net", "allow", "web", "--allow-host=*.example.org", "--allow-host=*.api.Example.co.uk"]),
    ("POST", "/api/hosts/ct1/net/web", {"op": "revoke", "allow_host": ["*.example.org"]},
     ["net", "revoke", "web", "--allow-host=*.example.org"]),
    # several in one value, separated by commas or spaces (as the launcher's list options take them): each item checked
    # and passed as an option of its own, each once
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": ["pypi.org, files.pythonhosted.org *.example.com",
                                                                      "pypi.org"],
                                        "allow_tcp": ["10.0.0.5:22,[2001:db8::1]:443"], "allow": ["10.0.0.0/8 192.168.1.0/24"],
                                        "nameservers": ["192.0.2.53,,192.0.2.54"], "confirm": True},
     ["net", "allow", "web", "--allow-host=pypi.org", "--allow-host=files.pythonhosted.org",
      "--allow-host=*.example.com", "--allow-tcp=10.0.0.5:22", "--allow-tcp=[2001:db8::1]:443", "--allow=10.0.0.0/8",
      "--allow=192.168.1.0/24", "--nameserver=192.0.2.53", "--nameserver=192.0.2.54"]),
    ("POST", "/api/hosts/ct1/net/web", {"op": "revoke", "allow_host": ["a.example,b.example"]},
     ["net", "revoke", "web", "--allow-host=a.example", "--allow-host=b.example"]),
    # UDP targets (0.2.84: through the proxy's UDP relay, every datagram recorded): pairs and a short range
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_udp": ["192.0.2.10:161, [2001:db8::1]:500 192.0.2.11:5060-5061"],
                                        "confirm": True},
     ["net", "allow", "web", "--allow-udp=192.0.2.10:161", "--allow-udp=[2001:db8::1]:500",
      "--allow-udp=192.0.2.11:5060-5061"]),
    ("POST", "/api/hosts/ct1/net/web", {"op": "revoke", "allow_udp": ["192.0.2.10:161"]},
     ["net", "revoke", "web", "--allow-udp=192.0.2.10:161"]),
    ("GET", "/api/hosts/ct1/presets", None, ["presets", "list", "--json"]),
    # what a running sandbox is given while it runs: workspaces, devices, limits (a widening one confirmed)
    ("GET", "/api/hosts/ct1/workspaces/web", None, ["workspace", "list", "web", "--json"]),
    ("POST", "/api/hosts/ct1/workspaces/web", {"directory": "/home/u/src/other", "read_only": True},
     ["workspace", "add", "web", "/home/u/src/other", "--ro", "--json"]),
    ("POST", "/api/hosts/ct1/workspaces/web", {"directory": "/home/u/src/my lib", "confirm": True},
     ["workspace", "add", "web", "/home/u/src/my lib", "--json"]),
    # a file or a folder ("path"), with a name of its own at /workspaces/NAME
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "/home/u/notes.md", "name": "notes.v2", "read_only": True},
     ["workspace", "add", "web", "/home/u/notes.md", "--name=notes.v2", "--ro", "--json"]),
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "/home/u/src/lib", "name": "", "confirm": True},
     ["workspace", "add", "web", "/home/u/src/lib", "--json"]),
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "/home/u/src/lib", "name": "Lib_2", "read_only": False,
                                               "confirm": True},
     ["workspace", "add", "web", "/home/u/src/lib", "--name=Lib_2", "--json"]),
    ("POST", "/api/hosts/ct1/workspaces/web/remove", {"workspace": "/workspaces/other"},
     ["workspace", "remove", "web", "/workspaces/other"]),
    # an MCP server (or a helper agent) into a running start now, and out of it again (--live)
    ("POST", "/api/hosts/ct1/starts/web/mcp-live", {"server": "files", "confirm": True},
     ["mcp", "attach", "files", "web", "--live", "--json"]),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live", {"helper": "codex", "confirm": True},
     ["mcp", "attach", "--helper=codex", "web", "--live", "--json"]),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live/remove", {"server": "helper-claude-0123abcd", "confirm": True},
     ["mcp", "detach", "helper-claude-0123abcd", "web", "--live", "--json"]),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live/remove", {"helper": "opencode", "confirm": True},
     ["mcp", "detach", "--helper=opencode", "web", "--live", "--json"]),
    ("POST", "/api/hosts/ct1/starts/web/mcp/remove", {"server": "files", "confirm": True},
     ["mcp", "detach", "files", "web", "--json"]),
    ("POST", "/api/hosts/ct1/workspaces/web/remove", {"workspace": "other-2", "force": True, "confirm": True},
     ["workspace", "remove", "web", "other-2", "--force"]),
    ("GET", "/api/hosts/ct1/devices/web", None, ["devices", "list", "web", "--json"]),
    ("POST", "/api/hosts/ct1/devices/web", {"device": "/dev/ttyUSB0", "confirm": True},
     ["devices", "add", "web", "/dev/ttyUSB0"]),
    ("POST", "/api/hosts/ct1/devices/web", {"device": "usb:2e8a:000A:E6609CB2D3A7", "confirm": True},
     ["devices", "add", "web", "usb:2e8a:000A:E6609CB2D3A7"]),
    ("POST", "/api/hosts/ct1/devices/web/remove", {"device": "3"}, ["devices", "remove", "web", "3"]),
    ("POST", "/api/hosts/ct1/devices/web/remove", {"device": "/dev/bus/usb/001/004"},
     ["devices", "remove", "web", "/dev/bus/usb/001/004"]),
    ("POST", "/api/hosts/ct1/limits/web", {"memory": "8g", "cpus": "1.5", "pids": "none", "confirm": True},
     ["limits", "web", "--memory=8g", "--cpus=1.5", "--pids=none"]),
    ("POST", "/api/hosts/ct1/limits/web", {"memory": "8g", "cpus": "1.5"}, ["limits", "web", "--memory=8g", "--cpus=1.5"]),
    ("GET", "/api/hosts/ct1/limits/web", None, ["limits", "web", "--show", "--json"]),
    ("POST", "/api/hosts/local/limits/web", {"memory": "", "pids": "4096"}, ["limits", "web", "--pids=4096"]),
    ("GET", "/api/hosts/ct1/vpn", None, ["vpn", "list", "--json"]),
    ("POST", "/api/hosts/ct1/vpn", {"name": "home", "kind": "wireguard", "file": "/etc/wireguard/home.conf"},
     ["vpn", "add", "home", "--wireguard=/etc/wireguard/home.conf"]),
    ("POST", "/api/hosts/ct1/vpn", {"name": "ts", "kind": "tailscale", "secret": "TS_KEY", "exit_node": "exit-1",
                                    "login_server": "https://hs.example.org"},
     ["vpn", "add", "ts", "--tailscale", "--auth-key-secret=TS_KEY", "--exit-node=exit-1",
      "--login-server=https://hs.example.org"]),
    ("POST", "/api/hosts/ct1/vpn", {"name": "mv", "kind": "mullvad", "secret": "MULLVAD", "location": "se-sto"},
     ["vpn", "add", "mv", "--mullvad", "--account-secret=MULLVAD", "--location=se-sto"]),
    ("POST", "/api/hosts/ct1/vpn/home/check", {}, ["vpn", "check", "home"]),
    ("DELETE", "/api/hosts/ct1/vpn/home", {"confirm": True}, ["vpn", "remove", "home"]),
    # kits: the values after "--", options as --flag=VALUE
    ("GET", "/api/hosts/ct1/kits", None, ["kits", "list", "--json"]),
    ("POST", "/api/hosts/ct1/kits", {"name": "team", "agents": ["claude", "codex"]},
     ["kits", "new", "--agent=claude", "--agent=codex", "--", "team"]),
    ("POST", "/api/hosts/ct1/kits/team/add-skill", {"path": "/home/u/skills/review", "as": "review2",
                                                    "agents": ["claude"], "confirm": True},
     ["kits", "add-skill", "--as=review2", "--agent=claude", "--", "team", "/home/u/skills/review"]),
    ("POST", "/api/hosts/ct1/kits/team/new-skill", {"skill": "notes", "description": "-when writing notes"},
     ["kits", "new-skill", "--description=-when writing notes", "--", "team", "notes"]),
    ("POST", "/api/hosts/ct1/kits/team/add-plugin", {"plugin": "egm@sandbox-ai", "agent": "claude",
                                                     "source": "sandbox-ai", "confirm": True},
     ["kits", "add-plugin", "--agent=claude", "--source=sandbox-ai", "--", "team", "egm@sandbox-ai"]),
    ("POST", "/api/hosts/ct1/kits/team/add-plugin", {"plugin": "@scope/pkg@1.2", "agent": "opencode", "confirm": True},
     ["kits", "add-plugin", "--agent=opencode", "--", "team", "@scope/pkg@1.2"]),
    ("POST", "/api/hosts/ct1/kits/team/add-marketplace", {"marketplace": "tools", "source": "owner/repo",
                                                          "confirm": True},
     ["kits", "add-marketplace", "--", "team", "tools", "owner/repo"]),
    ("POST", "/api/hosts/ct1/kits/team/remove-skill", {"skill": "notes", "agents": ["codex"], "confirm": True},
     ["kits", "remove-skill", "--agent=codex", "--", "team", "notes"]),
    ("POST", "/api/hosts/ct1/kits/team/remove-plugin", {"plugin": "egm@sandbox-ai", "confirm": True},
     ["kits", "remove-plugin", "--", "team", "egm@sandbox-ai"]),
    ("DELETE", "/api/hosts/ct1/kits/team", {"confirm": True}, ["kits", "delete", "--yes", "--", "team"]),
    # the marketplace browser: every marketplace (read only), and each change of a kit (yours or the default kit)
    ("GET", "/api/hosts/ct1/marketplaces", None, ["plugins", "marketplaces", "--json"]),
    ("POST", "/api/hosts/ct1/kits/team/enable-plugin", {"plugin": "lint@acme", "agent": "claude", "confirm": True},
     ["kits", "enable-plugin", "--agent=claude", "--", "team", "lint@acme"]),
    ("POST", "/api/hosts/ct1/kits/team/disable-plugin", {"plugin": "@scope/pkg", "agent": "opencode", "confirm": True},
     ["kits", "disable-plugin", "--agent=opencode", "--", "team", "@scope/pkg"]),
    ("POST", "/api/hosts/ct1/kits/team/remove-marketplace", {"marketplace": "acme", "with_plugins": True,
                                                              "confirm": True},
     ["kits", "remove-marketplace", "--with-plugins", "--", "team", "acme"]),
    ("POST", "/api/hosts/ct1/kits/team/import-marketplace", {"marketplace": "cx", "from": "codex", "confirm": True},
     ["kits", "import-marketplace", "--from=codex", "--", "team", "cx"]),
    ("POST", "/api/hosts/ct1/kits/team/import-marketplace", {"marketplace": "acme", "with_plugins": True,
                                                              "confirm": True},
     ["kits", "import-marketplace", "--with-plugins", "--", "team", "acme"]),
    ("POST", "/api/hosts/ct1/kits/default/add-plugin", {"plugin": "egm@sandbox-ai", "confirm": True},
     ["kits", "add-plugin", "--", "default", "egm@sandbox-ai"]),
    ("POST", "/api/hosts/ct1/kits/default/remove-marketplace", {"marketplace": "claude-plugins-official",
                                                                 "confirm": True},
     ["kits", "remove-marketplace", "--", "default", "claude-plugins-official"]),
    # management: rename, a start's history, gc (preview, then confirmed), untaint, answers given before
    ("POST", "/api/hosts/ct1/starts/web/rename", {"new": "web-2"}, ["rename", "web", "web-2"]),
    ("GET", "/api/hosts/ct1/starts/web/history", None, ["list", "--history", "web", "--json"]),
    ("GET", "/api/hosts/ct1/starts/web/why", None, ["why", "web"]),
    ("GET", "/api/hosts/ct1/gc", None, ["gc", "--dry-run", "--json"]),
    ("GET", "/api/hosts/ct1/gc/30", None, ["gc", "--dry-run", "--json", "--older-than=30"]),
    ("POST", "/api/hosts/ct1/gc", {"older_than": 30, "confirm": True}, ["gc", "--json", "--older-than=30"]),
    ("POST", "/api/hosts/ct1/gc", {"older_than": None, "confirm": True}, ["gc", "--json"]),
    ("POST", "/api/hosts/ct1/net/web/untaint", {"confirm": True}, ["net", "untaint", "web"]),
    ("POST", "/api/hosts/ct1/net/web/resume-writes", {"confirm": True}, ["net", "resume-writes", "web"]),
    ("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "allow", "scope": "always", "confirm": True},
     ["approvals", "allow", "12-3-4", "--scope", "always"]),
    ("GET", "/api/hosts/ct1/approvals-history", None, ["approvals", "history"]),
    ("GET", "/api/hosts/ct1/approvals-history/claude-1", None, ["approvals", "history", "claude-1"]),
    ("POST", "/api/hosts/ct1/remembered/forget", {"project": "/home/u/src/web", "entry": "pypi.org", "confirm": True},
     ["approvals", "forget", "/home/u/src/web", "pypi.org"]),
    ("POST", "/api/hosts/ct1/remembered/forget", {"project": "/home/u/src/web", "entry": "[2001:db8::1]:443",
                                                  "confirm": True},
     ["approvals", "forget", "/home/u/src/web", "[2001:db8::1]:443"]),
    ("POST", "/api/hosts/ct1/secrets/GITEA_TOKEN", {"secret": "glpat-x", "confirm": True},
     ["secrets", "set", "GITEA_TOKEN"]),
    # the Logins page's "Enter the token": stored under the name it suggests (or another), the token on standard
    # input only, never in the arguments; the login then names it
    ("POST", "/api/hosts/ct1/secrets/GIT_TOKEN_GIT_EXAMPLE_ORG", {"secret": "glpat-the-token-itself"},
     ["secrets", "set", "GIT_TOKEN_GIT_EXAMPLE_ORG"]),
    ("POST", "/api/hosts/ct1/secrets/TESTPYPI_TOKEN", {"secret": "pypi-" + "A" * 200},
     ["secrets", "set", "TESTPYPI_TOKEN"]),
    ("DELETE", "/api/hosts/ct1/secrets/GITEA_TOKEN", {"confirm": True}, ["secrets", "delete", "GITEA_TOKEN"]),
    ("GET", "/api/hosts/ct1/secrets", None, ["secrets", "list"]),
    # a limit lower than the current one (here: none now) needs no confirmation
    ("POST", "/api/hosts/ct1/limits/web", {"memory": "999999t"}, ["limits", "web", "--memory=999999t"]),
    # the parity actions: each the CLI command of the same name, every value as --flag=VALUE or after the options
    ("GET", "/api/hosts/ct1/projects", None, ["wizard", "trust", "--list", "--json"]),
    ("POST", "/api/hosts/ct1/projects/review", {"path": "/home/u/my web/.sandbox-ai.json"},
     ["wizard", "trust", "/home/u/my web/.sandbox-ai.json", "--show", "--json"]),
    ("POST", "/api/hosts/ct1/projects/forget", {"path": "/home/u/web/.sandbox-ai.json", "confirm": True},
     ["wizard", "forget", "/home/u/web/.sandbox-ai.json"]),
    ("GET", "/api/hosts/ct1/mcp", None, ["mcp", "list", "--json"]),
    ("POST", "/api/hosts/ct1/mcp/files/start", {}, ["mcp", "start", "--json", "files"]),
    ("POST", "/api/hosts/ct1/mcp/files/start", {"backend": "bwrap", "vpn": "home"},
     ["mcp", "start", "--backend=bwrap", "--vpn=home", "--json", "files"]),
    ("POST", "/api/hosts/ct1/mcp/files/start", {"for": "web", "restart": True, "confirm": True},
     ["mcp", "start", "--for=web", "--json", "--restart", "files"]),
    ("POST", "/api/hosts/ct1/mcp/files/stop", {"confirm": True}, ["mcp", "stop", "files"]),
    ("POST", "/api/hosts/ct1/mcp/files/remove", {"confirm": True}, ["mcp", "remove", "files", "--yes", "--json"]),
    ("POST", "/api/hosts/ct1/mcp-catalog", {}, ["mcp", "catalog", "--json"]),
    ("POST", "/api/hosts/ct1/mcp-catalog", {"catalogs": ["/home/u/catalog.json", "https://example.org/c.json"]},
     ["mcp", "catalog", "--json", "--catalog=/home/u/catalog.json", "--catalog=https://example.org/c.json"]),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "hub:binwalk", "as": "bw", "mounts": [
        {"target": "/mnt/samples", "host": "/home/u/samples", "mode": "ro"}], "env": ["VT_KEY"], "network": "full",
        "memory": "2g", "pids": 256, "no_pull": True, "backend": "both", "vpn": "home"},
     ["mcp", "add", "--as=bw", "--mount=/mnt/samples=/home/u/samples:ro", "--env=VT_KEY", "--network=full",
      "--memory=2g", "--pids=256", "--no-pull", "--backend=both", "--vpn=home", "hub:binwalk"]),
    # the network in the agents' words (2026-11-24): sent as every sandbox-ai takes it (an older host too)
    ("POST", "/api/hosts/ct1/mcp", {"entry": "hub:binwalk", "network": "offline"},
     ["mcp", "add", "--network=none", "hub:binwalk"]),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "web-fetch", "network": "egress-all"},
     ["mcp", "add", "--network=full", "web-fetch"]),
    # the variables as `mcp add --env` takes them: NAME, NAME=VALUE (nothing of a secret's), NAME@SECRET
    ("POST", "/api/hosts/ct1/mcp", {"entry": "gowitness", "env": ["ALLOW_PRIVATE_TARGETS=1", "TOKEN@my_token",
                                                                  "LABEL=a value with spaces", "EMPTY="]},
     ["mcp", "add", "--env=ALLOW_PRIVATE_TARGETS=1", "--env=TOKEN@my_token", "--env=LABEL=a value with spaces",
      "--env=EMPTY=", "gowitness"]),
    ("GET", "/api/hosts/ct1/git-logins", None, ["git-logins", "list", "--json"]),
    ("POST", "/api/hosts/ct1/git-logins", {"url": "http://localhost:3080", "secret": "GITEA", "user": "u.1",
                                            "confirm": True},
     ["git-logins", "add", "--secret=GITEA", "--user=u.1", "http://localhost:3080"]),
    ("POST", "/api/hosts/ct1/git-logins/remove", {"url": "https://git.example.org", "confirm": True},
     ["git-logins", "remove", "https://git.example.org"]),
    ("POST", "/api/hosts/ct1/git-logins/check", {}, ["git-logins", "check"]),
    ("POST", "/api/hosts/ct1/git-logins/check", {"url": "https://git.example.org"},
     ["git-logins", "check", "https://git.example.org"]),
    ("GET", "/api/hosts/ct1/publish-logins", None, ["publish-logins", "list", "--json"]),
    ("GET", "/api/hosts/ct1/publish-logins/kinds", None, ["publish-logins", "kinds"]),
    ("GET", "/api/hosts/ct1/login-status", None, ["login", "--status"]),  # review 5 W6
    ("GET", "/api/hosts/ct1/login-overview", None, ["login", "--status", "--json"]),  # every login (2026-12-30)
    ("POST", "/api/hosts/ct1/publish-logins", {"kind": "npm", "secret": "NPM_TOKEN", "url": "https://npm.example.org"},
     ["publish-logins", "add", "--secret=NPM_TOKEN", "--url=https://npm.example.org", "npm"]),
    ("POST", "/api/hosts/ct1/publish-logins/pypi/remove", {"confirm": True}, ["publish-logins", "remove", "pypi"]),
    ("POST", "/api/hosts/ct1/publish-logins/check", {"kind": "crates"}, ["publish-logins", "check", "crates"]),
    ("GET", "/api/hosts/ct1/identities", None, ["identities", "list", "--json"]),
    ("GET", "/api/hosts/ct1/identities/work", None, ["identities", "show", "--json", "work"]),
    ("POST", "/api/hosts/ct1/identities", {"identity": "work", "name": "Ann Example", "email": "ann@example.org",
                                            "description": "-the work account"},
     ["identities", "add", "--name=Ann Example", "--email=ann@example.org", "--description=-the work account", "work"]),
    ("POST", "/api/hosts/ct1/identities/work", {"email": "ann@example.com"},
     ["identities", "set", "--email=ann@example.com", "work"]),
    ("POST", "/api/hosts/ct1/identities/work/login", {"url": "https://github.com", "secret": "GH_WORK", "user": "ann"},
     ["identities", "login", "--secret=GH_WORK", "--user=ann", "work", "https://github.com"]),
    ("POST", "/api/hosts/ct1/identities/work/publish", {"kind": "pypi", "secret": "PYPI_WORK"},
     ["identities", "publish", "--secret=PYPI_WORK", "work", "pypi"]),
    ("POST", "/api/hosts/ct1/identities/work/logout", {"url": "https://github.com", "confirm": True},
     ["identities", "logout", "work", "https://github.com"]),
    ("POST", "/api/hosts/ct1/identities/work/unpublish", {"kind": "pypi", "confirm": True},
     ["identities", "unpublish", "work", "pypi"]),
    ("POST", "/api/hosts/ct1/identities-check", {}, ["identities", "check"]),
    ("POST", "/api/hosts/ct1/identities-check", {"identity": "work"}, ["identities", "check", "work"]),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow": ["192.0.2.0/24", "2001:db8::1"], "presets": ["pypi", "kernel-org"],
                                        "nameservers": ["192.0.2.53"], "keep": True, "confirm": True,
                                        "git_login": {"url": "https://git.example.org", "kind": "file",
                                                      "ref": "/home/u/.config/git-token"}},
     ["net", "allow", "web", "--allow=192.0.2.0/24", "--allow=2001:db8::1", "--allow-pypi", "--allow-kernel-org",
      "--nameserver=192.0.2.53", "--git-token-file=https://git.example.org=/home/u/.config/git-token", "--keep"]),
    ("POST", "/api/hosts/ct1/net/web", {"op": "revoke", "presets": ["npm"]}, ["net", "revoke", "web", "--allow-npm"]),
    # an "All ports" row's Revoke (review 5 W6)
    ("POST", "/api/hosts/ct1/net/web", {"op": "revoke", "allow": ["10.0.0.0/24"]}, ["net", "revoke", "web", "--allow=10.0.0.0/24"]),
    ("POST", "/api/hosts/ct1/net/web/keep", {"all": True, "confirm": True}, ["net", "show", "web", "--keep-all"]),
    ("GET", "/api/hosts/ct1/starts/all", None, ["list", "--all", "--json"]),
    ("POST", "/api/hosts/ct1/starts/web/stop", {"wait": 90, "confirm": True}, ["stop", "web", "--wait=90"]),
    ("POST", "/api/hosts/ct1/starts/web/resume", {"workspaces": ["/home/u/lib"], "mounts": [
        {"source": "/home/u/data", "destination": "/mnt/data", "mode": "ro"}], "mcp": ["files"], "confirm": True},
     ["resume", "--workspace=/home/u/lib", "--mount=/home/u/data:/mnt/data:ro", "--mcp=files", "web"]),
    ("GET", "/api/hosts/ct1/presets/development", None, ["presets", "show", "--json", "development"]),
    ("POST", "/api/hosts/ct1/presets/hardware-analysis/check", {"values": {"device": "/dev/ttyUSB0", "port": ""},
                                                                 "agent": "codex"},
     ["presets", "check", "--value=device=/dev/ttyUSB0", "--agent=codex", "hardware-analysis"]),
    ("GET", "/api/hosts/ct1/preset-dirs", None, ["presets", "dirs", "list", "--json"]),
    ("POST", "/api/hosts/ct1/preset-dirs", {"directory": "/home/u/presets", "confirm": True},
     ["presets", "dirs", "add", "/home/u/presets"]),
    ("POST", "/api/hosts/ct1/preset-dirs/remove", {"directory": "/home/u/presets"},
     ["presets", "dirs", "remove", "/home/u/presets"]),
    ("GET", "/api/hosts/ct1/canaries/claude-1/list", None, ["canaries", "list", "claude-1", "--json"]),
    ("GET", "/api/hosts/ct1/kits/team", None, ["kits", "show", "--json", "--", "team"]),
    ("POST", "/api/hosts/ct1/kits/team/add-hook", {"file": "/home/u/hooks/guard.sh", "as": "guard.sh",
                                                   "event": "PreToolUse", "matcher": "Bash|Write", "timeout": 30,
                                                   "agents": ["claude"], "confirm": True},
     ["kits", "add-hook", "--agent=claude", "--as=guard.sh", "--event=PreToolUse", "--matcher=Bash|Write",
      "--timeout=30", "--", "team", "/home/u/hooks/guard.sh"]),
    ("POST", "/api/hosts/ct1/kits/team/remove-hook", {"file": "guard.sh", "confirm": True},
     ["kits", "remove-hook", "--", "team", "guard.sh"]),
    ("GET", "/api/hosts/ct1/llm/gpu", None, ["llm", "show", "gpu", "--json"]),
    ("POST", "/api/hosts/ct1/llm", {"name": "gw", "kind": "openai-compatible", "url": "https://gw.example.org",
                                    "header_secrets": [{"header": "X-Gateway-Key", "secret": "GW_KEY"}],
                                    "ca": "/home/u/ca.pem", "vpn": "home", "anthropic": True, "replace": True,
                                    "confirm": True},
     ["llm", "add", "gw", "--kind", "openai-compatible", "--url", "https://gw.example.org",
      "--header-secret=X-Gateway-Key=GW_KEY", "--ca=/home/u/ca.pem", "--vpn=home", "--anthropic", "--replace"]),
    ("GET", "/api/hosts/ct1/vpn/home", None, ["vpn", "show", "home", "--json"]),
    ("POST", "/api/hosts/ct1/vpn", {"name": "tor", "kind": "tor", "bridge_secret": "TOR_BRIDGES", "exit_country": "de,nl"},
     ["vpn", "add", "tor", "--tor", "--bridge-secret=TOR_BRIDGES", "--exit-country=de,nl"]),
    ("POST", "/api/hosts/ct1/vpn", {"name": "ts", "kind": "tailscale", "hostname": "box-1", "ephemeral": True,
                                    "tailnet_allow": ["100.64.0.0/10"], "dns": ["100.100.100.100"],
                                    "check_urls": ["https://ip.example.org"], "provider": "mine", "force": True,
                                    "no_dns_probe": True, "confirm": True},
     ["vpn", "add", "ts", "--tailscale", "--dns=100.100.100.100", "--check-url=https://ip.example.org",
      "--provider=mine", "--no-dns-probe", "--force", "--ephemeral", "--hostname=box-1",
      "--tailnet-allow=100.64.0.0/10"]),
    ("POST", "/api/hosts/ct1/vpn", {"name": "mv", "kind": "mullvad", "secret": "MULLVAD", "no_ipv6": True},
     ["vpn", "add", "mv", "--mullvad", "--account-secret=MULLVAD", "--no-ipv6"]),
    ("POST", "/api/hosts/ct1/logs", {"project": "/home/u/src/web"}, ["logs", "--json", "--project=/home/u/src/web"]),
    ("POST", "/api/hosts/ct1/logs", {"directory": "/home/u/.local/state/sandbox-ai/logs/web"},
     ["logs", "--json", "/home/u/.local/state/sandbox-ai/logs/web"]),
    ("POST", "/api/hosts/ct1/privacy-check", {"paths": ["/home/u/src/web"], "rules_dir": "/home/u/rules",
                                              "project": "web", "all": True},
     ["privacy-check", "--json", "--rules-dir=/home/u/rules", "--project=web", "--all", "/home/u/src/web"]),
    ("POST", "/api/hosts/ct1/activity", {"tail": 50, "kinds": ["tool", "network"], "grep": "-rf", "since": "2h",
                                         "run": "claude-1", "session": "web"},
     ["activity", "--json", "--tail=50", "--kind=tool", "--kind=network", "--grep=-rf", "--since=2h", "--session=web",
      "claude-1"]),
    # where it is read (review 5 W3/W6): a session, a project, a log directory, a sandbox HOME
    ("POST", "/api/hosts/ct1/activity", {"tail": 10, "session": "web"}, ["activity", "--json", "--tail=10", "--session=web"]),
    ("POST", "/api/hosts/ct1/activity", {"project": "/srv/p"}, ["activity", "--json", "--tail=200", "--project=/srv/p"]),
    ("POST", "/api/hosts/ct1/activity", {"log_dir": "/srv/logs", "run": "claude-1"},
     ["activity", "--json", "--tail=200", "--log-dir=/srv/logs", "claude-1"]),
    ("POST", "/api/hosts/ct1/activity", {"home": "/srv/h"}, ["activity", "--json", "--tail=200", "--home=/srv/h"]),
    ("GET", "/api/hosts/ct1/doctor/bwrap", None, ["doctor", "--json", "--backend=bwrap"]),
    ("GET", "/api/hosts/ct1/version", None, ["version", "--verbose"]),
    ("GET", "/api/hosts/ct1/images", None, ["images", "--json"]),
    ("GET", "/api/hosts/ct1/demo-device", None, ["demo-device", "status"]),
    ("POST", "/api/hosts/ct1/demo-device/start", {"port": 5555}, ["demo-device", "start", "--port=5555"]),
    ("POST", "/api/hosts/ct1/demo-device/stop", {}, ["demo-device", "stop"]),
])
def test_each_action_is_one_fixed_command(logged_in, method, path, data, args):
    status, out = logged_in(method, path, data)
    assert status == 200, out
    if args[:2] in (["net", "allow"], ["net", "revoke"]):  # (asked for its structured answer: live refusal, R06)
        args = [*args, "--json"]
    assert logged_in.runner.calls[-1][1] == args and logged_in.runner.calls[-1][0] == path.split("/")[3]


def test_every_login_of_every_host_is_asked_from_here_and_an_older_host_is_said(logged_in):
    """The logins page's Every login on every host: `login --status --all-hosts --json` on this machine (it asks the
    hosts); one host's Every login from an older sandbox-ai there (no "logins"): marked older, its update offered."""
    logged_in.runner.answers[("login", "--status", "--all-hosts")] = (0, json.dumps({
        "hosts": [{"host": "local"}, {"host": "nas", "error": "ssh: refused", "code": "unreachable"}],
        "logins": [{"host": "local", "agent": "claude", "where": "central", "use": "in use"}]}), "")
    status, out = logged_in("GET", "/api/login-overview")
    assert status == 200 and out["hosts"][1]["code"] == "unreachable", out
    assert logged_in.runner.calls[-1][:2] == ("local", ["login", "--status", "--all-hosts", "--json"])
    status, out = logged_in("GET", "/api/hosts/ct1/login-overview")
    assert status == 200 and out["older"] is True and out["logins"] == []


def test_what_wins_over_a_sessions_login_file_is_taken_out_after_a_confirmation(logged_in):
    """A token in a session's ~/.claude/settings.json (user 2026-12-30, l4mp3): the logins page's Take the token out…
    is `login give RUN claude --unshadow --yes --restart --json` there, asked first (login-unshadow)."""
    status, out = logged_in("POST", "/api/hosts/ct1/session-logins/unshadow", {"run": "l4mp3", "agent": "claude"})
    assert status == 400 and out.get("confirm") == "login-unshadow", out
    status, out = logged_in("POST", "/api/hosts/ct1/session-logins/unshadow", {"run": "l4mp3", "agent": "claude",
                                                                               "restart": True, "confirm": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["login", "give", "l4mp3", "claude", "--unshadow", "--yes",
                                                  "--restart", "--json"])


def test_a_named_login_is_given_by_its_name_and_a_bad_name_is_refused(logged_in):
    """Named logins (coordinator 2026-12-30): Login… on a start's row offers each login kept with `login claude --name
    NAME` (/session-logins "named"); given, it is `login give RUN claude --name=NAME`, asked first as every give."""
    status, out = logged_in("POST", "/api/hosts/ct1/session-logins/give", {"run": "web", "agent": "claude",
                                                                           "login": "work", "check_only": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["login", "give", "web", "claude", "--name=work", "--dry-run",
                                                  "--json"])
    for bad in ("../x", "Work", "-x", 5):
        status, out = logged_in("POST", "/api/hosts/ct1/session-logins/give", {"run": "web", "agent": "claude",
                                                                               "login": bad, "check_only": True})
        assert status == 400 and "login is the name" in out["error"], (bad, out)
    status, out = logged_in("POST", "/api/hosts/ct1/session-logins/give", {"run": "web", "login": "work",
                                                                           "from_session": "x", "check_only": True})
    assert status == 400


@pytest.mark.parametrize("method, path, data, status", [
    ("GET", "/api/hosts/Bad;id/starts", None, 400),
    ("GET", "/api/hosts/ct1/nothing", None, 404),
    ("PUT", "/api/hosts/ct1/starts", None, 405),
    ("POST", "/api/hosts/ct1/starts/--all/stop", {}, 400),
    ("POST", "/api/hosts/ct1/starts/web/delete", {}, 400),
    # what ends or weakens something needs its confirmation (the page asks first)
    ("POST", "/api/hosts/ct1/starts/web/stop", {}, 400),
    ("POST", "/api/hosts/ct1/starts/web/stop", {"confirm": "yes"}, 400),
    ("POST", "/api/hosts/ct1/starts/web/delete", {"confirm": 1}, 400),
    ("GET", "/api/hosts/ct1/starts/--all/review", None, 400),
    ("GET", "/api/hosts/ct1/starts/-h/review", None, 400),
    ("POST", "/api/hosts/ct1/starts/web/review", {}, 405),
    ("POST", "/api/hosts/ct1/approvals/1-2", {"decision": "deny", "no_open": True}, 400),
    ("POST", "/api/hosts/ct1/approvals/1-2", {"decision": "allow", "no_open": "yes"}, 400),
    # host and keep: true or false, with all_of_kind, and keep with host
    ("POST", "/api/hosts/ct1/approvals/1-2", {"decision": "allow", "host": True}, 400),
    ("POST", "/api/hosts/ct1/approvals/1-2", {"decision": "allow", "all_of_kind": True, "keep": True}, 400),
    ("POST", "/api/hosts/ct1/approvals/1-2", {"decision": "allow", "all_of_kind": True, "host": "yes"}, 400),
    ("POST", "/api/hosts/ct1/approvals/1-2", {"decision": "allow", "all_of_kind": True, "host": True, "keep": 1}, 400),
    ("POST", "/api/hosts/ct1/approvals/-x", {"decision": "allow", "no_open": True}, 400),
    ("POST", "/api/hosts/ct1/defaults", {"key": "mode", "value": "open"}, 400),  # (the weakest: unread; lax may be a step up)
    ("POST", "/api/hosts/ct1/defaults", {"key": "telemetry", "value": "on"}, 400),
    ("POST", "/api/hosts/ct1/defaults", {"key": "telemetry", "value": "on", "confirm": True}, 400),  # always off
    ("POST", "/api/hosts/ct1/defaults", {"key": "canaries", "value": []}, 400),
    ("POST", "/api/hosts/ct1/defaults", {"key": "canaries", "value": ["none"]}, 400),
    ("POST", "/api/hosts/ct1/defaults", {"key": "canaries", "value": "none"}, 400),
    ("POST", "/api/hosts/ct1/defaults", {"key": "canaries", "value": 3}, 400),
    ("POST", "/api/hosts/ct1/defaults", {"key": "canaries", "value": False}, 400),
    ("POST", "/api/hosts/ct1/defaults", {"key": "canaries", "value": False, "confirm": 1}, 400),
    ("POST", "/api/hosts/ct1/limits/web", {"memory": "none"}, 400),
    ("POST", "/api/hosts/ct1/limits/web", {"memory": "8g", "pids": "none"}, 400),
    ("POST", "/api/hosts/ct1/limits/web", {"cpus": "none", "confirm": "yes"}, 400),
    ("GET", "/api/hosts/ct1/limits/--all", None, 400),
    ("GET", "/api/hosts/ct1/limits/-h", None, 400),
    ("POST", "/api/hosts/ct1/starts/web/exec", {}, 404),
    ("POST", "/api/hosts/ct1/approvals/a b", {"decision": "allow"}, 400),
    # Regression: an id with a leading "-" reached the host, read there as an option (-h answered with the help).
    ("POST", "/api/hosts/ct1/approvals/--scope", {"decision": "allow", "scope": "always"}, 400),
    ("POST", "/api/hosts/ct1/approvals/-h", {"decision": "deny", "scope": "once"}, 400),
    ("POST", "/api/hosts/ct1/approvals/1-2", {"decision": "maybe"}, 400),
    ("POST", "/api/hosts/ct1/approvals/1-2", {"decision": "allow", "scope": "forever"}, 400),
    ("POST", "/api/hosts/ct1/llm", {"name": "--replace", "kind": "lmstudio", "url": "http://x"}, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "anthropic", "url": "https://x.example.org"}, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama"}, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "vllm", "url": "https://x.example.org", "ca_of": "--ca=/etc/x"}, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": "http://93.184.216.34:11434",
                                            "api_key_secret": "K", "insecure_http": True}, 400),  # not confirmed
    ("POST", "/api/hosts/ct1/llm-models", {"url": "https://x.example.org"}, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": "--json"}, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": "ftp://x.example.org"}, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": "http://x.example.org/v1?a=b"}, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": "http://u:p@x.example.org"}, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": "http://x.example.org;id"}, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": f"http://x.example.org/{'a' * 300}"}, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": 11434}, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": "http://x.example.org", "ca": "ca.pem"}, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": "http://x.example.org", "ca": "/x/../ca.pem"}, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": "http://x.example.org",
                                            "api_key_secret": "sk-the-key-itself"}, 400),
    ("GET", "/api/hosts/ct1/llm-models", None, 405),
    ("GET", "/api/hosts/ct1/llm/--json/status", None, 400),
    ("POST", "/api/hosts/ct1/llm-models", {"kind": "ollama", "url": "http://x.example.org", "status": "yes"}, 400),
    ("POST", "/api/hosts/ct1/llm", {"name": "a", "kind": "lmstudio", "url": "http://x", "model": "-x"}, 400),
    ("POST", "/api/hosts/ct1/llm/a/check", {"agent": "bash"}, 400),
    ("POST", "/api/hosts/ct1/defaults", {"key": "--x", "value": 1}, 400),
    # only the keys of defaults.json (agent_sandbox.DEFAULTS_KEYS), not even with a confirmation
    ("POST", "/api/hosts/ct1/defaults", {"key": "version", "value": 2, "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/defaults", {"key": "made_up", "value": 1, "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": ["-_x.org"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/remembered/forget", {"project": "/a", "entry": "-_x.org", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/llm", {"name": "a", "kind": "lmstudio", "url": "http://x", "api_key_secret": "sk-x"}, 400),
    ("POST", "/api/hosts/ct1/llm", {"name": "a", "kind": "lmstudio", "url": "http://x",
                                    "api_key_secret": "--header-secret"}, 400),
    ("POST", "/api/hosts/ct1/mcp/files/attach", {"start": "web"}, 400),
    ("POST", "/api/hosts/ct1/mcp/files/attach", {"start": "web", "restart": True}, 400),
    ("POST", "/api/hosts/ct1/kits/team/add-plugin", {"plugin": "egm@sandbox-ai"}, 400),
    ("POST", "/api/hosts/ct1/kits/team/add-skill", {"path": "/x", "create": True}, 400),
    ("POST", "/api/hosts/ct1/kits/team/add-marketplace", {"marketplace": "tools", "source": "o/r"}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow"}, 400),  # nothing to change
    ("POST", "/api/hosts/ct1/net/web", {"op": "drop", "dns": True}, 400),
    ("POST", "/api/hosts/ct1/net/--all", {"op": "allow", "dns": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": ["-x"]}, 400),
    # several in one value (commas or spaces): one bad item refuses the whole request
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": ["a.example b!.example"]}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": ["pypi.org,-x"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_tcp": ["10.0.0.5:22,nonsense"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow": ["10.0.0.0/8 example.org"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": [" ".join(f"h{i}.example" for i in range(33))],
                                        "confirm": True}, 400),
    *[("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": [bad]}, 400)
      for bad in ("*.org", "*", "*.", "**.example.org", "a.*.example.org", "*.-x.org", "*.example.org.",
                  "*.example.123", "*.exa mple.org", "*example.org", "-*.example.org")],
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_tcp": ["192.0.2.9"]}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_udp": ["snmp.example:161"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_udp": ["192.0.2.9:161;--x"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "host_ports": [0]}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "host_ports": ["3000"]}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "host_ports": [True]}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "git_login": {"url": "http://x", "kind": "file",
                                                                     "ref": "/etc/shadow"}}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "git_login": {"url": "http://x", "kind": "env",
                                                                     "ref": "glpat-the-token-itself"}}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "git_login": {"url": "-x", "kind": "env", "ref": "A"}}, 400),
    # workspaces, devices, limits of a running sandbox: nothing that could be read as an option, every widening
    # one confirmed
    ("GET", "/api/hosts/ct1/workspaces/--all", None, 400),
    ("POST", "/api/hosts/ct1/workspaces/-h", {"directory": "/x", "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"directory": "relative/dir", "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"directory": "--ro", "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"directory": "/home/u/../../etc", "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"directory": "/home/u/a\nb", "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"directory": "/home/u/src"}, 400),  # writable, not confirmed
    ("POST", "/api/hosts/ct1/workspaces/web", {"directory": "/home/u/src", "read_only": False,
                                               "confirm": "yes"}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"directory": "/home/u/src", "read_only": "true"}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"directory": ["/a", "/b"], "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web/remove", {"workspace": "--force"}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web/remove", {"workspace": "-h"}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web/remove", {"workspace": ""}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web/remove", {"workspace": "a/b"}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web/remove", {"workspace": "other", "force": True}, 400),  # not confirmed
    ("POST", "/api/hosts/ct1/workspaces/web/remove", {"workspace": "other", "force": "yes", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web/drop", {"workspace": "other"}, 404),
    ("GET", "/api/hosts/ct1/devices/-x", None, 400),
    ("POST", "/api/hosts/ct1/devices/web", {"device": "/dev/ttyUSB0"}, 400),  # not confirmed
    ("POST", "/api/hosts/ct1/devices/web", {"device": "/dev/ttyUSB0", "confirm": 1}, 400),
    ("POST", "/api/hosts/ct1/devices/web", {"device": "/etc/shadow", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/devices/web", {"device": "/dev/../etc/shadow", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/devices/web", {"device": "/dev/", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/devices/web", {"device": "--gpu", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/devices/web", {"device": "usb:2e8a", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/devices/web", {"device": "usb:2e8a:000a:with space", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/devices/web/remove", {"device": "-3"}, 400),
    ("POST", "/api/hosts/ct1/devices/web/remove", {"device": 3}, 400),
    ("POST", "/api/hosts/ct1/devices/web/remove", {"device": "all"}, 400),
    ("POST", "/api/hosts/ct1/limits/web", {}, 400),  # nothing to change
    ("POST", "/api/hosts/ct1/limits/web", {"memory": "-1"}, 400),
    ("POST", "/api/hosts/ct1/limits/web", {"memory": "8 g"}, 400),
    ("POST", "/api/hosts/ct1/limits/web", {"cpus": 2}, 400),
    ("POST", "/api/hosts/ct1/limits/web", {"pids": "--memory=none"}, 400),
    ("POST", "/api/hosts/ct1/limits/web", {"memory": "unlimited"}, 400),
    ("POST", "/api/hosts/ct1/limits/--all", {"memory": "8g"}, 400),
    ("DELETE", "/api/hosts/ct1/limits/web", None, 405),
    ("POST", "/api/approvals", {}, 405),
    ("POST", "/api/hosts/ct1/vpn", {"name": "Home", "kind": "wireguard", "file": "/x"}, 400),
    ("POST", "/api/hosts/ct1/vpn", {"name": "home", "kind": "ipsec"}, 400),
    ("POST", "/api/hosts/ct1/vpn", {"name": "home", "kind": "wireguard", "file": "relative.conf"}, 400),
    ("POST", "/api/hosts/ct1/vpn", {"name": "home", "kind": "wireguard", "file": "/x", "secret": "K"}, 400),
    ("POST", "/api/hosts/ct1/vpn", {"name": "ts", "kind": "tailscale", "secret": "tskey-auth-the-key-itself"}, 400),
    ("POST", "/api/hosts/ct1/vpn", {"name": "ts", "kind": "tailscale", "location": "se"}, 400),
    ("POST", "/api/hosts/ct1/vpn", {"name": "ts", "kind": "tailscale", "login_server": "http://hs"}, 400),
    ("POST", "/api/hosts/ct1/vpn/--all/check", {}, 400),
    ("DELETE", "/api/hosts/ct1/vpn/a%20b", None, 400),
    ("POST", "/api/hosts/ct1/kits", {"name": "-rf"}, 400),
    ("POST", "/api/hosts/ct1/kits", {"name": "default"}, 400),
    ("POST", "/api/hosts/ct1/kits", {"name": "team", "agents": ["bash"]}, 400),
    ("POST", "/api/hosts/ct1/kits/team/add-skill", {"path": "relative/skill"}, 400),
    ("POST", "/api/hosts/ct1/kits/team/add-skill", {"path": "/x", "as": "../up"}, 400),
    ("POST", "/api/hosts/ct1/kits/--yes/add-skill", {"path": "/x"}, 400),
    ("POST", "/api/hosts/ct1/kits/team/new-skill", {"skill": "Bad Name"}, 400),
    ("POST", "/api/hosts/ct1/kits/team/new-skill", {"skill": "ok", "description": "two\nlines"}, 400),
    ("POST", "/api/hosts/ct1/kits/team/add-plugin", {"plugin": "a b"}, 400),
    ("POST", "/api/hosts/ct1/kits/team/add-plugin", {"plugin": "-x"}, 400),
    ("POST", "/api/hosts/ct1/kits/team/add-skill", {"path": "/x", "create": "yes"}, 400),
    ("POST", "/api/hosts/ct1/kits/team/trust-hooks", {}, 404),
    ("POST", "/api/hosts/ct1/kits/default/add-skill", {"path": "/x", "confirm": True}, 400),  # plugins only
    ("POST", "/api/hosts/ct1/kits/default/add-plugin", {"plugin": "egm@sandbox-ai", "create": True,
                                                        "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/kits/built-in/add-plugin", {"plugin": "egm@sandbox-ai", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/kits/team/enable-plugin", {"plugin": "lint@acme"}, 400),  # asked first
    ("POST", "/api/hosts/ct1/kits/team/disable-plugin", {"plugin": "lint@acme"}, 400),
    ("POST", "/api/hosts/ct1/kits/team/remove-marketplace", {"marketplace": "acme"}, 400),
    ("POST", "/api/hosts/ct1/kits/team/import-marketplace", {"marketplace": "acme"}, 400),
    ("POST", "/api/hosts/ct1/kits/team/import-marketplace", {"marketplace": "acme", "from": "opencode",
                                                              "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/kits/team/import-marketplace", {"marketplace": "-x", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/kits/team/remove-marketplace", {"marketplace": "acme", "with_plugins": "yes",
                                                              "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/kits/team/disable-plugin", {"plugin": "-rf", "confirm": True}, 400),
    ("DELETE", "/api/hosts/ct1/kits/team", None, 400),
    # what widens or removes, without its confirmation (W4, W7)
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "dns": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": ["*.example.org"], "confirm": "yes"}, 400),
    # (an answer, "always" included, is given as clicked: no confirmation - the page offers Undo; user 2026-11-17)
    ("POST", "/api/hosts/ct1/approvals/-x/ask-again", {}, 400),
    ("DELETE", "/api/hosts/ct1/vpn/home", None, 400),
    ("DELETE", "/api/hosts/ct1/llm/lmstudio", {}, 400),
    ("POST", "/api/hosts/ct1/kits/team/remove-skill", {"skill": "notes"}, 400),
    ("POST", "/api/hosts/ct1/kits/team/remove-plugin", {"plugin": "egm@sandbox-ai", "confirm": "true"}, 400),
    ("POST", "/api/hosts/ct1/net/web/untaint", {}, 400),
    ("POST", "/api/hosts/ct1/net/--all/untaint", {"confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web/resume-writes", {}, 400),
    ("POST", "/api/hosts/ct1/net/--all/resume-writes", {"confirm": True}, 400),
    ("POST", "/api/hosts/ct1/gc", {}, 400),
    ("POST", "/api/hosts/ct1/gc", {"older_than": -1, "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/gc", {"older_than": "--dry-run", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/gc", {"older_than": True, "confirm": True}, 400),
    ("GET", "/api/hosts/ct1/gc/-1", None, 400),
    ("GET", "/api/hosts/ct1/gc/123456", None, 400),
    ("GET", "/api/hosts/ct1/gc/1.5", None, 400),
    ("GET", "/api/hosts/ct1/gc/%D9%A3", None, 400),  # an Arabic-Indic 3 is a digit to str.isdigit, not a number here
    ("POST", "/api/hosts/ct1/gc", {"older_than": "1.5", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/gc", {"older_than": 1, "confirm": True, "expected": ["web"]}, 400),
    ("POST", "/api/hosts/ct1/gc", {"older_than": 1, "confirm": True, "expected": {"removed": [3]}}, 400),
    ("DELETE", "/api/hosts/ct1/secrets/GITEA_TOKEN", {}, 400),
    ("POST", "/api/hosts/ct1/remembered/forget", {"project": "/home/u/src/web", "entry": "pypi.org"}, 400),
    ("POST", "/api/hosts/ct1/remembered/forget", {"project": "relative", "entry": "pypi.org", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/remembered/forget", {"project": "-x", "entry": "pypi.org", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/remembered/forget", {"project": "/a/../b", "entry": "pypi.org", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/remembered/forget", {"project": "/a", "entry": "--help", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/remembered/forget", {"project": "/a", "entry": "a b", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/remembered/forget", {"project": "/a", "entry": ["pypi.org"], "confirm": True}, 400),
    # management: every value checked, nothing read as an option
    ("POST", "/api/hosts/ct1/starts/web/rename", {"new": "--all"}, 400),
    ("POST", "/api/hosts/ct1/starts/web/rename", {"new": "a b"}, 400),
    ("POST", "/api/hosts/ct1/starts/web/rename", {}, 400),
    ("POST", "/api/hosts/ct1/starts/-h/rename", {"new": "x"}, 400),
    ("GET", "/api/hosts/ct1/starts/--all/history", None, 400),
    ("GET", "/api/hosts/ct1/approvals-history/--all", None, 400),
    ("GET", "/api/hosts/ct1/secrets/X", None, 405),
    ("POST", "/api/hosts/ct1/secrets/-x", {"secret": "v", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/secrets/1X", {"secret": "v", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/secrets/X", {"secret": "", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/secrets/X", {"secret": "two\nlines", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/secrets/X", {"secret": "x" * 8193, "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/secrets/X", {"secret": 42, "confirm": True}, 400),
    ("DELETE", "/api/hosts/ct1/secrets/a%20b", {"confirm": True}, 400),
    # a host's install: every choice checked before the command line is made
    ("POST", "/api/hosts/ct1/install", {"mode": "system", "prefix": "/opt/../etc", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": "system", "prefix": "/opt/./x", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": "system", "prefix": "opt/sai", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": "system", "prefix": "/opt/x;id", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": "system", "prefix": "/opt//x", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": "system", "prefix": "--help", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": "system", "prefix": ["/opt"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": "user", "prefix": "/opt/sai", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": "user", "version": "0.1.80", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": "user", "source": "here", "version": "0.1.80", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": "user", "source": "download", "version": "1.2; id", "confirm": True},
     400),
    ("POST", "/api/hosts/ct1/install", {"mode": "root", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": "--system", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": ["system"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": "system", "sudo": "yes", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": "user", "source": "ftp", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/install", {"mode": "user", "as": "root", "confirm": True}, 400),
    ("POST", "/api/hosts/local/install", {"mode": "user", "confirm": True}, 400),
    ("POST", "/api/hosts/x;y/install", {"mode": "user", "confirm": True}, 400),
    ("POST", "/api/hosts/nowhere/install", {"mode": "user", "confirm": True}, 404),
    ("DELETE", "/api/hosts/ct1/install", {"confirm": True}, 405),
    # the parity actions: nothing that would be read as an option, nothing unchecked
    ("POST", "/api/hosts/ct1/projects/review", {"path": "relative/.sandbox-ai.json"}, 400),
    ("POST", "/api/hosts/ct1/projects/review", {"path": "-x"}, 400),
    ("POST", "/api/hosts/ct1/projects/review", {"path": "/a/../b/.sandbox-ai.json"}, 400),
    ("POST", "/api/hosts/ct1/projects/trust", {"path": "/a/.sandbox-ai.json", "digest": "A" * 64, "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/projects/trust", {"path": "/a/.sandbox-ai.json", "digest": "--yes", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/projects/trust", {"path": "/a/.sandbox-ai.json", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/projects/trust", {"path": "/a/.sandbox-ai.json", "digest": "a" * 64}, 400),
    ("POST", "/api/hosts/ct1/projects/forget", {"path": "/a/.sandbox-ai.json"}, 400),
    ("POST", "/api/hosts/ct1/mcp/-x/start", {}, 400),
    ("POST", "/api/hosts/ct1/mcp/files/start", {"backend": "docker"}, 400),
    ("POST", "/api/hosts/ct1/mcp/files/start", {"vpn": "--x"}, 400),
    ("POST", "/api/hosts/ct1/mcp/files/start", {"for": "web"}, 400),  # attaches: asked first
    ("POST", "/api/hosts/ct1/mcp/files/start", {"for": "-x", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/mcp/files/start", {"restart": True}, 400),
    ("POST", "/api/hosts/ct1/mcp/files/stop", {}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "--unsigned"}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "unsigned": True}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "unsigned": "yes", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "mounts": [{"target": "/d", "host": "/h", "mode": "rw"}]}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "mounts": [{"target": "/d", "host": "/h=/etc"}]}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "mounts": [{"target": "d", "host": "/h"}]}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "env": ["sk-the-value"]}, 400),
    # a value is checked as `mcp add` checks it: never a secret's (by its name or its shape), one line, 1024 at most
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "env": ["GITHUB_TOKEN=abc"]}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "env": ["NOTE=gh" + "p_" + "A1b2C3d4" * 5]}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "env": ["X=two\nlines"]}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "env": ["X@not-a-name"]}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "env": ["X=" + "v" * 1025]}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "env": ["SANDBOX_AI_MCP_MOUNTS=[]"]}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "env": ["--catalog=/x"]}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "network": "everything"}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "memory": "-1"}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "pids": "many"}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "catalogs": ["--catalog"]}, 400),
    ("POST", "/api/hosts/ct1/mcp", {"entry": "x", "catalogs": ["http://plain.example.org/c.json"]}, 400),
    ("POST", "/api/hosts/ct1/mcp-catalog", {"catalogs": ["relative.json"]}, 400),
    ("POST", "/api/hosts/ct1/git-logins", {"url": "https://git.example.org", "secret": "glpat-value-itself!"}, 400),
    ("POST", "/api/hosts/ct1/git-logins", {"url": "https://git.example.org", "secret": "T"}, 400),  # asked first
    ("POST", "/api/hosts/ct1/git-logins", {"url": "-x", "secret": "T", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/git-logins", {"url": "https://g.org", "secret": "T", "user": "-u", "confirm": True}, 400),
    # review 5 M4: a server sandbox-ai would refuse is refused here, before any token is stored for it
    ("POST", "/api/hosts/ct1/git-logins", {"url": "http://git.example.org", "secret": "T", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/git-logins", {"url": "http://git.example.org", "secret": "T", "check_only": True}, 400),
    ("POST", "/api/hosts/ct1/git-logins", {"url": "https://bad_host.example.org", "secret": "T", "check_only": True}, 400),
    ("POST", "/api/hosts/ct1/git-logins", {"url": "https://git.example.org", "secret": "T", "check_only": "yes"}, 400),
    ("POST", "/api/hosts/ct1/publish-logins", {"kind": "npm", "secret": "T", "url": "https://npm.example.org:8443", "check_only": True}, 400),
    ("POST", "/api/hosts/ct1/git-logins/remove", {"url": "https://git.example.org"}, 400),
    ("POST", "/api/hosts/ct1/git-logins/check", {"url": "--all"}, 400),
    ("POST", "/api/hosts/ct1/publish-logins", {"kind": "pypi", "secret": "pypi-AgEIcHlwaS5vcmc-the-token-itself"}, 400),
    ("POST", "/api/hosts/ct1/publish-logins", {"kind": "docker", "secret": "T"}, 400),
    ("POST", "/api/hosts/ct1/publish-logins", {"kind": "npm", "secret": "T", "url": "https://npm.example.org/path"}, 400),
    ("POST", "/api/hosts/ct1/publish-logins", {"kind": "npm", "secret": "T", "url": "http://npm.example.org"}, 400),
    ("POST", "/api/hosts/ct1/publish-logins/pypi/remove", {}, 400),
    ("POST", "/api/hosts/ct1/publish-logins/-x/remove", {"confirm": True}, 400),
    ("POST", "/api/hosts/ct1/identities", {"identity": "Work"}, 400),
    ("POST", "/api/hosts/ct1/identities", {"identity": "-w"}, 400),
    ("POST", "/api/hosts/ct1/identities", {"identity": "w", "email": "not an address"}, 400),
    ("POST", "/api/hosts/ct1/identities", {"identity": "w", "name": "two\nlines"}, 400),
    ("POST", "/api/hosts/ct1/identities/work", {}, 400),  # nothing to change
    ("POST", "/api/hosts/ct1/identities/work/login", {"url": "https://github.com", "secret": "ghp_x y"}, 400),
    ("POST", "/api/hosts/ct1/identities/work/publish", {"kind": "maven", "secret": "T"}, 400),
    ("POST", "/api/hosts/ct1/identities/work/logout", {"url": "https://github.com"}, 400),
    ("POST", "/api/hosts/ct1/identities/work/unpublish", {"kind": "pypi"}, 400),
    ("DELETE", "/api/hosts/ct1/identities/work", {}, 400),
    ("DELETE", "/api/hosts/ct1/identities/-x", {"confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow": ["0.0.0.0/99"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow": ["--dns"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "presets": ["everything"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "nameservers": ["dns.example.org"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "presets": ["pypi"]}, 400),  # widens: asked first
    ("POST", "/api/hosts/ct1/net/web", {"op": "revoke", "presets": ["pypi"], "keep": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "presets": ["pypi"], "keep": "yes", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "git_login": {"url": "https://g.org", "kind": "file",
                                                                     "ref": "relative"}, "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "git_login": {"url": "https://g.org", "kind": "file",
                                                                     "ref": "/a/../etc/shadow"}, "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/net/web/keep", {}, 400),
    ("POST", "/api/hosts/ct1/net/-x/keep", {"confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/stop", {"wait": 0, "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/stop", {"wait": "--x", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/resume", {"restart": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/resume", {"workspaces": ["/home/u/lib"]}, 400),
    ("POST", "/api/hosts/ct1/starts/web/resume", {"mcp": ["files"]}, 400),
    ("POST", "/api/hosts/ct1/starts/web/resume", {"mounts": [{"source": "/a", "destination": "/b", "mode": "rw"}]}, 400),
    ("POST", "/api/hosts/ct1/starts/web/resume", {"workspaces": ["relative"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/resume", {"mcp": ["-x"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/resume", {"mounts": [{"source": "/a:b", "destination": "/b"}], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/resume", {"restart": "yes", "confirm": True}, 400),
    # an MCP server while it runs: asked first; one server or one helper, never an option
    ("POST", "/api/hosts/ct1/starts/web/mcp-live", {"server": "files"}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live", {"server": "files", "confirm": "yes"}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live", {"helper": "claude"}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live", {"confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live", {"server": "files", "helper": "claude", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live", {"server": "--restart", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live", {"server": "-h", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live", {"server": "a" * 33, "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live", {"server": ["files"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live", {"helper": "bash", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live", {"helper": "--live", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live", {"helper": ["claude"], "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/--all/mcp-live", {"server": "files", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/-x/mcp-live/remove", {"server": "files", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live/remove", {"server": "files"}, 400),  # cuts its connections: asked
    ("POST", "/api/hosts/ct1/starts/web/mcp-live/remove", {"helper": "codex"}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live/remove", {"server": "--live", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live/remove", {"helper": "gpt", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp-live/remove", {"confirm": True}, 400),
    ("POST", "/api/hosts/ct1/starts/web/mcp/remove", {"server": "files"}, 400),  # asked first
    ("POST", "/api/hosts/ct1/starts/-x/mcp/remove", {"server": "files", "confirm": True}, 400),
    ("GET", "/api/hosts/ct1/starts/web/mcp-live", None, 405),
    # a workspace: a file or folder, a name as --name takes it
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "relative/notes.md", "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "/home/u/../etc", "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "/home/u/a", "directory": "/home/u/a", "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "/home/u/a"}, 400),  # writable: asked first
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "/home/u/a", "name": "x", "read_only": False}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "/home/u/a", "name": "-x", "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "/home/u/a", "name": ".hidden", "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "/home/u/a", "name": "a/b", "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "/home/u/a", "name": "a b", "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "/home/u/a", "name": "a" * 65, "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "/home/u/a", "name": "a\n", "read_only": True}, 400),
    ("POST", "/api/hosts/ct1/workspaces/web", {"path": "/home/u/a", "name": 7, "read_only": True}, 400),
    ("GET", "/api/hosts/ct1/presets/-x", None, 400),
    ("POST", "/api/hosts/ct1/presets/dev/check", {"values": {"--x": "1"}}, 400),
    ("POST", "/api/hosts/ct1/presets/dev/check", {"values": {"a": "two\nlines"}}, 400),
    ("POST", "/api/hosts/ct1/presets/dev/check", {"agent": "bash"}, 400),
    ("POST", "/api/hosts/ct1/preset-dirs", {"directory": "/home/u/presets"}, 400),  # asked first
    ("POST", "/api/hosts/ct1/preset-dirs", {"directory": "relative", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/preset-dirs/remove", {"directory": "-x"}, 400),
    ("GET", "/api/hosts/ct1/canaries/-x/list", None, 400),
    ("POST", "/api/hosts/ct1/canaries/claude-1/tokens", {}, 400),
    ("POST", "/api/hosts/ct1/canaries/claude-1/resume", {}, 400),
    ("POST", "/api/hosts/ct1/canaries/-x/resume", {"confirm": True}, 400),
    ("GET", "/api/hosts/ct1/kits/-x", None, 400),
    ("POST", "/api/hosts/ct1/kits/team/add-hook", {"file": "/home/u/hook.sh"}, 400),  # asked first
    ("POST", "/api/hosts/ct1/kits/team/add-hook", {"file": "hook.sh", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/kits/team/add-hook", {"file": "/h.sh", "event": "--x", "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/kits/team/add-hook", {"file": "/h.sh", "timeout": 0, "confirm": True}, 400),
    ("POST", "/api/hosts/ct1/kits/team/remove-hook", {"file": "guard.sh"}, 400),
    ("POST", "/api/hosts/ct1/kits/team/remove-hook", {"file": "../guard.sh", "confirm": True}, 400),
    ("GET", "/api/hosts/ct1/llm/-x", None, 400),
    ("POST", "/api/hosts/ct1/llm", {"name": "a", "kind": "vllm", "url": "http://x", "insecure_http": True}, 400),
    ("POST", "/api/hosts/ct1/llm", {"name": "a", "kind": "vllm", "url": "http://x", "header_secrets": [
        {"header": "X-Key", "secret": "the value"}]}, 400),
    ("POST", "/api/hosts/ct1/llm", {"name": "a", "kind": "vllm", "url": "http://x", "header_secrets": [
        {"header": "-H", "secret": "K"}]}, 400),
    ("POST", "/api/hosts/ct1/llm", {"name": "a", "kind": "vllm", "url": "http://x", "ca": "ca.pem"}, 400),
    ("POST", "/api/hosts/ct1/llm", {"name": "a", "kind": "vllm", "url": "http://x", "anthropic": "yes"}, 400),
    ("GET", "/api/hosts/ct1/vpn/-x", None, 400),
    ("POST", "/api/hosts/ct1/vpn", {"name": "tor", "kind": "tor", "socks": True}, 400),  # asked first
    ("POST", "/api/hosts/ct1/vpn", {"name": "tor", "kind": "tor", "bridges": "/b", "bridge_secret": "B"}, 400),
    ("POST", "/api/hosts/ct1/vpn", {"name": "tor", "kind": "tor", "exit_country": "germany"}, 400),
    ("POST", "/api/hosts/ct1/vpn", {"name": "home", "kind": "wireguard", "file": "/x", "split": True}, 400),
    ("POST", "/api/hosts/ct1/vpn", {"name": "home", "kind": "wireguard", "file": "/x", "exit_country": "de"}, 400),
    ("POST", "/api/hosts/ct1/vpn", {"name": "home", "kind": "wireguard", "file": "/x", "dns": ["-x"]}, 400),
    ("POST", "/api/hosts/ct1/vpn", {"name": "ts", "kind": "tailscale", "check_urls": ["http://ip.example.org"]}, 400),
    ("POST", "/api/hosts/ct1/logs", {"directory": "--json"}, 400),
    ("POST", "/api/hosts/ct1/logs", {"project": "relative"}, 400),
    ("POST", "/api/hosts/ct1/privacy-check", {}, 400),
    ("POST", "/api/hosts/ct1/privacy-check", {"paths": ["--all"]}, 400),
    ("POST", "/api/hosts/ct1/privacy-check", {"paths": ["/r"], "project": "-x"}, 400),
    ("POST", "/api/hosts/ct1/activity", {"tail": 0}, 400),
    ("POST", "/api/hosts/ct1/starts/web/rename", {"new": "a" * 41}, 400),  # the launcher's names: 40 (review 5 W6)
    ("POST", "/api/hosts/ct1/activity", {"session": "web", "project": "/srv/p"}, 400),
    # review 6: never the directory the service or the SSH login runs in
    ("POST", "/api/hosts/ct1/activity", {}, 400),
    ("POST", "/api/hosts/ct1/activity", {"run": "claude-1"}, 400),
    ("POST", "/api/hosts/ct1/logs", {}, 400),
    ("GET", "/api/hosts/ct1/logs", None, 405),  # only POST, naming where
    ("POST", "/api/hosts/ct1/activity", {"session": "--all"}, 400),
    ("POST", "/api/hosts/ct1/activity", {"log_dir": "relative"}, 400),
    ("POST", "/api/hosts/ct1/activity", {"home": "/srv/../etc"}, 400),
    ("POST", "/api/hosts/ct1/activity", {"kinds": ["everything"]}, 400),
    ("POST", "/api/hosts/ct1/activity", {"run": "--follow"}, 400),
    ("POST", "/api/hosts/ct1/activity", {"since": "yesterday"}, 400),
    ("POST", "/api/hosts/ct1/activity", {"grep": "a\nb"}, 400),
    ("GET", "/api/hosts/ct1/doctor/docker", None, 400),
    ("POST", "/api/hosts/ct1/demo-device/start", {"port": 80}, 400),
    ("POST", "/api/hosts/ct1/demo-device/start", {"port": "--x"}, 400),
])
def test_what_is_refused_never_reaches_a_host(logged_in, method, path, data, status):
    assert logged_in(method, path, data)[0] == status
    assert logged_in.runner.calls == []


def test_a_login_is_checked_before_its_token_is_stored(logged_in):
    """Review 5 M4: check_only checks a Git or publish login as sandbox-ai checks its server, and runs nothing on
    the host (it only lists the logins there, to ask before one is replaced: a publish login of that kind, a Git
    login of that server - audit 2026-11-20); the page sends it before it stores the token."""
    assert logged_in("POST", "/api/hosts/ct1/git-logins", {"url": "https://git.example.org:3000", "secret": "T",
                                                            "check_only": True}) == (200, {"ok": True})
    assert logged_in("POST", "/api/hosts/ct1/git-logins", {"url": "http://localhost:3080", "secret": "T",
                                                            "check_only": True}) == (200, {"ok": True})
    status, said = logged_in("POST", "/api/hosts/ct1/git-logins", {"url": "http://git.lan", "secret": "T", "check_only": True})
    assert status == 400 and "plain http would send the token unencrypted" in said["error"]
    assert {tuple(args[:2]) for _, args in logged_in.runner.calls} <= {("git-logins", "list")}, \
        "nothing but the list asked of the host, nothing confirmed"
    logged_in.runner.calls.clear()
    logged_in.runner.answers[("publish-logins", "list")] = (0, json.dumps([{"kind": "npm", "secret": "OLD"}]), "")
    assert logged_in("POST", "/api/hosts/ct1/publish-logins", {"kind": "pypi", "secret": "T", "check_only": True}) == \
        (200, {"ok": True})
    status, said = logged_in("POST", "/api/hosts/ct1/publish-logins", {"kind": "npm", "secret": "T", "check_only": True})
    assert status == 400 and said.get("confirm") == "login-replace", "a replacement is asked before the token is stored"
    assert logged_in("POST", "/api/hosts/ct1/publish-logins", {"kind": "npm", "secret": "T", "check_only": True,
                                                                "confirm": True}) == (200, {"ok": True})
    assert {tuple(args[:2]) for _, args in logged_in.runner.calls} == {("publish-logins", "list")}, "nothing added"


def test_options_an_older_host_does_not_know_are_said_not_sent(logged_in):
    """Review 5 W2: what only sandbox-ai 0.1.78 knows (approvals allow --no-open, wizard trust --list/--show/--digest,
    wizard models --url, workspace add --name, limits --show, net show --keep-all, mcp --live/--helper, mcp detach)
    is refused for a host whose last status names an older version, before anything runs there (409,
    host-too-old: update it); what that version knows runs as before. A host whose version is not known yet says
    so itself (argparse's "unrecognized arguments"): told the same way. This machine is this copy."""
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"}), "ct2": hosts.check("ct2", {"ssh": "root@192.0.2.11"}),
                "ct3": hosts.check("ct3", {"ssh": "root@192.0.2.12"})})
    hosts.save_statuses({"ct1": {"version": "0.1.77", "ssh": "root@192.0.2.10", "port": 22, "checked": 1},
                         "ct2": {"version": "0.1.78", "ssh": "root@192.0.2.11", "port": 22, "checked": 1}})
    newer = [("POST", "/approvals/1-1", {"decision": "allow", "scope": "run", "no_open": True}),
             ("GET", "/projects", None), ("POST", "/projects/review", {"path": "/srv/p/.sandbox-ai.json"}),
             ("POST", "/llm-models", {"kind": "ollama", "url": "http://192.168.1.9:11434"}),
             ("POST", "/workspaces/web", {"directory": "/srv/lib", "name": "lib", "read_only": True}),
             ("GET", "/limits/web", None), ("POST", "/net/web/keep", {"all": True, "confirm": True}),
             ("POST", "/starts/web/mcp-live", {"server": "files", "confirm": True}),
             ("POST", "/starts/web/mcp-live/remove", {"server": "files", "confirm": True})]
    for method, path, body in newer:
        status, said = logged_in(method, "/api/hosts/ct1" + path, body)
        assert status == 409 and said.get("code") == "host-too-old", (path, status, said)
        assert said["params"]["version"] == "0.1.77" and "does not know" in said["error"] and "page Hosts" not in said["error"], said
    # nothing ran on the older host; its status, kept long ago, had its version asked once first (R2B-2)
    assert logged_in.runner.calls == [("ct1", ["version", "--verbose"])], "nothing ran on the older host"
    for method, path, body in newer:
        logged_in(method, "/api/hosts/ct2" + path, body)
    assert len({tuple(args[:2]) for host, args in logged_in.runner.calls if host == "ct2"}) >= 7, "0.1.78 runs them"
    logged_in.runner.calls.clear()
    assert logged_in("POST", "/api/hosts/ct1/approvals/1-1", {"decision": "allow", "scope": "run"})[0] == 200
    assert logged_in("GET", "/api/hosts/local/projects")[0] == 200, "this machine is this copy"
    # a host whose version is not known: its own refusal, said as "update it"
    logged_in.runner.answers[("net", "show")] = (2, "", "usage: sandbox-ai net ...\nsandbox-ai net: error: "
                                                       "unrecognized arguments: --keep-all")
    status, said = logged_in("POST", "/api/hosts/ct3/net/web/keep", {"all": True, "confirm": True})
    assert status == 409 and said["code"] == "host-too-old" and said["params"]["what"] == "net show --keep-all"
    # Review 6 W-F2: 0.1.77's parser reads the newer forms' words otherwise and asks for what it misses
    logged_in.runner.answers[("wizard", "trust")] = (2, "", "usage: sandbox-ai wizard trust ...\nsandbox-ai wizard "
                                                            "trust: error: the following arguments are required: path")
    status, said = logged_in("GET", "/api/hosts/ct3/projects")
    assert status == 409 and said["code"] == "host-too-old", said
    status, said = logged_in("POST", "/api/hosts/local/net/web/keep", {"all": True, "confirm": True})
    assert status == 502, "on this machine a usage error is a usage error"
    # a browser question of the older host: marked, so the page opens nothing for an allow that cannot work
    logged_in.runner.answers[("approvals", "list")] = (0, json.dumps([{"id": "1-1", "kind": "browser", "url": "https://x.example"},
                                                                     {"id": "1-2", "kind": "connect"}]), "")
    assert [q.get("host_too_old") for q in logged_in.svc.api.host_questions("ct1")] == ["0.1.77", None]
    assert [q.get("host_too_old") for q in logged_in.svc.api.host_questions("ct2")] == [None, None]


def test_a_start_that_allows_every_question_asks_an_older_host_to_be_updated(logged_in):
    """--ask allow (every question answered yes at once) came with 0.1.80: a start with it on a host whose last status
    names an older version is refused before anything runs there (host-too-old, naming "--ask allow"), however the
    option is written; the same start with --ask on goes, and so does a host of that version."""
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"}), "ct2": hosts.check("ct2", {"ssh": "root@192.0.2.11"})})
    hosts.save_statuses({"ct1": {"version": "0.1.79", "ssh": "root@192.0.2.10", "port": 22, "checked": 1},
                         "ct2": {"version": "0.1.80", "ssh": "root@192.0.2.11", "port": 22, "checked": 1}})
    start = {"host": "ct1", "kind": "start", "agent": "claude", "workspace": "/srv/p"}
    for options in (["--ask", "allow"], ["--ask=allow"], ["-Q", "allow"], ["--mode", "high", "--ask", "allow"]):
        with pytest.raises(w.Refused) as refused:
            w.terminal_command({**start, "options": json.dumps(options)})
        assert refused.value.code == "host-too-old" and refused.value.params["what"] == "--ask allow", options
    assert w.terminal_command({**start, "options": json.dumps(["--ask", "on"])})[0] == "ct1"
    assert w.terminal_command({**start, "host": "ct2", "options": json.dumps(["--ask", "allow"])})[0] == "ct2"


def test_a_start_never_sends_the_launchers_own_options_an_older_host_does_not_know(logged_in):
    """The app's way (ccdacd326, B7.6) for the web: the launcher's own options of a recorded start pasted into the
    form (--workspaces-as-given, --tmux-socket-dir, --pod-name, --start-id ...) are never sent - each start sets its
    own; an older host refused the start for them ("unrecognized arguments"). --workspaces-as-given goes only where
    the host knows it (as_given_on); --workspace-name is the human's (hidden from --help, known everywhere); the
    agent's own arguments after "--" stay as they are. Through the terminal of a start and the fix plan's route."""
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"})})
    hosts.save_statuses({"ct1": {"version": "0.1.70", "ssh": "root@192.0.2.10", "port": 22, "checked": 1}})
    own = ["--workspaces-as-given", "--tmux-socket-dir", "/tmp/t", "--pod-name=p1", "--start-id", "s1", "--last-config",
           "--no-first-prompt", "--helper-of", "h1", "--dns-lists-allow", "x.example"]
    options = [*own, "--cpus", "2", "--workspace-name", "lib=/srv/lib", "--", "--start-id", "kept"]
    start = {"host": "ct1", "kind": "start", "agent": "claude", "workspace": "/srv/p", "options": json.dumps(options)}
    host, argv = w.terminal_command(start)
    line = re.search(r"else exec sandbox-ai (claude .*?); fi", " ".join(argv))[1]  # (what runs there)
    launcher, _, agent = line.partition(" -- ")
    for word in ("--workspaces-as-given", "--tmux-socket-dir", "/tmp/t", "--pod-name", "--start-id", "--last-config",
                 "--no-first-prompt", "--helper-of", "--dns-lists-allow", "x.example"):
        assert word not in launcher, (word, line)
    assert host == "ct1" and "--cpus 2" in launcher and "--workspace-name lib=/srv/lib" in launcher, line
    assert agent.split()[:2] == ["--start-id", "kept"], line
    logged_in.runner.answers[("claude",)] = (0, json.dumps({"fixes": [], "questions": "all", "mode": "medium"}), "")
    logged_in("POST", "/api/hosts/ct1/fix-plan", {"agent": "claude", "workspace": "/srv/p", "options": options})
    (args,) = [args for name, args in logged_in.runner.calls if name == "ct1" and args[-1:] == ["--fix-plan"]]
    assert not set(args[:args.index("--")]) & {"--workspaces-as-given", "--tmux-socket-dir", "--pod-name=p1",
                                                "--start-id", "--last-config", "--helper-of"}, args


def test_the_marketplace_browser_asks_an_older_host_to_be_updated(logged_in):
    """sandbox-ai plugins marketplaces, the new kits commands, the default kit's plugins and the plugin lists fetched
    in a terminal came with 0.1.78: a host whose last status names an older version is told to update, nothing runs
    there; what 0.1.77 knows (add-plugin to a kit of yours) runs as before."""
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"}), "ct2": hosts.check("ct2", {"ssh": "root@192.0.2.11"})})
    hosts.save_statuses({"ct1": {"version": "0.1.77", "ssh": "root@192.0.2.10", "port": 22, "checked": 1},
                         "ct2": {"version": "0.1.78", "ssh": "root@192.0.2.11", "port": 22, "checked": 1}})
    newer = [("GET", "/marketplaces", None),
             ("POST", "/kits/team/enable-plugin", {"plugin": "lint@acme", "confirm": True}),
             ("POST", "/kits/team/disable-plugin", {"plugin": "lint@acme", "confirm": True}),
             ("POST", "/kits/team/remove-marketplace", {"marketplace": "acme", "confirm": True}),
             ("POST", "/kits/team/import-marketplace", {"marketplace": "acme", "confirm": True}),
             ("POST", "/kits/default/add-plugin", {"plugin": "egm@sandbox-ai", "confirm": True}),
             ("POST", "/kits/default/add-marketplace", {"marketplace": "m", "source": "o/r", "confirm": True})]
    for method, path, body in newer:
        status, said = logged_in(method, "/api/hosts/ct1" + path, body)
        assert status == 409 and said.get("code") == "host-too-old", (path, status, said)
        assert "does not know" in said["error"]
    # nothing ran on the older host; its status, kept long ago, had its version asked once first (R2B-2)
    assert logged_in.runner.calls == [("ct1", ["version", "--verbose"])], "nothing ran on the older host"
    assert logged_in("POST", "/api/hosts/ct1/kits/team/add-plugin", {"plugin": "egm@sandbox-ai", "confirm": True})[0] == 200
    for method, path, body in newer:
        assert logged_in(method, "/api/hosts/ct2" + path, body)[0] == 200, path
    with pytest.raises(w.Refused) as refused:
        w.terminal_command({"host": "ct1", "kind": "plugins", "marketplaces_only": "1"})
    assert refused.value.code == "host-too-old"
    assert w.terminal_command({"host": "ct1", "kind": "plugins"})[0] == "ct1"
    assert w.terminal_command({"host": "ct2", "kind": "plugins", "marketplaces_only": "1"})[0] == "ct2"


def test_the_marketplace_browser_end_to_end_through_the_real_commands(tmp_path):
    """The Kits page's marketplace browser against the real `sandbox-ai plugins` and `sandbox-ai kits` in a private
    HOME with Claude's, Codex's and OpenCode's own configuration: the listing, a marketplace Claude knows imported
    into a kit of yours with the plugins Claude enables, one of them disabled and enabled, Codex's imported for
    Claude, an OpenCode npm plugin added, the default kit's suggested marketplace taken out; the agents' own files
    are never changed."""
    home = tmp_path / "home"
    fake_agents(home)
    before = {path: path.read_bytes() for path in home.rglob("*") if path.is_file()}
    env = {**os.environ, "HOME": str(home)}
    for name in ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "CLAUDE_CONFIG_DIR",
                 "CODEX_HOME"):
        env.pop(name, None)

    def runner(host, args, timeout=120, input=None):
        done = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "main.py"), *args], env=env,
                              capture_output=True, text=True, timeout=timeout)
        return done.returncode, done.stdout, done.stderr
    api = w.Api(runner)
    listing = api.dispatch("GET", "/api/hosts/local/marketplaces", {})
    markets = {(m["agent"], m["name"]): m for m in listing["marketplaces"]}
    assert {("claude", "sandbox-ai"), ("claude", "acme"), ("claude", "team"), ("codex", "cx")} <= set(markets)
    acme = markets[("claude", "acme")]
    assert acme["importable"] and acme["source_value"] == "acme/plugins" and acme["listed_from"] == "claude"
    lint = next(p for p in acme["plugins"] if p["id"] == "lint@acme")
    assert lint["agent"] == {"installed": True, "enabled": True} and lint["kits"] == []
    assert markets[("codex", "cx")]["import"]["name"] == "cx-claude"
    assert [p["id"] for p in listing["agents"]["opencode"]["plugins"]] == ["opencode-foo@1.0"]

    def change(kit, action, **body):
        return api.dispatch("POST", f"/api/hosts/local/kits/{kit}/{action}", {**body, "confirm": True})["output"]
    api.dispatch("POST", "/api/hosts/local/kits", {"name": "team", "agents": ["claude", "opencode"]})
    assert "enabled lint@acme" in change("team", "import-marketplace", marketplace="acme", with_plugins=True)
    assert "disabled" in change("team", "disable-plugin", plugin="lint@acme", agent="claude")
    assert "enabled" in change("team", "enable-plugin", plugin="lint@acme", agent="claude")
    change("team", "add-plugin", plugin="fmt@acme", agent="claude")
    change("team", "disable-plugin", plugin="fmt@acme", agent="claude")
    change("team", "import-marketplace", marketplace="cx", **{"from": "codex"})
    change("team", "add-plugin", plugin="opencode-foo@1.0", agent="opencode")
    change("default", "remove-marketplace", marketplace="claude-plugins-official")
    listing = api.dispatch("GET", "/api/hosts/local/marketplaces", {})
    markets = {(m["agent"], m["name"]): m for m in listing["marketplaces"]}
    states = {p["id"]: p["kits"] for p in markets[("claude", "acme")]["plugins"]}
    assert states["lint@acme"] == [{"kit": "team", "kind": "user", "enabled": True}]
    assert states["fmt@acme"] == [{"kit": "team", "kind": "user", "enabled": False}]
    assert [k["kit"] for k in markets[("claude", "cx-claude")]["kits"]] == ["team"]
    assert not any(k["kit"] == "default" for k in markets[("claude", "claude-plugins-official")]["kits"])
    assert listing["agents"]["opencode"]["plugins"][0]["kits"] == [{"kit": "team", "kind": "user", "enabled": True}]
    kit = json.loads((home / ".local/share/sandbox-ai/kits/team/claude/marketplaces.json").read_text())
    assert kit["plugins"] == ["lint@acme"] and kit["disabled"] == ["fmt@acme"]
    assert set(kit["marketplaces"]) == {"acme", "cx-claude"}
    with pytest.raises(w.Refused) as refused:
        change("team", "remove-marketplace", marketplace="acme")
    assert refused.value.status == 502 and "--with-plugins" in str(refused.value)
    change("team", "remove-marketplace", marketplace="acme", with_plugins=True)
    with pytest.raises(w.Refused) as refused:
        change("team", "import-marketplace", marketplace="localdir")
    assert "folder or file on this machine" in str(refused.value)
    assert {path: path.read_bytes() for path in before} == before, "the agents' own files are never changed"


def test_a_running_sandboxs_workspaces_and_devices_come_as_the_command_lists_them(logged_in):
    """The lists are the commands' own JSON, passed on; a failure is the command's message (its stderr), as a 502."""
    listed = [{"host": "/home/u/src/web", "sandbox": "/work", "mode": "rw", "source": "start"},
              {"host": "/home/u/src/lib", "sandbox": "/workspaces/lib", "mode": "ro", "source": "added", "kept": False,
               "since": "2026-11-08T10:00:00Z"}]
    logged_in.runner.answers[("workspace", "list")] = (0, json.dumps(listed), "")
    assert logged_in("GET", "/api/hosts/ct1/workspaces/web") == (200, listed)
    grants = [{"id": "1", "value": "/dev/ttyUSB0", "source": "added", "state": "attached", "nodes": ["/dev/ttyUSB0"],
               "device": {}, "rule": None, "ruleset": None, "replugs": 0, "since": "2026-11-08T10:00:00Z"}]
    logged_in.runner.answers[("devices", "list")] = (0, json.dumps(grants), "")
    assert logged_in("GET", "/api/hosts/local/devices/web") == (200, grants)
    logged_in.runner.answers[("workspace", "remove")] = (
        1, "", "sandbox-ai workspace: /workspaces/lib is in use in the sandbox: 42 bash (cwd). Let the agent leave it")
    status, out = logged_in("POST", "/api/hosts/ct1/workspaces/web/remove", {"workspace": "/workspaces/lib"})
    assert status == 502 and "is in use in the sandbox: 42 bash (cwd)" in out["error"] and "on ct1" in out["error"]
    logged_in.runner.answers[("limits",)] = (1, "", "sandbox-ai limits: --memory none: no limit (security mode high)")
    status, out = logged_in("POST", "/api/hosts/ct1/limits/web", {"memory": "none", "confirm": True})
    assert status == 502 and "security mode high" in out["error"]
    logged_in.runner.answers[("devices", "list")] = (1, "", "sandbox-ai devices: no sandbox named web runs")
    status, out = logged_in("GET", "/api/hosts/ct1/devices/web")
    assert status == 502 and "no sandbox named web runs" in out["error"]
    assert logged_in.runner.calls[-1] == ("ct1", ["devices", "list", "web", "--json"])


def test_a_device_add_outlasts_the_question_a_device_rule_may_ask(logged_in):
    timeouts = []
    real = logged_in.svc.api.runner

    def runner(host, args, timeout=120, input=None):
        timeouts.append((args[:2], timeout))
        return real(host, args, timeout=timeout, input=input)
    logged_in.svc.api.runner = runner
    assert logged_in("POST", "/api/hosts/ct1/devices/web", {"device": "/dev/video0", "confirm": True})[0] == 200
    assert timeouts == [(["devices", "add"], w.DEVICE_ADD_TIMEOUT)]
    assert w.DEVICE_ADD_TIMEOUT >= 60 + 60, "devices.APPROVAL_SECONDS and the way there"
    assert "\nAPPROVAL_SECONDS = 60\n" in (ROOT / "sandbox" / "devices.py").read_text()


def test_adding_to_a_new_kit_creates_it_first(logged_in):
    """What is added while a built-in kit is chosen goes to a kit of yours: with create, a missing one is made
    first; an existing one is not made again."""
    logged_in.runner.answers[("kits", "list")] = (0, json.dumps({"kits": [{"name": "mine", "kind": "user"}]}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/kits/team/new-skill", {"skill": "notes", "create": True})
    assert status == 200, out
    assert [args for _, args in logged_in.runner.calls[1:]] == [["kits", "new", "--", "team"],
                                                                ["kits", "new-skill", "--", "team", "notes"]]
    del logged_in.runner.calls[:]
    status, out = logged_in("POST", "/api/hosts/ct1/kits/mine/new-skill", {"skill": "notes", "create": True})
    assert status == 200 and [args[1] for _, args in logged_in.runner.calls] == ["list", "new-skill"]
    # When creating fails, nothing more runs.
    logged_in.runner.answers[("kits", "new")] = (1, "", "sandbox-ai kits: no space left on device")
    del logged_in.runner.calls[:]
    status, out = logged_in("POST", "/api/hosts/ct1/kits/other/add-skill", {"path": "/x", "create": True, "confirm": True})
    # (a full disk: 507 with the code disk-full - the page offers its storage check - the host's words kept)
    assert status == 507 and out.get("code") == "disk-full" and "no space left" in out["error"], out
    assert [args[1] for _, args in logged_in.runner.calls] == ["list", "new"]


def test_kits_end_to_end_through_the_real_command(tmp_path, monkeypatch):
    """The web's kit actions against the real `sandbox-ai kits` (a private HOME): a new kit, a skill copied from a
    folder (its symlink not followed), a new skill from the template, a refusal shown as the command says it."""
    home = tmp_path / "home"
    home.mkdir()
    env = {**os.environ, "HOME": str(home)}
    for name in ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
        env.pop(name, None)

    def runner(host, args, timeout=120, input=None):
        done = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "main.py"), *args], env=env,
                              capture_output=True, text=True, timeout=timeout)
        return done.returncode, done.stdout, done.stderr
    api = w.Api(runner)
    skill = tmp_path / "review"
    skill.mkdir()
    (skill / "SKILL.md").write_text("---\nname: review\ndescription: reviews\n---\n")
    (skill / "secret").symlink_to("/etc/hostname")
    out = api.dispatch("POST", "/api/hosts/local/kits/team/add-skill", {"path": str(skill), "create": True,
                                                                         "agents": ["claude"], "confirm": True})["output"]
    assert "kit team: created" in out and "skill review copied for claude" in out and "symlink" in out
    kit = home / ".local" / "share" / "sandbox-ai" / "kits" / "team"
    assert (kit / "claude" / "skills" / "review" / "SKILL.md").is_file()
    assert not os.path.lexists(kit / "claude" / "skills" / "review" / "secret")
    api.dispatch("POST", "/api/hosts/local/kits/team/new-skill", {"skill": "notes", "description": "when noting",
                                                                   "agents": ["claude"]})
    assert 'description: "when noting"' in (kit / "claude" / "skills" / "notes" / "SKILL.md").read_text()
    names = {k["name"]: k for k in api.dispatch("GET", "/api/hosts/local/kits", {})["kits"]}
    assert names["team"]["kind"] == "user" and names["team"]["agents"]["claude"]["skills"] == ["notes", "review"]
    with pytest.raises(w.Refused) as refused:
        api.dispatch("POST", "/api/hosts/local/kits/team/add-skill", {"path": str(tmp_path / "missing"),
                                                                       "confirm": True})
    assert refused.value.status == 502 and "does not exist" in str(refused.value)
    api.dispatch("DELETE", "/api/hosts/local/kits/team", {"confirm": True})
    assert not kit.exists()


def test_agent_parts_end_to_end_through_the_real_command(tmp_path):
    """What the agents on that host have of their own (kits host-list, host-show) and an import of the parts chosen,
    against the real command on a private HOME: nothing without a choice, a kit import asked first (kit-add), a link
    out of the agent's folder refused, a secret-looking line refused unless allow_secrets."""
    home = tmp_path / "home"
    (home / ".claude/skills/pdf").mkdir(parents=True)
    (home / ".claude/skills/pdf/SKILL.md").write_text("---\nname: pdf\ndescription: PDFs\n---\nbody\n")
    (home / ".claude/CLAUDE.md").write_text("notes\ntoken " + "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8\n")
    (tmp_path / "outside").mkdir()
    (home / ".claude/skills/evil").symlink_to(tmp_path / "outside")
    env = {**os.environ, "HOME": str(home)}
    for name in ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "CLAUDE_CONFIG_DIR"):
        env.pop(name, None)

    def runner(host, args, timeout=120, input=None):
        done = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "main.py"), *args], env=env,
                              capture_output=True, text=True, timeout=timeout)
        return done.returncode, done.stdout, done.stderr
    api = w.Api(runner)
    parts = {p["id"]: p for p in api.dispatch("GET", "/api/hosts/local/agent-parts", {})["parts"]}
    assert parts["claude:skill:pdf"]["importable"] and not parts["claude:skill:evil"]["importable"]
    shown = api.dispatch("GET", "/api/hosts/local/agent-parts/" + urllib.parse.quote("claude:memory-file:CLAUDE.md",
                                                                                    safe=""), {})
    assert shown["secrets"] and "ghp_" not in json.dumps(shown)
    kits = home / ".local/share/sandbox-ai/kits"
    for body in ({"kit": "team", "new": True, "confirm": True}, {"parts": [], "kit": "team", "confirm": True}):
        with pytest.raises(w.Refused) as refused:
            api.dispatch("POST", "/api/hosts/local/agent-parts-import", body)
        assert refused.value.status == 400
    with pytest.raises(w.Refused) as refused:
        api.dispatch("POST", "/api/hosts/local/agent-parts-import", {"parts": ["claude:skill:pdf"], "kit": "team",
                                                                     "new": True})
    assert refused.value.status == 400 and not kits.exists()  # not confirmed: nothing ran
    out = api.dispatch("POST", "/api/hosts/local/agent-parts-import", {"parts": ["claude:skill:pdf"], "kit": "team",
                                                                       "new": True, "confirm": True})["output"]
    assert "claude/skills/pdf" in out and (kits / "team/claude/skills/pdf/SKILL.md").is_file()
    for part in ("claude:skill:evil", "claude:memory-file:CLAUDE.md"):
        with pytest.raises(w.Refused) as refused:
            api.dispatch("POST", "/api/hosts/local/agent-parts-import", {"parts": [part], "kit": "team",
                                                                         "confirm": True})
        assert refused.value.status == 502
    assert not (kits / "team/claude/CLAUDE.md").exists()
    api.dispatch("POST", "/api/hosts/local/agent-parts-import", {"parts": ["claude:memory-file:CLAUDE.md"],
                                                                 "kit": "team", "allow_secrets": True, "confirm": True})
    assert "notes" in (kits / "team/claude/CLAUDE.md").read_text()


def test_the_page_has_a_kits_page_that_adds_to_a_kit_of_yours():
    script = (Path(w.__file__).parent / "web" / "app.js").read_text()
    page = script.split("pages.kits = ")[1].split("pages.settings")[0]
    assert '["kits", N_("Kits")]' in script and 'hostPath("/kits")' in script
    for action in ("add-skill", "new-skill", "add-plugin", "remove-${kind}"):
        assert action in page
    assert "create: fresh" in page and "a new kit…" in page and "innerHTML" not in page


def test_a_failing_host_says_why(logged_in):
    logged_in.runner.answers[("doctor",)] = (255, "", "ssh: connect to host ct1 port 22: Connection refused\x1b[2J")
    status, out = logged_in("GET", "/api/hosts/ct1/doctor")
    assert status == 502 and "Connection refused" in out["error"] and "\x1b" not in out["error"]


def test_hosts_are_added_tested_and_removed(logged_in):
    status, out = logged_in("POST", "/api/hosts", {"name": "ct1", "ssh": "root@192.0.2.10", "port": 2222})
    assert status == 200 and {k: out[k] for k in ("name", "ssh", "port")} == {"name": "ct1", "ssh": "root@192.0.2.10", "port": 2222}
    assert logged_in("POST", "/api/hosts", {"name": "ct1", "ssh": "root@x"})[0] == 400
    assert logged_in("POST", "/api/hosts", {"name": "ct2", "ssh": "-oProxyCommand=id"})[0] == 400
    status, hosts = logged_in("GET", "/api/hosts")
    assert [h["name"] for h in hosts] == ["local", "ct1"]
    logged_in.runner.answers[("--version",)] = (0, "sandbox-ai 0.1.31\n", "")
    logged_in.runner.answers[("doctor",)] = (0, "[]", "")
    status, result = logged_in("POST", "/api/hosts/ct1/test")
    assert result["ssh"] and result["version"] == "sandbox-ai 0.1.31" and result["doctor"] == []
    status, out = logged_in("DELETE", "/api/hosts/ct1")
    assert status == 400 and '{"confirm": true}' in out["error"] and "root@192.0.2.10" in out["error"]
    assert [h["name"] for h in logged_in("GET", "/api/hosts")[1]] == ["local", "ct1"], "not removed unconfirmed"
    assert logged_in("DELETE", "/api/hosts/ct1", {"confirm": True})[0] == 200
    assert logged_in("DELETE", "/api/hosts/ct1", {"confirm": True})[0] == 404
    events = [json.loads(line) for line in (w.state_dir() / "audit.jsonl").read_text().splitlines()]
    assert [e["path"] for e in events if e["event"] == "action"][:1] == ["/api/hosts"]


def test_the_audit_log_keeps_no_secrets(logged_in):
    logged_in("POST", "/api/hosts/ct1/llm", {"name": "a", "kind": "lmstudio", "url": "http://x",
                                             "api_key": "sk-secret"})
    assert "sk-secret" not in (w.state_dir() / "audit.jsonl").read_text()


def test_actions_and_refusals_reach_the_launcher_log_without_secrets(logged_in, home):
    """launcher.log (sandbox/launchlog.py): who did what from where, and what was refused why - never a body."""
    logged_in("POST", "/api/hosts/ct1/llm", {"name": "a", "kind": "lmstudio", "url": "http://x",
                                             "api_key": "sk-secret-in-a-body"})
    assert logged_in("POST", "/api/hosts/ct1/activity", {"session": "--all"})[0] == 400
    text = (home / "state" / "sandbox-ai" / "launcher.log").read_text()
    assert "webui: admin from 192.0.2.1: POST /api/hosts/ct1/llm: done" in text
    assert "webui: admin from 192.0.2.1: POST /api/hosts/ct1/activity: refused (400)" in text
    assert "sk-secret-in-a-body" not in text and "correct horse battery" not in text


def test_static_files_only_the_listed_ones(logged_in):
    svc = logged_in.svc
    status, headers, body = svc.handle("GET", "/", {"Host": "localhost:8443"}, b"", "192.0.2.1")
    assert status == 200 and b"/static/app.js" in body and dict(headers)["Content-Type"].startswith("text/html")
    for path in ("/static/app.js", "/static/i18n.js", "/static/app.css", "/static/themes.json", "/static/icon.svg",
                 "/static/lang/pl.js", "/static/lang/fi.js"):
        assert svc.handle("GET", path, {"Host": "localhost:8443"}, b"", "192.0.2.1")[0] == 200, path
    assert dict(svc.handle("GET", "/static/lang/pl.js", {"Host": "localhost:8443"}, b"", "192.0.2.1")[1])[
        "Content-Type"].startswith("text/javascript")
    for path in ("/static/../webui.py", "/static/webui.py", "/static/vendor/../../hosts.py", "/etc/passwd",
                 "/static/lang/xx.js", "/static/lang/../webui.py", "/static/lang/", "/static/lang/pl.py"):
        assert svc.handle("GET", path, {"Host": "localhost:8443"}, b"", "192.0.2.1")[0] == 404, path
    themes = json.loads((ROOT / "sandbox/web/themes.json").read_text())["themes"]
    assert {"light", "dark", "hacker"} <= set(themes) and all("colors" in t for t in themes.values())


def test_the_fonts_of_the_help_and_the_reading_fonts_are_served_from_the_page_itself(logged_in):
    """web/fonts: the help's Atkinson Hyperlegible Next and Mono and the reading fonts OpenDyslexic and Lexend, as
    woff2 with their licences, each listed in fonts.json with its SHA-256; app.css names them by @font-face from that
    folder only, and nothing else of the folder is served."""
    svc = logged_in.svc
    data = json.loads((ROOT / "sandbox/web/fonts/fonts.json").read_text())
    css = (ROOT / "sandbox/web/app.css").read_text()
    for name, entry in data["files"].items():
        status, headers, body = svc.handle("GET", f"/static/fonts/{name}", {"Host": "localhost:8443"}, b"", "192.0.2.1")
        assert status == 200 and hashlib.sha256(body).hexdigest() == entry["sha256"], name
        assert dict(headers)["Content-Type"] == ("font/woff2" if name.endswith(".woff2") else
                                                  "text/plain; charset=utf-8"), name
        if name.endswith(".woff2"):
            assert f'url("fonts/{name}")' in css, name
    assert set(w.FONT_FILES) == set(data["files"])
    for path in ("/static/fonts/fonts.json", "/static/fonts/../app.js", "/static/fonts/x.woff2"):
        assert svc.handle("GET", path, {"Host": "localhost:8443"}, b"", "192.0.2.1")[0] == 404, path
    assert "http" not in css.split("@font-face", 1)[1].split("* { box-sizing")[0], "never another host"


def test_terminal_commands():
    hosts = w.module("hosts")
    host, argv = w.terminal_command({"host": "local", "kind": "attach", "name": "web"})
    assert host == "local" and argv[-2:] == ["attach", "web"]
    host, argv = w.terminal_command({"host": "local", "kind": "shell", "name": "web"})
    assert host == "local" and argv[-2:] == ["shell", "web"]
    host, argv = w.terminal_command({"host": "local", "kind": "start", "agent": "codex", "name": "n1",
                                     "workspace": "/srv/app", "options": json.dumps(["--mode", "high"])})
    # On this machine the chosen workspace is given as is (a project file in the service's directory never takes over).
    assert argv[-8:] == ["codex", "--name", "n1", "--workspace", "/srv/app", "--workspaces-as-given", "--mode", "high"]
    # Review 5 M5: also with the workspace field empty (a --workspace may come in the options); on another host
    # where its last status found 0.1.78 or later; never on an older one (which has no such rule either).
    host, argv = w.terminal_command({"host": "local", "kind": "start", "agent": "codex",
                                     "options": json.dumps(["--workspace", "/srv/x"])})
    assert argv[-4:] == ["codex", "--workspaces-as-given", "--workspace", "/srv/x"]
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"}),
                "old": hosts.check("old", {"ssh": "root@192.0.2.11"}),
                "new": hosts.check("new", {"ssh": "root@192.0.2.12"})})
    hosts.save_statuses({"old": {"version": "0.1.77", "ssh": "root@192.0.2.11", "port": 22, "checked": 1},
                         "new": {"version": "0.1.78", "ssh": "root@192.0.2.12", "port": 22, "checked": 1}})
    # Review 6 (L10): a host whose version is not known yet (ct1, just added) is asked for it first, once.
    asked = []

    def runner(host, args, timeout=120, input=None):
        asked.append((host, args))
        return (0, "sandbox-ai 0.1.83\ninstalled in: /x\n", "") if host == "ct1" else (255, "", "unreachable")
    for name, given in (("ct1", True), ("old", False), ("new", True)):
        _, argv = w.terminal_command({"host": name, "kind": "start", "agent": "codex", "workspace": "/srv/app"},
                                     runner=runner)
        assert ("--workspaces-as-given" in argv[-1]) == given, name
        team = w.tool_command("team-start", {"host": name, "team": "t", "agents": "claude,codex",
                                             "workspace": "/srv/app"}, runner)
        assert team[-1:] == (["--workspaces-as-given"] if given else ["--"]), (name, team)
        # NAME after the options: a team start that 0.1.77 takes as well (it took all after NAME as NAME's)
        assert team[:5] == ["team", "start", "--agents=claude,codex", "--workspace=/srv/app", "t"], team
    assert asked == [("ct1", ["version", "--verbose"])]
    # A shell needs 0.1.97 there: an older host is told to update first, a newer one gets it.
    with pytest.raises(w.Refused, match="does not know sandbox-ai shell"):
        w.terminal_command({"host": "old", "kind": "shell", "name": "web"})
    hosts.save_statuses({"new": {"version": "0.1.97", "ssh": "root@192.0.2.12", "port": 22, "checked": 1}})
    host, argv = w.terminal_command({"host": "new", "kind": "shell", "name": "web"})
    assert host == "new" and argv[1] == "-tt" and "sandbox-ai shell web;" in argv[-1]
    for query in ({"host": "local", "kind": "shell"}, {"host": "local", "kind": "shell", "name": "-x"}, {"host": "local", "kind": "start", "agent": "bash"},
                  {"host": "local", "kind": "attach", "name": "--all"},
                  {"host": "local", "kind": "start", "agent": "claude", "workspace": "relative"},
                  {"host": "x;y", "kind": "attach", "name": "web"},
                  {"host": "local", "kind": "start", "agent": "claude", "options": json.dumps([1])},
                  # review 5 UX M3 / W5: no workspace at all (the service's own directory would be /work)
                  {"host": "local", "kind": "start", "agent": "claude"},
                  {"host": "local", "kind": "start", "agent": "claude", "workspace": "/srv/app", "name": "a" * 41},
                  {"host": "local", "kind": "start", "agent": "claude", "options": json.dumps(["--mode", "high", "--", "-w", "/x"])},
                  {"host": "local", "kind": "start", "agent": "claude", "options": json.dumps(["--workspace-ro", "--with", "codex"])}):
        with pytest.raises(w.Refused):
            w.terminal_command(query)
    for options in (["-w", "/srv/x"], ["-w/srv/x"], ["--workspace=/srv/x"]):
        _, argv = w.terminal_command({"host": "local", "kind": "start", "agent": "claude", "options": json.dumps(options)})
        assert argv[-len(options):] == options
    assert hosts.LOCAL == "local"
