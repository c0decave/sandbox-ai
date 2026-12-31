"""The web interface as a matrix: every endpoint (the pages, every action of the API the page calls, the terminal
WebSocket) x every login state (none, a password without its code, password and code, a session that expired, a
wrong CSRF token, another origin, an unknown Host) x every host (this machine, a host of `sandbox-ai hosts` over SSH)
x the agent where a start is involved.

Everything runs through the real code - Service.handle and Service.websocket, the Api, hosts.argv and hosts.run (the
SSH command line, the remote command's quoting) - down to the process that would be started: only that is faked
(Processes records the command line and answers like sandbox-ai). Asserted: the status codes, that nothing runs
without a full login, that a CSRF token or origin that does not match is refused, the exact sandbox-ai arguments a
start, an answer or a stop produces on each host, and that no password, code, TOTP secret, session token or CSRF
token appears where it does not belong (responses, the audit log)."""
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("webui_for_matrix", ROOT / "sandbox" / "webui.py")
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)
FAST = {"n": 1 << 10, "r": 8, "p": 1}  # quick scrypt for the tests (the real one: 2**15)
PASSWORD = "correct horse battery staple"
HOST, ORIGIN = "localhost:8443", "https://localhost:8443"
REMOTE = {"ssh": "admin@192.0.2.10", "port": 2222}
HOSTS = ("local", "ct1")
AGENTS = ("claude", "codex", "opencode")
def wrong_code(secret):
    """A six-digit code that is valid in none of the periods the server accepts now (the one before, now, the one
    after): a fixed "000000" is the real code about 3 times in a million, which with hundreds of cases a run made
    the check of a wrong code fail now and then (0.1.187's CI: 200 == 401)."""
    current = int(time.time() // w.TOTP_PERIOD)
    valid = {w.totp(secret, counter) for counter in range(current - 2, current + 3)}
    return next(code for code in ("000000", "111111", "222222", "333333", "444444", "555555") if code not in valid)


STATES = ("none", "password-only", "full", "expired", "wrong-csrf", "wrong-origin", "wrong-host")


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setattr(w, "SCRYPT", FAST)
    return tmp_path


# -- the processes the service would start --

# (the SSH user's own installation first, as a terminal there finds it; else the one on PATH: hosts.OWN_COMMAND)
REMOTE_HEAD = 'if [ -x "$HOME/.local/bin/sandbox-ai" ]; then exec "$HOME/.local/bin/sandbox-ai" '
_SPEC = importlib.util.spec_from_file_location("hosts_for_web_matrix", ROOT / "sandbox" / "hosts.py")
HOSTS_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(HOSTS_MODULE)


def sandbox_args(command):
    """(host, target, sandbox-ai arguments) of a command line hosts.argv made: this machine's sandbox-ai, or ssh
    to a host of `sandbox-ai hosts` with its remote command (each argument quoted; both branches the same)."""
    if command[0] != "ssh":
        assert command[:3] == [sys.executable, "-I", str(ROOT / "sandbox" / "launcher" / "main.py")], command
        return "local", None, list(command[3:])
    assert command[1] in ("-T", "-tt") and "BatchMode=yes" in command and "StrictHostKeyChecking=accept-new" in command
    index = command.index("--")
    assert command[command.index("-p") + 1] == str(REMOTE["port"]) and len(command) == index + 3, command
    target, line = command[index + 1], command[index + 2]
    remote = HOSTS_MODULE.neutral_script(line)  # (the script inside /bin/sh -c '...': hosts.neutral_command)
    assert remote is not None and remote.startswith(REMOTE_HEAD), line
    quoted = remote[len(REMOTE_HEAD):remote.index("; else exec ")]
    assert remote.endswith(f'; else exec sandbox-ai {quoted}; fi'), remote
    return "ct1", target, shlex.split(quoted)


class Processes:
    """The runner hosts.run gets (subprocess.run's place): what would be started, answered from ANSWERS
    ({first sandbox-ai arguments: (status, out, err)}); else a JSON echo of the arguments."""

    def __init__(self):
        self.log, self.answers = [], {}

    def __call__(self, command, input=None, capture_output=True, text=True, timeout=None, stdin=None, **_):
        host, target, args = sandbox_args(command)
        self.log.append({"host": host, "target": target, "args": args, "input": input, "timeout": timeout})
        for length in range(len(args), 0, -1):
            if tuple(args[:length]) in self.answers:
                return subprocess.CompletedProcess(command, *self.answers[tuple(args[:length])])
        return subprocess.CompletedProcess(command, 0, json.dumps({"ran": args}), "")

    def args(self):
        return [(entry["host"], entry["args"]) for entry in self.log]


class Web:
    """One service with a user, the host ct1 and a clock for its sessions; login() gets a session the way the page
    does, request() sends what the page sends."""

    def __init__(self):
        self.secret = w.new_totp_secret()
        with w.users_locked() as users:
            users["admin"] = {"password": w.hash_password(PASSWORD, **FAST), "totp": self.secret, "totp_counter": None}
        hosts = w.module("hosts")
        hosts.save({"ct1": hosts.check("ct1", REMOTE)})
        self.processes, self.clock = Processes(), [1000.0]
        self.processes.answers[("list", "--history")] = (0, "[]", "")  # a list (the JSON echo is an object)
        look = json.dumps({"log": "supervisor", "path": "/l", "size": 9, "end": 9, "lines": ["x"]})  # (one log look)
        for args in (("logs", "web", "--supervisor"), ("logs", "web", "--mcp-calls"), ("logs", "--launcher")):
            self.processes.answers[args] = (0, look, "")
        self.processes.answers[("login", "--status", "--sessions")] = (0, json.dumps({"sessions": [], "central": {}}),
                                                                       "")
        # a bundle and an import's plan (the JSON echo is neither)
        self.processes.answers[("board", "export")] = (0, json.dumps({"schema": "sandbox-ai-bundle", "version": 1}), "")
        self.processes.answers[("board", "import")] = (0, json.dumps({"problems": [], "board": "copy"}), "")
        # the supply-chain check's answer (the JSON echo has no "findings")
        self.processes.answers[("supply-chain", "check")] = (0, json.dumps({"version": 1, "findings": []}), "")
        self.processes.answers[("rules", "check")] = (0, json.dumps({"rulesets": [], "ok": True}), "")
        # a search in a start's session files (the JSON echo has no "search")
        for pattern in ("*.jsonl", ".claude/**/s?.jsonl"):
            self.processes.answers[("session", "files", "web", "--json", f"--search={pattern}")] = (
                0, json.dumps({"name": "web", "files": [], "search": {"pattern": pattern}}), "")
        api = w.Api(lambda host, args, timeout=120, input=None:
                    hosts.run(host, args, input=input, timeout=timeout, runner=self.processes))
        self.svc = w.Service({HOST}, api=api, sessions=w.Sessions(clock=lambda: self.clock[0]))
        self.responses, self.token, self.csrf, self.codes, self.extra_secrets = [], None, None, [], []

    def code(self, offset=0):
        code = w.totp(self.secret, int(time.time() // 30) + offset)
        self.codes.append(code)
        return code

    def request(self, method, path, body=None, headers=None):
        sent = {"Host": HOST, "Origin": ORIGIN, "Content-Type": "application/json", **(headers or {})}
        sent = {k: v for k, v in sent.items() if v is not None}
        status, out_headers, data = self.svc.handle(method, path, sent, json.dumps(body).encode() if body is not None
                                                    else b"", "192.0.2.1")
        self.responses.append((method, path, status, dict(out_headers), data))
        return status, dict(out_headers), data

    def login(self, code=True):
        body = {"user": "admin", "password": PASSWORD, **({"code": self.code()} if code else {})}
        status, headers, data = self.request("POST", "/api/login", body)
        if status == 200:
            self.token = headers["Set-Cookie"].split(";")[0].partition("=")[2]
            self.csrf = json.loads(data)["csrf"]
        return status, headers, data

    def headers(self, state):
        """The headers a browser in STATE sends (logging in first where it has a session)."""
        if state == "none":
            return {}
        if state == "password-only":
            status, headers, data = self.login(code=False)
            assert status == 400 and "Set-Cookie" not in headers
            status, headers, _ = self.request("POST", "/api/login", {"user": "admin", "password": PASSWORD,
                                                                     "code": wrong_code(self.secret)})
            assert status == 401 and "Set-Cookie" not in headers
            return {}
        status, headers, data = self.login()
        assert status == 200, data
        cookie = headers["Set-Cookie"]
        assert cookie.startswith(f"{w.COOKIE}=") and all(f in cookie for f in ("Secure", "HttpOnly", "SameSite=Strict",
                                                                               "Path=/"))
        sent = {"Cookie": cookie.split(";")[0], "X-CSRF-Token": self.csrf}
        if state == "expired":
            self.clock[0] += w.IDLE + 1
        elif state == "wrong-csrf":
            sent["X-CSRF-Token"] = "A" * len(self.csrf)
        elif state == "wrong-origin":
            sent["Origin"] = "https://evil.example"
        elif state == "wrong-host":
            sent.update({"Host": "evil.example", "Origin": "https://evil.example"})
        return sent

    def secrets(self):
        return [value for value in (PASSWORD, self.secret, self.token, *self.codes, *self.extra_secrets) if value]

    def assert_nothing_leaked(self):
        """No password, code or TOTP secret anywhere; the session token only in the Set-Cookie of a login; the CSRF
        token only in the bodies of a login and of /api/me; the audit log holds none of them."""
        for method, path, status, headers, data in self.responses:
            text = data.decode("utf-8", "replace")
            for value in self.secrets():
                assert value not in text, (path, value)
                assert all(value not in v for k, v in headers.items() if k != "Set-Cookie"), (path, value)
            if self.csrf and path not in ("/api/login", "/api/me"):
                assert self.csrf not in text, path
            assert "Access-Control-Allow-Origin" not in headers, "no other origin may read a response"
        audit = w.state_dir() / "audit.jsonl"
        if audit.exists():
            text = audit.read_text()
            for value in [*self.secrets(), self.csrf]:
                assert not value or value not in text, value


@pytest.fixture
def web():
    return Web()


# -- every action of the API, on each host, in each login state --

# (method, path below /api/hosts/HOST, body, the sandbox-ai commands it runs on that host); the page's own calls
# (app.js) are among them: test_every_call_of_the_page_is_in_the_matrix keeps it so.
BUNDLE = {"schema": "sandbox-ai-bundle", "version": 1, "name": "demo"}
ACTIONS = [
    # the DNS blocklists you tick (sandbox-ai dns-lists): the page's one read - catalog, what is ticked, exceptions
    ("GET", "/dns-lists", None, [["dns-lists", "catalog", "--json"], ["dns-lists", "status", "--json"],
                                 ["dns-lists", "list", "--all", "--json"]]),
    # the package guard's host side (sandbox-ai packages): the page's one read, the list fetched anew, a package looked
    # up, one allowed (asked first) and taken back
    ("GET", "/packages", None, [["packages", "status", "--json"], ["packages", "list", "--all", "--json"]]),
    ("POST", "/packages/update", {}, [["packages", "update", "--json"]]),
    ("POST", "/packages/check", {"specs": ["npm:left-pad@1.3.0"]}, [["packages", "check", "npm:left-pad@1.3.0", "--json"]]),
    ("POST", "/packages/allow", {"specs": ["pypi:requests@2.32.0"], "everywhere": True, "confirm": True},
     [["packages", "allow", "pypi:requests@2.32.0", "--everywhere"]]),
    ("POST", "/packages/forget", {"specs": ["npm:left-pad"], "project": "/home/u/proj"},
     [["packages", "forget", "npm:left-pad", "--project", "/home/u/proj"]]),
    # a sandbox's folder on that host (sandbox-ai folder): what it holds, and what a sandbox wrote made yours again
    ("POST", "/folder-list", {"root": "/home/u/proj", "at": "src"},
     [["folder", "list", "--root", "/home/u/proj", "--json", "--", "src"]]),
    ("POST", "/folder-own", {"root": "/home/u/proj", "names": ["src/a.txt"]},
     [["folder", "own", "--root", "/home/u/proj", "--json", "--", "src/a.txt"]]),
    # a chooser of a path on that host (sandbox-ai folder browse): a folder's names; a new folder in it (folder create)
    ("POST", "/folder-browse", {"path": "/home/u", "files": True}, [["folder", "browse", "--json", "--files", "--",
                                                                     "/home/u"]]),
    ("POST", "/folder-make", {"parent": "/home/u", "name": "new"}, [["folder", "create", "--", "/home/u/new"],
                                                                    ["folder", "browse", "--json", "--", "/home/u"]]),
    # that host's prompt library (sandbox-ai prompts): listed, one shown, one kept (its text on standard input), deleted
    ("GET", "/prompts", None, [["prompts", "list", "--json"]]),
    ("POST", "/prompts/show", {"name": "mine"}, [["prompts", "show", "mine", "--json"]]),
    ("POST", "/prompts", {"name": "mine", "kind": "task", "text": "go"},
     [["prompts", "save", "mine", "--kind", "task", "--appends", "--file", "-"]]),
    ("POST", "/prompts/delete", {"name": "mine", "confirm": True}, [["prompts", "delete", "mine"]]),
    # what a start's model requests cost, its budgets, and a raise (sandbox-ai spend)
    ("GET", "/spend/web", None, [["spend", "run", "web", "--json"]]),
    ("POST", "/spend/web/raise", {"usd": "2.5", "confirm": True}, [["spend", "raise", "web", "2.5"]]),
    ("POST", "/spend/web/raise", {"usd": 10, "confirm": True}, [["spend", "raise", "web", "10"]]),
    ("POST", "/spend-limit", {"period": "day", "usd": "5"}, [["spend", "limit", "set", "--all", "--day", "5"]]),
    ("GET", "/starts", None, [["list", "--json"]]),
    ("POST", "/starts/web/pause", {}, [["pause", "web"]]),
    ("POST", "/starts/web/resume", {}, [["resume", "web"]]),
    ("POST", "/starts/web/resume", {"again": ["host:cdn.example.net"], "confirm": True},
     [["resume", "--again-only=host:cdn.example.net", "web"]]),
    ("POST", "/starts/web/stop", {"confirm": True}, [["stop", "web"]]),
    # the Stop question's list (sandbox-ai keep), and a stop whose answer saved the ticked items first, or nothing
    ("GET", "/starts/web/keep", None, [["keep", "web", "--json"]]),
    ("GET", "/starts/web/again", None, [["keep", "web", "--last-run", "--json"]]),
    ("POST", "/starts/web/stop", {"confirm": True, "keep": ["host:pypi.org", "mcp:fetch"]},
     [["keep", "web", "--yes", "--only=host:pypi.org", "--only=mcp:fetch"], ["stop", "web", "--no-keep"]]),
    ("POST", "/starts/web/stop", {"confirm": True, "keep": []}, [["stop", "web", "--no-keep"]]),
    ("POST", "/starts/web/stop", {"confirm": True, "keep": ["mode:high"], "wait": 20},
     [["keep", "web", "--yes", "--only=mode:high"], ["stop", "web", "--wait=20", "--no-keep"]]),
    ("POST", "/starts/web/delete", {"confirm": True}, [["delete", "web", "--yes"]]),
    ("GET", "/starts/web/review", None, [["resume", "web", "--review-home", "--json"]]),
    ("GET", "/approvals", None, [["approvals", "list", "--json"]]),
    ("POST", "/approvals/1700000000-1-2", {"decision": "allow", "scope": "always", "confirm": True},
     [["approvals", "allow", "1700000000-1-2", "--scope", "always"]]),
    ("POST", "/approvals/1700000000-1-2", {"decision": "deny", "scope": "once"},
     [["approvals", "deny", "1700000000-1-2", "--scope", "once"]]),
    ("POST", "/approvals/1700000000-1-2", {"decision": "deny", "scope": "always", "confirm": True},
     [["approvals", "deny", "1700000000-1-2", "--scope", "always"]]),
    ("POST", "/approvals/1700000000-1-2", {"decision": "allow", "scope": "run", "no_open": True},
     [["approvals", "allow", "1700000000-1-2", "--scope", "run", "--no-open"]]),
    ("POST", "/approvals/1700000000-1-2", {"decision": "allow"}, [["approvals", "allow", "1700000000-1-2"]]),
    # a connection question's NAME (approvals list --json "name_offer"): every address that proves to be it
    ("POST", "/approvals/1700000000-1-2", {"decision": "allow", "scope": "always", "name": True, "confirm": True},
     [["approvals", "allow", "1700000000-1-2", "--scope", "always", "--name"]]),
    ("POST", "/approvals/1700000000-1-2/ask-again", {}, [["approvals", "ask-again", "1700000000-1-2"]]),
    ("GET", "/doctor", None, [["doctor", "--json"]]),
    ("GET", "/llm", None, [["llm", "list", "--json"]]),
    ("POST", "/llm", {"name": "gpu", "kind": "vllm", "url": "http://100.100.1.5:8000", "model": "qwen3"},
     [["llm", "add", "gpu", "--kind", "vllm", "--url", "http://100.100.1.5:8000", "--model", "qwen3"]]),
    ("POST", "/llm", {"name": "gpu", "kind": "vllm", "url": "http://100.100.1.5:8000", "memory_gb": 128},
     [["llm", "add", "gpu", "--kind", "vllm", "--url", "http://100.100.1.5:8000", "--memory=128"]]),
    ("GET", "/llm/gpu/models", None, [["llm", "models", "gpu", "--json"]]),
    ("GET", "/llm-providers", None, [["llm", "providers", "--json"]]),
    ("POST", "/llm", {"name": "or", "provider": "openrouter"}, [["llm", "add", "or", "--provider", "openrouter"]]),
    ("POST", "/llm", {"name": "mi", "provider": "mistral", "kind": "vllm", "url": "https://api.mistral.ai/openai/v1",
                      "model": "mistral-large-latest", "api_key_secret": "MY_MISTRAL", "anthropic": True},
     [["llm", "add", "mi", "--provider", "mistral", "--url", "https://api.mistral.ai/openai/v1", "--model",
       "mistral-large-latest", "--api-key-secret=MY_MISTRAL"]]),
    ("GET", "/llm-status", None, [["llm", "status", "--json"]]),
    ("GET", "/llm-recommend", None, [["llm", "recommend", "--json"]]),
    ("GET", "/llm/gpu/status", None, [["llm", "status", "gpu", "--json"]]),
    ("POST", "/llm-models", {"kind": "ollama", "url": "http://100.100.1.5:11434"},
     [["wizard", "models", "--kind=ollama", "--url=http://100.100.1.5:11434", "--json"]]),
    ("POST", "/llm-models", {"kind": "openai-compatible", "url": "https://gw.example.org/v1",
                              "ca": "/home/you/ca.pem", "api_key_secret": "GW_KEY"},
     [["wizard", "models", "--kind=openai-compatible", "--url=https://gw.example.org/v1", "--ca=/home/you/ca.pem",
       "--api-key-secret=GW_KEY", "--json"]]),
    ("POST", "/llm/gpu/check", {"agent": "codex"}, [["llm", "check", "gpu", "--agent", "codex"]]),
    ("DELETE", "/llm/gpu", {"confirm": True}, [["llm", "remove", "gpu"]]),
    ("GET", "/defaults", None, [["defaults", "show", "--json"]]),
    # not confirmed: compared with what the host has first (no step down: then set)
    ("POST", "/defaults", {"key": "telemetry", "value": "strict"}, [["defaults", "show", "--json"],
                                                                   ["defaults", "set", "telemetry", '"strict"']]),
    ("POST", "/defaults", {"key": "telemetry", "value": None}, [["defaults", "show", "--json"],
                                                               ["defaults", "unset", "telemetry"]]),
    ("POST", "/defaults", {"key": "mode", "value": "lax", "confirm": True}, [["defaults", "set", "mode", '"lax"']]),
    # Settings: Hide logins and keys in file views (hiding protects; listing them again is the default: no question)
    ("POST", "/defaults", {"key": "hide_secrets", "value": True}, [["defaults", "set", "hide_secrets", "true"]]),
    ("POST", "/defaults", {"key": "hide_secrets", "value": None}, [["defaults", "unset", "hide_secrets"]]),
    # Settings: Redact the activity records (off by default; redacting protects: no question either way)
    ("POST", "/defaults", {"key": "redact_activity", "value": True}, [["defaults", "set", "redact_activity", "true"]]),
    ("POST", "/defaults", {"key": "redact_activity", "value": None}, [["defaults", "unset", "redact_activity"]]),
    ("GET", "/net/web", None, [["net", "show", "web", "--json"]]),
    ("POST", "/net/web", {"op": "allow", "allow_host": ["pypi.org"], "allow_tcp": [], "host_ports": [3000],
                          "dns": False, "git_login": {"url": "https://github.com", "kind": "secret", "ref": "GH_PUSH"},
                          "confirm": True},
     [["net", "allow", "web", "--allow-host=pypi.org", "--allow-host-port=3000",
       "--git-token-secret=https://github.com=GH_PUSH", "--json"]]),
    ("POST", "/net/web", {"op": "revoke", "allow_host": ["pypi.org"], "allow_tcp": [], "host_ports": [], "dns": False},
     [["net", "revoke", "web", "--allow-host=pypi.org", "--json"]]),
    # remote parity: a secret of that host as an API key of its start, and what the start was refused (blocked)
    ("POST", "/net/web", {"op": "allow", "allow_host": [], "allow_tcp": [], "host_ports": [], "dns": False,
                          "api_key": {"host": "api.github.com", "name": "GH_TOKEN", "secret": "GH_PUSH"},
                          "confirm": True},
     [["net", "allow", "web", "--api-key=api.github.com=GH_TOKEN=GH_PUSH", "--json"]]),
    # a wildcard below a shared service: after its own confirmation, passed as that confirmation (user 2026-11-20);
    # taken back without one
    ("POST", "/net/web", {"op": "allow", "allow_host": ["*.blob.core.windows.net", "*.example.org"], "allow_tcp": [],
                          "host_ports": [], "dns": False, "confirm": True, "confirm_shared_wildcard": True},
     [["net", "allow", "web", "--allow-shared-wildcard=*.blob.core.windows.net", "--allow-host=*.example.org",
       "--json"]]),
    ("POST", "/net/web", {"op": "revoke", "allow_host": ["*.blob.core.windows.net"], "allow_tcp": [], "host_ports": [],
                          "dns": False},
     [["net", "revoke", "web", "--allow-host=*.blob.core.windows.net", "--json"]]),
    ("GET", "/blocked/web", None, [["approvals", "blocked", "web", "--json"]]),
    ("GET", "/workspaces/web", None, [["workspace", "list", "web", "--json"]]),
    ("POST", "/workspaces/web", {"directory": "/home/u/src/lib", "read_only": True},
     [["workspace", "add", "web", "/home/u/src/lib", "--ro", "--json"]]),
    ("POST", "/workspaces/web", {"directory": "/home/u/src/lib", "read_only": False, "confirm": True},
     [["workspace", "add", "web", "/home/u/src/lib", "--json"]]),
    ("POST", "/workspaces/web/remove", {"workspace": "/workspaces/lib", "force": True, "confirm": True},
     [["workspace", "remove", "web", "/workspaces/lib", "--force"]]),
    ("POST", "/workspaces/web", {"path": "/home/u/notes.md", "name": "notes", "read_only": True},
     [["workspace", "add", "web", "/home/u/notes.md", "--name=notes", "--ro", "--json"]]),
    # a folder of another machine (sshfs://): that host mounts it, in its canonical spelling (remotefs.parse)
    ("POST", "/workspaces/web", {"path": "sshfs://dev@build1/srv/data/", "read_only": False, "confirm": True},
     [["workspace", "add", "web", "sshfs://dev@build1/srv/data", "--json"]]),
    ("POST", "/workspaces/web/remove", {"workspace": "sshfs://dev@build1/srv/data"},
     [["workspace", "remove", "web", "sshfs://dev@build1/srv/data"]]),
    ("POST", "/workspaces/web", {"path": "smb://alice@nas/share/docs?secret=NAS_PW", "read_only": True},
     [["workspace", "add", "web", "smb://alice@nas/share/docs?secret=NAS_PW", "--ro", "--json"]]),
    ("POST", "/starts/web/mcp-live", {"server": "files", "confirm": True},
     [["mcp", "attach", "files", "web", "--live", "--json"]]),
    ("POST", "/starts/web/mcp-live", {"helper": "claude", "confirm": True},
     [["mcp", "attach", "--helper=claude", "web", "--live", "--json"]]),
    ("POST", "/starts/web/mcp-live/remove", {"server": "files", "confirm": True},
     [["mcp", "detach", "files", "web", "--live", "--json"]]),
    ("POST", "/starts/web/mcp-live/remove", {"helper": "codex", "confirm": True},
     [["mcp", "detach", "--helper=codex", "web", "--live", "--json"]]),
    # skills, subagents, commands and plugins for the running start (kits_live.py), its agent started again inside
    ("POST", "/starts/web/kits-live", {"kit": "review", "keep": True, "confirm": True},
     [["kits", "attach", "web", "review", "--keep", "--json"]]),
    ("POST", "/starts/web/kits-live", {"skill": "/home/u/skills/fresh", "confirm": True},
     [["kits", "attach", "web", "--skill=/home/u/skills/fresh", "--json"]]),
    ("POST", "/starts/web/kits-live", {"command": "/home/u/review.md", "restart": True, "confirm": True},
     [["kits", "attach", "web", "--command=/home/u/review.md", "--restart", "--json"]]),
    ("POST", "/starts/web/kits-live", {"agent_file": "/home/u/tester.md", "confirm": True},
     [["kits", "attach", "web", "--agent-file=/home/u/tester.md", "--json"]]),
    ("POST", "/starts/web/kits-live", {"plugin": "sandcastle@sandbox-ai", "confirm": True},
     [["plugins", "attach", "web", "sandcastle@sandbox-ai", "--json"]]),
    ("POST", "/starts/web/kits-live", {"skill": "/home/u/skills/notes", "allow_findings": True, "confirm": True},
     [["kits", "attach", "web", "--skill=/home/u/skills/notes", "--allow-findings", "--json"]]),
    ("POST", "/starts/web/kits-live", {"plugin": "sandcastle@sandbox-ai", "allow_findings": True, "confirm": True},
     [["plugins", "attach", "web", "sandcastle@sandbox-ai", "--allow-findings", "--json"]]),
    ("POST", "/starts/web/kits-live/remove", {"name": "fresh", "kind": "skills", "confirm": True},
     [["kits", "detach", "web", "fresh", "--kind=skills", "--json"]]),
    # one part of a kept kit: the page passes the human's answer (review 2026-12-02 r5-5)
    ("POST", "/starts/web/kits-live/remove", {"name": "fresh", "part": "this-run", "confirm": True},
     [["kits", "detach", "web", "fresh", "--this-run", "--json"]]),
    ("POST", "/starts/web/kits-live/remove", {"name": "fresh", "part": "whole-kit", "confirm": True},
     [["kits", "detach", "web", "fresh", "--whole-kit", "--json"]]),
    ("POST", "/starts/web/kits-live/remove", {"plugin": "sandcastle@sandbox-ai", "confirm": True},
     [["plugins", "detach", "web", "sandcastle@sandbox-ai", "--json"]]),
    ("POST", "/starts/web/agent-restart", {"confirm": True}, [["kits", "restart-agent", "web", "--json"]]),
    # the human looked at the agent settings the refusal named, and starts it again all the same (review 2026-12-21, G-02)
    ("POST", "/starts/web/agent-restart", {"confirm": True, "accept_workspace_changes": True},
     [["kits", "restart-agent", "web", "--accept-workspace-changes", "--json"]]),
    # the sandbox's own browser for the running start now (browser_live.py): the start's own, or the one chosen
    ("POST", "/starts/web/browser", {"confirm": True}, [["browser", "start", "--json", "--", "web"]]),
    ("POST", "/starts/web/browser", {"kind": "firefox", "control": "human", "confirm": True},
     [["browser", "start", "--control=human", "--json", "--", "web", "firefox"]]),
    # the browser in the way of a new one stopped from the page (r8 W8-5: "Stop it and start this one")
    ("DELETE", "/starts/web/browser", {"confirm": True}, [["browser", "stop", "--json", "--", "web"]]),
    # a service beside the running start now, and out again (service_live.py)
    # (the ready services of the host - --service postgres ... - for the start dialog: ready DB services of 0.2.91)
    ("GET", "/services/ready", None, [["images", "templates", "--json"]]),
    ("POST", "/starts/web/services", {"spec": "db:image=postgres,port=5432", "confirm": True},
     [["service", "add", "--json", "--", "web", "db:image=postgres,port=5432"]]),
    ("POST", "/starts/web/services/remove", {"name": "db"}, [["service", "remove", "--json", "--", "web", "db"]]),
    # a service's logs, restart and files (0.2.88: logs --service, service restart|files)
    ("POST", "/starts/web/services/restart", {"name": "pcap"}, [["service", "restart", "--json", "--", "web", "pcap"]]),
    ("POST", "/starts/web/services/logs", {"name": "pcap", "lines": 500},
     [["logs", "web", "--service", "pcap", "--lines", "500", "--json"]]),
    ("POST", "/starts/web/services/files", {}, [["service", "files", "--json", "--", "web"]]),
    # review 6 W-F3: out of a stopped or paused start (its later starts)
    ("POST", "/starts/web/mcp/remove", {"server": "files", "confirm": True}, [["mcp", "detach", "files", "web", "--json"]]),
    ("GET", "/devices/web", None, [["devices", "list", "web", "--json"]]),
    ("GET", "/device-scan", None, [["devices", "scan", "--json"]]),
    ("POST", "/devices/web", {"device": "usb:2e8a:000a", "confirm": True}, [["devices", "add", "web", "usb:2e8a:000a"]]),
    ("POST", "/devices/web/remove", {"device": "2"}, [["devices", "remove", "web", "2"]]),
    # build toolchains: the host's store, the running start's, attach (asked first), detach (forced: asked first)
    ("GET", "/toolchains", None, [["toolchain", "list", "--json"]]),
    ("GET", "/toolchains/web", None, [["toolchain", "list", "--run", "web", "--json"]]),
    ("POST", "/toolchains/web", {"toolchain": "go", "confirm": True}, [["toolchain", "attach", "web", "go", "--json"]]),
    ("POST", "/toolchains/web", {"toolchain": "jdk@21.0.13+9", "offline": True, "confirm": True},
     [["toolchain", "attach", "web", "jdk@21.0.13+9", "--offline", "--json"]]),
    ("POST", "/toolchains/web/remove", {"toolchain": "go"}, [["toolchain", "detach", "web", "go"]]),
    ("POST", "/toolchains/web/remove", {"toolchain": "go", "force": True, "confirm": True},
     [["toolchain", "detach", "web", "go", "--force"]]),
    ("POST", "/limits/web", {"memory": "4g", "cpus": "2"}, [["limits", "web", "--show", "--json"],
                                                           ["limits", "web", "--memory=4g", "--cpus=2"]]),
    ("POST", "/limits/web", {"memory": "64g", "confirm": True}, [["limits", "web", "--memory=64g"]]),
    ("POST", "/limits/web", {"pids": "none", "confirm": True}, [["limits", "web", "--pids=none"]]),
    ("POST", "/limits/web", {"swap": "0", "confirm": True}, [["limits", "web", "--swap=0"]]),  # (0.2.90)
    ("GET", "/limits/web", None, [["limits", "web", "--show", "--json"]]),
    ("GET", "/presets", None, [["presets", "list", "--json"]]),
    # each agent's cloud models with their effort levels (the start form's Model and Effort choices)
    ("GET", "/models", None, [["models", "--json"]]),
    ("GET", "/preset-categories", None, [["presets", "categories", "--json"]]),
    ("GET", "/vpn", None, [["vpn", "list", "--json"]]),
    ("GET", "/team-choices", None, [["vpn", "list", "--json"]]),  # hotfix 0.1.96: a new team's members and VPNs
    ("POST", "/vpn", {"name": "mv", "kind": "mullvad", "secret": "MULLVAD", "location": "se-sto"},
     [["vpn", "add", "mv", "--mullvad", "--account-secret=MULLVAD", "--location=se-sto"]]),
    ("POST", "/vpn/mv/check", {}, [["vpn", "check", "mv"]]),
    ("POST", "/vpn/mv/set", {"settings": {"provider": "office", "exit-node": "none"}, "confirm": True},
     [["vpn", "set", "--provider=office", "--exit-node=none", "--", "mv"]]),
    ("DELETE", "/vpn/mv", {"confirm": True}, [["vpn", "remove", "mv"]]),
    ("GET", "/ssh/sessions", None, [["ssh-keys", "sessions", "--json"]]),
    ("GET", "/ssh/sessions/agent-run", None, [["ssh-keys", "sessions", "agent-run", "--json"]]),
    ("GET", "/ssh/recording/agent-run/s0001", None, [["ssh-keys", "replay", "agent-run", "s0001", "--json"]]),
    ("GET", "/bridges", None, [["bridge", "list", "--hosts", "--json"]]),
    ("GET", "/bridges/ct2:0123abcd", None, [["bridge", "show", "ct2:0123abcd", "--json"]]),
    ("POST", "/bridges", {"a": "web", "b": "ct2:docs", "allow": ["message", "files:ro:src"], "dry_run": True},
     [["bridge", "add", "web", "ct2:docs", "--allow=message,files:ro:src", "--ask=first", "--dry-run", "--json"]]),
    ("POST", "/bridges", {"a": "ct2:web", "b": "ct3:docs", "allow": ["watch"], "both": True, "until": "2h",
                          "observer_actions": ["alert", "pause"], "limits": {"rate": "30"}, "confirm": True},
     [["bridge", "add", "ct2:web", "ct3:docs", "--allow=watch", "--both", "--until=2h", "--ask=first",
       "--observer-actions=alert,pause", "--limit=rate=30", "--json"]]),
    ("POST", "/bridges/0123abcd/revoke", {"confirm": True}, [["bridge", "revoke", "0123abcd"]]),
    ("POST", "/bridges/ct2:0123abcd/resume", {"confirm": True}, [["bridge", "resume", "ct2:0123abcd"]]),
    ("GET", "/canaries", None, [["canaries", "log", "--json"]]),
    ("GET", "/canaries/web", None, [["canaries", "log", "web", "--json"]]),
    ("GET", "/safeguards", None, [["safeguards", "--json", "--tail", "500", "--all"]]),
    ("GET", "/safeguards/web", None, [["safeguards", "--json", "--tail", "500", "--", "web"]]),
    ("POST", "/test", {}, [["--version"], ["doctor", "--json"]]),
    ("GET", "/kits", None, [["kits", "list", "--json"]]),
    ("POST", "/kits", {"name": "mv", "agents": ["claude"]}, [["kits", "new", "--agent=claude", "--", "mv"]]),
    ("POST", "/kits/mv/add-skill", {"path": "/home/u/skills/review", "as": "", "agents": ["claude"], "create": False,
                                    "confirm": True},
     [["kits", "add-skill", "--agent=claude", "--", "mv", "/home/u/skills/review"]]),
    ("POST", "/kits/mv/new-skill", {"skill": "notes", "description": "when noting", "agents": [], "create": False},
     [["kits", "new-skill", "--description=when noting", "--", "mv", "notes"]]),
    ("POST", "/kits/mv/add-plugin", {"plugin": "egm@sandbox-ai", "agent": "claude", "source": "", "create": False,
                                     "confirm": True},
     [["kits", "add-plugin", "--agent=claude", "--", "mv", "egm@sandbox-ai"]]),
    ("POST", "/kits/mv/remove-skill", {"skill": "notes", "agents": ["claude"], "confirm": True},
     [["kits", "remove-skill", "--agent=claude", "--", "mv", "notes"]]),
    ("POST", "/kits/mv/remove-plugin", {"plugin": "egm@sandbox-ai", "agent": "claude", "confirm": True},
     [["kits", "remove-plugin", "--agent=claude", "--", "mv", "egm@sandbox-ai"]]),
    ("DELETE", "/kits/mv", {"confirm": True}, [["kits", "delete", "--yes", "--", "mv"]]),
    # what the agents there have of their own (kits host-list, host-show) and an import of the parts chosen
    ("GET", "/agent-parts", None, [["kits", "host-list", "--json"]]),
    ("GET", "/agent-parts/claude%3Askill%3Apdf", None, [["kits", "host-show", "--json", "--", "claude:skill:pdf"]]),
    ("POST", "/agent-parts-import", {"parts": ["claude:skill:pdf"], "kit": "mv", "new": False, "agents": [],
                                     "allow_secrets": False, "confirm": True},
     [["kits", "host-import", "--kit=mv", "--", "claude:skill:pdf"]]),
    # the System monitor page: what the runs use now, and the history of a span
    ("GET", "/monitor", None, [["top", "--json", "--no-measure"]]),
    ("GET", "/monitor/usage/24h", None, [["stats", "usage", "--since", "24h", "--json", "--series", "--by", "run"]]),
    # the usage limits on that page: one read-only command (no --poll: it asks no provider)
    ("GET", "/usage-limits", None, [["llm", "limits", "--json"]]),
    # the marketplace browser of the Kits page
    ("GET", "/marketplaces", None, [["plugins", "marketplaces", "--json"]]),
    ("GET", "/plugins-status", None, [["plugins", "--status"]]),  # review 6: the app's "Plugin status" in the web
    ("POST", "/kits/mv/enable-plugin", {"plugin": "egm@sandbox-ai", "agent": "claude", "confirm": True},
     [["kits", "enable-plugin", "--agent=claude", "--", "mv", "egm@sandbox-ai"]]),
    ("POST", "/kits/mv/disable-plugin", {"plugin": "egm@sandbox-ai", "agent": "claude", "confirm": True},
     [["kits", "disable-plugin", "--agent=claude", "--", "mv", "egm@sandbox-ai"]]),
    ("POST", "/kits/mv/remove-marketplace", {"marketplace": "acme", "with_plugins": True, "confirm": True},
     [["kits", "remove-marketplace", "--with-plugins", "--", "mv", "acme"]]),
    ("POST", "/kits/mv/import-marketplace", {"marketplace": "cx", "from": "codex", "confirm": True},
     [["kits", "import-marketplace", "--from=codex", "--", "mv", "cx"]]),
    ("POST", "/kits/default/add-plugin", {"plugin": "egm@sandbox-ai", "agent": "claude", "confirm": True},
     [["kits", "add-plugin", "--agent=claude", "--", "default", "egm@sandbox-ai"]]),
    # management: rename, history, gc, untaint, answers given before, secrets
    ("POST", "/starts/web/rename", {"new": "web-2"}, [["rename", "web", "web-2"]]),
    # a session as one file (sandbox-ai board export), and such a file taken in: its plan, then confirmed
    ("POST", "/starts/web/export", {}, [["board", "export", "--session=web", "-"]]),
    ("POST", "/board-import", {"bundle": BUNDLE, "map": {"<folder:proj>": "/srv/p"}, "values": {"db-password": "dev"},
                               "as": "copy"},
     [["board", "import", "-", "--json", "--check", "--map=<folder:proj>=/srv/p", "--value=db-password=dev",
       "--as=copy"]]),
    ("POST", "/board-import", {"bundle": BUNDLE, "check": False, "replace": ["mcp:own"], "confirm": True},
     [["board", "import", "-", "--json", "--yes", "--replace=mcp:own"]]),
    ("GET", "/starts/web/history", None, [["list", "--history", "web", "--json"]]),
    ("GET", "/starts/web/why", None, [["why", "web"]]),
    # a start's own logs, read only (sandbox-ai logs NAME --supervisor|--launcher|--mcp-calls, logs NAME, approvals
    # history NAME)
    ("GET", "/starts/web/logs/supervisor", None, [["logs", "web", "--supervisor", "--json", "--lines", "5000"]]),
    ("GET", "/starts/web/logs/mcp-calls/since/40", None,
     [["logs", "web", "--mcp-calls", "--json", "--lines", "5000", "--since", "40"]]),
    ("GET", "/starts/web/logs/launcher", None, [["logs", "--launcher", "--json", "--lines", "5000"]]),
    ("GET", "/starts/web/logs/summary", None, [["logs", "web"]]),
    ("GET", "/starts/web/logs/approvals", None, [["approvals", "history", "web"]]),
    # the workspace review (sandbox-ai workspace review): every project's, Keep, Restore (confirmed)
    ("GET", "/workspace-review", None, [["workspace", "review", "--all", "--json"]]),
    ("POST", "/workspace-review/keep", {"log_dir": "/srv/logs/app", "run": "claude-1a2b", "path": "/work/.vscode/x"},
     [["workspace", "review", "claude-1a2b", "--log-dir=/srv/logs/app", "--keep=/work/.vscode/x", "--json"]]),
    ("POST", "/workspace-review/restore", {"log_dir": "/srv/logs/app", "run": "claude-1a2b", "path": "/work/package.json",
                                           "confirm": True},
     [["workspace", "review", "claude-1a2b", "--log-dir=/srv/logs/app", "--restore=/work/package.json", "--yes",
       "--json"]]),
    # the supply-chain check of a project (sandbox-ai supply-chain check): offline, and online (confirmed)
    ("POST", "/rules-check", {"project": "/srv/app"}, [["rules", "check", "--json", "--project=/srv/app"]]),
    ("POST", "/supply-chain", {"path": "/srv/app"},
     [["supply-chain", "check", "/srv/app", "--json", "--fail-on", "never"]]),
    ("POST", "/supply-chain", {"path": "/srv/app", "online": True, "confirm": True},
     [["supply-chain", "check", "/srv/app", "--json", "--fail-on", "never", "--online"]]),
    # the MCP tool definitions pinned per project (sandbox-ai mcp tools): listed, shown, re-pinned, forgotten
    ("GET", "/mcp-tools", None, [["mcp", "tools", "--all", "--json"]]),
    ("POST", "/mcp-tools/show", {"project": "/srv/app", "server": "files"},
     [["mcp", "tools", "files", "--json", "--project=/srv/app"]]),
    ("POST", "/mcp-tools/repin", {"project": "/srv/app", "server": "files", "confirm": True},
     [["mcp", "tools", "files", "--repin", "--json", "--project=/srv/app"]]),
    ("POST", "/mcp-tools/forget", {"project": "/srv/app", "server": "files", "confirm": True},
     [["mcp", "tools", "files", "--forget", "--json", "--project=/srv/app"]]),
    # a start's workspace checkpoints (sandbox-ai checkpoint): listed, taken, compared, previewed, restored, deleted
    ("GET", "/starts/web/checkpoints", None, [["checkpoint", "list", "web", "--json"]]),
    ("POST", "/starts/web/checkpoints", {"label": "before the refactoring"},
     [["checkpoint", "create", "web", "--json", "--label=before the refactoring"]]),
    ("GET", "/checkpoints/20261117-120000-abcdef/diff", None,
     [["checkpoint", "diff", "20261117-120000-abcdef", "--json"]]),
    ("GET", "/checkpoints/20261117-120000-abcdef/restore", None,
     [["checkpoint", "restore", "20261117-120000-abcdef", "--dry-run", "--json"]]),
    ("POST", "/checkpoints/20261117-120000-abcdef/restore", {"paths": ["src/app.py"], "confirm": True},
     [["checkpoint", "restore", "20261117-120000-abcdef", "--yes", "--json", "--path=src/app.py"]]),
    ("POST", "/checkpoints/20261117-120000-abcdef/delete", {"confirm": True},
     [["checkpoint", "delete", "20261117-120000-abcdef", "--yes"]]),
    # a start's agent memory and session files (read only), its folder as one archive (confirmed: session-export)
    ("GET", "/starts/web/memory/auto", None, [["session", "memory", "web", "--from=auto", "--json"]]),
    ("GET", "/starts/web/memory/store/.claude%2FCLAUDE.md", None,
     [["session", "memory", "web", "--from=store", "--json", "--file=.claude/CLAUDE.md"]]),
    ("GET", "/starts/web/session-files", None, [["session", "files", "web", "--json"]]),
    ("GET", "/starts/web/session-files/.claude%2Fprojects%2F-work%2Fs1.jsonl", None,
     [["session", "files", "web", "--json", "--file=.claude/projects/-work/s1.jsonl"]]),
    ("GET", "/starts/web/session-files/.claude%2Fprojects%2F-work%2Fs1.jsonl/full", None,
     [["session", "files", "web", "--json", "--file=.claude/projects/-work/s1.jsonl", "--full"]]),
    # a search in them (read only): the pattern, the text and the case as session files --search takes them
    ("POST", "/starts/web/session-files-search", {"pattern": "*.jsonl", "text": "deploy", "case": True},
     [["session", "files", "web", "--json", "--search=*.jsonl", "--text=deploy", "--case"]]),
    ("POST", "/starts/web/session-files-search", {"pattern": ".claude/**/s?.jsonl"},
     [["session", "files", "web", "--json", "--search=.claude/**/s?.jsonl"]]),
    ("POST", "/starts/web/session-export", {"path": "/srv/out/web.tar.gz", "confirm": True},
     [["session", "export", "web", "--json", "--", "/srv/out/web.tar.gz"]]),
    # a file marked as a login or key: listed like the others, its text only after a question (show-secret-file); an
    # export takes logins and keys in only when asked for and confirmed (session-export-secrets)
    ("POST", "/starts/web/session-files/.claude%2Fprojects%2F-work%2Ftoken.jsonl/secret", {"confirm": True},
     [["session", "files", "web", "--json", "--file=.claude/projects/-work/token.jsonl", "--show-secret"]]),
    ("POST", "/starts/web/session-files/.claude%2Fprojects%2F-work%2Ftoken.jsonl/secret", {"confirm": True, "full": True},
     [["session", "files", "web", "--json", "--file=.claude/projects/-work/token.jsonl", "--full", "--show-secret"]]),
    ("POST", "/starts/web/memory/home/.claude%2Fprojects%2F-work%2Fmemory%2Fapi-token.md/secret", {"confirm": True},
     [["session", "memory", "web", "--from=home", "--json", "--file=.claude/projects/-work/memory/api-token.md",
       "--show-secret"]]),
    ("POST", "/starts/web/session-export", {"path": "/srv/out/web.tar.gz", "include_secrets": True, "confirm": True},
     [["session", "export", "web", "--json", "--include-secrets", "--yes", "--", "/srv/out/web.tar.gz"]]),
    # a session's state: its workspace's files into the archive too; a second session from it (session duplicate:
    # logins and keys and approvals only confirmed); an archive taken as a session (session import: checked first,
    # then confirmed)
    ("POST", "/starts/web/session-export", {"path": "/srv/out/web.tar.gz", "with_workspace": True, "confirm": True},
     [["session", "export", "web", "--json", "--with-workspace", "--", "/srv/out/web.tar.gz"]]),
    ("POST", "/starts/web/session-duplicate", {"new": "web-2", "with_workspace": True},
     [["session", "duplicate", "web", "web-2", "--json", "--with-workspace"]]),
    ("POST", "/starts/web/session-duplicate", {"new": "web-2", "with_workspace": True, "folder": "/srv/Kopie ü"},
     [["session", "duplicate", "web", "web-2", "--json", "--with-workspace", "--folder", "/srv/Kopie ü"]]),
    ("POST", "/starts/web/session-duplicate", {"new": "web-2", "folder": "/srv/other"},
     [["session", "duplicate", "web", "web-2", "--json", "--folder", "/srv/other"]]),
    ("POST", "/starts/web/session-duplicate", {"new": "web-2", "include_secrets": True, "confirm": True},
     [["session", "duplicate", "web", "web-2", "--json", "--include-secrets", "--yes"]]),
    # a new sandbox with a session's settings (its plan, then started), a preset of yours of them (R3-A, B13)
    ("POST", "/starts/web/new-from", {}, [["session", "new-from", "web", "--json"]]),
    ("POST", "/starts/web/new-from", {"as": "web-2", "workspaces": ["/srv/neu"], "start": True},
     [["session", "new-from", "web", "--json", "--name", "web-2", "--workspace", "/srv/neu", "--start"]]),
    ("POST", "/starts/web/preset", {"id": "my-web", "title": "web"},
     [["session", "preset", "web", "--as", "my-web", "--title", "web", "--json"]]),
    ("GET", "/starts/web/options", None, [["session", "options", "web", "--json"]]),
    ("POST", "/starts/web/options", {"drop": ["allow-host=example.org"]},
     [["session", "options", "web", "--drop-option=allow-host=example.org", "--json"]]),
    ("POST", "/session-import", {"path": "/srv/in/web.tar.gz", "map": [["/home/me/w", "/srv/w"]], "check": True},
     [["session", "import", "--json", "--map=/home/me/w=/srv/w", "--check", "--", "/srv/in/web.tar.gz"]]),
    ("POST", "/session-import", {"path": "/srv/in/web.tar.gz", "as": "web", "replace": True, "grant_approvals": True,
                                 "confirm": True},
     [["session", "import", "--json", "--as", "web", "--replace", "--grant-approvals", "--yes", "--",
       "/srv/in/web.tar.gz"]]),
    # ... and only the archive its check looked at (review 0.2.81 c: "checked", the check's manifest_sha256)
    ("POST", "/session-import", {"path": "/srv/in/web.tar.gz", "checked": "ab" * 32, "confirm": True},
     [["session", "import", "--json", "--yes", "--checked=" + "ab" * 32, "--", "/srv/in/web.tar.gz"]]),
    # the logins of the sessions (read only), and one imported as the central login (confirmed: login-import; only
    # the login shown, by its fingerprint)
    ("GET", "/session-logins", None, [["login", "--status", "--sessions", "--json"]]),
    # an agent login for a sandbox that runs: shown first (check_only), then given with the fingerprint shown
    ("POST", "/session-logins/give", {"run": "web", "agent": "codex", "check_only": True},
     [["login", "give", "web", "codex", "--dry-run", "--json"]]),
    ("POST", "/session-logins/give", {"run": "web", "from_session": "other", "fingerprint": "abcdef12",
                                      "restart": True, "confirm": True},
     [["login", "give", "web", "--from-session=other", "--yes", "--expect=abcdef12", "--restart", "--json"]]),
    # Claude Code's setup token: given to a session (Login... on its row), kept from a secret, forgotten (asked first)
    ("POST", "/session-logins/give", {"run": "web", "agent": "claude", "setup_token": True, "fingerprint": "abcdef12",
                                      "confirm": True},
     [["login", "give", "web", "claude", "--setup-token", "--yes", "--expect=abcdef12", "--json"]]),
    # a named login (sandbox-ai login claude --name work) given by its name
    ("POST", "/session-logins/give", {"run": "web", "agent": "claude", "login": "work", "fingerprint": "abcdef12",
                                      "confirm": True},
     [["login", "give", "web", "claude", "--name=work", "--yes", "--expect=abcdef12", "--json"]]),
    # what wins over a session's login file (a token in its ~/.claude/settings.json) taken out, its agent restarted
    ("POST", "/session-logins/unshadow", {"run": "web", "agent": "claude", "restart": True, "confirm": True},
     [["login", "give", "web", "claude", "--unshadow", "--yes", "--restart", "--json"]]),
    ("GET", "/login-overview", None, [["login", "--status", "--json"]]),
    ("POST", "/claude-setup-token", {"from_secret": "MY_SETUP_TOKEN", "confirm": True},
     [["login", "claude", "--setup-token", "--from-secret=MY_SETUP_TOKEN"]]),
    ("POST", "/claude-setup-token", {"forget": True, "confirm": True},
     [["login", "claude", "--setup-token", "--logout"]]),
    ("POST", "/session-logins/import", {"agent": "codex", "name": "web", "fingerprint": "abcdef12", "confirm": True},
     [["login", "codex", "--from-session", "web", "--yes", "--expect=abcdef12", "--json"]]),
    ("POST", "/session-logins/import", {"agent": "claude", "name": "web", "fingerprint": "0123abcd", "replace": True,
                                        "confirm": True},
     [["login", "claude", "--from-session", "web", "--yes", "--expect=0123abcd", "--replace", "--json"]]),
    ("GET", "/gc", None, [["gc", "--dry-run", "--json"]]),
    ("GET", "/gc/14", None, [["gc", "--dry-run", "--json", "--older-than=14"]]),
    ("POST", "/gc", {"older_than": 14, "confirm": True}, [["gc", "--json", "--older-than=14"]]),
    # the storage check: its plan of the host and of one start (nothing applied), an item of it applied (asked)
    ("GET", "/gc/report", None, [["gc", "--report", "--json"]]),
    ("GET", "/gc/check", None, [["gc", "--check", "--dry-run", "--json"]]),
    ("GET", "/gc/check/web", None, [["gc", "--check", "--dry-run", "--json", "--home", "web"]]),
    ("POST", "/gc/apply", {"argv": ["gc", "--only", "--compact-transcripts", "30", "--home", "web", "--yes"],
                           "confirm": True},
     [["gc", "--only", "--compact-transcripts", "30", "--home", "web", "--yes", "--json"]]),
    ("POST", "/gc/apply", {"argv": ["gc", "--pack", "--home", "web", "--yes"], "confirm": True},
     [["gc", "--pack", "--home", "web", "--yes", "--json"]]),
    ("POST", "/net/web/untaint", {"confirm": True}, [["net", "untaint", "web"]]),
    ("POST", "/net/web/resume-writes", {"confirm": True}, [["net", "resume-writes", "web"]]),
    # whose HTTPS and HTTP the proxy reads the name of before it asks (sandbox-ai net peek: ARTEX's off at a start)
    ("POST", "/net/web/peek", {"part": "artex", "on": True}, [["net", "peek", "web", "--part", "artex", "on"]]),
    ("POST", "/net/web/peek", {"part": "agent", "on": False}, [["net", "peek", "web", "--part", "agent", "off"]]),
    # a running start's security mode (sandbox-ai mode): shown, a change planned (its dry run: a read), made while it
    # runs (planned first; a laxer one after its confirmation), or with a restart
    ("GET", "/mode/web", None, [["mode", "web", "--json"]]),
    ("POST", "/mode/web", {"mode": "high", "dry_run": True}, [["mode", "web", "high", "--dry-run", "--json"]]),
    ("POST", "/mode/web", {"mode": "high"}, [["mode", "web", "high", "--dry-run", "--json"],
                                             ["mode", "web", "high", "--yes", "--json"]]),
    # (confirmed: the one command, no plan first - it refuses a floor by itself)
    ("POST", "/mode/web", {"mode": "low", "confirm": True}, [["mode", "web", "low", "--yes", "--json"]]),
    ("POST", "/mode/web", {"mode": "high", "restart": True, "drop": ["allow-host"], "confirm": True},
     [["mode", "web", "high", "--yes", "--restart", "--drop-option=allow-host", "--json"]]),
    # ... asking what its restart releases again for the run first (the page's question: keep NAME --last-run)
    ("POST", "/mode/web", {"mode": "high", "restart": True, "again": ["host:a.example"], "confirm": True},
     [["mode", "web", "high", "--yes", "--restart", "--again-only=host:a.example", "--json"]]),
    ("POST", "/mode/web", {"mode": "high", "restart": True, "again": False, "confirm": True},
     [["mode", "web", "high", "--yes", "--restart", "--no-again", "--json"]]),
    # Pentest Mode of a running start (sandbox-ai pentest): shown, on after its confirmation (with a restart too), off
    ("GET", "/pentest/web", None, [["pentest", "web", "status", "--json"]]),
    ("POST", "/pentest/web", {"on": True, "confirm": True}, [["pentest", "web", "on", "--yes", "--json"]]),
    ("POST", "/pentest/web", {"on": True, "restart": True, "confirm": True},
     [["pentest", "web", "on", "--yes", "--restart", "--json"]]),
    ("POST", "/pentest/web", {"on": False}, [["pentest", "web", "off", "--json"]]),
    ("GET", "/approvals-history", None, [["approvals", "history"]]),
    ("GET", "/remembered", None, [["approvals", "remembered", "--json"]]),
    ("POST", "/remembered/forget", {"project": "/srv/project", "entry": "pypi.org", "confirm": True},
     [["approvals", "forget", "/srv/project", "pypi.org"]]),
    ("GET", "/secrets", None, [["secrets", "list"]]),
    ("POST", "/secrets/GH_TOKEN", {"secret": "ghp-matrix-value", "confirm": True}, [["secrets", "set", "GH_TOKEN"]]),
    ("DELETE", "/secrets/GH_TOKEN", {"confirm": True}, [["secrets", "delete", "GH_TOKEN"]]),
    # another name for a secret (carried through what names it); a secret kept on another host as well
    ("POST", "/secrets/GH_TOKEN/rename", {"new": "GH_PUSH", "confirm": True},
     [["secrets", "rename", "GH_TOKEN", "GH_PUSH"]]),
    ("POST", "/secrets/GH_TOKEN/send", {"host": "ct2", "as": "GH_COPY", "replace": True, "confirm": True},
     [["secrets", "send", "GH_TOKEN", "ct2", "--yes", "--as=GH_COPY", "--replace"]]),
    # the primary password of the host's private files: what protects them, unlock, lock, a first password
    ("GET", "/vault", None, [["secrets", "status", "--json"]]),
    ("POST", "/vault/unlock", {"password": "matrix-primary-password", "for": "30m"},
     [["secrets", "unlock", "--password-stdin", "--for", "30m"]]),
    ("POST", "/vault/lock", {}, [["secrets", "lock"]]),
    ("POST", "/vault/new", {"password": "matrix-primary-password"}, [["secrets", "password", "set", "--password-stdin"]]),
    # the parity actions (Projects, MCP servers, Logins, Images, Activity and the rest)
    ("GET", "/projects", None, [["wizard", "trust", "--list", "--json"]]),
    ("POST", "/projects/review", {"path": "/srv/project/.sandbox-ai.json"},
     [["wizard", "trust", "/srv/project/.sandbox-ai.json", "--show", "--json"]]),
    ("POST", "/projects/trust", {"path": "/srv/project/.sandbox-ai.json", "digest": "b" * 64, "confirm": True},
     [["wizard", "trust", "/srv/project/.sandbox-ai.json", "--digest=" + "b" * 64]]),
    ("POST", "/projects/forget", {"path": "/srv/project/.sandbox-ai.json", "confirm": True},
     [["wizard", "forget", "/srv/project/.sandbox-ai.json"]]),
    ("GET", "/mcp", None, [["mcp", "list", "--json"]]),
    ("POST", "/mcp", {"entry": "hub:capa", "unsigned": True, "confirm": True}, [["mcp", "add", "--unsigned", "hub:capa"]]),
    # a remote MCP server hosted on the internet (mcp add NAME --url URL; a name it has replaced only when confirmed:
    # tests/test_web_deadend_r20.py)
    ("POST", "/mcp-remote", {"name": "hosted", "url": "https://mcp.example.org/mcp", "confirm": True},
     [["mcp", "add", "--url=https://mcp.example.org/mcp", "hosted"]]),
    ("POST", "/mcp-catalog", {"catalogs": []}, [["mcp", "catalog", "--json"]]),
    ("POST", "/mcp/files/start", {"vpn": "mv"}, [["mcp", "start", "--vpn=mv", "--json", "files"]]),
    ("POST", "/mcp/files/start", {"for": "web", "confirm": True}, [["mcp", "start", "--for=web", "--json", "files"]]),
    ("POST", "/mcp/files/start", {"for": "web", "restart": True, "again": True, "confirm": True},
     [["mcp", "start", "--for=web", "--json", "--restart", "--again", "files"]]),
    ("POST", "/mcp/files/stop", {"confirm": True}, [["mcp", "stop", "files"]]),
    ("POST", "/mcp/files/remove", {"confirm": True}, [["mcp", "remove", "files", "--yes", "--json"]]),
    # a server of yours changed for every later start (sandbox-ai mcp set: dead-end round R30)
    ("POST", "/mcp/files/set", {"memory": "2g", "network": "targets", "allow_tcp": ["10.0.0.5:22"], "confirm": True},
     [["mcp", "set", "files", "--memory=2g", "--network=targets", "--allow-tcp=10.0.0.5:22", "--json"]]),
    ("GET", "/git-logins", None, [["git-logins", "list", "--json"]]),
    ("POST", "/git-logins", {"url": "https://github.com", "secret": "GH_TOKEN", "confirm": True},
     [["git-logins", "add", "--secret=GH_TOKEN", "https://github.com"]]),
    ("POST", "/git-logins/remove", {"url": "https://github.com", "confirm": True},
     [["git-logins", "remove", "https://github.com"]]),
    ("POST", "/git-logins/check", {}, [["git-logins", "check"]]),
    # a login edited in place (git-logins edit, publish-logins edit), asked first
    ("POST", "/git-logins/edit", {"url": "https://github.com", "new_url": "https://git.example.org", "user": "alice",
                                  "secret": "GH_TOKEN", "confirm": True},
     [["git-logins", "edit", "--url=https://git.example.org", "--user=alice", "--secret=GH_TOKEN", "--",
       "https://github.com"]]),
    ("POST", "/publish-logins/pypi/edit", {"secret": "PYPI2", "url": "default", "confirm": True},
     [["publish-logins", "edit", "--secret=PYPI2", "--url=default", "pypi"]]),
    ("GET", "/publish-logins", None, [["publish-logins", "list", "--json"]]),
    ("GET", "/publish-logins/kinds", None, [["publish-logins", "kinds"]]),
    ("GET", "/login-status", None, [["login", "--status"]]),
    # (confirmed: one that replaces a login is asked first, review 5 L9; the check reads the list)
    ("POST", "/publish-logins", {"kind": "pypi", "secret": "PYPI", "confirm": True},
     [["publish-logins", "add", "--secret=PYPI", "pypi"]]),
    ("POST", "/publish-logins/check", {}, [["publish-logins", "check"]]),
    ("POST", "/publish-logins/pypi/remove", {"confirm": True}, [["publish-logins", "remove", "pypi"]]),
    # phone notifications (sandbox-ai notify): channels by secret names; add and remove asked first
    ("GET", "/notify", None, [["notify", "list", "--json"]]),
    ("POST", "/notify", {"name": "phone", "kind": "ntfy", "url": "https://ntfy.sh", "topic": "alerts-4f9c2a7b1d",
                         "token_secret": "NTFY", "events": ["questions", "alarms", "run-failed"], "when": "always",
                         "detail": "minimal", "quiet": "22:00-07:00", "rate": 120, "confirm": True},
     [["notify", "add", "--ntfy=https://ntfy.sh/alerts-4f9c2a7b1d", "--token-secret=NTFY",
       "--events=questions,alarms,run-failed", "--when=always", "--detail=minimal", "--rate=120",
       "--quiet=22:00-07:00", "--", "phone"]]),
    ("POST", "/notify", {"name": "tg", "kind": "telegram", "bot_token_secret": "TG_BOT", "chat": "-1001", "confirm": True},
     [["notify", "add", "--telegram", "--bot-token-secret=TG_BOT", "--chat=-1001", "--events=questions,alarms",
       "--when=away", "--detail=normal", "--rate=60", "--", "tg"]]),
    ("POST", "/notify", {"name": "wa", "kind": "whatsapp", "phone_id": "106540352242922", "token_secret": "WA",
                         "to": "+4917612345678", "template": "sandbox_alert", "language": "de", "confirm": True},
     [["notify", "add", "--whatsapp", "--phone-id=106540352242922", "--recipient=+4917612345678",
       "--template=sandbox_alert", "--language=de", "--token-secret=WA", "--events=questions,alarms", "--when=away",
       "--detail=normal", "--rate=60", "--", "wa"]]),
    ("POST", "/notify", {"name": "hook", "kind": "webhook", "url_secret": "HOOK_URL", "confirm": True},
     [["notify", "add", "--webhook-secret=HOOK_URL", "--events=questions,alarms", "--when=away", "--detail=normal",
       "--rate=60", "--", "hook"]]),
    ("POST", "/notify/phone/remove", {"confirm": True}, [["notify", "remove", "phone"]]),
    # the logins of that host's web interface (Hosts › Web logins…; dead-end R09): listed, one removed (asked first)
    ("GET", "/web-users", None, [["web", "user", "list"]]),
    ("POST", "/web-users/web/remove", {"confirm": True}, [["web", "user", "remove", "web"]]),
    ("POST", "/notify/phone/test", {}, [["notify", "test", "phone"]]),
    ("POST", "/notify-link", {"url": "https://web.example.org:8443"},
     [["notify", "link", "https://web.example.org:8443"]]),
    ("POST", "/notify-link", {"url": None}, [["notify", "link", "--none"]]),
    # scheduled runs (sandbox-ai schedule): add, remove and the timer asked first
    ("GET", "/schedules", None, [["schedule", "list", "--json"]]),
    ("GET", "/schedules/nightly", None, [["schedule", "show", "nightly", "--json"]]),
    ("GET", "/schedules/nightly/history", None, [["schedule", "history", "nightly", "--json"]]),
    ("GET", "/schedules/nightly/report", None, [["schedule", "report", "nightly"]]),
    ("GET", "/schedules/nightly/report/20261117-030000-abcd", None,
     [["schedule", "report", "nightly", "20261117-030000-abcd"]]),
    ("POST", "/schedules", {"name": "nightly", "cron": "0 3 * * 1-5", "agent": "codex", "options": ["--offline"],
                            "agent_args": ["exec", "review"], "ask": "allow", "limit": "30m", "workdir": "/srv/app",
                            "commit": "nightly", "keep_starts": 2, "notify": False, "replace": True, "confirm": True},
     [["schedule", "add", "--cron=0 3 * * 1-5", "--workdir=/srv/app", "--commit=nightly", "--ask=allow", "--limit=30m",
       "--missed=once", "--keep-starts=2", "--no-notify", "--replace", "nightly", "--", "codex", "--offline", "--",
       "exec", "review"]]),
    ("POST", "/schedules/nightly/run", {}, [["schedule", "run-now", "nightly"]]),
    ("POST", "/schedules/nightly/pause", {}, [["schedule", "pause", "nightly"]]),
    ("POST", "/schedules/nightly/resume", {}, [["schedule", "resume", "nightly"]]),
    ("POST", "/schedules/nightly/remove", {"keep_history": True, "confirm": True},
     [["schedule", "remove", "nightly", "--keep-history"]]),
    ("POST", "/schedules-timer", {"on": False, "confirm": True}, [["schedule", "disable"]]),
    # the update mode (sandbox-ai update mode): shown, and changed asked first
    ("GET", "/update-mode", None, [["update", "mode", "--json"]]),
    ("POST", "/update-mode", {"mode": "auto", "at": "02:00-04:00", "confirm": True},
     [["update", "mode", "auto", "--at=02:00-04:00", "--json"]]),
    ("POST", "/update-mode", {"mode": "off", "confirm": True}, [["update", "mode", "off", "--json"]]),
    ("GET", "/identities", None, [["identities", "list", "--json"]]),
    ("GET", "/identities/work", None, [["identities", "show", "--json", "work"]]),
    ("POST", "/identities", {"identity": "work", "email": "a@example.org"},
     [["identities", "add", "--email=a@example.org", "work"]]),
    ("POST", "/identities/work", {"name": "A B"}, [["identities", "set", "--name=A B", "work"]]),
    ("POST", "/identities/work/login", {"url": "https://github.com", "secret": "GH_WORK", "confirm": True},
     [["identities", "login", "--secret=GH_WORK", "work", "https://github.com"]]),
    ("POST", "/identities/work/publish", {"kind": "npm", "secret": "NPM_WORK", "confirm": True},
     [["identities", "publish", "--secret=NPM_WORK", "work", "npm"]]),
    ("POST", "/identities/work/logout", {"url": "https://github.com", "confirm": True},
     [["identities", "logout", "work", "https://github.com"]]),
    ("POST", "/identities/work/unpublish", {"kind": "npm", "confirm": True}, [["identities", "unpublish", "work", "npm"]]),
    ("DELETE", "/identities/work", {"confirm": True}, [["identities", "remove", "work"]]),
    ("POST", "/identities-check", {}, [["identities", "check"]]),
    ("POST", "/net/web/keep", {"all": False, "confirm": True}, [["net", "show", "web", "--keep"]]),
    ("GET", "/starts/all", None, [["list", "--all", "--json"]]),
    ("GET", "/presets/development", None, [["presets", "show", "--json", "development"]]),
    ("POST", "/presets/development/check", {"values": {}, "agent": "claude"},
     [["presets", "check", "--agent=claude", "development"]]),
    ("GET", "/preset-dirs", None, [["presets", "dirs", "list", "--json"]]),
    ("POST", "/preset-dirs", {"directory": "/srv/presets", "confirm": True}, [["presets", "dirs", "add", "/srv/presets"]]),
    ("POST", "/preset-dirs/remove", {"directory": "/srv/presets"}, [["presets", "dirs", "remove", "/srv/presets"]]),
    ("GET", "/canaries/web/list", None, [["canaries", "list", "web", "--json"]]),
    ("POST", "/canaries/web/tokens", {"confirm": True}, [["canaries", "list", "web", "--tokens", "--json"]]),
    ("POST", "/canaries/web/resume", {"canary": True}, [["canaries", "resume", "web"]]),  # (its own flag: CONFIRM_KEYS)
    ("GET", "/kits/mv", None, [["kits", "show", "--json", "--", "mv"]]),
    ("POST", "/kits/mv/add-hook", {"file": "/srv/hooks/guard.sh", "agents": [], "confirm": True},
     [["kits", "add-hook", "--", "mv", "/srv/hooks/guard.sh"]]),
    ("POST", "/kits/mv/remove-hook", {"file": "guard.sh", "agents": [], "confirm": True},
     [["kits", "remove-hook", "--", "mv", "guard.sh"]]),
    ("GET", "/llm/gpu", None, [["llm", "show", "gpu", "--json"]]),
    ("GET", "/vpn/mv", None, [["vpn", "show", "mv", "--json"]]),
    ("POST", "/logs", {"directory": "/srv/logs"}, [["logs", "--json", "/srv/logs"]]),
    ("POST", "/connections", {"directory": "/srv/logs", "show": "proxy", "count": 3},
     [["logs", "/srv/logs", "--connections", "--proxy", "-n", "3"]]),
    ("POST", "/privacy-check", {"paths": ["/srv/project"]}, [["privacy-check", "--json", "/srv/project"]]),
    ("POST", "/activity", {"tail": 20, "kinds": ["tool"], "session": "web"},
     [["activity", "--json", "--tail=20", "--kind=tool", "--session=web"]]),
    ("GET", "/doctor/podman", None, [["doctor", "--json", "--backend=podman"]]),
    ("GET", "/version", None, [["version", "--verbose"]]),
    ("GET", "/images", None, [["images", "--json"]]),
    ("GET", "/demo-device", None, [["demo-device", "status"]]),
    ("POST", "/demo-device/start", {}, [["demo-device", "start"]]),
    ("POST", "/demo-device/stop", {}, [["demo-device", "stop"]]),
    # round 4: teams, the images' extensions and variants, replacements asked first, a kept allow
    ("GET", "/teams", None, [["team", "list"]]),
    ("GET", "/teams/mv", None, [["team", "show", "mv", "--json"]]),
    ("POST", "/teams/mv/post", {"agent": "codex", "task": "-rf the tests"}, [["team", "post", "--", "mv", "codex",
                                                                              "-rf the tests"]]),
    ("POST", "/teams/mv/stop", {"confirm": True}, [["team", "stop", "mv"]]),
    # a team's Stop question with its members' lists (sandbox-ai keep TEAM --team), what was ticked saved first
    ("GET", "/teams/mv/keep", None, [["keep", "mv", "--team", "--json"]]),
    ("POST", "/teams/mv/stop", {"confirm": True, "keep": {"mv-claude": ["host:pypi.org"], "mv-codex": []}},
     [["keep", "mv-claude", "--yes", "--only=host:pypi.org"], ["team", "stop", "--no-keep", "mv"]]),
    ("DELETE", "/teams/mv", {"confirm": True}, [["team", "delete", "mv", "--yes"]]),
    ("GET", "/images-history", None, [["images", "history", "--json"]]),
    ("POST", "/images-new", {"name": "mv", "from": "codex", "empty": True}, [["images", "new", "mv", "--from=codex",
                                                                              "--empty", "--json"]]),
    ("POST", "/images-recipe", {"recipe": "media", "from": "claude", "as": "mv"},
     [["images", "recipe", "media", "--from=claude", "--as=mv"]]),
    ("POST", "/images-recipe", {"recipe": "android-dev", "from": "codex"},
     [["images", "recipe", "android-dev", "--from=codex"]]),
    ("GET", "/images/mv", None, [["images", "extend", "mv", "--json"]]),
    ("GET", "/images/mv/packages", None, [["images", "packages", "mv", "--json"]]),
    ("GET", "/images/mv/history", None, [["images", "history", "mv", "--json"]]),
    ("POST", "/images/mv/extend", {"add_apt": ["jq"], "remove_npm": ["typescript"], "remove_files": ["/usr/bin/t"]},
     [["images", "extend", "mv", "--add-apt=jq", "--remove-npm=typescript", "--remove-file=/usr/bin/t", "--json"]]),
    ("POST", "/images/mv/extend", {"add_files": [{"source": "/srv/t.sh", "target": "/usr/local/bin/t"}],
                                   "confirm": True},
     [["images", "extend", "mv", "--add-file=/srv/t.sh:/usr/local/bin/t", "--json"]]),
    ("POST", "/images/mv/check", {}, [["images", "check", "mv", "--json"]]),
    ("POST", "/images/mv/remove", {"keep_image": True, "confirm": True}, [["images", "remove", "mv", "--keep-image"]]),
    ("POST", "/llm", {"name": "gpu", "kind": "vllm", "url": "https://gpu.example.org", "replace": True, "confirm": True},
     [["llm", "add", "gpu", "--kind", "vllm", "--url", "https://gpu.example.org", "--replace"]]),
    ("POST", "/vpn", {"name": "mv", "kind": "mullvad", "secret": "MULLVAD", "force": True, "confirm": True},
     [["vpn", "add", "mv", "--mullvad", "--account-secret=MULLVAD", "--force"]]),
    ("POST", "/net/web", {"op": "allow", "dns": True, "keep": True, "confirm": True},
     [["net", "allow", "web", "--dns", "--keep", "--json"]]),
]


def expected_status(state, method):
    if state == "wrong-host":
        return 421
    if method != "GET" and state == "wrong-origin":
        return 403  # before anything else, logged in or not
    if state in ("none", "password-only", "expired"):
        return 401
    if method != "GET" and state == "wrong-csrf":
        return 403
    return 200  # a GET needs no CSRF token (it changes nothing; another origin cannot read it)


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("method,path,body,commands", ACTIONS,
                         ids=[f"{m} {p}" + (f" {b.get('decision') or b.get('op') or b.get('key') or ''}".rstrip()
                                            + (f" {b.get('scope') or b.get('value') or ''}".rstrip() if b else "")
                                            if b else "") for m, p, b, _ in ACTIONS])
def test_every_action_in_every_login_state_on_every_host(web, state, host, method, path, body, commands):
    headers = web.headers(state)
    web.processes.answers[("--version",)] = (0, "sandbox-ai 0.1.52\n", "")
    # privacy-check names each repository it was asked for, checked or not (an echo would be no answer)
    web.processes.answers[("privacy-check",)] = (0, json.dumps([{"repository": "/srv/project", "checked": True,
                                                                 "refused": None, "scanned": 2, "findings": []}]), "")
    # folder browse answers with a listing (anything else is no answer for the page's chooser)
    web.processes.answers[("folder", "browse")] = (0, json.dumps({"path": "/home/u", "entries": []}), "")
    status, out_headers, data = web.request(method, f"/api/hosts/{host}{path}", body, headers)
    assert status == expected_status(state, method), data
    assert out_headers["Content-Type"] == "application/json" and out_headers["Cache-Control"] == "no-store"
    if status != 200:
        assert web.processes.log == [], "nothing runs without a full login, the right token and origin"
        assert "error" in json.loads(data)
    else:
        ran = web.processes.args()
        if path.startswith("/starts/") and path.endswith("/resume"):
            # (a resume reads first which secrets its start names that host lacks - this machine too since 0.2.87,
            # where the page asks for the value: test_web_resume_secrets, test_web_direct_fix)
            assert ran[:1] == [(host, ["session", "options", "web", "--json"])], ran
            ran = ran[1:]
        assert ran == [(host, command) for command in commands]
        if host == "ct1":
            assert {entry["target"] for entry in web.processes.log} == {REMOTE["ssh"]}
        if path.startswith("/secrets/") and method == "POST" and "secret" in body:
            # a secret's value: on standard input only, as the command reads it; never in argv, a response or the log
            assert [entry["input"] for entry in web.processes.log] == [body["secret"] + "\n"]
            assert all(body["secret"] not in arg for entry in web.processes.log for arg in entry["args"])
            web.extra_secrets.append(body["secret"])
        elif path in ("/vault/unlock", "/vault/new"):
            # the primary password: the same - one line on standard input, in no argument, no response, no log
            assert [entry["input"] for entry in web.processes.log] == [body["password"] + "\n"]
            assert all(body["password"] not in arg for entry in web.processes.log for arg in entry["args"])
            assert body["password"] not in data.decode() if isinstance(data, bytes) else body["password"] not in data
            web.extra_secrets.append(body["password"])
        elif path == "/board-import":
            # the bundle: on standard input, as the command reads it (never an argument)
            assert [json.loads(entry["input"]) for entry in web.processes.log] == [body["bundle"]]
        elif path == "/prompts" and method == "POST":
            # a prompt's text: on standard input (--file -), never an argument
            assert [entry["input"] for entry in web.processes.log] == [body["text"]]
        else:
            assert all(entry["input"] is None for entry in web.processes.log), "nothing on standard input"
    events = [json.loads(line) for line in (w.state_dir() / "audit.jsonl").read_text().splitlines()] \
        if (w.state_dir() / "audit.jsonl").exists() else []
    actions = [e for e in events if e["event"] == "action"]
    if method != "GET" and status == 200:
        assert [(e["method"], e["path"], e["user"]) for e in actions] == [(method, f"/api/hosts/{host}{path}", "admin")]
    else:
        assert actions == []
    if status in (403,) and state != "wrong-host":
        assert [e["event"] for e in events].count("refused") == 1, "a refused change of a session is audited"
    web.assert_nothing_leaked()


# -- the questions of every host at once --

@pytest.mark.parametrize("state", STATES)
def test_the_questions_of_every_host_in_every_login_state(web, state):
    """GET /api/approvals: with a full login, `approvals list --json` on this machine and on ct1 (over SSH), each
    question with its host; nothing runs without one."""
    headers = web.headers(state)
    web.processes.answers[("approvals", "list")] = (0, json.dumps([{"id": "1700000000-1-2", "kind": "dns",
                                                                    "question": "look up pypi.org",
                                                                    "seconds_left": 30}]), "")
    status, out_headers, data = web.request("GET", "/api/approvals", None, headers)
    assert status == expected_status(state, "GET"), data
    assert out_headers["Cache-Control"] == "no-store"
    if status != 200:
        assert web.processes.log == []
    else:
        found = json.loads(data)
        assert [q["host"] for q in found["questions"]] == list(HOSTS) and found["errors"] == {}, "in the hosts' order"
        assert sorted(web.processes.args()) == sorted((host, ["approvals", "list", "--json"]) for host in HOSTS)
        assert {e["target"] for e in web.processes.log if e["host"] == "ct1"} == {REMOTE["ssh"]}
        # hosts.run gives the process what is left of its deadline (a shared SSH connection's start is spent out of it)
        assert all(w.APPROVALS_HOST_SECONDS - 1 < e["timeout"] <= w.APPROVALS_HOST_SECONDS for e in web.processes.log)
    web.assert_nothing_leaked()


@pytest.mark.parametrize("state", STATES)
def test_the_starts_of_every_host_in_every_login_state(web, state):
    """GET /api/starts: with a full login, `list --json` on this machine and on ct1 (over SSH), each start with its
    host and when its host's list was read; nothing runs without one."""
    headers = web.headers(state)
    web.processes.answers[("list", "--json")] = (0, json.dumps([{"name": "web", "agent": "claude", "state": "running",
                                                                 "host": "elsewhere"}]), "")
    status, out_headers, data = web.request("GET", "/api/starts", None, headers)
    assert status == expected_status(state, "GET"), data
    if status != 200:
        assert web.processes.log == []
    else:
        found = json.loads(data)
        assert [(s["host"], s["name"]) for s in found["starts"]] == [("local", "web"), ("ct1", "web")], \
            "each start with its own host (whatever it says)"
        assert found["errors"] == {} and set(found["seen"]) == {"local", "ct1"} and found["asking"] == []
        assert sorted(web.processes.args()) == sorted((host, ["list", "--json"]) for host in HOSTS)
        assert all(0 < e["timeout"] <= w.STARTS_HOST_SECONDS for e in web.processes.log), "each host its own limit"
    web.assert_nothing_leaked()


def test_a_damaged_hosts_file_still_asks_this_machine(web):
    """A hosts.json that cannot be read is named in errors ("hosts.json"); this machine's questions and starts come
    all the same."""
    headers = web.headers("full")
    web.processes.answers[("approvals", "list")] = (0, json.dumps([{"id": "1-1", "question": "q"}]), "")
    web.processes.answers[("list", "--json")] = (0, json.dumps([{"name": "web", "state": "running"}]), "")
    (w.module("hosts").config_file()).write_text("{not json")
    for path, field in (("/api/approvals", "questions"), ("/api/starts", "starts")):
        status, _, data = web.request("GET", path, None, headers)
        found = json.loads(data)
        assert status == 200 and [q["host"] for q in found[field]] == ["local"], (path, found)
        assert list(found["errors"]) == ["hosts.json"] and "not valid JSON" in found["errors"]["hosts.json"]
    assert {host for host, _ in web.processes.args()} == {"local"}


def test_a_host_that_fails_is_named_and_the_others_are_listed(web):
    headers = web.headers("full")
    web.processes.answers[("approvals", "list")] = (0, json.dumps([{"id": "1-1", "question": "q"}]), "")
    real = web.processes.__call__

    class Failing(Processes):
        def __call__(self, command, **kwargs):
            if command[0] == "ssh":
                self.log.append({"host": "ct1", "target": None, "args": [], "input": None, "timeout": None})
                return subprocess.CompletedProcess(command, 255, "", "ssh: connect to host 192.0.2.10 port 2222: "
                                                                       "No route to host")
            return real(command, **kwargs)
    failing = Failing()
    hosts = w.module("hosts")
    web.svc.api.runner = lambda host, args, timeout=120, input=None: hosts.run(host, args, input=input,
                                                                               timeout=timeout, runner=failing)
    status, _, data = web.request("GET", "/api/approvals", None, headers)
    found = json.loads(data)
    assert status == 200 and [q["host"] for q in found["questions"]] == ["local"]
    assert list(found["errors"]) == ["ct1"] and "No route to host" in found["errors"]["ct1"]
    web.assert_nothing_leaked()


# -- the service's own endpoints: the session, the hosts list --

SESSION_CALLS = [
    ("GET", "/api/me", None),
    ("POST", "/api/logout", {}),
    ("GET", "/api/hosts", None),
    ("GET", "/api/policy", None),
    ("POST", "/api/hosts", {"name": "ct2", "ssh": "root@192.0.2.20", "port": 22}),
    ("POST", "/api/hosts/ct1", {"description": "edited", "port": 2200, "confirm": True}),
    ("GET", "/api/hosts-activity", None),
    ("DELETE", "/api/hosts/ct1", {"confirm": True}),
]


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("method,path,body", SESSION_CALLS, ids=[f"{m} {p}" for m, p, _ in SESSION_CALLS])
def test_the_session_and_hosts_endpoints_in_every_login_state(web, state, method, path, body):
    hosts = w.module("hosts")
    headers = web.headers(state)
    before = hosts.load()
    status, out_headers, data = web.request(method, path, body, headers)
    assert status == expected_status(state, method), data
    after = hosts.load()
    if status != 200:
        assert after == before, "the hosts file is changed by a full login only"
    elif path == "/api/me":
        me = json.loads(data)
        assert me["user"] == "admin" and me["csrf"] == web.csrf and "version" in me
    elif path == "/api/logout":
        assert "Max-Age=0" in out_headers["Set-Cookie"]
        assert web.request("GET", "/api/me", None, headers)[0] == 401, "the session is gone"
    elif path == "/api/policy":
        assert json.loads(data)["confirm"] == w.NEEDS_CONFIRM
    elif path == "/api/hosts-activity":
        assert set(json.loads(data)) == {"local", "ct1"}, "from what was asked before: nothing is asked for it"
    elif method == "GET":
        assert [h["name"] for h in json.loads(data)] == ["local", "ct1"]
    elif path == "/api/hosts/ct1" and method == "POST":
        assert after["ct1"] == {**before["ct1"], "description": "edited", "port": 2200}
    elif method == "POST":
        assert set(after) == {"ct1", "ct2"} and after["ct2"]["ssh"] == "root@192.0.2.20"
    else:
        assert after == {}
    assert web.processes.log == [], "none of these runs sandbox-ai"
    web.assert_nothing_leaked()


# -- the pages: served in every state, holding nothing of a session --

PAGES = ["/", "/index.html", "/static/app.js", "/static/i18n.js", "/static/app.css", "/static/themes.json",
         "/static/icon.svg", "/static/lang/pl.js", "/static/lang/fi.js"]


@pytest.mark.parametrize("state", STATES)
def test_the_pages_in_every_login_state(web, state):
    headers = web.headers(state)
    for page in PAGES:
        status, out_headers, data = web.request("GET", page, None, headers)
        if state == "wrong-host":
            assert status == 421, page  # DNS rebinding: not even the page
            continue
        assert status == 200 and out_headers["Cache-Control"] == "no-cache", page
    for page in ("/static/../webui.py", "/static/vendor/../../hosts.py", "/static/users.json", "/api"):
        assert web.request("GET", page, None, headers)[0] in ((421,) if state == "wrong-host" else (404, 401)), page
    assert web.processes.log == []
    web.assert_nothing_leaked()


# -- the terminal WebSocket: attach, a shell in a start, or a new start of each agent --

TERMINALS = [("attach", None), ("shell", None)] + [("start", agent) for agent in AGENTS]


def terminal_query(web, kind, agent, host, csrf):
    query = {"host": host, "csrf": csrf, "cols": "120", "rows": "40", "kind": kind}
    if kind in ("attach", "shell"):
        query["name"] = "web"
    else:  # what the page's New start sends: the options one per line, as a JSON list
        query.update(agent=agent, name=f"{agent}-1", workspace="/srv/project",
                     options=json.dumps(["--preset", "development", "--allow-pypi", "--mode", "high"]))
    import urllib.parse
    return "/api/terminal?" + urllib.parse.urlencode(query)


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("kind,agent", TERMINALS, ids=[k if not a else f"{k}-{a}" for k, a in TERMINALS])
def test_the_terminal_in_every_login_state_on_every_host(web, state, host, kind, agent):
    headers = web.headers(state)
    sent = {"Host": HOST, "Origin": ORIGIN, **headers}
    target = terminal_query(web, kind, agent, host, headers.get("X-CSRF-Token", "none"))
    if state in ("none", "password-only", "expired", "wrong-csrf", "wrong-origin", "wrong-host"):
        with pytest.raises(w.Refused) as refused:
            web.svc.websocket(target, sent, "192.0.2.1")
        assert refused.value.status == {"wrong-host": 421, "wrong-origin": 403, "wrong-csrf": 403}.get(state, 401)
        return
    argv, session = web.svc.websocket(target, sent, "192.0.2.1")
    assert session["user"] == "admin" and session["terminals"] == 0
    found_host, found_target, args = sandbox_args(argv)
    assert found_host == host and (argv[1] == "-tt" if host == "ct1" else True), "a terminal: a tty over SSH"
    if kind in ("attach", "shell"):
        assert args == [kind, "web"]
    else:
        given = ["--workspaces-as-given"] if host == "local" else []  # a host's older sandbox-ai would not know it
        assert args == [agent, "--name", f"{agent}-1", "--workspace", "/srv/project", *given, "--preset",
                        "development", "--allow-pypi", "--mode", "high"]
    events = [json.loads(line) for line in (w.state_dir() / "audit.jsonl").read_text().splitlines()]
    assert [(e["event"], e["host"], e["kind"], e["name"]) for e in events if e["event"] == "terminal"] == [
        ("terminal", host, kind, "web" if kind in ("attach", "shell") else f"{agent}-1")]
    web.assert_nothing_leaked()


@pytest.mark.parametrize("agent", AGENTS)
@pytest.mark.parametrize("host", HOSTS)
def test_a_terminal_query_that_is_not_one_is_refused_before_anything_runs(web, host, agent):
    """Logged in: an agent the launcher does not have, a name that would be read as an option, a relative workspace,
    options that are not a list of strings, a host nobody configured."""
    headers = web.headers("full")
    sent = {"Host": HOST, "Origin": ORIGIN, **headers}
    import urllib.parse
    base = {"host": host, "csrf": web.csrf, "kind": "start", "agent": agent}
    base["workspace"] = "/srv/app"
    for change in ({"agent": "bash"}, {"name": "--all"}, {"workspace": "relative/path"}, {"workspace": ""},
                   {"workspace": "sshfs://h:0/x"}, {"workspace": "sshfs://-o/x"},
                   {"options": json.dumps({"--mode": "high"})}, {"options": json.dumps([1])}, {"options": "[not json"},
                   {"host": "nowhere"}, {"host": "Bad;id"}, {"kind": "shell"}, {"kind": "attach", "name": "-x"}):
        with pytest.raises(w.Refused) as refused:
            web.svc.websocket("/api/terminal?" + urllib.parse.urlencode({**base, **change}), sent, "192.0.2.1")
        assert refused.value.status == 400, change
    assert web.processes.log == []


# -- the interactive tools in a terminal: logins, the plugin store, image builds, a kit's hooks, the demo device --

TOOL_TERMINALS = [
    ({"kind": "login", "agent": "codex"}, ["login", "codex"]),
    ({"kind": "login", "agent": "claude", "logout": "1", "confirm": "1"}, ["login", "--logout", "claude"]),
    ({"kind": "plugins", "agent": "claude", "update": "1", "kits": "egm,review"},
     ["plugins", "--update", "--kit=egm", "--kit=review", "claude"]),
    ({"kind": "plugins", "agent": "claude", "marketplaces_only": "1"}, ["plugins", "--marketplaces-only", "claude"]),
    ({"kind": "build", "target": "opencode", "extension_only": "1"}, ["build", "--extension-only", "opencode"]),
    ({"kind": "build", "target": "vpn"}, ["build", "vpn"]),
    ({"kind": "build", "target": "tor"}, ["build", "tor"]),
    # review 5 W6: the project wizard in a terminal; build's --pin, --uv and --node
    ({"kind": "wizard"}, ["wizard", "new"]),
    ({"kind": "wizard", "path": "/srv/p/.sandbox-ai.json"}, ["wizard", "edit", "/srv/p/.sandbox-ai.json"]),
    ({"kind": "build", "target": "claude", "pin": "2.0.1", "uv": "0.5.1", "node": "node:22@sha256:abc"},
     ["build", "--pin", "2.0.1", "--uv", "0.5.1", "--node", "node:22@sha256:abc", "claude"]),
    ({"kind": "trust-hooks", "kit": "team", "agents": "claude", "confirm": "1"},
     ["kits", "trust-hooks", "--agent=claude", "--", "team"]),
    ({"kind": "trust-hooks", "kit": "team", "revoke": "1"}, ["kits", "trust-hooks", "--revoke", "--", "team"]),
    ({"kind": "demo-device", "port": "5555"}, ["demo-device", "start", "--port=5555"]),
    # a login of that host's web interface added or given a new password there (Hosts › Web logins…; dead-end R09)
    ({"kind": "web-user", "action": "add", "name": "carol"}, ["web", "user", "add", "carol"]),
    ({"kind": "web-user", "action": "reset", "name": "carol"}, ["web", "user", "reset", "carol"]),
    # an SSH session of a running sandbox watched live, or watched and typed into (weekly review R3-A, B13)
    ({"kind": "ssh-watch", "run": "web-1", "session": "s0001", "type": "1"},
     ["ssh-keys", "watch", "--type", "web-1", "s0001"]),
    ({"kind": "team-start", "team": "review", "agents": "claude,codex", "workspace": "/srv/project",
      "options": json.dumps(["--mode", "high"])},
     ["team", "start", "--agents=claude,codex", "--workspace=/srv/project", "review", "--", "--mode", "high"]),
    ({"kind": "team-start", "team": "duo", "agents": "opencode,claude,codex", "workspace": "~/src/p"},
     ["team", "start", "--agents=opencode,claude,codex", "--workspace=~/src/p", "duo", "--"]),
]


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("sent,args", TOOL_TERMINALS, ids=[" ".join(a) for _, a in TOOL_TERMINALS])
def test_the_tool_terminals_in_every_login_state_on_every_host(web, state, host, sent, args):
    import urllib.parse
    headers = web.headers(state)
    target = "/api/terminal?" + urllib.parse.urlencode({"host": host, "csrf": headers.get("X-CSRF-Token", "none"),
                                                        **sent})
    if state != "full":
        with pytest.raises(w.Refused) as refused:
            web.svc.websocket(target, {"Host": HOST, "Origin": ORIGIN, **headers}, "192.0.2.1")
        assert refused.value.status == {"wrong-host": 421, "wrong-origin": 403, "wrong-csrf": 403}.get(state, 401)
        return
    argv, _ = web.svc.websocket(target, {"Host": HOST, "Origin": ORIGIN, **headers}, "192.0.2.1")
    found_host, _, found = sandbox_args(argv)
    assert (found_host, found) == (host, args)
    assert argv[1] == "-tt" if host == "ct1" else True, "a terminal: a tty over SSH"
    web.assert_nothing_leaked()


TEAM_PROFILES = json.dumps([{"profile": "anon", "type": "tor", "provider": "generic"},
                            {"profile": "wg1", "type": "wireguard", "provider": "mullvad"}])


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("state", STATES)
def test_a_team_start_with_vpns_in_every_login_state_on_every_host(web, state, host):
    """Hotfix 0.1.96: the team's VPN, one member's own and the OpenVPN confirmation reach team start as options with
    their values, each profile checked against that host's `vpn list --json` (asked there, only with a full login);
    a profile the host does not have, or a value that is an option, opens no terminal."""
    import urllib.parse
    headers = web.headers(state)
    web.processes.answers[("vpn", "list", "--json")] = (0, TEAM_PROFILES, "")
    query = {"kind": "team-start", "team": "duo", "agents": "claude,goose,qwen", "workspace": "/srv/p",
             "vpn": "anon", "member_vpn": json.dumps({"goose": "wg1"}), "shared_openvpn": "1"}
    sent = {"Host": HOST, "Origin": ORIGIN, **headers}
    target = "/api/terminal?" + urllib.parse.urlencode({"host": host, "csrf": headers.get("X-CSRF-Token", "none"),
                                                        **query})
    if state != "full":
        with pytest.raises(w.Refused) as refused:
            web.svc.websocket(target, sent, "192.0.2.1")
        assert refused.value.status == {"wrong-host": 421, "wrong-origin": 403, "wrong-csrf": 403}.get(state, 401)
        assert web.processes.log == [], "nothing is asked without a full login"
        return
    argv, _ = web.svc.websocket(target, sent, "192.0.2.1")
    found_host, _, found = sandbox_args(argv)
    assert found_host == host
    assert found[:found.index("--")] == ["team", "start", "--agents=claude,goose,qwen", "--workspace=/srv/p",
                                         "--vpn=anon", "--member-vpn=goose=wg1", "--allow-shared-openvpn", "duo"]
    assert (host, ["vpn", "list", "--json"]) in web.processes.args()
    for wrong in ({"vpn": "nope"}, {"vpn": "-x"}, {"member_vpn": json.dumps({"goose": "--vpn"})},
                  {"member_vpn": json.dumps({"codex": "anon"})}, {"shared_openvpn": "yes"}):
        with pytest.raises(w.Refused) as refused:
            web.svc.websocket("/api/terminal?" + urllib.parse.urlencode({"host": host, "csrf": web.csrf, **query,
                                                                          **wrong}), sent, "192.0.2.1")
        assert refused.value.status == 400, wrong
    web.assert_nothing_leaked()


@pytest.mark.parametrize("host", HOSTS)
def test_a_tool_terminal_that_is_not_one_or_not_confirmed_is_refused(web, host):
    import urllib.parse
    headers = web.headers("full")
    sent = {"Host": HOST, "Origin": ORIGIN, **headers}
    for query, confirm in (({"kind": "login", "agent": "bash"}, None), ({"kind": "login", "agent": "--status"}, None),
                           ({"kind": "login", "agent": "claude", "logout": "1"}, "login-logout"),
                           ({"kind": "login", "agent": "claude", "logout": "yes", "confirm": "1"}, None),
                           ({"kind": "plugins", "kits": "--x"}, None), ({"kind": "plugins", "agent": "-s"}, None),
                           ({"kind": "plugins", "marketplaces_only": "yes"}, None),
                           ({"kind": "build", "target": "--pin"}, None), ({"kind": "build", "target": "Claude"}, None),
                           ({"kind": "build", "target": "team", "extension_only": "1"}, None),
                           ({"kind": "build", "target": "all", "pin": "1.2.3"}, None),
                           ({"kind": "wizard", "path": "relative"}, None), ({"kind": "wizard", "path": "--x"}, None),
                           ({"kind": "build", "target": "claude", "pin": "--x"}, None),
                           ({"kind": "build", "target": "vpn", "uv": "0.5"}, None),
                           ({"kind": "build", "target": "tor", "node": "node:22"}, None),
                           ({"kind": "build", "target": "tor", "extension_only": "1"}, None),
                           ({"kind": "build", "target": "claude", "node": "-x"}, None),
                           ({"kind": "trust-hooks", "kit": "team"}, "kit-hooks-trust"),
                           ({"kind": "trust-hooks", "kit": "--yes", "confirm": "1"}, None),
                           ({"kind": "trust-hooks", "kit": "team", "agents": "bash", "confirm": "1"}, None),
                           ({"kind": "demo-device", "port": "80"}, None), ({"kind": "demo-device", "port": "-1"}, None),
                           ({"kind": "images"}, None),
                           ({"kind": "team-start", "team": "--all", "agents": "claude,codex"}, None),
                           ({"kind": "team-start", "team": "Review", "agents": "claude,codex"}, None),
                           ({"kind": "team-start", "team": "r", "agents": "claude"}, None),
                           ({"kind": "team-start", "team": "r", "agents": "claude,claude"}, None),
                           ({"kind": "team-start", "team": "r", "agents": "claude,bash"}, None),
                           ({"kind": "team-start", "team": "r", "agents": "claude,codex", "workspace": "rel"}, None),
                           ({"kind": "team-start", "team": "r", "agents": "claude,codex"}, None),  # review 5 M3
                           ({"kind": "team-start", "team": "r", "agents": "claude,codex", "options": "[1]"}, None),
                           ({"kind": "team-start", "team": "r", "agents": "claude,codex", "options": "{"}, None)):
        with pytest.raises(w.Refused) as refused:
            web.svc.websocket("/api/terminal?" + urllib.parse.urlencode({"host": host, "csrf": web.csrf, **query}),
                              sent, "192.0.2.1")
        assert refused.value.status == 400 and refused.value.confirm == confirm, query
    assert web.processes.log == []


# -- a host's install: this machine's sandbox-ai, which reaches the host over SSH --

INSTALL_CASES = [
    ({"mode": "user"}, ["--user", "--from-here"]),
    ({"mode": "user", "source": "download", "version": "0.1.80"}, ["--user", "--download", "--version=0.1.80"]),
    ({"mode": "system", "sudo": True}, ["--system", "--sudo", "--from-here"]),
    ({"mode": "system", "sudo": False, "prefix": "/opt/sai"}, ["--system", "--prefix=/opt/sai", "--no-sudo",
                                                               "--from-here"]),
    ({"mode": "system", "source": "download"}, ["--system", "--download"]),
]


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("sent,args", INSTALL_CASES, ids=[" ".join(a) for _, a in INSTALL_CASES])
def test_a_host_install_in_every_login_state(web, state, sent, args):
    """POST /api/hosts/ct1/install: with a full login and its confirmation, `sandbox-ai hosts install ct1 ...
    --json` on this machine (never on ct1 itself, which may have no sandbox-ai), with room for its steps; GET
    /api/hosts/ct1/install says how it went. Nothing runs without a full login."""
    headers = web.headers(state)
    status, _, data = web.request("POST", "/api/hosts/ct1/install", {**sent, "confirm": True}, headers)
    assert status == expected_status(state, "POST"), data
    if status != 200:
        assert web.processes.log == []
    else:
        assert web.processes.args() == [("local", ["hosts", "install", "ct1", *args, "--json"])]
        assert web.processes.log[0]["timeout"] >= 1800 and web.processes.log[0]["input"] is None
        assert json.loads(data) == {"ran": ["hosts", "install", "ct1", *args, "--json"]}
        status, _, data = web.request("GET", "/api/hosts/ct1/install", None, headers)
        assert status == 200 and json.loads(data)["last"]["result"] == {"ran": ["hosts", "install", "ct1", *args,
                                                                                 "--json"]}
    status, _, data = web.request("GET", "/api/hosts/ct1/install", None, headers)
    assert status == expected_status(state, "GET"), data
    web.assert_nothing_leaked()


@pytest.mark.parametrize("state", STATES)
def test_a_host_uninstall_in_every_login_state(web, state):
    """POST /api/hosts/ct1/uninstall-plan: the host's own table of what its uninstall removes (hosts uninstall --dry-run,
    run here); POST: with a full login and its confirmation, `sandbox-ai hosts uninstall ct1 ... --yes --json` on this
    machine (it runs the host's own uninstall over SSH). Nothing runs without a full login; this machine is never
    removed this way."""
    headers = web.headers(state)
    status, _, data = web.request("POST", "/api/hosts/ct1/uninstall-plan", {"installation": "user", "purge": True},
                                  headers)
    assert status == expected_status(state, "POST"), data
    if status == 200:
        assert web.processes.args() == [("local", ["hosts", "uninstall", "ct1", "--json", "--installation", "user",
                                                   "--purge", "--dry-run"])]
    web.processes.log.clear()
    sent = {"installation": "system", "remove": True, "confirm": True}
    status, _, data = web.request("POST", "/api/hosts/ct1/uninstall", sent, headers)
    assert status == expected_status(state, "POST"), data
    if status != 200:
        assert web.processes.log == []
    else:
        assert web.processes.args() == [("local", ["hosts", "uninstall", "ct1", "--json", "--installation", "system",
                                                   "--remove-from-list", "--yes"])]
    web.processes.log.clear()
    if state == "full":
        for body in ({"installation": "user"}, {"installation": "admin", "confirm": True},
                     {"secrets": True, "confirm": True}, {"purge": "maybe", "confirm": True}):
            assert web.request("POST", "/api/hosts/ct1/uninstall", body, headers)[0] == 400, body
        assert web.request("POST", "/api/hosts/local/uninstall", {"confirm": True}, headers)[0] == 400
        assert web.processes.log == []
    web.assert_nothing_leaked()


def test_a_host_install_needs_its_confirmation_and_never_runs_on_this_machine(web):
    headers = web.headers("full")
    for body, status in (({"mode": "user"}, 400), ({"mode": "user", "confirm": "true"}, 400),
                         ({"mode": "system", "prefix": "/a/../b", "confirm": True}, 400),
                         ({"mode": "user", "version": "0.1.80", "confirm": True}, 400),
                         ({"mode": "admin", "confirm": True}, 400)):
        assert web.request("POST", "/api/hosts/ct1/install", body, headers)[0] == status, body
    assert web.request("POST", "/api/hosts/local/install", {"mode": "user", "confirm": True}, headers)[0] == 400
    assert web.processes.log == []


@pytest.mark.parametrize("state", STATES)
def test_the_install_terminal_in_every_login_state(web, state):
    """The terminal where sudo asks for its password: this machine's hosts install (no --json), in a tty; its query
    carries the page's confirmation."""
    import urllib.parse
    headers = web.headers(state)
    sent = {"Host": HOST, "Origin": ORIGIN, **headers}
    query = {"host": "ct1", "csrf": headers.get("X-CSRF-Token", "none"), "kind": "install", "mode": "system",
             "prefix": "/opt/sai", "sudo": "1", "source": "here", "confirm": "1"}
    if state != "full":
        with pytest.raises(w.Refused):
            web.svc.websocket("/api/terminal?" + urllib.parse.urlencode(query), sent, "192.0.2.1")
        return
    argv, _ = web.svc.websocket("/api/terminal?" + urllib.parse.urlencode(query), sent, "192.0.2.1")
    assert sandbox_args(argv) == ("local", None, ["hosts", "install", "ct1", "--system", "--prefix=/opt/sai", "--sudo",
                                                  "--from-here"])
    for change in ({"confirm": ""}, {"prefix": "/opt/../x"}, {"host": "local"}):
        with pytest.raises(w.Refused) as refused:
            web.svc.websocket("/api/terminal?" + urllib.parse.urlencode({**query, **change}), sent, "192.0.2.1")
        assert refused.value.status == 400, change
    assert web.processes.log == []


# -- answers, starts and stops: the exact command on each host, for each agent's sandbox --

@pytest.mark.parametrize("agent", AGENTS)
@pytest.mark.parametrize("host", HOSTS)
def test_a_start_its_question_answered_and_its_stop(web, host, agent):
    """The workflow of the page: a new start in a terminal, the start in the list, its question answered once, for
    the run and always, its network widened, then stop and delete."""
    import urllib.parse
    headers = web.headers("full")
    name = f"{agent}-web"
    query = {"host": host, "csrf": web.csrf, "kind": "start", "agent": agent, "name": name, "cols": "100",
             "rows": "30", "workspace": "/srv/app", "options": json.dumps(["--allow-pypi"])}
    argv, _ = web.svc.websocket("/api/terminal?" + urllib.parse.urlencode(query), {"Host": HOST, "Origin": ORIGIN,
                                                                                    **headers}, "192.0.2.1")
    # (on this machine the start is as given: review 5 M5)
    given = ["--workspaces-as-given"] if host == "local" else []
    assert sandbox_args(argv)[2] == [agent, "--name", name, "--workspace", "/srv/app", *given, "--allow-pypi"]
    web.processes.answers[("list",)] = (0, json.dumps([{"name": name, "agent": agent, "state": "running"}]), "")
    question = {"id": "1700000000-7-1", "run": name, "kind": "dns", "question": "look up pypi.org"}
    web.processes.answers[("approvals", "list")] = (0, json.dumps([question]), "")
    assert json.loads(web.request("GET", f"/api/hosts/{host}/starts", None, headers)[2])[0]["agent"] == agent
    questions = json.loads(web.request("GET", f"/api/hosts/{host}/approvals", None, headers)[2])
    for scope in ("once", "run", "always"):
        status, _, data = web.request("POST", f"/api/hosts/{host}/approvals/{questions[0]['id']}",
                                      {"decision": "allow", "scope": scope, **({"confirm": True} if scope == "always"
                                                                               else {})}, headers)
        assert status == 200, data
    status, _, _ = web.request("POST", f"/api/hosts/{host}/net/{name}",
                               {"op": "allow", "allow_host": [], "allow_tcp": ["192.0.2.9:5432"], "host_ports": [],
                                "dns": True, "confirm": True}, headers)
    assert status == 200
    for action in ("stop", "delete"):
        status, _, data = web.request("POST", f"/api/hosts/{host}/starts/{name}/{action}",
                                      {"confirm": True}, headers)
        assert status == 200, data
    # review 6 (L10): a host whose version is not known yet is asked for it once, before the start
    asked = [entry for entry in web.processes.log if entry["args"] == ["version", "--verbose"]]
    assert len(asked) == (0 if host == "local" else 1)
    web.processes.log[:] = [entry for entry in web.processes.log if entry not in asked]
    assert web.processes.args() == [(host, args) for args in (
        ["list", "--json"], ["approvals", "list", "--json"],
        ["approvals", "allow", "1700000000-7-1", "--scope", "once"],
        ["approvals", "allow", "1700000000-7-1", "--scope", "run"],
        ["approvals", "allow", "1700000000-7-1", "--scope", "always"],
        ["net", "allow", name, "--allow-tcp=192.0.2.9:5432", "--dns", "--json"],
        ["stop", name], ["delete", name, "--yes"])]
    timeouts = [entry["timeout"] for entry in web.processes.log]
    within = lambda found, limit: limit - 1 < found <= limit  # what is left of each call's deadline (hosts.run)
    assert all(within(t, w.module("approvals").VERIFY_WAIT + 60) for t in timeouts[2:5]) and within(timeouts[6], 180)
    web.assert_nothing_leaked()


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("ident", ["--scope=always", "--scope", "-h", "--help", "1-2-3;id", "a b", "../x",
                                   "x" * 129])
def test_a_question_id_that_is_not_one_never_reaches_a_host(web, host, ident):
    import urllib.parse
    headers = web.headers("full")
    status, _, data = web.request("POST", f"/api/hosts/{host}/approvals/{urllib.parse.quote(ident, safe='')}",
                                  {"decision": "allow", "scope": "once"}, headers)
    assert status in (400, 404), data
    assert web.processes.log == []


@pytest.mark.parametrize("host", HOSTS)
def test_a_failing_host_says_why_without_its_secrets_or_escapes(web, host):
    headers = web.headers("full")
    web.processes.answers[("doctor",)] = (255, "", "ssh: connect to host 192.0.2.10 port 2222: Connection refused"
                                                   "\x1b]0;evil\x07")
    status, _, data = web.request("GET", f"/api/hosts/{host}/doctor", None, headers)
    error = json.loads(data)["error"]
    assert status == 502 and "Connection refused" in error and "\x1b" not in error and "\x07" not in error
    web.assert_nothing_leaked()


@pytest.mark.parametrize("checked", ["--replace", "AB" * 32, "ab" * 31, 5, ["ab" * 32], "ab" * 32 + "\n", ""])
def test_what_is_no_digest_of_a_checked_archive_never_reaches_a_host(web, checked):
    status, _, data = web.request("POST", "/api/hosts/ct1/session-import",
                                  {"path": "/srv/in/web.tar.gz", "checked": checked, "confirm": True},
                                  web.headers("full"))
    assert status == 400 and "checked" in json.loads(data)["error"], data
    assert web.processes.log == []


# -- the page itself: every call it makes is one of the matrix --

def test_every_call_of_the_page_is_in_the_matrix():
    """app.js calls the API with fixed paths (hostPath(...) below /api/hosts/HOST); each is an action above or a
    session endpoint, so no call of the page goes untested."""
    import re
    script = (ROOT / "sandbox" / "web" / "app.js").read_text()
    calls = set()
    literal = r'`[^`]*`|"[^"]*"'
    for method, path in re.findall(rf'api\("(GET|POST|DELETE)", (hostPath\((?:{literal})(?:, [A-Za-z_.]+)?\)|{literal})',
                                   script):
        prefix = "/api/hosts/X" if path.startswith("hostPath(") else ""
        path = re.sub(r", [A-Za-z_.]+\)$", ")", path)[len("hostPath("):-1] if prefix else path
        calls.add((method, prefix + re.sub(r"\$\{[^}]*\}", "X", path.strip("\"`"))))
    covered = {(m, "/api/hosts/X" + re.sub(r"/(web|gpu|mv|1700000000-1-2|GH_TOKEN|14|work|development|files|claude%3Askill%3Apdf|24h|phone|nightly|20261117-120000-abcdef|pypi)(?=/|$)", "/X", p))
               for m, p, _, _ in ACTIONS}
    covered |= {(m, re.sub(r"/ct1$", "/X", p)) for m, p, _ in SESSION_CALLS} | {("POST", "/api/login")}
    covered |= {("GET", "/api/approvals")}  # test_the_questions_of_every_host_in_every_login_state
    covered |= {("POST", "/api/me/totp")}  # test_web_dead_end_r9: a login's TOTP app added from the page
    covered |= {("POST", "/api/hosts/X/starts/X/services/files")}  # (an action above: "files" there is no name)
    # test_web.py: test_every_state_of_the_questions_of_every_host_and_an_answer_without_confirmation
    covered |= {("GET", "/api/approvals/all")}
    covered |= {("GET", "/api/starts")}  # the starts of every host (the Bridges page's sessions), tested below
    covered |= {("POST", "/api/hosts/X/starts/X/X")}  # ${action}: pause, resume, stop, delete above
    covered |= {("GET", "/api/hosts/X/ssh/recording/X/X")}  # the SSH page's player (above: the same, named)
    covered |= {("GET", "/api/hosts/X/bridges/X"),  # a bridge's ID or HOST:ID above
                ("POST", "/api/hosts/X/bridges/X/X")}  # and ${action}: revoke, resume above
    covered |= {("POST", "/api/hosts/X/kits/X/X"),  # ${action}: add-skill, new-skill, add-plugin above
                ("POST", "/api/hosts/X/kits/X/remove-X")}  # remove-${kind}: remove-skill, remove-plugin above
    # Tested on their own in test_web.py: a host's update runs through the updater (not one command), and an MCP
    # server attached to a start (test_an_mcp_server_is_attached_to_a_start).
    covered |= {("POST", "/api/hosts/X/update"), ("POST", "/api/hosts/X/mcp/X/attach")}
    # tests/test_web_files_stream.py (through the real service): an upload's limits, one dropped, a file put
    covered |= {("GET", "/api/uploads"), ("POST", "/api/uploads/X/drop"), ("POST", "/api/hosts/X/folder-put")}
    # tests/test_web_session_transfer.py (a session to another host: run by this machine's sandbox-ai, which relays)
    covered |= {("POST", "/api/hosts/X/starts/X/transfer-plan"), ("POST", "/api/hosts/X/starts/X/transfer"),
                ("POST", "/api/hosts/X/starts/X/transfer-folders")}
    # test_a_host_install_in_every_login_state (run by this machine's sandbox-ai, about the host)
    covered |= {("POST", "/api/hosts/X/install"), ("GET", "/api/hosts/X/install")}
    # tests/test_web_dns_lists.py (the sync itself) and test_web_dead_ends_r2.py (the doctor's check does it)
    covered |= {("POST", "/api/hosts/X/dns-lists/sync")}
    # test_web.py: test_the_images_page_lists_what_can_be_installed_and_starts_it_in_a_terminal (sandbox-ai install
    # --list on the host; the install itself runs in a terminal, asked first)
    covered |= {("GET", "/api/hosts/X/install-items")}
    # tests/test_web_session_parts.py: what runs for a running start (session parts, read only)
    covered |= {("GET", "/api/hosts/X/starts/X/parts")}
    # tests/test_web_agents.py: more agents for a running start, a team made of it, its members (asked first)
    covered |= {("GET", "/api/hosts/X/starts/X/agents"), ("POST", "/api/hosts/X/starts/X/agents"),
                ("POST", "/api/hosts/X/starts/X/agents/remove"), ("POST", "/api/hosts/X/starts/X/team"),
                ("POST", "/api/hosts/X/teams/X/members"), ("POST", "/api/hosts/X/teams/X/members/remove")}
    # tests/test_web_outdated.py: what runs is outdated, its update and the modes (asked first), an instance restarted
    covered |= {("GET", "/api/hosts/X/outdated"), ("POST", "/api/hosts/X/outdated"),
                ("POST", "/api/hosts/X/outdated-mode"), ("POST", "/api/hosts/X/mcp/X/restart")}
    # test_a_host_uninstall_in_every_login_state (run by this machine's sandbox-ai, about the host)
    covered |= {("POST", "/api/hosts/X/uninstall"), ("POST", "/api/hosts/X/uninstall-plan")}
    # tests/test_web_mcp_copy.py: MCP servers of another host copied here (run by this machine's sandbox-ai, which
    # reaches both hosts; its check and the copy asked first)
    covered |= {("POST", "/api/hosts/X/mcp-copy")}
    # tests/test_web_mcp_update.py: Update and Update all (mcp update [NAME...] on the host, asked first)
    covered |= {("POST", "/api/hosts/X/mcp-update")}
    # tests/test_web_restart_questions_older_host.py: which restart answers a host takes (read only, no command)
    covered |= {("GET", "/api/hosts/X/restart-answers")}
    # tests/test_web_mcp_targets.py: Release a target… (mcp allow NAME ... on the host, asked first)
    covered |= {("POST", "/api/hosts/X/mcp/X/allow")}
    # tests/test_web_mcp_check.py: Check and Check all (mcp check [NAME...|--all] on the host; changes nothing)
    covered |= {("POST", "/api/hosts/X/mcp-check")}
    # tests/test_web_fix_plan.py: what a start lacks (`AGENT ... --fix-plan` on the host), end to end with Podman faked
    covered |= {("POST", "/api/hosts/X/fix-plan")}
    # a schedule's ${path}: run, pause, resume above; a run's report (report/RUN) above
    covered |= {("POST", "/api/hosts/X/schedules/X/X"), ("GET", "/api/hosts/X/schedules/X/report/X")}
    # a start's memory and session files: ${source} (auto, home, store), a listed file's name, /full above
    covered |= {("GET", "/api/hosts/X/starts/X/memory/X"), ("GET", "/api/hosts/X/starts/X/memory/X/X"),
                ("GET", "/api/hosts/X/starts/X/session-files/X"),
                ("GET", "/api/hosts/X/starts/X/session-files/X/full"),
                ("POST", "/api/hosts/X/starts/X/session-files/X/secret"),
                ("POST", "/api/hosts/X/starts/X/memory/X/X/secret")}
    # tests/test_web_keep.py: what you kept 'always' that a resume or restart does not read (the host's own list)
    covered |= {("GET", "/api/hosts/X/starts/X/kept")}
    # tests/test_web_artex_console.py: ARTEX's console of a running start (its password only on request)
    covered |= {("GET", "/api/hosts/X/starts/X/artex"), ("POST", "/api/hosts/X/starts/X/artex/password")}
    # tests/test_web_direct_fix.py: the console behind this service's login (a proxy, nothing run there), and the
    # page's terminals fetched (sandbox-ai web vendor, on this machine)
    covered |= {("POST", "/api/hosts/X/starts/X/artex/open"), ("POST", "/api/vendor")}
    # tests/test_web_direct_fix.py: a guard's question allowed in every run of its project (its own command, asked)
    covered |= {("POST", "/api/hosts/X/approvals/X/keep")}
    # tests/test_deadend_r15.py: a running start's kill switch cut and lifted (net cut NAME MODE --json on the host)
    covered |= {("POST", "/api/hosts/X/net/X/cut")}
    assert calls and calls <= covered, sorted(calls - covered)
    assert "new WebSocket(`wss://${location.host}/api/terminal?" in script


# -- over real HTTPS: the handler in front of the service, each login state once --

@pytest.fixture
def server(home, monkeypatch):
    import shutil
    import ssl
    import threading
    if not shutil.which("openssl"):
        pytest.skip("needs openssl")
    secret = w.new_totp_secret()
    with w.users_locked() as users:
        users["admin"] = {"password": w.hash_password(PASSWORD, **FAST), "totp": secret, "totp_counter": None}
    processes = Processes()
    hosts = w.module("hosts")
    real_api = w.Api

    def api(runner=None):
        return real_api(lambda host, args, timeout=120, input=None:
                        hosts.run(host, args, input=input, timeout=timeout, runner=processes))
    monkeypatch.setattr(w, "Api", api)
    started, holder = threading.Event(), {}

    def ready(srv):
        holder["server"] = srv
        started.set()
    thread = threading.Thread(target=w.serve, kwargs={"listen": "127.0.0.1:0", "out": lambda line: None,
                                                      "ready": ready}, daemon=True)
    thread.start()
    assert started.wait(30)
    port = holder["server"].server_address[1]
    context = ssl.create_default_context(cafile=str(w.cert_files()[0]))
    yield {"port": port, "secret": secret, "context": context, "processes": processes}
    holder["server"].shutdown()


def test_over_https_each_login_state_once(server):
    from test_web import LoopbackHTTPS
    port = server["port"]

    def https(method, path, body=None, headers=None):
        connection = LoopbackHTTPS(port, server["context"])
        sent = {"Origin": f"https://localhost:{port}", "Content-Type": "application/json", **(headers or {})}
        connection.request(method, path, body=json.dumps(body) if body is not None else None,
                           headers={k: v for k, v in sent.items() if v is not None})
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, dict(response.getheaders()), data
    stop = "/api/hosts/local/starts/web/stop"
    sure = {"confirm": True}
    assert https("POST", stop, sure)[0] == 401
    assert https("POST", "/api/login", {"user": "admin", "password": PASSWORD})[0] == 400
    code = w.totp(server["secret"], int(time.time() // 30))
    status, headers, data = https("POST", "/api/login", {"user": "admin", "password": PASSWORD, "code": code})
    assert status == 200, data
    cookie, csrf = headers["Set-Cookie"].split(";")[0], json.loads(data)["csrf"]
    for changed, wanted in (({"X-CSRF-Token": "x"}, 403), ({"Origin": "https://evil.example"}, 403),
                            ({"Host": "evil.example"}, 421), ({"Cookie": None}, 401)):
        assert https("POST", stop, sure, {"Cookie": cookie, "X-CSRF-Token": csrf, **changed})[0] == wanted, changed
    assert https("POST", stop, {}, {"Cookie": cookie, "X-CSRF-Token": csrf})[0] == 400, "a stop is confirmed"
    assert server["processes"].log == []
    status, headers, data = https("POST", stop, sure, {"Cookie": cookie, "X-CSRF-Token": csrf})
    assert status == 200 and server["processes"].args() == [("local", ["stop", "web"])]
    assert headers["Content-Security-Policy"].startswith("default-src 'self'") and headers["X-Frame-Options"] == "DENY"
    audit = (w.state_dir() / "audit.jsonl").read_text()
    assert PASSWORD not in audit and code not in audit and cookie.partition("=")[2] not in audit and csrf not in audit


@pytest.mark.parametrize("host", ["local", "ct1"])
def test_a_wildcard_below_a_shared_service_is_asked_about_by_itself(web, host):
    """User 2026-11-20: net allow of *.blob.core.windows.net (anyone can rent a name there) needs its own confirmation,
    which names the risk and the shared suffix: the net-allow confirmation alone is not it, and nothing runs."""
    headers = web.headers("full")
    body = {"op": "allow", "allow_host": ["*.blob.core.windows.net"], "allow_tcp": [], "host_ports": [], "dns": False,
            "confirm": True}
    status, _, data = web.request("POST", f"/api/hosts/{host}/net/web", body, headers)
    answer = json.loads(data)
    assert status == 400 and answer["confirm"] == "shared-wildcard" and answer["code"] == "shared-wildcard"
    assert answer["params"] == {"wildcards": "*.blob.core.windows.net", "suffix": "blob.core.windows.net"}
    assert "could open any server anyone rents below blob.core.windows.net" in answer["error"]
    for value in ("yes", 1, None):  # only true is a yes
        refused = web.request("POST", f"/api/hosts/{host}/net/web", {**body, "confirm_shared_wildcard": value},
                              headers)
        assert refused[0] == 400
    assert web.processes.log == []
